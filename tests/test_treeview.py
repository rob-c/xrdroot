"""The spreadsheet over a tree: columns with types, pages of rows, one cut everywhere.

The viewer owns no reading, cutting or drawing — a page is ``TTree.arrays`` over a
window, a plot is ``treedraw.draw``, a cut is the expression string both already take.
These tests are the contract: what the viewer answers is what the analysis gets.
"""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np
import pytest

from xrdroot import Graph, Histogram, create, open_root
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.treeview import Column, TTreeViewer

ENTRY = np.arange(100)


@pytest.fixture(scope="module")
def tree(tmp_path_factory):
    """go-hep's tree: x runs 0..99, y is -x, n is x as an int32, ok says x is even."""
    path = tmp_path_factory.mktemp("viewer") / "tree.root"
    with create(str(path)) as f:
        f["tree"] = {
            "x": ENTRY.astype(np.float64),
            "y": -ENTRY.astype(np.float64),
            "n": ENTRY.astype(np.int32),
            "ok": ENTRY % 2 == 0,
        }
    with open_root(str(path)) as f:
        yield f["tree"]


def test_the_viewer_refuses_what_is_not_a_tree():
    with pytest.raises(UnsupportedFeatureError, match="shows a tree's columns"):
        TTreeViewer(object())


def test_the_viewer_takes_a_pyroot_tree_its_engine_underneath():
    from xrdroot.pyroot import TH1F, TCanvas

    histogram = TH1F("h", "h", 4, 0.0, 4.0)
    histogram.Fill(1.0)
    with pytest.raises(UnsupportedFeatureError, match="shows a tree's columns"):
        TTreeViewer(histogram)
    with pytest.raises(UnsupportedFeatureError, match="shows a tree's columns"):
        TTreeViewer(TCanvas("c", "c"))


def test_the_columns_come_with_their_types_and_shapes(tree):
    viewer = TTreeViewer(tree)
    assert len(viewer) == 100 and viewer.entries == 100
    found = {column.name: column for column in viewer.columns()}
    assert found["x"] == Column("x", "float64", False, None)
    assert found["n"].type == "int32" and found["n"].jagged is False
    assert {column.name for column in viewer.columns()} >= {"x", "y", "n", "ok"}
    assert all(column.group is None for column in viewer.columns())


def test_the_unreadable_carry_their_reasons_not_silence(tree):
    assert TTreeViewer(tree).unreadable() == {}


def test_a_page_is_the_window_the_cut_applied(tree):
    viewer = TTreeViewer(tree)
    assert list(viewer[10:15]["x"]) == pytest.approx([10.0, 11.0, 12.0, 13.0, 14.0])
    viewer.cut = "n > 10"
    page = viewer[0:100]
    assert next(iter(page["n"])) == 11 and list(page["n"])[-1] == 99
    viewer.cut = ""
    one = viewer[7]
    assert one["x"] == pytest.approx(7.0) and one["n"] == 7 and one["ok"] is np.False_


def test_a_page_reads_a_cut_that_names_a_polygon(tree):
    """A ``TCutG``'s name is a boolean wherever a selection is read, and a page is a selection.

    The grid of entries is read through :meth:`TTreeViewer.page`, so a kept cut naming a polygon
    has to reach the engine with the corner test the name stands for - the same names
    :meth:`TTreeViewer.values` and ``TTreeViewer.plot`` already pass, or the Entries tab of a
    window with a polygon region could not be counted at all.
    """
    viewer = TTreeViewer(tree)
    viewer.polygons = {"cutg1": "x >= 2 && x < 5 && y > -5 && y <= 0"}
    viewer.cut = "cutg1"
    page = viewer.page(0, None, ["x", "y"])
    assert list(page["x"]) == [2.0, 3.0, 4.0]
    assert list(page["y"]) == [-2.0, -3.0, -4.0]


