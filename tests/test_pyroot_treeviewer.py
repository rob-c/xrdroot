"""ROOT's tree viewer by its own name: TTreeViewer and StartViewer open the spreadsheet.

The window itself is never built here: ``StartViewer`` is checked through a stand-in for
``qtbench.open_window`` and for the event loop, so what is under test is the wiring - the file
and tree path it asks for, the sentences it says instead, and that a batch session, which every
harness and every test runs in, opens nothing and warns as ROOT does.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot import create, open_root
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui.browser import qt
from xrdroot.pycxx import cache
from xrdroot.pyroot import trees
from xrdroot.pyroot.trees.viewer import TTreeViewer

#: What every message from the viewer starts with, as ROOT words a place and a level.
WHERE = "Info in <TTree::StartViewer>: "
#: What ROOT prints for a batch ``StartViewer``, taken from the oracle's own run: one warning.
BATCH_WARNING = "Warning in <TTreePlayer::StartViewer>: The tree viewer cannot run in batch mode\n"


@pytest.fixture(autouse=True)
def _batch_and_no_window():
    """Each test starts in batch with no window open, and leaves the session as it found it."""
    before = ROOT.gROOT.IsBatch()
    windows = list(qt.OPEN)
    ROOT.gROOT.SetBatch(True)
    del qt.OPEN[:]
    try:
        yield
    finally:
        ROOT.gROOT.SetBatch(before)
        qt.OPEN[:] = windows


@pytest.fixture()
def windowed(monkeypatch):
    """The window as ``StartViewer`` asks for it: the call kept, its loop never started."""
    asked = []
    monkeypatch.setattr("xrdroot.gui.qtbench.open_window", lambda **named: asked.append(named))
    monkeypatch.setattr(qt, "run", lambda: 0)
    return asked


@pytest.fixture(scope="module")
def laid_out(tmp_path_factory):
    """A file holding a tree at the top and one in a folder, and the handle they read through."""
    path = tmp_path_factory.mktemp("roots") / "laid-out.root"
    with create(str(path)) as f:
        f["ev"] = {"x": np.arange(5, dtype=np.float64)}
        f["folder/deep"] = {"x": np.arange(4, dtype=np.float64)}
    held = open_root(str(path))
    try:
        yield path, held
    finally:
        held.close()  # a file left to the collector is a descriptor held for nothing


def _wrapped(laid_out, name):
    """The tree ``name`` of that file, as ``TFile::Get`` hands one to a macro."""
    _path, held = laid_out
    return trees.wrap(held[name])


@pytest.fixture(scope="module")
def tree(tmp_path_factory):
    """A tree in a file, as ROOT hands it back: wrapped by the pyroot family."""
    path = tmp_path_factory.mktemp("roots") / "tree.root"
    with create(str(path)) as f:
        f["tree"] = {
            "x": np.arange(10, dtype=np.float64),
            "n": np.arange(10, dtype=np.int32),
        }
    held = open_root(str(path))["tree"]
    return trees.wrap(held)


def test_the_viewer_is_in_the_root_namespace_by_roots_own_name():
    assert ROOT.TTreeViewer is TTreeViewer


def test_start_viewer_hands_back_the_spreadsheet_over_this_tree(tree):
    viewer = tree.StartViewer()
    assert isinstance(viewer, TTreeViewer)
    assert [column.name for column in viewer.columns()] == ["x", "n"]
    assert list(viewer[0:3]["x"]) == [0.0, 1.0, 2.0]


def test_one_cut_answers_the_page_and_the_plot_together(tree):
    viewer = TTreeViewer(tree)
    viewer.cut = "n > 5"
    assert list(viewer[0:10]["x"]) == [6.0, 7.0, 8.0, 9.0]
    assert viewer.plot("x").selected == 4
    assert "==> 4 selected entries" in viewer.text("x")
    assert viewer.named_cuts == {} and viewer.add_cut("late", "n > 5").cut == "n > 5"


def test_root_viewer_carries_the_four_studies(tree):
    """The ROOT-named viewer answers what the analysis asks of it, not only the grid."""
    viewer = TTreeViewer(tree)
    assert viewer.fit("x", "gaus").histogram.selected == 10  # the peak was fitted and drawn
    assert viewer.sideband("x", (2.0, 6.0)).observed == 4.0
    assert sorted(viewer.distributions()) == ["n", "x"]
    assert viewer.add_cut("late", "n > 5").cascade().total == 10


def test_the_viewer_takes_a_graphical_cut_s_name_as_a_selection(tree):
    """A ``TCutG``'s name is a selection in ROOT's viewer too: the page, the printed table
    and the plot all read the polygon, which is the engine's viewer with the session's
    cut names handed to every selection it compiles."""
    cut = ROOT.TCutG("inviewer", 5)
    for at, (x, y) in enumerate([(1.0, 1.0), (6.0, 1.0), (6.0, 6.0), (1.0, 6.0), (1.0, 1.0)]):
        cut.SetPoint(at, x, y)
    cut.SetVarX("x")
    cut.SetVarY("n")
    try:
        viewer = TTreeViewer(tree)
        viewer.cut = "inviewer"
        assert list(viewer[0:10]["x"]) == [2.0, 3.0, 4.0, 5.0, 6.0]
        assert viewer.plot("x").selected == 5
        assert "==> 5 selected entries" in viewer.text("x")
        kept = TTreeViewer(tree).add_cut("region", "inviewer")
        assert len(kept[0:10]["x"]) == 5
        assert len(viewer.tree) == viewer.tree.num_entries  # the tree, in every other way
    finally:
        del ROOT.gROOT.GetListOfSpecials()[:]


def test_the_viewer_over_an_engine_tree_has_no_cut_names_to_read(tree):
    """A session that kept no ``TCutG`` binds its selections exactly as the engine does."""
    engine = tree._xrd
    viewer = TTreeViewer(engine)
    viewer.cut = "n > 5"
    assert list(viewer[0:10]["x"]) == [6.0, 7.0, 8.0, 9.0]
    assert "==> 4 selected entries" in viewer.text("x")


def test_the_viewer_refuses_what_is_not_a_tree():
    with pytest.raises(UnsupportedFeatureError, match="shows a tree's columns"):
        TTreeViewer(3)


def test_a_name_is_that_of_the_tree_to_view_and_no_tree_where_there_is_none():
    """``TTreeViewer(const char *)``: ROOT looks for it, and says nothing if it is not there."""
    assert TTreeViewer("no such tree").GetTree() is None


# -- the window, which a session that is not in batch gets -----------------------------------


def test_an_interactive_start_viewer_asks_the_window_for_the_tree_s_file_and_its_path(
    laid_out, windowed
):
    """ROOT's ``StartViewer`` shows a window; the window here opens files, so it is asked for
    the file the tree was read from and the tree's path inside it."""
    held = _wrapped(laid_out, "ev")
    ROOT.gROOT.SetBatch(False)
    assert isinstance(held.StartViewer(), TTreeViewer)
    assert windowed == [{"paths": [str(laid_out[0])], "tree": "ev", "session": None}]


