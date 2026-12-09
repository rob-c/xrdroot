"""The Branches column: one row a branch, its type beneath it, and its distribution beside it.

A newcomer's first question is "what is in this file", and the answer that costs nothing to give
is a row per branch with the shape of what it holds. The shape is a *sparkline* - the branch's own
counts in 28 bins, drawn as the pad draws a histogram - and it is read one row per turn of the
event loop: a tree of five hundred branches read all at once holds the window for a second and a
half, and nobody is looking at row four hundred when it opens.

The column lists the open files, what each file holds, the current tree's branches and the
objects stored beside them, because that is the shape of a ROOT file and a reader who has one open
already knows it. A real analysis file keeps its trees in folders - an LHCb ntuple holds
``Btree/DecayTree`` and ``GetIntegratedLuminosity/LumiTuple`` and nothing at its top level - so a
folder is a row with a disclosure mark, and a click on it lists what it holds one indent deeper,
to any depth. The way to the tree the window is showing is always open, so the reader can see
where they are. The filter narrows as it is typed, and narrows to a flat list of what was found
with the path it was found at: a search has no shape of its own to open, but it has to reach into
every folder all the same.
"""

from __future__ import annotations

from typing import Any, NamedTuple

import numpy as np

from ...errors import ROOTError
from ..bench.explorer import Item
from ..bench.theme import PAPER
from ..bench.workbench import Workbench
from ..window import qt_modules

__all__ = ["BRANCHES_WIDTH", "BRANCH_MIME", "DEPTH_ROLE", "FILTER_PLACEHOLDER", "HINT",
           "INDENT", "NARROW", "ROW_HEIGHT", "SHOWN_ROLE", "Branches", "Row",
           "paint_spark"]  # fmt: skip

#: The width the note gives the column when it opens - the number the splitter is given - and
#: how narrow it may be dragged, which is a name, its type and a sparkline still side by side. A
#: column is the reader's to widen, so it is a minimum and not a fixed width.
BRANCHES_WIDTH, NARROW, ROW_HEIGHT, SECTION_HEIGHT = 250, 180, 40, 38

#: The room the sparkline takes at a row's right-hand end, and the margin around it.
SPARK_WIDTH, SPARK_HEIGHT, SPARK_PAD = 58, 20, 8

#: What the filter box and the line under the list say: what it is for, and what a click does.
FILTER_PLACEHOLDER = "Filter"
HINT = "Click draws · Shift-click adds an axis"

#: Where a row's item travels, whether it is a heading rather than something to draw, how
#: deep in its file it is, and what it reads - a folder's mark, or the path a filter found it at.
ITEM_ROLE, SECTION_ROLE, DEPTH_ROLE, SHOWN_ROLE = 0x0100, 0x0101, 0x0102, 0x0103

#: How far a row is indented for each folder it is inside, and the marks a folder's row opens
#: and shuts with: the two triangles every tree in every file manager has had for forty years.
INDENT = 12
SHUT, OPEN = "\u25b8", "\u25be"

#: How many bars a sparkline is drawn as - the workbench's own count, which is what makes a row's
#: shape and a plot of the same branch the same shape.
SPARK_BINS = 28


