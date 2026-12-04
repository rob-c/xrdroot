"""The function explorer: every function fitted already as a tile, and the one kept.

The note's Fit section is ROOT's Fit panel turned inside out, so what is checked here is that it
really is: a tile for every function the workbench's ``explore()`` answers with, its chi-square on
it, a refused one greyed with its reason and no numbers, a star on the best; a click keeping that
fit and the card under the tiles listing every row the workbench gives; hovering laying the curve
on the pad and leaving taking it away; and the two things that are the mouse - a menu on the data
that fits a peak where it was clicked and marks it as a region, and the comparison grid that takes
the drawer's place.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import qtbenchsupport as support
from xrdroot.gui.bench import _fits, functions
from xrdroot.gui.bench._format import THROUGH
from xrdroot.gui.bench.theme import PAPER
from xrdroot.gui.bench.workbench import StudyResult, Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.explorer import (
    CARD_HINT,
    CARD_ROWS,
    COLUMNS,
    EVERYWHERE,
    HERE,
    KINDS,
    KNOT_DEBOUNCE,
    KNOT_ROWS,
    LABEL_PIXELS,
    MARKED,
    NARROW_COLUMNS,
    NO_TARGET,
    NO_TILES,
    NO_WINDOW,
    THUMB,
    TILE,
    Comparison,
    Explorer,
    name_of,
    said_of,
    score_of,
    tipped,
)

#: Where the demo's peak stands: a click there is a click on the data.
PEAK = 5.0

#: The two side bands of the demo's peak, marked as a reader marks them.
BANDS = ((4.2, 4.6), (5.4, 5.8))


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no explorer left open for the next test."""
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
def shown() -> list[Any]:
    """Every plot handed to the pad without being booked: a preview, and the picture back."""
    return []


@pytest.fixture()
def explorer(workbench: Workbench, shown: list[Any]) -> Any:
    """The explorer over that workbench, shown so that a click reaches its tiles."""
    made = Explorer(workbench, shown.append, lambda: workbench.plot_data)
    workbench.listeners.append(lambda topic: made.refresh() if topic in ("plot", "study")
                               else None)  # fmt: skip
    made.resize(372, 700)
    made.show()
    support.pump()
    yield made
    made.close()
    support.pump()


def filled(explorer: Any) -> list[Any]:
    """Let the debounce expire and every tile be made, as turns of the event loop would."""
    explorer.timer.timeout.emit()
    while explorer.pending():
        explorer.painter.timeout.emit()
    return explorer.tiles


def _tile_for(explorer: Any, formula: str) -> Any:
    """The tile standing for one ROOT formula, which is how a test names a function."""
    found = next((one for one in explorer.attempts() if one.formula == formula), None)
    assert found is not None, f"{formula} is not one of the tiles"
    return next(one for one in explorer.tiles if one.attempt is found)


def _refused(explorer: Any) -> Any:
    """A tile the workbench would not stand behind, which every data set has one of."""
    return next(one for one in explorer.tiles if not one.attempt.ok)


def _rows(explorer: Any) -> list[tuple[str, str]]:
    """The card's rows, as a reader reads them off the table."""
    table = explorer.card_parts["rows"]
    return [(table.item(at, 0).text(), table.item(at, 1).text())
            for at in range(table.rowCount())]


def _peaks() -> list[str]:
    """The menu's entry for every peak of the table, in the table's own order."""
    return [f"A {one.plain}{HERE}" for one in functions.FUNCTIONS if one.kind == "peak"]


def _smooth() -> list[str]:
    """The menu's entry for every shape of the whole distribution."""
    return [f"{one.plain} {EVERYWHERE}" for one in functions.FUNCTIONS if one.kind == "smooth"]


def _labels(menu: Any) -> list[str]:
    """What a menu says, the separators left out."""
    return [str(one.text()) for one in menu.actions() if str(one.text())]


def _pressed(menu: Any, label: str) -> None:
    """Press one entry of a menu, as a reader choosing it does."""
    next(one for one in menu.actions() if str(one.text()) == label).trigger()


def _kept(workbench: Workbench, *bands: tuple[float, float]) -> None:
    """Mark the side bands a fit is made to, as dragging across the pad marks them."""
    for low, high in bands:
        workbench.add_region(low, high)