def test_a_tree_in_a_folder_is_asked_for_by_its_whole_path_inside_the_file(laid_out, windowed):
    """An analysis file keeps its tree in a folder, and a name alone is not unique there."""
    held = _wrapped(laid_out, "folder/deep")
    ROOT.gROOT.SetBatch(False)
    assert isinstance(held.StartViewer(), TTreeViewer)
    assert windowed == [{"paths": [str(laid_out[0])], "tree": "folder/deep", "session": None}]


def test_a_tree_whose_file_recorded_no_path_is_asked_for_by_its_bare_name(laid_out, windowed):
    """A file that did not say where its tree is - as one written by another library may not -
    leaves the name the window finds a top-level tree by."""
    held = _wrapped(laid_out, "ev")
    held._xrd.path = ""
    ROOT.gROOT.SetBatch(False)
    assert isinstance(held.StartViewer(), TTreeViewer)
    assert windowed == [{"paths": [str(laid_out[0])], "tree": "ev", "session": None}]


def test_a_window_already_served_gets_the_new_one_beside_it_and_start_viewer_returns(
    laid_out, windowed, monkeypatch
):
    """A window open means a loop is serving it, so this one is opened beside it and the macro
    goes on: a second loop inside the first would wait for a window nobody closes first."""
    held = _wrapped(laid_out, "ev")
    monkeypatch.setattr(qt, "run", lambda: pytest.fail("a loop is already serving a window"))
    qt.OPEN.append(object())
    ROOT.gROOT.SetBatch(False)
    assert isinstance(held.StartViewer(), TTreeViewer)
    assert windowed == [{"paths": [str(laid_out[0])], "tree": "ev", "session": None}]


def test_a_batch_session_opens_no_window_and_warns_as_root_does(laid_out, windowed, capsys):
    """ROOT's viewer has no window to show one in under ``-b``, and every harness runs macros so:
    ROOT says so in one warning on stderr, and a macro's output is compared with ROOT's."""
    held = _wrapped(laid_out, "ev")
    ROOT.gROOT.SetBatch(True)
    assert isinstance(held.StartViewer(), TTreeViewer)
    assert windowed == []
    said = capsys.readouterr()
    assert (said.out, said.err) == ("", BATCH_WARNING)


