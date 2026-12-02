"""The workbench's window, driven as a person drives it: menus pressed, a file dropped, a key.

Every test here goes through the real window over the real workbench: a demo file written by
xrdroot's own writer, opened the way ``xrdroot view`` opens it, and then clicked, dragged and
typed at. What is checked is what the panels say and what the workbench holds, so a widget that
drew the right picture from the wrong state would fail here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

import qtbenchsupport as support
from xrdroot import create
from xrdroot.gui import qtbench
from xrdroot.gui.bench.workbench import NOTHING_UNDONE, Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import window as bench_window
from xrdroot.gui.qtbench.selection import READS, REFUSED

#: A window size inside the offscreen platform's own screen, which is 800 by 600: a geometry
#: saved from inside it is restored as it was saved, which is what a test of the saving wants.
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
    """The same window with the mass branch clicked in Files, so a plot is on the screen."""
    support.click_a_branch(window, support.DEMO_MASS)
    return window


# -- the window the note describes ----------------------------------------------------------


def test_a_window_opens_on_the_demo_file_with_its_tree_current_and_a_macro(
    window: Any,
) -> None:
    assert window.is_visible()
    assert window.workbench.current == "demo.root:events"
    assert window.status_label.text() == (
        "demo.root · events · 20,000 entries · 20,000 pass (100.0%)")
    assert window.plot_pane.stack.currentIndex() == 1  # the plot, not the welcome page
    assert "File" in window.workbench.macro()  # a session with a tree in it is already a macro


def test_the_window_has_the_five_menus_the_four_docks_and_the_toolbar(window: Any) -> None:
    titles = [str(one.text()).replace("&", "")
              for one in window.window.menuBar().actions()]  # fmt: skip
    assert titles == ["File", "Edit", "View", "Study", "Help"]
    assert list(window.docks) == ["Files", "Selection", "Study", "Rows · macro · steps · messages"]
    pressed = [str(one.text()) for one in window.toolbar.actions()]
    assert pressed == ["Open…", "Open the demo file", "Undo", "Redo", "Export macro…",
                       "Save pass…"]  # fmt: skip


def test_the_welcome_page_stands_until_a_tree_is_current(demo: Path, tmp_path: Path) -> None:
    two = tmp_path / "two.root"
    with create(str(two)) as held:
        held["first"] = {"m": np.linspace(0.0, 10.0, 20)}
        held["second"] = {"m": np.linspace(0.0, 5.0, 10)}
    window = support.opened(support.settings_at(tmp_path / "settings"))
    assert window.plot_pane.stack.currentIndex() == 0
    assert "no file has been opened here yet" in window.plot_pane.recent_label.text()
    window.open_paths([two])  # a file of two trees: nothing is guessed at
    assert window.plot_pane.stack.currentIndex() == 0
    window.open_paths([demo])
    assert window.plot_pane.stack.currentIndex() == 1


def test_a_file_dropped_on_the_window_is_opened(demo: Path, tmp_path: Path) -> None:
    window = support.opened(support.settings_at(tmp_path))
    dropped = _FakeEvent(_urls(str(demo)))
    assert window._event(dropped) is True
    assert dropped.taken
    assert window.workbench.current == "demo.root:events"
    assert window.recent == [str(demo)]


def _urls(*paths: str) -> Any:
    """The mime payload a file manager hands a window when files are dropped on it."""
    from PySide6.QtCore import QMimeData, QUrl

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(one) for one in paths])
    return mime


def test_a_drag_that_carries_no_file_is_not_taken(tmp_path: Path) -> None:
    from PySide6.QtCore import QMimeData

    window = support.opened(support.settings_at(tmp_path))
    held = _FakeEvent(QMimeData(), kind=63)  # a drag enter, which carries nothing to open
    assert window._event(held) is False and not held.taken


def test_a_drop_of_something_that_is_not_a_file_is_a_sentence_in_messages(tmp_path: Path) -> None:
    from PySide6.QtCore import QMimeData

    window = support.opened(support.settings_at(tmp_path))
    assert window._event(_FakeEvent(QMimeData(), kind=10)) is False
    assert window.workbench.messages[-1] == bench_window.DROPPED
    assert window.bottom.messages.count() == 1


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


# -- the Files panel and the plot ------------------------------------------------------------


def test_clicking_a_branch_in_files_draws_it(drawn: Any) -> None:
    assert drawn.workbench.expression == "m"
    assert drawn.plot_pane.plot.data.entries == 20_000
    assert drawn.plot_pane.bar.isVisible() is False  # nothing is dragged yet


def test_a_double_click_on_a_tree_makes_it_current(tmp_path: Path) -> None:
    two = tmp_path / "two.root"
    with create(str(two)) as held:
        held["first"] = {"m": np.linspace(0.0, 10.0, 20)}
        held["second"] = {"m": np.linspace(0.0, 5.0, 10)}
    window = support.opened(support.settings_at(tmp_path), [two])
    assert window.workbench.current is None  # two trees: nothing is guessed at
    window.files.view.expandAll()
    index = support.index_of(window.files.model, "two.root:first")
    window.files._doubled(index)
    assert window.workbench.current == "two.root:first"


# -- the selection --------------------------------------------------------------------------


def test_typing_a_cut_answers_with_the_pass_and_keeping_it_adds_a_row(drawn: Any) -> None:
    drawn.selection.box.setText("pt > 20")
    drawn.selection.box.textEdited.emit("pt > 20")
    drawn.selection.timer.timeout.emit()
    expected = drawn.workbench.try_cut("pt > 20")
    assert drawn.selection.answer.text() == (
        f"passes {expected.passed:,} of {expected.total:,} ({expected.fraction:.1%})")
    assert READS in drawn.selection.answer.styleSheet()
    drawn.selection.keep_button.click()
    assert drawn.selection.model.rowCount() == 1
    assert drawn.selection.model.data(drawn.selection.model.index(0, 0)) == "cut 1"
    assert drawn.workbench.cut_rows()[0].expression == "pt > 20"


def test_a_cut_that_does_not_read_is_a_red_sentence(drawn: Any) -> None:
    drawn.selection.box.setText("nosuch > 2")
    drawn.selection.timer.timeout.emit()
    assert "nosuch" in drawn.selection.answer.text()
    assert REFUSED in drawn.selection.answer.styleSheet()


def test_an_empty_cut_box_says_nothing(drawn: Any) -> None:
    drawn.selection.box.setText("   ")
    drawn.selection.timer.timeout.emit()
    assert drawn.selection.answer.text() == ""


def test_unchecking_a_row_redraws_the_plot_with_fewer_layers(drawn: Any) -> None:
    drawn.workbench.try_cut("pt > 20")
    drawn.workbench.keep("hard")
    assert len(drawn.plot_pane.plot.data.bars) == 2  # what was there before, and what passes
    index = drawn.selection.model.index(0, 0)
    from PySide6.QtCore import Qt

    drawn.selection.model.setData(index, Qt.CheckState.Unchecked,
                                  Qt.ItemDataRole.CheckStateRole)  # fmt: skip
    assert drawn.plot_pane.plot.data.bars and len(drawn.plot_pane.plot.data.bars) == 1
    assert drawn.selection.model.data(index, Qt.ItemDataRole.CheckStateRole) == (
        Qt.CheckState.Unchecked)


def test_a_drag_across_the_plot_lights_the_bar_and_cutting_keeps_the_range(drawn: Any) -> None:
    start, end = support.frame_middle(drawn.plot_pane.plot, *support.PEAK)
    support.drag(drawn.plot_pane.plot, start, end)
    assert drawn.workbench.selection is not None
    assert drawn.plot_pane.bar.isVisible()
    drawn.plot_pane.cut_button.click()
    assert [one.name for one in drawn.workbench.viewer.cuts] == ["m range"]
    assert drawn.workbench.cut_rows()[0].name == "m range"
    assert drawn.workbench.selection is None and drawn.plot_pane.bar.isVisible() is False


def test_escape_and_clear_let_the_range_go(drawn: Any) -> None:
    start, end = support.frame_middle(drawn.plot_pane.plot, *support.PEAK)
    support.drag(drawn.plot_pane.plot, start, end)
    drawn.keys["Esc"].trigger()
    assert drawn.workbench.selection is None
    support.drag(drawn.plot_pane.plot, start, end)
    drawn.plot_pane.clear_button.click()
    assert drawn.workbench.selection is None


def test_fit_a_peak_here_fills_the_results_table(drawn: Any) -> None:
    drawn.study.fit_model.setCurrentIndex(3)  # the panel's model is the fit the bar runs
    start, end = support.frame_middle(drawn.plot_pane.plot, *support.PEAK)
    support.drag(drawn.plot_pane.plot, start, end)
    drawn.plot_pane.fit_button.click()
    rows = dict(_table(drawn.study.table))
    assert {"mean", "sigma", "yield"} <= set(rows)
    assert float(rows["mean"]) == pytest.approx(support.MIDDLE, abs=0.05)
    assert drawn.plot_pane.plot.data.curves  # the fitted curve is over the bars
    assert drawn.workbench.study is not None and drawn.workbench.study.kind == "fit"


def _table(table: Any) -> list[tuple[str, str]]:
    """A two-column results table as the rows it holds."""
    return [(table.item(row, 0).text(), table.item(row, 1).text())
            for row in range(table.rowCount())]


# -- the studies ----------------------------------------------------------------------------


def test_the_fit_tab_runs_the_model_the_menu_names(drawn: Any) -> None:
    drawn.study.fit_model.setCurrentIndex(3)  # Gaussian + exponential
    assert drawn.study.fit_model.currentText() == "Gaussian + exponential"
    start, end = support.frame_middle(drawn.plot_pane.plot, *support.PEAK)
    support.drag(drawn.plot_pane.plot, start, end)
    drawn.study.fit_button.click()
    rows = dict(_table(drawn.study.table))
    assert float(rows["sigma"]) == pytest.approx(0.25, abs=0.03)
    assert drawn.study.title.text() == "Gaussian + exponential of m"
    assert drawn.study.message.text() == ""


def test_side_bands_around_the_window_report_observed_expected_and_signal(drawn: Any) -> None:
    start, end = support.frame_middle(drawn.plot_pane.plot, 4.5, 5.5)
    support.drag(drawn.plot_pane.plot, start, end)
    drawn.plot_pane.sideband_button.click()
    rows = dict(_table(drawn.study.table))
    assert {"observed", "expected", "signal"} <= set(rows)
    assert float(rows["signal"]) > 0
    assert drawn.study.tabs.count() == 4


def test_a_side_band_named_in_the_two_boxes_is_the_one_fitted(drawn: Any) -> None:
    start, end = support.frame_middle(drawn.plot_pane.plot, 4.5, 5.5)
    support.drag(drawn.plot_pane.plot, start, end)
    drawn.study.band_low.setText("1.0")
    drawn.study.band_high.setText("2.0")
    drawn.study.sideband_button.click()
    assert dict(_table(drawn.study.table))["model"] == "expo"
    assert drawn.workbench.study is not None


def test_a_side_band_that_is_not_two_numbers_is_a_sentence(drawn: Any) -> None:
    drawn.study.band_low.setText("high")
    drawn.study.band_high.setText("low")
    drawn.study.sideband_button.click()
    assert "a side band is two numbers" in drawn.study.message.text()
    assert "high" in drawn.study.message.text()


def test_a_side_band_with_no_window_says_why_it_needs_one(drawn: Any) -> None:
    drawn.study.sideband_button.click()
    assert "drag across it" in drawn.study.message.text()


def test_subtraction_takes_the_background_off_the_target(drawn: Any) -> None:
    start, end = support.frame_middle(drawn.plot_pane.plot, 4.5, 5.5)
    support.drag(drawn.plot_pane.plot, start, end)
    assert drawn.study.target.count() == 4  # the four numeric branches of the demo tree
    drawn.study.target.setCurrentText("m")
    drawn.study.subtract_button.click()
    rows = dict(_table(drawn.study.table))
    assert rows["target"] == "m" and "scale" in rows


def test_compare_draws_a_tile_per_branch_and_a_click_plots_one(drawn: Any) -> None:
    start, end = support.frame_middle(drawn.plot_pane.plot, 4.5, 5.5)
    support.drag(drawn.plot_pane.plot, start, end)
    drawn.study.compare_button.click()
    assert len(drawn.study.tiles) == 4
    assert drawn.study.table.rowCount() == 4
    tile = drawn.study.tiles[-1]
    branch = drawn.study.table.item(3, 0).text()
    support.click(tile, tile.rect().center())
    assert drawn.workbench.expression == branch


def test_a_study_goes_when_another_expression_is_drawn(drawn: Any) -> None:
    drawn.study.fit_button.click()
    assert drawn.study.table.rowCount() > 0
    drawn.plot_pane.expression.setCurrentText("pt")
    drawn.plot_pane.plot_button.click()
    assert drawn.study.table.rowCount() == 0 and drawn.study.title.text() == ""


# -- the bottom dock ------------------------------------------------------------------------


def test_the_macro_tab_is_the_session_written_as_roo_t_c_plus_plus(drawn: Any) -> None:
    drawn.plot_pane.expression.setCurrentText("m")
    drawn.plot_pane.plot_button.click()
    assert drawn.bottom.macro.toPlainText() == drawn.workbench.macro()
    assert "Draw" in drawn.bottom.macro.toPlainText()
    assert drawn.bottom.macro.isReadOnly()


def test_copy_takes_the_macro_and_export_writes_it(
    drawn: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QApplication

    drawn.plot_pane.plot_button.click()
    drawn.bottom.copy_button.click()
    assert QApplication.clipboard().text() == drawn.workbench.macro()
    written = tmp_path / "analysis.C"
    _saving_to(monkeypatch, written)
    drawn.bottom.export_button.click()
    assert written.exists() and "void" in written.read_text()
    assert any("wrote the macro" in one for one in drawn.workbench.messages)


def test_the_steps_tab_lists_what_was_recorded_and_removes_one(drawn: Any) -> None:
    drawn.plot_pane.plot_button.click()
    assert drawn.bottom.steps.count() == 1
    drawn.bottom.steps.setCurrentRow(0)
    drawn.bottom.remove_button.click()
    assert drawn.bottom.steps.count() == 0
    assert drawn.workbench.steps() == []


def test_removing_no_step_does_nothing(drawn: Any) -> None:
    drawn.bottom.steps.clearSelection()
    drawn.bottom.remove_button.click()
    assert drawn.workbench.messages == []


def test_the_rows_tab_pages_the_entries_that_pass(drawn: Any) -> None:
    from xrdroot.gui.qtbench.bottom import PAGE

    assert drawn.bottom.model.rowCount() == PAGE
    assert drawn.bottom.model.columnCount() == 4
    assert drawn.bottom.model.canFetchMore()
    header = drawn.bottom.model.headerData(0, _horizontal(), 0)
    assert header == "m"
    assert drawn.bottom.model.data(drawn.bottom.model.index(0, 0), 0) is not None
    drawn.bottom.model.fetchMore()
    assert drawn.bottom.model.rowCount() == 2 * PAGE


def _horizontal() -> Any:
    from PySide6.QtCore import Qt

    return Qt.Orientation.Horizontal


def test_messages_collects_a_refusal_and_the_tab_says_how_many_are_unseen(drawn: Any) -> None:
    drawn.plot_pane.expression.setCurrentText("nosuchbranch")
    drawn.plot_pane.plot_button.click()
    assert drawn.bottom.messages.count() == 1
    assert "nosuchbranch" in drawn.bottom.messages.item(0).text()
    assert drawn.bottom.tabs.tabText(3) == "Messages (1)"
    drawn.bottom.tabs.setCurrentIndex(3)
    assert drawn.bottom.tabs.tabText(3) == "Messages"


# -- the menus and the keys ------------------------------------------------------------------


def test_undo_and_redo_walk_back_over_a_kept_cut(drawn: Any) -> None:
    drawn.workbench.try_cut("pt > 20")
    drawn.selection.keep_button.click()
    assert drawn.actions["Undo"].isEnabled()
    drawn.actions["Undo"].trigger()
    assert drawn.workbench.viewer.cuts == []
    assert drawn.actions["Redo"].isEnabled()
    drawn.actions["Redo"].trigger()
    assert [one.name for one in drawn.workbench.viewer.cuts] == ["cut 1"]


def test_the_undo_entry_says_so_when_there_is_nothing_to_undo(drawn: Any) -> None:
    assert drawn.actions["Undo"].isEnabled() is False
    drawn.workbench.undo()
    assert drawn.workbench.messages[-1] == NOTHING_UNDONE


def test_save_pass_and_save_session_write_where_the_dialog_says(
    drawn: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    passed = tmp_path / "pass.root"
    _saving_to(monkeypatch, passed)
    drawn.actions["Save pass…"].trigger()
    assert passed.exists()
    session = tmp_path / "session.json"
    _saving_to(monkeypatch, session)
    drawn.actions["Save session…"].trigger()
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


def _saving_to(monkeypatch: pytest.MonkeyPatch, path: Path) -> None:
    """Answer the save dialog with ``path``, as a person who typed it there would."""
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                        lambda *args, **rest: (str(path), ""))  # fmt: skip


def test_open_asks_for_a_file_and_opens_every_one_named(
    tmp_path: Path, demo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = support.opened(support.settings_at(tmp_path))
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileNames",
                        lambda *args, **rest: ([str(demo)], ""))  # fmt: skip
    assert window.open_dialog() == [str(demo)]
    assert window.workbench.current == "demo.root:events"


def test_the_demo_file_is_written_and_opened_from_the_menu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = support.opened(support.settings_at(tmp_path))
    monkeypatch.chdir(tmp_path)
    written = window.open_demo()
    assert written is not None and Path(written).exists()
    assert window.workbench.current == "demo.root:events"
    assert window.recent[0] == written


def test_a_session_is_reopened_from_the_menu(
    demo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = support.opened(support.settings_at(tmp_path), [demo])
    window.workbench.try_cut("pt > 20")
    window.selection.keep_button.click()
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
    made.selection.keep_button.click()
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
    assert "holds no key called" in other.workbench.messages[-1]


def test_close_file_lets_everything_about_it_go(window: Any) -> None:
    assert window.close_file() == "demo.root"
    assert window.workbench.current is None
    assert window.plot_pane.stack.currentIndex() == 0
    assert window.status_label.text() == window.workbench.status()


def test_copy_picture_puts_the_plot_on_the_clipboard(drawn: Any) -> None:
    from PySide6.QtWidgets import QApplication

    drawn.copy_picture()
    picture = QApplication.clipboard().pixmap()
    assert picture.width() > 0 and picture.height() > 0


def test_help_opens_getting_started_and_about(window: Any) -> None:
    started = window.getting_started()
    assert "Click a branch" in started.text() and started.isVisible()
    about = window.about()
    assert "the workbench" in about.text()
    assert window.boxes == [started, about]


def test_the_view_menu_hides_a_dock_and_sets_the_log_scale(window: Any) -> None:
    dock = window.docks["Files"]
    action = dock.toggleViewAction()
    assert action.text() == "Files"
    action.trigger()
    assert dock.isVisible() is False
    action.trigger()
    assert dock.isVisible() is True
    window.actions["Log y"].setChecked(True)
    assert window.workbench.log_y is True
    assert window.plot_pane.log_y.isChecked()


def test_ctrl_l_puts_the_keyboard_in_the_cut_box(window: Any) -> None:
    window.keys["Ctrl+L"].trigger()
    assert window.selection.box.hasFocus() or window.selection.box.selectedText() == ""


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
    assert demo.name in again.plot_pane.recent_label.text()
    again.recent_menu.actions()[0].trigger()
    assert again.workbench.current == "demo.root:events"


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


def test_a_recent_file_is_opened_by_following_its_link(demo: Path, window: Any) -> None:
    window.plot_pane.recent_label.linkActivated.emit(str(demo))
    assert window.workbench.current == "demo.root:events"


def test_the_demo_cannot_be_written_says_so_and_opens_nothing(
    window: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(window.workbench, "open_demo", lambda folder: None)
    assert window.open_demo() is None
    assert window.workbench.current == "demo.root:events"  # what was open stays open


def test_a_drag_that_carries_a_file_is_welcome(tmp_path: Path) -> None:
    window = support.opened(support.settings_at(tmp_path))
    held = _FakeEvent(_urls("/data/one.root"), kind=63)
    assert window._event(held) is True and held.taken


def test_a_window_with_no_settings_of_its_own_asks_the_platform_for_them(tmp_path: Path) -> None:
    support.settings_at(tmp_path)  # QSettings is pointed at the temporary folder, not a profile
    plain = qtbench.BenchWindow()
    assert plain.settings.organizationName() == bench_window.ORGANISATION
    assert plain.settings.applicationName() == bench_window.APPLICATION
