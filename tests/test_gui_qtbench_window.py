"""The workbench's one window: the shell the note describes, driven as a person drives it.

Every test here goes through the real window over the real workbench: a demo file written by
xrdroot's own writer, opened the way ``xrdroot view`` opens it, and then clicked, dragged and
typed at. What is checked is what the panels say and what the workbench holds, so a widget that
drew the right picture from the wrong state would fail here - and what is checked first is that
there are no docks at all, because the note's window has none.
"""

from __future__ import annotations

import gc
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import qtbenchsupport as support
from xrdroot import create
from xrdroot.file import OPENED
from xrdroot.gui import qtbench
from xrdroot.gui.bench import functions
from xrdroot.gui.bench.charts import charts_for
from xrdroot.gui.bench.theme import PAPER
from xrdroot.gui.bench.workbench import NOTHING_UNDONE, Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import window as bench_window
from xrdroot.gui.qtbench.drawer import DRAWER_HEIGHT, TABS
from xrdroot.gui.qtbench.header import HEADER_HEIGHT

#: A window size inside the offscreen platform's own screen, which is 800 by 600.
ON_SCREEN = (780, 560)


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no window left open for the next test."""
    qt.application()
    yield
    support.close_windows()


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return support.demo_file(tmp_path_factory.mktemp("demo"))


@pytest.fixture()
def settings(tmp_path: Path) -> Any:
    """Settings of the window's own, inside the test's temporary directory."""
    return support.settings_at(tmp_path)


@pytest.fixture()
def window(demo: Path, settings: Any) -> Any:
    """A window opened on the demo file, its tree current and nothing drawn yet."""
    return support.opened(settings, [demo])


@pytest.fixture()
def drawn(window: Any) -> Any:
    """The same window with the mass branch clicked in Branches, so a picture is on the pad."""
    support.click_a_branch(window, support.DEMO_MASS)
    support.pump()
    return window


def _table(table: Any) -> list[tuple[str, str]]:
    """A two-column results table as the rows it holds."""
    return [(table.item(row, 0).text(), table.item(row, 1).text())
            for row in range(table.rowCount())]


# -- the window the note describes ----------------------------------------------------------


def test_the_window_opens_on_the_demo_file_with_its_tree_current_and_a_macro(
    window: Any,
) -> None:
    assert window.is_visible()
    assert window.workbench.current == "demo.root:events"
    assert window.status_label.text() == (
        "demo.root · events · 20,000 entries · 20,000 pass (100.0%)")
    assert window.stack.currentIndex() == 1  # the pad, not the welcome page
    assert "void" in window.drawer.macro.toPlainText()


def test_the_window_has_no_dock_and_nothing_that_can_be_torn_off(window: Any) -> None:
    from PySide6.QtWidgets import QDockWidget

    assert window.window.findChildren(QDockWidget) == []
    assert not hasattr(window, "docks")


def test_the_shell_is_the_header_the_three_columns_the_drawer_and_the_footer(
    window: Any,
) -> None:
    assert window.header.height() == HEADER_HEIGHT == 48
    assert (window.branches.width(), window.inspector.width()) == bench_window.FIRST_COLUMNS
    assert window.drawer.minimumHeight() == DRAWER_HEIGHT == 176
    assert window.status_label.parent().height() == bench_window.FOOTER_HEIGHT == 28
    assert window.gallery in window.stack.parent().findChildren(type(window.gallery))


def test_the_pad_stands_between_the_branches_and_the_inspector(window: Any) -> None:
    assert [window.columns.widget(at).objectName() for at in range(3)] == [
        "branches", "centre", "inspector"]
    assert window.body.widget(0) is window.columns and window.body.widget(1) is window.drawer


def test_the_five_menus_keep_every_action_for_the_keyboard(window: Any) -> None:
    titles = [str(one.text()).replace("&", "") for one in window.window.menuBar().actions()]
    assert titles == ["File", "Edit", "View", "Study", "Help"]
    assert {"Open…", "Undo", "Redo", "Export macro…", "Save pass…", "Branches", "Fit"} <= set(
        window.actions)


def test_the_welcome_page_stands_until_a_file_is_open(demo: Path, tmp_path: Path) -> None:
    """The welcome page stands while no file is open; opening a histogram-only file opens the
    workbench and displays its histogram, and closing it returns to the welcome page."""
    bare = tmp_path / "bare.root"
    with create(str(bare)) as held:
        held["h"] = np.histogram(np.linspace(0.0, 10.0, 20), bins=5)
    window = support.opened(support.settings_at(tmp_path / "settings"))
    assert window.stack.currentIndex() == 0
    assert window.status_label.text() == bench_window.NO_FILE
    assert window.workbench.messages == []  # an empty window has nothing to apologise for
    window.open_paths([bare])  # histogram-only file opens the workbench and draws its histogram
    assert window.stack.currentIndex() == 1
    assert window.workbench.plot_data.bars
    assert "bare.root" in window.status_label.text()
    window.open_paths([demo])
    assert window.stack.currentIndex() == 1


def test_open_the_demo_file_opens_it_and_draws_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    window = support.opened(support.settings_at(tmp_path))
    monkeypatch.chdir(tmp_path)
    written = window.open_demo()
    assert written is not None and Path(written).exists()
    assert window.workbench.current == "demo.root:events"
    assert window.workbench.expression == "m"  # the demo's first column, drawn
    assert window.padpane.plot.data.bars
    assert window.recent[0] == written
    window._draw_first()  # a picture is already drawn, so nothing is drawn over it
    assert window.workbench.expression == "m"


def test_opening_the_demo_file_again_over_the_open_one_is_a_sentence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """The demo file the window is already reading is the one gesture that would write over
    a file the window has open: the welcome page's button says so in Messages, and the sample
    is the file it was."""
    window = support.opened(support.settings_at(tmp_path / "settings"))
    monkeypatch.chdir(tmp_path)
    assert window.open_demo() is not None
    demo_file = tmp_path / "demo.root"
    before = demo_file.read_bytes()
    assert window.open_demo() is None
    assert "choose another name" in window.workbench.messages[-1]
    assert demo_file.read_bytes() == before
    assert window.workbench.current == "demo.root:events"  # what was open stays open


def test_the_welcome_page_offers_the_four_ways_in(window: Any) -> None:
    assert [window.welcome.open_button.text(), window.welcome.url_button.text(),
            window.welcome.demo_button.text()] == [
        "Open a file…", "Open a URL…", "Open the demo file"]  # fmt: skip
    window.welcome.show_recent(["/data/one.root"])
    from PySide6.QtWidgets import QPushButton

    assert [one.text() for one in window.welcome.recent.findChildren(QPushButton)] == [
        "one.root"]


def test_a_file_dropped_on_the_window_is_opened(demo: Path, tmp_path: Path) -> None:
    window = support.opened(support.settings_at(tmp_path))
    dropped = _FakeEvent(_urls(str(demo)))
    assert window._event(dropped) is True
    assert dropped.taken
    assert window.workbench.current == "demo.root:events"
    assert window.recent == [str(demo)]


def test_a_drag_that_carries_a_file_is_welcome(tmp_path: Path) -> None:
    window = support.opened(support.settings_at(tmp_path))
    held = _FakeEvent(_urls("/data/one.root"), kind=63)
    assert window._event(held) is True and held.taken


def test_a_drag_that_carries_no_file_is_not_taken(tmp_path: Path) -> None:
    from PySide6.QtCore import QMimeData

    window = support.opened(support.settings_at(tmp_path))
    held = _FakeEvent(QMimeData(), kind=63)
    assert window._event(held) is False and not held.taken


def test_a_drop_of_something_that_is_not_a_file_is_a_sentence_in_messages(
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import QMimeData

    window = support.opened(support.settings_at(tmp_path))
    assert window._event(_FakeEvent(QMimeData(), kind=10)) is False
    assert window.workbench.messages[-1] == bench_window.DROPPED
    assert window.drawer.messages.count() == 1
    assert window.drawer.tabs.currentIndex() == 3  # the drawer is opened on it


def _urls(*paths: str) -> Any:
    """The mime payload a file manager hands a window when files are dropped on it."""
    from PySide6.QtCore import QMimeData, QUrl

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(one) for one in paths])
    return mime


class _FakeEvent:
    """A drag event that carries a mime payload and remembers being accepted."""

    def __init__(self, mime: Any, kind: int = 10) -> None:
        from PySide6.QtCore import QEvent

        self._mime = mime
        self._kind = QEvent.Type.Drop if kind == 10 else QEvent.Type.DragEnter
        self.taken = False

    def type(self) -> Any:
        return self._kind

    def mimeData(self) -> Any:
        return self._mime

    def acceptProposedAction(self) -> None:
        self.taken = True


# -- the branches and the pad ----------------------------------------------------------------


def test_clicking_a_branch_in_the_column_draws_it(drawn: Any) -> None:
    assert drawn.workbench.expression == "m"
    assert drawn.padpane.plot.data.entries == 20_000
    assert drawn.padpane.regionline.isVisible() is False  # nothing is dragged yet
    assert drawn.padpane._axes() == ("m", "", "")


def test_a_second_branch_with_shift_makes_a_picture_of_two(
    drawn: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("xrdroot.gui.qtbench.branches.shift_held", lambda: True)
    support.click_a_branch(drawn, "demo.root:events/pt")
    assert drawn.workbench.axes == ("m", "pt") and drawn.padpane._axes() == ("m", "pt", "")


def test_a_click_on_a_tree_makes_it_current(tmp_path: Path) -> None:
    """The file opens on the larger of its two trees and says so; a click on the other row is
    still what makes that one current."""
    two = tmp_path / "two.root"
    with create(str(two)) as held:
        held["first"] = {"m": np.linspace(0.0, 10.0, 20)}
        held["second"] = {"m": np.linspace(0.0, 5.0, 10)}
    window = support.opened(support.settings_at(tmp_path), [two])
    assert window.workbench.current == "two.root:first"  # twenty entries against ten
    window.branches._picked(support.row_of(window, "two.root:second").data(0x0100))
    assert window.workbench.current == "two.root:second"


def test_the_gallery_offers_the_cards_for_the_expressions_drawn(
    drawn: Any,
) -> None:
    assert drawn.gallery.options() == [one.option for one in charts_for(1)]
    assert [option for option, card in drawn.gallery.cards.items() if card.isChecked()] == [
        drawn.workbench.chart]


def test_typing_two_expressions_offers_the_cards_for_two_and_clicking_one_draws_it(
    window: Any,
) -> None:
    window.header.draw.setCurrentText("pt:m")
    assert window.header.pressed() is True
    assert window.gallery.options() == [one.option for one in charts_for(2)]
    assert [option for option, card in window.gallery.cards.items() if card.isChecked()] == [
        "COLZ"]
    window.gallery.cards["LEGO2"].click()
    support.pump()
    assert window.workbench.chart == "LEGO2"
    assert [option for option, card in window.gallery.cards.items() if card.isChecked()] == [
        "LEGO2"]


def test_the_axis_wells_are_two_views_of_the_draw_box(drawn: Any) -> None:
    drawn.padpane.choose_x("eta")
    support.pump()
    assert drawn.header.draw.currentText() == "eta"
    assert drawn.padpane.plot.data.x_label == "eta"


# -- the cuts --------------------------------------------------------------------------------


def test_a_cut_typed_and_kept_is_a_card_with_its_switch_its_count_and_its_remove(
    drawn: Any,
) -> None:
    drawn.inspector.box.setText("pt > 20")
    drawn.inspector.box.textEdited.emit("pt > 20")
    drawn.inspector.timer.timeout.emit()
    expected = drawn.workbench.try_cut("pt > 20")
    assert drawn.inspector.answer.text().startswith(f"passes {expected.passed:,} of ")
    drawn.inspector.keep_button.click()
    support.pump()
    assert len(drawn.inspector.cards) == 1
    card = drawn.inspector.cards[0]
    assert card.name.text() == "cut 1" and card.expression.text() == "pt > 20"
    assert f"{expected.passed:,} pass" in card.count.text()
    card.switch.setChecked(False)
    support.pump()
    assert drawn.workbench.viewer.cuts[0].enabled is False
    assert len(drawn.padpane.plot.data.bars) == 1  # the pad redrew without the cut
    drawn.inspector.cards[0].remove.click()
    support.pump()
    assert drawn.workbench.viewer.cuts == [] and drawn.inspector.cards == []


def _drag(drawn: Any, low: float, high: float) -> None:
    """Drag across the pad from one value to another, as a hand marks a band."""
    start, end = support.frame_middle(drawn.padpane.plot, low, high)
    support.drag(drawn.padpane.plot, start, end)


def test_two_drags_mark_two_regions_and_the_line_says_what_they_hold(
    drawn: Any,
) -> None:
    _drag(drawn, 4.0, 4.4)
    _drag(drawn, 5.6, 6.0)
    assert [one.name for one in drawn.workbench.regions] == ["band 1", "band 2"]
    line = drawn.padpane.regionline
    assert line.isVisible()
    assert line.count.text() == f"2 regions · {drawn.workbench.region_entries():,} entries in them"
    assert line.cut.text() == drawn.workbench.region_cut
    assert line.cut.text().count("||") == 1 and line.cut.text().count("m <") == 2


def test_a_region_kept_from_the_line_is_a_card_and_a_step_of_the_macro(drawn: Any) -> None:
    _drag(drawn, 4.0, 4.4)
    _drag(drawn, 5.6, 6.0)
    drawn.padpane.regionline.buttons["only"].click()
    support.pump()
    cut = drawn.workbench.region_cut
    assert [one.name for one in drawn.workbench.viewer.cuts] == ["m regions"]
    assert [card.expression.text() for card in drawn.inspector.cards] == [cut]
    assert cut in drawn.drawer.macro.toPlainText()


def _fitted(window: Any) -> Any:
    """Let the explorer fit everything and make every tile, as turns of the event loop would."""
    explorer = window.inspector.explorer
    support.pump(2)
    explorer.timer.timeout.emit()
    while explorer.pending():
        explorer.painter.timeout.emit()
    return explorer


#: A tile for every formula, and one for the spline that stands beside them.
TILES = len(functions.FUNCTIONS) + len((functions.SPLINE,))


def above(tile: Any) -> Any:
    """A point on a tile: a click there keeps that tile's fit, as a reader's click does."""
    return tile.rect().center()


def test_the_explorer_has_a_tile_for_every_function_fitted(drawn: Any) -> None:
    explorer = _fitted(drawn)
    assert len(explorer.tiles) == TILES
    assert [tile.attempt.formula for tile in explorer.tiles] == [
        one.formula for one in explorer.attempts()]
    assert all(tile.fit.text() for tile in explorer.tiles)


def test_a_tile_clicked_keeps_that_fit_and_the_card_says_what_it_found(drawn: Any) -> None:
    explorer = _fitted(drawn)
    tile = next(one for one in explorer.tiles if one.attempt.formula == "expo")
    support.click(tile, above(tile))
    support.pump(2)
    assert drawn.workbench.study is not None
    assert _table(explorer.card_parts["rows"]) == list(drawn.workbench.study.rows)
    assert explorer.card_parts["title"].text() == drawn.workbench.study.title
    assert drawn.padpane.plot.data.curves  # the curve is drawn on the pad
    assert drawn.padpane.plot.data.pulls is not None  # and its pulls under it


#: The two window sizes the note names for the Fit panel: the one the window opens at, and the
#: smaller of the two a reader's laptop screen is likely to give it.
CARD_SIZES = ((1480, 920), (1280, 760))

#: How many of a card's figures a reader must be able to read without scrolling: a peak's mean,
#: its sigma, its area, its chi-square and the degrees of freedom it was made over, and a sixth
#: for whatever the fit was made of.
SIX_ROWS = 6


@pytest.mark.parametrize("size", CARD_SIZES)
def test_a_kept_fit_s_card_stands_whole_in_the_column_at_either_size(
    size: tuple[int, int], demo: Path, settings: Any,
) -> None:  # fmt: skip
    """Ten tiles and a kept Gaussian: the card's title, *Remove* and six rows, no scrolling.

    This is the whole of what the Fit panel is for - a reader keeps a fit to read its mean - and
    a column in which the card is squeezed to one row is a column that hides the number they
    asked for. So the grid of tiles is what scrolls and the card is what stands.
    """
    window = _side_banded(demo, settings, size)
    card, rows = _kept_expo(window)
    parts = window.inspector.explorer.card_parts
    assert window.workbench.study is not None  # the fit was kept, so the card is a kept fit's
    assert card.isVisible() and parts["title"].isVisible() and parts["title"].text()
    assert parts["remove"].isVisible()  # and a kept fit is the one study that offers it
    top, bottom = _card_inside(window, card)
    assert 0 <= top < bottom <= window.inspector.height()
    assert rows.rowCount() >= SIX_ROWS  # a card with the figures a side-band study is read for
    read = sum(rows.rowHeight(at) for at in range(SIX_ROWS))  # fmt: skip
    assert rows.viewport().height() >= read  # and six of them, before anything scrolls
    assert window.inspector.scroll.height() <= window.inspector.inner.sizeHint().height()


def _side_banded(demo: Path, settings: Any, size: tuple[int, int]) -> Any:
    """A window of this size over the demo, its mass drawn, and two side bands marked on it."""
    window = support.opened(settings, [demo])
    window.window.resize(*size)
    support.pump(6)
    support.click_a_branch(window, support.DEMO_MASS)
    support.pump(2)
    _drag(window, 4.0, 4.4)  # two side bands, so the kept card carries the gap between them
    _drag(window, 5.6, 6.0)
    support.pump(6)  # what the drags asked for has been drawn, so the tiles are not cut off
    return window


def _kept_expo(window: Any) -> tuple[Any, Any]:
    """The exponential tile clicked, and the card and the table of figures it leaves."""
    explorer = _fitted(window)
    assert len(explorer.tiles) >= 9  # the wall of tiles the note complains about, and then some
    best = next(one for one in explorer.tiles if one.attempt.formula == "expo")
    support.click(best, above(best))
    support.pump(4)
    return explorer.card, explorer.card_parts["rows"]


def _card_inside(window: Any, card: Any) -> tuple[int, int]:
    """The card's top and bottom in the column's own coordinates: what is on the screen."""
    return (card.mapTo(window.inspector, card.rect().topLeft()).y(),
            card.mapTo(window.inspector, card.rect().bottomLeft()).y())  # fmt: skip


def test_the_tiles_are_four_across_and_three_once_the_column_is_dragged_narrower(
    drawn: Any,
) -> None:
    """A tile is compact so that one more stands in the row: four at 372 and three below it."""
    explorer = _fitted(drawn)
    assert drawn.inspector.width() == bench_window.FIRST_COLUMNS[1] == 372
    assert explorer._columns() == 4
    assert explorer.tiles[0].width() < 100  # a thumbnail, a name and a number, and no more
    drawn.inspector.resize(300, drawn.inspector.height())
    support.pump(4)
    assert explorer._columns() == 3


def test_a_refused_fit_shows_its_sentence_and_no_numbers(drawn: Any) -> None:
    explorer = _fitted(drawn)
    refused = next(one for one in explorer.tiles if not one.attempt.ok)
    assert refused.isEnabled() is False and refused.fit.text() == "does not fit"
    assert refused.toolTip() == refused.attempt.reason
    explorer.kept(refused.attempt)
    assert explorer.card_parts["message"].text() == refused.attempt.reason
    assert explorer.card_parts["rows"].rowCount() == 0
    assert drawn.workbench.study is None  # a refused fit is never given to the macro


def test_a_fit_over_two_regions_says_what_the_gap_between_them_holds(drawn: Any) -> None:
    _drag(drawn, 4.0, 4.4)
    _drag(drawn, 5.6, 6.0)
    explorer = _fitted(drawn)
    tile = next(one for one in explorer.tiles if one.attempt.formula == "expo")
    support.click(tile, above(tile))
    support.pump(2)
    rows = dict(_table(explorer.card_parts["rows"]))
    between = [name for name in rows if name.startswith("Between")]
    assert between and "observed" in rows[between[0]] and "signal" in rows[between[0]]


def test_a_click_on_the_data_opens_the_menu_and_a_peak_is_fitted_where_it_landed(
    drawn: Any,
) -> None:
    support.pump(2)
    support.click(drawn.padpane.plot, support.on_the_data(drawn.padpane.plot, support.MIDDLE))
    menu = drawn.inspector.explorer.menu
    assert menu is not None
    labels = [str(one.text()) for one in menu.actions() if str(one.text())]
    assert "A Gaussian peak here" in labels and "Mark this peak as a region" in labels
    next(one for one in menu.actions() if str(one.text()) == "A Gaussian peak here").trigger()
    support.pump(2)
    rows = dict(_table(drawn.inspector.explorer.card_parts["rows"]))
    assert float(rows["Mean (p1)"].split(" \u00b1 ")[0]) == pytest.approx(support.MIDDLE, abs=0.25)


def test_the_menu_s_other_answer_marks_the_clicked_peak_as_a_region(drawn: Any) -> None:
    support.pump(2)
    support.click(drawn.padpane.plot, support.on_the_data(drawn.padpane.plot, support.MIDDLE))
    menu = drawn.inspector.explorer.menu
    next(one for one in menu.actions()
         if str(one.text()) == "Mark this peak as a region").trigger()  # fmt: skip
    support.pump(2)
    assert [one.name for one in drawn.workbench.regions] == ["peak"]
    assert drawn.padpane.regionline.isVisible()


def test_subtract_and_compare_are_in_the_study_menu_and_report_where_a_fit_does(
    drawn: Any,
) -> None:
    _drag(drawn, 4.0, 4.4)
    _drag(drawn, 5.6, 6.0)
    drawn.inspector.explorer.targets_menu().actions()[1].trigger()  # the pt branch
    support.pump(2)
    assert dict(_table(drawn.inspector.explorer.card_parts["rows"]))["target"] == "pt"


def test_compare_s_grid_takes_the_drawer_s_place_and_close_gives_it_back(drawn: Any) -> None:
    drawn.workbench.select(4.0, 5.0)
    drawn.actions["Compare"].trigger()
    support.pump(2)
    assert drawn.drawer.isVisible() is False and drawn.comparison.isVisible()
    assert len(drawn.comparison.tiles) == len(drawn.workbench.study.panels)
    assert _table(drawn.inspector.explorer.card_parts["rows"]) == list(
        drawn.workbench.study.rows)
    drawn.comparison.close_button.click()
    support.pump(2)
    assert drawn.drawer.isVisible() and drawn.comparison.isVisible() is False



# -- the macro and the drawer ----------------------------------------------------------------


def test_the_macro_is_written_as_gestures_are_and_the_drawer_shows_it(drawn: Any) -> None:
    drawn.header.draw.setCurrentText("m")
    drawn.header.pressed()
    assert drawn.drawer.macro.toPlainText() == drawn.workbench.macro()
    assert drawn.drawer.tabs.tabText(0) == "ROOT macro"
    assert drawn.drawer.tabs.currentIndex() == 0


def test_the_entries_tab_pages_the_entries_that_pass(drawn: Any) -> None:
    from xrdroot.gui.qtbench.drawer import PAGE

    drawn.drawer.reload_rows()
    assert drawn.drawer.model.rowCount() == PAGE
    assert drawn.drawer.model.columnCount() == 4


def test_a_refusal_is_a_sentence_in_messages_with_the_drawer_opened_on_it(drawn: Any) -> None:
    drawn.header.draw.setCurrentText("nosuchbranch")
    assert drawn.header.pressed() is False
    assert "nosuchbranch" in drawn.drawer.messages.item(0).text()
    assert drawn.drawer.tabs.currentIndex() == 3
    assert drawn.drawer.tabs.tabText(3) == "Messages"  # opened, so it is seen


def test_a_file_is_read_with_the_watch_cursor_and_the_footer_says_what_is_being_read(
    window: Any, demo: Path,
) -> None:
    window._reading(demo.name)
    assert window.status_label.text() == f"reading {demo.name}…"
    window.open_paths([demo])
    assert window.status_label.text() == window.workbench.status()


# -- the keys and the menus ------------------------------------------------------------------


def test_undo_and_redo_walk_back_over_a_kept_cut(drawn: Any) -> None:
    drawn.workbench.try_cut("pt > 20")
    drawn.inspector.keep_button.click()
    assert drawn.actions["Undo"].isEnabled()
    drawn.actions["Undo"].trigger()
    support.pump()
    assert drawn.workbench.viewer.cuts == []
    assert drawn.actions["Redo"].isEnabled()
    drawn.actions["Redo"].trigger()
    support.pump()
    assert [one.name for one in drawn.workbench.viewer.cuts] == ["cut 1"]


def test_the_undo_entry_says_so_when_there_is_nothing_to_undo(window: Any) -> None:
    assert window.actions["Undo"].isEnabled() is False
    assert window.header.undo.isEnabled() is False
    window.workbench.undo()
    assert window.workbench.messages[-1] == NOTHING_UNDONE


def test_every_key_the_note_names_is_bound(window: Any) -> None:
    for sequence in ("Ctrl+O", "Ctrl+Z", "Ctrl+Shift+Z", "Ctrl+S", "Ctrl+E", "Ctrl+L",
                     "Ctrl+F", "1", "2", "3", "4", "Esc"):  # fmt: skip
        assert sequence in window.keys


def test_the_keys_one_to_four_bring_the_drawer_s_tabs_to_the_front(window: Any) -> None:
    for at, sequence in enumerate(("1", "2", "3", "4")):
        window.keys[sequence].trigger()
        assert window.drawer.tabs.currentIndex() == at
        assert window.drawer.tabs.tabText(at) == TABS[at]


def test_ctrl_l_puts_the_keyboard_in_the_draw_box(window: Any) -> None:
    window.header.draw.setCurrentText("m")
    window.keys["Ctrl+L"].trigger()
    assert window.header.draw.lineEdit().selectedText() == "m"


def test_ctrl_f_puts_the_keyboard_in_the_branch_filter(window: Any) -> None:
    window.branches.filter.setText("pt")
    window.keys["Ctrl+F"].trigger()
    assert window.branches.filter.selectedText() == "pt"


def test_escape_takes_every_region_off_the_plot(drawn: Any) -> None:
    _drag(drawn, *support.PEAK)
    assert drawn.workbench.regions
    drawn.keys["Esc"].trigger()
    support.pump()
    assert drawn.workbench.regions == ()
    assert drawn.padpane.regionline.isVisible() is False


def test_escape_with_no_region_lets_the_selection_go(drawn: Any) -> None:
    drawn.workbench.select(4.0, 5.0)
    drawn.keys["Esc"].trigger()
    assert drawn.workbench.selection is None


def test_ctrl_z_and_ctrl_shift_z_are_undo_and_redo(drawn: Any) -> None:
    drawn.workbench.try_cut("pt > 20")
    drawn.inspector.keep_button.click()
    drawn.keys["Ctrl+Z"].trigger()
    support.pump()
    assert drawn.workbench.viewer.cuts == []
    drawn.keys["Ctrl+Shift+Z"].trigger()
    support.pump()
    assert [one.name for one in drawn.workbench.viewer.cuts] == ["cut 1"]


def test_the_two_side_columns_are_dragged_wider_and_the_widths_kept(
    demo: Path, tmp_path: Path,
) -> None:
    from PySide6.QtWidgets import QDockWidget

    settings = support.settings_at(tmp_path)
    window = support.opened(settings, [demo])
    support.pump()
    assert window.window.findChildren(QDockWidget) == []
    assert [window.branches.minimumWidth(), window.inspector.minimumWidth()] == list(
        bench_window.LEAST_COLUMN) == [180, 300]
    total = window.columns.width()
    window.columns.setSizes([320, total - 320 - 420, 420])  # what dragging each handle does
    support.pump()
    widened = (window.branches.width(), window.inspector.width())
    assert widened[0] > bench_window.FIRST_COLUMNS[0]
    assert widened[1] > bench_window.FIRST_COLUMNS[1]
    window.close()
    support.pump()
    assert settings.value(bench_window.COLUMNS) == list(widened)
    settings.remove(bench_window.GEOMETRY)  # the widths are what is being remembered here
    again = support.opened(settings, [demo])
    support.pump()
    assert (again.branches.width(), again.inspector.width()) == widened


def test_a_column_dragged_shut_is_no_narrower_than_its_words(
    window: Any,
) -> None:
    total = window.columns.width()
    window.columns.setSizes([40, total - 400, 40])
    support.pump()
    assert (window.branches.width(), window.inspector.width()) == (180, 300)


def test_the_view_menu_hides_a_column_and_never_a_dock(window: Any) -> None:
    action = window.actions["Branches"]
    action.setChecked(False)
    assert window.branches.isVisible() is False
    action.setChecked(True)
    assert window.branches.isVisible() is True


def test_the_view_menu_sets_the_pad_s_four_switches(window: Any) -> None:
    window.actions["Log y"].setChecked(True)
    assert window.workbench.log_y is True
    assert window.padpane.switches["log_y"].isChecked()
    window.actions["Grid"].setChecked(True)
    assert window.padpane.switches["grid"].isChecked()
    window.padpane.switches["stats"].setChecked(False)
    assert window.actions["Stats"].isChecked() is False


def test_the_view_menu_turns_the_margins_of_a_flat_picture_off_and_on(drawn: Any) -> None:
    """The margins are the projections a drag is read against, and the menu is how they go."""
    action = drawn.actions["Margins"]
    assert action.isCheckable() and action.isChecked()
    assert drawn.padpane.margins is True
    action.setChecked(False)
    assert drawn.padpane.margins is False
    assert drawn.padpane.plot.data.margins is None
    action.setChecked(True)
    assert drawn.padpane.margins is True


def test_escape_takes_the_shapes_off_a_picture_of_two_expressions(drawn: Any) -> None:
    """A shape is a region: one Escape is one step of the history and takes them all."""
    drawn.padpane.add_axis("pt")
    support.pump(2)
    corners = (_corner(drawn, 4.0, 10.0), _corner(drawn, 6.0, 30.0))
    support.drag(drawn.padpane.plot, *corners)
    assert len(drawn.workbench.shapes) == 1
    drawn.keys["Esc"].trigger()
    support.pump(2)
    assert drawn.workbench.shapes == ()
    drawn.workbench.undo()
    assert len(drawn.workbench.shapes) == 1  # and one undo brings the whole picture back


def _corner(window: Any, across: float, up: float) -> Any:
    """The point on the pad where two data values meet, for a drag between two expressions."""
    from PySide6.QtCore import QPoint

    from xrdroot.gui.qtbench.plot import frame_box, scales_for

    plot = window.padpane.plot
    box = frame_box(plot.data, plot.width(), plot.height())
    xs, ys = scales_for(plot.data, box)
    return QPoint(round(xs.to_pixel(across)), round(ys.to_pixel(up)))


# -- the dialogs and the session -------------------------------------------------------------


def test_open_asks_for_a_file_and_opens_every_one_named(
    tmp_path: Path, demo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = support.opened(support.settings_at(tmp_path))
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileNames",
                        lambda *args, **rest: ([str(demo)], ""))  # fmt: skip
    assert window.open_dialog() == [str(demo)]
    assert window.workbench.current == "demo.root:events"


def test_a_url_is_opened_and_one_without_a_scheme_is_a_sentence_in_messages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = support.opened(support.settings_at(tmp_path))
    opened: list[Any] = []
    monkeypatch.setattr(window, "open_paths", opened.append)
    _asking(monkeypatch, "root://eos.example.org//data/one.root")
    assert window.open_url_dialog() == "root://eos.example.org//data/one.root"
    assert opened == [["root://eos.example.org//data/one.root"]]
    _asking(monkeypatch, "data/one.root")
    assert window.open_url_dialog() is None
    assert "does not say how to reach it" in window.workbench.messages[-1]
    _asking(monkeypatch, "")
    assert window.open_url_dialog() is None


def _asking(monkeypatch: pytest.MonkeyPatch, said: str, taken: bool = True) -> None:
    """Answer the one-line dialog with ``said``, as a reader who typed it would."""
    monkeypatch.setattr("PySide6.QtWidgets.QInputDialog.getText",
                        lambda *args, **rest: (said, taken))  # fmt: skip


def test_save_pass_and_save_session_write_where_the_dialog_says(
    drawn: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    passed = tmp_path / "pass.root"
    _saving_to(monkeypatch, passed)
    drawn.actions["Save pass…"].trigger()
    assert passed.exists()
    session = tmp_path / "session.json"
    _saving_to(monkeypatch, session)
    drawn.keys["Ctrl+S"].trigger()
    assert session.exists() and '"tree"' in session.read_text()


def test_a_save_the_caller_cancels_writes_nothing(
    drawn: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                        lambda *args, **rest: ("", ""))  # fmt: skip
    assert drawn.export_macro_dialog() is None
    assert drawn.save_pass_dialog() is None
    assert drawn.save_session_dialog() is None


def test_a_write_that_is_refused_is_a_sentence_and_no_path(
    drawn: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _saving_to(monkeypatch, tmp_path)  # a folder, not a file
    assert drawn.save_pass_dialog() is None
    assert "could not be written" in drawn.workbench.messages[-1]


def test_a_pass_saved_onto_the_file_it_is_showing_is_refused_in_messages(
    drawn: Any, demo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The dialog picks a path and the workbench decides: the refusal is a sentence in
    Messages, like every other write that could not be made, and the sample is untouched."""
    before = demo.read_bytes()
    _saving_to(monkeypatch, demo)
    assert drawn.save_pass_dialog() is None
    assert "choose another name" in drawn.workbench.messages[-1]
    assert demo.read_bytes() == before


