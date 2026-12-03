"""The region line: what the regions hold, what can be done with them, and the cut they write.

The line is the note's replacement for the first window's one-range bar, so what is checked here
is what that bar promised moved to the set of regions: the count and the cut are the workbench's
own answers and follow every gesture, the three cuts are exactly the three ``keep_regions`` keeps,
and the pad's report of a gesture - a drag, an edge, a typed label, a cross - is translated into
one workbench call and not two. The translation is a plain function, so it is checked without a
window as well as with one.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import qtbenchsupport as support
from xrdroot.gui.bench.plotdata import Band
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.regionline import (
    CUT_HINT,
    NOTHING,
    OFFERS,
    RegionLine,
    follow,
    rounded,
    sentence,
    wanted,
)


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no line left open for the next test."""
    qt.application()
    yield
    support.close_windows()


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return support.demo_file(tmp_path_factory.mktemp("demo"))


@pytest.fixture()
def workbench(demo: Path) -> Workbench:
    """A workbench over the demo file, its tree current and its mass branch drawn."""
    held = Workbench()
    held.open(demo)
    held.activate("demo.root:events/m")
    yield held
    support.shut(held)


@pytest.fixture()
def line(workbench: Workbench) -> Any:
    """The line over that workbench, redrawing whenever the workbench says the plot changed."""
    made = RegionLine(workbench)
    workbench.listeners.append(lambda topic: made.refresh() if topic == "plot" else None)
    made.resize(760, 64)
    made.show()
    made.refresh()
    support.pump()
    yield made
    made.close()
    support.pump()


def _band(low: float, high: float, label: str = "", axis: str = "x") -> Band:
    """One band as the pad reports it: the two ends, the name it was given and the axis."""
    return Band(low, high, "region", label, axis)  # type: ignore[arg-type]


# -- the words the line uses -----------------------------------------------------------------


def test_the_count_reads_in_the_singular_and_in_the_plural() -> None:
    assert sentence(2, 18187) == "2 regions · 18,187 entries in them"
    assert sentence(1, 10367) == "1 region · 10,367 entries in it"


def test_no_region_at_all_says_what_a_region_is_made_by() -> None:
    assert sentence(0, 0) == NOTHING
    assert "drag across the pad" in NOTHING


def test_a_dragged_end_is_written_as_six_figures() -> None:
    assert rounded((5202.9078947368425, 5317.815789473684)) == (5202.91, 5317.82)


# -- the pad's report becomes the workbench's regions -------------------------------------


def test_a_drag_that_marks_one_region_marks_one_region(workbench: Workbench) -> None:
    follow(workbench, [_band(5203.0, 5318.0)])
    assert [one.name for one in workbench.regions] == ["band 1"]
    assert (workbench.regions[0].low, workbench.regions[0].high) == (5203.0, 5318.0)


def test_a_second_drag_marks_a_second_region_and_leaves_the_first(workbench: Workbench) -> None:
    follow(workbench, [_band(5203.0, 5318.0)])
    follow(workbench, [_band(5203.0, 5318.0, "band 1"), _band(5424.0, 5551.0)])
    assert [one.name for one in workbench.regions] == ["band 1", "band 2"]
    assert workbench.region_cut == (
        "(5203 <= m && m < 5318) || (5424 <= m && m < 5551)")


def test_an_edge_that_moved_moves_that_region_and_not_a_new_one(workbench: Workbench) -> None:
    follow(workbench, [_band(5203.0, 5318.0)])
    follow(workbench, [_band(5100.0, 5318.0, "band 1")])
    assert [(one.name, one.low) for one in workbench.regions] == [("band 1", 5100.0)]


def test_a_label_typed_over_a_region_renames_it(workbench: Workbench) -> None:
    follow(workbench, [_band(5203.0, 5318.0)])
    follow(workbench, [_band(5203.0, 5318.0, "low side")])
    assert [one.name for one in workbench.regions] == ["low side"]
    assert len(workbench.regions) == 1  # renamed and not marked a second time


