"""The Selection dock: a cut typed and answered as it is typed, and the cuts that are kept.

This is the panel that makes the selection *live*. A cut is tried as it is typed - debounced, so
that a half-typed expression is not counted at every keystroke - and the answer is either the
number of entries that pass with the share they are of the tree, or the formula's own refusal in
red. Nothing is kept until *Keep* is pressed, because a cut that was merely looked at is not a
step of the analysis and has no place in the macro.

The kept cuts are a list with a switch each: their name, their expression, and a bar of the
fraction of the previous step each one kept - the cut flow, drawn in place so that switching a
cut off and watching every bar below it change is one click. Dragging a row moves the cut in the
flow, and the context menu edits, renames, removes, and shows what all the *other* cuts keep.
"""

from __future__ import annotations

from typing import Any

from ..bench.workbench import CutRow, Workbench
from ..browser import qt as qtapp
from ..window import qt_modules

__all__ = ["CutBarDelegate", "CutListModel", "DEBOUNCE", "SelectionDock"]

#: How long the cut box waits after a keystroke before counting: long enough that a typed word
#: is one count, short enough that the panel answers while the reader is still watching it.
DEBOUNCE = 300

#: The colour an answer that reads is written in, and the one a refusal is: green says the
#: formula counts, red says it does not, and neither needs a word of explanation beside it.
READS, REFUSED = "#2f9e44", "#c0392e"

#: The width the bar of a cut's kept fraction is given, and the padding either side of it.
BAR_WIDTH, BAR_PADDING = 60, 6

#: The roles the model answers with that Qt has no name for: the cut's expression, and the share
#: of what reached it that it kept.
EXPRESSION_ROLE, KEPT_ROLE = 0x0101, 0x0102

#: What a drag carries: the row it started on, which is all a reordering needs.
MIME = "application/x-xrdroot-cut"

#: The grey a cut's expression is written in, so that its name reads first and its formula second.
QUIET = "#606060"

#: The side of the little switch at a row's left edge, in pixels.
CHECK_SIZE = 14

#: The grey a switch's box is drawn with, which has to read as a box on paper and on a dark theme.
SWITCH_INK = "#7a828a"

#: The bar's own two colours: its empty track, and the part the cut kept.
TRACK, KEPT_INK = "#e8eaed", "#3b7dd8"


def _model_class() -> Any:
    """The list model over the kept cuts, built the first time a dock is made."""
    core, _gui, _widgets = qt_modules()

    class CutListModel(core.QAbstractListModel):  # type: ignore[misc, name-defined]
        """The kept cuts as rows: a switch, a name, an expression and a bar, in flow order."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self._workbench = workbench
            self._rows: list[CutRow] = []

        def reload(self) -> None:
            """Ask the workbench for the flow again - every bar depends on the cuts above it."""
            self.beginResetModel()
            self._rows = self._workbench.cut_rows()
            self.endResetModel()

        def row_at(self, row: int) -> CutRow | None:
            """The cut on one row, or ``None`` for a row that is not there."""
            return self._rows[row] if 0 <= int(row) < len(self._rows) else None

        def rowCount(self, parent: Any = None) -> int:
            """One row per kept cut."""
            return len(self._rows)

        def data(self, index: Any, role: int = 0) -> Any:
            """One cut under one role: its switch, its name, its expression and its share."""
            row = self.row_at(int(index.row())) if index.isValid() else None
            if row is None:
                return None
            if role == core.Qt.ItemDataRole.CheckStateRole:
                return core.Qt.CheckState.Checked if row.enabled else core.Qt.CheckState.Unchecked
            if role == core.Qt.ItemDataRole.DisplayRole:
                return row.name
            if role == core.Qt.ItemDataRole.ToolTipRole:
                return f"{row.expression} · keeps {row.kept:.1%} of what reaches it"
            if role == EXPRESSION_ROLE:
                return row.expression
            if role == KEPT_ROLE:
                return float(row.kept)
            return None

        def setData(self, index: Any, value: Any, role: int = 0) -> bool:
            """A row's switch: the cut is enabled or disabled, and the flow below it recounts."""
            row = self.row_at(int(index.row())) if index.isValid() else None
            if row is None or role != core.Qt.ItemDataRole.CheckStateRole:
                return False
            on = core.Qt.CheckState(value) == core.Qt.CheckState.Checked
            self._workbench.switch(row.name, bool(on))
            return True

        def flags(self, index: Any) -> Any:
            """A cut is switchable, draggable, and selectable so that its menu can be found."""
            return (core.Qt.ItemFlag.ItemIsEnabled | core.Qt.ItemFlag.ItemIsSelectable
                    | core.Qt.ItemFlag.ItemIsUserCheckable | core.Qt.ItemFlag.ItemIsDragEnabled
                    | core.Qt.ItemFlag.ItemIsDropEnabled)

        def supportedDropActions(self) -> Any:
            """A dropped cut moves; nothing is copied into the list."""
            return core.Qt.DropAction.MoveAction

        def mimeTypes(self) -> list[str]:
            """One kind of drag: a row of this list."""
            return [MIME]

        def mimeData(self, indexes: Any) -> Any:
            """What a drag out of the list carries: the row it came from."""
            first = next((one for one in indexes if one.isValid()), None)
            made = core.QMimeData()
            if first is None:
                return None
            made.setData(MIME, str(int(first.row())).encode())
            return made

        def dropMimeData(self, data: Any, action: Any, row: int, column: int,
                         parent: Any = None) -> bool:  # fmt: skip
            """A drop at ``row``: the cut dragged moves there, and the flow reads in that order.

            Qt hands a drop past the last row a row of ``-1`` with a parent index, which is the
            end of the list and not the front of it.
            """
            if action == core.Qt.DropAction.IgnoreAction or not data.hasFormat(MIME):
                return False
            moved = self.row_at(int(bytes(data.data(MIME)).decode() or 0))
            if moved is None:
                return False
            asked = int(row) if int(row) >= 0 else len(self._rows) if parent.isValid() else -1
            with qtapp.busy():
                self._workbench.move_cut(moved.name, self._landing(asked, moved.name))
            return True

        def _landing(self, row: int, name: str) -> int:
            """Where the moved cut lands in the list it leaves: a row below it is one row less."""
            order = [one.name for one in self._rows]
            if row < 0 or row > len(order):
                return len(order) - 1
            return row - 1 if order.index(name) < row else row

    return CutListModel


