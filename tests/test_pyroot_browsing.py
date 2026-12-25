"""What a browser is shown: ``Browse`` and ``IsFolder`` as ROOT's classes answer them.

ROOT fills its browser by asking each object to ``Browse`` itself into it: a file
adds its keys as ``name;cycle``, a key reads its object and browses that, a tree
adds its branches, an ntuple its leaves, a histogram draws itself. These are
checked against what ROOT 6.40's browser lists for ``hsimple.root`` - the same
names, the same classes, in the same order - with a recording browser, and no
window.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, ClassVar

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core import folders, hooks, rootfolder
from xrdroot.pyroot.core.files import _folder_class
from xrdroot.pyroot.graphics import mimes
from xrdroot.pyroot.graphics.contextmenu import (
    MENUS,
    TContextMenu,
    menu_entries,
    parse_arguments,
)


class Recorder:
    """A browser that keeps what it is given: ``(name, class)`` per ``Add``."""

    def __init__(self, option: str = "") -> None:
        self.added: list[tuple[str, str]] = []
        self.option = option
        self.refresh = False
        self.defaults: list[Any] = []

    def Add(self, obj: Any, name: Any = None, check: int = -1) -> None:
        self.added.append((str(name) if name else obj.GetName(), obj.ClassName()))

    def GetDrawOption(self) -> str:
        return self.option

    def SetRefreshFlag(self, flag: bool) -> None:
        self.refresh = bool(flag)

    def ExecuteDefaultAction(self, obj: Any) -> None:
        self.defaults.append(obj)


@pytest.fixture(scope="module")
def small(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A file laid out as ``hsimple.root`` is, with a second cycle and a subdirectory."""
    path = tmp_path_factory.mktemp("browse") / "small.root"
    written = ROOT.TFile(str(path), "RECREATE")
    hpx = ROOT.TH1F("hpx", "This is the px distribution", 40, -4, 4)
    hpxpy = ROOT.TH2F("hpxpy", "py vs px", 20, -4, 4, 20, -4, 4)
    hprof = ROOT.TProfile("hprof", "Profile of pz versus px", 20, -4, 4)
    ntuple = ROOT.TNtuple("ntuple", "Demo ntuple", "px:py:pz")
    random = ROOT.TRandom3(1)
    for _ in range(200):
        x, y = random.Gaus(), random.Gaus()
        hpx.Fill(x)
        hpxpy.Fill(x, y)
        hprof.Fill(x, x * x + y * y)
        ntuple.Fill(x, y, x * x + y * y)
    written.Write()
    below = written.mkdir("sub")
    below.cd()
    ROOT.TH1F("inner", "inside", 10, 0, 1).Write()
    written.cd()
    hpx.Write()
    written.Close()
    return path


@pytest.fixture
def opened(small: Path) -> Any:
    made = ROOT.TFile.Open(str(small))
    yield made
    made.Close()


# -- files, keys and directories -------------------------------------------------------


def test_a_file_browses_its_keys_as_name_and_cycle_newest_first(opened: Any) -> None:
    browser = Recorder()
    opened.Browse(browser)
    assert browser.added == [("hpx;2", "TKey"), ("hpx;1", "TKey"), ("hpxpy;1", "TKey"),
                             ("hprof;1", "TKey"), ("ntuple;1", "TKey"),
                             ("sub;1", "TKey")]  # fmt: skip
    assert opened.IsFolder() and ROOT.gDirectory.GetName() == opened.GetName()
    opened.Browse(None)


def test_an_object_read_is_browsed_itself_and_a_folder_read_hides_its_key(opened: Any) -> None:
    opened.Get("hpx")
    opened.cd()
    ROOT.TH1F("memory", "only in memory", 4, 0, 1)  # made in the file's directory
    opened.GetList().Add(ROOT.TFolder("sub", "a folder in memory named as a key"))
    browser = Recorder()
    opened.Browse(browser)
    assert browser.added.count(("memory", "TH1F")) == 1
    assert ("hpx", "TH1F") in browser.added and ("hpx;2", "TKey") in browser.added
    assert ("sub", "TFolder") in browser.added and ("sub;1", "TKey") not in browser.added


