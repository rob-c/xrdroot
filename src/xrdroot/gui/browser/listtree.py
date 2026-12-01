"""``ListTree``: ROOT's ``TGListTree`` as the browser uses it, over a ``QTreeWidget``.

``TGFileBrowser`` is written against a list tree it can add an item to under a
parent, find a child of by name or by the object it stands for, open, highlight,
sort and empty. This is that surface with ROOT's method names, so the browsing
logic reads as ROOT's does, and Qt's tree underneath does the drawing, the
scrolling and the mouse. An item is a small Python object beside Qt's own, since
what an item stands for - a key, a directory, a string - is any object at all
and is kept as it is, not copied into Qt.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..window import qt_modules

__all__ = ["ListTree", "ListTreeItem"]

#: ROOT's mouse buttons, as ``Clicked`` and ``DoubleClicked`` report them.
kButton1, kButton3 = 1, 3


class ListTreeItem:
    """``TGListTreeItem``: one entry - its text, its picture, and what it stands for."""

    def __init__(self, tree: ListTree, qt_item: Any, text: str, userdata: Any,
                 checkbox: bool) -> None:  # fmt: skip
        self._tree = tree
        self.qt = qt_item
        self._text = text
        self._userdata = userdata
        self._checkbox = checkbox
        self._parent: ListTreeItem | None = None
        self._children: list[ListTreeItem] = []
        #: The first child of each name: a directory of a hundred thousand files is filled
        #: one ``FindChildByName`` per file, so the question is answered without a search.
        self._named: dict[str, ListTreeItem] = {}
        self._tip = ""
        self._dnd = False
        self._pictures: tuple[Any, Any] = (None, None)
        self._checked = False

    def GetText(self) -> str:
        return self._text

    def Rename(self, text: Any) -> None:
        """``Rename``: the text shown, which a grouped run of keys changes as it grows."""
        self._text = str(text)
        self.qt.setText(0, self._text)
        self._tree._reindex(self._parent)

    def GetParent(self) -> ListTreeItem | None:
        return self._parent

    def GetFirstChild(self) -> ListTreeItem | None:
        return self._children[0] if self._children else None

    def GetNextSibling(self) -> ListTreeItem | None:
        """The entry below this one under the same parent, or among the top entries."""
        beside = self._tree._children_of(self._parent)
        at = beside.index(self) + 1
        return beside[at] if at < len(beside) else None

    def GetUserData(self) -> Any:
        return self._userdata

    def SetUserData(self, userdata: Any, own: bool = False) -> None:
        """``SetUserData``: what the entry stands for; Python owns it either way."""
        del own
        self._userdata = userdata

    def IsOpen(self) -> bool:
        return bool(self.qt.isExpanded())

    def SetOpen(self, opened: bool = True) -> None:
        self.qt.setExpanded(bool(opened))

    def IsActive(self) -> bool:
        return bool(self.qt.isSelected())

    def SetActive(self, active: bool = True) -> None:
        self.qt.setSelected(bool(active))

    def SetTipText(self, text: Any) -> None:
        self._tip = str(text or "")
        self.qt.setToolTip(0, self._tip)

    def GetTipText(self) -> str:
        return self._tip

    def SetPictures(self, opened: Any, closed: Any = None) -> None:
        """``SetPictures``: the pictures shown open and closed, as a folder's open and shut."""
        self._pictures = (opened, closed if closed is not None else opened)
        self.show_picture()

    def show_picture(self) -> None:
        """The picture of the state the entry is in."""
        opened, closed = self._pictures
        if closed is not None:
            self.qt.setIcon(0, opened if self.IsOpen() else closed)

    def HasCheckBox(self) -> bool:
        return self._checkbox

    def IsChecked(self) -> bool:
        core = qt_modules()[0]
        return bool(self._checkbox and self.qt.checkState(0) == core.Qt.CheckState.Checked)

    def SetDNDSource(self, on: bool = True) -> None:
        """``SetDNDSource``: whether the entry may be dragged; kept, and not yet acted on."""
        self._dnd = bool(on)

    def IsDNDSource(self) -> bool:
        return self._dnd

    def __repr__(self) -> str:
        return f"<ListTreeItem {self._text!r}>"


