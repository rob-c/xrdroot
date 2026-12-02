"""``Draw``, ``Scan``, ``Print`` and ``Show``: ROOT's ``TTreePlayer``, over xrdroot's.

``Draw`` and ``Scan`` are :meth:`xrdroot.TTree.draw` and ``scan`` with
ROOT's arguments - ``varexp, selection, option, nentries, firstentry`` - and
ROOT's return value, the number of entries (or fills) selected. What ``Draw``
fills is put in ``gDirectory`` under its name (``htemp`` unless ``>>name``
says otherwise), handed to the current pad unless the option says ``goff``,
and a ``varexp`` of ``>>name`` alone fills an entry list with the entries
the selection keeps, as ``TTree::Draw(">>elist", cut, "entrylist")`` does.
"""

from __future__ import annotations

import fnmatch
import re
import sys
from typing import Any

import numpy as np

from ...drawspec import split_names
from ._base import hooks
from .friends import _Friends
from .printing import element_lines, show_lines, tree_lines

__all__ = ["_Player", "MAX_ENTRIES"]

#: ``TTree::kMaxEntries``: the ``nentries`` that means all of them.
MAX_ENTRIES = 1_000_000_000_000_000_000
#: The settings ``Scan``'s option can carry: ROOT lowercases the option and reads each
#: ``name=value`` out of it, ``col=`` being the ``printf`` conversions one per column.
SCAN_OPTIONS = re.compile(r"(colsize|precision)=(\d+)")
SCAN_COLUMNS = re.compile(r"col=([0-9a-z#.:]*)")


def _count(nentries: int) -> int | None:
    return None if nentries >= MAX_ENTRIES or nentries < 0 else int(nentries)


def _scan_settings(option: str) -> tuple[dict[str, int], list[str] | None]:
    """``colsize=``, ``precision=`` and ``col=`` as ``TTreePlayer::Scan`` reads them."""
    lowered = str(option or "").lower()
    found = dict(SCAN_OPTIONS.findall(lowered))
    columns = SCAN_COLUMNS.search(lowered)
    conversions = None if columns is None else columns.group(1).split(":")
    return {key: int(value) for key, value in found.items()}, conversions


def _entries_before(varexp: str, registry: Any) -> float:
    """The entries of the histogram ``>>name`` fills, if it is there already - to count fills by."""
    from ...drawspec import target

    name = target(varexp).name
    held = registry.get(name) if name is not None else None
    return float(getattr(held, "entries", 0.0))


def _picture(option: str, parts: int) -> str | None:
    """What a draw of more than three expressions makes: nothing with ``goff``, parallel
    coordinates with ``para``, the OpenGL data set with ``gl5d`` of five; ``None`` for a
    picture that is not drawn here."""
    if "goff" in option:
        return "goff"
    if "para" in option and "candle" not in option:
        return "para"
    return "gl5d" if "gl5d" in option and parts == 5 else None


def _refuse_picture(text: str, option: str) -> None:
    from ...errors import UnsupportedFeatureError

    drawn = "candles of each variable" if "candle" in option else "a picture of them"
    raise UnsupportedFeatureError(
        f"{text!r} draws more than three variables at once, and {drawn} is not drawn here; "
        f"draw with option para for parallel coordinates, or goff and use GetVal(i)"
    )


