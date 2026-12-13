"""Where ROOT's frames go and how big they are, with its own batch run to say so.

``data/guilayout.C`` lays out every widget and every layout manager that is modelled here and
prints where each frame came to be; ``data/guilayout.txt`` is what ROOT 6.40.04 printed. Batch
mode measures any text as five pixels wide, so the numbers are the same on any machine.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui.plaintext import block
from xrdroot.gui.tree import node_of
from xrdroot.pycint import run

DATA = Path(__file__).parent / "data"


def _window(width=100, height=80, options=ROOT.kVerticalFrame):
    return ROOT.TGMainFrame(ROOT.gClient.GetRoot(), width, height, options)


def _at(frame):
    return frame.GetX(), frame.GetY(), frame.GetWidth(), frame.GetHeight()


def test_every_frame_is_where_root_puts_it_and_as_big(capsys):
    run(DATA / "guilayout.C")
    assert capsys.readouterr().out == (DATA / "guilayout.txt").read_text()


def test_every_widget_says_what_roots_says_of_the_parts_it_is_made_of(capsys):
    run(DATA / "guiparts.C")
    assert capsys.readouterr().out == (DATA / "guiparts.txt").read_text()


def test_a_grid_of_no_rows_and_no_columns_is_refused():
    """ROOT divides by nothing there, and stops."""
    with pytest.raises(ValueError, match="by its rows or by its columns"):
        ROOT.TGMatrixLayout(_window(), 0, 0)


def test_a_table_says_which_of_its_hints_are_wrong(capfd):
    """``TGTableLayout::CheckSanity``, whose complaints ROOT writes to the error stream."""
    window = _window()
    window.SetLayoutManager(ROOT.TGTableLayout(window, 2, 2))
    window.AddFrame(ROOT.TGFrame(window, 10, 10), ROOT.TGTableLayoutHints(1, 1, 2, 1))
    window.Layout()
    told = capfd.readouterr().err
    assert "AttachLeft == AttachRight" in told
    assert "AttachTop > AttachBottom" in told
    assert "AttachTop illegal value: 2" in told
    assert "errors in 2 x 2 table" in told


def test_a_table_wants_hints_of_its_own_kind(capfd):
    window = _window()
    window.SetLayoutManager(ROOT.TGTableLayout(window, 2, 2))
    window.AddFrame(ROOT.TGFrame(window, 10, 10), ROOT.TGLayoutHints())
    window.Layout()
    assert "didn't get TGTableLayoutHints" in capfd.readouterr().err


def test_a_frame_asked_for_no_layout_manager_says_so_and_keeps_its_own(capfd):
    window = _window()
    held = window.GetLayoutManager()
    window.SetLayoutManager(None)
    assert window.GetLayoutManager() is held
    assert "no layout manager specified" in capfd.readouterr().err


def test_a_picture_of_a_window_is_the_size_the_macro_meant():
    """Batch mode's letters are five pixels wide: what is drawn here has real ones."""
    window = _window(300, 200)
    window.AddFrame(ROOT.TGTextButton(window, "&Press me"))
    window.Resize(window.GetDefaultSize())
    assert _at(window)[2:] != (300, 200)
    assert (node_of(window).width, node_of(window).height) == (300, 200)


def test_a_class_that_is_no_tqobject_sends_its_signals_through_a_sender(capfd):
    """As ``RQ_OBJECT`` in a class of a macro's does, with a ``TQObjSender`` in it."""

    class Frame:
        def Created(self):
            sender.Emit("Created()")

        def Welcome(self):
            told.append("welcome")

    told, frame, sender = [], Frame(), ROOT.TQObjSender()
    sender.SetSender(frame)
    sender.SetSenderClassName("Frame")
    assert sender.GetSender() is frame
    assert sender.GetSenderClassName() == "Frame"
    assert sender.Connect("Created()", "Frame", frame, "Welcome()")
    frame.Created()
    assert told == ["welcome"]
    assert not sender.Connect("Gone()", "Frame", frame, "Welcome()")
    assert "signal Frame::Gone() does not exist" in capfd.readouterr().err


