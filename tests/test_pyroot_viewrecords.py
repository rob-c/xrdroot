"""ROOT's tree viewer as a macro drives it: its expressions, its records and the macro it saves.

``data/treeviewer.C`` is run here over ``data/treeviewer.root`` and its lines compared with those
ROOT 6.40.04 printed in batch mode.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint import run
from xrdroot.pyroot.trees.viewitems import Leaf

DATA = Path(__file__).parent / "data"


@pytest.fixture
def here(tmp_path, monkeypatch):
    """A folder of the test's own with the tree in it, and no canvas from another test."""
    shutil.copy(DATA / "treeviewer.root", tmp_path)
    monkeypatch.chdir(tmp_path)
    ROOT.gROOT.SetBatch(True)
    for name in ("gTV", "tv__tree", "tv__tree_list", "tv__tree_file"):
        monkeypatch.setattr(ROOT, name, None, raising=False)
    canvas = ROOT.TCanvas("viewed", "", 200, 200)
    yield tmp_path
    canvas.Close()


@pytest.fixture
def viewer(here):
    """A viewer on the tree of three columns."""
    file = ROOT.TFile("treeviewer.root")
    yield ROOT.TTreeViewer(file.Get("T"))
    file.Close()


def test_a_macros_viewer_answers_what_roots_does(here, capfd):
    run(DATA / "treeviewer.C")
    printed = capfd.readouterr().out
    assert re.sub("0x[0-9a-f]+", "ADDRESS", printed) == (DATA / "treeviewer.txt").read_text()


def test_a_saved_session_is_opened_again_and_shown_record_by_record(viewer, here, capfd):
    """What ``SaveSource`` writes is a macro that runs: ROOT 6.40's own does not compile."""
    viewer.ExpressionItem(0).SetExpression("px", "px")
    viewer.ExpressionItem(3).SetExpression("n>3", "~late")
    viewer.ExpressionItem(5).SetExpression("py>0", "~up", True)
    session = ROOT.TTVSession(viewer)
    viewer.SetSession(session)
    session.AddRecord()
    session.AddRecord().SetUserCode('printf("it \\"ran\\"\\n");')
    viewer.SaveSource("kept.C")
    run("kept.C")
    again = ROOT.gTV
    assert again is not viewer
    assert again.ExpressionItem(5).IsCut()
    again.SetUserCode('printf("first\\n");', False)
    records = again._recorded
    assert (records.GetEntries(), records.GetCurrent().GetName()) == (2, "px")
    records.Show(records.Last())
    assert again.GetTree().GetHistogram().GetEntries() == viewer.GetTree().GetEntries("n>3")
    assert 'it "ran"' in capfd.readouterr().out


def test_what_a_session_draws_is_a_step_of_the_spreadsheets(viewer):
    """There is one viewer: what ROOT's records draw is there for the window to open with."""
    viewer.ExpressionItem(0).SetExpression("px", "px")
    viewer.ExpressionItem(3).SetExpression("n>3", "~late")
    viewer.SetGrOpt("e1")
    viewer.ExecuteDraw()
    (step,) = viewer.session.steps
    assert (step.expression, step.cut, step.chart) == ("px", "n>3", "E1")
    assert [column.name for column in viewer.columns()] == ["px", "py", "n"]


def test_the_window_is_opened_with_the_session_that_was_drawn(viewer, monkeypatch):
    asked = []
    monkeypatch.setattr("xrdroot.gui.qtbench.open_window", lambda paths, tree, session: (
        asked.append((tree, Path(session).read_text()))))  # fmt: skip
    monkeypatch.setattr("xrdroot.gui.browser.qt.run", lambda: 0)
    monkeypatch.setattr("xrdroot.gui.browser.qt.OPEN", [])
    viewer.ExpressionItem(0).SetExpression("px", "px")
    viewer.ExecuteDraw()
    ROOT.gROOT.SetBatch(False)
    try:
        viewer.Show()
    finally:
        ROOT.gROOT.SetBatch(True)
    ((tree, kept),) = asked
    assert tree == "T"
    assert '"expression": "px"' in kept