def test_a_region_the_pad_no_longer_reports_is_taken_off(workbench: Workbench) -> None:
    follow(workbench, [_band(5203.0, 5318.0), _band(5424.0, 5551.0, "band 2")])
    follow(workbench, [_band(5424.0, 5551.0, "band 2")])
    assert [one.name for one in workbench.regions] == ["band 2"]


def test_everything_cleared_is_everything_taken_off(workbench: Workbench) -> None:
    follow(workbench, [_band(5203.0, 5318.0)])
    follow(workbench, [])
    assert workbench.regions == ()


def test_a_new_region_that_lands_on_a_marked_one_joins_it(workbench: Workbench) -> None:
    follow(workbench, [_band(5203.0, 5318.0)])
    follow(workbench, [_band(5203.0, 5318.0, "band 1"), _band(5300.0, 5400.0)])
    assert [(one.name, one.high) for one in workbench.regions] == [("band 1", 5400.0)]


def test_a_band_up_the_picture_is_not_a_region_of_this_one(workbench: Workbench) -> None:
    follow(workbench, [_band(0.5, 3.0, "", "y")])
    assert workbench.regions == ()


# -- what a drag in flight would leave, without its being marked ---------------------------


def test_the_regions_a_drag_would_leave_are_worked_out_without_marking_them(
    workbench: Workbench,
) -> None:  # fmt: skip
    """The line under the pad reads an edge while it moves, and a drag is not a gesture yet."""
    follow(workbench, [_band(5203.0, 5318.0)])
    would = wanted(workbench, [_band(5203.0, 5318.0, "band 1"), _band(5424.0, 5551.0)])
    assert [(one.name, one.low, one.high) for one in would] == [
        ("band 1", 5203.0, 5318.0), ("band 2", 5424.0, 5551.0)]
    assert [one.name for one in workbench.regions] == ["band 1"]  # nothing was marked
    assert workbench.region_cut == "(5203 <= m && m < 5318)"  # and no cut was written


def test_a_band_a_drag_widens_is_one_region_while_it_is_being_dragged(
    workbench: Workbench,
) -> None:  # fmt: skip
    follow(workbench, [_band(5203.0, 5318.0)])
    would = wanted(workbench, [_band(5100.0, 5318.0, "band 1")])
    assert [(one.name, one.low, one.high) for one in would] == [("band 1", 5100.0, 5318.0)]
    assert workbench.regions[0].low == 5203.0  # the marked one has not moved


def test_a_drag_that_lands_on_a_marked_region_joins_it_on_the_way(workbench: Workbench) -> None:
    follow(workbench, [_band(5203.0, 5318.0)])
    would = wanted(workbench, [_band(5203.0, 5318.0, "band 1"), _band(5300.0, 5400.0)])
    assert [(one.name, one.high) for one in would] == [("band 1", 5400.0)]


def test_the_same_regions_follow_would_mark_are_the_ones_wanted(workbench: Workbench) -> None:
    """One translation, read twice: what the line shows during a drag and what is marked."""
    bands = [_band(5203.0, 5318.0, "band 1"), _band(5424.0, 5551.0)]
    would = wanted(workbench, bands)
    follow(workbench, bands)
    assert workbench.regions == would


# -- the widget ------------------------------------------------------------------------------


def test_the_line_is_hidden_until_a_region_is_marked(line: Any, workbench: Workbench) -> None:
    assert line.isVisible() is False
    workbench.add_region(5203.0, 5318.0)
    assert line.isVisible() is True


