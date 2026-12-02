"""The gallery: every way of drawing, as ROOT's own options and the words a reader is offered.

The table is data, so what is held here is the table - the order, the plain name beside each
option, how many expressions each way of drawing takes, how finely each is binned and how many
entries each samples - together with the two questions the workbench asks of it: which cards
belong to a picture of this many expressions, and which of them is the picture's default.
"""

from __future__ import annotations

import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui.bench.charts import (
    BINS,
    CHARTS,
    SAMPLE,
    Chart,
    bins_of,
    charts_for,
    default_chart,
)


def test_each_card_is_root_s_own_option_and_the_words_a_reader_is_offered() -> None:
    assert CHARTS[0] == Chart("HIST", "Histogram", 1)
    assert CHARTS[-1] == Chart("PCOL", "3-D colour", 3)
    named = {one.option: one.name for one in CHARTS}
    assert named["E1"] == "Points" and named["COLZ"] == "Heat map"
    assert named["LEGO2"] == "Lego" and named["SURF1"] == "Surface"
    assert named["P"] == "3-D scatter" and named["PROF"] == "Profile"


def test_the_gallery_offers_every_way_of_drawing_in_the_design_s_order() -> None:
    assert [one.option for one in charts_for(1)] == ["HIST", "E1"]
    assert [one.option for one in charts_for(2)] == [
        "COLZ", "SCAT", "BOX", "CONT", "LEGO2", "SURF1", "PROF"
    ]
    assert [one.option for one in charts_for(3)] == ["P", "PCOL"]
    # every card takes one, two or three expressions and the table is grouped by that
    assert [one.expressions for one in CHARTS] == [1, 1, 2, 2, 2, 2, 2, 2, 2, 3, 3]


def test_a_number_of_expressions_root_has_no_draw_for_offers_no_cards() -> None:
    assert charts_for(0) == () and charts_for(4) == ()
    assert charts_for("2") == ()  # a count written as text is not the number of them


def test_the_default_chart_is_the_first_card_of_its_group() -> None:
    assert default_chart(1) == "HIST"
    assert default_chart(2) == "COLZ"
    assert default_chart(3) == "P"


def test_a_picture_of_no_expressions_or_of_four_is_refused_in_a_sentence() -> None:
    for count in (0, 4):
        with pytest.raises(UnsupportedFeatureError, match="one, two or three expressions"):
            default_chart(count)


def test_a_binned_chart_has_the_count_of_bins_the_design_gives_it() -> None:
    assert (bins_of("COLZ"), bins_of("BOX"), bins_of("CONT")) == (44, 22, 40)
    assert (bins_of("LEGO2"), bins_of("SURF1"), bins_of("PROF")) == (30, 34, 40)
    assert bins_of("SCAT") == 40  # a chart the table does not bin takes the plain count
    assert BINS["COLZ"] == 44


def test_a_scatter_draws_fewer_entries_in_space_than_on_a_plane() -> None:
    """A disc in space is larger and more opaque than one on a plane, so the 3-D charts draw
    fewer of them and the picture still reads as a cloud."""
    assert SAMPLE == {"SCAT": 9_000, "P": 5_000, "PCOL": 5_000}
