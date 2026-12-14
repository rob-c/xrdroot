"""Branches of objects of ROOT's own classes, held to what ROOT 6.40.04 writes of the same ones.

Each expected entry is the bytes ROOT's ``TBranch::GetEntry`` left in its basket for an object
made by the same constructor, at split level 0.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.trees.rootobjects import KEPT_WHOLE, RootSplit, RootWhole, root_kind


class Cell:
    """A pointer a macro hands ``SetBranchAddress``."""

    def __init__(self, value=None):
        self.value = value


@pytest.fixture(autouse=True)
def _in_its_own_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


#: What makes each object, and the entry ROOT writes of it at split level 0.
ENTRIES = {
    "TNamed": (lambda: ROOT.TNamed("a", "b"), "0001000000000000000001610162"),
    "TObjString": (lambda: ROOT.TObjString("a"), "000100000000000000000161"),
    "TVector3": (
        lambda: ROOT.TVector3(1, 2, 3),
        "0854566563746f723300400000240003000100000000000000003ff000000000000040000000000000004008"
        "000000000000",
    ),
    "TVector2": (
        lambda: ROOT.TVector2(1, 2),
        "0854566563746f7232004000001c0003000100000000000000003ff00000000000004000000000000000",
    ),
    "TList": (ROOT.TList, "05544c69737400400000110005000100000000000000000000000000"),
    "TObjArray": (
        ROOT.TObjArray,
        "09544f626a41727261790040000015000300010000000000000000000000000000000000",
    ),
    "TObject": (ROOT.TObject, "07544f626a6563740000010000000000000000"),
    "TLine": (
        lambda: ROOT.TLine(0, 0, 1, 1),
        "05544c696e65004000003e0003000100000000000000004000000800020001000100014000000200000000"
        "00000000000000000000000000003ff00000000000003ff0000000000000",
    ),
    "TVectorT<double>": (
        lambda: ROOT.TVectorD(2),
        "1054566563746f72543c646f75626c653e0040000025000400010000000000000000000000020000000001"
        "00000000000000000000000000000000",
    ),
    "TParameter<int>": (
        lambda: ROOT.TParameter("int")("a", 2), "00010000000000200000016100000002"),
    "TBits": (lambda: ROOT.TBits(8), "0001000000000000000000000008000000010100"),
    "TCut": (lambda: ROOT.TCut("x>1"), "400000140001000100000000000000000343555403783e31"),
    "TRotation": (
        ROOT.TRotation,
        "000100000000000000003ff0000000000000000000000000000000000000000000000000000000000000"
        "3ff00000000000000000000000000000000000000000000000000000000000003ff0000000000000",
    ),
}  # fmt: skip


@pytest.mark.parametrize("classname", ENTRIES)
def test_an_object_held_whole_is_the_bytes_root_writes_of_it(classname):
    make, wanted = ENTRIES[classname]
    made = make()
    assert root_kind("b", made, 0, None).entry(made).hex() == wanted


def test_a_split_level_below_nought_names_the_class_of_any_object():
    """ROOT makes a ``TBranchObject`` then even of a class its description streams."""
    named = ROOT.TNamed("a", "b")
    kind = root_kind("b", named, -1, None)
    assert kind.entry(named).startswith(b"\x06TNamed\0\x40\0\0")


def test_a_histogram_is_never_split_whichever_streamer_it_has(capsys):
    one, two = ROOT.TH1F("one", "", 2, 0, 1), ROOT.TH2F("two", "", 2, 0, 1, 2, 0, 1)
    assert one.ClassName() in KEPT_WHOLE and two.ClassName() not in KEPT_WHOLE
    assert all(isinstance(root_kind("b", h, 99, None), RootWhole) for h in (one, two))
    tree = ROOT.TTree("t", "t")
    tree.Branch("a", two, 32000, 99)
    assert capsys.readouterr().err == ""  # the level nobody asked for is lowered in silence
    tree.Branch("b", two, 32000, 2)
    assert capsys.readouterr().err == (
        "Warning in <TTree::Bronch>: TH2F cannot be split, resetting splitlevel to 0\n"
    )


def test_what_is_no_object_of_roots_or_has_no_layout_is_no_kind_of_branch():
    assert root_kind("b", 3, 0, None) is None
    assert root_kind("b", ROOT.TStopwatch(), 99, None) is None  # no getter for its members
    assert root_kind("b", ROOT.TArrayD(2), 0, None) is None
    with pytest.raises(UnsupportedFeatureError, match="holds a TRef"):
        ROOT.TTree("t", "t").Branch("b", ROOT.TRef(), 32000, 0)


def test_an_object_holding_what_is_not_split_here_is_kept_whole():
    """A ``TMacro`` is described, and holds a ``TList`` of its lines behind a pointer."""
    macro = ROOT.TMacro("m", "t")
    assert isinstance(root_kind("b", macro, 99, None), RootWhole)
    assert isinstance(root_kind("b", ROOT.TNamed("a", "b"), 99, None), RootSplit)


def _objects():
    held = ROOT.TList()
    held.SetName("mylist")
    return {
        "named": ROOT.TNamed("a", "b"), "vector": ROOT.TVector3(1, 2, 3), "list": held,
        "bits": ROOT.TBits(8), "string": ROOT.TObjString("s"), "line": ROOT.TLine(0, 0, 1, 1),
        "number.": ROOT.TParameter("int")("p", 1), "rotation": ROOT.TRotation(),
        "events": ROOT.TEventList("events", "t"), "particle": ROOT.TParticle(),
    }  # fmt: skip


def _step(objects, i):
    objects["named"].SetTitle(f"title{i}")
    objects["vector"].SetX(i)
    objects["list"].Add(ROOT.TNamed(f"item{i}", ""))
    objects["bits"].SetBitNumber(i)
    objects["string"].SetString(f"str{i}")
    objects["line"].SetX2(i + 5)
    objects["number."].SetVal(10 * i)
    objects["rotation"].RotateZ(1)
    objects["events"].Enter(7 * i)
    objects["particle"].SetPdgCode(11 + i)


def _seen(objects):
    return (
        objects["named"].GetTitle(), objects["vector"].X(), objects["list"].GetName(),
        [each.GetName() for each in objects["list"]], objects["bits"].CountBits(),
        str(objects["string"].GetString()), objects["line"].GetX2(), objects["number."].GetVal(),
        round(objects["rotation"].XX(), 12), list(objects["events"]),
        objects["particle"].GetPdgCode(),
    )  # fmt: skip


def _written(split):
    """A tree of three entries of the objects, at ``split``: what each entry held."""
    out, objects, wanted = ROOT.TFile("o.root", "RECREATE"), _objects(), []
    tree = ROOT.TTree("t", "t")
    for name, each in objects.items():
        tree.Branch(name, each, 32000, split)
    for i in range(3):
        _step(objects, i)
        wanted.append(_seen(objects))
        tree.Fill()
    tree.Write()
    out.Close()
    return list(objects), wanted


@pytest.mark.parametrize("split", [0, 99])
def test_the_objects_of_each_entry_come_back_through_a_pointer(split):
    names, wanted = _written(split)
    back, cells = ROOT.TFile("o.root").Get("t"), {name: Cell() for name in names}
    for name, cell in cells.items():
        back.SetBranchAddress(name, cell)
    for i, one in enumerate(wanted):
        back.GetEntry(i)
        assert _seen({name: cell.value for name, cell in cells.items()}) == one


@pytest.mark.parametrize("split", [0, 99])
def test_the_objects_of_an_entry_are_the_trees_attributes(split):
    names, wanted = _written(split)
    back = ROOT.TFile("o.root").Get("t")
    back.GetEntry(1)
    assert _seen({name: getattr(back, name) for name in names}) == wanted[1]


def test_an_event_list_has_the_room_root_would_have_made_for_it():
    """``fSize`` doubles from a hundred: what ROOT's JSON says after as many ``Enter``s."""
    from xrdroot.pyroot.trees.entrylist import _room

    counts = (0, 1, 99, 100, 101, 200, 201, 250, 1000)
    assert [_room(n) for n in counts] == [100, 100, 100, 100, 200, 200, 400, 400, 1600]