def test_a_column_string_is_roots_spelling_of_a_list(tree):
    page = TTreeViewer(tree).page(0, 3, "x:y")
    assert list(page["x"]) == [0.0, 1.0, 2.0] and list(page["y"]) == [0.0, -1.0, -2.0]


def test_the_window_is_clamped_to_the_tree_it_is_a_window_over(tree):
    viewer = TTreeViewer(tree)
    assert len(viewer.page(90, 999)["x"]) == 10
    assert len(viewer.page(-5, 3)["x"]) == 3


def test_one_cut_reaches_the_page_and_the_plot_together(tree):
    viewer = TTreeViewer(tree)
    whole = viewer.plot("x")
    assert isinstance(whole, Histogram) and whole.selected == 100
    viewer.cut = "n > 50"
    page = viewer[0:100]
    assert next(iter(page["n"])) == 51
    cut_histogram = viewer.plot("x")
    assert cut_histogram.selected == 49
    assert viewer.plot("x", cut="n > 90").selected == 9  # a plot can ask for another cut


def test_a_two_column_expression_is_the_scatter_of_one_gesture(tree):
    drawn = TTreeViewer(tree).plot("y:x")  # ROOT books the 2-D histogram the SCAT draws
    assert isinstance(drawn, Histogram) and drawn.selected == 100
    graph = TTreeViewer(tree).plot("y:x", option="AP")  # and the graph when asked for
    assert isinstance(graph, Graph) and graph.selected == 100


def test_the_text_page_is_scans_own_table_the_cut_applied(tree):
    viewer = TTreeViewer(tree)
    assert "*    Row   *" in viewer.text() and "*       99 *" in viewer.text()
    viewer.cut = "n < 3"
    table = viewer.text("x:n")
    assert "==> 3 selected entries" in table and "*    Row   *         x *" in table
    assert "*        3 *" not in table


def test_cuts_are_kept_by_name_and_made_live_in_one_gesture(tree):
    viewer = TTreeViewer(tree)
    assert viewer.add_cut("tight", "n > 50") is viewer
    assert viewer.cut == "n > 50" and viewer.named_cuts == {"tight": "n > 50"}
    assert next(iter(viewer[0:100]["n"])) == 51


def test_the_repr_lists_the_schema_and_the_live_cut(tree):
    viewer = TTreeViewer(tree)
    assert "<TTreeViewer: 100 entries, " in repr(viewer) and "float64" in repr(viewer)
    assert "cut 'n > 50'" in repr(TTreeViewer(tree).add_cut("k", "n > 50"))


def test_a_tree_with_no_readable_columns_lists_its_head_only():
    class _Empty:
        num_entries = 0
        branches: ClassVar[dict[str, Any]] = {}
        unreadable: ClassVar[dict[str, str]] = {}

        def arrays(self, *arguments: Any, **given: Any) -> dict:
            return {}

        def readable(self) -> list[str]:
            return []

        def groups(self) -> list[str]:
            return []

        def typenames(self) -> dict[str, str]:
            return {}

    viewer = TTreeViewer(_Empty())
    assert repr(viewer) == "<TTreeViewer: 0 entries, 0 columns>"
    assert viewer.columns() == [] and viewer.page() == {} and viewer.unreadable() == {}

    class _Muon:
        is_jagged = False

    class _Split(_Empty):
        branches: ClassVar[dict[str, Any]] = {"muons.pt": _Muon()}
        unreadable: ClassVar[dict[str, str]] = {
            "muons": "a split object is read through its members",
        }

        def readable(self) -> list[str]:
            return ["muons.pt"]

        def groups(self) -> list[str]:
            return ["jets", "muons"]  # the wrong group first: the owner is found by prefix

        def typenames(self) -> dict[str, str]:
            return {"muons.pt": "float32"}

    split = TTreeViewer(_Split())
    assert split.columns() == [Column("muons.pt", "float32", False, "muons")]
    assert split.unreadable() == {"muons": "a split object is read through its members"}
    assert "muons.pt" in repr(split)
