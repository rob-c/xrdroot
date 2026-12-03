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

import numpy as np
import pytest

import qtbenchsupport as support
from xrdroot.gui.bench.plotdata import Band, Shape
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.regionline import (
    CUT_HINT,
    NOTHING,
    OFFERS,
    SCALES,
    RegionLine,
    follow,
    follow_shapes,
    rounded,
    sentence,
    wanted,
    wanted_shapes,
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


def test_the_line_names_the_expression_the_regions_were_marked_on() -> None:
    """Two windows of the mass, drawn over a picture of the lifetime, say so."""
    assert sentence(2, 18226, "mass") == "2 regions on mass · 18,226 entries in them"
    assert sentence(1, 4, "") == "1 region · 4 entries in it"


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


def test_a_band_up_the_picture_is_a_region_of_the_expression_up_it(
    workbench: Workbench,
) -> None:  # fmt: skip
    """A drag beside the frame is the same gesture as one under it, on the column up the page.

    This is the guarantee ``test_a_band_up_the_picture_is_not_a_region_of_this_one`` held while
    two axes were a later phase: a band of the y scale is not a band of the x one, and it is now
    marked on the column that scale belongs to rather than dropped.
    """
    follow(workbench, [_band(0.5, 3.0, "", "y")])
    assert workbench.regions == ()  # nothing was drawn up the page, and the workbench says so
    assert "has no axis up the page" in workbench.messages[-1]
    workbench.show("pt:m")
    follow(workbench, [_band(0.5, 3.0, "", "y")])
    assert [(one.name, one.low, one.high) for one in workbench.bands_up] == [("band 1", 0.5, 3.0)]
    assert workbench.region_cut == "(0.5 <= pt && pt < 3)"


# -- shapes on a picture of two expressions ------------------------------------------------


def _flat(workbench: Workbench) -> None:
    """Draw ``pt`` against ``m``: a flat picture of two expressions, and nothing marked on it."""
    workbench.show("pt:m")
    support.pump()


def _shape(kind: str, low_x: float, high_x: float, low_y: float, high_y: float,
           label: str = "") -> Shape:  # fmt: skip
    """One shape as the pad reports it: its kind, its two corners and the name it was given."""
    return Shape(kind, np.array([low_x, high_x]), np.array([low_y, high_y]), label)  # type: ignore[arg-type]


def _ellipse(label: str = "") -> Shape:
    """The ellipse a drag inside the frame marks, as the pad reports one."""
    return _shape("ellipse", 4.0, 6.0, 10.0, 30.0, label)


def _polygon(label: str = "") -> Shape:
    """The polygon a few Shift-clicks and a double click mark, as the pad reports one."""
    return Shape("polygon", np.array([4.0, 6.0, 5.0]), np.array([10.0, 10.0, 30.0]), label)


def test_an_ellipse_the_pad_reports_is_a_region_marked_on_two_expressions(
    workbench: Workbench,
) -> None:  # fmt: skip
    _flat(workbench)
    follow_shapes(workbench, [_ellipse()])
    assert [(one.name, one.kind) for one in workbench.shapes] == [("shape 1", "ellipse")]
    assert workbench.region_cut == (
        "(pow((m-5)/1, 2) + pow((pt-20)/10, 2) < 1)")
    assert workbench.can_undo


def test_a_shape_the_pad_reports_moved_is_moved_and_not_marked_again(
    workbench: Workbench,
) -> None:  # fmt: skip
    _flat(workbench)
    follow_shapes(workbench, [_ellipse()])
    follow_shapes(workbench, [_ellipse("shape 1")])
    assert [(one.name, tuple(one.x)) for one in workbench.shapes] == [("shape 1", (4.0, 6.0))]
    follow_shapes(workbench, [_shape("ellipse", 4.5, 6.5, 10.0, 30.0, "shape 1")])
    assert [tuple(one.x) for one in workbench.shapes] == [(4.5, 6.5)]
    assert len(workbench.shapes) == 1  # moved, and not a second shape beside it


def test_a_label_typed_over_a_shape_renames_it(workbench: Workbench) -> None:
    _flat(workbench)
    follow_shapes(workbench, [_ellipse()])
    follow_shapes(workbench, [_shape("ellipse", 4.0, 6.0, 10.0, 30.0, "the core")])
    assert [one.name for one in workbench.shapes] == ["the core"]


def test_a_label_that_moved_a_shape_s_and_renamed_it_does_both(
    workbench: Workbench,
) -> None:  # fmt: skip
    """A label carries the name and the numbers, so one edit is one of each."""
    _flat(workbench)
    follow_shapes(workbench, [_ellipse()])
    follow_shapes(workbench, [_shape("ellipse", 4.5, 6.5, 10.0, 30.0, "the core")])
    assert [(one.name, tuple(one.x)) for one in workbench.shapes] == [("the core", (4.5, 6.5))]


def test_a_shape_reported_where_it_already_stands_is_the_same_shape(workbench: Workbench) -> None:
    """A report that moved nothing marks nothing: the set a drag would leave is the one marked."""
    _flat(workbench)
    follow_shapes(workbench, [_ellipse()])
    steps = len(workbench.viewer.session.steps)
    would = wanted_shapes(workbench, [_ellipse("shape 1")])
    assert [tuple(one.x) for one in would] == [(4.0, 6.0)]
    assert len(workbench.viewer.session.steps) == steps  # and nothing was recorded for it


def test_a_shape_whose_cross_was_pressed_is_taken_off(workbench: Workbench) -> None:
    _flat(workbench)
    follow_shapes(workbench, [_ellipse()])
    follow_shapes(workbench, [])
    assert workbench.shapes == ()


def test_the_rectangle_the_pad_reports_twice_is_marked_once(workbench: Workbench) -> None:
    """A drag is a box and a whole set of shapes: the box's gesture marks it, and not twice.

    The pad reports a new rectangle on ``on_box`` and again on ``on_shapes`` with no name, which
    is one gesture; two regions from one drag would be two entries of the undo stack for one
    movement of the hand.
    """
    _flat(workbench)
    follow_shapes(workbench, [_shape("rectangle", 4.0, 6.0, 10.0, 30.0), _ellipse()])
    assert [one.kind for one in workbench.shapes] == ["ellipse"]


def test_a_shape_a_drag_would_leave_is_worked_out_without_marking_it(
    workbench: Workbench,
) -> None:  # fmt: skip
    """The line follows a corner as it moves, and the shape is not marked until it is let go."""
    _flat(workbench)
    follow_shapes(workbench, [_ellipse()])
    would = wanted_shapes(workbench, [_shape("ellipse", 5.0, 7.0, 10.0, 30.0, "shape 1")])
    assert [tuple(one.x) for one in would] == [(5.0, 7.0)]
    assert [tuple(one.x) for one in workbench.shapes] == [(4.0, 6.0)]  # not moved yet
    marks = workbench.marks(shapes=would)
    assert marks.count == 1  # one region, read from the shapes the drag would leave
    assert marks.entries == workbench.marks(shapes=would).entries
    assert marks.cut == "(pow((m-6)/1, 2) + pow((pt-20)/10, 2) < 1)"


def test_a_polygon_writes_the_name_of_its_tcutg(workbench: Workbench) -> None:
    _flat(workbench)
    follow_shapes(workbench, [_polygon()])
    assert [one.name for one in workbench.shapes] == ["cutg1"]
    assert workbench.region_cut == "(cutg1)"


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
    line.preview(regions)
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


# -- the line over shapes, and the two things only one kind of region offers -----------------


def test_a_shape_on_the_line_is_counted_and_written_as_its_own_cut(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _flat(workbench)
    follow_shapes(workbench, [_ellipse()])
    assert line.isVisible() is True
    assert line.count.text() == f"1 region · {workbench.region_entries():,} entries in it"
    assert line.cut.text() == workbench.region_cut
    assert "pow((" in line.cut.text()


def test_a_polygon_s_label_says_the_macro_declares_it(line: Any, workbench: Workbench) -> None:
    """``(cutg1)`` is a name, and the tooltip is where a reader is told who declares it."""
    _flat(workbench)
    follow_shapes(workbench, [_polygon()])
    assert line.cut.text() == "(cutg1)"
    assert "TCutG" in workbench.macro()
    assert line.cut.toolTip() != CUT_HINT  # a name is not a formula: the macro declares it
    assert "TCutG" in line.cut.toolTip() and "cutg1" not in line.cut.toolTip()
    workbench.clear_regions()
    line.refresh()
    assert line.cut.toolTip() == CUT_HINT  # and a cut of formulas alone needs no declaration


def test_what_lies_between_is_not_offered_for_a_shape(line: Any, workbench: Workbench) -> None:
    """A gap between a window of ``m`` and one of ``pt`` is nothing: the buttons say so."""
    _flat(workbench)
    workbench.add_band("x", 4.0, 5.0)
    workbench.add_band("x", 6.0, 7.0)
    assert line.buttons["between"].isVisible() is True
    follow_shapes(workbench, [_ellipse()])
    assert line.buttons["between"].isVisible() is False
    assert line.buttons["background"].isVisible() is False


def test_the_background_fit_is_offered_for_two_side_bands_and_not_for_one(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    workbench.add_region(4.0, 5.0)
    assert line.buttons["background"].isVisible() is False
    workbench.add_region(6.0, 7.0)
    assert line.buttons["background"].isVisible() is True


def test_the_background_fit_is_offered_for_two_windows_drawn_over_the_picture(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    """Two windows of ``m`` over a picture of ``pt`` are still two side bands of ``m``."""
    workbench.add_region(4.0, 5.0, "low side")
    workbench.add_region(6.0, 7.0, "high side")
    workbench.show("pt")
    support.pump()
    assert line.buttons["background"].isVisible() is True
    assert line.buttons["between"].isVisible() is False  # the gap is not a gap of ``pt``


def test_zoom_is_offered_for_the_rectangle_a_drag_marked(line: Any, workbench: Workbench) -> None:
    """One box is one window: *Zoom* draws over it, both axes at once."""
    _flat(workbench)
    workbench.select_box(4.0, 6.0, 10.0, 30.0)
    assert line.buttons["zoom"].isVisible() is True
    line.buttons["zoom"].click()
    assert workbench.binning[1] == pytest.approx(4.0, abs=1e-6)
    assert workbench.binning[2] == pytest.approx(6.0, abs=1e-6)
    assert workbench.shapes == ()  # the zoom spent the box, as the workbench's own zoom does


def test_the_two_scales_are_offered_only_where_an_overlay_is_drawn(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    """A switch over an overlay that is not on the picture is a control that does nothing."""
    assert [how for how, _label, _tip in SCALES] == ["entries", "area"]
    assert line.scales["entries"].text() == "entries"
    assert line.scales["area"].text() == "same area"
    assert line.scale_row.isVisible() is False
    workbench.add_region(4.0, 5.0, "low side")
    workbench.show("pt")
    support.pump()
    assert line.scale_row.isVisible() is True
    assert line.count.text().startswith("1 region on m · ")
    assert "m" in line.cut.text()


def test_the_scale_switch_is_the_workbench_s_own_way_of_scaling(
    line: Any, workbench: Workbench,
) -> None:
    workbench.add_region(4.0, 5.0, "low side")
    workbench.show("pt")
    support.pump()
    line.scales["area"].setChecked(True)
    assert workbench.overlay_scale == "area"
    line.scales["entries"].setChecked(True)
    assert workbench.overlay_scale == "entries"
    assert line.scales["entries"].isChecked()  # and the switch says what the workbench holds


def test_a_shape_dragged_is_read_by_the_line_with_nothing_marked_yet(
    line: Any, workbench: Workbench,
) -> None:
    """The count and the cut follow the corner, and one step of the macro is what a drag is."""
    _flat(workbench)
    follow_shapes(workbench, [_ellipse()])
    before = (line.count.text(), line.cut.text())
    would = wanted_shapes(workbench, [_shape("ellipse", 5.0, 7.0, 12.0, 32.0, "shape 1")])
    line.preview_shapes(would)
    assert (line.count.text(), line.cut.text()) != before
    assert line.cut.text() == workbench.marks(shapes=would).cut
    assert [tuple(one.x) for one in workbench.shapes] == [(4.0, 6.0)]  # nothing was marked


def test_a_button_the_line_does_not_know_is_a_cut_it_does_not_keep(
    line: Any, workbench: Workbench,
) -> None:  # fmt: skip
    workbench.add_region(4.5, 5.5)
    line.pressed("nowhere")  # not one of the three: the workbench's own refusal says so
    assert workbench.viewer.cuts == []
    assert "'nowhere' is not one of the three things" in workbench.messages[-1]
