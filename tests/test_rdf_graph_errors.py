"""``RDataFrame::GraphAsymmErrors``: a point per entry with a bar of its own each side."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.rdf import RDataFrame, variations_for


def _frame() -> RDataFrame:
    return (
        RDataFrame(5)
        .Define("x", "rdfentry_ * 1.0")
        .Define("y", "x * x")
        .Define("left", "0.5")
        .Define("right", "x * 0.25")
        .Define("down", "1.0")
        .Define("above", "y * 0.5")
    )


def test_each_entry_is_a_point_with_its_four_bars_in_the_order_of_the_entries() -> None:
    graph = _frame().GraphAsymmErrors("x", "y", "left", "right", "down", "above").GetValue()
    assert (graph.classname, graph.name, graph.title) == ("TGraphAsymmErrors", "y_vs_x", "y vs x")
    assert graph.x.tolist() == [0.0, 1.0, 2.0, 3.0, 4.0]
    assert graph.y.tolist() == [0.0, 1.0, 4.0, 9.0, 16.0]
    assert [side.tolist() for side in graph.xerr] == [[0.5] * 5, [0.0, 0.25, 0.5, 0.75, 1.0]]
    assert [side.tolist() for side in graph.yerr] == [[1.0] * 5, [0.0, 0.5, 2.0, 4.5, 8.0]]


def test_bars_that_are_even_still_make_a_graph_of_uneven_ones() -> None:
    """ROOT's action fills a ``TGraphAsymmErrors`` whatever the bars turn out to be - zeros
    along an axis that has none included, which is how ROOT says to leave an axis bare."""
    frame = _frame().Define("zero", "0.0")
    graph = frame.GraphAsymmErrors("x", "y", "zero", "zero", "down", "down").GetValue()
    assert graph.classname == "TGraphAsymmErrors"
    assert [side.tolist() for side in graph.xerr] == [[0.0] * 5, [0.0] * 5]
    assert [side.tolist() for side in graph.yerr] == [[1.0] * 5, [1.0] * 5]


def test_a_column_of_collections_gives_a_point_for_each_element() -> None:
    frame = RDataFrame(2).Define("v", lambda: np.array([1.0, 2.0, 3.0]))
    graph = frame.GraphAsymmErrors("v", "v", "v", "v", "v", "v").GetValue()
    assert graph.x.tolist() == [1.0, 2.0, 3.0] * 2
    assert graph.yerr[1].tolist() == [1.0, 2.0, 3.0] * 2


def test_with_a_column_left_out_the_six_are_the_frames_default_columns(tmp_path: Path) -> None:
    path = tmp_path / "in.root"
    with xrdroot.create(path) as out:
        out["t"] = {name: np.arange(3.0) + at for at, name in enumerate("abcdefg")}
    with RDataFrame("t", str(path), list("abcdefg")) as frame:
        graph = frame.GraphAsymmErrors("g", "g", "", "g", "g", "g").GetValue()
    assert (graph.name, graph.x.tolist(), graph.y.tolist()) == ("b_vs_a", [0, 1, 2], [1, 2, 3])
    assert [side.tolist() for side in graph.xerr] == [[2.0, 3.0, 4.0], [3.0, 4.0, 5.0]]
    assert [side.tolist() for side in graph.yerr] == [[4.0, 5.0, 6.0], [5.0, 6.0, 7.0]]
    with RDataFrame("t", str(path), ["a", "b"]) as few, pytest.raises(
        TypeError, match="GraphAsymmErrors was given no column"
    ):
        few.GraphAsymmErrors()


def test_the_graph_of_each_variation_is_filled_apart_with_roots_numbers() -> None:
    """ROOT's ``VaryGraphAsymmErrors``: means 4.5, 3.5 and 5.5."""
    varied = (
        RDataFrame(10)
        .Define("x", "rdfentry_ * 1.0")
        .Vary("x", lambda x: np.stack([x - 1.0, x + 1.0], 1), ["0", "1"], columns=["x"])
    )
    graphs = variations_for(varied.GraphAsymmErrors("x", "x", "x", "x", "x", "x"))
    assert graphs.keys() == ["nominal", "x:0", "x:1"]
    assert [float(np.mean(graphs[key].x)) for key in graphs.keys()] == [4.5, 3.5, 5.5]
    assert graphs["x:0"].xerr[0].tolist() == [float(at - 1) for at in range(10)]


def test_pyroot_gives_roots_graph_and_names_each_variations_after_the_nominal() -> None:
    frame = ROOT.RDataFrame(10).Define("x", "(int)rdfentry_")
    varied = frame.Vary("x", "ROOT::RVecI{x - 1, x + 1}", 2)
    booked = varied.GraphAsymmErrors["int", "int", "int", "int", "int", "int"](
        "x", "x", "x", "x", "x", "x"
    )
    graphs = ROOT.RDF.Experimental.VariationsFor(booked)
    assert isinstance(booked.GetValue(), ROOT.TGraphAsymmErrors)
    assert [graphs[key].GetMean() for key in graphs.GetKeys()] == [4.5, 3.5, 5.5]
    assert (booked.GetErrorXhigh(3), graphs["x:0"].GetErrorYlow(3)) == (3.0, 2.0)
    # Asked for twice, a variation's graph is the one object, still under its own name.
    assert graphs["x:1"] is graphs["x:1"]
    assert [graphs[key].GetName() for key in graphs.GetKeys()] == [
        "x_vs_x", "x_vs_x_x_0", "x_vs_x_x_1",
    ]  # fmt: skip