class _Player(_Friends):
    """What a tree draws, scans and prints."""

    def _view(self, text: str = "") -> Any:
        """What is drawn and scanned: every entry, or the ones the entry list names - and of
        those, when ``text`` reads a friend with an index, the ones that friend has."""
        backing = self._backing()
        if self._entry_list is None:
            return self._matched(backing, text)
        from .copying import subset

        return subset(backing, self._entry_list._entries(), self._name or "tree")

    def Draw(  # type: ignore[override]  # TTree::Draw takes a tree's arguments, not TObject's
        self,
        varexp: str,
        selection: str = "",
        option: str = "",
        nentries: int = MAX_ENTRIES,
        firstentry: int = 0,
    ) -> int:
        """``TTree::Draw``: fill a histogram, profile or graph; how many were selected."""
        text = str(varexp).strip()
        selection, option = str(selection or ""), str(option or "")
        special = self._special_draw(text, selection, option, nentries, int(firstentry))
        if special is not None:
            return special
        from . import scatter

        if scatter.wanted(text, option):
            selected = scatter.draw(
                self, text, selection, option, _count(nentries), int(firstentry)
            )
            if selected is not None:
                return selected
        registry = hooks.registry()
        before = _entries_before(text, registry)
        made = self._view(f"{text} {selection}").draw(
            text,
            selection,
            option,
            entries=_count(nentries),
            first_entry=int(firstentry),
            histograms=registry,
            aliases=self._aliases or None,
            weight=None if self._weight == 1 else self._weight,
            estimate=self._estimate,
        )
        if "goff" not in option.lower():
            hooks.draw(hooks.wrap(made), option)
        self._draw_histogram = hooks.wrap(made)
        self._drawn: Any = (text, selection, _count(nentries), int(firstentry))
        return int(getattr(made, "selected", made.entries - before))

    def _special_draw(
        self, text: str, selection: str, option: str, nentries: int, firstentry: int
    ) -> int | None:
        """``Draw(">>list")``, and ``Draw("hpx.GetRMS()")`` of methods of whole objects;
        ``None`` for any other expression."""
        if text.startswith(">>"):
            return self._draw_list(text[2:].strip(), selection, nentries, firstentry)
        from .proxygen import draw_script

        scripted = draw_script(self, text, selection, option, nentries, firstentry)
        if scripted is not None:
            return scripted
        parts = len(split_names(text.split(">>")[0]))
        if parts > 3 or (parts > 1 and _picture(option.lower(), parts) == "para"):
            return self._draw_values(text, selection, option, _count(nentries), firstentry)
        from .methods import method_draw

        return method_draw(self, text, selection, option, _count(nentries), firstentry)

    def _drawn_values(self, axis: int) -> Any:
        """The values the last ``Draw`` computed for its ``axis``-th expression, as ``GetV1``
        and its kin hand them back: one per entry the selection kept."""
        drawn = getattr(self, "_drawn", None) or []
        if isinstance(drawn, tuple):  # worked out the first time they are asked for
            drawn = self._drawn = self._evaluated(*drawn)
        return drawn[axis] if axis < len(drawn) else None

    def _evaluated(self, text: str, selection: str, count: int | None, first: int) -> list[Any]:
        """Each expression a ``Draw`` drew, for the entries its selection kept."""
        parts = split_names(text.split(">>")[0])
        batches = list(self._view(f"{text} {selection}").iterate(
            parts, entry_start=first, entry_stop=_stop(first, count), cut=selection or None,
            aliases=self._aliases or None,
        ))  # fmt: skip
        return [_joined_values(batches, part) for part in parts]

    def _draw_values(
        self, text: str, selection: str, option: str, count: int | None, first: int
    ) -> int:
        """A draw of more than three expressions: each one's values kept for ``GetVal(i)``,
        and how many entries the selection kept - as ROOT keeps them - drawn as parallel
        coordinates with ``para``, and with ``gl5d`` as the five variables OpenGL draws."""
        lowered = option.lower()
        picture = _picture(lowered, len(split_names(text.split(">>")[0])))
        if picture is None:
            _refuse_picture(text, lowered)
        values = self._evaluated(text, selection, count, first)
        self._drawn = values
        if picture == "para":
            from ..graphics.parallel import drawn_from

            entries = self._evaluated("Entry$", selection, count, first)[0]
            drawn_from(self, split_names(text.split(">>")[0]), values, selection, entries)
        elif picture == "gl5d":
            from ..graphics.gl5d import TGL5DDataSet

            TGL5DDataSet(self).Draw(option)
        return 0 if not values else len(values[0])

    def GetVal(self, index: int) -> Any:
        """``GetVal(i)``: the values the last ``Draw`` computed for its ``i``-th expression."""
        return self._drawn_values(int(index))

    def GetHistogram(self) -> Any:
        """The histogram booked by the last Draw, including a scatter's empty frame."""
        return getattr(self, "_draw_histogram", None)

    def GetV1(self) -> Any:
        return self._drawn_values(0)

    def GetV2(self) -> Any:
        return self._drawn_values(1)

    def GetV3(self) -> Any:
        return self._drawn_values(2)

    def GetV4(self) -> Any:
        return self._drawn_values(3)

    def GetSelectedRows(self) -> int:
        values = self._drawn_values(0)
        return 0 if values is None else len(values)

    def _draw_list(self, name: str, selection: str, nentries: int, firstentry: int) -> int:
        """``Draw(">>elist", cut)``: the entries the cut keeps, as a ``TEntryList``."""
        from .entrylist import TEntryList

        adding = name.startswith("+")
        name = name.lstrip("+").strip()
        stop = None if _count(nentries) is None else firstentry + int(nentries)
        kept = [
            int(entry)
            for batch in self._view().iterate(
                ["Entry$"], entry_start=firstentry, entry_stop=stop, cut=selection or None
            )
            for entry in batch["Entry$"]
        ]
        if self._entry_list is not None:
            kept = [int(self._entry_list.GetEntry(entry)) for entry in kept]
        registry = hooks.registry()
        found = registry.get(name) if adding else None
        made = found if isinstance(found, TEntryList) else TEntryList(name, selection)
        made._enter_many(kept, self)
        registry[name] = made
        return len(kept)

    def Scan(
        self,
        varexp: str = "",
        selection: str = "",
        option: str = "",
        nentries: int = MAX_ENTRIES,
        firstentry: int = 0,
    ) -> int:
        """``TTree::Scan``: print ROOT's table of values; how many entries it selected."""
        settings, conversions = _scan_settings(option)
        text = self._view().scan(
            str(varexp or ""),
            str(selection or ""),
            entries=_count(nentries),
            first_entry=int(firstentry),
            width=settings.get("colsize"),
            precision=settings.get("precision"),
            conversions=conversions,
            file=sys.stdout,
            aliases=self._aliases or None,
            on_error=_column_refused,
        )
        found = re.search(r"==> (\d+) selected", text)
        if found is not None:
            return int(found.group(1))
        return len({line.split("*")[1] for line in text.splitlines()[3:-1] if "*" in line})

    def Print(self, option: str = "") -> None:
        """``TTree::Print``: the tree, then every branch, in ROOT's table."""
        layout = self._layout()
        record, packed = self._record(layout)
        lines = tree_lines(
            self._name, self._title, self.GetEntries(), layout, self._tree_key, record, packed
        )
        wanted = str(option or "")
        pattern = wanted if wanted and wanted not in ("all", "toponly") else "*"
        count = 0
        for branch in layout:
            if fnmatch.fnmatchcase(branch.name, pattern):
                more, count = element_lines(branch, count)
                lines.extend(more)
            else:
                count += len(branch.walk())
        print("\n".join(lines))

    def Show(self, entry: int = -1, lenmax: int = 20) -> None:
        """``TTree::Show``: every leaf's values in one entry - the last read, unless told."""
        if entry != -1:
            self.GetEntry(int(entry))
        at = max(self._read_entry, 0)
        self._read_entry = at
        leaves = [
            (leaf, self._shown(top.name, branch.name, at, self._batch.value(leaf.column, at)))
            for top in self._layout()
            for branch in top.walk()
            if branch.btype not in NODES  # a base or an object split: ROOT gives it no leaf
            for leaf in branch.leaves
            if self._active(leaf.column)
        ]
        print("\n".join(show_lines(at, leaves)))

    def _shown(self, top: str, branch: str, entry: int, value: Any) -> Any:
        """A branch's value in ``entry`` as ``Show`` prints it: as read, unless the tree is
        being filled and the object its top branch holds says what reading it back sets."""
        slot = self._store.slots.get(top) if self._store is not None else None
        shown = getattr(slot, "shown", None)
        return value if shown is None else shown(branch, entry, value)

    def SetAlias(self, alias: str, expression: str) -> bool:
        self._aliases[alias] = expression
        return True

    def GetAlias(self, alias: str) -> str | None:
        return self._aliases.get(alias)

    def SetWeight(self, weight: float = 1.0, option: str = "") -> None:
        self._weight = float(weight)

    def GetWeight(self) -> float:
        return self._weight

    def SetEstimate(self, estimate: int = 1_000_000) -> None:
        self._estimate = int(estimate) if estimate > 0 else self._estimate

    def GetEstimate(self) -> int:
        return self._estimate

    def SetScanField(self, count: int = 50) -> None:
        """How many rows ``Scan`` pauses after in ROOT; a script never waits here."""


#: ``TBranchElement``'s ``fType`` for a base and for an object member split, branches holding
#: only the branches of their members - which a reader keeps a column for, and ROOT no leaf.
NODES = (1, 2)


def _column_refused(refused: Any, name: str) -> None:
    """A column ``Scan`` could not compile, in ROOT's words: ``TTreeFormula::Compile`` says
    so and the scan prints the column empty rather than stopping."""
    from .formula import refused_expression

    refused_expression(refused, name)


def _stop(first: int, count: int | None) -> int | None:
    return None if count is None else first + count


def _joined_values(batches: list[Any], part: str) -> Any:
    """One expression's values from every batch, as one array of doubles."""
    found = [_doubles(batch[part]) for batch in batches]
    return np.concatenate(found) if found else np.zeros(0)


def _doubles(values: Any) -> Any:
    """Values as ``TSelectorDraw::fVal`` keeps them: a string as the code of its first
    character - what a ``char`` leaf's ``GetValue`` is - and 0 for an empty one."""
    held = np.asarray(values)
    if held.dtype.kind not in "USO":
        return held.astype(np.float64)
    return np.asarray([ord(str(text)[0]) if str(text) else 0 for text in held], dtype=np.float64)
