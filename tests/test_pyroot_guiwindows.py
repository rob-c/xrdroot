"""ROOT's windows, buttons and menus, told what a macro tells them and asked it back.

``data/guiwindows.C`` is run here and its lines compared with those ROOT 6.40.04 printed in batch
mode, where it too makes every frame and shows none; ``data/menulists.txt`` is the menus of some
classes as its ``TClass::MakeCustomMenuList`` wrote them.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint import run
from xrdroot.pyroot.core import classmenus, guienums, guimethods, guiplaces, guiwindows

DATA = Path(__file__).parent / "data"


@pytest.fixture
def menus(monkeypatch):
    """The classes' menus as they are before any macro changed one."""
    monkeypatch.setattr(classmenus, "_MENUS", {})


def _frame():
    return ROOT.TGMainFrame(ROOT.gClient.GetRoot(), 100, 50)


def test_a_macros_windows_answer_what_roots_do(capsys, menus):
    run(DATA / "guiwindows.C")
    assert capsys.readouterr().out == (DATA / "guiwindows.txt").read_text()


def _written(name):
    """``name``'s menu as the file holds one: each item's type, ``!`` if toggled, and call."""
    cl = ROOT.TClass.GetClass(name)
    cl.MakeCustomMenuList()
    return "".join(
        f"{item.GetType()}{'!' if item.IsToggle() else ''}{item.GetFunctionName()}"
        f"({item.GetArgs()});"
        for item in cl.GetMenuList()
    )


@pytest.mark.parametrize("line", (DATA / "menulists.txt").read_text().splitlines())
def test_a_class_writes_its_menu_out_as_roots_does(line, menus):
    """With what a class declares again unmarked taken out, and overloads told apart."""
    name, listed = line.split("|")
    assert _written(name) == listed


def test_a_menu_is_the_classs_own_and_stays_as_a_macro_left_it(menus):
    menu = ROOT.TH1F.Class().GetMenuList()
    item = ROOT.TClassMenuItem(ROOT.TClassMenuItem.kPopupUserFunction, ROOT.TH1F.Class(),
                               "Print", "Print", 0, "Option_t*", 2)  # fmt: skip
    menu.AddFirst(item)
    assert ROOT.TClass.GetClass("TH1F").GetMenuList().First() is item
    assert ROOT.TClass.GetClass("TH1D").GetMenuList().GetSize() == 1
    assert (item.GetCalledObject(), item.GetSelfObjectPos(), item.IsCallSelf()) == (None, 2, False)
    assert not item.IsSeparator()
    assert not item.IsStandardList()


def test_an_item_of_a_menu_is_what_it_is_told_to_be():
    item, called = ROOT.TClassMenuItem(), ROOT.TNamed("n", "")
    item.SetTitle("Say")
    item.SetType(item.kPopupSeparator)
    item.SetSelf(True)
    item.SetCall(called, "SetName", "const char*")
    assert (item.GetTitle(), item.GetType(), item.IsSeparator()) == ("Say", 1, True)
    assert (item.GetCalledObject(), item.GetFunctionName()) == (called, "SetName")
    assert (item.IsCallSelf(), item.GetSelfObjectPos()) == (True, 0)


def test_the_menu_of_a_class_whose_marks_are_not_known_is_refused_in_a_sentence(menus):
    with pytest.raises(UnsupportedFeatureError, match="not of TRandom3; GetMenuList"):
        ROOT.TClass.GetClass("TRandom3").MakeCustomMenuList()


def test_the_sessions_functions_are_listed_once_looked_for():
    functions = ROOT.gROOT.GetListOfGlobalFunctions()
    functions.Delete()
    assert functions.GetSize() == 0


def test_every_class_is_made_from_roots_bases_and_has_its_functions():
    for name, (bases, functions) in guimethods.CLASSES.items():
        made = getattr(guiwindows, name)
        assert all(issubclass(made, getattr(guiwindows, base)) for base in bases.split())
        assert [one for one in functions.split() if not hasattr(made, one)] == []


def test_a_classs_own_enumerators_are_its_members():
    assert ROOT.TRecorder.kReplaying == 3
    assert ROOT.TRecorder.ERecorderState is int
    assert guienums.values("kA=1 kB=-2") == {"kA": 1, "kB": -2}
    assert (ROOT.kLHintsExpandX, ROOT.kButtonDown, ROOT.kSigInterrupt) == (64, 1, 7)
    assert ROOT.EButtonState is int


def test_a_function_that_is_static_is_asked_of_the_class():
    """``TGFrame::GetWhitePixel()``: a pixel is 0 where there is no screen to have any."""
    assert ROOT.TGFrame.GetWhitePixel() == 0
    assert ROOT.TGLabel.GetDefaultGC() == 0
    with pytest.raises(UnsupportedFeatureError, match="TGLabel::GetFont has no answer here"):
        ROOT.TGLabel.GetFont()