def test_a_key_is_a_folder_when_its_class_is_and_browses_what_it_reads(opened: Any) -> None:
    keys = opened.GetListOfKeys()
    assert keys.FindObject("ntuple").IsFolder()
    assert keys.FindObject("sub").IsFolder()
    assert not keys.FindObject("hpx").IsFolder()
    browser = Recorder()
    keys.FindObject("ntuple").Browse(browser)
    assert browser.added == [("px", "TLeafF"), ("py", "TLeafF"), ("pz", "TLeafF")]
    assert browser.refresh
    keys.FindObject("sub").Browse(browser)  # the subdirectory read and browsed
    assert ("inner;1", "TKey") in browser.added
    keys.FindObject("hpx").Browse(None)


def test_a_key_whose_folder_is_in_memory_browses_it_without_reading_again(opened: Any) -> None:
    held = ROOT.TFolder("ntuple", "a folder in memory under the key's name")
    held.Add(ROOT.TNamed("kept", ""))
    opened.GetList().Add(held)
    browser = Recorder()
    opened.GetListOfKeys().FindObject("ntuple").Browse(browser)
    assert browser.added == [("kept", "TNamed")]


def test_a_key_without_a_directory_browses_nothing() -> None:
    ROOT.TKey("loose", "", "TH1F").Browse(Recorder())


def test_folder_classes_are_known_by_their_bases_not_their_names() -> None:
    assert _folder_class("TNtupleD") and _folder_class("TList") and _folder_class("TFolder")
    assert not _folder_class("TH1F") and not _folder_class("NoSuchClass")


def test_a_file_finds_a_key_it_has_not_read_yet_because_root_looks_on_file_too(
    opened: Any,
) -> None:
    """``TDirectory::FindObjectAny`` answers "in memory or on file": a key the file holds but
    nobody has asked for yet is still found - ``missingArray2`` finds its tree that way - and
    a standalone directory, with no file behind it, finds nothing it does not already hold.
    """
    assert opened.FindObject("hprof") is None
    found = opened.FindObjectAny("hprof")
    assert found.GetName() == "hprof"
    assert opened.FindObject("hprof") is found
    assert opened.FindObjectAny("absent") is None
    assert ROOT.TDirectory("alone", "").FindObjectAny("hprof") is None


def test_a_directory_in_memory_browses_what_it_holds(opened: Any) -> None:
    del opened
    ROOT.gROOT.cd()
    made = ROOT.TH1F("held_in_memory", "", 2, 0, 1)
    browser = Recorder()
    ROOT.gROOT.GetList().Browse(browser)
    assert ("held_in_memory", "TH1F") in browser.added
    directory = ROOT.TDirectory("dir", "a directory")
    directory.GetList().Add(made)
    browser = Recorder()
    directory.Browse(browser)
    assert ("held_in_memory", "TH1F") in browser.added and directory.IsFolder()
    directory.Browse(None)
    ROOT.gROOT.cd()


# -- trees, branches, leaves, histograms -------------------------------------------------


def test_a_tree_browses_its_branches_and_an_ntuple_its_leaves(opened: Any) -> None:
    ntuple = opened.Get("ntuple")
    browser = Recorder()
    ROOT.TTree.Browse(ntuple, browser)
    assert browser.added == [("px", "TBranch"), ("py", "TBranch"), ("pz", "TBranch")]
    assert ntuple.IsFolder()
    ntuple.GetListOfBranches().Browse(None)
    assert ntuple.GetListOfBranches().IsFolder()


