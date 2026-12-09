"""The window's one look: Qt's Fusion style over the note's paper, and the style sheet beside it.

There is one theme (:mod:`xrdroot.gui.bench.theme`), and this module is the window's reading of
it: the same fifteen tokens become a ``QPalette`` and a style sheet, so that a coloured input and a
coloured bar cannot drift apart and a dark system theme cannot leak into a window drawn on paper.
Fusion is named rather than left to the platform because the same table has to come out the same
on macOS, on Linux and on a machine whose desktop is set dark: a style that draws its own controls
from the palette is the only way to promise that, and it is what the note asks for.

Nothing here is imported by a headless process: Qt is reached through
:func:`xrdroot.gui.window.qt_modules`, and only when a palette or the style sheet is asked for.
"""

from __future__ import annotations

from string import Template
from typing import Any

from ..bench.theme import PAPER
from ..window import qt_modules

__all__ = ["FUSION", "QSS", "ROLES", "apply", "palette", "stylesheet", "values"]

#: The style every control is drawn by. Naming it is the whole of "the same on every system".
FUSION = "Fusion"

#: Which of Qt's palette roles each token fills. A role the table does not name is left as Fusion
#: drew it, because a window is mostly controls and a palette with a role guessed at is a control
#: whose text vanishes.
ROLES = {
    "Window": "bg",
    "WindowText": "text",
    "Base": "card",
    "AlternateBase": "panel",
    "Text": "text",
    "Button": "card",
    "ButtonText": "text",
    "BrightText": "canvas",
    "Highlight": "accent",
    "HighlightedText": "card",
    "ToolTipBase": "card",
    "ToolTipText": "text",
    "PlaceholderText": "faint",
    "Link": "accent",
    "Mid": "line",
    "Dark": "line",
    "Shadow": "line",
    "Light": "card",
}

#: The style sheet, written once as a template over the same token names the table uses. Qt's own
#: rules for what a control looks like are kept where they are good - a scroll bar, a combo box's
#: arrow - and overridden only where paper asks for something else: a filled primary button, a
#: chosen card outlined in the accent, cards with a hairline border.
QSS = Template("""
QMainWindow, #bench, #centre { background: $bg; }
#header, #branches, #inspector, #footer, #drawer { background: $panel; }
#header { border-bottom: 1px solid $line; }
#footer { border-top: 1px solid $line; }
#branches { border-right: 1px solid $line; }
#inspector { border-left: 1px solid $line; }
#drawer { border-top: 1px solid $line; }
QLabel { color: $text; font-size: 13px; }
QLabel#crumb { font-size: 14px; font-weight: 600; }
QLabel#crumbdim, QLabel#dim { color: $mute; font-size: 12px; }
QLabel#section { font-size: 13px; font-weight: 700; }
QLabel#mono, QLabel#value, QLineEdit#command, QLabel#expression, QLabel#cuttext {
    font-family: "Menlo", "Consolas", "DejaVu Sans Mono", monospace; font-size: 12px; }
QLabel#good { color: $good; font-size: 12px; }
QLabel#bad { color: $fit; font-size: 12px; }
QLineEdit, QComboBox {
    background: $card; border: 1px solid $line; border-radius: 4px; padding: 4px 8px;
    color: $text; font-size: 13px; selection-background-color: $accent; }
QLineEdit:focus, QComboBox:focus { border: 1px solid $accent; }
QLineEdit#command { font-size: 13px; }
QPushButton, QToolButton {
    background: $card; border: 1px solid $line; border-radius: 4px; padding: 4px 10px;
    color: $text; font-size: 13px; }
QPushButton:hover, QToolButton:hover { border-color: $accent; }
QPushButton:disabled, QToolButton:disabled { color: $faint; }
QPushButton#primary { background: $accent; border: 1px solid $accent; color: $card;
    font-weight: 600; }
QPushButton#primary:hover { background: $data; border-color: $data; }
QPushButton#primary:pressed { background: $text; border-color: $text; }
QPushButton#link { background: transparent; border: none; color: $accent; padding: 2px 4px;
    text-align: left; }
QPushButton#link:hover { text-decoration: underline; }
QToolButton#chart { background: transparent; border: 1px solid transparent; border-radius: 4px;
    padding: 3px 2px 2px 2px; font-size: 11px; color: $mute; }
QToolButton#chart:hover { background: $card; border: 1px solid $line; }
QToolButton#chart:checked { background: $card; border: 1px solid $accent; color: $text; }
QToolButton#remove { background: transparent; border: none; color: $mute; padding: 0px 4px;
    font-size: 14px; }
QToolButton#remove:hover { color: $fit; }
#card { background: $card; border: 1px solid $line; border-radius: 4px; }
#regionline { background: $warning; border: 1px solid $region; border-radius: 4px; }
#tile { background: $card; border: 1px solid $line; border-radius: 4px; }
#tile:disabled { background: $panel; }
#comparison { background: $panel; border-top: 1px solid $line; }
#welcome { background: $panel; }
#sections { background: $panel; }
QListWidget, QListView, QTreeView, QTableWidget, QPlainTextEdit {
    background: $card; border: none; color: $text; outline: none; }
QListWidget::item { border-radius: 4px; margin: 0px 6px; }
QListWidget::item:hover { background: $panel; }
QListWidget::item:selected { background: $tint; color: $text; }
QTableWidget { border: 1px solid $line; font-family: "Menlo", "Consolas", monospace;
    font-size: 12px; }
QHeaderView::section { background: $panel; border: none; border-bottom: 1px solid $line;
    padding: 4px 6px; color: $mute; font-size: 11px; }
QTabWidget::pane { border: none; border-top: 1px solid $line; }
QTabBar::tab { background: transparent; border: none; padding: 5px 12px; color: $mute;
    font-size: 12px; }
QTabBar::tab:selected { color: $text; border-bottom: 2px solid $accent; }
QCheckBox { color: $text; font-size: 13px; spacing: 6px; }
QProgressBar { background: $line; border: none; border-radius: 2px; max-height: 4px; }
QProgressBar::chunk { background: $accent; border-radius: 2px; }
QScrollArea, #inner { border: none; background: transparent; }
QSplitter::handle { background: $line; }
QSplitter::handle:hover { background: $accent; }
QSplitter::handle:horizontal { width: 4px; }
QSplitter::handle:vertical { height: 4px; }
QMenuBar { background: $panel; border-bottom: 1px solid $line; color: $text; }
QMenuBar::item { padding: 4px 8px; background: transparent; }
QMenuBar::item:selected { background: $card; }
QMenu { background: $card; border: 1px solid $line; color: $text; }
QMenu::item:selected { background: $tint; color: $text; }
QStatusBar { background: $panel; }
""")