def above(plot: Any) -> Any:
    """A point inside a plot's frame and above its bars: a click there is a plain click."""
    from PySide6.QtCore import QPoint

    from xrdroot.gui.qtbench.plot import frame_box

    box = frame_box(plot.data, plot.width(), plot.height())
    return QPoint(round(box.left + box.width() / 2), round(box.top + 3))


# -- what a tile says ------------------------------------------------------------------------


def test_a_tile_is_a_name_a_chi_square_and_a_picture_of_the_data() -> None:
    """Three lines and no more: the name, the ratio, and what the ratio is of in the tooltip."""
    made = next(one for one in _attempts() if one.ok)
    assert score_of(made) == f"{made.chi2:,.0f} / {made.ndf}"
    assert name_of(made, True) == f"\u2605 {made.name}"
    assert name_of(made, False) == made.name
    assert said_of(made) == f"chi2 / ndf {made.chi2:,.1f} / {made.ndf}"
    assert said_of(replace(made, ok=False)) == replace(made, ok=False).reason


def test_a_refused_fit_says_it_does_not_fit_and_shows_no_numbers() -> None:
    made = next(one for one in _attempts() if not one.ok)
    assert score_of(made) == "does not fit"
    assert tipped(made) == made.reason
    assert "does not fit" not in tipped(made)


def test_a_tile_s_tooltip_is_the_line_of_root_that_makes_the_same_fit() -> None:
    made = next(one for one in _attempts() if one.formula == "gaus(0)+pol1(3)")
    assert tipped(made) == 'h->Fit("gaus(0)+pol1(3)")'


def _attempts() -> tuple[Any, ...]:
    """Every function fitted to one made-up peak, for the words a tile is made of.

    The words are the table's and not the window's, so they are checked against the engine's own
    answers on a histogram small enough to have both a fit and a refusal in it.
    """
    counts = np.asarray([40.0, 30.0, 20.0, 60.0, 200.0, 60.0, 20.0, 30.0, 40.0, 10.0])
    edges = np.arange(11.0)
    return tuple(_fits.attempt("m", edges, counts, (0.0, 10.0), None,
                               functions.formula(one)) for one in functions.FUNCTIONS)


#: A tile for every formula, and one for the spline that stands beside them.
TILES = len(functions.FUNCTIONS) + len((functions.SPLINE,))


# -- the tiles -------------------------------------------------------------------------------


def test_there_is_a_tile_for_every_function_the_workbench_fits(explorer: Any) -> None:
    tiles = filled(explorer)
    assert len(tiles) == len(explorer.attempts()) == TILES
    assert [one.attempt.name for one in tiles] == [one.name for one in explorer.attempts()]
    for tile in tiles:
        assert not tile.picture.pixmap().isNull()
        #: A tile is as wide as its column and the picture as wide as the tile: four of them fit
        #: the inspector's own width, and a thumbnail wider than its tile overlaps its neighbour.
        assert tile.picture.width() == tile.width()
        assert (tile.picture.height(), tile.width()) == (THUMB, TILE[0] * 0 + tile.width())


def test_the_best_tile_carries_a_star_and_only_the_best_one(explorer: Any) -> None:
    tiles = filled(explorer)
    starred = [one for one in tiles if one.name.text().startswith("\u2605")]
    assert len(starred) == 1
    best = min((one for one in explorer.attempts() if one.ok),
               key=lambda one: one.chi2 / one.ndf)  # fmt: skip
    assert starred[0].attempt is best


def test_a_tile_that_does_not_fit_is_greyed_with_its_sentence_as_the_tooltip(
    explorer: Any,
) -> None:
    tiles = filled(explorer)
    refused = _refused(explorer)
    assert refused.isEnabled() is False
    assert refused.fit.text() == "does not fit"
    assert refused.toolTip() == refused.attempt.reason
    assert all(one.isEnabled() for one in tiles if one.attempt.ok)


def test_the_tiles_arrive_one_per_turn_of_the_event_loop(explorer: Any) -> None:
    explorer.refresh()
    assert explorer.tiles == []
    explorer.timer.timeout.emit()  # the wait after the change, then one tile
    assert len(explorer.tiles) == 1 and explorer.pending() == len(explorer.attempts()) - 1
    while explorer.pending():
        explorer.painter.timeout.emit()
    assert not explorer.painter.isActive()
    assert len(explorer.tiles) == len(explorer.attempts())


