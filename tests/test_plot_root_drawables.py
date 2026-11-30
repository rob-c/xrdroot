"""ROOT's own drawables in plot(): the seam where every backend meets them.

A ROOT class a macro draws - ``TH1D``, ``TGraph2D``, ``TF1`` - holds the engine object it
was made from as ``_xrd``, and :func:`xrdroot.plot.picture` now draws that: the same option
read the same way, the same layers, whichever backend renders them. This is the file that
keeps that seam honest - one row of objects, one row of backends.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.plot import plot
from xrdroot.plot.build import _engine


def histogram():
    held = ROOT.TH1D("h", "a histogram", 4, 0.0, 4.0)
    for value in (0.5, 1.5, 1.5, 2.5):
        held.Fill(value)
    return held


def test_a_root_drawable_is_its_engine_object():
    held = histogram()
    assert _engine(held) is held._xrd
    assert _engine(held._xrd) is held._xrd
    assert _engine("a string") == "a string"


@pytest.mark.parametrize(
    "backend, kind",
    [("plotly", "Figure"), ("bokeh", "figure")],
)
def test_every_backend_draws_a_root_histogram(backend, kind):
    drawn = plot(histogram(), backend=backend)
    assert type(drawn).__name__.lower() == kind.lower()


def test_the_text_backend_draws_a_root_histogram_as_art():
    drawn = str(plot(histogram(), backend="text"))
    assert "a histogram" in drawn and "█" in drawn


def test_a_root_histogram_draws_the_layers_its_engine_object_draws():
    held = histogram()
    from_root = plot(held, backend="plotly")
    from_engine = plot(held._xrd, backend="plotly")
    assert [trace.type for trace in from_root.data] == [t.type for t in from_engine.data]
    assert [list(trace.x) for trace in from_root.data] == [
        list(trace.x) for trace in from_engine.data
    ]


def test_a_graph_two_dee_is_a_cloud_of_points_in_space():
    graph = ROOT.TGraph2D()
    for at in range(4):
        graph.SetPoint(at, at, at % 2, at * 1.0)
    drawn = plot(graph, backend="plotly")
    assert drawn.data[0].type == "scatter3d"
    assert len(drawn.data[0].x) == 4


def test_the_option_is_read_the_root_way_whichever_backend_draws():
    heat = ROOT.TH2D("h2", "a grid", 3, 0.0, 3.0, 3, 0.0, 3.0)
    heat.Fill(1.0, 1.0)
    assert plot(heat, backend="plotly", option="COLZ").data[0].type == "heatmap"
    assert plot(heat, backend="plotly", option="CONT").data[0].type == "contour"


def test_a_function_is_sampled_by_whichever_backend_draws_it():
    drawn = plot(ROOT.TF1("f", "x*x", 0.0, 1.0), backend="plotly")
    assert drawn.data[0].type == "scatter"
    assert drawn.data[0].y[0] == pytest.approx(0.0)
    assert drawn.data[0].y[-1] == pytest.approx(1.0)