class Row(NamedTuple):
    """One row of the column: what it stands for, how deep in its file it is, and - when a
    filter put it in the list - the path it was found at.

    The label is empty for a row in the tree, which is drawn by the kind of thing it is: a
    folder's own row carries the mark that says whether it is open, and a filter's row carries
    its path instead, because a flat list of names from every folder says nothing about where
    any of them are.
    """

    item: Item
    depth: int = 0
    label: str = ""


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
            said = str(index.data(SHOWN_ROLE) or held.name)
            room = option.rect.adjusted(SPARK_PAD + _indent(index), 3, -SPARK_PAD, -3)
            painter.save()
            if chosen:
                painter.fillRect(option.rect, option.palette.highlight())
            if index.data(SECTION_ROLE):
                self._heading(painter, option, held, chosen, said, room)
            else:
                self._branch(painter, held, said, room, chosen)
            painter.restore()

        def _heading(self, painter: Any, option: Any, held: Item, chosen: bool, said: str,
                    room: Any) -> None:  # fmt: skip
            """A file, a folder or a tree: its name, and what it holds in smaller grey under it.

            A chosen heading keeps the highlight the row was filled with, because a heading
            filled in the paper's own white and lettered in white is a row that is not there:
            a reader who clicks a folder would see the folder vanish.
            """
            if not chosen:
                painter.fillRect(option.rect, self._gui.QColor(PAPER["panel"]))
            self._written(painter, room, held, said, chosen)

        def _branch(self, painter: Any, held: Item, said: str, room: Any, chosen: bool) -> None:
            """A branch or an object: its name, its type in monospace beneath, its sparkline."""
            counts = self._owner.spark(held)
            wide = room
            if counts is not None:
                wide = room.adjusted(0, 0, -(SPARK_WIDTH + SPARK_PAD), 0)
                spark = self._core.QRect(room.right() - SPARK_WIDTH, room.top() + 1,
                                         SPARK_WIDTH, min(SPARK_HEIGHT, room.height() - 2))
                paint_spark(painter, counts, spark)
            self._written(painter, wide, held, said, chosen)

        def _written(self, painter: Any, room: Any, held: Item, said: str,
                     chosen: bool) -> None:  # fmt: skip
            """The two lines of text, in the ink the row's state asks for."""
            ink = PAPER["card"] if chosen else PAPER["text"]
            elided = painter.fontMetrics().elidedText(
                said, self._core.Qt.TextElideMode.ElideRight, room.width())
            painter.setPen(self._gui.QPen(self._gui.QColor(ink)))
            painter.drawText(room, int(self._core.Qt.AlignmentFlag.AlignLeft
                                       | self._core.Qt.AlignmentFlag.AlignTop), elided)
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


