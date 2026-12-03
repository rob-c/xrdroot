"""The regions a reader marks: their naming, their merging, and the three cuts they stand for.

A region is a name and two ends, and everything the workbench does with regions is this
arithmetic: a drag on a band is that band, a drag past it is a second band, and the cut two
bands stand for is a string a ROOT macro reads back unchanged. Each rule is checked here
without a workbench, so a failure says which rule went and not which gesture.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot.gui.bench import _regions
from xrdroot.gui.bench._columns import Kept, in_ranges
from xrdroot.viewsession import MarkedRegion


def _bands() -> tuple[MarkedRegion, ...]:
    """The two side bands of a B_s study, as the note writes them."""
    return (MarkedRegion("band 1", 5203.0, 5318.0), MarkedRegion("band 2", 5424.0, 5551.0))


def test_a_drag_where_nothing_is_marked_is_the_next_band() -> None:
    """``band 1``, ``band 2``: the number a reader would say out loud."""
    assert _regions.next_name(()) == "band 1"
    assert _regions.next_name(_bands()) == "band 3"
    assert _regions.next_name((MarkedRegion("low side", 1.0, 2.0),)) == "band 1"


def test_a_drag_over_a_band_joins_it_and_keeps_its_name() -> None:
    """Two overlapping bands are one band drawn twice: the union keeps the name it met."""
    widened = _regions.added(_bands(), 5300.0, 5400.0)
    assert [(one.name, one.low, one.high) for one in widened] == [
        ("band 1", 5203.0, 5400.0),
        ("band 2", 5424.0, 5551.0),
    ]


def test_a_drag_that_covers_both_bands_joins_both() -> None:
    """A band drawn across two others is one band, and the ends are the widest of them."""
    joined = _regions.added(_bands(), 5000.0, 5800.0)
    assert [(one.name, one.low, one.high) for one in joined] == [("band 1", 5000.0, 5800.0)]


def test_a_drag_given_backwards_covers_the_same_range_forwards() -> None:
    """A drag right to left is a drag: the ends are sorted, never trusted."""
    assert _regions.added((), 5.0, 2.0) == (MarkedRegion("band 1", 2.0, 5.0),)


def test_a_named_drag_is_called_what_the_click_that_made_it_said() -> None:
    """A peak marked from a click is ``peak``, and asking for it again is the same peak."""
    marked = _regions.added((), 4.0, 6.0, _regions.PEAK)
    assert marked == (MarkedRegion("peak", 4.0, 6.0),)


def test_a_band_is_kept_beside_the_others_in_the_order_the_axis_reads() -> None:
    """The regions are sorted however they were dragged, which is the order their cut reads in."""
    early = _regions.added(_bands(), 1000.0, 2000.0)
    assert [one.name for one in early] == ["band 3", "band 1", "band 2"]


def test_a_band_moves_under_its_own_name() -> None:
    """A band being dragged keeps its name, which a name that moved under the mouse would not."""
    moved = _regions.moved(_bands(), "band 1", 5250.0, 5400.0)
    assert [(one.name, one.low, one.high) for one in moved] == [
        ("band 1", 5250.0, 5400.0),
        ("band 2", 5424.0, 5551.0),
    ]


def test_a_band_dragged_onto_another_swallows_it_and_keeps_its_own_name() -> None:
    """The band the reader is holding is the band that survives the join."""
    moved = _regions.moved(_bands(), "band 2", 5300.0, 5600.0)
    assert [(one.name, one.low, one.high) for one in moved] == [("band 2", 5203.0, 5600.0)]


def test_a_band_that_is_not_there_cannot_be_moved_renamed_or_removed() -> None:
    """Each refusal names the regions that are marked, because that is what a reader wants next."""
    for action in (
        lambda: _regions.moved(_bands(), "band 9", 0.0, 1.0),
        lambda: _regions.renamed(_bands(), "band 9", "x"),
        lambda: _regions.without(_bands(), "band 9"),
    ):
        with pytest.raises(ValueError, match="no region called 'band 9' is marked"):
            action()


def test_two_regions_cannot_be_called_the_same_thing() -> None:
    """A name that two bands answered to would make a removal a question."""
    with pytest.raises(ValueError, match="already marked"):
        _regions.renamed(_bands(), "band 1", "band 2")


def test_a_region_renamed_to_nothing_keeps_the_name_it_had() -> None:
    """An empty label is not a name: the band stays findable."""
    assert [one.name for one in _regions.renamed(_bands(), "band 1", "  ")] == [
        "band 1",
        "band 2",
    ]


def test_a_region_can_be_renamed_and_taken_off() -> None:
    """A label is a label: renaming one band leaves the other exactly as it was."""
    renamed = _regions.renamed(_bands(), "band 1", "low side")
    assert [(one.name, one.low) for one in renamed] == [("low side", 5203.0), ("band 2", 5424.0)]
    assert [one.name for one in _regions.without(_bands(), "band 2")] == ["band 1"]


def test_the_cut_the_regions_stand_for_is_the_line_the_region_line_shows() -> None:
    """Character for character the note's: each band half open, the bands joined with ``||``."""
    assert _regions.cut_of("mass", _bands()) == (
        "(5203 <= mass && mass < 5318) || (5424 <= mass && mass < 5551)"
    )
    assert _regions.cut_of("mass", ()) == ""