def test_a_leaf_alone_on_its_branch_draws_by_its_name_and_a_shared_one_as_branch_dot_leaf(
    opened: Any,
) -> None:
    canvas = ROOT.TCanvas("leaves", "", 300, 200)
    ntuple = opened.Get("ntuple")
    leaf = ntuple.GetListOfLeaves()[0]
    assert not leaf.IsFolder()
    leaf.Browse(Recorder("hist"))
    assert canvas.GetListOfPrimitives()[1].GetName() == "htemp"
    tree = ROOT.TTree("pairs", "two leaves on one branch")
    values = __import__("array").array("f", [0.0, 0.0])
    branch = tree.Branch("pair", values, "a/F:b/F")
    for at in range(5):
        values[0], values[1] = at, -at
        tree.Fill()
    assert branch.IsFolder()
    browser = Recorder()
    branch.Browse(browser)
    assert browser.added == [("a", "TLeafF"), ("b", "TLeafF")]
    tree.GetLeaf("b").Browse(None)
    assert "pair.b" in str(canvas.GetListOfPrimitives()[1].GetTitle())
    canvas.Close()


def test_a_branch_of_one_leaf_draws_and_one_of_members_lists_them(opened: Any) -> None:
    canvas = ROOT.TCanvas("branches", "", 300, 200)
    branch = opened.Get("ntuple").GetListOfBranches()[0]
    assert not branch.IsFolder()
    branch.Browse(None)
    branch.Browse(Recorder())
    assert canvas.GetListOfPrimitives()[1].GetName() == "htemp"
    canvas.Close()


def test_a_branch_of_an_object_split_into_members_browses_its_members() -> None:
    from xrdroot.pyroot.trees.branches import TBranch

    class Split:
        GetName = staticmethod(lambda: "split")
        _leaves: ClassVar[list[Any]] = []

        class _info:  # stands in for the branch's layout
            children = ("member",)

        def GetListOfBranches(self) -> Any:
            listed = ROOT.TList()
            listed.Add(ROOT.TNamed("member", ""))
            return listed

    browser = Recorder()
    TBranch.Browse(Split(), browser)  # type: ignore[arg-type]
    assert browser.added == [("member", "TNamed")]


def test_a_histogram_browsed_draws_itself_with_the_browsers_option() -> None:
    canvas = ROOT.TCanvas("histogram", "", 300, 200)
    made = ROOT.TH1F("browsed_h", "", 4, 0, 1)
    made.Browse(Recorder("E1"))
    assert canvas.GetListOfPrimitives()[1] is made
    made.Browse(None)
    canvas.Close()


def test_the_pad_update_hook_does_nothing_until_the_graphics_install_it() -> None:
    hooks.set_pad_update(None)
    hooks.update_pad()
    from xrdroot.pyroot.graphics import hook

    hook.install()
    ROOT.gROOT.cd()
    hooks.update_pad()  # with or without a current pad, nothing is raised
    from xrdroot.pyroot.graphics.pads import set_current

    set_current(None)
    hooks.update_pad()


# -- collections, folders, the file system -------------------------------------------------


def test_a_collection_is_a_folder_browsing_each_thing_it_holds() -> None:
    listed = ROOT.TList()
    listed.Add(ROOT.TNamed("one", ""))
    browser = Recorder()
    listed.Browse(browser)
    assert listed.IsFolder() and browser.added == [("one", "TNamed")]
    listed.Browse(None)


def test_a_folder_finds_by_name_by_path_and_anywhere_beneath() -> None:
    top = ROOT.TFolder("root", "top")
    files = top.AddFolder("ROOT Files", "the files", ROOT.TList())
    deep = top.AddFolder("Deep", "nested")
    inner = deep.AddFolder("Inner", "deeper")
    named = ROOT.TNamed("needle", "")
    inner.Add(named)
    assert top.FindObject("ROOT Files") is files
    assert top.FindObject("//root/ROOT Files") is files
    assert top.FindObject("Deep/Inner/needle") is named
    assert top.FindObject("Deep/none/x") is None
    assert top.FindObject("ROOT Files/x") is None
    assert top.FindObjectAny("needle") is named
    assert top.FindObjectAny("absent") is None
    assert top.FindFullPathName("needle") == "//root/Deep/Inner/needle"
    assert top.FindFullPathName("absent") is None
    _browsed_folder(top, files, inner, named)


