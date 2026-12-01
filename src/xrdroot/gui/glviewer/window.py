"""A window of its own for the 3-D viewer: its view, and a menu bar given as data.

The stand-alone viewer is a main window whose centre is the view and whose menus
are given as the browser gives a tab's - ``(label, shortcut, slot[, checked])``,
``(label, [entries])`` for a submenu, ``None`` for a line - so the ROOT side says
what is in them and this side only builds them.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

__all__ = ["GLWindow", "fill_menu"]


def fill_menu(menu: Any, entries: Sequence[Any]) -> None:
    """Add ``entries`` to a Qt menu: actions - checkable when they say so - submenus, lines."""
    for entry in entries:
        if entry is None:
            menu.addSeparator()
        elif len(entry) == 2:
            fill_menu(menu.addMenu(entry[0]), entry[1])
        else:
            _action(menu, *entry)


def _action(menu: Any, label: str, shortcut: str, slot: Callable[[], Any],
            checked: bool | None = None) -> None:  # fmt: skip
    action = menu.addAction(label)
    if checked is not None:
        action.setCheckable(True)
        action.setChecked(bool(checked))
    if shortcut:
        action.setShortcut(shortcut)
    action.triggered.connect(lambda *_: slot())


class GLWindow:
    """The viewer's window: ``title``, ``width`` by ``height``, the view, and ``menus``."""

    def __init__(self, view: Any, title: str, width: int, height: int,
                 menus: Callable[[], Sequence[tuple[str, list[Any]]]]) -> None:  # fmt: skip
        from PySide6 import QtWidgets

        self.view, self._menus = view, menus
        self.window = QtWidgets.QMainWindow()
        self.window.setWindowTitle(title)
        self.window.setCentralWidget(view.widget)
        self.window.resize(int(width), int(height))
        self.rebuild_menus()

    def rebuild_menus(self) -> None:
        """The menu bar made again - its checkmarks from the viewer as it now is."""
        bar = self.window.menuBar()
        bar.clear()
        for title, entries in self._menus():
            fill_menu(bar.addMenu(title), entries)

    def show(self) -> None:
        self.window.show()
        self.window.raise_()

    def hide_menus(self, hidden: bool) -> None:
        self.window.menuBar().setVisible(not hidden)

    def close(self) -> None:
        import shiboken6

        if shiboken6.isValid(self.window):
            self.window.close()