def _indent(index: Any) -> int:
    """How far in a row is drawn: one step for each folder it is inside, which is what says
    where in a file it came from."""
    return INDENT * int(index.data(DEPTH_ROLE) or 0)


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

        def keyPressEvent(self, event: Any) -> None:
            """Right and Enter open the row under the keyboard, Left shuts what it is in: the
            two keys every tree of folders in every file manager is walked with, so that a
            reader who never touches the mouse can still find a tree in a folder."""
            if event.key() in (_core.Qt.Key.Key_Right, _core.Qt.Key.Key_Return,
                               _core.Qt.Key.Key_Enter):  # fmt: skip
                self.owner.open_row(self.currentItem())
                return
            if event.key() == _core.Qt.Key.Key_Left:
                self.owner.shut_row(self.currentItem())
                return
            super().keyPressEvent(event)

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
            #: The folders the reader has opened, by key. A click opens one and a second click
            #: shuts it, and the folders above the current tree are added on every refresh, so
            #: that the way to the tree the window is showing is always open.
            self._opened: set[str] = set()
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
            made.setToolTip("show what every folder of the open files holds whose name holds what "
                            "is typed, with the path it was found at (Ctrl+F puts the keyboard "
                            "here)")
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
            """List the open files, what is open inside them, and the current tree's branches."""
            self._forgotten()
            self._above_current()
            self._show(self._rows(), False)

        def _forgotten(self) -> None:
            """Forget the folders of a file that is no longer open: what was open in a file was
            that file's, and a closed file has nothing open in it."""
            files = {one.key for one in self.workbench.explorer.roots()}
            self._opened = {one for one in self._opened if one.partition(":")[0] in files}

        def _above_current(self) -> None:
            """Open every folder above the current tree: the reader can always see where they
            are, whether the tree was clicked, named by ``--tree``, put back by an undo, or
            restored by a session."""
            file_key, _, path = (self.workbench.current or "").partition(":")
            folders = path.split("/")[:-1]
            for at in range(1, len(folders) + 1):
                self._opened.add(f"{file_key}:" + "/".join(folders[:at]))

        def _rows(self) -> list[Row]:
            """Every row the column holds, in reading order: each open file, what is open
            inside it, and the current tree's branches under the tree they belong to.

            A file's own keys stand at the file's margin and one folder's contents are one
            indent deeper, so that a tree at the top level of a file is drawn exactly where it
            was before a file could be opened at all: what moved is only what is in a folder.
            """
            made: list[Row] = []
            for opened in self.workbench.explorer.roots():
                made.append(Row(opened))
                made.extend(self._below(opened.key, 0))
            return made

        def _below(self, key: str, depth: int) -> list[Row]:
            """What is under a row: what it holds, and under a folder that is open what that
            holds, one indent deeper - to any depth a file keeps its folders in.

            Only a folder indents what it holds. A tree's branches are drawn where the tree is,
            which is what the column looked like before a file could be opened at all: a file of
            one tree at its top level is drawn exactly as it was, and what moved is what is
            inside a folder.
            """
            made: list[Row] = []
            for child in self._children(key):
                made.append(Row(child, depth))
                if self._inside(child):
                    opened = child.kind in ("directory", "branch")
                    made.extend(self._below(child.key, depth + 1 if opened else depth))
            return made

        def _inside(self, item: Item) -> bool:
            """Whether a row shows what it holds: a folder the reader opened, a branch of sub-
            branches they opened, and the tree the window is showing."""
            if item.kind in ("directory", "branch") and item.expandable:
                return self.is_open(item.key)
            return item.kind == "tree" and item.key == self.workbench.current

        def _children(self, key: str) -> list[Item]:
            """One level of a file; a level that cannot be read holds nothing rather than raising,
            because the reader's own refusal is already in Messages."""
            try:
                return list(self.workbench.explorer.children(key))
            except (ROOTError, KeyError, ValueError):
                return []

        def _filtered(self, text: str) -> None:
            """The filter box: every row that matches in every folder of the open files, flat
            and each with its path, or the tree again when the box is empty."""
            wanted = str(text).strip().lower()
            self._show(self._found(wanted) if wanted else self._rows(), bool(wanted))

        def _found(self, wanted: str) -> list[Row]:
            """The rows a filter finds, each drawn with the path it was found at: a name on its
            own does not say which folder a file of folders kept it in."""
            try:
                matched = self.workbench.explorer.find(wanted)
            except (ROOTError, KeyError, ValueError):
                return []
            return [Row(one, 0, self._where(one)) for one in matched]

        def _where(self, item: Item) -> str:
            """Where a row was found, as a search shows it: the path inside its file."""
            return item.key.partition(":")[2] or item.name

        def _show(self, rows: list[Row], matched: bool) -> None:
            """Fill the list with ``rows``, queueing the sparklines of a tree's branches and
            none of them for a search, which is not a place to read a tree for a small picture."""
            here = self.list.currentItem()
            held = here.data(ITEM_ROLE).key if here is not None else ""
            self.list.clear()
            self._pending = []
            for row in rows:
                self._append(row)
                if not matched and row.item.kind == "branch":
                    self._pending.append(row.item)
            self._counted([one.item for one in rows])
            self._kept(held)
            self._schedule()

        def _kept(self, key: str) -> None:
            """Put the keyboard back on the row it was on: opening a folder rebuilds every row
            below it, and a reader walking the list with the arrow keys must not be sent back to
            the top for having opened one."""
            for at in range(self.list.count()):
                if self.list.item(at).data(ITEM_ROLE).key == key:
                    self.list.setCurrentRow(at)
                    return

        def _append(self, row: Row) -> None:
            """One row, with the picture of what kind of thing it is and its item kept in it."""
            item, made = row.item, widgets.QListWidgetItem()
            made.setData(ITEM_ROLE, item)
            made.setData(SECTION_ROLE, item.kind in ("file", "tree", "directory"))
            made.setData(DEPTH_ROLE, row.depth)
            made.setData(SHOWN_ROLE, row.label or self._labelled(item))
            said = "click to draw it" if item.plottable else "open it"
            made.setToolTip(f"{item.detail} · {said}" if item.detail else said)
            tall = SECTION_HEIGHT if item.kind in ("file", "tree", "directory") else ROW_HEIGHT
            made.setSizeHint(self._core.QSize(BRANCHES_WIDTH, tall))
            flags = self._core.Qt.ItemFlag.ItemIsEnabled | self._core.Qt.ItemFlag.ItemIsSelectable
            if item.kind == "branch":
                flags |= self._core.Qt.ItemFlag.ItemIsDragEnabled
            made.setFlags(flags)
            self.list.addItem(made)

        def _labelled(self, item: Item) -> str:
            """What a row reads: a folder's or a split object's disclosure mark and its name, and
            the name alone for everything else - a tree's or a leaf's name is a name and not a
            place."""
            if item.kind == "more":
                return item.name
            if item.kind in ("directory", "branch") and item.expandable:
                return f"{OPEN if self.is_open(item.key) else SHUT} {item.name}"
            return item.name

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

        def _visible_keys(self) -> set[str]:
            """Item keys currently inside the list's viewport, for prioritising sparklines."""
            rect = self.list.viewport().rect()
            top = self.list.indexAt(rect.topLeft()).row()
            if top < 0:
                return set()
            bottom = self.list.indexAt(rect.bottomLeft()).row()
            stop = self.list.count() if bottom < 0 else min(bottom + 1, self.list.count())
            return {
                self.list.item(row).data(ITEM_ROLE).key
                for row in range(top, stop)
            }

        def _next_pending(self) -> Item:
            """Pop the first visible pending branch, or the oldest pending branch."""
            visible = self._visible_keys()
            for idx, item in enumerate(self._pending):
                if item.key in visible:
                    return self._pending.pop(idx)
            return self._pending.pop(0)

        def _one_spark(self) -> None:
            """Read one branch's distribution and let the next turn read the next one."""
            if not self._pending:
                self.timer.stop()
                return
            item = self._next_pending()
            if item.key not in self._sparks:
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
            """One row pointed at: a folder or a branch with members under it opens or shuts, a
            branch that holds numbers is handed to the window, which owns the axes, and anything
            else a click opens - a tree, a histogram, a graph - is opened here.

            A branch with sub-branches is a row that opens exactly as a folder is, because a split
            object is a folder of columns: ROOT leaves the object itself holding nothing and keeps
            its members as the branches under it. A branch that is neither - an object written
            whole, a column of words - goes to the workbench, which answers in the file's terms.
            """
            if item.kind == "directory":
                self.toggle(item.key)
            elif item.kind == "branch" and item.plottable:
                for hear in self.on_pick:
                    hear(item, shift)
            elif item.kind == "branch" and item.expandable:
                self.toggle(item.key)
            elif item.kind in ("branch", "tree", "histogram", "graph", "object"):
                self.workbench.activate(item.key)

        # -- the folders, opened and shut --------------------------------------------------

        def is_open(self, key: str) -> bool:
            """Whether a folder is showing what it holds: what its disclosure mark says."""
            return key in self._opened

        def toggle(self, key: str) -> None:
            """A click on a folder: open it, or shut it when it is already open."""
            if self.is_open(key):
                self.shut(key)
                return
            self.open_folder(key)

        def open_folder(self, key: str) -> None:
            """Open a folder - or a branch whose members are the columns under it - and keep it
            open for as long as its file is: what Right and Enter on its row do, and one of the
            two things a click on it does."""
            if not self.is_open(key):
                self._opened.add(key)
                self.refresh()

        def shut(self, key: str) -> None:
            """Shut the folder a row is in, which is the row itself when it is a folder: what
            Left does, and the other thing a click on a folder does."""
            folder = self._folder_of(key)
            if folder is not None:
                self._opened.discard(folder)
                self.refresh()

        def _folder_of(self, key: str) -> str | None:
            """The nearest open folder - or opened branch - a row is in, itself when it is one.

            A row is shut with the one it came out of, and never with the whole file. A folder's
            keys carry the folder's path, so the folder above a row is a prefix of it; a split
            object's members are branches of their own and are named as the tree names them, so a
            member is found by asking each opened row what it holds.
            """
            if self.is_open(key):
                return key
            above = [one for one in self._opened if key.startswith(f"{one}/")]
            if above:
                return max(above, key=len)
            return next((one for one in sorted(self._opened) if self._holds(one, key)), None)

        def _holds(self, holder: str, key: str) -> bool:
            """Whether the row ``holder`` is the one whose contents the row ``key`` is among."""
            return any(child.key == key for child in self._children(holder))

        # -- the keyboard, which walks the same tree the mouse does -------------------------

        def open_row(self, made: Any) -> None:
            """Right or Enter on the row under the keyboard: a folder, or a branch of columns,
            lists what it holds, and anything else does what a click on it does."""
            item = made.data(ITEM_ROLE) if made is not None else None
            if item is None or item.kind in ("file", "more"):
                return
            if item.kind == "directory" or (item.kind == "branch" and item.expandable):
                self.open_folder(item.key)
                return
            self._picked(item)

        def shut_row(self, made: Any) -> None:
            """Left on the row under the keyboard: the folder it is in shuts, and a row that is
            in no open folder is already shut."""
            item = made.data(ITEM_ROLE) if made is not None else None
            if item is not None:
                self.shut(item.key)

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