def _browsed_folder(top: Any, files: Any, inner: Any, named: Any) -> None:
    """The rest of a folder's answers: counting, walking, browsing, removing, clearing."""
    assert top.Occurence(files) == 1
    assert next(iter(top)) is files
    assert top.GetListOfFolders().GetSize() == 2
    assert top.IsFolder()
    browser = Recorder()
    top.Browse(browser)
    assert browser.added == [("ROOT Files", "TFolder"), ("Deep", "TFolder")]
    inner.Remove(named)
    assert inner.FindObject("needle") is None
    top.SetOwner()
    assert top.IsOwner()
    top.Clear()
    assert top.GetListOfFolders().GetSize() == 0


def test_a_folder_lists_itself_as_roots_ls_does(capsys: pytest.CaptureFixture[str]) -> None:
    top = ROOT.TFolder("top", "the top")
    top.Add(ROOT.TNamed("one", ""))
    top.Add("plain")
    top.ls()
    assert capsys.readouterr().out == "OBJ: TFolder\ttop\tthe top\n TNamed\tone\n str\tplain\n"


def test_a_live_list_reads_its_source_each_time_it_is_walked() -> None:
    source = [ROOT.TNamed("a", "")]
    live = folders.LiveList(lambda: source)
    assert len(live) == 1
    source.append(ROOT.TNamed("b", ""))
    assert [one.GetName() for one in live] == ["a", "b"]
    assert live.GetSize() == 2 == live.GetEntries()


def test_the_file_system_is_listed_with_dot_and_dot_dot_and_directories_first_classed(
    tmp_path: Path,
) -> None:
    (tmp_path / "inside").mkdir()
    (tmp_path / "file.txt").write_text("text", encoding="utf-8")
    here = ROOT.TSystemDirectory("here", str(tmp_path))
    listed = {entry.GetName(): entry.ClassName() for entry in here.GetListOfFiles()}
    assert listed == {".": "TSystemDirectory", "..": "TSystemDirectory",
                      "inside": "TSystemDirectory", "file.txt": "TSystemFile"}  # fmt: skip
    assert here.IsFolder() and here.IsDirectory() and here.IsDirectory(str(tmp_path / "inside"))
    assert ROOT.TSystemDirectory("missing", str(tmp_path / "missing")).GetListOfFiles() is None
    root = ROOT.TSystemDirectory("/", "/")
    assert {e.GetName(): e.GetTitle() for e in root.GetListOfFiles()}[".."] == "/"
    moved = ROOT.TSystemDirectory()
    moved.SetDirectory(str(tmp_path))
    assert moved.GetTitle() == str(tmp_path)
    assert moved.path() == str(tmp_path)


def test_a_directory_browsed_moves_there_and_hands_over_what_is_in_it(tmp_path: Path) -> None:
    (tmp_path / "a.C").write_text("", encoding="utf-8")
    here = os.getcwd()
    try:
        browser = Recorder()
        ROOT.TSystemDirectory("t", str(tmp_path)).Browse(browser)
        assert ("a.C", "TSystemFile") in browser.added
        assert os.path.realpath(os.getcwd()) == os.path.realpath(tmp_path)
        ROOT.TSystemDirectory("t", str(tmp_path)).Browse(None)
    finally:
        os.chdir(here)