def test_a_viewer_with_no_tree_says_so_when_it_is_read_or_drawn(here):
    viewer = ROOT.TTreeViewer()
    with pytest.raises(UnsupportedFeatureError, match="no tree yet"):
        viewer.columns()
    with pytest.raises(UnsupportedFeatureError, match="no tree yet"):
        viewer.values(["px"])
    viewer.ExpressionItem(0).SetExpression("px", "px")
    with pytest.raises(UnsupportedFeatureError, match="has no tree to draw"):
        viewer.ExecuteDraw()
    viewer.SetScanFileName("nowhere.txt")


def test_a_viewer_on_an_engine_tree_draws_and_records_with_nothing_printed(viewer, capfd):
    capfd.readouterr()
    plain = ROOT.TTreeViewer(viewer.GetTree()._xrd)
    assert capfd.readouterr().out == ""
    plain.ExpressionItem(0).SetExpression("px", "px")
    plain.ExecuteDraw()
    assert plain.GetTree().GetHistogram().GetEntries() == 50
    assert plain.ExpressionItem(16).GetAlias() == "py"


def test_the_expression_chosen_is_the_one_emptied_or_removed(viewer, capfd):
    """ROOT stops where its window would put up a dialogue, so this is checked by its source."""
    items = viewer.ExpressionItem(0).GetContainer()
    items.SelectItem("px")
    viewer.Empty()
    viewer.EditExpression()
    assert capfd.readouterr().err.count("Not expression type.") == 2
    viewer.RemoveItem()
    assert viewer.ExpressionItem(15).GetAlias() == "py"
    viewer.ExpressionItem(5).SetExpression("px", "~one")
    items.SelectItem("~one")
    with pytest.raises(UnsupportedFeatureError, match="opens a dialogue"):
        viewer.EditExpression()
    viewer.Empty()
    assert viewer.ExpressionItem(5).GetAlias() == "-empty-"
    viewer.ExpressionItem(4).SetExpression("px:py", "Scan box")
    items.SelectItem("Scan box")
    viewer.RemoveItem()
    assert "Not removable type." in capfd.readouterr().err
    viewer.Empty()
    assert (items.ScanList(), viewer.ExpressionItem(4).GetAlias()) == ("", "Scan box")
    items.SelectItem("nothing")
    viewer.RemoveItem()
    assert "No item selected." in capfd.readouterr().err


def test_expressions_that_stand_for_each_other_without_end_are_refused(viewer):
    """ROOT goes round for ever."""
    viewer.ExpressionItem(5).SetExpression("~b+1", "~a")
    viewer.ExpressionItem(6).SetExpression("~a+1", "~b")
    viewer.ExpressionItem(7).SetExpression("px", "")
    viewer.ExpressionItem(0).SetExpression("~a", "~a")
    with pytest.raises(ValueError, match="stand for each other without end"):
        viewer.ExecuteDraw()


def test_a_scan_is_of_the_axes_where_the_list_is_empty(viewer, capfd):
    viewer.ExpressionItem(0).SetExpression("px", "px")
    viewer.ExpressionItem(3).SetExpression("n<2", "~few")
    viewer.SetScanMode()
    viewer.ExecuteDraw()
    assert "==> 2 selected entries" in capfd.readouterr().out
    viewer.SetScanFileName("scanned.txt")
    viewer.SetScanRedirect(True)
    viewer.SetScanMode()
    viewer.ExecuteDraw()
    assert "selected entries" not in capfd.readouterr().out
    assert "px" in Path("scanned.txt").read_text()


def test_a_draw_with_no_picture_names_no_axis_and_no_title(viewer, monkeypatch):
    viewer.ExpressionItem(0).SetExpression("px", "px")
    monkeypatch.setattr(viewer.GetTree(), "GetHistogram", lambda: None)
    viewer.ExecuteDraw()
    assert viewer.session.steps == []
    ROOT.gPad.GetListOfPrimitives().Clear()
    viewer.SetHistogramTitle("lost")
    monkeypatch.setattr(ROOT, "gPad", None)
    viewer.SetHistogramTitle("lost")
    viewer._redrawn()


