"""The window's header: which file and tree, the Draw box, and the four things a session presses.

The header is the note's first line: the file, the tree, the Draw box, and the four buttons at
the right. It is the one place an expression is *typed*, and the box is ``TTree::Draw``'s own
argument, completed from the tree's branches and ``TMath::``, so a reader who knows ROOT types what
they already type and a reader who does not is shown what is there.

Nothing here reads a file: every gesture is one workbench call, and :meth:`Header.refresh` puts
back what the workbench holds, which is what makes *Undo* visible in the box as well as in the
picture.
"""

from __future__ import annotations

import pathlib
from typing import Any

from ..bench.workbench import Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from .padpane import let_the_selection_go

__all__ = ["HEADER_HEIGHT", "Header"]

#: The height the note gives the header. A number rather than a hint, because the three columns
#: below it line up with the window's own edges and not with a control's idea of its size.
HEADER_HEIGHT = 48

#: What the Draw box says before anything is typed: the shape of the expression, and where to
#: read about it.
PLACEHOLDER = "a branch or an expression, as TTree::Draw takes it: mass · time:mass · sqrt(a*a+b*b)"

#: The tooltip of each control: what it does in plain words, and ROOT's own line for it where
#: there is one - the habit the shell keeps everywhere.
TOOLTIPS = {
    "draw": "draw what is typed here, the way TTree::Draw takes it (tree->Draw(\"mass\")); "
            "Return draws it (Ctrl+K or Ctrl+L puts the keyboard here)",
    "undo": "undo the last gesture, a cut, a range or a way of drawing (Ctrl+Z)",
    "redo": "redo the gesture just undone (Ctrl+Shift+Z)",
    "pass": "write the entries the kept cuts pass as a ROOT file of their own",
    "export": "write this session as a ROOT macro that replays every gesture (Ctrl+E)",
}

#: What the crumb says between the file and the tree, and what it says with no tree chosen.
ARROW, NO_TREE = "\u203a", "no tree open"