def test_a_window_answers_what_it_was_told():
    """``TGFrame::SetMinSize`` takes two numbers, and a name it has nothing for takes one."""
    label = ROOT.TGLabel(_frame(), "text")
    label.SetWrapLength(40)
    assert label.GetWrapLength() == 40


def test_a_canvas_in_a_frame_is_a_canvas():
    frame = ROOT.TRootEmbeddedCanvas("inside", _frame(), 200, 100)
    assert (frame.GetCanvas().GetName(), frame.GetCanvasWindowId()) == ("inside", 0)
    other = ROOT.TCanvas("other", "", 100, 100)
    frame.AdoptCanvas(other)
    assert frame.GetCanvas() is other
    assert ROOT.TRootEmbeddedCanvas().GetCanvas() is None


def test_an_empty_frame_would_like_to_be_nothing_whatever_size_it_has():
    """ROOT's default size of a frame is what its layout manager makes of those in it: none."""
    frame = _frame()
    assert (frame.GetSize().fWidth, frame.GetDefaultWidth(), frame.GetDefaultHeight()) == (
        100, 0, 0)  # fmt: skip
    assert frame.GetPicture() is None
    frame.ChangeOptions(8)
    assert frame.GetOptions() == 8
    assert (frame.GetDefaultWidth(), frame.GetDefaultHeight()) == (2, 2)


def test_a_widget_whose_parts_are_not_roots_is_not_listed():
    """``TGTextView`` is three frames in ROOT, and one here: the list would be short of two."""
    with pytest.raises(UnsupportedFeatureError, match="TGTextView::Print lists where every part"):
        ROOT.TGTextView(_frame(), 10, 10).Print()


def test_the_parts_of_a_frame_are_made_once():
    view = ROOT.TGCanvas(_frame(), 10, 10)
    assert view.GetViewPort() is view.GetViewPort()
    windows = ROOT.TGMdiMainFrame(_frame())
    assert windows.GetContainer() is windows.GetContainer()
    assert windows.GetContainer().ClassName == "TGCompositeFrame"
    assert ROOT.TGMdiMainFrame(_frame()).GetWinListMenu().ClassName == "TGPopupMenu"
    assert ROOT.TGComboBox(_frame(), "typed", 3).GetTextEntry().ClassName == "TGTextEntry"


def test_a_list_has_the_lines_it_was_given():
    lines = ROOT.TGListBox(_frame(), 5)
    lines.AddEntry("one", 1)
    assert (lines.GetSelectedEntry(), lines.FindEntry("two")) == (None, None)


def test_a_tab_is_found_by_the_name_it_was_added_by():
    tab = ROOT.TGTab(_frame(), 10, 10)
    tab.AddTab("one")
    assert tab.GetTabContainer("none") is None
    assert tab.GetTabContainer("one").GetName() == "one"


def test_an_empty_tree_has_no_first_item():
    assert ROOT.TGListTree(_frame(), 10, 10).GetFirstItem() is None


def test_a_file_dialogue_is_told_of_in_roots_members():
    told = ROOT.TGFileInfo()
    assert (told.fFilename, told.fFileTypeIdx, told.fMultipleSelection) == (None, 0, False)


def test_a_recording_is_not_played_into_windows_there_are_not():
    recorder = ROOT.TRecorder()
    recorder.Start("session.root")
    assert recorder.GetState() == recorder.kInactive
    with pytest.raises(UnsupportedFeatureError, match="plays recorded clicks and keys"):
        recorder.Replay("session.root")


def test_a_labels_words_are_text_and_roots_string_too():
    words = ROOT.TGLabel(_frame(), "a&b").GetText()
    assert (words, words.Data(), words.GetLength()) == ("a&b", "a&b", 3)


def test_the_client_hands_out_fonts_contexts_and_no_pictures():
    client = ROOT.TGClient()
    pool, pixel = client.GetResourcePool(), np.array([7], dtype=np.uint64)
    assert pool.GetPicturePool() is client.GetPicturePool()
    assert client.GetPicturePool().GetPicture("bld_open.png") is None
    assert client.GetPicture("bld_open.png") is None
    assert pool.GetDefaultFont().GetFontStruct() == client.GetFont("courier").GetFontHandle() == 0
    assert pool.GetFrameGC().GetGC() == client.GetGC().GetGC() == 0
    assert (client.GetColorByName("red", pixel), pixel[0]) == (True, 0)
    assert client.GetListOfWindows().GetSize() == 0
    assert client.GetDefaultRoot() is client.GetRoot()


