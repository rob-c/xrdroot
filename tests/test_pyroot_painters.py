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
