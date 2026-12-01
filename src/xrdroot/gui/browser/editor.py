"""``EditorTab``: ROOT's ``TGTextEditor`` as a browser tab - a macro to write, save and run.

The editor has the toolbar and the status line ROOT's has: new, open, save,
save as, cut, copy, paste, find, and execute; the file's name on the left of
the status line and the cursor's line and column on the right. Running is the
caller's business: the tab hands the text and the file's name to whoever
listens, which in the browser is the interpreter.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..window import qt_modules
from .qt import standard_icon

__all__ = ["EditorTab"]

#: The file name the status line shows before the text has one.
UNTITLED = "Untitled"


class EditorTab:
    """A text to edit, the file it came from, and the tools ``TGTextEditor`` offers."""

    def __init__(self, name: str = "Editor 1") -> None:
        _core, gui, widgets = qt_modules()
        self.name = str(name)
        self.widget = widgets.QWidget()
        column = widgets.QVBoxLayout(self.widget)
        column.setContentsMargins(0, 0, 0, 0)
        self.toolbar = widgets.QToolBar()
        column.addWidget(self.toolbar)
        self.text = widgets.QPlainTextEdit()
        self.text.setFont(gui.QFontDatabase.systemFont(gui.QFontDatabase.SystemFont.FixedFont))
        column.addWidget(self.text, 1)
        status = widgets.QHBoxLayout()
        self.file_label = widgets.QLabel(UNTITLED)
        self.position_label = widgets.QLabel("Ln 0, Ch 0")
        status.addWidget(self.file_label, 1)
        status.addWidget(self.position_label)
        column.addLayout(status)
        self.filename = ""
        #: Called with the text and the file's name when Execute is pressed.
        self.on_execute: list[Callable[[str, str], None]] = []
        #: Asked for a path to open or save to; returns ``""`` when the person cancelled.
        self.ask_open: Callable[[], str] = lambda: ""
        self.ask_save: Callable[[], str] = lambda: ""
        self.actions = self._tools()
        self.text.cursorPositionChanged.connect(self._moved)

    def _tools(self) -> dict[str, Any]:
        """The toolbar's actions by name, each also an entry of the tab's menus."""
        made: dict[str, Any] = {}
        for name, picture, slot in (
            ("New", "SP_FileIcon", self.New), ("Open", "SP_DialogOpenButton", self.Open),
            ("Save", "SP_DialogSaveButton", self.Save), ("Save As", "SP_DriveFDIcon", self.SaveAs),
            ("", "", None),
            ("Cut", "", self.text.cut), ("Copy", "", self.text.copy),
            ("Paste", "", self.text.paste), ("", "", None),
            ("Execute Macro", "SP_MediaPlay", self.Execute),
        ):  # fmt: skip
            if slot is None:
                self.toolbar.addSeparator()
                continue
            action = self.toolbar.addAction(standard_icon(picture) if picture else _no_icon(), name)
            action.triggered.connect(_quiet(slot))
            made[name] = action
        made["Select All"] = _quiet(self.text.selectAll)
        return made

    def _moved(self) -> None:
        cursor = self.text.textCursor()
        self.position_label.setText(f"Ln {cursor.blockNumber()}, Ch {cursor.positionInBlock()}")

    # -- what TGTextEditor answers ---------------------------------------------------------

    def GetText(self) -> str:
        return str(self.text.toPlainText())

    def SetText(self, text: Any) -> None:
        self.text.setPlainText(str(text))

    def New(self) -> None:
        """A blank text with no file behind it."""
        self.SetText("")
        self._named("")

    def LoadFile(self, path: Any) -> bool:
        """``LoadFile``: the file's text, and its name in the status line."""
        source = Path(str(path))
        if not source.is_file():
            return False
        self.SetText(source.read_text(encoding="utf-8", errors="replace"))
        self._named(str(source))
        return True

    def SaveFile(self, path: Any) -> bool:
        """``SaveFile``: the text written to ``path``, which becomes the text's file."""
        target = Path(str(path))
        target.write_text(self.GetText(), encoding="utf-8")
        self._named(str(target))
        return True

    def Open(self) -> None:
        chosen = self.ask_open()
        if chosen:
            self.LoadFile(chosen)

    def Save(self) -> None:
        """Save to the text's file, or ask where when it has none yet."""
        if self.filename:
            self.SaveFile(self.filename)
        else:
            self.SaveAs()

    def SaveAs(self) -> None:
        chosen = self.ask_save()
        if chosen:
            self.SaveFile(chosen)

    def Execute(self) -> None:
        """Hand the text to whoever runs it, as the toolbar's green arrow does."""
        for listener in list(self.on_execute):
            listener(self.GetText(), self.filename)

    def _named(self, filename: str) -> None:
        self.filename = filename
        self.file_label.setText(filename or UNTITLED)


def _quiet(slot: Callable[[], Any]) -> Callable[..., None]:
    """A Qt slot that drops the ``checked`` argument a triggered action passes."""

    def called(*_given: Any) -> None:
        slot()

    return called


def _no_icon() -> Any:
    return qt_modules()[1].QIcon()
