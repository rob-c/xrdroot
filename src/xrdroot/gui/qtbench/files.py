"""The Files dock: every open file as a tree, narrowed by a filter box, a click away from a plot.

The workbench lists a file's contents an item at a time (:class:`~xrdroot.gui.bench.explorer.
Explorer`), so this panel asks for one level only when that level is expanded: a file of a
thousand keys and a tree of five hundred branches are both one row until somebody looks inside
them. What a row says - the name, the type, the entry count, whether a click draws it - is the
explorer's own answer, and the panel adds nothing to it but a picture beside it.

A row is a :class:`_Node`: the item, the node above it and where it sits, and the nodes under it
once they have been read. Qt hands a model's private data back as the pointer it was given, so
the node travels as itself - which is what lets a row find its parent without searching, and
what keeps a level that has never been opened from being read at all.
"""

from __future__ import annotations

from typing import Any

from ...errors import ROOTError
from ..bench.explorer import Item
from ..bench.workbench import Workbench
from ..browser.icons import icon
from ..window import qt_modules

__all__ = ["FilesDock", "HEADINGS", "KIND_ICONS", "KEY_ROLE"]

#: The picture each kind of item is drawn with. The workbench's kinds are its own words for what
#: a file holds, and the pictures are the browser's: a tree looks like a tree in both windows.
KIND_ICONS: dict[str, str] = {
    "file": "rootdb",
    "directory": "folder",
    "tree": "tree",
    "branch": "branch",
    "histogram": "h1",
    "graph": "graph",
    "object": "doc",
}

#: The two columns: the name, and the one-line answer beside it.
HEADINGS = ("Name", "What it is")

#: The role an item's key is handed out under, so that a click on a row knows which item it is on
#: without the model being asked for its whole row again.
KEY_ROLE = 0x0100


class _Node:
    """One row of the Files panel: the item, the row above, its own place, and what is under it.

    ``children`` is ``None`` until somebody opens the row: a level nobody has opened is not the
    same as a level that was opened and holds nothing, and only the second one is a leaf.
    """

    __slots__ = ("children", "item", "parent", "row")

    def __init__(self, item: Item, parent: _Node | None = None, row: int = 0) -> None:
        self.item = item
        self.parent = parent
        self.row = row
        self.children: list[_Node] | None = None


def _model_class() -> Any:
    """The ``QAbstractItemModel`` behind the tree, built the first time a dock is made.

    Qt is imported where a widget is made and not at import, so that a process which only wants
    the workbench - a batch job, a test of the rules - never loads a window toolkit at all.
    """
    core, _gui, _widgets = qt_modules()

    class FilesModel(core.QAbstractItemModel):  # type: ignore[misc, name-defined]
        """The open files as rows, a level at a time: the explorer is asked on expanding."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self._workbench = workbench
            #: The open files' rows, made when the model is first asked for them.
            self._roots: list[_Node] | None = None
            #: What the filter box found, flat, or ``None`` when it is empty.
            self._filtered: list[_Node] | None = None

        # -- what the explorer has told us -------------------------------------------------

        def reload(self) -> None:
            """Forget every level and ask again, which is what opening or closing a file means."""
            self.beginResetModel()
            self._roots = None
            self._filtered = None
            self.endResetModel()

        def set_filter(self, text: str) -> None:
            """Show the items whose name holds ``text``, flat, or the files again when it is
            empty: a filter is a search, and a search has no shape of its own to expand."""
            wanted = str(text).strip()
            self.beginResetModel()
            self._roots = None
            self._filtered = None if not wanted else [
                _Node(item) for item in self._workbench.explorer.find(wanted)]
            self.endResetModel()

        def _rows(self, parent: Any) -> list[_Node]:
            """The rows under ``parent``: the filter's answer, the files, or a level's children."""
            if self._filtered is not None:
                return self._filtered if not parent.isValid() else []
            if not parent.isValid():
                return self._file_rows()
            node = self._node(parent)
            return [] if node is None or node.children is None else node.children

        def _file_rows(self) -> list[_Node]:
            """The open files as rows, made once: the list of what is open costs nothing."""
            if self._roots is None:
                self._roots = [_Node(item) for item in self._workbench.explorer.roots()]
            return self._roots

        def _node(self, index: Any) -> _Node | None:
            """The row an index stands for, or ``None`` for the index Qt passes about."""
            if not index.isValid():
                return None
            node: _Node | None = index.internalPointer()
            return node

        def _children_of(self, node: _Node) -> list[_Node]:
            """One level, asked of the explorer once and kept for as long as the model is."""
            if node.children is None:
                node.children = [_Node(item, node, row) for row, item in
                                 enumerate(self._explored(node.item.key))]  # fmt: skip
            return node.children

        def _explored(self, key: str) -> list[Item]:
            """What the explorer says is inside ``key``; a level that cannot be read holds
            nothing - the reader's own refusal is already in Messages, and a model that raised
            through Qt's paint would take the window down with it."""
            try:
                return self._workbench.explorer.children(key)
            except (ROOTError, KeyError, ValueError):
                return []

        def item_at(self, index: Any) -> Item | None:
            """The item a row is, or ``None`` for a row that is not there."""
            node = self._node(index)
            return None if node is None else node.item

        # -- what Qt asks of a model -------------------------------------------------------

        def index(self, row: int, column: int, parent: Any = None) -> Any:
            """The row at ``row`` under ``parent``, the row itself carried as the pointer."""
            holder = parent if parent is not None else core.QModelIndex()
            rows = self._rows(holder)
            if not 0 <= int(row) < len(rows):
                return core.QModelIndex()
            return self.createIndex(int(row), int(column), rows[int(row)])

        def parent(self, index: Any) -> Any:
            """The row above ``index``, which the row itself knows: no search, no level read."""
            node = self._node(index)
            if node is None or node.parent is None:
                return core.QModelIndex()
            return self.createIndex(node.parent.row, 0, node.parent)

        def rowCount(self, parent: Any = None) -> int:
            """How many rows are under ``parent``, which is none for a leaf."""
            holder = parent if parent is not None else core.QModelIndex()
            if holder.isValid() and int(holder.column()) > 0:
                return 0
            return len(self._rows(holder))

        def columnCount(self, parent: Any = None) -> int:
            """Two: the name and the one-line answer."""
            return len(HEADINGS)

        def data(self, index: Any, role: int = 0) -> Any:
            """One cell: the name with its picture, the detail beside it, and the item's key."""
            item = self.item_at(index)
            if item is None:
                return None
            return self._cell(item, int(index.column()), role)

        def _cell(self, item: Item, column: int, role: int) -> Any:
            """What one column of one item says under one role."""
            if role == KEY_ROLE:
                return item.key
            if role == core.Qt.ItemDataRole.ToolTipRole:
                return f"{item.detail} · {'click to draw it' if item.plottable else 'open it'}"
            if column == 0:
                return self._named(item, role)
            return item.detail if role == core.Qt.ItemDataRole.DisplayRole else None

        def _named(self, item: Item, role: int) -> Any:
            """The first column: the name, and the picture that says what kind of thing it is."""
            if role == core.Qt.ItemDataRole.DecorationRole:
                return icon(KIND_ICONS.get(item.kind, "doc"))
            if role == core.Qt.ItemDataRole.DisplayRole:
                return item.name
            return None

        def headerData(self, section: int, orientation: Any, role: int = 0) -> Any:
            """The two column headings across, and nothing down: a tree has no row numbers."""
            if role != core.Qt.ItemDataRole.DisplayRole:
                return None
            if orientation != core.Qt.Orientation.Horizontal:
                return None
            return HEADINGS[int(section)] if 0 <= int(section) < len(HEADINGS) else None

        def flags(self, index: Any) -> Any:
            """A row is there to be clicked; nothing here is dragged, dropped or retyped."""
            return core.Qt.ItemFlag.ItemIsEnabled | core.Qt.ItemFlag.ItemIsSelectable

        def hasChildren(self, parent: Any = None) -> bool:
            """Whether the triangle beside a row opens something: the explorer says so at once,
            from the item's kind, without the level being read. A filtered list is flat, so no
            row of it offers anything to open."""
            holder = parent if parent is not None else core.QModelIndex()
            if self._filtered is not None:
                return False
            if not holder.isValid():
                return bool(self._file_rows())
            node = self._node(holder)
            return bool(node is not None and node.item.expandable)

        def canFetchMore(self, parent: Any = None) -> bool:
            """Whether a level is there to be asked for and has not been yet."""
            holder = parent if parent is not None else core.QModelIndex()
            if self._filtered is not None or not holder.isValid():
                return False
            node = self._node(holder)
            return bool(node is not None and node.item.expandable and node.children is None)

        def fetchMore(self, parent: Any = None) -> None:
            """Read one level from the file, now that somebody has opened it."""
            holder = parent if parent is not None else core.QModelIndex()
            node = self._node(holder)
            if node is None or not node.item.expandable:
                return
            rows = self._children_of(node)
            if not rows:
                return
            self.beginInsertRows(holder, 0, len(rows) - 1)
            self.endInsertRows()

    return FilesModel