def test_a_cut_is_read_as_a_value_and_asked_for_as_a_verb() -> None:
    """The note names these ``region_cut()`` and the line shows them: one type answers both.

    A cut is a string of characters, so a face puts it beside the regions as a value; the same
    object called is the same text, so a caller that asks has what it asked for either way.
    """
    cut = _regions.cut_of("mass", _bands())
    assert isinstance(cut, str) and cut() == cut
    assert cut() == "(5203 <= mass && mass < 5318) || (5424 <= mass && mass < 5551)"
    assert _regions.outside("mass", _bands())().startswith("!(")
    assert _regions.between("mass", _bands())() == "(5318 <= mass && mass < 5424)"


def test_what_the_regions_cut_out_is_that_line_negated() -> None:
    """One condition, negated whole: a band's outside is not a band."""
    assert _regions.outside("mass", _bands()) == (
        "!((5203 <= mass && mass < 5318) || (5424 <= mass && mass < 5551))"
    )


def test_the_gaps_between_two_bands_are_the_signal_window() -> None:
    """What lies between two side bands is where the peak is, and it is one range each."""
    assert _regions.between("mass", _bands()) == "(5318 <= mass && mass < 5424)"
    three = (*_bands(), MarkedRegion("band 3", 5600.0, 5700.0))
    assert _regions.between("mass", three) == (
        "(5318 <= mass && mass < 5424) || (5551 <= mass && mass < 5600)"
    )


def test_what_lies_between_needs_two_bands_with_a_gap_between_them() -> None:
    """One band has one gap and it is everything else; touching bands have none at all."""
    with pytest.raises(ValueError, match="needs two of them"):
        _regions.between("mass", (_bands()[0],))
    touching = (MarkedRegion("a", 1.0, 2.0), MarkedRegion("b", 2.0, 3.0))
    with pytest.raises(ValueError, match="nothing lies between them"):
        _regions.between("mass", touching)


def test_the_regions_a_fit_is_made_to_are_their_two_ends() -> None:
    """A fit takes pairs, so the regions it is made to are handed over as pairs."""
    assert _regions.fitted(_bands()) == ((5203.0, 5318.0), (5424.0, 5551.0))
    assert _regions.fitted(()) == ()


def test_the_entries_a_region_holds_are_the_ones_its_cut_passes_and_not_a_sum_of_bars() -> None:
    """The count is exact: an edge inside a bin does not round the bin in or out.

    The note's promise beside the region line is that the number it shows is the number the cut
    passes - the one the footer says after *Keep only these*, and the one ``GetEntries`` prints in
    ROOT - and never a sum of the bars the picture happens to draw. The column below is drawn on a
    grid of one unit with an entry either side of each edge of the region, so the bars would say
    six and the cut passes two; the count that is exact is the one taken from the column, and it
    costs a sort and two binary searches rather than a pass over the file.
    """
    column = np.array([0.4, 1.2, 1.4, 1.6, 1.8, 2.6])
    kept = Kept(("m",), {"m": column})
    assert in_ranges(kept.sorted("m"), [(1.3, 1.7)]) == 2
    assert in_ranges(kept.sorted("m"), [(0.3, 0.5), (2.5, 2.7)]) == 2
    assert in_ranges(kept.sorted("m"), [(0.5, 2.5)]) == 4
    assert in_ranges(kept.sorted("m"), []) == 0 and in_ranges(np.array([]), [(0.0, 1.0)]) == 0
    edges, bars = np.array([0.0, 1.0, 2.0, 3.0]), np.array([1.0, 4.0, 1.0])
    assert _bar_sum((MarkedRegion("band 1", 1.3, 1.7),), edges, bars) == 4  # bins, not entries


def _bar_sum(regions: tuple[MarkedRegion, ...], edges: np.ndarray, bars: np.ndarray) -> float:
    """What the bars say a region holds: a bin counts whole when its centre is inside it."""
    centres = (edges[:-1] + edges[1:]) / 2
    taken = np.zeros(bars.shape, dtype=bool)
    for one in regions:
        taken |= (centres >= one.low) & (centres < one.high)
    return float(bars[taken].sum())
