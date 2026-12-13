"""``TBrowser`` opening ROOT's window, and every part of it used as a person uses it.

Outside batch mode ``new TBrowser`` opens a ``TRootBrowser``: *Files* on the left,
``Canvas_1`` and ``Editor 1`` on the right, *Command* underneath, as ROOT 6.40
opens it with ``Browser.Options: FCEI``. These tests open it offscreen and do
what a person does - double click a file, a key, a leaf; type a line; choose a
menu entry; right click a histogram - and check what ROOT's browser does: the
tree it shows, what is drawn and where, the status bar, the tabs and the menus.
"""

from __future__ import annotations

import gc
import os
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

import xrdroot.pyroot as ROOT
from xrdroot.gui.browser import qt
from xrdroot.gui.browser.listtree import kButton3
from xrdroot.pyroot.graphics import browserframes, filebrowser, mimes, rootbrowser
from xrdroot.pyroot.graphics.browser import TBrowser
from xrdroot.pyroot.graphics.rootbrowser import (
    HELP,
    TBrowserPlugin,
    TRootBrowser,
    kBottom,
    kBrowse,
    kClone,
    kCloseTab,
    kCloseWindow,
    kExecPluginCmd,
    kExecPluginMacro,
    kLeft,
    kNewCanvas,
    kNewEditor,
    kOpenFile,
    kQuitRoot,
    kRight,
)


def pump(times: int = 5) -> None:
    for _ in range(times):
        qt.process_events()
        time.sleep(0.01)