def test_an_array_of_objects_keeps_its_empty_slots_and_its_name():
    held = ROOT.TObjArray()
    held.SetName("slots")
    held.AddAt(ROOT.TNamed("a", ""), 0)
    held.AddAt(ROOT.TVector3(1, 2, 3), 2)
    out = ROOT.TFile("slots.root", "RECREATE")
    out.WriteTObject(held, "k")
    out.Close()
    back = ROOT.TFile("slots.root").Get("k")
    assert (back.GetName(), back.GetEntriesFast(), back.At(1)) == ("slots", 3, None)
    assert (back.At(0).GetName(), back.At(2).Z()) == ("a", 3.0)


def test_values_of_roots_own_come_back_from_a_key_as_themselves():
    four, matrix = ROOT.TLorentzVector(1, 2, 3, 4), ROOT.TMatrixD(1, 2, 3, 5, [0, 1, 2, 3, 7.5, 5])
    vector, single = ROOT.TVectorD(2, 4), ROOT.TMatrixF(2, 2)
    vector[3] = 1.5
    out = ROOT.TFile("v.root", "RECREATE")
    for name, each in {"four": four, "m": matrix, "v": vector, "f": single}.items():
        out.WriteTObject(each, name)
    out.Close()
    back = ROOT.TFile("v.root")
    assert (back.Get("four").Z(), back.Get("four").E()) == (3.0, 4.0)
    again = back.Get("m")
    assert (again.GetRowLwb(), again.GetColLwb(), again(2, 4)) == (1, 3, 7.5)
    assert (back.Get("v").GetLwb(), back.Get("v")[3]) == (2, 1.5)
    assert back.Get("f").ClassName() == "TMatrixT<float>"


def test_a_column_of_an_object_read_by_member_answers_what_was_last_put_in_it():
    """The object is made when its last member is put, and not before."""
    from types import SimpleNamespace

    from xrdroot.pyroot.trees.bind import _Gathered

    made, row = [], {}
    whole = SimpleNamespace(put=lambda members: made.append(dict(members)))
    name = _Gathered(whole, row, "fName", last=False)
    title = _Gathered(whole, row, "fTitle", last=True)
    assert title.get() is None
    name.put("a")
    assert (name.get(), made) == ("a", [])
    title.put("now")
    assert made == [{"fName": "a", "fTitle": "now"}]


def test_an_object_of_an_array_whose_class_is_not_made_here_says_what_it_was():
    from xrdroot.pyroot.trees.rebuild import clones_of_columns

    (one,) = clones_of_columns([{"fWhat": 3}], None, "TNobodyMadeThis")
    assert one.ClassName() == "TNobodyMadeThis"
