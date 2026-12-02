"""The bottom dock: the rows that pass, the ROOT macro, the steps recorded, and the messages.

Four tabs, and each one is a different answer to "what am I looking at". *Rows* is the data
behind the picture, a page at a time so that a million passing entries cost a thousand rows of
work rather than a million. *ROOT macro* is the session as a ``.C`` file, rewritten after every
recorded gesture: the reader watches ROOT being written and can copy it whenever it says
something worth keeping. *Steps* is what has been recorded, each one removable so that a gesture
tried and regretted leaves the macro alone. *Messages* is every refusal and every file written.

The macro is highlighted rather than parsed: colours on the four things a macro is made of -
keywords, strings, comments and numbers - are enough to read C++ by, and a small
``QSyntaxHighlighter`` is a fraction of the size of a lexer nobody needs.
"""

from __future__ import annotations

import re
from typing import Any, ClassVar

from ..bench.workbench import RowsPage, Workbench
from ..browser import qt as qtapp
from ..window import qt_modules

__all__ = ["BottomDock", "MacroHighlighter", "RowsModel", "PAGE"]

#: How many rows one page of the table holds: a screenful and a half, so that scrolling asks for
#: the next page before the reader reaches the end of this one.
PAGE = 100

#: The tab titles, in the order the window shows them.
TABS = ("Rows", "ROOT macro", "Steps", "Messages")

#: What a message's tab says while there are messages nobody has looked at.
UNSEEN = "{name} ({count})"

#: The match filter the macro's colours are found with: ``//`` to the end of a line, a string
#: with its escapes, a number, or one of the words a ROOT macro is written in.
_RULES = re.compile(
    r'(?P<comment>//[^\n]*)'
    r'|(?P<string>"(?:[^"\\]|\\.)*")'
    r'|\b(?P<number>[0-9]+(?:\.[0-9]*)?(?:[eE][-+]?[0-9]+)?)\b'
    r'|\b(?P<keyword>void|double|float|int|bool|const|char|unsigned|if|else|for|while|return'
    r'|new|delete|true|false|include|class|struct|auto|static|TFile|TTree|TCanvas|TH1|TH2'
    r'|TF1|TLegend|TString|std|ROOT)\b'
)

#: The colour each of those is written in: a comment in green, a string in the red of a warning,
#: a word in bold blue, a number in the window's own ink and nothing at all.
COMMENT_INK, STRING_INK, KEYWORD_INK, NUMBER_INK = "#2f7d32", "#a4362b", "#1f4fa8", "#7a3ea8"


def _highlighter_class() -> Any:
    """The macro tab's highlighter, built the first time a dock is made."""
    _core, gui, _widgets = qt_modules()

    class MacroHighlighter(gui.QSyntaxHighlighter):  # type: ignore[misc, name-defined]
        """Colours the four things a macro is made of, in one pass over each line."""

        def __init__(self, document: Any) -> None:
            super().__init__(document)
            self._formats = self._made()

        def _made(self) -> dict[str, Any]:
            """One format per kind of match, kept, because a highlighter is asked per line."""
            colours = {"comment": COMMENT_INK, "string": STRING_INK,
                       "keyword": KEYWORD_INK, "number": NUMBER_INK}  # fmt: skip

            made = {}
            for kind, colour in colours.items():
                held = gui.QTextCharFormat()
                held.setForeground(gui.QColor(colour))
                if kind == "keyword":
                    held.setFontWeight(gui.QFont.Weight.Bold)
                made[kind] = held
            return made

        def highlightBlock(self, text: str) -> None:
            """Colour every match on one line: the last thing written over what is under it."""
            for found in _RULES.finditer(str(text)):
                self.setFormat(found.start(), found.end() - found.start(),
                               self._formats[str(found.lastgroup)])

    return MacroHighlighter