def test_an_element_may_be_made_before_there_is_a_frame_for_it():
    assert ROOT.TGFrameElement().fFrame is None


def test_a_canvas_with_nothing_in_it_says_so_where_roots_does(capfd):
    canvas = ROOT.TGCanvas(_window(), 60, 50)
    canvas.AddFrame(ROOT.TGFrame(canvas, 10, 10))
    canvas.MapSubwindows()
    canvas.Layout()
    told = capfd.readouterr().err
    for member in ("AddFrame", "MapSubwindows", "Layout"):
        assert f"<TGCanvas::{member}>: no canvas container set yet" in told
    assert canvas.GetContainer() is None


def test_a_view_whose_own_parts_are_not_made_here_holds_its_frames_quietly(capfd):
    """ROOT's would have made what scrolls itself, so it has nothing to complain of."""
    windows = ROOT.TGMdiMainFrame(_window())
    windows.AddFrame(ROOT.TGFrame(windows, 10, 10))
    windows.MapSubwindows()
    windows.Layout()
    ROOT.TRootEmbeddedCanvas("pad", _window(), 80, 60).MapSubwindows()
    assert capfd.readouterr().err == ""


def test_what_holds_others_hands_back_the_frame_it_puts_them_in():
    window = _window()
    for made in (ROOT.TGTab(window), ROOT.TGListBox(window), ROOT.TGDockableFrame(window)):
        assert made.GetContainer() is made.GetContainer()
    box = ROOT.TGListBox(window)
    assert box.GetViewPort().GetContainer() is box.GetContainer()


def test_a_dock_on_the_desktop_folds_with_nothing_around_it_to_lay_out():
    dock = ROOT.TGDockableFrame(ROOT.gClient.GetRoot())
    dock.HideContainer()
    assert dock.IsHidden()
    dock.ShowContainer()
    assert not dock.IsHidden()


def test_the_open_page_of_a_shutter_stays_open_when_another_goes():
    shutter = ROOT.TGShutter(_window())
    first = shutter.AddPage("one")
    shutter.AddPage("two")
    shutter.RemoveItem("two")
    assert shutter.GetSelectedItem() is first


def test_a_manager_may_be_told_that_its_frames_have_moved():
    manager = _window().GetLayoutManager()
    manager.SetModified(False)
    assert not manager.IsModified()


def test_a_frame_across_several_cells_that_may_not_shrink_keeps_them_all():
    """Two that may shrink beside one across them both that may not: both stay as they are."""
    window = _window(30, 60)
    window.SetLayoutManager(ROOT.TGTableLayout(window, 2, 2, False, 0))
    across = ROOT.TGFrame(window, 60, 10)
    window.AddFrame(across, ROOT.TGTableLayoutHints(0, 2, 0, 1, ROOT.kLHintsFillX))
    window.Layout()
    assert _at(across)[2] == 60


def test_a_tab_and_a_bell_are_wider_than_a_letter():
    """A character with no picture is written out, as ``\\a`` or as ``\\x01``."""
    assert block("a") == (5, 10)
    assert block("\a") == (10, 10)
    assert block("\x01") == (20, 10)


def test_a_window_with_one_of_eves_frames_in_it_is_not_listed():
    """Their sizes are not known here, so every place after them would be wrong."""
    window = _window()
    window.AddFrame(ROOT.TEveWindowFrame())
    with pytest.raises(UnsupportedFeatureError, match="TGMainFrame::Print"):
        window.Print()


def test_a_list_is_drawn_from_further_on_and_its_frame_stays_where_it_is():
    box = ROOT.TGListBox(_window())
    box.GetViewPort().SetVPos(-5)
    assert (box.GetViewPort().GetVPos(), box.GetContainer().GetY()) == (-5, 0)


def test_the_menu_of_the_windows_in_a_window_is_made_once():
    windows = ROOT.TGMdiMainFrame(_window())
    assert windows.GetWinListMenu() is windows.GetWinListMenu()