def test_a_file_on_disk_is_copied_moved_renamed_and_deleted(tmp_path: Path) -> None:
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    made = ROOT.TSystemFile("f.txt", str(tmp_path))
    assert not made.IsFolder() and not made.IsDirectory()
    made.Copy("copy.txt")
    assert (tmp_path / "copy.txt").exists()
    made.Move(str(tmp_path / "moved.txt"))
    assert made.GetName() == "moved.txt" and (tmp_path / "moved.txt").exists()
    made.Rename("renamed.txt")
    assert (tmp_path / "renamed.txt").exists()
    made.Delete()
    assert not (tmp_path / "renamed.txt").exists()
    browser = Recorder()
    made.Browse(browser)
    made.Browse(None)
    assert browser.defaults == [made]


# -- //root and the browsables -----------------------------------------------------------


def test_root_folder_holds_roots_subfolders_in_roots_order_over_live_lists() -> None:
    folder = ROOT.gROOT.GetRootFolder()
    assert folder is ROOT.gROOT.GetRootFolder() and folder.GetName() == "root"
    names = [inside.GetName() for inside in folder]
    assert names == [name for name, _title, _getter in rootfolder.SUBFOLDERS]
    canvas = ROOT.TCanvas("in_the_folder", "", 100, 100)
    assert canvas in list(folder.FindObject("Canvases").GetListOfFolders())
    canvas.Close()
    assert ROOT.gROOT.GetListOfClasses().GetSize() >= 1
    for getter in ("GetListOfMessageHandlers", "GetListOfStreamerInfo", "GetListOfSecContexts"):
        assert getattr(ROOT.gROOT, getter)().GetSize() == 0


def test_groot_browses_root_the_working_directory_and_the_files_under_their_names() -> None:
    browser = Recorder()
    ROOT.gROOT.Browse(browser)
    assert browser.added[0] == ("root", "TFolder")
    assert browser.added[1][1] == "TSystemDirectory"
    assert browser.added[2] == ("ROOT Files", "TList")
    assert ROOT.gROOT.GetListOfBrowsables() is ROOT.gROOT.GetListOfBrowsables()
    added = ROOT.TNamed("extra", "")
    ROOT.gROOT.GetListOfBrowsables().Add(added)
    browser = Recorder()
    ROOT.gROOT.Browse(browser)
    assert browser.added[-1] == ("extra", "TNamed")
    ROOT.gROOT.GetListOfBrowsables().Remove(added)
    ROOT.gROOT.Browse(None)


def test_the_default_canvas_is_named_as_groot_says_and_numbered_after_the_first() -> None:
    ROOT.gROOT.SetDefCanvasName()
    assert ROOT.gROOT.GetDefCanvasName() == "c1"
    ROOT.gROOT.SetDefCanvasName("Canvas_1")
    try:
        first = ROOT.TCanvas()
        second = ROOT.TCanvas()
        assert (first.GetName(), second.GetName()) == ("Canvas_1", "Canvas_1_n2")
        first.Close()
        second.Close()
    finally:
        ROOT.gROOT.SetDefCanvasName()
    assert ROOT.gROOT.GetDefCanvasName() == "c1"


# -- the mime table and the context menu -----------------------------------------------


def test_the_mime_table_gives_roots_pictures_and_actions() -> None:
    assert (mimes.class_icon("TH1F"), mimes.action("TH1F")) == ("h1", "->Draw()")
    assert (mimes.class_icon("TNtuple"), mimes.action("TNtuple")) == ("ntuple", "->Browse()")
    assert mimes.class_icon("TLeafF") == "leaf" and mimes.class_icon("TH1") is None
    assert mimes.action("hsimple.root") == 'TFile *ftmp = new TFile("%s")'
    assert mimes.action("macro.C") == ".x %s" and mimes.action("source.cxx") is None
    assert mimes.action("nothing.xyz") is None
    assert mimes.file_icon("picture.png") == "image" and mimes.file_icon("run", True) == "app"
    assert mimes.file_icon("plain") == "doc"