@pytest.fixture(scope="module")
def small(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A working directory with a file laid out as ``hsimple.root`` and files of each kind."""
    here = tmp_path_factory.mktemp("browsing")
    written = ROOT.TFile(str(here / "small.root"), "RECREATE")
    hpx = ROOT.TH1F("hpx", "This is the px distribution", 40, -4, 4)
    hpxpy = ROOT.TH2F("hpxpy", "py vs px", 20, -4, 4, 20, -4, 4)
    hprof = ROOT.TProfile("hprof", "Profile of pz versus px", 20, -4, 4)
    ntuple = ROOT.TNtuple("ntuple", "Demo ntuple", "px:py:pz")
    random = ROOT.TRandom3(2)
    for _ in range(300):
        x, y = random.Gaus(), random.Gaus()
        hpx.Fill(x)
        hpxpy.Fill(x, y)
        hprof.Fill(x, x * x + y * y)
        ntuple.Fill(x, y, x * x + y * y)
    written.Write()
    written.Close()
    (here / "notes.txt").write_text("some notes\n", encoding="utf-8")
    (here / "mark.C").write_text(
        f'void mark() {{ FILE *f = fopen("{here / "marked"}", "w"); fclose(f); }}\n',
        encoding="utf-8",
    )
    (here / "picture.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 64)
    (here / ".hidden").write_text("", encoding="utf-8")
    (here / "inside").mkdir()
    (here / "binary.dat").write_bytes(b"\0\1\2" * 100)
    return here


@pytest.fixture
def live(small: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """A browser window open in ``small``'s directory, closed and forgotten afterwards."""
    monkeypatch.chdir(small)
    # The temporary directory's parents can hold a hundred thousand entries; ROOT's own
    # setting for a slow disk lists only the working directory, as these tests need.
    ROOT.gEnv.SetValue("Browser.ExpandDirectories", "no")
    ROOT.gROOT.SetBatch(False)
    opened_file = ROOT.TFile.Open(str(small / "small.root"))
    browser = TBrowser("b", "ROOT Object Browser")
    window = browser.GetBrowserImp()
    for asked in ("ask_text", "ask_open_file", "ask_save_file"):
        monkeypatch.setattr(window, asked, lambda *_: "")
    monkeypatch.setattr(window, "show_help", lambda title, text: None)
    window.GetActBrowser().ask_text = lambda *_: None
    pump()
    yield browser, window, window.GetActBrowser()
    opened_file.Close()
    _forget_everything()


def _forget_everything() -> None:
    """Every window, browser, canvas and file a test left closed, and the session as it was."""
    for open_window in list(qt.OPEN):
        open_window.CloseWindow()
    for listed in list(ROOT.gROOT.GetListOfBrowsers()):
        ROOT.gROOT.GetListOfBrowsers().Remove(listed)
    for canvas in list(ROOT.gROOT.GetListOfCanvases()):
        canvas.Close()
    for left_open in list(ROOT.gROOT.GetListOfFiles()):  # a failed test's files, closed too
        left_open.Close()
    ROOT.gROOT.SetBatch(True)
    ROOT.gROOT.SetDefCanvasName()
    ROOT.gEnv.SetValue("Browser.ExpandDirectories", "yes")
    ROOT.gROOT.cd()


def _files_item(tree: Any) -> Any:
    return tree.FindChildByName(None, "ROOT Files")


def _file_open(file_browser: Any) -> Any:
    """The test file's entry under *ROOT Files*, double clicked open."""
    holder = _files_item(file_browser.fListTree)
    item = next(child for child in holder._children if child.GetText().endswith("small.root"))
    file_browser.DoubleClicked(item, 1)
    return item


# -- opening ------------------------------------------------------------------------------


def test_a_browser_opens_roots_window_with_files_a_canvas_an_editor_and_a_prompt(
    live: Any, small: Path
) -> None:
    browser, window, files = live
    frame = window.frame
    titles = [[frame.GetTabTitle(where, i) for i in range(frame.GetNumberOfTabs(where))]
              for where in (kLeft, kRight, kBottom)]  # fmt: skip
    assert titles == [["Files"], ["Canvas_1", "Editor 1"], ["Command"]]
    assert frame.menu_titles() == ["Browser", "File", "Edit", "View", "Options", "Tools", "Help"]
    assert (window.ClassName(), browser.IsWeb(), window.IsWebGUI()) == ("TRootBrowser", 0, 0)
    assert (browser in ROOT.gROOT.GetListOfBrowsers(), ROOT.gROOT.GetDefCanvasName()) == (
        True, "Canvas_1")  # fmt: skip
    assert [p.GetName() for p in window.fPlugins] == ["Files", "Canvas_1", "Editor 1", "Command"]
    assert window.fNbInitPlugins == 4
    parts = (window.GetActBrowser(), window.GetMainFrame(), window.GetBrowser())
    assert parts == (files, frame, browser)


def test_the_files_tab_starts_with_root_the_files_and_the_working_directory_listed(
    live: Any, small: Path
) -> None:
    _browser, window, files = live
    tops = files.fListTree.top_items()
    assert [(top.GetText(), _class_of(top)) for top in tops] == [
        ("root", "TFolder"), ("ROOT Files", "TList"), ("/", "-")]  # fmt: skip
    # a file is listed by the name it was opened with - here its whole path - as ROOT lists it
    assert files.fListTree.FindChildByName(_files_item(files.fListTree), str(small / "small.root"))
    assert files.fListTree.GetSelected() is _files_item(files.fListTree)  # as ROOT leaves it
    shown = files.fCurrentDir
    assert shown.GetText() == os.path.basename(os.getcwd())
    assert {child.GetText() for child in shown._children} >= {"inside", "small.root", "mark.C"}
    assert ".hidden" not in {child.GetText() for child in shown._children}
    assert (window.GetTab(kLeft), window.GetTab(7)) == (window.frame.tabs[kLeft], None)
    assert [window.GetTabLeft(), window.GetTabRight(), window.GetTabBottom()] == list(
        window.frame.tabs
    )


def _class_of(item: Any) -> str:
    """The class of what an entry stands for, or ``-`` for a directory on disk."""
    data = item.GetUserData()
    return "-" if data is None else str(data.ClassName())


def test_the_working_directory_is_reached_by_opening_and_listing_each_directory_above_it(
    live: Any,
) -> None:
    _browser, _window, files = live
    ROOT.gEnv.SetValue("Browser.ExpandDirectories", "yes")
    tests = Path(__file__).resolve().parent
    files.GotoDir(str(tests))
    shown = files.fListTree.GetSelected()
    assert shown.GetText() == "tests" and files.FullPathName(shown) == str(tests)
    above = shown.GetParent()
    assert above.IsOpen() and "src" in {child.GetText() for child in above._children}
    files.fRootDir = None
    files.GotoDir(str(tests))


def _first_two(pad: Any) -> list[str]:
    """What a painted pad lists first, as ROOT does: its frame, and then what was drawn."""
    return [obj.GetName() for obj in list(pad.GetListOfPrimitives())[:2]]


def test_a_file_opened_shows_its_keys_and_a_histogram_double_clicked_is_drawn_on_canvas_1(
    live: Any,
) -> None:
    _browser, window, files = live
    item = _file_open(files)
    assert [child.GetText() for child in item._children] == ["hpx;1", "hpxpy;1", "hprof;1",
                                                             "ntuple;1"]  # fmt: skip
    assert {child.GetUserData().ClassName() for child in item._children} == {"TKey"}
    window.frame.SetTab(kRight, 1)
    files.DoubleClicked(files.fListTree.FindChildByName(item, "hpx;1"), 1)
    assert ROOT.gPad.GetName() == "Canvas_1"
    assert _first_two(ROOT.gPad) == ["TFrame", "hpx"]
    assert window.frame.GetCurrent(kRight) == 0  # the canvas drawn on is brought forward
    files.panel.SetDrawOption("colz")
    files.DoubleClicked(files.fListTree.FindChildByName(item, "hpxpy;1"), 1)
    assert window.GetDrawOption() == "colz" and ROOT.gPad.primitives[0][1] == "colz"


def test_an_ntuple_opens_to_its_leaves_and_a_leaf_double_clicked_is_drawn_from_its_tree(
    live: Any,
) -> None:
    _browser, _window, files = live
    item = _file_open(files)
    ntuple = files.fListTree.FindChildByName(item, "ntuple;1")
    files.DoubleClicked(ntuple, 1)
    assert [(c.GetText(), c.GetUserData().ClassName()) for c in ntuple._children] == [
        ("px", "TLeafF"), ("py", "TLeafF"), ("pz", "TLeafF")]  # fmt: skip
    files.DoubleClicked(ntuple._children[0], 1)
    assert _first_two(ROOT.gPad) == ["TFrame", "htemp"]


def test_a_click_reads_the_keys_object_and_a_right_click_shows_its_menu(live: Any) -> None:
    _browser, window, files = live
    item = _file_open(files)
    key = files.fListTree.FindChildByName(item, "hprof;1")
    files.Clicked(key, 1, 0, 0)
    assert files.fListLevel is key
    files.Clicked(key, kButton3, 10, 10)
    assert window.context_menu.GetSelectedObject().ClassName() == "TProfile"
    titles = [action.text() for action in window.context_menu.menu.actions()]
    assert titles[0] == "TProfile::hprof" and "Rebin..." in titles
    window.context_menu.menu.close()
    files.DoubleClicked(files.fListTree.FindChildByName(item, "ntuple;1"), 1)
    leaf = files.fListTree.FindChildByName(files.fListTree.FindChildByName(item, "ntuple;1"), "py")
    files.Clicked(leaf, 1, 0, 0)
    assert ROOT.gDirectory.GetName().endswith("small.root")


def test_the_file_system_lists_directories_and_files_and_right_clicks_them(
    live: Any, small: Path
) -> None:
    _browser, window, files = live
    here = files.fCurrentDir
    inside = files.fListTree.FindChildByName(here, "inside")
    files.Clicked(inside, kButton3, 0, 0)
    assert window.context_menu.GetSelectedObject().ClassName() == "TSystemDirectory"
    notes = files.fListTree.FindChildByName(here, "notes.txt")
    assert notes.GetUserData().GetName() == f"file://{small / 'notes.txt'}\r\n"
    assert notes.GetTipText().startswith("notes.txt\nSize: 11\n")
    files.Clicked(notes, kButton3, 0, 0)
    assert window.context_menu.GetSelectedObject().ClassName() == "TSystemFile"
    assert files.fCurrentDir is here
    files.Clicked(notes, 1, 0, 0)
    window.context_menu.menu.close()
    files.DoubleClicked(inside, 1)
    assert files.fCurrentDir is inside


def test_a_path_that_has_gone_is_neither_clicked_nor_opened(live: Any, small: Path) -> None:
    _browser, _window, files = live
    here = files.fCurrentDir
    ghost = files.fListTree.AddItem(here, "ghost.txt", None)
    files.Clicked(ghost, 1, 0, 0)
    files.DoubleClicked(ghost, 1)
    assert files.fCurrentDir is here


def test_a_root_file_double_clicked_on_disk_is_opened_and_listed(live: Any, small: Path) -> None:
    _browser, _window, files = live
    here = files.fCurrentDir
    on_disk = files.fListTree.FindChildByName(here, "small.root")
    files.DoubleClicked(on_disk, 1)
    assert on_disk.GetUserData().ClassName() == "TFile"
    assert next(child.GetText() for child in on_disk._children) == "hpx;1"


def test_a_root_file_not_yet_open_is_opened_by_the_interpreters_line(
    live: Any, small: Path
) -> None:
    _browser, _window, _files = live
    import shutil

    shutil.copy(small / "small.root", small / "copy.root")
    try:
        opened = filebrowser._open_file_named(str(small / "copy.root"))
        assert opened is not None and opened.GetName().endswith("copy.root")
        opened.Close()
    finally:
        (small / "copy.root").unlink()


def test_a_file_that_will_not_open_is_reported(
    live: Any, small: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _browser, _window, files = live
    monkeypatch.setattr(ROOT.gROOT, "ProcessLine", lambda line: None)
    assert filebrowser._open_file_named(str(small / "notes.root")) is None
    assert "cannot open" in capsys.readouterr().err
    here = files.fCurrentDir
    item = files.fListTree.AddItem(here, "notes.root", None)
    (small / "notes.root").write_text("", encoding="utf-8")
    try:
        files.DoubleClicked(item, 1)
        assert item.GetUserData() is None
    finally:
        (small / "notes.root").unlink()


def test_a_text_file_goes_into_the_editor_in_front_and_a_macro_is_run(
    live: Any, small: Path
) -> None:
    _browser, window, files = live
    here = files.fCurrentDir
    window.frame.SetTab(kRight, 1)
    files.DoubleClicked(files.fListTree.FindChildByName(here, "notes.txt"), 1)
    assert window.current_editor().GetText() == "some notes\n"
    files.DoubleClicked(files.fListTree.FindChildByName(here, "mark.C"), 1)
    assert (small / "marked").exists()
    window.frame.SetTab(kRight, 0)
    files.DoubleClicked(files.fListTree.FindChildByName(here, "notes.txt"), 1)
    files.DoubleClicked(files.fListTree.FindChildByName(here, "binary.dat"), 1)


def test_a_shell_action_runs_in_the_files_directory(
    live: Any, small: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _browser, _window, files = live
    monkeypatch.setattr(mimes, "action", lambda name: "!touch shelled")
    assert files.XXExecuteDefaultAction(ROOT.TSystemFile("x", str(small))) == 0
    assert (small / "shelled").exists()
    monkeypatch.setattr(mimes, "action", lambda name: None)
    assert files.XXExecuteDefaultAction(ROOT.TSystemFile("x", str(small))) == 0


def test_an_action_line_from_the_mime_table_is_run_by_the_interpreter(
    live: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _browser, _window, files = live
    ran: list[str] = []
    monkeypatch.setattr(ROOT.gROOT, "ProcessLine", lambda line: ran.append(line))
    monkeypatch.setattr(mimes, "action", lambda name: "->Something(%s)")
    files._act(ROOT.TNamed("named", ""))
    monkeypatch.setattr(mimes, "action", lambda name: ".Print()")
    files._act(ROOT.TNamed("other", ""))
    assert ran == ["->Something(named)", "other.Print()"]


def test_the_filter_box_chooses_the_files_and_the_filter_button_an_objects_entries(
    live: Any,
) -> None:
    _browser, _window, files = live
    here = files.fCurrentDir
    files.ApplyFilter(2)
    names = {child.GetText() for child in here._children}
    assert "small.root" in names and "notes.txt" not in names and "inside" in names
    files.panel.file_type.setEditText("*.txt")
    files.ApplyFilter(-1)
    assert "notes.txt" in {child.GetText() for child in here._children}
    files.ApplyFilter(0)
    item = _file_open(files)
    files.fListLevel = item
    files.ask_text = lambda *_: "hp*"
    files.RequestFilter()  # ROOT's filter narrows what an object browses into its entry
    assert [child.GetText() for child in item._children] == ["hpx;1", "hpxpy;1", "hprof;1"]
    assert files.panel.filter_button.isChecked()
    assert "Showing only 'hp*'" in files.panel.filter_button.toolTip()
    files.Clicked(item, 1, 0, 0)
    assert files.panel.filter_button.isChecked()
    files.ask_text = lambda *_: None
    files.RequestFilter()
    files.ask_text = lambda *_: "*"
    files.RequestFilter()
    assert "ntuple;1" in [child.GetText() for child in item._children]
    assert not files.panel.filter_button.isChecked()
    files.fListLevel = None
    files.RequestFilter()
    files.fCurrentDir = files.fRootDir = None
    files.ApplyFilter(0)


def test_the_sort_button_sorts_a_level_and_puts_it_back(live: Any) -> None:
    _browser, _window, files = live
    item = _file_open(files)
    files.fListLevel = item._children[0]  # an entry with no children: its level is sorted
    files.ToggleSort()
    assert [c.GetText() for c in item._children] == ["hprof;1", "hpx;1", "hpxpy;1", "ntuple;1"]
    assert files.CheckSorted(item) and files.panel.sort_button.isChecked()
    files.fListLevel = item
    files.ToggleSort()
    assert not files.CheckSorted(item) and not files.panel.sort_button.isChecked()
    files.fListLevel = None
    files.ToggleSort()


def test_many_keys_are_grouped_as_root_groups_them(live: Any) -> None:
    _browser, _window, files = live
    files.fGroupSize = 2
    files.fNKeys = 5
    files.fCnt = 0
    holder = files.fListTree.AddItem(None, "grouped")
    for name in "abcde":
        files.AddKey(holder, ROOT.TKey(name, "", "TH1F"), f"{name};1")
    assert [group.GetText() for group in holder._children] == ["a;1-c;1", "c;1-e;1", "e;1-e;1"]
    files.AddKey(None, ROOT.TKey("x", "", "TH1F"))


def test_refreshing_drops_closed_files_and_files_gone_from_disk(live: Any, small: Path) -> None:
    _browser, window, files = live
    here = files.fCurrentDir
    files.DoubleClicked(files.fListTree.FindChildByName(here, "small.root"), 1)  # now a TFile
    (small / "temporary.txt").write_text("", encoding="utf-8")
    files.fCurrentDir = here
    files.Update()
    assert files.fListTree.FindChildByName(here, "temporary.txt") is not None
    (small / "temporary.txt").unlink()
    extra = ROOT.TFile(str(small / "extra.root"), "RECREATE")
    files.Update()
    assert files.fListTree.FindChildByName(here, "temporary.txt") is None
    extra_name = str(small / "extra.root")
    assert files.fListTree.FindChildByName(_files_item(files.fListTree), extra_name)
    extra.Close()
    (small / "extra.root").unlink()
    files.Update()
    assert files.fListTree.FindChildByName(_files_item(files.fListTree), extra_name) is None
    window.Refresh()
    pump()
    time.sleep(0.25)
    pump()
    files.fCurrentDir = files.fRootDir = None
    files.Update()


def test_an_object_removed_leaves_every_entry_it_had(live: Any) -> None:
    browser, _window, files = live
    named = ROOT.TNamed("gone", "")
    browser.Add(named)
    browser.Add(named, "again")
    browser.RecursiveRemove(named)
    assert files.fListTree.FindItemByObj(files.fListTree.GetFirstItem(), named) is None
    assert browser.GetRefreshFlag()
    browser.RecursiveRemove(None)


def test_checkboxes_are_put_on_ticked_and_heard(live: Any) -> None:
    browser, window, files = live
    named = ROOT.TNamed("boxed", "")
    heard: list[Any] = []
    window.Connect("Checked(TObject*,Bool_t)", lambda obj, on: heard.append((obj, on)))
    browser.Add(named, "boxed", 1)
    item = files.fListTree.FindItemByObj(files.fListTree.GetFirstItem(), named)
    assert item.HasCheckBox() and item.IsChecked()
    browser.CheckObjectItem(named, False)
    assert not item.IsChecked()
    browser.AddCheckBox(named, True)
    assert item.IsChecked() and heard == []
    item.qt.setCheckState(0, Qt.CheckState.Unchecked)
    assert heard == [(named, False)]
    browser.RemoveCheckBox(named)
    assert not item.HasCheckBox()
    browser.Add(None)
    browser.CheckObjectItem(ROOT.TNamed("not there", ""), True)


# -- the menus ----------------------------------------------------------------------------


def test_every_browser_menu_command_does_what_roots_does(
    live: Any, small: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser, window, _files = live
    frame = window.frame
    shown: list[str] = []
    window.show_help = lambda title, text: shown.append(title)
    for which in HELP:
        window.HandleMenu(which)
    assert shown[0] == "About ROOT..." and len(shown) == len(HELP)
    window.HandleMenu(kNewCanvas)
    window.HandleMenu(kNewEditor)
    assert [frame.GetTabTitle(kRight, i) for i in range(4)] == [
        "Canvas_1", "Editor 1", "Canvas_1_n2", "Editor 2"]  # fmt: skip
    assert frame.menu_titles()[:5] == ["Browser", "File", "Edit", "Search", "Tools"]
    window.ask_open_file = lambda kinds: str(small / "small.root")
    window.HandleMenu(kOpenFile)
    macro = small / "plugin.C"
    macro.write_text('void plugin() { new TCanvas("from_plugin", "", 300, 200); }\n',
                     encoding="utf-8")  # fmt: skip
    window.ask_open_file = lambda kinds: str(macro)
    window.HandleMenu(kExecPluginMacro)
    assert frame.GetTabTitle(kRight, frame.GetCurrent(kRight)) == "from_plugin"
    window.ask_text = lambda *_: "new TGLSAViewer(gClient->GetRoot(), 0);"
    window.HandleMenu(kExecPluginCmd)
    window.HandleMenu(kCloseTab)
    window.ask_open_file = lambda kinds: ""
    window.ask_text = lambda *_: None
    window.HandleMenu(kOpenFile)
    window.HandleMenu(kExecPluginMacro)
    window.HandleMenu(kExecPluginCmd)
    window.HandleMenu(12345)
    cloned = window.CloneBrowser()
    assert cloned.GetBrowserImp().frame.GetNumberOfTabs(kRight) >= 4
    window.HandleMenu(kBrowse)
    window.HandleMenu(kClone)
    assert ROOT.gROOT.GetListOfBrowsers().GetSize() == 4
    ended: list[int] = []
    window.terminate = ended.append
    window.HandleMenu(kQuitRoot)
    assert ended == [0] and browser.GetBrowserImp() is None
    window.HandleMenu(kCloseWindow)


def test_a_failing_menu_command_is_reported_and_the_window_lives_on(
    live: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    _browser, window, _files = live

    def broken(*_: Any) -> str:
        raise OSError("the disk went away")

    window.ask_open_file = broken
    window.HandleMenu(kOpenFile)
    assert "Error in <TRootBrowser::HandleMenu>: the disk went away" in capsys.readouterr().err
    assert window.frame.is_visible()


def test_tabs_are_set_named_removed_and_closed_by_their_button(live: Any) -> None:
    _browser, window, _files = live
    window.SetTab(kRight, 1)
    assert window.current_frame().kind == "editor"
    window.SetTabTitle("renamed", kRight, 1)
    assert window.frame.GetTabTitle(kRight, 1) == "renamed"
    window.SetTabTitle("nowhere", kRight, 9)
    window.SetTab(kBottom)
    window.RemoveTab(kRight, 9)
    window.frame.tabs[kRight].tabCloseRequested.emit(1)
    assert window.frame.GetNumberOfTabs(kRight) == 1
    window.CloseTab(0)
    assert window.current_frame() is None and window.frame.menu_titles() == ["Browser", "Help"]
    window.refresh_canvases()
    assert window.current_editor() is None


def test_a_canvas_made_while_embedding_is_embedded_in_the_new_tab(live: Any) -> None:
    browser, window, _files = live
    browser.StartEmbedding(1, -1)
    ROOT.TCanvas("embedded", "", 300, 200)
    browser.StopEmbedding("Embedded")
    index = window.frame.GetCurrent(kRight)
    assert window.frame.GetTabTitle(kRight, index) == "Embedded"
    assert window.current_frame().canvas.GetName() == "embedded"
    browser.StartEmbedding(kRight, 0)
    browser.StopEmbedding()
    window.StartEmbedding(9)
    window.StopEmbedding()


def test_a_plugin_is_a_line_or_a_macro_and_nothing_without_either(
    live: Any, small: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    browser, window, _files = live
    assert browser.ExecPlugin("none", None, None) == 0
    before = window.frame.GetNumberOfTabs(kRight)
    assert browser.ExecPlugin(None, None, "1+1;", kRight) == 2  # the line's value
    assert window.frame.GetTabTitle(kRight, before) == f"Plugin {before + 2}"
    (small / "two.C").write_text("int two() { return 2; }\n", encoding="utf-8")
    browser.ExecPlugin(None, str(small / "two.C"), None, kRight)
    assert window.frame.GetTabTitle(kRight, before + 1) == "two"
    window.ExecPlugin("Files 2", None, "new TGFileBrowser(gClient->GetRoot(), 0, 200, 500);",
                      kBottom)  # fmt: skip
    window.ExecPlugin("Command 2", None, "new TGCommandPlugin(gClient->GetRoot(), 700, 300);",
                      kRight)  # fmt: skip
    window.SetTab(kRight, window.frame.GetNumberOfTabs(kRight) - 1)
    assert window.current_frame().kind == "command" and window.frame.menu_titles()[-1] == "Help"
    tabs = window.frame.GetNumberOfTabs(kRight)
    window.ExecPlugin("HTML", None, "new TGHtmlBrowser(gROOT->GetName());", kRight)
    assert capfd.readouterr().err == (
        "Error in <TRootBrowser::ExecPlugin>: new TGHtmlBrowser(gROOT->GetName()); is not "
        "available: there is no HTML browser to embed here\n")  # fmt: skip
    assert window.frame.GetNumberOfTabs(kRight) == tabs + 1  # made before the line is run


def test_the_browsers_timer_refreshes_on_the_tick_after_one_is_asked_for(
    live: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser, window, _files = live
    asked: list[str] = []
    monkeypatch.setattr(window, "Refresh", lambda force=False: asked.append("refresh"))
    browser.SetRefreshFlag(True)
    window._tick()
    assert asked == [] and not browser.GetRefreshFlag()
    window._tick()
    window._tick()
    assert asked == ["refresh"]


# -- the canvas tab -----------------------------------------------------------------------


def _drawn(live: Any, name: str) -> Any:
    _browser, window, files = live
    item = _file_open(files)
    files.DoubleClicked(files.fListTree.FindChildByName(item, f"{name};1"), 1)
    pump()
    return window.current_frame()


def test_the_canvas_tab_paints_the_pad_at_its_size_and_redraws_it_as_it_changes(
    live: Any,
) -> None:
    canvas_frame = _drawn(live, "hpx")
    width, height = canvas_frame.tab.size()
    assert (canvas_frame.canvas.GetWw(), canvas_frame.canvas.GetWh()) == (width, height)
    assert not canvas_frame.refresh_if_changed()
    canvas_frame.canvas.SetLogy(1)
    assert canvas_frame.refresh_if_changed()
    canvas_frame.browser.refresh_canvases(force=True)
    canvas_frame.auto_resize = False
    canvas_frame.render(100, 100)
    assert canvas_frame.canvas.GetWw() == width


def test_moving_over_the_canvas_says_roots_object_information_in_the_status_bar(
    live: Any,
) -> None:
    canvas_frame = _drawn(live, "hpx")
    frame = canvas_frame.browser.frame
    width, height = canvas_frame.tab.size()
    moved = QMouseEvent(QEvent.Type.MouseMove, QPointF(width / 2, height / 2),
                        QPointF(width / 2, height / 2), Qt.MouseButton.NoButton,
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)  # fmt: skip
    qt.application().sendEvent(canvas_frame.widget, moved)
    status = [frame.GetStatusText(column) for column in range(4)]
    assert status[:3] == ["This is the px distribution", "hpx",
                          f"{width // 2},{height // 2}"]  # fmt: skip
    assert status[3].startswith("(x=") and "binc=" in status[3] and "Sum=" in status[3]
    canvas_frame.EventInfo(2, 2)
    assert frame.GetStatusText(1) == "Canvas_1" and frame.GetStatusText(3).startswith("x=")
    canvas_frame.EventInfo(-1, -1)
    assert [frame.GetStatusText(column) for column in range(4)] == ["", "", "", ""]
    canvas_frame.browser.EventInfo(51, 3, 4, ROOT.TNamed("picked", "a title"))
    assert frame.GetStatusText(0) == "a title" and frame.GetStatusText(2) == "3,4"
    canvas_frame.browser.EventInfo(52, 0, 0, None)
    assert frame.GetStatusText(0) == ""


def test_object_information_is_roots_for_profiles_two_dimensions_and_log_axes() -> None:
    canvas = ROOT.TCanvas("info", "", 400, 300)
    profile = ROOT.TProfile("info_p", "", 10, 0, 10)
    profile.Fill(5.5, 2.0)
    profile.Draw()
    canvas.Update()
    assert "bine=" in browserframes.object_info(canvas, profile, 200, 150)
    surface = ROOT.TH2F("info_2", "", 10, 0, 10, 10, 0, 10)
    surface.Draw()
    canvas.Update()
    assert "biny=" in browserframes.object_info(canvas, surface, 200, 150)
    cube = ROOT.TH3F("info_3", "", 2, 0, 1, 2, 0, 1, 2, 0, 1)
    assert browserframes.object_info(canvas, cube, 200, 150).startswith("(x=")
    canvas.SetLogx(1)
    canvas.SetLogy(1)
    profile.Draw()
    canvas.Update()
    x, y = browserframes.pixel_to_user(canvas, 200, 150)
    assert x > 0 and y > 0
    graph = ROOT.TGraph(3)
    canvas.Clear()
    graph.Draw("AP")
    canvas.Update()
    assert browserframes.object_at(canvas, 200, 150) is graph
    canvas.Clear()
    ROOT.TLine(0.1, 0.1, 0.9, 0.9).Draw()
    assert browserframes.object_at(canvas, 200, 150) is canvas  # nothing with axes: the pad
    canvas.Close()


def test_a_right_click_on_the_canvas_opens_the_menu_of_what_is_under_it(live: Any) -> None:
    canvas_frame = _drawn(live, "hpx")
    width, height = canvas_frame.tab.size()
    canvas_frame._context(width // 2, height // 2, 10, 10)
    menu = canvas_frame.browser.context_menu
    assert menu.GetSelectedObject().GetName() == "hpx"
    canvas_frame._context(1, 1, 10, 10)
    assert menu.GetSelectedObject() is canvas_frame.canvas
    menu.ask_text = lambda *_: "1"
    setlog = next(a for a in menu.menu.actions() if a.text() == "SetLogy...")
    setlog.trigger()
    assert canvas_frame.canvas.GetLogy() == 1
    menu.menu.close()


def test_the_canvas_menus_save_clear_and_set_the_styles_options(
    live: Any, small: Path
) -> None:
    canvas_frame = _drawn(live, "hpx")
    frame = canvas_frame.browser.frame
    frame.find_action("File", "Save", "Canvas_1.png").trigger()
    assert (small / "Canvas_1.png").stat().st_size > 1000
    assert frame.GetStatusText(0) == "saved Canvas_1.png"
    canvas_frame.browser.ask_save_file = lambda suggested: str(small / "chosen.svg")
    frame.find_action("File", "Save As...").trigger()
    assert (small / "chosen.svg").exists()
    canvas_frame.browser.ask_save_file = lambda suggested: ""
    canvas_frame.save_as()
    from xrdroot.pyroot.graphics.style import current_style

    style = current_style()  # the session's style, which gStyle stands for
    stat = style.GetOptStat()
    frame.find_action("Options", "Statistics").trigger()
    assert style.GetOptStat() == (0 if stat else 1111)
    frame.find_action("Options", "Statistics").trigger()
    assert style.GetOptStat() == (1111 if stat else 0)
    style.SetOptStat(stat)
    title = style.GetOptTitle()
    frame.find_action("Options", "Histogram Title").trigger()
    style.SetOptTitle(title)
    fit = style.GetOptFit()
    frame.find_action("Options", "Fit Parameters").trigger()
    style.SetOptFit(fit)
    frame.find_action("Options", "Auto Resize Canvas").trigger()
    assert not canvas_frame.auto_resize
    frame.find_action("Options", "Refresh").trigger()
    frame.find_action("View", "Event Statusbar").trigger()
    assert not canvas_frame.browser.status_bar_shown()
    frame.find_action("View", "Iconify").trigger()
    frame.find_action("Edit", "Clear", "Pad").trigger()
    frame.find_action("Edit", "Clear", "Canvas").trigger()
    assert len(canvas_frame.canvas.GetListOfPrimitives()) == 0
    frame.find_action("Tools", "Start Browser").trigger()
    frame.find_action("File", "New Canvas").trigger()
    frame.find_action("File", "Open...").trigger()


# -- the editor and the prompt ------------------------------------------------------------


def test_the_editor_runs_its_macro_saved_or_from_a_file_of_its_own(
    live: Any, small: Path
) -> None:
    _browser, window, _files = live
    window.SetTab(kRight, 1)
    editor_frame = window.current_frame()
    editor = editor_frame.editor
    editor.SetText('{ new TCanvas("from_editor", "", 200, 100); }')
    editor.Execute()
    assert "from_editor" in [c.GetName() for c in ROOT.gROOT.GetListOfCanvases()]
    editor.SetText("void saved() { }\n")
    editor.SaveFile(small / "saved.C")
    editor.Execute()
    assert (small / "saved.C").read_text(encoding="utf-8") == "void saved() { }\n"
    window.ask_open_file = lambda kinds: str(small / "notes.txt")
    editor.Open()
    assert editor.GetText() == "some notes\n"
    window.ask_save_file = lambda suggested: str(small / "copied.txt")
    editor.SaveAs()
    assert (small / "copied.txt").exists()


def test_the_editor_finds_text_and_goes_to_a_line(live: Any) -> None:
    _browser, window, _files = live
    window.SetTab(kRight, 1)
    editor_frame = window.current_frame()
    editor_frame.editor.SetText("alpha\nbeta\ngamma beta\n")
    window.ask_text = lambda title, question, default: "beta"
    editor_frame.find()
    assert editor_frame.editor.text.textCursor().selectedText() == "beta"
    assert editor_frame.find_next()
    window.ask_text = lambda *_: ""
    editor_frame.find()
    window.ask_text = lambda *_: "3"
    editor_frame.goto_line()
    assert editor_frame.editor.text.textCursor().blockNumber() == 2
    window.ask_text = lambda *_: "x"
    editor_frame.goto_line()
    titles = [title for title, _entries in editor_frame.menus()]
    assert titles == ["&File", "&Edit", "&Search", "&Tools"]
    editor_frame.close()


def test_the_prompt_runs_cpp_shows_its_output_and_its_errors(live: Any) -> None:
    _browser, window, _files = live
    command = window._frames[kBottom][0]
    assert command.run("2*21") == "(int) 42\n"
    assert "Error in <TGCommandPlugin::HandleCommand>" in command.run("this is not C++")
    assert command.menus() == [] and command.close() is None


def test_the_command_tab_drives_the_canvas(live: Any) -> None:
    _browser, window, _files = live
    command = window._frames[kBottom][0].command
    command.combo.setEditText('TH1F *h = new TH1F("typed", "", 4, 0, 1); h->Draw();')
    command.HandleCommand()
    assert _first_two(ROOT.gPad) == ["TFrame", "typed"]


# -- TBrowser and the window together -----------------------------------------------------


def test_tbrowser_answers_through_its_window(live: Any) -> None:
    browser, window, files = live
    assert browser.GetContextMenu() is window.context_menu
    assert browser.Show() == ""
    browser.Iconify()
    browser.SetStatusText("from TBrowser", 2)
    assert window.GetStatusText(2) == "from TBrowser"
    browser.SetDrawOption("box")  # ROOT's TBrowserImp keeps no option: the box decides
    assert browser.GetDrawOption() == ""
    named = ROOT.TNamed("looked_at", "")
    browser.BrowseObject(named)
    browser.Browse(ROOT.TNamed("also_looked_at", ""))
    tops = [top.GetText() for top in files.fListTree.top_items()]
    assert "looked_at" in tops and "also_looked_at" in tops
    heard: list[Any] = []
    window.Connect("ExecuteDefaultAction(TObject*)", heard.append)
    browser.ExecuteDefaultAction(named)
    assert heard == [named]
    browser.Refresh()
    browser.Draw()


def test_a_browser_on_one_object_starts_with_it_and_takes_roots_sizes(live: Any) -> None:
    del live
    named = ROOT.TFolder("started_on", "")
    browser = TBrowser("on", named, "on an object", 600, 400)
    window = browser.GetBrowserImp()
    assert window.frame.window.size().width() == 600
    tree = window.GetActBrowser().fListTree
    assert tree.top_items()[0].GetUserData() is named  # first, at the top, as ROOT adds it
    placed = TBrowser("placed", "placed", 10, 20, 640, 420)
    assert placed.GetBrowserImp().frame.window.size().width() == 640


def test_a_closed_window_leaves_the_browser_without_one_and_draw_opens_another(live: Any) -> None:
    browser, window, _files = live
    window.frame.window.close()
    pump()
    assert browser.GetBrowserImp() is None and window not in qt.OPEN
    browser.Draw()
    assert browser.GetBrowserImp().frame.is_visible()
    browser.Destructor()
    assert browser not in ROOT.gROOT.GetListOfBrowsers()
    browser.Destructor()


def test_a_root_browser_made_in_batch_records_what_is_asked_and_opens_nothing(live: Any) -> None:
    del live
    ROOT.gROOT.SetBatch(True)
    recorded = TRootBrowser(None, "recorded")
    assert recorded.frame is None
    recorded.Show()
    recorded.Iconify()
    recorded.SetStatusText("x", 0)
    assert (recorded.GetStatusText(), recorded.GetDrawOption()) == ("", "")
    recorded.Add(ROOT.TNamed("x", ""))
    recorded.BrowseObj(ROOT.TNamed("y", ""))
    recorded.RecursiveRemove(ROOT.TNamed("z", ""))
    recorded.Refresh()
    assert recorded.ExecPlugin("p", None, "1;") == 1
    for call in (lambda: recorded.SetTab(kRight, 0), lambda: recorded.SetTabTitle("t"),
                 lambda: recorded.RemoveTab(kRight, 0), recorded.SwitchMenus,
                 lambda: recorded.StartEmbedding(kRight), recorded.StopEmbedding,
                 recorded.PadModified):  # fmt: skip
        call()
    answers = (recorded.current_frame(), recorded.GetTab(kRight),
               recorded.ContextMenu(0, 0, None), recorded.status_bar_shown())  # fmt: skip
    assert answers == (None, None, None, False)
    recorded.Close()
    assert (recorded.calls[-1], recorded.visible) == ("Close", False)


def test_a_root_browser_made_directly_opens_with_the_plugins_and_place_it_is_given(
    live: Any,
) -> None:
    del live
    direct = TRootBrowser(None, "direct", 10, 10, 500, 300, "FI", True)
    assert direct.frame.GetNumberOfTabs(kRight) == 0
    assert direct.frame.is_visible()
    hidden = TRootBrowser(None, "hidden", 500, 300, "", False)
    assert not hidden.frame.is_visible()
    hidden.Add(ROOT.TNamed("s", ""))
    plugin = TBrowserPlugin("p", "cmd")
    plugin.SetTab(kBottom)
    plugin.SetSubTab(2)
    plugin.SetCommand("other")
    assert (plugin.fTab, plugin.fSubTab, plugin.fCommand) == (kBottom, 2, "other")
    direct.CloseWindow()
    hidden.CloseWindow()


def test_a_spy_is_never_shown(live: Any) -> None:
    _browser, window, files = live

    class Spy:
        def ClassName(self) -> str:
            return "TObjectSpy"

    window.Add(Spy())
    assert files.fListTree.FindChildByName(None, "Spy") is None


# -- the dialogs, quitting, and the event loop --------------------------------------------


def test_the_dialogs_ask_qt_and_answer_what_was_chosen(monkeypatch: pytest.MonkeyPatch) -> None:
    from PySide6 import QtWidgets

    qt.application()
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("typed", True))
    assert filebrowser._ask_text("t", "q", "d") == "typed"
    assert rootbrowser._ask_text("t", "q", "d") == "typed"
    from xrdroot.pyroot.graphics import contextmenu

    assert contextmenu._ask_text("t", "q", "d") == "typed"
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("", False))
    assert filebrowser._ask_text("t", "q", "d") is None
    assert contextmenu._ask_text("t", "q", "d") is None
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName", lambda *a: ("a.root", ""))
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: ("b.png", ""))
    assert rootbrowser._ask_open_file("*.root") == "a.root"
    assert rootbrowser._ask_save_file("b.png") == "b.png"
    shown: list[Any] = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a: shown.append(a[1:]))
    rootbrowser._show_help("title", "text")
    assert shown == [("title", "text")]
    with pytest.raises(SystemExit):
        rootbrowser._terminate(0)


def test_processing_events_and_running_the_loop_serve_the_open_windows(live: Any) -> None:
    _browser, window, _files = live
    from xrdroot.pyroot.core.system import gSystem

    assert gSystem.ProcessEvents() is False
    from xrdroot.pycint.runtime.application import TApplication

    qt.single_shot(30, window.CloseWindow)
    TApplication("app", 0, None).Run()
    assert window not in qt.OPEN
    TApplication("app", 0, None).Run()


def test_a_batch_browser_still_says_roots_warning_and_opens_nothing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    ROOT.gROOT.SetBatch(True)
    made = TBrowser()
    assert "Warning in <TBrowser::TBrowser>: The ROOT browser cannot run in batch mode" in (
        capsys.readouterr().err)
    assert made.GetBrowserImp().shown is False
    made.Draw()
    assert made._window is None
    made.SetBrowserImp(None)
    assert made.GetBrowserImp() is None


# -- the command line --------------------------------------------------------------------


def test_xrdroot_browse_opens_the_files_and_serves_the_window_until_it_closes(
    small: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import xrdroot.cli as cli
    from xrdroot.cli import browse, main

    monkeypatch.chdir(small)
    monkeypatch.setattr(cli, "REFUSALS", ())  # a failure shows its traceback, not a status

    def closing() -> int:
        for window in list(qt.OPEN):
            window.CloseWindow()
        return 0

    monkeypatch.setattr(qt, "run", closing)
    try:
        assert main(["browse", str(small / "small.root")]) == 0
        assert browse.run(type("A", (), {"files": [str(small / "missing.root")]})()) == 2
        monkeypatch.setattr(qt, "has_display", lambda: False)
        assert browse.run(type("A", (), {"files": []})()) == 2
    finally:
        ROOT.gROOT.SetBatch(True)
        ROOT.gROOT.SetDefCanvasName()
        for canvas in list(ROOT.gROOT.GetListOfCanvases()):
            canvas.Close()


def test_root_without_b_opens_windows_and_puts_batch_mode_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from xrdroot.cli import root

    ROOT.gROOT.SetBatch(True)
    with root._windows(False):
        assert not ROOT.gROOT.IsBatch()
    assert ROOT.gROOT.IsBatch()
    with root._windows(True):
        assert ROOT.gROOT.IsBatch()
    monkeypatch.setattr(qt, "has_display", lambda: False)
    with root._windows(False):
        assert ROOT.gROOT.IsBatch()


def test_the_pad_paints_an_option_less_two_dimensional_histogram_as_roots_col() -> None:
    from xrdroot.canvas.data import _pad_default

    class Surface:
        classname = "TH2F"

    assert _pad_default(Surface(), "") == "COL"
    assert _pad_default(Surface(), "same") == "COL SAME"
    assert _pad_default(Surface(), "lego") == "lego"
    assert _pad_default(object(), "") == ""


# -- the file browser on its own, and the edges of the window ----------------------------


def test_a_browser_with_no_file_open_starts_and_refreshes_without_selecting_root_files(
    small: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    qt.application()
    monkeypatch.chdir(small)
    monkeypatch.setattr(ROOT.gROOT, "GetListOfFiles", ROOT.TList)
    ROOT.gEnv.SetValue("Browser.ExpandDirectories", "no")
    try:
        alone = filebrowser.TGFileBrowser()
        alone.BrowseObj(ROOT.gROOT)
        assert alone.fListTree.GetSelected() is alone.fCurrentDir
        alone.Update()
        assert alone.fCurrentDir.GetText() == small.name
    finally:
        ROOT.gEnv.SetValue("Browser.ExpandDirectories", "yes")


def test_a_file_browser_on_its_own_browses_without_a_browser_or_a_window(
    small: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    qt.application()
    alone = filebrowser.TGFileBrowser()
    assert alone.ClassName() == "TGFileBrowser" and alone.GetListTree() is alone.fListTree
    folder = ROOT.TFolder("alone_folder", "")
    folder.Add(ROOT.TNamed("inside_it", ""))
    alone.BrowseObj(folder)
    top = alone.fListTree.FindChildByName(None, "alone_folder")
    assert top.IsOpen() and top.GetFirstChild() is None  # no browser to browse into
    alone.DoubleClicked(top, 1)
    alone.Clicked(top, kButton3, 0, 0)
    alone.Checked(folder, True)
    alone.Selected()
    alone.AddFSDirectory("/")
    alone.AddFSDirectory("/")
    assert [item.GetText() for item in alone.fListTree.top_items()] == ["alone_folder", "/"]
    alone.Chdir(top)
    alone.Chdir(None)
    assert alone.DirName(top) == ""
    assert alone.XXExecuteDefaultAction(ROOT.TSystemFile("a.txt", str(small))) == 0
    assert not alone._load_in_editor(str(small / "notes.txt"))
    monkeypatch.chdir(small)
    on_disk = alone.fListTree.AddItem(alone.fRootDir, str(small / "small.root"))
    alone.DoubleClicked(on_disk, 1)
    assert on_disk.GetUserData().ClassName() == "TFile"
    alone.fCurrentDir = None
    alone.fRootDir = alone.fListTree.AddItem(None, "/")
    alone.Update()
    on_disk.GetUserData().Close()


def test_a_key_already_listed_is_not_listed_twice_and_one_that_reads_nothing_stays_a_key(
    live: Any,
) -> None:
    _browser, _window, files = live
    item = _file_open(files)
    key = files.fListTree.FindChildByName(item, "hpx;1").GetUserData()
    files.AddKey(item, key, "hpx;1")
    assert [c.GetText() for c in item._children].count("hpx;1") == 1

    class Empty(type(key)):  # type: ignore[misc]
        def ReadObj(self) -> Any:
            return None

    empty = Empty("empty", "", "TH1F")
    assert files._read_key(item, empty) is empty
    files.CheckFiltered(item)


def test_a_directory_key_read_is_kept_on_its_entry(live: Any, small: Path) -> None:
    _browser, _window, files = live
    written = ROOT.TFile(str(small / "dirs.root"), "RECREATE")
    below = written.mkdir("below")
    below.cd()
    ROOT.TH1F("deep", "", 2, 0, 1).Write()
    written.Close()
    opened = ROOT.TFile.Open(str(small / "dirs.root"))
    try:
        files.Selected()
        item = files.fListTree.FindChildByName(_files_item(files.fListTree), opened.GetName())
        files.DoubleClicked(item, 1)
        key_item = files.fListTree.FindChildByName(item, "below;1")
        files.DoubleClicked(key_item, 1)
        assert key_item.GetUserData().ClassName() == "TDirectoryFile"
        assert files.fListTree.FindChildByName(key_item, "deep;1") is not None
    finally:
        opened.Close()


def test_an_entry_standing_for_an_object_at_the_top_is_removed_with_it(live: Any) -> None:
    _browser, window, files = live
    named = ROOT.TFolder("top_level_gone", "")
    window.BrowseObj(named)
    window.DoubleClicked(named)
    files.RecursiveRemove(named)
    assert files.fListTree.FindChildByName(None, "top_level_gone") is None


def test_an_entry_of_a_kind_root_does_not_know_is_still_named_and_pictured(live: Any) -> None:
    _browser, _window, files = live

    class Plain:
        def GetName(self) -> str:
            return "plain_thing"

        def IsFolder(self) -> bool:
            return False

    files.fListLevel = None
    files.Add(Plain())
    assert files.fListTree.FindChildByName(None, "plain_thing") is not None
    assert not filebrowser._inherits(Plain(), "TKey")


def test_file_sizes_are_worded_as_roots_tooltips_word_them_and_unreadable_files_are_not_text(
    tmp_path: Path,
) -> None:
    big = tmp_path / "big.bin"
    with open(big, "wb") as handle:
        handle.truncate(3 * 1024 * 1024 + 700 * 1024)
    assert "Size: 3.6M" in filebrowser._file_info("big.bin", str(big))
    middle = tmp_path / "middle.bin"
    middle.write_bytes(b"x" * 2500)
    assert "Size: 2.4K" in filebrowser._file_info("middle.bin", str(middle))
    assert not filebrowser._is_text(str(tmp_path / "absent"))
    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    assert filebrowser._is_text(str(empty))
    assert filebrowser._int("not a number") == 0


def test_the_windows_edges_menus_slots_and_plugins_without_files_or_a_prompt(
    live: Any, small: Path
) -> None:
    _browser, window, _files = live
    window.frame.find_action("Browser", "Clone").trigger()
    window.ask_open_file = lambda kinds: str(small / "small.root")
    window.SetActBrowser(None)
    window.open_file()
    assert window.GetDrawOption() == ""
    plain = TRootBrowser(None, "plain", 500, 300, "CE", True)
    assert plain.frame.GetNumberOfTabs(kLeft) == 0 and plain.frame.GetNumberOfTabs(kBottom) == 0
    assert plain._embed(window.current_frame()) is window.current_frame()
    plain.CloseWindow()
    window.SetActBrowser(_files)
    assert window._frames[kLeft][0].menus() == []
    outside = ROOT.TCanvas("not_in_a_tab", "", 200, 100)
    window.ExecPlugin("", "", "new TCanvas()", kRight)
    outside.cd()
    window.PadModified()  # a canvas with no tab: every canvas tab passed over
    assert window.current_frame().canvas is not outside


def test_a_timer_or_a_repaint_that_fails_is_reported_not_raised(
    live: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _browser, window, files = live

    def broken() -> None:
        raise OSError("the directory went away")

    monkeypatch.setattr(files, "Update", broken)
    files._updated()
    assert "Error in <TGFileBrowser::Update>: the directory went away" in capsys.readouterr().err
    canvas_frame = window.current_frame()
    monkeypatch.setattr(browserframes, "object_info", broken)
    from xrdroot.pyroot.graphics import output

    monkeypatch.setattr(output, "png_bytes", lambda pad: broken())
    assert canvas_frame.render(100, 100) == b""
    assert "Error in <TCanvas::Paint>" in capsys.readouterr().err


def test_a_file_gone_between_listing_its_directory_and_reading_it_is_left_out(live: Any) -> None:
    _browser, _window, files = live
    holder = files.fListTree.GetFirstItem()
    before = len(holder._children)
    files._add_file(holder, os.getcwd(), "gone-before-it-was-read.txt")
    assert len(holder._children) == before


def test_a_tab_emptied_before_anything_was_put_in_it_is_removed(live: Any) -> None:
    _browser, window, _files = live
    window.StartEmbedding(kRight, -1)
    position, index = window.fEditPos, window.fEditSubPos
    window.StopEmbedding("empty")
    before = window.frame.GetNumberOfTabs(kRight)
    window.RemoveTab(position, index)
    assert window.frame.GetNumberOfTabs(kRight) == before - 1


def test_double_clicking_an_unbrowsable_object_reports_error_instead_of_raising(
    live: Any, capsys: pytest.CaptureFixture[str],
) -> None:
    _browser, window, files = live
    chain = Path(__file__).parent / "data" / "chain.1.root"
    opened = ROOT.TFile.Open(str(chain))
    try:
        file_item = files.fListTree.AddItem(files.fListTree.GetFirstItem(), chain.name, opened)
        files.DoubleClicked(file_item, 1)
        tree_item = files.fListTree.FindChildByName(file_item, "tree;1")
        assert tree_item is not None
        files.DoubleClicked(tree_item, 1)
        evt_item = files.fListTree.FindChildByName(tree_item, "evt")
        assert evt_item is not None
        files.DoubleClicked(evt_item, 1)
        assert "TGFileBrowser::DoubleClicked" in capsys.readouterr().err
        assert "whole objects or maps" in window.frame.GetStatusText(0)
        files.fNewBrowser = None
        files.DoubleClicked(evt_item, 1)
        assert "whole objects or maps" in capsys.readouterr().err
    finally:
        opened.Close()


def test_double_clicking_th3_and_tgraph2d_renders_both_without_warnings(
    live: Any, tmp_path: Path,
) -> None:
    """Double-clicking a ``TH3F`` or ``TGraph2D`` in ``TBrowser`` paints 3-D output cleanly."""
    import warnings

    pytest.importorskip("matplotlib")
    _browser, _window, files = live
    path = tmp_path / "three_d.root"
    out = ROOT.TFile.Open(str(path), "RECREATE")
    h3 = ROOT.TH3F("h3_sphere", "3-D Gaussian;x;y;z", 6, -2, 2, 6, -2, 2, 6, -2, 2)
    for x, y, z in [(-0.5, 0.0, 0.5), (0.0, 0.0, 0.0), (0.5, 0.5, -0.5)]:
        h3.Fill(x, y, z)
    g2 = ROOT.TGraph2D("g2_wave", "2-D Wave;x;y;z")
    for idx, (x, y) in enumerate([(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)]):
        g2.SetPoint(idx, x, y, x - y)
    h3.Write()
    g2.Write()
    out.Close()

    opened = ROOT.TFile.Open(str(path))
    try:
        file_item = files.fListTree.AddItem(files.fListTree.GetFirstItem(), path.name, opened)
        files.DoubleClicked(file_item, 1)
        for key_name in ("h3_sphere;1", "g2_wave;1"):
            item = files.fListTree.FindChildByName(file_item, key_name)
            assert item is not None
            png = tmp_path / f"{key_name.split(';')[0]}.png"
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                files.DoubleClicked(item, 1)
                ROOT.gPad.SaveAs(str(png))
            assert png.stat().st_size > 1000
        read_h3 = opened.Get("h3_sphere")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            read_h3.Browse()
            ROOT.gPad.SaveAs(str(tmp_path / "h3_default.png"))
        assert (tmp_path / "h3_default.png").stat().st_size > 1000
    finally:
        opened.Close()


def test_a_listener_to_every_browser_that_has_gone_hears_nothing(
    live: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Held weakly, as a geometry's checkboxes are: one dropped is passed over."""
    monkeypatch.setattr(rootbrowser, "CLASS_SIGNALS", {})
    heard = []

    class Listener:
        def hear(self, obj: Any, checked: bool) -> None:
            heard.append((self, obj, checked))

    kept, dropped = Listener(), Listener()
    rootbrowser.connect_class("Checked(TObject*,Bool_t)", dropped.hear)
    rootbrowser.connect_class("Checked(TObject*,Bool_t)", kept.hear)
    del dropped
    gc.collect()
    live[1].Checked("a volume", True)
    assert heard == [(kept, "a volume", True)]


def test_a_geometrys_key_clicked_once_is_not_read(live: Any, small: Path) -> None:
    """Reading one builds the whole detector, which ROOT leaves for a double click."""
    geometry = ROOT.TGeoManager("world", "a world")
    top = geometry.MakeBox("top", ROOT.TGeoMedium("none", 1, ROOT.TGeoMaterial("none")), 1, 1, 1)
    geometry.SetTopVolume(top)
    geometry.CloseGeometry()
    geometry.Export(str(small / "geometry.root"))
    opened = ROOT.TFile.Open(str(small / "geometry.root"))
    _browser, _window, files = live
    key = opened.GetListOfKeys().At(0)
    assert key.GetClassName() == "TGeoManager"
    assert files._clicked_key(_files_item(files.fListTree), key) is key
