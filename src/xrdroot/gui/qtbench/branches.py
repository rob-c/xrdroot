"""The Branches column: one row a branch, its type beneath it, and its distribution beside it.

A newcomer's first question is "what is in this file", and the answer that costs nothing to give
is a row per branch with the shape of what it holds. The shape is a *sparkline* - the branch's own
counts in 28 bins, drawn as the pad draws a histogram - and it is read one row per turn of the
event loop: a tree of five hundred branches read all at once holds the window for a second and a
half, and nobody is looking at row four hundred when it opens.

The column lists the open files, each file's trees, the current tree's branches and the objects
stored beside them, because that is the shape of a ROOT file and a reader who has one open already
knows it. The filter narrows as it is typed, and narrows to a flat list: a search has no shape of
its own to open.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...errors import ROOTError
from ..bench.explorer import Item
from ..bench.theme import PAPER
from ..bench.workbench import Workbench
from ..window import qt_modules

__all__ = ["BRANCHES_WIDTH", "BRANCH_MIME", "FILTER_PLACEHOLDER", "HINT", "NARROW",
           "ROW_HEIGHT", "Branches", "paint_spark"]  # fmt: skip

#: The width the note gives the column when it opens - the number the splitter is given - and
#: how narrow it may be dragged, which is a name, its type and a sparkline still side by side. A
#: column is the reader's to widen, so it is a minimum and not a fixed width.
BRANCHES_WIDTH, NARROW, ROW_HEIGHT, SECTION_HEIGHT = 250, 180, 40, 38

#: The room the sparkline takes at a row's right-hand end, and the margin around it.
SPARK_WIDTH, SPARK_HEIGHT, SPARK_PAD = 58, 20, 8

#: What the filter box and the line under the list say: what it is for, and what a click does.
FILTER_PLACEHOLDER = "Filter"
HINT = "Click draws · Shift-click adds an axis"

#: Where a row's item travels, and whether it is a heading rather than something to draw.
ITEM_ROLE, SECTION_ROLE = 0x0100, 0x0101

#: How many bars a sparkline is drawn as - the workbench's own count, which is what makes a row's
#: shape and a plot of the same branch the same shape.
SPARK_BINS = 28


def paint_spark(painter: Any, counts: Any, box: Any) -> None:
    """Draw one branch's counts as a row of bars filling ``box``: ROOT's colour 38, as the pad.

    A bar's height is its share of the tallest bin, and the bars are drawn edge to edge so that
    the shape reads as a distribution rather than as a row of separate marks. A branch whose
    counts are all nought draws its floor in the faint grey, so that a row with nothing in it
    still says it was looked at.
    """
    _core, gui, _widgets = qt_modules()
    values = np.asarray(counts, dtype=float)
    if values.size == 0:
        return
    tallest = float(values.max())
    width = float(box.width()) / float(values.size)
    painter.setPen(gui.QPen(gui.QColor(PAPER["data"]), 0.8))
    painter.setBrush(gui.QBrush(gui.QColor(PAPER["fill"])))
    for index, value in enumerate(values):
        share = 0.0 if tallest <= 0.0 else float(value) / tallest
        left = float(box.left()) + index * width
        height = max(float(box.height()) * share, 1.0)
        painter.drawRect(_core.QRectF(left, float(box.bottom()) - height, width, height))


def _row_class() -> Any:
    """The list's painter, built the first time a column is made."""
    _core, _gui, _widgets = qt_modules()

    class _Rows(_widgets.QStyledItemDelegate):  # type: ignore[misc, name-defined]
        """One row: the picture of its kind, its name, its type, and its sparkline."""

        def __init__(self, owner: Any) -> None:
            super().__init__(owner)
            self._owner = owner
            self._core, self._gui, self._widgets = qt_modules()

        def paint(self, painter: Any, option: Any, index: Any) -> None:
            """Draw what the row is: a heading, or a branch with the shape of its column."""
            held = index.data(ITEM_ROLE)
            if held is None:
                return
            chosen = bool(option.state & self._widgets.QStyle.StateFlag.State_Selected)
            painter.save()
            if chosen:
                painter.fillRect(option.rect, option.palette.highlight())
            if index.data(SECTION_ROLE):
                self._heading(painter, option, held, chosen)
            else:
                self._branch(painter, option, held, chosen)
            painter.restore()

        def _heading(self, painter: Any, option: Any, held: Item, chosen: bool) -> None:
            """A file or a tree: its name, and what it holds in smaller grey under it."""
            painter.fillRect(option.rect, self._gui.QColor(
                PAPER["card"] if chosen else PAPER["panel"]))  # fmt: skip
            room = option.rect.adjusted(SPARK_PAD, 3, -SPARK_PAD, -3)
            self._written(painter, room, held, chosen)

        def _branch(self, painter: Any, option: Any, held: Item, chosen: bool) -> None:
            """A branch or an object: its name, its type in monospace beneath, its sparkline."""
            room = option.rect.adjusted(SPARK_PAD, 3, -SPARK_PAD, -3)
            counts = self._owner.spark(held)
            wide = room
            if counts is not None:
                wide = room.adjusted(0, 0, -(SPARK_WIDTH + SPARK_PAD), 0)
                spark = self._core.QRect(room.right() - SPARK_WIDTH, room.top() + 1,
                                         SPARK_WIDTH, min(SPARK_HEIGHT, room.height() - 2))
                paint_spark(painter, counts, spark)
            self._written(painter, wide, held, chosen)

        def _written(self, painter: Any, room: Any, held: Item, chosen: bool) -> None:
            """The two lines of text, in the ink the row's state asks for."""
            ink = PAPER["card"] if chosen else PAPER["text"]
            said = painter.fontMetrics().elidedText(
                held.name, self._core.Qt.TextElideMode.ElideRight, room.width())
            painter.setPen(self._gui.QPen(self._gui.QColor(ink)))
            painter.drawText(room, int(self._core.Qt.AlignmentFlag.AlignLeft
                                       | self._core.Qt.AlignmentFlag.AlignTop), said)
            painter.setPen(self._gui.QPen(self._gui.QColor(
                PAPER["card"] if chosen else PAPER["faint"])))  # fmt: skip
            small = self._gui.QFont(painter.font())
            small.setPixelSize(11)
            small.setFamily("Menlo")
            painter.setFont(small)
            painter.drawText(room.adjusted(0, 17, 0, 0), int(
                self._core.Qt.AlignmentFlag.AlignLeft | self._core.Qt.AlignmentFlag.AlignTop),
                held.detail)  # fmt: skip

        def sizeHint(self, option: Any, index: Any) -> Any:
            """One row's height: a heading's, or a branch's with its two lines of text."""
            tall = SECTION_HEIGHT if index.data(SECTION_ROLE) else ROW_HEIGHT
            return self._core.QSize(BRANCHES_WIDTH, tall)

    return _Rows


