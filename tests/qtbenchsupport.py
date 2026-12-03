"""What the workbench window's tests share: an offscreen Qt, a file to open, and a window.

The window is driven the way a person drives it - ``QTest`` presses, types and drags - so the
tests need the things a person has: an application to make widgets with (a process has one, and
Qt refuses a second), a file on disk, a place for the window's settings (a temporary one, never
the developer's own), and the promise that no window is left open for the next test to find.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QSettings, Qt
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


def shut(workbench: Any) -> None:
    """Close every file a workbench has open, so that no file is left for the next test.

    Closing the current file alone is not enough once a test has opened a second: the first is
    still open, and the garbage collector's closing of it arrives as a warning in the next test.
    """
    for opened in list(workbench.explorer.roots()):
        workbench.close_file(opened.key)


def close_windows() -> None:
    """Close every window the process has open, so the next test starts with no window.

    A window closes every one of its own files as it closes - see ``BenchWindow.shut`` - and
    nothing here reaches for the collector to finish the job: a collection in a teardown closes
    a file a test forgot and reports it as an unraisable exception in whichever test happens to
    be running, which hides a leak behind a warning instead of finding it.
    """
    for made in list(qt.OPEN):
        made.close()
    qt.OPEN.clear()
    pump(1)
    gone()


def gone() -> None:
    """Destroy every panel the tests built, while the application is still there to do it.

    ``close()`` alone hides a widget; the object lives on, and pytest keeps the fixture's
    reference until the session ends. PySide then destroys whatever is left at interpreter
    shutdown, after the ``QApplication`` has gone, and in an order nothing controls: a layout
    that is deleted before the widget it holds reaches a child that is no longer there. That is
    the ``QObject: shared QObject was deleted directly`` warning on the way past and a
    segmentation fault at exit on this Python and this PySide - and it is a real defect in the
    tests rather than a message to be silenced, because a panel the tests have finished with is
    a panel to destroy.

    Only the tops are closed: a widget with a parent goes when its parent goes, and reaching for
    one of those after its parent has been deleted is the very fault this is here to avoid.
    """
    widgets = sys.modules.get("PySide6.QtWidgets")
    running = None if widgets is None else widgets.QApplication.instance()
    if running is None:
        return
    for one in running.allWidgets():
        if one.parent() is None:
            one.deleteLater()
    running.sendPostedEvents(None, QEvent.Type.DeferredDelete)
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


def on_the_data(plot: Any, value: float) -> Any:
    """The point on the bar at ``value``: a click there is a click on the data.

    A click above the bars is a plain click, so a test that means the data has to land on the bar
    itself - which is the top of the bin's own bar, the pixel the pad picks a bin by.
    """
    from xrdroot.gui.qtbench.plot import frame_box, scales_for

    box = frame_box(plot.data, plot.width(), plot.height())
    xs, ys = scales_for(plot.data, box)
    bars = next(one for one in reversed(plot.data.bars) if one.style == "data")
    at = min(max(int(bars.edges.searchsorted(value, side="right")) - 1, 0),
             len(bars.values) - 1)  # fmt: skip
    return QPoint(round(xs.to_pixel(value)), round(ys.to_pixel(float(bars.values[at]))))


def row_of(window: Any, key: str) -> Any:
    """The Branches row standing for ``key``, or ``None`` when the column is not showing it."""
    from xrdroot.gui.qtbench.branches import ITEM_ROLE

    held = window.branches.list
    for at in range(held.count()):
        item = held.item(at)
        found = item.data(ITEM_ROLE)
        if found is not None and found.key == key:
            return item
    return None


def click_a_branch(window: Any, key: str) -> Any:
    """Click the Branches row for ``key``, as a reader does: scrolled to, then clicked.

    A row only has a place on the screen once its column has laid it out, so the row is scrolled
    into view before it is clicked and the click lands where the painted row is.
    """
    view = window.branches.list
    item = row_of(window, key)
    assert item is not None, f"{key} is not in the Branches column"
    index = view.indexFromItem(item)
    view.scrollToItem(item)
    pump()
    click(view.viewport(), view.visualRect(index).center())
    return index


#: The size a panel is given in a test of its own: the plot's preferred size and its margins.
PANE_SIZE = (900, 620)