def _dock_class() -> Any:
    """The dock's ``QWidget``, built the first time one is made."""
    core, _gui, widgets = qt_modules()

    class FilesDock(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The filter box and the tree: a click draws a branch, a double click opens a tree."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.workbench = workbench
            self._core = core
            self.model = FilesModel(workbench)
            self.filter = widgets.QLineEdit()
            self.filter.setPlaceholderText("filter…")
            self.filter.setClearButtonEnabled(True)
            self.view = widgets.QTreeView()
            self.view.setModel(self.model)
            self.view.setHeaderHidden(False)
            self.view.setUniformRowHeights(True)
            self.view.header().setStretchLastSection(True)
            self.view.setColumnWidth(0, 220)
            layout = widgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self.filter)
            layout.addWidget(self.view)
            self.filter.textChanged.connect(self._filtered)
            self.view.clicked.connect(self._clicked)
            self.view.doubleClicked.connect(self._doubled)

        def refresh(self) -> None:
            """Show the files as they are now: what is open, and nothing of what was closed."""
            self.model.reload()
            self.view.expandToDepth(0)

        def _filtered(self, text: str) -> None:
            """The filter box: a flat list of what matches, or the files when it is empty."""
            self.model.set_filter(text)
            if text.strip():
                self.view.expandAll()
            else:
                self.view.expandToDepth(0)

        def _clicked(self, index: Any) -> None:
            """One click on something a picture can be made of draws it, and nothing else."""
            item = self.model.item_at(index)
            if item is not None and item.plottable:
                self.workbench.activate(item.key)

        def _doubled(self, index: Any) -> None:
            """A double click on a tree makes it the tree the plot and the studies read."""
            item = self.model.item_at(index)
            if item is not None and item.kind == "tree":
                self.workbench.activate(item.key)

    return FilesDock


_MODEL: list[Any] = []
_DOCK: list[Any] = []


def FilesModel(workbench: Workbench) -> Any:
    """The model over one workbench's open files, its class built on the first call."""
    if not _MODEL:
        _MODEL.append(_model_class())
    return _MODEL[0](workbench)


def FilesDock(workbench: Workbench) -> Any:
    """The Files dock over one workbench, its class built on the first call."""
    if not _DOCK:
        _DOCK.append(_dock_class())
    return _DOCK[0](workbench)
