"""How the viewer's page and Python hear each other, and how Python waits for the page.

The page writes each event to its console as ``xrd:`` and a JSON object; a
``QWebEnginePage`` that overrides ``javaScriptConsoleMessage`` hears every line, so
that is the whole channel from page to Python - no web channel, no server. The page
is held by Qt and the view by the program, so the page holds its listener weakly:
a strong reference back would make a cycle Qt's ownership cannot see, which is
what crashed the browser's own event filter before it was made weak.
"""

from __future__ import annotations

import json
import time
import weakref
from collections.abc import Callable
from typing import Any

__all__ = ["PREFIX", "page_class", "wait_until", "parsed"]

#: What starts each line the page writes for Python, before the JSON of the event.
PREFIX = "xrd:"

#: The page class, made once: Qt's class can only be subclassed once its module is loaded.
_PAGE: list[Any] = []


def _nothing() -> None:
    """What a silenced page hears its listener say: nothing at all."""


def parsed(message: str) -> dict[str, Any] | None:
    """The event a console line carries, or ``None`` for any other line the page writes."""
    if not message.startswith(PREFIX):
        return None
    try:
        event = json.loads(message[len(PREFIX):])
    except ValueError:
        return None
    return event if isinstance(event, dict) else None


def page_class() -> Any:
    """A ``QWebEnginePage`` whose console lines go to the listener it is given."""
    if not _PAGE:
        from PySide6.QtWebEngineCore import QWebEnginePage

        class ViewerPage(QWebEnginePage):
            """The viewer's page, telling its listener each event the script writes."""

            def __init__(self, listener: Callable[[dict[str, Any]], None], parent: Any,
                         profile: Any = None) -> None:  # fmt: skip
                # a profile of its own is a process of its own: a page made again to replace
                # one whose WebGL context wedged cannot be the wedged one's sibling.
                if profile is None:
                    super().__init__(parent)
                else:
                    super().__init__(profile, parent)
                self._listener: Callable[[], Any] = weakref.WeakMethod(listener)

            def silence(self) -> None:
                """Stop hearing this page: the viewer has replaced it, so it has nothing to
                say - and what it did say arrived after the page that replaced it began."""
                self._listener = _nothing

            def javaScriptConsoleMessage(self, level: Any, message: str, line: int,
                                         source: str) -> None:  # fmt: skip
                event = parsed(message)
                listener = self._listener()
                if event is not None and listener is not None:
                    listener(event)

        _PAGE.append(ViewerPage)
    return _PAGE[0]


def wait_until(ready: Callable[[], bool], timeout: float = 30.0) -> bool:
    """Run Qt's events until ``ready()`` says so, or ``timeout`` seconds pass."""
    from ..browser.qt import process_events

    deadline = time.monotonic() + timeout
    while not ready():
        if time.monotonic() > deadline:
            return False
        process_events()
        time.sleep(0.005)
    return True