def _header_class() -> Any:
    """The header's ``QWidget``, built the first time a window is made."""
    _core, _gui, widgets = qt_modules()

    class Header(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The file, the tree, the Draw box and the four buttons, in 48 pixels."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.setObjectName("header")
            self.setFixedHeight(HEADER_HEIGHT)
            self.workbench = workbench
            #: What each button means, which is the window's business and not the header's: a
            #: gesture that writes a file is the window's, and this only says it was pressed.
            self.on_undo: list[Any] = []
            self.on_redo: list[Any] = []
            self.on_save_pass: list[Any] = []
            self.on_export: list[Any] = []
            self.file_name, self.tree_name = self._crumb(widgets)
            self.draw = self._draw_box(widgets)
            self.undo, self.redo = (self._button(widgets, "Undo", "undo"),
                                    self._button(widgets, "Redo", "redo"))  # fmt: skip
            self.save_pass = self._button(widgets, "Save pass…", "pass")
            self.export = self._button(widgets, "Export ROOT macro…", "export")
            self.export.setObjectName("primary")
            self._lay_out(widgets)
            self._connect()

        def _crumb(self, widgets: Any) -> tuple[Any, Any]:
            """The file, the arrow and the tree as three labels, so that the tree - the thing
            worked on - is the dark one and the file's own name is quiet before it."""
            self.file_name = widgets.QLabel()
            self.file_name.setObjectName("crumbdim")
            self.file_name.setToolTip("the ROOT file this session was opened on")
            self.arrow = widgets.QLabel(ARROW)
            self.arrow.setObjectName("crumbdim")
            self.tree_name = widgets.QLabel()
            self.tree_name.setObjectName("crumb")
            self.tree_name.setToolTip("the tree this window is working on")
            return self.file_name, self.tree_name

        def _draw_box(self, widgets: Any) -> Any:
            """The Draw box: a combo box so that what was typed once is one arrow key away, and
            completed from the tree's own branches."""
            _core, _gui, _widgets = self._parts()
            box = widgets.QComboBox()
            box.setObjectName("command")
            box.setEditable(True)
            box.setInsertPolicy(widgets.QComboBox.InsertPolicy.NoInsert)
            box.lineEdit().setPlaceholderText(PLACEHOLDER)
            box.setMinimumWidth(280)
            box.setAccessibleName("Draw")
            box.setToolTip(TOOLTIPS["draw"])
            self.completer = widgets.QCompleter(box)
            self.completer.setCaseSensitivity(_core.Qt.CaseSensitivity.CaseSensitive)
            self.completer.setCompletionMode(widgets.QCompleter.CompletionMode.PopupCompletion)
            box.setCompleter(self.completer)
            return box

        def _parts(self) -> Any:
            """Qt's three modules, which a widget's ``__init__`` reaches for like any other."""
            return qt_modules()

        def _button(self, widgets: Any, label: str, kind: str) -> Any:
            """One button of the four, named so that it can be found without its words."""
            made = widgets.QPushButton(label)
            made.setObjectName(f"header-{kind}")
            made.setAccessibleName(label.rstrip("…"))
            made.setToolTip(TOOLTIPS[kind])
            return made

        def _lay_out(self, widgets: Any) -> None:
            """The crumb, then Draw with its box as wide as the window allows, then the buttons."""
            across = widgets.QHBoxLayout(self)
            across.setContentsMargins(14, 0, 14, 0)
            across.setSpacing(8)
            across.addWidget(self.file_name)
            across.addWidget(self.arrow)
            across.addWidget(self.tree_name)
            across.addSpacing(16)
            label = widgets.QLabel("Draw")
            label.setObjectName("dim")
            label.setBuddy(self.draw)
            across.addWidget(label)
            across.addWidget(self.draw, 1)
            across.addSpacing(16)
            for button in (self.undo, self.redo, self.save_pass, self.export):
                across.addWidget(button)

        def _connect(self) -> None:
            """Every gesture the header has, wired to the one call it stands for."""
            self.draw.lineEdit().returnPressed.connect(self.pressed)
            self.draw.editTextChanged.connect(self._completed)
            self.undo.clicked.connect(lambda: self._told(self.on_undo))
            self.redo.clicked.connect(lambda: self._told(self.on_redo))
            self.save_pass.clicked.connect(lambda: self._told(self.on_save_pass))
            self.export.clicked.connect(lambda: self._told(self.on_export))

        def _told(self, listeners: list[Any]) -> None:
            """Hand one button's press to whoever asked to hear it."""
            for listener in listeners:
                listener()

        # -- what a gesture does -----------------------------------------------------------

        def pressed(self) -> bool:
            """*Return* in the Draw box: draw what it says, and record it as a step of the macro.

            An expression that drew nothing is not added to the box's own list: a refusal is a
            sentence in Messages, and a list of the expressions that failed is a list nobody
            wants to see again.
            """
            text = self.draw.currentText().strip()
            if not text:
                return False
            if text != self.workbench.expression:
                let_the_selection_go(self.workbench)
            with qtapp.busy():
                drawn = self.workbench.show(text, record=True)
            if not drawn.message:
                self._kept(text)
            return not drawn.message

        def _kept(self, text: str) -> None:
            """An expression that drew something joins the box's list, once."""
            wanted = str(text).strip()
            if wanted and self.draw.findText(wanted) < 0:
                self.draw.addItem(wanted)

        def _completed(self, text: str) -> None:
            """Feed the completer the branches and functions that start with what is typed."""
            self.completer.setModel(self._parts()[0].QStringListModel(
                list(self.workbench.completions(str(text)))))  # fmt: skip

        def focus_draw(self) -> None:
            """Ctrl+K or Ctrl+L: the keyboard goes to the box a reader comes back to."""
            _core, _gui, _widgets = self._parts()
            self.draw.setFocus(_core.Qt.FocusReason.ShortcutFocusReason)
            self.draw.lineEdit().selectAll()

        # -- what the workbench says changed ------------------------------------------------

        def refresh(self) -> None:
            """Say which file and tree, put the expression back in the box, and grey the buttons."""
            file_name, tree = self._place()
            self.file_name.setText(file_name)
            self.file_name.setVisible(bool(file_name))
            self.arrow.setVisible(bool(file_name))
            self.tree_name.setText(tree or NO_TREE)
            self._expression_shown()
            self.undo.setEnabled(self.workbench.can_undo)
            self.redo.setEnabled(self.workbench.can_redo)

        def _place(self) -> tuple[str, str]:
            """The open file's name and the current tree's, as the crumb writes them."""
            current = self.workbench.current
            if current is None:
                return "", ""
            file_key, _colon, tree = current.partition(":")
            named = next((one.name for one in self.workbench.explorer.roots()
                          if one.key == file_key), file_key)  # fmt: skip
            return pathlib.Path(named).name, tree

        def _expression_shown(self) -> None:
            """What the workbench has drawn, in the box - an undo shows the expression it went
            back to - without asking the workbench to draw it again."""
            held = self.workbench.expression
            if self.draw.currentText() == held:
                return
            self.draw.blockSignals(True)
            self.draw.setCurrentText(held)
            self.draw.blockSignals(False)

    return Header


_HEADER: list[Any] = []


def Header(workbench: Workbench) -> Any:
    """The header over one workbench, its class built on the first call."""
    if not _HEADER:
        _HEADER.append(_header_class())
    return _HEADER[0](workbench)
