"""A loop bounded by a variable that reading an entry changes, counted as ROOT counts it.

The numbers expected are those ROOT 6.40.04 prints for the same macro.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source

#: Twelve entries whose ``n``, ``a[0]`` and ``v.size()`` are 8, 7, 6 ... so that a loop bounded
#: by one of them, which reads entry ``i`` on its turn ``i``, ends after five turns.
MACRO = r"""
Int_t fN = 0; TTree *fT = nullptr;
void load(int i) { fT->GetEntry(i); }
void counted() {
   Int_t n, m; Float_t a[10]; std::vector<int> v;
   TTree *t = new TTree("refilled", "t"); fT = t; t->SetDirectory(nullptr);
   t->Branch("n", &n, "n/I"); t->Branch("a", a, "a[10]/F"); t->Branch("v", &v);
   for (int i = 0; i < 12; i++) { n = 8 - i; a[0] = 8 - i; v.assign(i < 8 ? n : 0, 1); t->Fill(); }
   int c = 0; t->GetEntry(0);
   LOOP
   printf("%d\n", c);
}
"""

READER = (
    'TTreeReader r(t); TTreeReaderValue<int> rn(r, "n"); r.Next();'
    " for (int i = 0; i < *rn; ++i) { r.Next(); ++c; }"
)


@pytest.mark.parametrize(("loop", "turns"), [
    ("for (int i = 0; i < n; ++i) { t->GetEntry(i); ++c; }", 5),
    ("for (int i = 0; i < a[0]; ++i) { t->GetEntry(i); ++c; }", 5),
    ("for (int i = 0; i < (int)v.size(); ++i) { t->GetEntry(i); ++c; }", 5),
    ('for (int i = 0; i < n; ++i) { t->GetBranch("n")->GetEntry(i); ++c; }', 5),
    ('t->SetBranchAddress("n", &m); t->GetEntry(0);'
     " for (int i = 0; i < m; ++i) { t->GetEntry(i); ++c; }", 5),
    ('t->SetBranchAddress("n", &fN); t->GetEntry(0);'
     " for (int i = 0; i < fN; ++i) { load(i); ++c; }", 5),
    (READER, 4),
])  # fmt: skip
def test_a_loop_asks_for_a_bound_the_entry_it_reads_changes(
    loop: str, turns: int, capfd: pytest.CaptureFixture[str]
) -> None:
    run_source(MACRO.replace("LOOP", loop), "counted.C")
    ROOT.gSystem.ProcessEvents()
    assert capfd.readouterr().out == f"{turns}\n"


def test_a_loop_over_a_tree_s_own_count_of_entries_is_still_a_range() -> None:
    loop = (
        "Long64_t entries = t->GetEntries();"
        " for (Long64_t i = 0; i < entries; ++i) t->GetEntry(i);"
    )
    assert "for i in range(0, entries):" in translate(MACRO.replace("LOOP", loop), "counted.C")