def test_the_line_says_the_count_and_the_cut_the_workbench_writes(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    workbench.add_region(5203.0, 5318.0)
    workbench.add_region(5424.0, 5551.0)
    assert line.count.text() == f"2 regions · {workbench.region_entries():,} entries in them"
    assert line.cut.text() == workbench.region_cut == (
        "(5203 <= m && m < 5318) || (5424 <= m && m < 5551)")
    assert line.cut.toolTip() == CUT_HINT
    from PySide6.QtCore import Qt

    assert line.cut.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse


def test_the_cut_follows_an_edge_as_the_workbench_counts_it(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    workbench.add_region(5203.0, 5318.0)
    before = (line.count.text(), line.cut.text())
    workbench.move_region("band 1", 5100.0, 5318.0)
    assert (line.count.text(), line.cut.text()) != before
    assert line.cut.text() == workbench.region_cut


def test_the_line_reads_the_count_and_the_cut_of_regions_nobody_has_marked(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    """A drag in flight: the number and the cut it would leave, and nothing marked yet."""
    workbench.show("m")
    support.pump()
    regions = wanted(workbench, [_band(5203.0, 5318.0)])
    entries = workbench.entries_in(regions)
    line.preview(regions, entries)
    assert line.isVisible() is True
    assert line.count.text() == sentence(1, entries) == f"1 region · {entries:,} entries in it"
    assert line.cut.text() == "(5203 <= m && m < 5318)"
    assert line.buttons["zoom"].isVisible() is True
    assert workbench.regions == ()  # the regions are read and not marked
    line.refresh()  # and when the drag is over the marked set is what it says again
    assert line.isVisible() is False and line.count.text() == NOTHING and line.cut.text() == ""


def test_what_lies_between_is_offered_only_for_two_regions(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    workbench.add_region(5203.0, 5318.0)
    assert line.buttons["between"].isVisible() is False
    workbench.add_region(5424.0, 5551.0)
    assert line.buttons["between"].isVisible() is True


def test_zoom_is_offered_for_one_region_and_draws_its_span_with_a_margin(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    workbench.add_region(4.5, 5.5)
    assert line.buttons["zoom"].isVisible() is True
    line.buttons["zoom"].click()
    low, high = workbench.binning[1], workbench.binning[2]
    assert low == pytest.approx(4.5 - 0.15, abs=1e-6)
    assert high == pytest.approx(5.5 + 0.15, abs=1e-6)
    assert workbench.selection is None  # a zoom is over when the axis has moved
    workbench.add_region(1.0, 2.0)
    assert line.buttons["zoom"].isVisible() is False


def test_zoom_with_no_region_draws_nothing(line: Any, workbench: Workbench) -> None:
    line.zoomed()
    assert workbench.binning == (None, None, None) and workbench.messages == []


@pytest.mark.parametrize(("how", "kept"), [("only", "m regions"), ("out", "m outside the regions"),
                                           ("between", "m between the regions")])
def test_each_cut_button_keeps_what_it_says_it_keeps(
    line: Any, workbench: Workbench, how: str, kept: str,
) -> None:  # fmt: skip
    workbench.add_region(4.5, 5.5)
    workbench.add_region(6.0, 7.0)
    line.buttons[how].click()
    assert [one.name for one in workbench.viewer.cuts] == [kept]
    assert workbench.macro()  # a kept cut is a step the macro replays
    assert workbench.can_undo


def test_clear_takes_every_region_off_the_expression(line: Any, workbench: Workbench) -> None:
    workbench.add_region(4.5, 5.5)
    line.buttons["clear"].click()
    assert workbench.regions == () and line.isVisible() is False


def test_the_background_fit_is_the_explorer_s_own_gesture(line: Any) -> None:
    asked: list[str] = []
    line.on_fit.append(lambda: asked.append("fitted"))
    line.buttons["background"].click()
    assert asked == ["fitted"]


def test_a_background_fit_with_nobody_listening_does_nothing(line: Any) -> None:
    assert line.fitted() is None


def test_every_button_says_what_it_does_and_what_it_is(line: Any) -> None:
    assert [how for _label, how, _tip in OFFERS] == [
        "only", "out", "between", "background", "zoom", "clear"]
    for label, how, tooltip in OFFERS:
        assert line.buttons[how].text() == label
        assert line.buttons[how].accessibleName() == label
        assert line.buttons[how].toolTip() == tooltip
        assert line.buttons[how].objectName() == f"region-{how}"
    assert line.count.accessibleName() == "What the regions hold"


def test_a_button_the_line_does_not_know_is_a_cut_it_does_not_keep(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    workbench.add_region(4.5, 5.5)
    line.pressed("nowhere")  # not one of the three: the workbench's own refusal says so
    assert workbench.viewer.cuts == []
    assert "'nowhere' is not one of the three things" in workbench.messages[-1]
