"""Qt as the browser reaches it: the application, the event loop, and one event filter.

Everything here is imported lazily and owns no widget. ``has_display`` is the
question ROOT asks before it opens a window - is there somewhere to open it -
and it is asked before Qt is, because Qt answers a missing display by aborting
the process rather than by saying no.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from ..window import qt_modules

__all__ = ["OPEN", "application", "busy", "event_filter", "has_display", "install_input_hook",
           "opened", "closed", "process_events", "run", "single_shot", "standard_icon",
           "wait_for_input"]  # fmt: skip

#: The windows open now; the event loop runs while there are any.
OPEN: list[Any] = []

#: The one ``QObject`` subclass the browser needs, made when first asked for.
_FILTER: list[Any] = []


def has_display() -> bool:
    """Whether a window could be opened here.

    A platform named in ``QT_QPA_PLATFORM`` is taken at its word - ``offscreen``
    is how a test or a headless machine has windows without a screen. macOS and
    Windows always have a window system; elsewhere there is one when X11 or
    Wayland says where it is.
    """
    if os.environ.get("QT_QPA_PLATFORM"):
        return True
    if sys.platform in ("darwin", "win32"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def application() -> Any:
    """The process's ``QApplication``, made if this is the first window."""
    widgets = qt_modules()[2]
    return widgets.QApplication.instance() or widgets.QApplication(sys.argv[:1])


def process_events() -> bool:
    """``gSystem->ProcessEvents()``: let open windows repaint and answer the mouse.

    A process that never opened a window has not imported Qt, and is not made to.
    """
    widgets = sys.modules.get("PySide6.QtWidgets")
    running = widgets.QApplication.instance() if widgets is not None else None
    if running is None:
        return False
    running.processEvents()
    return True


@contextmanager
def busy() -> Iterator[None]:
    """The watch cursor around a gesture that reads the tree: a fit, a plot, a file opening.

    A click on a large tree takes long enough that a window which kept its arrow cursor would
    look dead, and a second click would arrive before the first had answered. Qt's override
    cursor is a stack, so a gesture inside a gesture puts the arrow back one level at a time
    and never leaves the whole application pointing at a watch.
    """
    widgets = sys.modules.get("PySide6.QtWidgets")
    running = widgets.QApplication.instance() if widgets is not None else None
    if running is None:
        yield
        return
    core = sys.modules["PySide6.QtCore"]
    running.setOverrideCursor(core.Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        running.restoreOverrideCursor()


def run() -> int:
    """``TApplication::Run``: serve the windows until the last one closes."""
    if not OPEN:
        return 0
    app = application()
    code = int(app.exec())
    _drain(app)
    return code


def _drain(app: Any) -> None:
    """Flush deferred Qt widget deletions while ``QApplication`` is still alive."""
    import gc

    core = qt_modules()[0]
    gc.collect()
    core.QCoreApplication.sendPostedEvents(None, core.QEvent.Type.DeferredDelete)
    app.processEvents()


def opened(window: Any) -> None:
    """Note a window open, so that the loop serves it and the prompt keeps it alive."""
    if window not in OPEN:
        OPEN.append(window)
    install_input_hook()


def closed(window: Any) -> None:
    """Note a window gone; the loop stops with the last."""
    if window in OPEN:
        OPEN.remove(window)
    if not OPEN:
        widgets = sys.modules.get("PySide6.QtWidgets")
        running = widgets.QApplication.instance() if widgets is not None else None
        if running is not None:
            running.quit()


def single_shot(milliseconds: int, slot: Callable[[], Any]) -> None:
    """``TTimer::SingleShot``: ``slot`` called once, after ``milliseconds``, by the loop."""
    core = qt_modules()[0]
    core.QTimer.singleShot(int(milliseconds), slot)


#: How long the prompt waits between serving the windows, in seconds.
POLL = 0.02


def wait_for_input(ready: Callable[[], bool] | None = None) -> int:
    """Serve the windows until a line can be read: what the prompt does while it waits.

    ROOT's prompt keeps its windows alive while it waits for a line - a browser
    answers its mouse with the prompt showing. This is that wait, as Python's
    ``PyOS_InputHook`` asks for it: return as soon as ``ready`` says a line has come.
    """
    import time

    ready = ready or _stdin_ready
    while OPEN and not ready():
        process_events()
        time.sleep(POLL)
    return 0


def _stdin_ready() -> bool:
    import select

    try:
        return bool(select.select([sys.stdin], [], [], 0)[0])
    except (OSError, ValueError):
        return True


#: The input hook installed, kept so that it is not collected while Python holds it.
_HOOK: list[Any] = []


def install_input_hook() -> bool:
    """Have the terminal's prompt serve the windows while it waits, as ROOT's does.

    Python calls ``PyOS_InputHook`` while ``input()`` waits for a line, with or
    without readline; set to :func:`wait_for_input`, the browser stays live under
    ``xrdroot root`` and under ``python -i``. Whether it was installed now.
    """
    if _HOOK or not sys.stdin.isatty():
        return False
    import ctypes

    hook = ctypes.CFUNCTYPE(ctypes.c_int)(wait_for_input)
    ctypes.c_void_p.in_dll(ctypes.pythonapi, "PyOS_InputHook").value = ctypes.cast(
        hook, ctypes.c_void_p
    ).value
    _HOOK.append(hook)
    return True


def event_filter(watched: Any, handler: Callable[[Any], bool]) -> Any:
    """Watch ``watched``'s events with ``handler``, which says whether it took each one.

    Qt hands events to a ``QObject`` with an ``eventFilter``, so this is the one
    place the browser subclasses a Qt class; every widget is otherwise held, not
    inherited from, which keeps Qt out of import time.

    A method is held weakly. The widget outlives the Python object that made it
    by the moment it takes Qt to delete it, and the events of that moment must
    not reach an object already taken apart - nor keep it alive in a cycle.
    """
    if not _FILTER:
        core = qt_modules()[0]

        class Filter(core.QObject):  # type: ignore[misc, name-defined]
            """Hands each event to the Python function it was made with, while it lives."""

            def __init__(self, parent: Any, handler: Callable[[], Any]) -> None:
                super().__init__(parent)
                self._handler = handler

            def eventFilter(self, watched: Any, event: Any) -> bool:
                live = self._handler()
                return bool(live(event)) if live is not None else False

        _FILTER.append(Filter)
    import weakref

    held: Callable[[], Any] = (weakref.WeakMethod(handler) if hasattr(handler, "__self__")
                               else (lambda: handler))  # fmt: skip
    made = _FILTER[0](watched, held)
    watched.installEventFilter(made)
    return made


def standard_icon(name: str) -> Any:
    """One of Qt's own icons - ``SP_DialogSaveButton`` and friends - for a toolbar."""
    widgets = qt_modules()[2]
    style = application().style()
    return style.standardIcon(getattr(widgets.QStyle.StandardPixmap, name))
