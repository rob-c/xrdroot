"""A tree of split objects copied, against ROOT 6.40.04's copies of the same file.

``split_event.C`` copies the tree it wrote, ``split-event-6.40.root``, four ways ROOT's tutorials
do: two members of it alone, all of it with a branch's baskets in a file of their own, and the
entries an object was read into and filled from again. ROOT streams each object it reads afresh,
and what that changes - which process a reference names, the bits of a histogram and of a
reference with an action, the base of an object whose branches were left out - is in the baskets
compared here, byte for byte.
"""

from __future__ import annotations

import array
import pathlib
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from test_root_wsplit import DATA, EVENT_DONOR, EVENT_MACRO, _ran
from xrdroot import open_root
from xrdroot.pycxx.errors import MacroError
from xrdroot.pyroot.core.references import TProcessID, TRef
from xrdroot.tree import Basket
from xrdroot.writer import Placed


@pytest.fixture(autouse=True)
def _a_session_of_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    """Processes and actions numbered as in ROOT's session, which had met no others."""
    monkeypatch.setattr(TProcessID, "_pids", [TProcessID.GetSessionProcessID()])
    monkeypatch.setattr(TRef, "_execs", [])


def _copied(where: pathlib.Path, call: str) -> None:
    _ran(where, EVENT_MACRO, then=call.replace("FROM", f'"{EVENT_DONOR}"'))


def _branches(path: pathlib.Path) -> list[tuple[Any, ...]]:
    """Each branch of the tree: its name, its entries, how it keeps them, and the baskets it
    has - in the file it names, if it names one."""
    with open_root(str(path)) as file:
        return [
            (one.name, one.entries, one.split, one.basket_size, one.entry_offset_len,
             one.tot_bytes, one.file_name, _baskets(file, path, one))
            for top in file["t"].records for one in top.walk()
        ]  # fmt: skip


def _baskets(file: Any, path: pathlib.Path, record: Any) -> list[tuple[int, int, bytes]]:
    if record.file_name:
        with open_root(str(path.parent / record.file_name)) as apart:
            return _read(apart._source, record)
    return _read(file._source, record)


def _read(source: Any, record: Any) -> list[tuple[int, int, bytes]]:
    found = []
    for seek, size in zip(record.basket_seek, record.basket_bytes, strict=True):
        basket = Basket.keyed(source, seek, size, record.entry_offset_len > 0)
        found.append((basket.keylen, basket.nevbuf, bytes(basket.data)))
    return found


