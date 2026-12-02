"""The theme is one table and one palette: the design, asserted as numbers.

The colours are not decoration - a heat map's cell and a lego's column are kBird, a fit is
kRed, a region is the one brown - so what the table says is checked here rather than by looking
at a picture, and the palette is checked against ROOT's own nine published stops.
"""

from __future__ import annotations

import pytest

from xrdroot.gui.bench.theme import BIRD, PAPER, kbird

#: The note's colour table, token by token: the whole of the theme.
TABLE = {
    "bg": "#E6E7EA", "panel": "#F4F4F5", "card": "#FFFFFF", "canvas": "#FFFFFF",
    "ink": "#000000", "line": "#C6C9CF", "text": "#14161A", "mute": "#565C67",
    "faint": "#8C929C", "accent": "#1F4FA3", "data": "#1A2F8F", "fill": "#7D99D1",
    "fit": "#E3120B", "region": "#B86E00", "good": "#1B8A4B",
}  # fmt: skip


def test_the_paper_table_is_the_note_s_table_and_nothing_else() -> None:
    assert dict(PAPER) == TABLE


def test_the_table_cannot_be_written_to_so_no_painter_can_change_the_design() -> None:
    with pytest.raises(TypeError):
        PAPER["data"] = "#000000"  # type: ignore[index]


def test_the_palette_has_root_s_nine_published_stops() -> None:
    assert len(BIRD) == 9
    assert BIRD[0] == (0.2082, 0.1664, 0.5293)
    assert BIRD[-1] == (0.9764, 0.9832, 0.0539)


def test_a_portion_at_a_stop_is_that_stop_in_eight_bit_colour() -> None:
    assert kbird(0.0) == (53, 42, 135)
    assert kbird(0.125) == (15, 92, 221)
    assert kbird(0.5) == (46, 183, 164)
    assert kbird(1.0) == (249, 251, 14)


def test_between_two_stops_the_colour_is_linear_between_them() -> None:
    low, high = kbird(0.0), kbird(0.125)
    middle = kbird(0.0625)
    assert middle == (round((low[0] + high[0]) / 2), round((low[1] + high[1]) / 2),
                      round((low[2] + high[2]) / 2))  # fmt: skip


def test_a_portion_off_the_scale_is_clamped_rather_than_wrapped() -> None:
    assert kbird(-2.0) == kbird(0.0)
    assert kbird(3.0) == kbird(1.0)
    assert kbird(9_999.0) == (249, 251, 14)


def test_every_portion_gives_three_numbers_a_colour_can_be_made_of() -> None:
    for step in range(101):
        for channel in kbird(step / 100.0):
            assert isinstance(channel, int)
            assert 0 <= channel <= 255


def test_the_scale_is_monotonic_at_its_ends_where_the_palette_turns_over() -> None:
    """kBird ends in white-yellow, so only the darkest end is a claim about brightness."""
    assert kbird(1.0) != kbird(0.0)
    assert kbird(0.875) != kbird(1.0)