def test_an_entrys_icon_is_named_by_its_class_its_keys_class_or_its_branch_kind(
    opened: Any,
) -> None:
    assert mimes.icon_name(opened.GetListOfKeys().FindObject("hprof")) == "TProfile"
    assert mimes.icon_name(ROOT.TH1F("named_icon", "", 2, 0, 1)) == "TH1F"
    assert mimes.icon_name("text") == "str"

    class Element:
        def ClassName(self) -> str:
            return "TBranchElement"

        def __init__(self, folder: bool) -> None:
            self.folder = folder

        def IsFolder(self) -> bool:
            return self.folder

    assert mimes.icon_name(Element(True)) == "TBranchElement-folder"
    assert mimes.icon_name(Element(False)) == "TBranchElement-leaf"


def test_a_context_menu_offers_the_marked_methods_of_every_class_an_object_is() -> None:
    made = ROOT.TH1F("menu_h", "", 4, 0, 1)
    offered = [method for method, _arguments in menu_entries(made)]
    assert offered[:2] == ["Draw", "Rebin"] and "SetName" in offered and "DrawClone" in offered
    assert offered.count("Draw") == 1
    assert "SetLogx" not in offered
    assert [m for m, _a in menu_entries(ROOT.TSystemFile("f", "/tmp"))][:2] == ["Copy", "Move"]
    assert {name for name, _methods in MENUS} >= {"TH1", "TPad", "TTree", "TSystemFile"}
    assert menu_entries(object()) == []


def test_the_dialogs_text_is_read_as_each_arguments_default_is() -> None:
    arguments = (("ngroup", 2), ("scale", 1.0), ("option", ""), ("pair", (1, 2)))
    assert parse_arguments("4, 2.5, 'hist', (3, 4)", arguments) == [4, 2.5, "hist", (3, 4)]
    assert parse_arguments("", arguments) == [2, 1.0, "", (1, 2)]
    assert parse_arguments("5", arguments) == [5, 1.0, "", (1, 2)]
    assert parse_arguments("x, , ok", arguments) == ["x", 1.0, "ok", (1, 2)]
    assert parse_arguments("3, 4.5", arguments) == [3, 4.5, "", (1, 2)]


def test_a_method_chosen_from_the_menu_runs_asks_for_its_arguments_and_says_why_it_failed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    made = ROOT.TH1F("menu_run", "", 8, 0, 1)
    menu = TContextMenu("BrowserContextMenu", "menu")
    redrawn: list[Any] = []
    menu.after.append(redrawn.append)
    assert (menu.GetName(), menu.GetTitle(), menu.ClassName()) == (
        "BrowserContextMenu", "menu", "TContextMenu")
    menu.ask_text = lambda title, question, default: "2"
    menu.Execute(made, "Rebin", (("ngroup", 2),))
    assert made.GetNbinsX() == 4 and redrawn == [made]
    menu.ask_text = lambda title, question, default: None
    assert menu.Execute(made, "Rebin", (("ngroup", 2),)) is None
    assert made.GetNbinsX() == 4
    menu.ask_text = lambda title, question, default: "not a number"
    menu.Execute(made, "SetMaximum", (("maximum", -1111.0),))
    assert "Error in <TContextMenu::SetMaximum>" in capsys.readouterr().err
    made.Dump = lambda: print("dumped")  # type: ignore[method-assign]
    menu.Execute(made, "Dump")
    assert capsys.readouterr().out == "dumped\n"


def test_a_class_browses_an_object_of_it_as_the_object_browses_itself() -> None:
    canvas = ROOT.TCanvas("by_class", "", 200, 100)
    made = ROOT.TH1F("by_class_h", "", 4, 0, 1)
    ROOT.TClass.GetClass("TH1F").Browse(made, Recorder())
    assert canvas.GetListOfPrimitives()[1] is made
    ROOT.TClass.GetClass("TString").Browse(ROOT.TString("text"), Recorder())  # not a TObject
    ROOT.TClass.GetClass("TH1F").Browse(None, Recorder())
    canvas.Close()