#: What a drag out of the column carries: the branch it started on, so that dropping it in an
#: axis well is a whole gesture and no read at all.
BRANCH_MIME = "application/x-xrdroot-branch"


def _list_class() -> Any:
    """The rows' own list, built the first time a column is made."""
    _core, _gui, widgets = qt_modules()

    class Rows(widgets.QListWidget):  # type: ignore[misc, name-defined]
        """The rows of the column, which can be dragged into an axis well."""

        def __init__(self, owner: Any) -> None:
            super().__init__()
            self.owner = owner
            self.setObjectName("branchlist")
            self.setAccessibleName("Branches")
            self.setUniformItemSizes(True)
            self.setFrameShape(widgets.QFrame.Shape.NoFrame)
            self.setItemDelegate(_row_class()(owner))
            self.setSelectionMode(widgets.QAbstractItemView.SelectionMode.SingleSelection)
            self.setHorizontalScrollBarPolicy(_core.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setDragEnabled(True)
            self.setDragDropMode(widgets.QAbstractItemView.DragDropMode.DragOnly)

        def startDrag(self, actions: Any) -> None:
            """Drag the row under the pointer: a branch into a well, and nothing else."""
            held = self.currentItem()
            item = held.data(ITEM_ROLE) if held is not None else None
            if item is None or item.kind != "branch":
                return
            self.owner.drag(item).exec(_core.Qt.DropAction.CopyAction)

    return Rows


def _column_class() -> Any:
    """The column's ``QWidget``, built the first time a window is made."""
    _core, _gui, widgets = qt_modules()

    class Branches(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The filter box, the rows, and the sparklines that arrive one turn at a time."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.setObjectName("branches")
            self.setMinimumWidth(NARROW)
            self.workbench = workbench
            self._core = _core
            #: What a click on a branch means, which is the window's business: the axes are the
            #: window's, and this column only says which branch was pointed at.
            self.on_pick: list[Any] = []
            #: The sparklines read so far, by item key. A paint reads this and never the tree.
            self._sparks: dict[str, Any] = {}
            #: The keys whose sparkline has not been read yet, in the order the rows are drawn.
            self._pending: list[Item] = []
            self.heading, self.count = self._titled(widgets)
            self.filter = self._filter_box(widgets)
            self.list = self._listed(widgets)
            self.timer = _core.QTimer(self)
            self.timer.setSingleShot(False)
            self.timer.setInterval(0)
            self._lay_out(widgets)
            self._connect()
            self.refresh()

        def _titled(self, widgets: Any) -> tuple[Any, Any]:
            """The column's own heading, and how many branches the current tree has."""
            heading = widgets.QLabel("Branches")
            heading.setObjectName("section")
            count = widgets.QLabel()
            count.setObjectName("dim")
            return heading, count

        def _filter_box(self, widgets: Any) -> Any:
            """The box that narrows the list as it is typed."""
            made = widgets.QLineEdit()
            made.setObjectName("filter")
            made.setPlaceholderText(FILTER_PLACEHOLDER)
            made.setClearButtonEnabled(True)
            made.setAccessibleName("Filter the branches")
            made.setToolTip("show only the branches and objects whose name holds what is typed "
                            "(Ctrl+F puts the keyboard here)")
            return made

        def _listed(self, widgets: Any) -> Any:
            """The rows: a list painted by hand, because a row is a name, a type and a picture."""
            return Rows(self)

        def _lay_out(self, widgets: Any) -> None:
            """The heading, the filter, the rows, and the line that says what a click does."""
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(0, 10, 0, 6)
            down.setSpacing(6)
            across = widgets.QHBoxLayout()
            across.setContentsMargins(SPARK_PAD + 4, 0, SPARK_PAD, 0)
            across.addWidget(self.heading)
            across.addStretch(1)
            across.addWidget(self.count)
            down.addLayout(across)
            wrapped = widgets.QHBoxLayout()
            wrapped.setContentsMargins(SPARK_PAD, 0, SPARK_PAD, 0)
            wrapped.addWidget(self.filter)
            down.addLayout(wrapped)
            down.addWidget(self.list, 1)
            hint = widgets.QLabel(HINT)
            hint.setObjectName("dim")
            hint.setWordWrap(True)
            hint.setContentsMargins(SPARK_PAD + 4, 0, SPARK_PAD, 0)
            down.addWidget(hint)

        def _connect(self) -> None:
            """The filter, a click, and the turn of the loop a sparkline arrives on."""
            self.filter.textChanged.connect(self._filtered)
            self.list.itemClicked.connect(self._clicked)
            self.timer.timeout.connect(self._one_spark)

        # -- what the list holds -----------------------------------------------------------

        def refresh(self) -> None:
            """List the open files, their trees, and the current tree's branches and objects."""
            self._show(self._rows(), str(self.filter.text()))

        def _rows(self) -> list[Item]:
            """Every row the column holds, in reading order: each file, its keys, and the current
            tree's branches under the tree they belong to."""
            made: list[Item] = []
            for opened in self.workbench.explorer.roots():
                made.append(opened)
                for child in self._children(opened.key):
                    made.append(child)
                    if child.kind == "tree" and child.key == self.workbench.current:
                        made.extend(self._children(child.key))
            return made

        def _children(self, key: str) -> list[Item]:
            """One level of a file; a level that cannot be read holds nothing rather than raising,
            because the reader's own refusal is already in Messages."""
            try:
                return list(self.workbench.explorer.children(key))
            except (ROOTError, KeyError, ValueError):
                return []

        def _filtered(self, text: str) -> None:
            """The filter box: the rows whose names hold what is typed, flat, or all of them."""
            self._show(self._rows(), str(text))

        def _matches(self, item: Item, wanted: str) -> bool:
            """Whether a row is a match for a filter: its name, or the one-line answer beside it."""
            return wanted in item.name.lower() or wanted in item.detail.lower()

        def _show(self, rows: list[Item], text: str) -> None:
            """Fill the list with ``rows``, narrowed by ``text`` when there is any."""
            wanted = text.strip().lower()
            self.list.clear()
            self._pending = []
            shown = [one for one in rows if not wanted or self._matches(one, wanted)]
            for item in shown:
                self._append(item)
                if not wanted and item.kind == "branch":
                    self._pending.append(item)
            self._counted(shown)
            self._schedule()

        def _append(self, item: Item) -> None:
            """One row, with the picture of what kind of thing it is and its item kept in it."""
            made = widgets.QListWidgetItem()
            made.setData(ITEM_ROLE, item)
            made.setData(SECTION_ROLE, item.kind in ("file", "tree"))
            said = "click to draw it" if item.plottable else "open it"
            made.setToolTip(f"{item.detail} · {said}")
            tall = SECTION_HEIGHT if item.kind in ("file", "tree") else ROW_HEIGHT
            made.setSizeHint(self._core.QSize(BRANCHES_WIDTH, tall))
            flags = self._core.Qt.ItemFlag.ItemIsEnabled | self._core.Qt.ItemFlag.ItemIsSelectable
            if item.kind == "branch":
                flags |= self._core.Qt.ItemFlag.ItemIsDragEnabled
            made.setFlags(flags)
            self.list.addItem(made)

        def drag(self, item: Any) -> Any:
            """The drag a branch makes: its own name, which is all a well needs to be filled."""
            made = _gui.QDrag(self.list)
            carried = self._core.QMimeData()
            carried.setData(BRANCH_MIME, item.name.encode())
            made.setMimeData(carried)
            return made

        def _counted(self, shown: list[Item]) -> None:
            """The count beside the heading: the branches listed, and where they are."""
            branches = sum(1 for one in shown if one.kind == "branch")
            tree = (self.workbench.current or "").partition(":")[2]
            self.count.setText(f"{branches} in {tree}" if tree else "")

        # -- the sparklines, one per turn of the loop --------------------------------------

        def _schedule(self) -> None:
            """Ask the loop for the first sparkline, and stop asking when there is none left."""
            if self._pending:
                self.timer.start()
            else:
                self.timer.stop()

        def _one_spark(self) -> None:
            """Read one branch's distribution and let the next turn read the next one."""
            if not self._pending:
                self.timer.stop()
                return
            item = self._pending.pop(0)
            self._sparks[item.key] = self.workbench.sparkline(item.name)
            self.list.viewport().update()
            if not self._pending:
                self.timer.stop()

        def spark(self, item: Item) -> Any:
            """A row's sparkline counts if they have been read, and nothing until then."""
            return self._sparks.get(item.key)

        def pending(self) -> int:
            """How many sparklines are still to be read: what a test counts down."""
            return len(self._pending)

        # -- what a click does -------------------------------------------------------------

        def _clicked(self, made: Any) -> None:
            """A click: a tree becomes current, and a branch or an object is drawn."""
            item = made.data(ITEM_ROLE) if made is not None else None
            if item is None:
                return
            self._picked(item, shift_held())

        def _picked(self, item: Item, shift: bool = False) -> None:
            """One row pointed at: a branch is handed to the window, which owns the axes, and
            anything else a click opens - a tree, a histogram, a graph - is opened here."""
            if item.kind == "branch":
                for hear in self.on_pick:
                    hear(item, shift)
            elif item.kind not in ("file", "directory"):
                self.workbench.activate(item.key)

    return Branches


def shift_held() -> bool:
    """Whether Shift is held: how a click says "and the next axis too". Asked of Qt once."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    return bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)


_COLUMN: list[Any] = []
_ROWS: list[Any] = []


def Rows(owner: Any) -> Any:
    """The rows' list, its class built on the first call."""
    if not _ROWS:
        _ROWS.append(_list_class())
    return _ROWS[0](owner)


def Branches(workbench: Workbench) -> Any:
    """The Branches column over one workbench, its class built on the first call."""
    if not _COLUMN:
        _COLUMN.append(_column_class())
    return _COLUMN[0](workbench)