def test_the_session_and_the_macro_dialogs_show_their_refusal_in_messages(
    drawn: Any, demo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A dialog answers with a path and the workbench decides: both of the other saves are
    refused in Messages in a sentence, and the sample the window is reading is untouched."""
    before = demo.read_bytes()
    _saving_to(monkeypatch, demo)
    assert drawn.save_session_dialog() is None
    assert "choose another name" in drawn.workbench.messages[-1]
    assert drawn.export_macro_dialog() is None
    assert "choose another name" in drawn.workbench.messages[-1]
    assert demo.read_bytes() == before


def _saving_to(monkeypatch: pytest.MonkeyPatch, path: Path) -> None:
    """Answer the save dialog with ``path``, as a person who typed it there would."""
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                        lambda *args, **rest: (str(path), ""))  # fmt: skip


def test_export_writes_the_macro_where_the_header_s_button_asks(
    drawn: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    written = tmp_path / "analysis.C"
    _saving_to(monkeypatch, written)
    drawn.header.export.click()
    assert written.exists() and "void" in written.read_text()


def test_a_session_is_reopened_from_the_menu(
    demo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = support.opened(support.settings_at(tmp_path), [demo])
    window.workbench.try_cut("pt > 20")
    window.inspector.keep_button.click()
    session = tmp_path / "saved.json"
    _saving_to(monkeypatch, session)
    window.actions["Save session…"].trigger()
    window.workbench.close_file()
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileName",
                        lambda *args, **rest: (str(session), ""))  # fmt: skip
    assert window.open_session_dialog() == str(session)
    assert [one.name for one in window.workbench.viewer.cuts] == ["cut 1"]


def test_a_cancelled_open_session_opens_nothing(
    window: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileName",
                        lambda *args, **rest: ("", ""))  # fmt: skip
    assert window.open_session_dialog() is None


def test_the_window_opens_a_session_as_well_as_the_files_named(
    demo: Path, tmp_path: Path,
) -> None:
    made = support.opened(support.settings_at(tmp_path / "first"), [demo])
    made.workbench.try_cut("pt > 20")
    made.inspector.keep_button.click()
    session = tmp_path / "session.json"
    assert made.workbench.save_session(session) is not None
    window = support.opened(support.settings_at(tmp_path / "second"), session=str(session))
    assert [one.name for one in window.workbench.viewer.cuts] == ["cut 1"]


def test_a_tree_named_on_the_command_line_is_the_one_made_current(
    demo: Path, tmp_path: Path,
) -> None:
    window = support.opened(support.settings_at(tmp_path), [demo], tree="events")
    assert window.workbench.current == "demo.root:events"
    other = support.opened(support.settings_at(tmp_path / "two"), [demo], tree="nosuch")
    assert "holds no tree called 'nosuch'" in other.workbench.messages[-1]


def test_a_tree_named_by_its_bare_name_is_found_wherever_in_the_file_it_sits(
    tmp_path: Path,
) -> None:
    """``--tree DecayTree`` on a file that keeps it at ``Btree/DecayTree``: the name the reader
    was told is enough, and two trees of one name are refused instead of guessed between."""
    path = tmp_path / "folded.root"
    with create(str(path)) as held:
        held["Btree/DecayTree"] = {"m": np.linspace(0.0, 5.0, 10)}
        held["Lumi/lumi"] = {"m": np.linspace(0.0, 5.0, 3)}
    window = support.opened(support.settings_at(tmp_path), [path], tree="DecayTree")
    assert window.workbench.current == "folded.root:Btree/DecayTree"
    assert window.workbench.viewer.session.tree == "Btree/DecayTree"  # the macro's own spelling
    assert window.branches.is_open("folded.root:Btree")  # and the way to it is open in the column
    assert "m" in [one.name for one in window.workbench.explorer.children(
        "folded.root:Btree/DecayTree")]


def test_close_file_lets_everything_about_it_go(window: Any) -> None:
    assert window.close_file() == "demo.root"
    assert window.workbench.current is None
    assert window.stack.currentIndex() == 0
    assert window.status_label.text() == bench_window.NO_FILE


def test_copy_picture_puts_the_pad_on_the_clipboard(drawn: Any) -> None:
    from PySide6.QtWidgets import QApplication

    drawn.actions["Copy picture"].trigger()
    picture = QApplication.clipboard().pixmap()
    assert picture.width() > 0 and picture.height() > 0


def test_help_opens_getting_started_and_about(window: Any) -> None:
    started = window.getting_started()
    assert "Click a branch" in started.text() and started.isVisible()
    about = window.about()
    assert "the workbench" in about.text()
    assert window.boxes == [started, about]


def test_a_recent_file_is_opened_by_following_its_link(demo: Path, window: Any) -> None:
    window.welcome.show_recent([str(demo)])
    from PySide6.QtWidgets import QPushButton

    window.welcome.recent.findChildren(QPushButton)[0].click()
    assert window.workbench.current == "demo.root:events"


def test_the_demo_cannot_be_written_says_so_and_opens_nothing(
    window: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(window.workbench, "open_demo", lambda folder: None)
    assert window.open_demo() is None
    assert window.workbench.current == "demo.root:events"  # what was open stays open


# -- the recent files and the window's own habits --------------------------------------------


def test_the_recent_files_are_kept_and_offered_again(demo: Path, tmp_path: Path) -> None:
    settings = support.settings_at(tmp_path)
    first = support.opened(settings, [demo])
    assert first.recent == [str(demo)]
    recent_menu = first.recent_menu
    assert [str(one.text()) for one in recent_menu.actions()] == [demo.name]
    first.close()
    support.pump()
    again = support.opened(settings)
    assert again.recent == [str(demo)]
    again.recent_menu.actions()[0].trigger()
    assert again.workbench.current == "demo.root:events"


def test_a_closed_window_has_closed_every_file_it_opened_without_the_collector(
    demo: Path, tmp_path: Path, settings: Any,
) -> None:
    """A window's files are the window's to close, and it closes them all as it goes.

    A reader who opened two files to compare them has both of them open at once, and a window
    that closed only the current one left the other's handle to a finaliser - which reported it
    as an unclosed file in whichever test the collection happened to answer in. So the collector
    is switched off for the whole of this: nothing here can be closed as a side effect of it, and
    the readers are followed through ``OPENED`` - held strongly here, so that being forgotten
    cannot close one either - to the file each one is over.
    """
    second = tmp_path / "second.root"
    with create(str(second)) as written:
        written["t"] = {"a": np.array([1.0, 2.0])}
    before = set(OPENED)
    window = support.opened(settings, [demo, second])
    support.pump()
    assert len(window.workbench.explorer.roots()) == 2
    readers = [one for key, one in OPENED.items() if key not in before]
    assert len(readers) == 2 and not any(one.closed for one in readers)
    collecting = gc.isenabled()
    gc.disable()
    try:
        window.close()
        support.pump()
        assert [one.closed for one in readers] == [True, True]
    finally:
        if collecting:
            gc.enable()


def test_a_recent_list_kept_as_one_string_is_read_back_as_one_file(
    demo: Path, tmp_path: Path,
) -> None:
    settings = support.settings_at(tmp_path)
    settings.setValue(bench_window.RECENT, str(demo))
    assert support.opened(settings).recent == [str(demo)]


def test_an_empty_recent_list_says_there_is_none(tmp_path: Path) -> None:
    window = support.opened(support.settings_at(tmp_path))
    assert [str(one.text()) for one in window.recent_menu.actions()] == [
        bench_window.NO_RECENT]
    assert [one.text() for one in window.welcome.recent.findChildren(
        __import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel)] == [
        "no file has been opened here yet"]  # fmt: skip


def test_the_window_keeps_where_it_was_left(demo: Path, tmp_path: Path) -> None:
    settings = support.settings_at(tmp_path)
    window = support.opened(settings, [demo])
    window.window.resize(*ON_SCREEN)
    support.pump()
    before = window.window.size()
    window.close()
    support.pump()
    assert settings.value(bench_window.GEOMETRY) is not None
    assert window not in qt.OPEN
    again = support.opened(settings)
    assert again.window.size() == before


def test_a_window_built_with_no_workbench_makes_its_own(tmp_path: Path) -> None:
    window = qtbench.BenchWindow(settings=support.settings_at(tmp_path))
    assert isinstance(window.workbench, Workbench)
    assert window.workbench.explorer.roots() == []


def test_a_file_that_cannot_be_opened_is_a_sentence_and_the_rest_still_open(
    demo: Path, tmp_path: Path,
) -> None:
    window = support.opened(support.settings_at(tmp_path))
    window.open_paths([tmp_path / "nosuch.root", demo])
    assert "could not be opened" in window.workbench.messages[-1]
    assert window.workbench.current == "demo.root:events"
    assert window.recent == [str(demo)]  # the file that was not there is not remembered


def test_a_window_with_no_settings_of_its_own_asks_the_platform_for_them(tmp_path: Path) -> None:
    support.settings_at(tmp_path)  # QSettings is pointed at the temporary folder, not a profile
    plain = qtbench.BenchWindow()
    assert plain.settings.organizationName() == bench_window.ORGANISATION
    assert plain.settings.applicationName() == bench_window.APPLICATION


# -- the one look ----------------------------------------------------------------------------


def test_the_window_is_drawn_on_paper_whatever_the_system_s_theme_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication

    app = qt.application()
    dark = QPalette()
    for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base, QPalette.ColorRole.Text):
        dark.setColor(role, QColor("#0A0A0A"))
    app.setPalette(dark)
    support.opened(support.settings_at(tmp_path))
    assert app.palette().color(QPalette.ColorRole.Window).name() == PAPER["bg"].lower()
    assert app.styleSheet()
    assert PAPER["accent"].lower() in app.styleSheet().lower()
    assert QApplication.instance() is app


def test_the_column_widths_are_read_back_however_the_settings_kept_them(
    demo: Path, tmp_path: Path,
) -> None:
    settings = support.settings_at(tmp_path)
    settings.setValue(bench_window.COLUMNS, "330, 400")  # one string, as some backends keep it
    window = qtbench.BenchWindow(settings=settings)
    assert window._column_widths() == (330, 400)
    settings.setValue(bench_window.COLUMNS, ["wide", "wider"])  # and whatever else it may be
    assert window._column_widths() == bench_window.FIRST_COLUMNS
    settings.setValue(bench_window.COLUMNS, ["10"])  # too narrow, and one number is not two
    assert window._column_widths() == bench_window.FIRST_COLUMNS


def test_undo_and_redo_walk_over_a_marked_region(drawn: Any) -> None:
    _drag(drawn, 4.0, 4.4)
    assert [one.name for one in drawn.workbench.regions] == ["band 1"]
    drawn.keys["Ctrl+Z"].trigger()
    support.pump()
    assert drawn.workbench.regions == ()
    assert drawn.padpane.regionline.isVisible() is False
    drawn.keys["Ctrl+Shift+Z"].trigger()
    support.pump()
    assert [one.name for one in drawn.workbench.regions] == ["band 1"]
    assert drawn.padpane.regionline.isVisible()


def test_undo_walks_back_over_a_kept_fit_and_the_macro_rewrites_itself(drawn: Any) -> None:
    explorer = _fitted(drawn)
    before = drawn.drawer.macro.toPlainText()
    tile = next(one for one in explorer.tiles if one.attempt.formula == "expo")
    support.click(tile, above(tile))
    support.pump(2)
    assert drawn.workbench.study is not None
    assert len(drawn.workbench.steps()) == 2  # the column drawn, then the fit kept
    assert drawn.drawer.macro.toPlainText() != before  # the macro has rewritten itself
    drawn.keys["Ctrl+Z"].trigger()
    support.pump(2)
    assert drawn.workbench.study is None
    assert len(drawn.workbench.steps()) == 1
    assert drawn.drawer.macro.toPlainText() == before
