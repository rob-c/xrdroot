"""What the workbench window's tests share: an offscreen Qt, a file to open, and a window.

The window is driven the way a person drives it - ``QTest`` presses, types and drags - so the
tests need the things a person has: an application to make widgets with (a process has one, and
Qt refuses a second), a file on disk, a place for the window's settings (a temporary one, never
the developer's own), and the promise that no window is left open for the next test to find.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest

from xrdroot.gui import qtbench
from xrdroot.gui.bench import _demo
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import window as bench_window

#: The tree the demo file holds, its key in the Files panel, and the mass branch inside it.
DEMO_MASS = "demo.root:events/m"

#: The range a peak is found in the demo file: wide enough that its background is fitted too.
PEAK = (4.4, 5.6)

#: Where the demo's peak stands, for the half-width a drag over it starts and ends at.
MIDDLE = 5.0


def pump(times: int = 4) -> None:
    """Let Qt deliver what is queued: timers, repaints, layouts."""
    for _ in range(times):
        qt.process_events()
        time.sleep(0.005)


def demo_file(folder: Path) -> Path:
    """The demo file, written into ``folder`` as the welcome page would write it."""
    return Path(_demo.write_demo(folder))


def settings_at(folder: Path) -> Any:
    """A ``QSettings`` of this window's own, kept inside ``folder`` and not the user's home.

    Both halves matter: ``setPath`` sends every settings object of the process somewhere
    temporary, so a window that reaches for the ordinary one in a test cannot write to a real
    profile either.
    """
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(folder))
    return QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                     bench_window.ORGANISATION, bench_window.APPLICATION)  # fmt: skip


def opened(settings: Any, paths: Any = (), tree: str | None = None,
           session: str | None = None) -> Any:  # fmt: skip
    """A window opened over ``paths`` - what ``xrdroot view`` opens - and shown."""
    return qtbench.open_window(paths=list(paths), tree=tree, session=session, settings=settings)


def close_windows() -> None:
    """Close every window the process has open, and let go of the files they had, so the next
    test starts with no window and with nothing open."""
    for made in list(qt.OPEN):
        made.close()
        made.workbench.close_file()
    qt.OPEN.clear()
    pump(1)


def click(widget: Any, where: Any, button: Any = None) -> None:
    """One click at a point in a widget, delivered the way a mouse delivers it."""
    QTest.mouseClick(widget, button or Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, where)  # fmt: skip
    pump(2)


def drag(widget: Any, start: Any, end: Any) -> None:
    """A drag from one point to another: a press, two moves and a release, as a hand does."""
    QTest.mousePress(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    middle = QPoint((start.x() + end.x()) // 2, (start.y() + end.y()) // 2)
    QTest.mouseMove(widget, middle)
    QTest.mouseMove(widget, end)
    QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
    pump(2)


def frame_middle(plot: Any, low: float, high: float) -> tuple[Any, Any]:
    """Two points across the plot's frame, at the two values given: where a drag would land."""
    from xrdroot.gui.qtbench.plot import frame_box, scales_for

    box = frame_box(plot.data, plot.width(), plot.height())
    xs, _ys = scales_for(plot.data, box)
    middle = box.top + box.height() / 2
    return (QPoint(round(xs.to_pixel(low)), round(middle)),
            QPoint(round(xs.to_pixel(high)), round(middle)))


def index_of(model: Any, key: str, parent: Any = None) -> Any:
    """The row standing for ``key``, opening levels on the way down until it is found.

    A Files model is lazy, so the row may not exist yet: every level on the way is fetched the
    way expanding it would fetch it, which is what makes finding a branch a test of the laziness.
    """
    for row in range(model.rowCount(parent)):
        index = model.index(row, 0, parent)
        item = model.item_at(index)
        if item is not None and item.key == key:
            return index
        if item is not None and item.expandable:
            if model.canFetchMore(index):
                model.fetchMore(index)
            found = index_of(model, key, index)
            if found is not None:
                return found
    return None


def click_a_branch(window: Any, key: str) -> Any:
    """Click the Files row for ``key``: the tree is opened down to it and scrolled into view.

    A Files row only has a place on the screen once the levels above it are expanded, so the
    tree is expanded as a reader would expand it and the row is scrolled to before it is clicked.
    """
    view = window.files.view
    view.expandAll()
    index = index_of(window.files.model, key)
    assert index is not None, f"{key} is not in the Files panel"
    view.scrollTo(index)
    pump()
    click(view.viewport(), view.visualRect(index).center())
    return index


#: The size a panel is given in a test of its own: the plot's preferred size and its margins.
PANE_SIZE = (900, 620)
