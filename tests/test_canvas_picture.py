"""A pad's data as pictures, and a pad drawn by any backend - the unification's third row."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.canvas import DATA
from xrdroot.canvas.model import _by_backend
from xrdroot.plot.model import Picture


def canvas_with_histogram():
    held = ROOT.TCanvas("c", "c", 400, 300)
    histogram = ROOT.TH1D("h", "h", 4, 0.0, 4.0)
    for value in (0.5, 1.5, 1.5, 2.5):
        histogram.Fill(value)
    histogram.Draw("HIST")
    from xrdroot.pyroot.graphics.snapshot import model

    return model(held)


def test_the_data_classes_are_the_engines_a_pad_holds():
    from xrdroot.function import Function
    from xrdroot.graph import Graph
    from xrdroot.hist import Histogram

    assert Histogram in DATA and Graph in DATA and Function in DATA


def test_a_pad_pictures_its_data_in_the_order_it_was_drawn():
    canvas = canvas_with_histogram()
    pictures = canvas.picture()
    assert len(pictures) == 1 and isinstance(pictures[0], Picture)
    assert len(pictures[0].layers) == 1


def test_a_pad_without_data_pictures_nothing():
    empty = ROOT.TCanvas("c", "c", 400, 300)
    from xrdroot.pyroot.graphics.snapshot import model

    assert model(empty).picture() == []


def test_a_pad_draws_by_whichever_backend_is_named():
    canvas = canvas_with_histogram()
    figure = canvas.plot(backend="plotly")
    assert type(figure).__name__ == "Figure" and len(figure.data) == 1
    assert canvas.plot(backend="bokeh").__class__.__name__ == "figure"
    assert "█" in str(canvas.plot(backend="text"))


def test_the_default_drawing_is_unchanged_matplotlib():
    from matplotlib.figure import Figure

    assert isinstance(canvas_with_histogram().plot(), Figure)


def test_a_subpad_pictures_its_data_and_draws_by_a_backend_too():
    held = ROOT.TCanvas("c", "c", 400, 300)
    held.Divide(2, 1)
    held.cd(1)
    histogram = ROOT.TH1D("h", "h", 4, 0.0, 4.0)
    histogram.Fill(1.5)
    histogram.Draw("HIST")
    from xrdroot.canvas import Pad
    from xrdroot.pyroot.graphics.snapshot import model

    subs = [entry for entry, _ in model(held).primitives if isinstance(entry, Pad)]
    assert len(subs) == 2 and len(subs[0].picture()) == 1
    assert "█" in str(subs[0].plot(backend="text"))  # the pad's own path, unwrapped by the canvas


def test_by_backend_draws_each_picture_onto_one_figure():
    held = ROOT.TH1D("h", "h", 4, 0.0, 4.0)
    held.Fill(1.5)
    from xrdroot.plot import picture

    figure = _by_backend([picture(held._xrd, "HIST"), picture(held._xrd, "")], "plotly")
    assert len(figure.data) == 2


def test_a_picture_refuses_what_it_cannot_draw():
    from xrdroot.plot import picture

    with pytest.raises(TypeError, match="is not something plot"):
        picture("a string")