def _delegate_class() -> Any:
    """The painter of one row, built the first time a dock is made."""
    core, gui, widgets = qt_modules()

    class CutBarDelegate(widgets.QStyledItemDelegate):  # type: ignore[misc, name-defined]
        """One cut drawn as a switch, a name, an expression and its kept fraction, as a bar.

        A row that shows a percentage in words says what a cut does without saying how much of
        the flow it is: the bar is the same number drawn to scale, and the eye compares two of
        them without reading either.
        """

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._core = core
            self._gui = gui
            self._widgets = widgets

        def paint(self, painter: Any, option: Any, index: Any) -> None:
            """Draw the four things a row is, in the room the row has."""
            selected = bool(option.state & self._widgets.QStyle.StateFlag.State_Selected)
            painter.save()
            if selected:
                painter.fillRect(option.rect, option.palette.highlight())
            ink = (option.palette.highlightedText() if selected else option.palette.text())
            self._check(painter, option, index)
            self._text(painter, option, index, ink.color().name())
            self._bar(painter, index, option.rect)
            painter.restore()

        def _check(self, painter: Any, option: Any, index: Any) -> None:
            """The switch at the row's left edge: a box, and a tick in it when the cut is on.

            It is drawn here rather than by the window's style because a row painted by hand
            needs the four things it is made of to be the same four things whatever the platform
            draws a check box like - and a switch that a delegate leaves to the style is a switch
            whose place no longer matches where the click has to land.
            """
            on = (self._core.Qt.CheckState(index.data(self._core.Qt.ItemDataRole.CheckStateRole))
                  == self._core.Qt.CheckState.Checked)  # fmt: skip
            box = self._switch(option.rect)
            painter.setPen(self._gui.QPen(self._gui.QColor(SWITCH_INK), 1.0))
            painter.setBrush(self._gui.QBrush(option.palette.base()))
            painter.drawRoundedRect(box, 2.0, 2.0)
            if on:
                painter.setPen(self._gui.QPen(option.palette.text().color(), 1.8))
                painter.drawLine(self._core.QPointF(box.left() + 3.0, box.center().y()),
                                 self._core.QPointF(box.center().x(), box.bottom() - 3.5))
                painter.drawLine(self._core.QPointF(box.center().x(), box.bottom() - 3.5),
                                 self._core.QPointF(box.right() - 3.0, box.top() + 3.5))

        def _switch(self, rect: Any) -> Any:
            """Where the switch goes in a row: square, and level with the row's own middle."""
            side = min(CHECK_SIZE, max(rect.height() - 8, 6))
            return self._core.QRectF(rect.left() + BAR_PADDING,
                                     rect.top() + (rect.height() - side) / 2.0,
                                     side, side)

        def _text(self, painter: Any, option: Any, index: Any, ink: str) -> None:
            """The cut's name in the row's own ink, its expression in grey beside it."""
            name = str(index.data(self._core.Qt.ItemDataRole.DisplayRole) or "")
            expression = str(index.data(EXPRESSION_ROLE) or "")
            room = self._core.QRect(
                option.rect.left() + 2 * BAR_PADDING + CHECK_SIZE, option.rect.top(),
                option.rect.width() - BAR_WIDTH - 3 * BAR_PADDING - CHECK_SIZE,
                option.rect.height())  # fmt: skip
            painter.setPen(self._gui.QPen(self._gui.QColor(ink)))
            painter.drawText(room, int(self._core.Qt.AlignmentFlag.AlignLeft
                                       | self._core.Qt.AlignmentFlag.AlignVCenter), name)
            painter.setPen(self._gui.QPen(self._gui.QColor(QUIET)))
            painter.drawText(room, int(self._core.Qt.AlignmentFlag.AlignRight
                                       | self._core.Qt.AlignmentFlag.AlignVCenter), expression)

        def _bar(self, painter: Any, index: Any, box: Any) -> None:
            """The fraction this cut kept of what reached it, as a bar in the row's right end."""
            kept = float(index.data(KEPT_ROLE) or 0.0)
            left = box.right() - BAR_WIDTH - BAR_PADDING
            tall = max(box.height() - 8, 4)
            painter.setPen(self._gui.QPen(self._gui.QColor("#b0b6bc")))
            painter.fillRect(self._core.QRectF(left, box.top() + 4, BAR_WIDTH, tall),
                             self._gui.QColor(TRACK))  # fmt: skip
            painter.drawRect(self._core.QRectF(left, box.top() + 4, BAR_WIDTH, tall))
            painter.fillRect(
                self._core.QRectF(left, box.top() + 4, BAR_WIDTH * min(max(kept, 0.0), 1.0),
                                  tall), self._gui.QColor(KEPT_INK))  # fmt: skip

        def sizeHint(self, option: Any, index: Any) -> Any:
            """One row's height: a name and a bar in one line need a little more than a label."""
            return self._core.QSize(240, 28)

    return CutBarDelegate


