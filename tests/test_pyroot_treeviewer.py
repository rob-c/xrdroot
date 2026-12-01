"""ROOT's tree viewer by its own name: TTreeViewer and StartViewer open the spreadsheet."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot import create, open_root
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot import trees
from xrdroot.pyroot.trees.viewer import TTreeViewer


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


def test_the_viewer_refuses_what_is_not_a_tree():
    with pytest.raises(UnsupportedFeatureError, match="shows a tree's columns"):
        TTreeViewer("tree")