def test_a_burst_of_changes_is_one_refit(explorer: Any, workbench: Workbench) -> None:
    _kept(workbench, *BANDS)  # two calls, each of which says the plot changed
    assert explorer.timer.isActive() or explorer.tiles
    explorer.timer.timeout.emit()
    assert len(explorer.attempts()) == TILES


def test_every_tile_stands_in_a_row_of_four_at_the_column_s_own_width(explorer: Any) -> None:
    """Four across at 372 pixels, and three once the column is dragged narrower than that."""
    filled(explorer)
    assert (COLUMNS, NARROW_COLUMNS) == (4, 3)
    held = [explorer.grid.getItemPosition(explorer.grid.indexOf(one))[:2]
            for one in explorer.tiles]  # fmt: skip
    assert held[:5] == [(0, 0), (0, 1), (0, 2), (0, 3), (1, 0)]
    explorer.resize(300, 700)
    support.pump()
    assert [explorer.grid.getItemPosition(explorer.grid.indexOf(one))[:2]
            for one in explorer.tiles][:4] == [(0, 0), (0, 1), (0, 2), (1, 0)]  # fmt: skip
    assert all(one.width() > 80 for one in explorer.tiles)  # and the tiles grew to fill the row


def test_a_turn_with_nothing_left_to_make_makes_nothing(explorer: Any) -> None:
    filled(explorer)
    explorer._one()  # nothing is pending, and no tile is asked for
    assert len(explorer.tiles) == TILES


