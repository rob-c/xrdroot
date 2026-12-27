"""``TObject``, ``TNamed``, ``TClass`` and the ``TAtt`` mixins, by ROOT's names."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.pyroot.core import hooks, objects
from xrdroot.pyroot.core.declared import root_row
from xrdroot.pyroot.core.objects import TAttLine, TAttMarker, TAttText


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


class Drawn(ROOT.TNamed, TAttLine, TAttMarker, TAttText):
    """A named object with drawing attributes of its own, as a graphics class has."""


def test_a_program_that_threads_stops_root_logging_every_object():
    """roottest's multicore tests call TObject::SetObjectStat(false) before they start threads.

    ROOT keeps a list of every object made, which is not safe to append to from several threads
    at once, so it is switched off for the run and the translated call must reach the same flag.
    """
    from xrdroot.pyroot import TObject

    assert TObject.GetObjectStat() is True
    try:
        TObject.SetObjectStat(False)
        assert TObject.GetObjectStat() is False
    finally:
        TObject.SetObjectStat(True)
    assert TObject.GetObjectStat() is True


def test_a_tobject_is_named_and_titled_by_its_class():
    thing = ROOT.TObject()
    expect(
        (thing.GetName(), "TObject"),
        (thing.GetTitle(), "Basic ROOT object"),
        (thing.ClassName(), "TObject"),
        (thing.IsA().GetName(), "TObject"),
        (ROOT.TObject.Class(), ROOT.TClass("TObject")),
        (thing.GetIconName(), ""),  # ROOT's is null, which PyROOT gives as ""
        (thing.GetObjectInfo(0, 0), ""),
        (bool(not thing.IsFolder()), True),
        (bool(not thing.IsZombie()), True),
        (thing.Hash(), hash("TObject")),
        (bool(thing.FindObject("x") is None), True),
    )


def test_inherits_from_follows_the_class_hierarchy():
    h = ROOT.TH1F("h", "", 1, 0, 1)
    expect(
        (bool(h.InheritsFrom("TH1")), True),
        (bool(h.InheritsFrom(ROOT.TClass("TNamed"))), True),
        (bool(h.InheritsFrom("TH1F")), True),
        (bool(not h.InheritsFrom("TGraph")), True),
        (bool(ROOT.TClass("TH1F").InheritsFrom("TObject")), True),
        (bool(not ROOT.TClass("TNoSuch").InheritsFrom("TObject")), True),
    )


def test_a_class_makes_its_objects_by_name():
    made = ROOT.TClass.GetClass("TNamed").New()
    expect(
        (bool(isinstance(made, ROOT.TNamed)), True),
        (repr(ROOT.TClass("TH1D")), "<TClass TH1D>"),
        (len({ROOT.TClass("A"), ROOT.TClass("A")}), 1),
        (bool(ROOT.TClass("A") != "A"), True),
    )
    with pytest.raises(TypeError, match="has no class TNoSuch"):
        ROOT.TClass("TNoSuch").New()


def test_bits_are_set_tested_reset_and_inverted():
    thing = ROOT.TObject()
    thing.SetBit(ROOT.kCanDelete)
    expect(
        (bool(thing.TestBit(ROOT.kCanDelete)), True),
        (thing.TestBits(3), 1),
    )
    thing.SetBit(ROOT.kCanDelete, False)
    assert not thing.TestBit(ROOT.kCanDelete)
    thing.InvertBit(4)
    assert thing.TestBit(4)
    thing.ResetBit(4)
    assert not thing.TestBit(4)
    thing.SetUniqueID(7)
    assert thing.GetUniqueID() == 7


def test_every_object_carries_the_two_bits_of_the_heap_it_was_made_on():
    """``kIsOnHeap`` and ``kNotDeleted`` are in the bits ROOT prints, and no file holds them.

    ``TObject::Streamer`` masks them out when it writes - where the reading process made the
    object is not the writer's to say - and every object made there is on the heap and not
    yet deleted, so a reader puts both back. ``roottest``'s ``io/tree/test-rc`` prints them.
    """
    thing = ROOT.TObject()
    expect(
        (thing.TestBits(0xFFFFFFFF), objects.HEAP_BITS),
        (thing._bitword(), objects.HEAP_BITS),
        (bool(thing.TestBit(0x01000000)), True),  # kIsOnHeap
    )
    thing._store_bits(objects.HEAP_BITS | ROOT.kIsReferenced)
    assert thing._bitword() == objects.HEAP_BITS | ROOT.kIsReferenced
    assert not thing.__dict__['_bits'] & 0x01000000  # not kept: the heap's own are added
    assert thing.TestBits(0xFFFFFF) == ROOT.kIsReferenced


def test_a_tnamed_keeps_its_name_and_title_and_compares_by_name():
    a, b = ROOT.TNamed("a", "first"), ROOT.TNamed("b", "second")
    a.SetNameTitle("c", "third")
    expect(
        ((a.GetName(), a.GetTitle()), ("c", "third")),
        (a.Compare(b), 1),
        (b.Compare(a), -1),
        (a.Compare(a), 0),
        (a.Sizeof(), len("c") + len("third")),
    )
    copied = ROOT.TNamed(a)
    expect(
        (copied.GetName(), "c"),
        (bool(copied is not a), True),
    )


def test_a_copy_constructor_copies_a_tobject():
    first = ROOT.TNamed("n", "t")
    second = ROOT.TObject(first)
    assert second.__dict__["_name"] == "n"


def test_clone_shares_nothing_and_takes_a_new_name():
    a = ROOT.TNamed("a", "t")
    b = a.Clone("b")
    expect(
        (b.GetName(), "b"),
        (a.GetName(), "a"),
        (ROOT.TObject().Clone().ClassName(), "TObject"),
    )


def test_print_and_ls_are_roots_obj_lines(capsys):
    thing = ROOT.TNamed("n", "the title")
    thing.Print()
    thing.ls("noaddr")
    thing.ls()
    lines = capsys.readouterr().out.splitlines()
    expect(
        (lines[0], "OBJ: TNamed\tn\tthe title"),
        (lines[1], "OBJ: TNamed\tn\tthe title : 0"),
        (bool(lines[2].startswith("OBJ: TNamed\tn\tthe title : 0 at: 0x")), True),
    )


def test_dump_prints_every_member(capsys):
    ROOT.TNamed("n", "t").Dump()
    assert "_name" in capsys.readouterr().out


def test_draw_goes_through_the_hook_the_graphics_installs():
    thing = ROOT.TNamed("n", "")
    thing.Draw("same")
    assert hooks.DRAWN[-1] == (thing, "same")
    seen = []
    ROOT.set_draw_hook(lambda obj, option: seen.append(option))
    copy = thing.DrawClone("L")
    thing.AppendPad("P")
    thing.Paint()
    thing.Pop()
    expect(
        (seen, ["L", "P"]),
        (bool(copy is not thing), True),
    )


def test_writing_with_no_file_open_is_roots_error(capsys):
    expect(
        (ROOT.TNamed("n", "").Write(), 0),
        (bool("is not associated with a file" in capsys.readouterr().err), True),
    )


def test_save_as_writes_a_file_of_its_own(capsys, tmp_path):
    ROOT.TH1D("h", "", 2, 0, 1).SaveAs("h.root")
    expect(
        (bool("ROOT file h.root has been created" in capsys.readouterr().out), True),
        (ROOT.TFile("h.root").Get("h").GetNbinsX(), 2),
    )


def test_delete_forgets_an_object_in_memory():
    # a name of its own: a histogram "h" another test drew on this worker is still in memory
    h = ROOT.TH1D("h_deleted", "", 2, 0, 1)
    assert ROOT.gROOT.FindObject("h_deleted") is h
    h.Delete()
    assert ROOT.gROOT.FindObject("h_deleted") is None
    ROOT.TNamed("x", "").Delete()
    h.RecursiveRemove(h)


def test_an_objects_messages_name_its_class(capsys):
    thing = ROOT.TNamed("n", "")
    thing.Error("Fn", "bad %d", 1)
    thing.Warning("Fn", "odd")
    thing.Info("Fn", "fyi")
    err = capsys.readouterr().err.splitlines()
    assert err == ["Error in <TNamed::Fn>: bad 1", "Warning in <TNamed::Fn>: odd",
                   "Info in <TNamed::Fn>: fyi"]  # fmt: skip


def test_the_repr_is_pyroots():
    assert repr(ROOT.TNamed("n", "")).startswith("<cppyy.gbl.TNamed object at 0x")


def test_attributes_are_kept_on_an_object_without_members_of_its_own():
    thing = Drawn("n", "")
    expect(
        (thing.GetLineColor(), 1),
        (thing.GetMarkerSize(), 1.0),
    )
    thing.SetLineColor(ROOT.kRed + 1)
    thing.SetMarkerSize(2)
    thing.SetTextSize(0.04)
    thing.SetLineColorAlpha(ROOT.kBlue, 0.5)
    expect(
        (thing.GetLineColor(), ROOT.TColor.GetColorTransparent(ROOT.kBlue, 0.5)),
        (ROOT.gROOT.GetColor(thing.GetLineColor()).GetAlpha(), 0.5),
        (thing.GetMarkerSize(), 2.0),
        (thing.GetTextSize(), 0.04),
    )
    other = Drawn("m", "")
    thing.CopyTAttLine(other)
    assert other.GetLineColor() == thing.GetLineColor() != 1
    thing.ResetAttLine()
    assert thing.GetLineColor() == 1


def test_attributes_of_a_histogram_are_its_members():
    h = ROOT.TH1F("h", "", 1, 0, 1)
    h.SetFillColor(ROOT.kYellow)
    h.SetLineWidth(3)
    expect(
        (h._xrd._core["TAttFill"]["fFillColor"], ROOT.kYellow),
        (h._xrd._core["TAttLine"]["fLineWidth"], 3),
    )


def test_a_named_objects_name_and_title_are_members_that_are_read_as_they_stand():
    named = ROOT.TNamed("a", "b")
    expect(
        (str(named.fName), "a"),
        (named.fName.Data(), "a"),
        (named.fName, "a"),
        (str(named.fTitle), "b"),
        (named.fTitle.IsNull(), False),
    )


def test_a_name_and_a_title_assigned_as_members_rename_the_object_itself():
    """C++ hands a macro the member, so ``fTitle = "x"`` is the title the file is written
    with - not an instance attribute of the wrapper that nothing else ever reads."""
    named = ROOT.TNamed("a", "b")
    named.fTitle = "z"
    named.fName = "renamed"
    named.fTitle = ROOT.TString("and again")
    expect(
        (named.GetName(), "renamed"),
        (named.GetTitle(), "and again"),
        (root_row(named, "TNamed")["fName"], "renamed"),
        (root_row(named, "TNamed")["fTitle"], "and again"),
    )


def test_form_on_a_name_member_formats_into_the_object_it_belongs_to():
    """``fName.Form("%s_%d", name, GetID())`` in a macro's constructor: ROOT's own
    ``tref_test_pid`` does it, and the name of every object of it comes from there."""
    named = ROOT.TNamed("x", "")
    marks = objects.RENAMED
    named.fName.Form("%s_%d", "a", 7)
    named.fTitle.Form("%s %d", "t", 3)
    named.fName += "_tail"
    named.fName.ReplaceAll("a_7", "B_7")
    expect(
        (named.GetName(), "B_7_tail"),
        (named.GetTitle(), "t 3"),
        (objects.RENAMED > marks, True),
    )


def test_a_named_object_made_with_no_name_has_two_empty_members_that_can_be_filled():
    named = ROOT.TNamed()
    expect(
        (str(named.fName), ""),
        (named.fName.IsNull(), True),
        (named.fTitle.IsNull(), True),
    )
    named.fTitle = ""
    named.fName.Form("%s", "filled")
    expect(
        (named.GetName(), "filled"),
        (named.GetTitle(), ""),
    )


class Held(ROOT.TNamed):
    """A class a macro declares, described as the translator describes one: a ``TNamed``
    whose own member of the description is one number."""

    _cxx_layout_ = ("Held", ("TNamed",), (("fNumber", "int", "a number", ()),))

    def __init__(self) -> None:
        ROOT.TNamed.__init__(self)
        self.fNumber = 0


def test_a_class_of_a_macros_answers_the_members_its_description_names():
    held = Held()
    held.fName.Form("held_%d", 1)
    held.fNumber = 3
    expect(
        (held.GetName(), "held_1"),
        (held.fNumber, 3),
        (root_row(held, "TNamed")["fName"], "held_1"),
    )


def test_a_class_keeping_its_name_elsewhere_answers_the_same_members():
    """A ``TAxis`` keeps its name in the ``TNamed`` row of its xrdroot object and a
    ``TObjString`` its string in its name: the member is the object's either way."""
    axis = ROOT.TAxis()
    axis.fName.Form("axis_%d", 2)
    axis.fTitle.Form("%s %s", "an", "axis")
    text = ROOT.TObjString("hello")
    text.fName.Form("%s!", "bye")
    expect(
        (axis.GetName(), "axis_2"),
        (axis.GetTitle(), "an axis"),
        (axis._row["TNamed"]["fTitle"], "an axis"),
        (text.String(), "bye!"),
    )


def test_a_class_and_its_objects_are_shown_by_their_names_in_cppyy():
    class Mine(ROOT.TNamed):
        pass

    assert repr(ROOT.TNamed) == f"<class cppyy.gbl.TNamed at {id(ROOT.TNamed):#x}>"
    assert repr(Mine).startswith("<class 'test_pyroot_objects.")  # Python's, as cppyy leaves it
    assert repr(ROOT.RooRealVar) == f"<class cppyy.gbl.RooRealVar at {id(ROOT.RooRealVar):#x}>"
    x = ROOT.RooRealVar("x", "x", 0, 1)
    assert repr(x) == f"<cppyy.gbl.RooRealVar object at {id(x):#x}>"


def test_a_histograms_dump_carries_the_bin_storage_row_root_prints(capsys):
    ROOT.TH1F("h", "", 10, 0, 1).Dump()
    assert "*fArray                       ->0                 [fN] Array of fN floats" in (
        capsys.readouterr().out
    )
    ROOT.TH1D("d", "", 10, 0, 1).Dump()
    assert "[fN] Array of fN doubles" in capsys.readouterr().out