def _rows_class() -> Any:
    """The lazy table over the entries that pass, built the first time a dock is made."""
    core, _gui, _widgets = qt_modules()

    class RowsModel(core.QAbstractTableModel):  # type: ignore[misc, name-defined]
        """The passing entries a page at a time: Qt asks for the next page when it is scrolled to.

        A page is one draw of the tree, so the table never holds more than the pages that have
        been scrolled through - which is what makes a million passing entries a scroll rather
        than a wait.
        """

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self._workbench = workbench
            self._columns: list[str] = []
            self._rows: list[list[str]] = []
            self._total = 0

        def reload(self) -> None:
            """Read the first page again, which is what a new selection or a new tree means."""
            self.beginResetModel()
            page = self._workbench.rows(0, PAGE)
            self._columns, self._rows, self._total = list(page.columns), [
                list(one) for one in page.rows], page.passing  # fmt: skip
            self.endResetModel()

        def rowCount(self, parent: Any = None) -> int:
            """How many rows have been read so far, which is not how many there are."""
            holder = parent if parent is not None else core.QModelIndex()
            return 0 if holder.isValid() else len(self._rows)

        def columnCount(self, parent: Any = None) -> int:
            """One column per branch of the tree."""
            return len(self._columns)

        def data(self, index: Any, role: int = 0) -> Any:
            """One cell of one entry, as the workbench spells a value."""
            if role != core.Qt.ItemDataRole.DisplayRole or not index.isValid():
                return None
            row = int(index.row())
            column = int(index.column())
            if row >= len(self._rows) or column >= len(self._columns):
                return None
            return self._rows[row][column]

        def headerData(self, section: int, orientation: Any, role: int = 0) -> Any:
            """The branches across, and the number of the passing entry down."""
            if role != core.Qt.ItemDataRole.DisplayRole:
                return None
            if orientation == core.Qt.Orientation.Horizontal:
                return self._columns[int(section)] if int(section) < len(self._columns) else None
            return str(int(section) + 1)

        def canFetchMore(self, parent: Any = None) -> bool:
            """Whether there are passing entries past the ones already read."""
            holder = parent if parent is not None else core.QModelIndex()
            return not holder.isValid() and len(self._rows) < self._total

        def fetchMore(self, parent: Any = None) -> None:
            """Read the next page of the entries that pass."""
            holder = parent if parent is not None else core.QModelIndex()
            if holder.isValid():
                return
            page = self._read(len(self._rows))
            if not page.rows:
                return
            self.beginInsertRows(core.QModelIndex(), len(self._rows),
                                 len(self._rows) + len(page.rows) - 1)  # fmt: skip
            self._rows.extend([list(one) for one in page.rows])
            self.endInsertRows()

        def _read(self, start: int) -> RowsPage:
            """One page, with the watch cursor over it: reading entries is work, not drawing."""
            with qtapp.busy():
                return self._workbench.rows(start, PAGE)

    return RowsModel