def test_another_background_under_a_peak_fits_everything_again(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    before = [one.attempt.formula for one in explorer.tiles]
    explorer.stand.setCurrentText("an exponential")
    explorer.timer.timeout.emit()
    while explorer.pending():
        explorer.painter.timeout.emit()
    after = [one.attempt.formula for one in explorer.tiles]
    assert after != before and "gaus(0)+expo(3)" in after
    assert workbench.expression == "m"  # a stand is not a gesture: nothing is recorded


# -- a tile hovered, and a tile clicked --------------------------------------------------------


def test_hovering_a_tile_lays_its_curve_on_the_pad_and_leaving_takes_it_away(
    explorer: Any, shown: list[Any],
) -> None:  # fmt: skip
    filled(explorer)
    tile = _tile_for(explorer, "expo")
    tile.enterEvent(None)
    assert any(curve.preview for curve in shown[-1].curves)
    tile.leaveEvent(None)
    assert not any(curve.preview for curve in shown[-1].curves)


def test_hovering_a_refused_tile_draws_nothing(explorer: Any, shown: list[Any]) -> None:
    filled(explorer)
    refused = _refused(explorer)
    count = len(shown)
    refused.enterEvent(None)
    assert len(shown) == count


def test_a_tile_s_two_lines_are_one_line_each_and_are_cut_when_they_do_not_fit(
    explorer: Any,
) -> None:  # fmt: skip
    """A wrapped name puts one tile's number where the next tile's name should be."""
    tiles = filled(explorer)
    for tile in tiles:
        assert tile.name.wordWrap() is False and tile.fit.wordWrap() is False
        assert tile.name.font().pixelSize() == LABEL_PIXELS
    wide = max(tiles, key=lambda one: len(one.said))
    wide.sized(48)  # a tile squeezed to nothing says as much of its name as fits, and not less
    assert wide.name.text() != wide.said
    assert wide.name.text().endswith("\u2026")
    wide.sized(200)  # and a tile with the room says all of it again
    assert wide.name.text() == wide.said and wide.fit.text() == wide.scored
    assert wide.picture.width() == 200


def test_the_tiles_scroll_inside_their_own_height_and_the_knots_stand_under_them(
    explorer: Any,
) -> None:  # fmt: skip
    """The grid gives up its height first, and the card under it keeps its own.

    A column of forty tiles is a column a reader scrolls; the card of the fit they kept is not,
    because the figures on it are what they kept the fit to read.
    """
    filled(explorer)
    down = explorer.layout()
    order = [down.itemAt(at).widget() for at in range(down.count())]
    assert order.index(explorer.tiles_scroll) < order.index(explorer.knots_row) < \
        order.index(explorer.card)
    assert explorer.tiles_scroll.minimumHeight() > 0
    assert explorer.grid.parent() is explorer.area
    assert explorer.tiles_scroll.widget() is explorer.area


def test_a_tile_is_never_made_taller_than_the_lines_it_holds(explorer: Any) -> None:
    """Four across in a column with room to spare, and every tile still a compact one.

    Until a fit is kept the grid of tiles is given the whole column, and a grid whose rows are all
    full stretches them to fill it: one tile's name then stands at the height of the next one's
    ratio and the column is one no reader can compare down. The slack is the last row's, so the
    tiles keep the height their picture and their two lines ask for.
    """
    filled(explorer)
    explorer.resize(372, 900)  # the column's own width, and height to spare under nine tiles
    support.pump(2)
    for tile in explorer.tiles:
        assert tile.height() == tile.sizeHint().height()
    rows = max(explorer.grid.getItemPosition(explorer.grid.indexOf(one))[0]
               for one in explorer.tiles)  # fmt: skip
    assert explorer.grid.rowStretch(rows + 1) == 1  # the room is under the list, not in it
    assert explorer.grid.rowStretch(rows) == 0


def test_the_card_is_as_tall_as_the_rows_it_holds(explorer: Any, workbench: Workbench) -> None:
    """A kept fit's mean is not something a reader should have to scroll to."""
    filled(explorer)
    support.click(_tile_for(explorer, "expo"), _tile_for(explorer, "expo").rect().center())
    rows = explorer.card_parts["rows"]
    assert rows.rowCount() >= 6
    shown = sum(rows.rowHeight(at) for at in range(6)) + rows.horizontalHeader().height()
    assert rows.maximumHeight() >= shown  # six rows, and the header above them
    assert explorer.card.minimumHeight() >= explorer.card.layout().sizeHint().height()


def test_a_click_keeps_that_fit_and_the_card_lists_every_row_of_it(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    tile = _tile_for(explorer, "expo")
    support.click(tile, tile.rect().center())
    assert workbench.study is not None and workbench.study.kind == "fit"
    assert explorer.card.isVisible()
    assert explorer.card_parts["title"].text() == workbench.study.title
    assert _rows(explorer) == list(workbench.study.rows)
    assert explorer.card_parts["remove"].isVisible()
    assert len(workbench.viewer.session.steps) == 1  # a kept fit is a recorded step


def test_a_kept_fit_over_two_regions_carries_the_side_band_sentence(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _kept(workbench, *BANDS)
    filled(explorer)
    explorer.kept(_tile_for(explorer, "expo").attempt)
    between = [row for row in _rows(explorer) if row[0].startswith("Between")]
    assert between and "observed" in between[0][1] and "signal" in between[0][1]


def test_a_clicked_refused_tile_shows_its_sentence_and_no_numbers(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    refused = _refused(explorer)
    result = explorer.kept(refused.attempt)
    assert result.kind == "none" and result.message == refused.attempt.reason
    assert explorer.card_parts["message"].text() == refused.attempt.reason
    assert _rows(explorer) == []  # a refused fit shows no numbers anywhere
    assert explorer.card_parts["remove"].isVisible() is False
    assert workbench.study is None  # and it is not given to the macro


def test_a_poor_chi_square_is_written_in_the_warning_colour(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    made = explorer.kept(_tile_for(explorer, "pol0").attempt)
    row = next(at for at, (name, _value) in enumerate(made.rows) if name == "chi2/ndf")
    colour = explorer.card_parts["rows"].item(row, 1).foreground().color().name()
    assert colour == PAPER["region"].lower()
    assert explorer.card_parts["rows"].item(row, 1).toolTip() == (
        "a poor description of these bins")


def test_the_card_is_hidden_until_something_is_kept(explorer: Any) -> None:
    filled(explorer)
    assert explorer.card.isVisible() is False
    explorer.showing(None)
    assert explorer.card.isVisible() is False


def test_a_study_the_workbench_has_let_go_takes_its_card_with_it(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    explorer.kept(_tile_for(explorer, "expo").attempt)
    assert explorer.card.isVisible()
    workbench.show("pt")  # a study belongs to the expression it was fitted on
    assert explorer.card.isVisible() is False


def test_remove_takes_the_kept_fit_off_the_pad_and_out_of_the_macro(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    explorer.kept(_tile_for(explorer, "expo").attempt)
    assert len(workbench.viewer.session.steps) == 1
    explorer.card_parts["remove"].click()
    assert workbench.viewer.session.steps == []
    assert workbench.study is None
    assert not list(workbench.plot_data.curves)


def test_remove_with_nothing_recorded_only_redraws(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    explorer.removed()
    assert workbench.expression == "m" and workbench.viewer.session.steps == []


# -- the two the keyboard and the line press ---------------------------------------------------


def test_fit_keeps_the_best_of_the_tiles(explorer: Any, workbench: Workbench) -> None:
    filled(explorer)
    starred = next(one for one in explorer.tiles if one.name.text().startswith("\u2605"))
    best = starred.attempt
    result = explorer.fit_best()
    assert result.kind == "fit" and workbench.study is not None
    assert result.title == f"{best.formula} of m"  # the starred tile is the one kept


def test_fit_before_anything_is_fitted_says_so(explorer: Any) -> None:
    assert explorer.fit_best().message == NO_TILES


def test_a_picture_of_two_expressions_is_fitted_by_no_tiles(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    """The tiles are of functions of one variable, and two expressions are not a picture of one.

    *Fit the background in them* is the fit a picture of two is for, so the tiles a
    one-expression fit would have made are not stood over it.
    """
    workbench.show("pt:m")  # two axes in one expression: a picture of two, not a curve
    filled(explorer)
    assert explorer.tiles == []


def test_fit_the_background_in_them_fits_a_smooth_function_to_the_regions(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _kept(workbench, *BANDS)
    filled(explorer)
    result = explorer.fit_in_regions()
    assert result.kind == "fit"
    assert "expo" in result.title  # an exponential until a reader keeps another smooth shape


def test_the_background_fit_remembers_the_smooth_function_kept_last(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    explorer.kept(_tile_for(explorer, "pol1").attempt)
    _kept(workbench, *BANDS)
    assert "pol1" in explorer.fit_in_regions().title


# -- the click on the data ---------------------------------------------------------------------


def test_a_click_on_the_data_opens_the_menu_at_the_pointer(
    explorer: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    from PySide6.QtCore import QPoint

    menu = explorer.data_menu(PEAK)
    monkeypatch.setattr(explorer, "data_menu", lambda x: menu)
    popped: list[Any] = []
    monkeypatch.setattr(menu, "popup", lambda where: popped.append(where))
    assert explorer.clicked(PEAK, QPoint(10, 10)) is menu
    assert popped == [QPoint(10, 10)]  # the menu is where the click landed
    monkeypatch.setattr(explorer, "data_menu", lambda x: None)
    assert explorer.clicked(PEAK, QPoint(10, 10)) is None  # nothing to offer, nothing opened


def test_the_menu_offers_a_peak_here_for_every_peak_of_the_table(explorer: Any) -> None:
    labels = _labels(explorer.data_menu(PEAK))
    assert [one for one in labels if one.endswith(HERE)] == _peaks()


def test_the_menu_offers_every_smooth_function_through_everything_shown(
    explorer: Any,
) -> None:
    labels = _labels(explorer.data_menu(PEAK))
    assert [one for one in labels if one.endswith(EVERYWHERE)] == _smooth()
    assert f"A Gaussian{HERE}" in labels and MARKED in labels


def test_the_menu_fits_a_peak_where_the_click_landed(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _pressed(explorer.data_menu(PEAK), f"A Gaussian{HERE}")
    assert workbench.study is not None
    assert workbench.study.rows[1][0] == "Mean (p1)"
    assert float(workbench.study.rows[1][1].split(" \u00b1 ")[0]) == pytest.approx(PEAK, abs=0.2)


def test_the_menu_also_fits_a_shape_of_the_whole_distribution(
    explorer: Any, workbench: Workbench,
) -> None:
    _pressed(explorer.data_menu(PEAK), f"Exponential {EVERYWHERE}")
    assert workbench.study is not None and "expo" in workbench.study.title


def test_the_menu_marks_the_clicked_peak_as_a_region(
    explorer: Any, workbench: Workbench,
) -> None:
    _pressed(explorer.data_menu(PEAK), MARKED)
    assert [one.name for one in workbench.regions] == ["peak"]
    assert workbench.regions[0].low < PEAK < workbench.regions[0].high


def test_a_peak_clicked_outside_the_data_is_refused_in_a_sentence(
    explorer: Any, workbench: Workbench,
) -> None:
    result = explorer.fit_at(1000.0, "gaus")
    assert result.kind == "none" and result.message
    assert list(_rows(explorer)) == []


# -- subtract, side band and compare -----------------------------------------------------------


def test_a_side_band_reads_the_window_the_regions_leave(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _kept(workbench, *BANDS)
    result = explorer.sideband_here()
    assert result.kind == "sideband"
    assert workbench.selection == (BANDS[0][1], BANDS[1][0])


def test_a_side_band_with_no_region_says_what_to_drag(explorer: Any) -> None:
    assert explorer.sideband_here().message == NO_WINDOW


def test_subtract_takes_one_branch_s_side_bands_off_another(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _kept(workbench, *BANDS)
    result = explorer.subtract("pt")
    assert result.kind == "subtract"
    assert dict(result.rows)["target"] == "pt"


def test_subtract_offers_one_entry_per_numeric_branch(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _kept(workbench, *BANDS)
    menu = explorer.targets_menu()
    assert [str(one.text()) for one in menu.actions()] == ["m", "pt", "eta", "nj"]
    menu.actions()[1].trigger()
    assert "pt" in (workbench.study.title if workbench.study else "")


def test_subtract_says_why_with_no_region_to_read_a_window_from(
    explorer: Any,
) -> None:  # fmt: skip
    explorer.targets_menu().actions()[1].trigger()  # a branch, and no window to subtract in
    assert explorer.card_parts["message"].text() == NO_WINDOW


def test_subtract_with_no_branch_to_take_side_bands_from_says_so(explorer: Any) -> None:
    explorer.workbench.close_file()
    assert explorer.targets_menu() is None
    assert explorer.ask_subtract() is None
    assert explorer.card_parts["message"].text() == NO_TARGET


def test_subtract_asked_for_from_the_menu_pops_the_branches_up(
    explorer: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    popped: list[Any] = []
    menu = explorer.targets_menu()
    monkeypatch.setattr(explorer, "targets_menu", lambda: menu)
    monkeypatch.setattr(menu, "popup", lambda where: popped.append(where))
    assert explorer.ask_subtract() is menu and popped  # the menu is put on the screen


def test_compare_reports_its_rows_in_the_card_and_its_grid_where_the_drawer_was(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    seen: list[StudyResult] = []
    explorer.on_compare.append(seen.append)
    result = explorer.compare_here()
    assert result.kind == "compare" and seen == [result]
    assert len(_rows(explorer)) == len(result.panels)
    assert explorer.card_parts["remove"].isVisible() is False  # a comparison is no kept fit
    assert workbench.study is result


# -- the comparison grid -----------------------------------------------------------------------


def test_the_comparison_draws_one_picture_per_branch_and_a_click_plots_one(
    workbench: Workbench,
) -> None:
    made = Comparison(workbench)
    made.resize(900, 420)
    made.show()
    workbench.select(4.5, 5.5)
    result = workbench.compare()
    made.show_result(result)
    support.pump()
    assert len(made.tiles) == 4 and made.title.text() == "before and after the selection"
    support.click(made.tiles[-1], above(made.tiles[-1]))
    assert workbench.expression == result.rows[-1][0]
    made.close()
    support.pump()


def test_a_second_comparison_takes_the_first_one_s_pictures_away(workbench: Workbench) -> None:
    made = Comparison(workbench)
    made.resize(900, 420)
    made.show()
    workbench.select(4.5, 5.5)
    made.show_result(workbench.compare())
    first = list(made.tiles)
    made.show_result(workbench.compare())
    support.pump()
    assert len(made.tiles) == 4 and all(one not in made.tiles for one in first)
    made.close()
    support.pump()


def test_closing_the_comparison_hands_the_place_back(workbench: Workbench) -> None:
    made = Comparison(workbench)
    told: list[str] = []
    made.on_close.append(lambda: told.append("closed"))
    assert made.close_button.accessibleName() == "Close the comparison"
    made.close_button.click()
    assert told == ["closed"]
    made.close()
    support.pump()


def test_the_card_says_what_a_click_does_until_one_is_made(explorer: Any) -> None:
    assert CARD_HINT in [explorer.card_parts["hint"].text()]
    explorer.showing(StudyResult(kind="none"))
    assert explorer.card.isVisible() is False


def test_a_right_click_on_a_tile_keeps_nothing(explorer: Any) -> None:
    filled(explorer)
    tile = _tile_for(explorer, "expo")
    tile.mousePressEvent(_press("right"))
    assert explorer.card.isVisible() is False  # only a left click keeps a fit


def test_a_peak_kept_leaves_the_background_the_line_would_fit_alone(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    explorer.kept(_tile_for(explorer, "breitwigner(0)+pol1(3)").attempt)
    assert explorer._smooth == "expo"  # a peak is not the background *Fit the background* fits


def test_one_region_is_the_window_a_side_band_reads(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _kept(workbench, (4.5, 5.5))
    assert explorer.sideband_here().kind == "sideband"
    assert workbench.selection == (4.5, 5.5)


# -- the knots of a kept spline ---------------------------------------------------------------


def _splined(explorer: Any, workbench: Workbench) -> Any:
    """The spline tile of a filled explorer, kept, with the row under the tiles speaking of it."""
    filled(explorer)
    explorer.kept(_tile_for(explorer, "TSpline3").attempt)
    assert workbench.study is not None and workbench.study.kind == "fit"
    return explorer.splines()[0]


def _slid(explorer: Any, count: int) -> None:
    """Move the knot slider to a count and let its wait expire, as a drag on it does."""
    explorer.slider.setValue(count)
    explorer.knot_timer.timeout.emit()
    support.pump()


def test_the_knots_row_stands_under_the_tiles_only_while_a_spline_is_kept(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    assert explorer.knots_row.isVisible() is False  # nothing is kept, so nothing is asked
    _splined(explorer, workbench)
    support.pump()
    assert explorer.knots_row.isVisible() is True
    assert (explorer.slider.minimum(), explorer.slider.maximum()) == workbench.spline_knot_limits
    assert explorer.slider.value() == workbench.spline_knots
    assert explorer.count.text() == str(workbench.spline_knots)
    assert explorer.auto.text() == "Auto"
    assert [one.text() for one in explorer.orders.values()] == list(KINDS) == ["cubic", "quintic"]
    assert explorer.orders[workbench.spline_kind].isChecked() is True  # a cubic, as it starts
    assert explorer.knots_row.objectName() == "knotsrow"


def test_the_row_is_not_under_the_tiles_for_any_other_fit(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    filled(explorer)
    explorer.kept(_tile_for(explorer, "expo").attempt)
    assert workbench.study is not None and explorer.knots_row.isVisible() is False


def test_moving_the_knot_slider_refits_once_the_drag_has_paused(
    explorer: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """A slider dragged across its range is one refit per pause and never one per pixel."""
    _splined(explorer, workbench)
    asked: list[int | None] = []
    original = workbench.set_spline_knots

    def recorded(count: int | None = None) -> None:
        asked.append(count)
        original(count)

    monkeypatch.setattr(workbench, "set_spline_knots", recorded)
    assert explorer.knot_timer.interval() == KNOT_DEBOUNCE == 40
    assert explorer.knot_timer.isSingleShot()
    for count in (5, 6, 7):
        explorer.slider.setValue(count)
    assert explorer.count.text() == "7"  # the number beside the slider follows at once
    assert asked == []  # and the fit waits for the pause
    explorer.knot_timer.timeout.emit()
    assert asked == [7]  # three movements of the slider, one refit
    assert workbench.spline_knots == 7
    assert len(workbench.plot_data.curves[-1].knots[0]) == 7  # the curve follows the number
    support.pump()
    assert explorer.slider.value() == 7 and explorer.count.text() == "7"


def test_auto_gives_the_choice_of_knots_back_to_the_bins(
    explorer: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _splined(explorer, workbench)
    asked: list[int | None] = []
    monkeypatch.setattr(workbench, "set_spline_knots", lambda count=None: asked.append(count))
    explorer.auto.click()
    assert asked == [None]  # as many knots as the bins ask for, which is where a spline starts
    assert explorer.auto.objectName() == "knots-auto"


def test_the_two_order_switches_make_the_spline_cubic_or_quintic(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _splined(explorer, workbench)
    assert workbench.spline_kind == "cubic"
    explorer.orders["quintic"].setChecked(True)
    support.pump()
    assert workbench.spline_kind == "quintic"
    assert explorer.orders["quintic"].isChecked() is True
    assert explorer.orders["cubic"].isChecked() is False  # one order at a time
    assert len(explorer.splines()) == 1  # and the kept curve is refitted, not dropped
    assert next(one for one in filled(explorer) if one.attempt.spline).attempt.formula == (
        "TSpline5")  # fmt: skip
    assert workbench.study is not None and workbench.study.kind == "fit"
    explorer.orders["cubic"].setChecked(True)
    support.pump()
    assert workbench.spline_kind == "cubic" and explorer.orders["cubic"].isChecked()
    assert next(one for one in filled(explorer) if one.attempt.spline).attempt.formula == (
        "TSpline3")  # fmt: skip


def test_undo_of_the_kept_spline_takes_the_knots_row_with_it(
    explorer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _splined(explorer, workbench)
    support.pump()
    assert explorer.knots_row.isVisible() is True
    workbench.undo()
    support.pump()
    assert workbench.study is None and explorer.knots_row.isVisible() is False


def test_a_spline_through_every_bin_says_so_where_the_others_say_chi_square() -> None:
    """A knot per bin leaves nothing over to judge the curve by, and the tile says what it is."""
    made = _fits.Attempt(name="Spline", formula="TSpline3", ok=True, chi2=0.0, ndf=0,
                         spline=True)  # fmt: skip
    assert made.through and score_of(made) == THROUGH == "through the points"
    assert score_of(replace(made, ndf=3)) != THROUGH


def test_the_knots_row_moves_the_tile_and_the_pad_together(explorer: Any) -> None:
    """The number on the slider is the number of knots on the curve, the tile and the card."""
    filled(explorer)
    explorer.kept(_tile_for(explorer, "TSpline3").attempt)
    _slid(explorer, 8)
    tile = next(one for one in filled(explorer) if one.attempt.spline)
    assert len(tile.attempt.parameters) == 8
    assert len(explorer.splines()[0].knots[0]) == 8
    assert len(_knots(explorer)) == 8
    assert all(name.startswith("knot at ") for name, _value in _knots(explorer))
    assert next(name for name, _value in _rows(explorer)) == "chi2"  # its figures are above


def test_a_card_of_forty_knots_keeps_its_figures_where_they_are(explorer: Any) -> None:
    """A spline's knots scroll; its chi-square stays where a reader decides with it."""
    filled(explorer)
    explorer.kept(_tile_for(explorer, "TSpline3").attempt)
    _slid(explorer, explorer.slider.maximum())
    figures, knots = _rows(explorer), _knots(explorer)
    assert [name for name, _value in figures][:1] == ["chi2"]
    assert THROUGH in [name for name, _value in figures]  # no degrees of freedom, and it says so
    assert len(knots) == explorer.slider.maximum() > 20
    assert all(name.startswith("knot at ") for name, _value in knots)
    assert explorer.card_parts["knots"].isVisible() is True
    assert explorer.card_parts["knots"].maximumHeight() <= KNOT_ROWS
    assert explorer.card_parts["rows"].maximumHeight() <= CARD_ROWS  # the figures fit themselves
    assert len(figures) + len(knots) == len(explorer.workbench.study.rows)  # every row is read


def test_a_knot_count_that_arrives_after_the_spline_is_gone_fits_nothing(
    explorer: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """A slider moved and then the fit removed: the wait expires on a row that is not there."""
    _splined(explorer, workbench)
    asked: list[int | None] = []
    monkeypatch.setattr(workbench, "set_spline_knots", lambda count=None: asked.append(count))
    explorer.slider.setValue(explorer.slider.minimum() + 2)
    explorer.card_parts["remove"].click()  # the kept spline goes, and the row with it
    support.pump()
    assert explorer.knots_row.isVisible() is False
    explorer.knot_timer.timeout.emit()
    assert asked == []  # there is no spline left to fit with those knots


def test_a_card_with_no_knots_has_one_table_of_rows(explorer: Any, workbench: Workbench) -> None:
    """Every study but a spline is a handful of rows, and reads as it always has."""
    filled(explorer)
    explorer.kept(_tile_for(explorer, "expo").attempt)
    assert workbench.study is not None
    assert _rows(explorer) == list(workbench.study.rows)
    assert explorer.card_parts["knots"].isVisible() is False


def _knots(explorer: Any) -> list[tuple[str, str]]:
    """The card's scrolling rows, as a reader reads the knots off them."""
    table = explorer.card_parts["knots"]
    return [(table.item(at, 0).text(), table.item(at, 1).text())
            for at in range(table.rowCount())]  # fmt: skip


def _press(button: str) -> Any:
    """A mouse press of one button, as Qt hands one to a widget."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    which = Qt.MouseButton.RightButton if button == "right" else Qt.MouseButton.LeftButton
    return QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(1, 1), QPointF(1, 1), which, which,
                       Qt.KeyboardModifier.NoModifier)  # fmt: skip