def cursor_text(parent: Any, title: str, value: str) -> tuple[str, bool]:
    """One line of text asked for, and whether the reader pressed OK: a dialog, named once.

    Every edit in this panel asks the same question - what should this say - so the dialog is
    asked for in one place, and a test replaces one function rather than two dialogs.
    """
    widgets = qt_modules()[2]
    asked, taken = widgets.QInputDialog.getText(parent, title, "expression or name", text=value)
    return str(asked), bool(taken)


def _dock_class() -> Any:
    """The dock's ``QWidget``, built the first time one is made."""
    core, _gui, widgets = qt_modules()

    class SelectionDock(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The cut box, its answer, and the kept cuts with their flow."""

        def __init__(self, workbench: Workbench, show_plot: Any) -> None:
            super().__init__()
            self.workbench = workbench
            #: What to do with a plot the workbench hands over without booking it: *N-1*.
            self.show_plot = show_plot
            self._core = core
            self.model = CutListModel(workbench)
            self.box = self._cut_box(widgets)
            self.answer = widgets.QLabel()
            self.answer.setWordWrap(True)
            self.keep_button = widgets.QPushButton("Keep")
            self.list = self._list(widgets)
            self.timer = core.QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.setInterval(DEBOUNCE)
            self._lay_out(widgets)
            self._connect()

        def _cut_box(self, widgets: Any) -> Any:
            """The box a cut is typed into, answered as it is typed."""
            box = widgets.QLineEdit()
            box.setPlaceholderText("try a cut: pt > 20")
            box.setClearButtonEnabled(True)
            return box

        def _list(self, widgets: Any) -> Any:
            """The kept cuts: a bar per row, dragged to reorder, a menu on a right click."""
            made = widgets.QListView()
            made.setModel(self.model)
            made.setItemDelegate(CutBarDelegate(made))
            made.setSelectionMode(widgets.QAbstractItemView.SelectionMode.SingleSelection)
            made.setDragEnabled(True)
            made.setAcceptDrops(True)
            made.setDropIndicatorShown(True)
            made.setDragDropMode(widgets.QAbstractItemView.DragDropMode.InternalMove)
            made.setDefaultDropAction(core.Qt.DropAction.MoveAction)
            made.setContextMenuPolicy(core.Qt.ContextMenuPolicy.CustomContextMenu)
            made.setMinimumHeight(120)
            return made

        def _lay_out(self, widgets: Any) -> None:
            """The box and its answer, *Keep*, then the list of what is kept."""
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(4, 4, 4, 4)
            across = widgets.QHBoxLayout()
            across.addWidget(self.box, 1)
            across.addWidget(self.keep_button)
            down.addLayout(across)
            down.addWidget(self.answer)
            down.addWidget(self.list, 1)

        def _connect(self) -> None:
            """Every gesture here: the debounce, *Keep*, the return in the box, the menu."""
            self.box.textEdited.connect(self._typed)
            self.box.returnPressed.connect(self._kept)
            self.keep_button.clicked.connect(self._kept)
            self.timer.timeout.connect(self._tried)
            self.list.customContextMenuRequested.connect(self._menu)

        # -- the cut being typed -----------------------------------------------------------

        def _typed(self, _text: str) -> None:
            """A keystroke: restart the wait, so that a word is counted once and not per letter."""
            self.timer.start()

        def _tried(self) -> None:
            """Count the cut now, and say what it keeps or why it does not read."""
            text = self.box.text()
            if not text.strip():
                self.answer.setText("")
                return
            with qtapp.busy():
                check = self.workbench.try_cut(text)
            self._answered(check)

        def _answered(self, check: Any) -> None:
            """One answer in the colour that suits it: the pass, or the refusal's sentence."""
            says = (f"passes {check.passed:,} of {check.total:,} ({check.fraction:.1%})"
                    if check.ok else check.message)
            self.answer.setStyleSheet(f"color: {READS if check.ok else REFUSED}")
            self.answer.setText(says)

        def _kept(self) -> None:
            """*Keep*, or the return in the box: the cut joins the list under its own name.

            The box is counted first, because *Keep* is pressed the instant the sentence reads
            well and the debounce may still be waiting: a reader who types a cut and presses the
            button in the same half second meant that cut, not the one before it.
            """
            text = self.box.text()
            with qtapp.busy():
                if text.strip():
                    self.workbench.try_cut(text)
                self.workbench.keep()
                self.box.clear()

        def focus_cut(self) -> None:
            """Ctrl+L: put the keyboard in the cut box, which is the box a reader comes back to."""
            self.box.setFocus(self._core.Qt.FocusReason.ShortcutFocusReason)
            self.box.selectAll()

        # -- the kept cuts -----------------------------------------------------------------

        def refresh(self) -> None:
            """Redraw the flow: every row's bar depends on the cuts switched on above it."""
            self.model.reload()

        def menu_for(self, row: int) -> Any:
            """The menu a row offers, built without showing it so that a test can press it."""
            held = self.model.row_at(row)
            if held is None:
                return None
            menu = qt_modules()[2].QMenu(self.list)
            for label in ("Edit…", "Rename…", "Remove"):
                menu.addAction(label)
            menu.addSeparator()
            menu.addAction(f"Show all the other cuts ({max(self.model.rowCount() - 1, 0)})")
            self._wire(menu, held)
            return menu

        def _wire(self, menu: Any, held: CutRow) -> None:
            """Point each of the menu's four answers at what it does for this cut."""
            actions = menu.actions()
            actions[0].triggered.connect(lambda *_: self._edited(held, None))
            actions[1].triggered.connect(lambda *_: self._edited(held, held.name))
            actions[2].triggered.connect(lambda *_: self._removed(held))
            actions[4].triggered.connect(lambda *_: self._elsewhere(held))

        def _menu(self, where: Any) -> None:
            """A right click on a row: its menu, at the pointer."""
            menu = self.menu_for(int(self.list.indexAt(where).row()))
            if menu is not None:
                menu.popup(self.list.viewport().mapToGlobal(where))

        def _edited(self, held: CutRow, current: str | None) -> None:
            """*Edit…* asks for an expression, *Rename…* for a name: one dialog, two answers."""
            asked, taken = cursor_text(self.list, f"the cut {held.name}",
                                       held.expression if current is None else current)
            if not taken:
                return
            with qtapp.busy():
                if current is None:
                    self.workbench.edit_cut(held.name, expression=asked)
                else:
                    self.workbench.edit_cut(held.name, new_name=asked)

        def _removed(self, held: CutRow) -> None:
            """*Remove*: the cut leaves the flow, and every bar below it recounts."""
            with qtapp.busy():
                self.workbench.remove_cut(held.name)

        def _elsewhere(self, held: CutRow) -> None:
            """*Show all the other cuts*: the plotted expression under every cut but this one."""
            with qtapp.busy():
                self.show_plot(self.workbench.n_minus_one(held.name))

    return SelectionDock


_MODEL: list[Any] = []
_DELEGATE: list[Any] = []
_DOCK: list[Any] = []


def CutListModel(workbench: Workbench) -> Any:
    """The model over one workbench's kept cuts, its class built on the first call."""
    if not _MODEL:
        _MODEL.append(_model_class())
    return _MODEL[0](workbench)


def CutBarDelegate(parent: Any = None) -> Any:
    """The painter of a cut row, its class built on the first call."""
    if not _DELEGATE:
        _DELEGATE.append(_delegate_class())
    return _DELEGATE[0](parent)


def SelectionDock(workbench: Workbench, show_plot: Any) -> Any:
    """The Selection dock over one workbench, its class built on the first call."""
    if not _DOCK:
        _DOCK.append(_dock_class())
    return _DOCK[0](workbench, show_plot)