# -- the trees a window has nothing to open ---------------------------------------------------


def test_a_batch_session_warns_of_batch_and_not_of_a_tree_it_could_not_open(windowed, capsys):
    """The sentence a tree in memory gets is for a session that has a window to offer; in batch
    there is no window at all, so the batch check comes first and its warning is the only line."""
    tree = ROOT.TTree("inbatch", "a tree in no file")
    ROOT.gROOT.SetBatch(True)
    assert isinstance(tree.StartViewer(), TTreeViewer)
    assert windowed == []
    said = capsys.readouterr()
    assert (said.out, said.err) == ("", BATCH_WARNING)


def test_a_tree_still_being_written_says_what_to_run_once_the_file_is_closed(
    tmp_path, windowed, capsys
):
    """A tree being filled into a file that is open for writing is not in that file yet, so the
    sentence names the file and the command that opens it afterwards."""
    path = tmp_path / "writing.root"
    file = ROOT.TFile(str(path), "RECREATE")
    tree = ROOT.TTree("filling", "a tree being filled")
    x = np.zeros(1, dtype=np.float64)
    tree.Branch("x", x, "x/D")
    x[0] = 1.0
    tree.Fill()
    try:
        ROOT.gROOT.SetBatch(False)
        assert isinstance(tree.StartViewer(), TTreeViewer)
    finally:
        file.Close()
    assert windowed == []
    said = capsys.readouterr().err
    assert said.startswith(WHERE) and said.count("\n") == 1
    assert "still open for writing" in said and f"xrdroot view {path}" in said


def test_a_tree_in_no_file_is_told_to_write_one_and_open_that(windowed, capsys):
    """A tree made with no file open is in memory, and a window has no file to open on it."""
    tree = ROOT.TTree("inmemory", "a tree in no file")
    ROOT.gROOT.SetBatch(False)
    assert isinstance(tree.StartViewer(), TTreeViewer)
    assert windowed == []
    said = capsys.readouterr().err
    assert said.startswith(WHERE) and said.count("\n") == 1
    assert "in memory" in said and "xrdroot view FILE" in said


def test_a_tree_whose_file_was_closed_is_told_the_same_way(tmp_path, windowed, capsys):
    """The tree a macro wrote and closed is still the one in memory: its file is not open, and
    the entries here are the ones that were filled."""
    path = tmp_path / "written.root"
    file = ROOT.TFile(str(path), "RECREATE")
    tree = ROOT.TTree("done", "written and then closed")
    x = np.zeros(1, dtype=np.float64)
    tree.Branch("x", x, "x/D")
    x[0] = 2.0
    tree.Fill()
    tree.Write()
    file.Close()
    ROOT.gROOT.SetBatch(False)
    assert isinstance(tree.StartViewer(), TTreeViewer)
    assert windowed == []
    assert "in memory" in capsys.readouterr().err


def test_a_chain_of_files_is_told_the_viewer_shows_one_tree_of_one_file(laid_out, windowed, capsys):
    """A chain reads several files, and the window opens one tree of one: the sentence says so
    rather than opening a window on a file nobody named."""
    chain = ROOT.TChain("ev")
    chain.Add(str(laid_out[0]))
    ROOT.gROOT.SetBatch(False)
    assert isinstance(chain.StartViewer(), TTreeViewer)
    assert windowed == []
    assert "opens one tree of one file" in capsys.readouterr().err


# -- how the harnesses run a macro -----------------------------------------------------------


def test_a_macro_run_by_xrdroot_run_is_batch_without_being_told(tmp_path):
    """``xrdroot run`` is ``root -b -q``, and that is how the tutorial and suite harnesses run a
    macro: one that asks ``gROOT->IsBatch()`` has to be told batch, or its ``StartViewer``
    would open a window no harness has anyone to close."""
    macro = tmp_path / "batch.C"
    macro.write_text('void batch() { std::cout << gROOT->IsBatch() << std::endl; }\n')
    environment = dict(os.environ)
    source = str(Path(__file__).resolve().parents[1] / "src")
    environment["PYTHONPATH"] = os.pathsep.join((source, environment.get("PYTHONPATH", "")))
    environment[cache.ENVIRONMENT] = str(tmp_path / "cache")
    done = subprocess.run(
        [sys.executable, "-m", "xrdroot", "run", str(macro)],
        capture_output=True, text=True, env=environment, check=False, timeout=300,
    )  # fmt: skip
    assert (done.returncode, done.stdout) == (0, "1\n"), done.stderr
