"""The cut flow exported: what a set of cuts leaves, and the ROOT script that re-applies it.

``viewer.cascade()`` walks the viewer's named cuts in the order they were kept and counts
what survives each — the flow a selection is made of. The record it returns *is* the
visualization (a step per cut, how many stand), and :meth:`Cascade.export_c` writes the
mechanical half: a ROOT macro — plain C++, real ROOT and xrdroot alike — that re-applies
the same cuts in the same order and saves each cut's pass and fail to ``cutflow.root``.
What was found at the grid is not trapped in the viewer; it is a script the analysis
can run forever.
"""

from __future__ import annotations

import pathlib
from typing import Any, NamedTuple

__all__ = ["Cascade", "write_c"]


class Cascade(NamedTuple):
    """The flow of a set of cuts: each cut's name and expression, and the entries that
    survive each, cumulatively — ``survivors[0]`` is what the first cut leaves,
    ``survivors[-1]`` what the whole set does, ``total`` what there was before any.

    >>> cascade.total, cascade.survivors              # doctest: +SKIP
    (10000, [7302, 7255, 913])
    """

    cuts: list[tuple[str, str]]
    survivors: list[int]
    total: int

    def fails(self) -> list[int]:
        """What each cut removes: the entries that reached it and did not pass."""
        before = [self.total, *self.survivors[:-1]]
        return [alive - now for alive, now in zip(before, self.survivors, strict=True)]

    def export_c(self, path: Any, file: str = "", tree: str = "") -> str:
        """Write the ROOT macro that re-applies these cuts, and return its path."""
        return write_c(self, path, file, tree)


def _identifier(stem: str) -> str:
    """The macro's entry function: the file's stem, made a C identifier as ROOT's own
    macro convention names it — ``cuts.C`` defines ``cuts()``, so ``.x`` and
    ``xrdroot run`` both find it."""
    cleaned = "".join(letter if letter.isalnum() else "_" for letter in stem)
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"cuts_{cleaned}"
    return cleaned


def _literal(expressions: list[str]) -> str:
    """The expressions as C++ array literals, their quotes escaped for C."""
    return ", ".join(f'"{one.replace(chr(34), chr(92) + chr(34))}"' for one in expressions)


def write_c(cascade: Cascade, path: Any, file: str = "", tree: str = "") -> str:
    """The cut flow as a ROOT macro, written to ``path`` and returned.

    The macro is deliberately dull: it counts what ``GetEntries`` says for each
    cumulative selection — the same question the viewer asked — and fills a tree of
    each cut's name, its passed and its failed, into ``cutflow.root`` beside wherever
    it is run. No cleverness survives contact with next year's data; this does.
    """
    names = _literal([name for name, _ in cascade.cuts])
    cuts = _literal([expression for _, expression in cascade.cuts])
    entry = _identifier(pathlib.Path(str(path)).stem)
    text = f"""// Cut flow exported by xrdroot's TTreeViewer: {len(cascade.cuts)} cuts, in the
// order they were kept. Running this re-applies the same cuts to the same tree and
// saves each cut's pass and fail — cumulatively, the flow the viewer showed.
void {entry}(const char *file = "{file}", const char *tree = "{tree}") {{
    TFile input(file);
    TTree *t = (TTree *)input.Get(tree);
    if (!t) {{ Error("apply_cuts", "no tree %s in %s", tree, file); return; }}
    const char *names[] = {{{names}}};
    const char *cuts[] = {{{cuts}}};
    TFile output("cutflow.root", "recreate");  // open before the tree: it lands in this file
    TTree results("cut_results", "each cut's pass and fail, cumulatively");
    char cut[256];
    Long64_t passed = 0, failed = 0;
    results.Branch("cut", cut, "cut/C");
    results.Branch("passed", &passed, "passed/L");
    results.Branch("failed", &failed, "failed/L");
    TString so_far = "1";
    Long64_t alive = t->GetEntries();
    for (int i = 0; i < {len(cascade.cuts)}; i++) {{
        so_far += " && ("; so_far += cuts[i]; so_far += ")";
        Long64_t now = t->GetEntries(so_far.Data());
        snprintf(cut, sizeof cut, "%s", names[i]);
        passed = now;
        failed = alive - now;
        results.Fill();
        alive = now;
    }}
    results.Write();
    input.Close();
}}
"""
    pathlib.Path(path).write_text(text, encoding="utf-8")
    return str(path)
