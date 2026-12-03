"""The window's one look: Fusion, the paper palette, and a style sheet from the same table.

What is checked is the promise the note makes: the window is drawn from one table, whatever the
system's own theme says, and every colour a reader sees comes from that table rather than from
the desktop's idea of a window.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

import qtbenchsupport as support  # noqa: F401  (an offscreen Qt, and no window left open)
from xrdroot.gui.bench.theme import PAPER
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import style


@pytest.fixture(autouse=True)
def _application() -> Any:
    """One application for the process, put back to its own look after each test."""
    app = qt.application()
    held = (app.style().name(), app.palette())
    yield app
    app.setStyle(held[0])
    app.setPalette(held[1])


def _hexes(text: str) -> set[str]:
    """Every ``#RRGGBB`` a piece of style sheet names."""
    return {one.lower() for one in re.findall(r"#[0-9A-Fa-f]{6}", text)}


def test_the_style_sheet_names_only_the_colours_of_the_one_table() -> None:
    named = _hexes(style.stylesheet())
    assert named <= {one.lower() for one in PAPER.values()}
    assert PAPER["accent"].lower() in named and PAPER["card"].lower() in named


def test_every_colour_of_the_table_reaches_the_style_sheet() -> None:
    named = _hexes(style.stylesheet())
    missing = {token for token, value in PAPER.items() if value.lower() not in named}
    assert missing <= {"canvas", "ink", "data", "fill", "fit", "region", "good"}


def test_a_tint_is_written_as_an_rgba_of_the_colour_it_is_a_tint_of() -> None:
    held = style.values()
    assert held["tint"].startswith("rgba(31, 79, 163,")  # the accent, seen through paper
    assert held["warning"].startswith("rgba(184, 110, 0,")
    assert held["bg"] == PAPER["bg"]


def test_the_palette_fills_every_role_the_table_names() -> None:
    _core, gui, _widgets = qt_modules()
    made = style.palette()
    for role, token in style.ROLES.items():
        assert made.color(getattr(gui.QPalette.ColorRole, role)).name() == PAPER[token].lower()


def test_a_disabled_control_s_s_text_is_the_faint_of_the_table() -> None:
    _core, gui, _widgets = qt_modules()
    made = style.palette()
    assert made.color(gui.QPalette.ColorGroup.Disabled, gui.QPalette.ColorRole.Text).name() == (
        PAPER["faint"].lower())


class _Recorder:
    """An application that only remembers what it was told: what ``apply`` asks of it, in order."""

    def __init__(self) -> None:
        self.told: list[Any] = []

    def setStyle(self, name: str) -> None:
        self.told.append(("style", name))

    def setPalette(self, made: Any) -> None:
        self.told.append(("palette", made))

    def setStyleSheet(self, sheet: str) -> None:
        self.told.append(("sheet", sheet))


def test_applying_the_style_sets_fusion_then_the_palette_then_the_sheet() -> None:
    made = _Recorder()
    style.apply(made)
    assert [kind for kind, _ in made.told] == ["style", "palette", "sheet"]
    assert made.told[0][1] == "Fusion" and made.told[2][1] == style.stylesheet()


def test_applying_the_style_draws_the_window_on_paper() -> None:
    app = qt.application()
    style.apply(app)
    _core, gui, _widgets = qt_modules()
    assert app.palette().color(gui.QPalette.ColorRole.Window).name() == PAPER["bg"].lower()
    assert app.styleSheet() == style.stylesheet()


def test_a_dark_system_palette_does_not_leak_into_the_window() -> None:
    app = qt.application()
    _core, gui, _widgets = qt_modules()
    dark = gui.QPalette()
    for role in (gui.QPalette.ColorRole.Window, gui.QPalette.ColorRole.Base,
                 gui.QPalette.ColorRole.Text):  # fmt: skip
        dark.setColor(role, gui.QColor("#101010"))
    app.setPalette(dark)
    style.apply(app)
    assert app.palette().color(gui.QPalette.ColorRole.Window).name() == PAPER["bg"].lower()
    assert app.palette().color(gui.QPalette.ColorRole.Base).name() == PAPER["card"].lower()
    assert app.palette().color(gui.QPalette.ColorRole.Text).name() == PAPER["text"].lower()


def qt_modules() -> Any:
    """Qt's three modules, as a test reaches for them."""
    from xrdroot.gui.window import qt_modules as reached

    return reached()