#: How much of the accent a chosen row is tinted with, and how much of the region colour a bar
#: that says "these entries are in the regions" is. A tint is written as ``rgba(`` because Qt's
#: style sheets read ``#AARRGGBB``, where the alpha comes first - which is not what the table's
#: six-digit colours mean.
TINTS = {"tint": ("accent", 0.12), "warning": ("region", 0.08)}


def values() -> dict[str, str]:
    """The table, plus the two tints the style sheet needs and the table has no row for.

    A tint belongs to the table's own colours and not to a colour of its own: the chosen row is
    the accent seen through a sheet of paper, so it is written as the accent with an alpha rather
    than as a sixteenth colour that has to be kept in step with it by hand.
    """
    held = dict(PAPER)
    for token, (source, alpha) in TINTS.items():
        red, green, blue = (int(PAPER[source][at:at + 2], 16) for at in (1, 3, 5))
        held[token] = f"rgba({red}, {green}, {blue}, {int(alpha * 100)}%)"
    return held


def stylesheet() -> str:
    """The window's style sheet, with the one theme's colours written into it."""
    return QSS.substitute(values())


def palette() -> Any:
    """The window's palette: Fusion's own, with every role the table names filled from it.

    Starting from Fusion's standard palette keeps the roles the note's table says nothing about -
    a tooltip's border, a disabled control's relief - behaving as the style expects, while the
    fifteen that decide what a reader sees are the design's and not the desktop's.
    """
    _core, gui, widgets = qt_modules()
    made = gui.QPalette(widgets.QStyleFactory.create(FUSION).standardPalette())
    for role, token in ROLES.items():
        made.setColor(getattr(gui.QPalette.ColorRole, role), gui.QColor(PAPER[token]))
    made.setColor(gui.QPalette.ColorGroup.Disabled, gui.QPalette.ColorRole.Text,
                  gui.QColor(PAPER["faint"]))
    made.setColor(gui.QPalette.ColorGroup.Disabled, gui.QPalette.ColorRole.ButtonText,
                  gui.QColor(PAPER["faint"]))
    return made


def apply(app: Any) -> None:
    """Put the window's look on ``app``: the style, the palette and the style sheet, in that order.

    The palette is handed to the application rather than to the window because Qt draws a
    control's text from the application's palette unless a style sheet says otherwise, and a
    window whose palette is set but whose controls still ask the application is a window that is
    half paper and half whatever the desktop is set to.
    """
    app.setStyle(FUSION)
    app.setPalette(palette())
    app.setStyleSheet(stylesheet())
