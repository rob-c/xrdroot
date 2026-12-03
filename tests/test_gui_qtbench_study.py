"""The study panel: the four studies the first window offered, kept under the cut cards.

The panel stays as it was until the region line and the function explorer replace it, and what it
promised stays promised: a side band named in the two boxes is the one fitted, two boxes that do
not hold numbers are a sentence and not a traceback, a subtraction names its target, and a
comparison is a tile per branch that one click makes the plot.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import qtbenchsupport as support
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.study import StudyDock


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no panel left open for the next test."""
    qt.application()
    yield
    support.close_windows()


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return support.demo_file(tmp_path_factory.mktemp("demo"))


@pytest.fixture()
def workbench(demo: Path) -> Any:
    """A workbench over the demo file, its tree current and its mass branch drawn."""
    held = Workbench()
    held.open(demo)
    held.activate("demo.root:events/m")
    yield held
    support.shut(held)


@pytest.fixture()
def study(workbench: Workbench) -> Any:
    """The panel over that workbench, shown so that a click reaches its buttons."""
    panel = StudyDock(workbench)
    panel.resize(372, 600)
    panel.show()
    support.pump()
    return panel


def _table(table: Any) -> dict[str, str]:
    """A two-column results table as the rows it holds."""
    return {table.item(row, 0).text(): table.item(row, 1).text()
            for row in range(table.rowCount())}


def test_a_side_band_named_in_the_two_boxes_is_the_one_fitted(
        study: Any, workbench: Workbench) -> None:
    workbench.select(4.5, 5.5)
    study.band_low.setText("1.0")
    study.band_high.setText("2.0")
    study.sideband_button.click()
    assert _table(study.table)["model"] == "expo"
    assert workbench.study is not None


def test_a_side_band_with_one_box_empty_is_everything_outside_the_window(
        study: Any, workbench: Workbench) -> None:
    workbench.select(4.5, 5.5)
    study.band_low.setText("1.0")
    study.sideband_button.click()
    assert study.message.text() == ""
    assert _table(study.table)["model"] == "expo"


def test_a_side_band_that_is_not_two_numbers_is_a_sentence(study: Any) -> None:
    study.band_low.setText("high")
    study.band_high.setText("low")
    study.sideband_button.click()
    assert "a side band is two numbers" in study.message.text()
    assert "high" in study.message.text()


def test_a_side_band_with_no_window_says_why_it_needs_one(study: Any) -> None:
    study.sideband_button.click()
    assert "drag across it" in study.message.text()


def test_subtraction_takes_the_background_off_the_target(
        study: Any, workbench: Workbench) -> None:
    workbench.select(4.5, 5.5)
    study.refresh()  # what the window does when the workbench says the plot changed
    assert study.target.count() == 4  # the four numeric branches of the demo tree
    study.target.setCurrentText("m")
    study.subtract_button.click()
    rows = _table(study.table)
    assert rows["target"] == "m" and "scale" in rows


def test_compare_draws_a_tile_per_branch_and_a_click_plots_one(
        study: Any, workbench: Workbench) -> None:
    workbench.select(4.5, 5.5)
    study.compare_button.click()
    support.pump()
    assert len(study.tiles) == 4
    assert study.table.rowCount() == 4
    tile = study.tiles[-1]
    branch = study.table.item(3, 0).text()
    support.click(tile, tile.rect().center())
    assert workbench.expression == branch


def test_a_second_comparison_takes_the_first_one_s_tiles_away(
        study: Any, workbench: Workbench) -> None:
    workbench.select(4.5, 5.5)
    study.compare_button.click()
    first = list(study.tiles)
    study.compare_button.click()
    assert len(study.tiles) == 4
    assert all(tile not in study.tiles for tile in first)
