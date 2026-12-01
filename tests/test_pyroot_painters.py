"""THistPainter: the painter a histogram's class is registered with."""

from __future__ import annotations

import xrdroot.pyroot as ROOT
from xrdroot.painting import painter_for
from xrdroot.pyroot.graphics.painters import HISTOGRAMS, THistPainter


class _Drawn:
    """A histogram that records the option it was drawn with."""

    def __init__(self) -> None:
        self.options: list[str] = []

    def Draw(self, option: str = "") -> str:
        self.options.append(option)
        return f"drawn {option}"


def test_the_painter_draws_through_the_histogram_it_is_given():
    hist = _Drawn()
    painter = THistPainter(hist)
    assert painter.Paint("COLZ") == "drawn COLZ"
    assert hist.options == ["COLZ"]


def test_a_painter_without_a_histogram_draws_nothing():
    assert THistPainter().Paint("HIST") is None


def test_the_seam_hands_the_primitive_to_the_painter():
    hist = _Drawn()
    painter = THistPainter()
    assert painter.paint(None, hist, "SAME") == "drawn SAME"
    assert painter.hist is hist


def test_every_histogram_class_finds_this_painter():
    for name in HISTOGRAMS:
        assert isinstance(painter_for(name), THistPainter), name


def test_the_painter_is_in_the_root_namespace():
    assert ROOT.THistPainter is THistPainter


def test_the_painter_draws_by_whichever_backend_is_named():
    """Row 2 of the unification, on the painter: one conversion, every renderer."""
    histogram = ROOT.TH1F("h", "h", 4, 0.0, 4.0)
    for value in (0.5, 1.5, 1.5, 2.5):
        histogram.Fill(value)
    painter = THistPainter()
    turned = painter.paint(None, histogram, "HIST", backend="plotly")
    assert type(turned).__name__ == "Figure" and turned.data[0].line.shape == "hv"
    assert painter.hist is histogram


def test_the_painter_draws_a_root_object_by_its_engine_with_any_backend():
    histogram = ROOT.TH1F("h", "h", 4, 0.0, 4.0)
    histogram.Fill(1.5)
    drawn = THistPainter().paint(None, histogram, "", backend="bokeh")
    assert drawn.__class__.__name__ == "figure"  # not bound to the canvas's renderer