@pytest.mark.parametrize(
    ("call", "name"),
    [
        ('split_pruned(FROM, "split-pruned-6.40.root")', "split-pruned-6.40.root"),
        ('split_apart(FROM, "split-apart-6.40.root", "split-apart-fH-6.40.root")',
         "split-apart-6.40.root"),
        ('split_filled(FROM, "split-filled-6.40.root")', "split-filled-6.40.root"),
    ],
    ids=["pruned", "apart", "filled"],
)  # fmt: skip
def test_a_copy_holds_what_roots_copy_holds(tmp_path: pathlib.Path, call: str, name: str) -> None:
    _copied(tmp_path, call)
    ours, roots = _branches(tmp_path / name), _branches(DATA / name)
    assert ours == roots
    with open_root(str(tmp_path / name)) as one, open_root(str(DATA / name)) as two:
        assert one.keys() == two.keys()
        processes = [file[key] for file in (one, two) for key in file.keys() if key != "t"]
        assert processes[: len(processes) // 2] == processes[len(processes) // 2 :]


def test_a_branch_in_a_file_of_its_own_is_a_record_of_that_file_too(tmp_path: pathlib.Path) -> None:
    _copied(tmp_path, 'split_apart(FROM, "tree.root", "fH.root")')
    with open_root(str(tmp_path / "fH.root")) as file:
        assert file.classnames() == {"fH": "TBranchElement"}
        assert file["fH"]["TBranch"]["fFileName"] == "fH.root"
    tree = ROOT.TFile(str(tmp_path / "tree.root")).Get("t")
    assert tree.GetBranch("fH").GetFileName() == "fH.root"
    assert tree.GetBranch("fN").GetFileName() == ""


@pytest.mark.parametrize(
    ("branch", "recorded"),
    [
        ("event", []),
        ("fBitsOf", ["fBitsOf.fUniqueID", "fBitsOf.fBits", "fBitsOf.fNbits", "fBitsOf.fNbytes",
                     "fBitsOf.fAllBits"]),
        ("whole", ["whole"]),
    ],
)  # fmt: skip
def test_the_branches_under_one_given_a_file_go_there_too(
    tmp_path: pathlib.Path, branch: str, recorded: list[str]
) -> None:
    """Recorded there are the branches with a basket there, but not under a top whose own file
    it is: ROOT asks whether the top's file is another."""
    _copied(tmp_path, f'split_apart(FROM, "tree.root", "apart.root", "{branch}")')
    with open_root(str(tmp_path / "apart.root")) as file:
        assert file.keys() == recorded
    told = {one[0]: one[6] for one in _branches(tmp_path / "tree.root")}
    under = [name for name in told if name == branch or name.startswith(f"{branch}.")]
    assert {told[name] for name in under} == {"apart.root"}


def test_a_branch_of_numbers_given_a_file_is_not_a_record_of_it(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``TBranch`` writes no record of itself there, as ``TBranchElement`` does. A tree whose own
    file was named from here has its branches' files found from here."""
    monkeypatch.chdir(tmp_path)
    file = ROOT.TFile("tree.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    tree.Branch("n", array.array("i", [5]), "n/I").SetFile(ROOT.TNamed("numbers.root", ""))
    tree.Branch("m", array.array("i", [6]), "m/I")
    for _ in range(2):
        tree.Fill()
    tree.Write()
    file.Close()
    with open_root("tree.root") as read, open_root("numbers.root") as numbers:
        assert read["t"]["n"].array().tolist() == [5, 5]
        assert read["t"]["m"].array().tolist() == [6, 6]
        assert numbers.keys() == []


def test_objects_naming_a_class_twice_are_written_and_copied_as_root_does(
    tmp_path: pathlib.Path,
) -> None:
    """The second is named by where the first was, counted from its basket's key: an entry put in
    another basket has it counted again."""
    written, copied = "pointing-6.40.root", "pointing-copied-6.40.root"
    _ran(tmp_path, DATA / "pointing.C", then="pointing()")
    _ran(tmp_path, DATA / "pointing.C", then=f'pointing_copied("{DATA / written}", "{copied}")')
    for name in (written, copied):
        ours = _branches(tmp_path / name)
        assert ours == _branches(DATA / name)
        assert len(ours[0][7]) == 2  # of the baskets, the second's counted from its own


def test_a_copy_filled_before_an_entry_is_read_says_to_read_one(tmp_path: pathlib.Path) -> None:
    lines = (f'TFile f("{EVENT_DONOR}"); TTree *t = (TTree *)f.Get("t"); '
             't->SetBranchStatus("fN", 0); t->CloneTree(0)->Fill();')  # fmt: skip
    with pytest.raises(MacroError, match="read none yet; call GetEntry on it before Fill"):
        _ran(tmp_path, EVENT_MACRO, then=lines)


def test_a_branch_read_from_a_file_may_be_given_another_for_what_it_is_filled_with() -> None:
    branch = ROOT.TFile(str(EVENT_DONOR)).Get("t").GetBranch("fN")
    branch.SetFile("other.root")
    assert branch.GetFileName() == "other.root"
    tree = ROOT.TFile(str(EVENT_DONOR)).Get("t")
    tree.SetAutoSave(100)  # heard, and nothing is being filled
    assert tree.GetEntries() == 4


def test_a_pointer_marked_never_null_is_made_when_it_is_written(tmp_path: pathlib.Path) -> None:
    """``//->``: ROOT makes an object of the class where there is none, and the object written
    keeps it. An action its comment names is a ``TRef``'s: one of another class has no bits to
    number it in."""
    macro = tmp_path / "made.C"
    macro.write_text("""
class Made : public TObject { public:
   TNamed *fHeld = nullptr; //->
   TNamed fNamed; //EXEC:GetIt
   Int_t fN = 3;
   ClassDef(Made, 1)
};
void made() {
   TFile f("made.root", "RECREATE"); TTree t("t", "t"); Made *m = new Made;
   t.Branch("made", &m, 32000, 0); t.Fill();
   printf("%d\\n", m->fHeld != nullptr);
   t.Write(); f.Close();
   TFile g("made.root"); TTree *r = (TTree *)g.Get("t"); Made *back = nullptr;
   r->SetBranchAddress("made", &back); r->GetEntry(0);
   printf("%d [%s] [%s] %d\\n", back->fN, back->fHeld->GetName(), back->fNamed.GetName(),
          (int)back->fNamed.TestBits(0xff0000));
}
""")
    assert _ran(tmp_path, macro) == "1\n3 [] [] 0\n"


def test_a_copy_filled_with_an_entry_that_was_read_holds_it_as_the_source_does(
    tmp_path: pathlib.Path,
) -> None:
    """No object was given to read into, and a branch is off: the entry is the source's bytes.
    The other switched off counts an array that is not, so it is copied all the same."""
    _ran(tmp_path, EVENT_MACRO, then=(
        f'TFile f("{EVENT_DONOR}"); TTree *t = (TTree *)f.Get("t"); '
        't->SetBranchStatus("fN", 0); t->SetBranchStatus("fType*", 0); '
        'TFile g("one.root", "RECREATE"); '
        'TTree *c = t->CloneTree(0); t->GetEntry(1); c->Fill(); g.Write();'))  # fmt: skip
    with open_root(str(tmp_path / "one.root")) as one, open_root(str(EVENT_DONOR)) as two:
        assert len(one["t"]) == 1 and "fType[8]" not in one["t"].keys()
        for name in ("fN", "fHits.fE", "fHead.fRun", "fBitsOf.fNbits"):
            assert np.array_equal(one["t"][name].array()[0], two["t"][name].array()[1])


def test_one_byte_of_an_entry_is_a_number_and_several_still_say_where_they_refer_to() -> None:
    entry = Placed(b"abcdef", (1, 4))
    assert entry[2] == ord("c")
    assert entry[3:] == b"def" and entry[3:].refs == (1,)
