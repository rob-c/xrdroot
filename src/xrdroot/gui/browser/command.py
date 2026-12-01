"""``CommandTab``: ROOT's ``TGCommandPlugin`` - a line typed, run, and what it printed shown.

The bottom tab of ROOT's browser is a prompt in a window: a box to type a line
into, labelled *Command (local):*, a history of the lines typed in its drop-down,
Up and Down to step through it, and the output beneath, each line after the
prompt that ran it. Running the line is the caller's business; the tab hands it
over and shows what comes back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..window import qt_modules
from .qt import event_filter

__all__ = ["CommandTab"]

#: The prompt a line is echoed after, as ``TGCommandPlugin`` writes it without ``TRint``.
PROMPT = "root []"


class CommandTab:
    """A line to run, the lines run before, and what they printed."""

    def __init__(self) -> None:
        core, gui, widgets = qt_modules()
        self._core = core
        self.widget = widgets.QWidget()
        column = widgets.QVBoxLayout(self.widget)
        column.setContentsMargins(3, 3, 3, 3)
        row = widgets.QHBoxLayout()
        self.label = widgets.QLabel("Command (local):")
        self.combo = widgets.QComboBox()
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(widgets.QComboBox.InsertPolicy.NoInsert)
        row.addWidget(self.label)
        row.addWidget(self.combo, 1)
        column.addLayout(row)
        self.output = widgets.QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setFont(gui.QFontDatabase.systemFont(gui.QFontDatabase.SystemFont.FixedFont))
        column.addWidget(self.output, 1)
        #: Runs one line and returns what it printed.
        self.run: Callable[[str], str] = lambda line: ""
        self._back = 0
        self.combo.lineEdit().returnPressed.connect(self.HandleCommand)
        self._filter = event_filter(self.combo.lineEdit(), self._key)

    def history(self) -> list[str]:
        """The lines run, oldest first."""
        return [str(self.combo.itemText(at)) for at in range(self.combo.count())]

    def HandleCommand(self) -> None:
        """``HandleCommand``: run the line typed, echo it after the prompt, show its output."""
        line = str(self.combo.currentText()).strip()
        if not line:
            return
        printed = self.run(line)
        self.output.appendPlainText(f"{PROMPT}{line}")
        if printed:
            self.output.appendPlainText(printed.rstrip("\n"))
        self.combo.addItem(line)
        self._back = 0
        self.combo.setCurrentIndex(-1)
        self.combo.setEditText("")
        bar = self.output.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _key(self, event: Any) -> bool:
        """Up and Down step back and forth through the lines run, as ``HandleArrows`` does."""
        if event.type() != self._core.QEvent.Type.KeyPress:
            return False
        keys = self._core.Qt.Key
        step = {keys.Key_Up: 1, keys.Key_Down: -1}.get(event.key(), 0)
        if not step:
            return False
        self.HandleArrows(step)
        return True

    def HandleArrows(self, step: int) -> None:
        """One line further back in the history (``step`` 1) or forward (``-1``)."""
        count = self.combo.count()
        self._back = max(0, min(count, self._back + step))
        text = str(self.combo.itemText(count - self._back)) if self._back else ""
        self.combo.setEditText(text)
