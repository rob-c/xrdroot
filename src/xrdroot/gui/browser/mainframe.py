"""``BrowserWindow``: ``TRootBrowser``'s frame - menus, three tab areas and a status bar.

The layout is ROOT's: a menu bar whose first menu is *Browser* and whose next
ones belong to the tab in front (a canvas brings *File Edit View Options
Tools*, the editor *File Edit Search Tools*), with *Help* on the right; a left
tab area holding *Files*; a right one of closable tabs; a bottom one holding
*Command*; and a status bar in four parts, sized 33, 10, 10 and 47 as ROOT's.
Positions are ROOT's too - 0 left, 1 right, 2 bottom - so the code driving the
window reads as ``TRootBrowser`` does.

A menu is described as data, a list of entries, so that the window builds every
menu one way and a test can find any entry by its label.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from ..window import qt_modules
from .qt import application, event_filter

__all__ = ["BrowserWindow", "Entry", "kBottom", "kLeft", "kRight"]

#: ROOT's tab positions: ``TRootBrowser::kLeft``, ``kRight`` and ``kBottom``.
kLeft, kRight, kBottom = 0, 1, 2

#: The bottom tabs' height, in pixels, as ``TRootBrowser``'s fixed-height frame has it.
BOTTOM_HEIGHT = 125

#: The status bar's parts, as percentages of its width, as ``TRootBrowser`` sets them.
STATUS_PARTS = (33, 10, 10, 47)

#: One menu entry: ``(label, shortcut, slot)`` (a ``None`` slot is shown disabled),
#: ``(label, shortcut, slot, checked)`` for one with a tick, ``(label, [entries])`` for a
#: submenu, or ``None`` for a separator.
Entry = (tuple[str, str, Callable[[], Any] | None] | tuple[str, str, Callable[[], Any], bool]
         | tuple[str, list[Any]] | None)  # fmt: skip


class BrowserWindow:
    """The browser's main frame, its tab areas, its menus and its status bar."""

    def __init__(self, title: str = "ROOT Object Browser", width: int = 800,
                 height: int = 500) -> None:  # fmt: skip
        application()
        core, _gui, widgets = qt_modules()
        self._core, self._widgets = core, widgets
        self.window = widgets.QMainWindow()
        self.window.setWindowTitle(str(title))
        self.window.resize(int(width), int(height))
        self.menubar = widgets.QMenuBar()
        self.menubar.setNativeMenuBar(False)
        self.window.setMenuBar(self.menubar)
        self.help_button = widgets.QToolButton()
        self.help_button.setText("Help")
        self.help_button.setAutoRaise(True)
        self.help_button.setPopupMode(widgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menubar.setCornerWidget(self.help_button)
        self.tabs = (self._tabs(False), self._tabs(True), self._tabs(False))
        self._lay_out(widgets, core)
        self.status = [widgets.QLabel("") for _ in STATUS_PARTS]
        for label, part in zip(self.status, STATUS_PARTS, strict=True):
            label.setFrameShape(widgets.QFrame.Shape.StyledPanel)
            self.window.statusBar().addWidget(label, part)
        self._browser_menu: list[Entry] = []
        self._tab_menus: list[tuple[str, list[Entry]]] = []
        #: Called with ``(position, index)`` when a tab is brought to the front.
        self.on_tab_selected: list[Callable[[int, int], None]] = []
        #: Called with the index of the right-hand tab whose close button was pressed.
        self.on_close_tab: list[Callable[[int], None]] = []
        #: Called when the window is closed by its window manager's button.
        self.on_close: list[Callable[[], None]] = []
        for position, tabs in enumerate(self.tabs):
            tabs.currentChanged.connect(self._selected(position))
        self.tabs[kRight].tabCloseRequested.connect(self._close_requested)
        self._filter = event_filter(self.window, self._event)
        self.closed = False

    def _tabs(self, closable: bool) -> Any:
        made = self._widgets.QTabWidget()
        made.setTabsClosable(closable)
        made.setDocumentMode(True)
        return made

    def _lay_out(self, widgets: Any, core: Any) -> None:
        """Left tabs beside a column of the right tabs over the bottom ones, each splittable."""
        across = widgets.QSplitter(core.Qt.Orientation.Horizontal)
        down = widgets.QSplitter(core.Qt.Orientation.Vertical)
        across.addWidget(self.tabs[kLeft])
        down.addWidget(self.tabs[kRight])
        down.addWidget(self.tabs[kBottom])
        across.addWidget(down)
        across.setSizes([250, 550])
        down.setSizes([360, 100])
        across.setStretchFactor(1, 1)
        down.setStretchFactor(0, 1)
        self.splitters = (across, down)
        self.window.setCentralWidget(across)

    # -- menus -------------------------------------------------------------------------

    def set_browser_menu(self, entries: list[Entry], help_entries: list[Entry]) -> None:
        """The *Browser* menu, which is always first, and the *Help* menu on the right."""
        self._browser_menu = list(entries)
        menu = self._widgets.QMenu(self.help_button)
        self.fill(menu, help_entries)
        self.help_button.setMenu(menu)
        self._rebuild()

    def set_tab_menus(self, menus: Sequence[tuple[str, list[Entry]]]) -> None:
        """The menus of the tab in front, shown after *Browser*, as ``SwitchMenus`` shows them."""
        self._tab_menus = list(menus)
        self._rebuild()

    def _rebuild(self) -> None:
        self.menubar.clear()
        self.fill(self.menubar.addMenu("&Browser"), self._browser_menu)
        for title, entries in self._tab_menus:
            self.fill(self.menubar.addMenu(title), entries)

    def fill(self, menu: Any, entries: list[Entry]) -> None:
        """Add ``entries`` to a Qt menu: actions, submenus and separators."""
        for entry in entries:
            if entry is None:
                menu.addSeparator()
            elif len(entry) == 2:
                self.fill(menu.addMenu(entry[0]), entry[1])
            else:
                self._action(menu, *entry)

    def _action(self, menu: Any, label: str, shortcut: str, slot: Any,
                checked: bool | None = None) -> None:  # fmt: skip
        action = menu.addAction(label)
        if checked is not None:
            action.setCheckable(True)
            action.setChecked(bool(checked))
        if shortcut:
            action.setShortcut(shortcut)
            action.setShortcutContext(self._core.Qt.ShortcutContext.WindowShortcut)
            self.window.addAction(action)
        if slot is None:
            action.setEnabled(False)
        else:
            action.triggered.connect(lambda *_: slot())

    def menu_titles(self) -> list[str]:
        """The menu bar's titles, in order, with *Help* last as the window shows it."""
        titles = [str(action.text()).replace("&", "") for action in self.menubar.actions()]
        return [*titles, "Help"]

    def find_action(self, *path: str) -> Any:
        """The action reached by menu titles and labels: ``find_action("Browser", "Clone")``."""
        actions = self.menubar.actions() if path[0] != "Help" else []
        found = self.help_button.menu().menuAction() if path[0] == "Help" else None
        for step in path:
            found = next((a for a in actions if str(a.text()).replace("&", "") == step), found)
            menu = found.menu() if found is not None else None
            actions = menu.actions() if menu is not None else []
        return found

    # -- tabs --------------------------------------------------------------------------

    def AddTab(self, position: int, widget: Any, title: str) -> int:
        """A new tab at ``position`` holding ``widget``; its index there."""
        return int(self.tabs[position].addTab(widget, str(title)))

    def GetNumberOfTabs(self, position: int) -> int:
        return int(self.tabs[position].count())

    def SetTab(self, position: int, index: int) -> None:
        if 0 <= index < self.tabs[position].count():
            self.tabs[position].setCurrentIndex(int(index))

    def GetCurrent(self, position: int) -> int:
        return int(self.tabs[position].currentIndex())

    def SetTabTitle(self, title: str, position: int, index: int) -> None:
        self.tabs[position].setTabText(int(index), str(title))

    def GetTabTitle(self, position: int, index: int) -> str:
        return str(self.tabs[position].tabText(int(index)))

    def RemoveTab(self, position: int, index: int) -> None:
        self.tabs[position].removeTab(int(index))

    def _selected(self, position: int) -> Callable[[int], None]:
        def told(index: int) -> None:
            for listener in list(self.on_tab_selected):
                listener(position, int(index))

        return told

    def _close_requested(self, index: int) -> None:
        for listener in list(self.on_close_tab):
            listener(int(index))

    # -- status, showing, closing --------------------------------------------------------

    def SetStatusText(self, text: Any, column: int = 0) -> None:
        """``SetStatusText(text, col)``: one of the four parts of the status bar."""
        if 0 <= column < len(self.status):
            self.status[column].setText(str(text or ""))

    def GetStatusText(self, column: int) -> str:
        return str(self.status[column].text())

    def show(self) -> None:
        """Map the window; the first time, the bottom tabs are given ROOT's fixed height."""
        first = not self.window.isVisible() and not getattr(self, "_shown", False)
        self.window.show()
        self.window.raise_()
        application().processEvents()
        if first:
            self._shown = True
            down = self.splitters[1]
            down.setSizes([max(down.height() - BOTTOM_HEIGHT, BOTTOM_HEIGHT), BOTTOM_HEIGHT])
            application().processEvents()

    def iconify(self) -> None:
        self.window.showMinimized()

    def is_visible(self) -> bool:
        return bool(self.window.isVisible())

    def grab(self, path: str) -> str:
        """The window's pixels written to ``path``, as ROOT's ``TImage::FromWindow`` takes them."""
        application().processEvents()
        self.window.grab().save(str(path))
        return str(path)

    def close(self) -> None:
        """Close the window from the program, without asking the listeners' leave."""
        self.closed = True
        self.window.close()

    def _event(self, event: Any) -> bool:
        if event.type() == self._core.QEvent.Type.Close and not self.closed:
            self.closed = True
            for listener in list(self.on_close):
                listener()
        return False