def test_a_friends_leaves_are_listed_by_its_name_and_a_tobjects_own_are_not(here):
    class Branch:
        def __init__(self, name, *under, leaves=("x",)):
            self.name, self.under, self.leaves = name, under, leaves

        def GetName(self):
            return self.name

        def GetListOfBranches(self):
            return self.under

        def GetListOfLeaves(self):
            return [Branch(leaf) for leaf in self.leaves]

    class Tree:
        GetName = staticmethod(lambda: "other")

        def GetTree(self):
            return self

        def GetListOfBranches(self):
            return [Branch("event.", Branch("fBits"), Branch("fX[fN]"), leaves=()),
                    Branch("hit", leaves=("a[3]", "b")), Branch("bare", leaves=())]  # fmt: skip

        def GetListOfFriends(self):
            return [self]

    from xrdroot.pyroot.trees.viewitems import leaves_of

    found = leaves_of(Tree())
    assert found[:5] == [Leaf("event.", False), Leaf("fX[]", True), Leaf("hit", False),
                         Leaf("hit.a[]", True), Leaf("hit.b", True)]  # fmt: skip
    assert [one.name for one in found[5:]] == ["other.event.", "fX[]", "other.hit",
                                               "other.hit.a[]", "other.hit.b"]  # fmt: skip


def test_an_item_past_the_last_and_one_before_the_first_are_the_null_pointer(viewer):
    assert viewer.ExpressionItem(18) is None
    assert viewer.ExpressionItem(-1) is None


def test_an_item_keeps_the_picture_it_is_given(viewer):
    item = viewer.ExpressionItem(0)
    picture = ROOT.gClient.GetPicturePool().GetPicture("x", 0, 0)
    item.SetSmallPic(picture)
    assert item.GetPicture() is picture
    with pytest.raises(UnsupportedFeatureError, match="TTVLVEntry::HandleCrossing"):
        item.HandleCrossing(None)
    with pytest.raises(AttributeError):
        _ = item._nothing


def test_what_is_for_roots_own_window_is_refused_by_name(viewer):
    with pytest.raises(UnsupportedFeatureError, match="TTreeViewer::ExecuteSpider"):
        viewer.ExecuteSpider()
    with pytest.raises(AttributeError, match="NoSuchThing"):
        _ = viewer.NoSuchThing


def test_a_session_with_no_records_has_none_to_show_name_or_change(viewer):
    session = ROOT.TTVSession(viewer)
    assert session.First() is None
    session.RemoveLastRecord()
    session.SetName("mine")
    assert (session.GetName(), session.GetEntries()) == ("mine", 0)
    with pytest.raises(ValueError, match="no record to show"):
        session.Show(None)
    with pytest.raises(ValueError, match="no record to name"):
        session.SetRecordName("x")
    with pytest.raises(ValueError, match="no record to change"):
        session.UpdateRecord("x")


def test_a_record_is_roots_text_still_when_it_is_given_other(here):
    record = ROOT.TTVRecord()
    record.fX = "px"
    assert (record.fX.Data(), record.GetY(), record.GetZ()) == ("px", "", "")
    assert isinstance(type(record).fX, object)
    record.FormFrom(None)
    record.ExecuteUserCode()
    record.SetAutoexec(False)
    assert not record.MustExecuteCode()


def test_records_and_sessions_write_themselves_to_a_stream(viewer):
    written = []

    class Stream:
        def __lshift__(self, text):
            written.append(text)
            return self

    session = ROOT.TTVSession(viewer)
    viewer.ExpressionItem(0).SetExpression("px", "px")
    session.AddRecord().SaveSource(Stream())
    session.SaveSource(Stream())
    assert '   tv_record->fX        = "px";\n' in written[0]
    assert written[0].startswith("//--- tree viewer record\n   tv_record = ")
    assert "   TTVRecord *tv_record = tv_session->AddRecord(true);\n" in written[1]


def test_a_session_that_cannot_be_written_says_so(viewer, capfd):
    viewer.SaveSource("no/such/folder/kept.C")
    viewer.SaveSource()
    printed = capfd.readouterr().out
    assert "SaveSource cannot open file : no/such/folder/kept.C" in printed
    assert "C++ Macro file: treeviewer.C has been generated" in printed


def test_a_viewer_hands_a_selector_and_a_macro_to_its_tree(viewer, monkeypatch):
    asked = []
    monkeypatch.setattr(viewer.GetTree(), "MakeSelector", lambda name: asked.append(name) or 3)
    monkeypatch.setattr(viewer.GetTree(), "Process", lambda *given: asked.append(given) or 4)
    assert (viewer.MakeSelector(), viewer.Process("S.C", "", 5)) == (3, 4)
    assert asked == ["", ("S.C", "", 5)]