class ListTree:
    """``TGListTree``: the entries, and the clicks on them handed to whoever listens."""

    def __init__(self) -> None:
        core, _gui, widgets = qt_modules()
        self._core = core
        self._widgets = widgets
        self.widget = widgets.QTreeWidget()
        self.widget.setHeaderHidden(True)
        self.widget.setExpandsOnDoubleClick(False)
        self.widget.setContextMenuPolicy(core.Qt.ContextMenuPolicy.CustomContextMenu)
        self.widget.setRootIsDecorated(True)
        # Every row is one line of text and a sixteen-pixel picture: telling Qt so spares
        # it measuring each of a large directory's rows to scroll to the one shown.
        self.widget.setUniformRowHeights(True)
        self._top: list[ListTreeItem] = []
        self._top_named: dict[str, ListTreeItem] = {}
        self._items: dict[int, ListTreeItem] = {}
        self._filling = False
        #: ``Clicked(item, button, x, y)``, ``DoubleClicked(item, button)``, ``Checked(obj, on)``.
        self.on_clicked: list[Callable[[ListTreeItem, int, int, int], None]] = []
        self.on_double_clicked: list[Callable[[ListTreeItem, int], None]] = []
        self.on_checked: list[Callable[[Any, bool], None]] = []
        self.widget.itemClicked.connect(self._clicked)
        self.widget.itemDoubleClicked.connect(self._double_clicked)
        self.widget.customContextMenuRequested.connect(self._context)
        self.widget.itemChanged.connect(self._changed)
        self.widget.itemExpanded.connect(self._turned)
        self.widget.itemCollapsed.connect(self._turned)

    # -- Qt's signals, as ROOT's -----------------------------------------------------

    def item_of(self, qt_item: Any) -> ListTreeItem | None:
        """The entry a Qt item belongs to."""
        return None if qt_item is None else self._items.get(id(qt_item))

    def _clicked(self, qt_item: Any, _column: int = 0) -> None:
        item = self._items[id(qt_item)]
        for listener in list(self.on_clicked):
            listener(item, kButton1, 0, 0)

    def _context(self, where: Any) -> None:
        """A right click: ROOT's third button, with where on the screen a menu would open."""
        item = self.item_of(self.widget.itemAt(where))
        if item is None:
            return
        self.widget.setCurrentItem(item.qt)
        spot = self.widget.viewport().mapToGlobal(where)
        for listener in list(self.on_clicked):
            listener(item, kButton3, int(spot.x()), int(spot.y()))

    def _double_clicked(self, qt_item: Any, _column: int = 0) -> None:
        """A double click: the listeners fill the entry, then it opens or closes as ROOT's does."""
        item = self._items[id(qt_item)]
        was_open = item.IsOpen()
        for listener in list(self.on_double_clicked):
            listener(item, kButton1)
        if id(qt_item) in self._items and item._children:
            item.SetOpen(not was_open)

    def _turned(self, qt_item: Any) -> None:
        """An entry opened or closed: its picture changed to say so."""
        self._items[id(qt_item)].show_picture()

    def _changed(self, qt_item: Any, _column: int = 0) -> None:
        """An entry changed: its listeners told when that was its tick, turned by a person.

        Qt says an item changed for its tip or its picture too, so the tick is compared
        with the one last known, and only a real turn is heard.
        """
        item = self._items.get(id(qt_item))
        if item is None or self._filling or not item.HasCheckBox():
            return
        if item.IsChecked() == item._checked:
            return
        item._checked = item.IsChecked()
        for listener in list(self.on_checked):
            listener(item.GetUserData(), item._checked)

    # -- building --------------------------------------------------------------------

    def AddItem(self, parent: ListTreeItem | None, text: Any, userdata: Any = None,
                picture: Any = None, checkbox: bool = False,
                closed: Any = None) -> ListTreeItem:  # fmt: skip
        """``AddItem(parent, string, userData, open, closed, checkbox)``: one more entry.

        ``picture`` is the open picture, and the closed one too unless ``closed`` says.
        """
        self._filling = True
        qt_item = self._widgets.QTreeWidgetItem([str(text)])
        item = ListTreeItem(self, qt_item, str(text), userdata, bool(checkbox))
        self._items[id(qt_item)] = item
        if parent is None:
            self._top.append(item)
            self.widget.addTopLevelItem(qt_item)
        else:
            item._parent = parent
            parent._children.append(item)
            parent.qt.addChild(qt_item)
        self._names_of(parent).setdefault(item.GetText(), item)
        if picture is not None:
            item.SetPictures(picture, closed)
        if checkbox:
            qt_item.setCheckState(0, self._core.Qt.CheckState.Unchecked)
        self._filling = False
        return item

    def _forget(self, item: ListTreeItem) -> None:
        for child in item._children:
            self._forget(child)
        item._children = []
        item._named = {}
        self._items.pop(id(item.qt), None)

    def _names_of(self, parent: ListTreeItem | None) -> dict[str, ListTreeItem]:
        return self._top_named if parent is None else parent._named

    def _reindex(self, parent: ListTreeItem | None) -> None:
        """The index of names under ``parent`` made again, after a child left or was renamed."""
        names = self._names_of(parent)
        names.clear()
        for child in self._children_of(parent):
            names.setdefault(child.GetText(), child)

    def DeleteItem(self, item: ListTreeItem) -> None:
        """``DeleteItem``: the entry and everything under it, gone."""
        self._forget(item)
        if item._parent is None:
            self._top.remove(item)
            self.widget.takeTopLevelItem(self.widget.indexOfTopLevelItem(item.qt))
        else:
            item._parent._children.remove(item)
            item._parent.qt.removeChild(item.qt)
        self._reindex(item._parent)

    def DeleteChildren(self, item: ListTreeItem) -> None:
        """``DeleteChildren``: everything under the entry gone at once, however much it is."""
        for child in item._children:
            self._forget(child)
        item._children = []
        item._named = {}
        item.qt.takeChildren()

    def RecursiveDeleteItem(self, item: ListTreeItem | None, userdata: Any) -> int:
        """``RecursiveDeleteItem``: every entry under ``item`` that stands for ``userdata``."""
        gone = 0
        for child in list(self._children_of(item)):
            if child.GetUserData() is userdata:
                self.DeleteItem(child)
                gone += 1
            else:
                gone += self.RecursiveDeleteItem(child, userdata)
        return gone

    # -- finding ---------------------------------------------------------------------

    def _children_of(self, item: ListTreeItem | None) -> list[ListTreeItem]:
        return self._top if item is None else item._children

    def GetFirstItem(self) -> ListTreeItem | None:
        return self._top[0] if self._top else None

    def top_items(self) -> list[ListTreeItem]:
        """The entries at the top level, in order."""
        return list(self._top)

    def FindChildByName(self, item: ListTreeItem | None, name: Any) -> ListTreeItem | None:
        return self._names_of(item).get(str(name))

    def FindChildByData(self, item: ListTreeItem | None, userdata: Any) -> ListTreeItem | None:
        return next((c for c in self._children_of(item) if c.GetUserData() is userdata), None)

    def FindItemByObj(self, item: ListTreeItem | None, userdata: Any) -> ListTreeItem | None:
        """``FindItemByObj``: the first entry at or after ``item``, or beneath, for an object."""
        if item is None:
            return None
        beside = self._children_of(item.GetParent())
        for sibling in beside[beside.index(item):]:
            found = self._find_in(sibling, userdata)
            if found is not None:
                return found
        return None

    def _find_in(self, item: ListTreeItem, userdata: Any) -> ListTreeItem | None:
        """``item`` itself, or the first entry beneath it, standing for ``userdata``."""
        if item.GetUserData() is userdata:
            return item
        for child in item._children:
            found = self._find_in(child, userdata)
            if found is not None:
                return found
        return None

    def GetPathnameFromItem(self, item: ListTreeItem) -> str:
        """``GetPathnameFromItem``: the texts from the top down, each after a slash."""
        parts: list[str] = []
        walked: ListTreeItem | None = item
        while walked is not None:
            parts.append(walked.GetText())
            walked = walked.GetParent()
        return "/" + "/".join(reversed(parts))

    # -- state -----------------------------------------------------------------------

    def OpenItem(self, item: ListTreeItem) -> None:
        item.SetOpen(True)

    def CloseItem(self, item: ListTreeItem) -> None:
        item.SetOpen(False)

    def HighlightItem(self, item: ListTreeItem | None, *_state: Any) -> None:
        """``HighlightItem``: the entry shown as the one being looked at."""
        if item is not None:
            self.widget.setCurrentItem(item.qt)

    def ClearHighlighted(self) -> None:
        self.widget.clearSelection()

    def GetSelected(self) -> ListTreeItem | None:
        return self.item_of(self.widget.currentItem())

    def SetSelected(self, item: ListTreeItem | None) -> None:
        self.HighlightItem(item)

    def SortChildren(self, item: ListTreeItem) -> None:
        """``SortChildren``: the entries under ``item`` in alphabetical order."""
        item._children.sort(key=lambda child: child.GetText())
        item.qt.sortChildren(0, self._core.Qt.SortOrder.AscendingOrder)

    def CheckItem(self, item: ListTreeItem, check: bool = True) -> None:
        """``CheckItem``: the checkbox set, without telling the listeners a person did it."""
        self._filling = True
        item._checkbox = True
        item._checked = bool(check)
        state = self._core.Qt.CheckState
        item.qt.setCheckState(0, state.Checked if check else state.Unchecked)
        self._filling = False

    def RemoveCheckBox(self, item: ListTreeItem) -> None:
        """The checkbox taken off an entry, as ``TGListTreeItem``'s is by a null picture."""
        self._filling = True
        item._checkbox = False
        item.qt.setData(0, self._core.Qt.ItemDataRole.CheckStateRole, None)
        self._filling = False

    def SetToolTipItem(self, item: ListTreeItem | None, text: Any) -> None:
        if item is not None:
            item.SetTipText(text)

    def AdjustPosition(self, item: ListTreeItem | None) -> None:
        """``AdjustPosition``: scroll so that the entry can be seen."""
        if item is not None:
            self.widget.scrollToItem(item.qt)

    def ClearViewPort(self) -> None:
        """``ClearViewPort``: ROOT repaints the tree by hand; Qt has already been told to."""
        self.widget.viewport().update()
