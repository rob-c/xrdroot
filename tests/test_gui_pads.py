"""The pad that turns over: which pads ask for three dimensions, and the page that shows it.

``pads.deep`` reads what a pad drew; ``pads.page`` is the plotly page of the same data -
the drawing a ``LEGO``, ``SURF`` or ``ISO`` option asked for, which the flat raster
cannot show. Both read the pad through its own objects, so nothing here imports the
layer that built the pad.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as R
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui import pads


def canvas_of(option: str):
    held = R.TCanvas("c", "c", 200, 150)
    histogram = R.TH2F("h2", "h2", 3, 0.0, 3.0, 3, 0.0, 3.0)
    histogram.Fill(1.0, 1.0)
    histogram.Draw(option)
    return held


def test_a_deep_option_on_a_pad_is_reported_by_what_it_drew():
    for option in ("SURF", "LEGO", "ISO", "col lego2z", "surf1z"):
        assert pads.deep(canvas_of(option)) is True
    assert pads.deep(canvas_of("COLZ")) is False


def test_a_plain_pad_is_not_deep_even_when_it_holds_a_histogram():
    held = R.TCanvas("c", "c", 200, 150)
    histogram = R.TH1F("h", "h", 4, 0.0, 4.0)
    histogram.Fill(1.0)
    histogram.Draw()
    assert pads.deep(held) is False


def test_an_object_without_primitives_is_not_deep():
    assert pads.deep(object()) is False


def test_the_page_is_plotly_carrying_the_surface_it_asked_for():
    html = pads.page(canvas_of("SURF"))
    assert "Plotly.newPlot" in html and "plotly.js" in html  # plotly travels with the page


def test_the_page_skips_the_chrome_and_turns_over_the_data():
    held = canvas_of("LEGO")
    held.BuildLegend()  # a legend is chrome: recorded, not data, and never paged
    html = pads.page(held)
    assert "Plotly.newPlot" in html


def test_the_embedded_fragment_is_the_one_div_not_a_whole_document():
    held = canvas_of("SURF")
    fragment = pads.page(held, full_html=False)
    assert fragment.lstrip().startswith("<div") and "<!doctype" not in fragment


def test_a_page_refuses_a_pad_with_nothing_drawn_on_it():
    with pytest.raises(UnsupportedFeatureError, match="holds no data to turn over"):
        pads.page(R.TCanvas("nothing", "nothing", 100, 100))