def _dock_class() -> Any:
    """The dock's ``QWidget``, built the first time a window is made."""
    core, _gui, widgets = qt_modules()

    class BottomDock(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The four tabs under the plot: rows, the macro, the steps and the messages."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.workbench = workbench
            self._core = core
            self._seen = 0
            self.model = RowsModel(workbench)
            self.tabs = widgets.QTabWidget()
            self.rows = self._rows_tab(widgets)
            self.tabs.addTab(self.rows, TABS[0])
            self.tabs.addTab(self._macro_tab(widgets), TABS[1])
            self.tabs.addTab(self._steps_tab(widgets), TABS[2])
            self.tabs.addTab(self._messages_tab(widgets), TABS[3])
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(0, 0, 0, 0)
            down.addWidget(self.tabs)
            self.tabs.currentChanged.connect(self._front)

        def _rows_tab(self, widgets: Any) -> Any:
            """The entries that pass, a table that reads its next page when it is scrolled to."""
            page = widgets.QTableView()
            page.setModel(self.model)
            page.setAlternatingRowColors(True)
            page.setEditTriggers(widgets.QAbstractItemView.EditTrigger.NoEditTriggers)
            page.horizontalHeader().setStretchLastSection(True)
            return page

        def _macro_tab(self, widgets: Any) -> Any:
            """The session as ROOT C++, read-only, with *Copy* and *Export…* beside it."""
            page = widgets.QWidget()
            down = widgets.QVBoxLayout(page)
            across = widgets.QHBoxLayout()
            self.macro = widgets.QPlainTextEdit()
            self.macro.setReadOnly(True)
            self.macro.setLineWrapMode(widgets.QPlainTextEdit.LineWrapMode.NoWrap)
            self.macro.setFont(self._fixed(widgets))
            self.highlighter = MacroHighlighter(self.macro.document())
            self.copy_button = widgets.QPushButton("Copy")
            self.export_button = widgets.QPushButton("Export…")
            across.addWidget(self.copy_button)
            across.addWidget(self.export_button)
            across.addStretch(1)
            down.addLayout(across)
            down.addWidget(self.macro, 1)
            self.copy_button.clicked.connect(self._copied)
            self.export_button.clicked.connect(self._exporting)
            return page

        def _fixed(self, widgets: Any) -> Any:
            """The monospaced font a macro is read in, asked of the system rather than named."""
            gui = qt_modules()[1]
            font = gui.QFontDatabase.systemFont(gui.QFontDatabase.SystemFont.FixedFont)
            font.setStyleHint(gui.QFont.StyleHint.Monospace)
            return font

        def _steps_tab(self, widgets: Any) -> Any:
            """What has been recorded, and a button that forgets the one in front."""
            page = widgets.QWidget()
            down = widgets.QVBoxLayout(page)
            self.steps = widgets.QListWidget()
            self.remove_button = widgets.QPushButton("Remove")
            down.addWidget(self.steps, 1)
            down.addWidget(self.remove_button)
            self.remove_button.clicked.connect(self._step_removed)
            return page

        def _messages_tab(self, widgets: Any) -> Any:
            """Every refusal and every file written, newest last, as the dock's own list."""
            page = widgets.QWidget()
            down = widgets.QVBoxLayout(page)
            self.messages = widgets.QListWidget()
            down.addWidget(self.messages, 1)
            return page

        # -- what a gesture does ----------------------------------------------------------

        def _copied(self) -> None:
            """*Copy*: the macro goes to the clipboard, whole, as the only thing on it."""
            qt_modules()[2].QApplication.clipboard().setText(self.macro.toPlainText())

        def _exporting(self) -> None:
            """*Export…*: write the macro where the reader says, and Messages says where."""
            chosen, _taken = qt_modules()[2].QFileDialog.getSaveFileName(
                self, "Export the ROOT macro", "analysis.C", "ROOT macro (*.C *.cxx)")
            if chosen:
                self.workbench.export_macro(chosen)

        def _step_removed(self) -> None:
            """*Remove*: the step in front is forgotten, and the macro no longer replays it."""
            row = int(self.steps.currentRow())
            if row >= 0:
                self.workbench.remove_step(row)

        def _front(self, index: int) -> None:
            """The Messages tab was brought to the front: the messages have been seen."""
            if int(index) == TABS.index("Messages"):
                self._seen = len(self.workbench.messages)
                self._badged()

        # -- what the workbench says changed ------------------------------------------------

        def refresh(self, topic: str) -> None:
            """Redraw the one tab the topic names, since the dock's four read four things.

            A topic with no tab of its own is not this dock's to draw - the plot changing says
            nothing about the macro - so it is passed over rather than counted as a mistake.
            """
            redraw = self._REDREW.get(str(topic))
            if redraw is not None:
                redraw(self)

        def reload_rows(self) -> None:
            """The entries that pass, from the first page: a new tree or a new selection."""
            self.model.reload()
            self.rows.scrollToTop()

        def reload_macro(self) -> None:
            """The macro as the session now stands, which is after every recorded gesture."""
            text = self.workbench.macro()
            if text != self.macro.toPlainText():
                self.macro.setPlainText(text)

        def reload_steps(self) -> None:
            """What has been recorded, in the order it was recorded."""
            self.steps.clear()
            self.steps.addItems(self.workbench.steps())

        def reload_messages(self) -> None:
            """Every message, newest last, and a count in the tab title while any is unseen."""
            self.messages.clear()
            self.messages.addItems(list(self.workbench.messages))
            self._badged()

        def _badged(self) -> None:
            """The Messages tab's title: its own name, and how many messages are unread."""
            unseen = max(len(self.workbench.messages) - self._seen, 0)
            self.tabs.setTabText(TABS.index("Messages"),
                                 UNSEEN.format(name=TABS[3], count=unseen) if unseen
                                 else TABS[3])  # fmt: skip

        #: Which one of the four the dock redraws, by the topic the workbench named.
        _REDREW: ClassVar[dict[str, Any]] = {
            "rows": reload_rows, "macro": reload_macro, "steps": reload_steps,
            "messages": reload_messages,
        }  # fmt: skip

    return BottomDock


_HIGHLIGHTER: list[Any] = []
_MODEL: list[Any] = []
_DOCK: list[Any] = []


def MacroHighlighter(document: Any) -> Any:
    """The macro tab's highlighter, its class built on the first call."""
    if not _HIGHLIGHTER:
        _HIGHLIGHTER.append(_highlighter_class())
    return _HIGHLIGHTER[0](document)


def RowsModel(workbench: Workbench) -> Any:
    """The lazy table over the entries that pass, its class built on the first call."""
    if not _MODEL:
        _MODEL.append(_rows_class())
    return _MODEL[0](workbench)


def BottomDock(workbench: Workbench) -> Any:
    """The bottom dock over one workbench, its class built on the first call."""
    if not _DOCK:
        _DOCK.append(_dock_class())
    return _DOCK[0](workbench)