def test_only_whole_numbers_are_a_frames_size():
    assert guiplaces._whole((None, 3, True, 2.5, 4)) == [3, 4]


def test_eves_display_is_refused_as_root_refuses_it_with_no_window():
    with pytest.raises(UnsupportedFeatureError, match="ROOT is running in batch mode"):
        ROOT.TEveManager.Create()
    assert ROOT.gEve is None
    ROOT.TEveVSD.DisableTObjectStreamersForVSDStruct()


def test_how_round_a_shape_of_eves_is_holds_for_all_of_them(monkeypatch):
    from xrdroot.pyroot.core import guirecords

    monkeypatch.setattr(guirecords._EveGeoNode, "_segments", 64)
    ROOT.TEveGeoNode.SetCSGExportNSeg(80)
    assert ROOT.TEveGeoNode().GetCSGExportNSeg() == 80


def test_the_faces_of_a_solid_are_told_to_be_triangles_for_every_solid():
    assert ROOT.TGLFaceSet.GetEnforceTriangles() is False
    ROOT.TGLFaceSet.SetEnforceTriangles(True)
    assert ROOT.TGLFaceSet.GetEnforceTriangles() is True
    ROOT.TGLFaceSet.SetEnforceTriangles(False)


def test_the_systems_answers_of_libraries_and_signals():
    assert ROOT.gSystem.GetSoExt() == "so"
    assert ROOT.gSystem.IgnoreSignal(ROOT.kSigSegmentationViolation, True) is None


def test_a_function_of_pythons_is_dispatched_to():
    """As ``gui_simple.py`` connects a button, and as a canvas tells one it was changed."""
    told = []
    dispatcher = ROOT.TPyDispatcher(lambda *given: told.append(given))
    ROOT.TGTextButton(_frame(), "&Draw", 10).Connect(
        "Clicked()", "TPyDispatcher", dispatcher, "Dispatch()"
    )
    canvas = ROOT.TCanvas("sends", "", 100, 100)
    assert canvas.Connect("Modified()", "TPyDispatcher", dispatcher, "Dispatch()")
    canvas.Emit("Modified()")
    dispatcher.Dispatch(3, "x")
    assert told[-2:] == [(), (3, "x")]


def test_a_hot_string_is_read_as_text():
    hot = ROOT.TGHotString("E&xit")
    assert (hot.GetString(), hot.Data(), hot.GetLength()) == ("Exit", "Exit", 4)


def test_a_pixmap_and_the_picture_made_of_it_are_what_roots_batch_mode_has(capfd):
    run(DATA / "guipixmaps.C")
    printed = capfd.readouterr()
    assert printed.out == (DATA / "guipixmaps.txt").read_text()
    assert "Warning in <TASImage::GetMask>: No image" in printed.err


def test_a_pixmap_of_no_picture_is_refused():
    """ROOT reads through a null pointer there, and stops."""
    with pytest.raises(ValueError, match="no picture to make a pixmap of"):
        ROOT.TImage.Create().GetPixmap()


def test_the_client_frees_a_picture_of_its_pools_and_of_no_other():
    client = ROOT.TGClient()
    pool = client.GetPicturePool()
    ours = pool.GetPicture("ours", 0, 0)
    client.FreePicture(None)
    client.FreePicture(ROOT.TGClient().GetPicturePool().GetPicture("ours", 0, 0))
    assert client.GetPicture("ours__1x1") is ours
    client.FreePicture(ours)
    client.FreePicture(ours)
    assert client.GetPicture("ours__1x1") is None


def test_an_item_told_nothing_says_so_and_no_item_is_no_matter():
    tree = ROOT.TGListTree()
    item = tree.AddItem(None, "one")
    assert (item.GetUserData(), item.GetTipText(), item.GetTipTextLength()) == (None, "", 0)
    item.SetUserData(tree)
    assert item.GetUserData() is tree
    tree.OpenItem(None)
    tree.CloseItem(None)
    tree.SetToolTipItem(None, "lost")
    assert not item.IsOpen()


def test_a_recorded_widget_keeps_what_it_is_given_and_answers_with_it():
    """Nothing is drawn: a size asked for is the size, what is set is what is got."""
    from xrdroot.pyroot.core.guirecords import _Widget

    widget = _Widget()
    widget.SetSize(30, 20)
    assert (widget.GetWidth(), widget.GetHeight()) == (30, 20)
    widget._asked("SetNdivisions", 5)
    widget._asked("SetLimits", 1, 9)
    assert (widget._asked("GetNdivisions"), widget._asked("GetLimits")) == (5, (1, 9))
    assert widget._asked("GetForeground") == 0  # a screen's, and there is none
    with pytest.raises(UnsupportedFeatureError, match="nothing has set this"):
        widget._asked("GetSpacing")
