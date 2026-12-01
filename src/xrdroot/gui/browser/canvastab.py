"""``CanvasTab``: a tab showing a pad, painted by the batch renderer, live as the pad changes.

ROOT embeds a ``TRootCanvas`` in the browser's right-hand tab. Here the pad is
painted by the same renderer ``SaveAs`` uses, at the size of the tab, so the
picture in the window and the picture a macro saves are one picture. Whoever
makes the tab hands it a function from a size to PNG bytes; the tab asks again
when it is resized or told to refresh, and reports the mouse - where it moved,
where it was right-clicked, where the left button dragged it - for the status
bar, the context menu, and turning a 3-D view round.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..window import qt_modules
from .qt import event_filter

__all__ = ["CanvasTab"]

#: How long a resize settles before the pad is drawn again at the new size, in milliseconds.
SETTLE_MS = 120


class CanvasTab:
    """A pad's picture in a tab, redrawn on demand, and the mouse over it reported."""

    def __init__(self, render: Callable[[int, int], bytes], name: str = "") -> None:
        core, _gui, widgets = qt_modules()
        self._core = core
        self.name = str(name)
        self._render = render
        self.widget = widgets.QLabel()
        self.widget.setAlignment(core.Qt.AlignmentFlag.AlignLeft | core.Qt.AlignmentFlag.AlignTop)
        self.widget.setMinimumSize(40, 40)
        self.widget.setSizePolicy(widgets.QSizePolicy.Policy.Ignored,
                                  widgets.QSizePolicy.Policy.Ignored)  # fmt: skip
        self.widget.setMouseTracking(True)
        self.widget.setStyleSheet("background: white;")
        self._timer = core.QTimer(self.widget)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SETTLE_MS)
        self._timer.timeout.connect(self.refresh)
        self._drawn_size = (0, 0)
        #: ``(px, py)`` as the mouse moves over the pad, and ``(-1, -1)`` when it leaves.
        self.on_motion: list[Callable[[int, int], None]] = []
        #: ``(px, py, screen_x, screen_y)`` for a right click.
        self.on_context: list[Callable[[int, int, int, int], None]] = []
        #: ``(phase, px, py)`` as the left button drags: ``"start"``, ``"move"``, ``"end"``.
        self.on_drag: list[Callable[[str, int, int], None]] = []
        types = core.QEvent.Type
        self._handlers: dict[Any, Callable[[Any], bool]] = {
            types.Resize: self._resized, types.MouseMove: self._moved, types.Leave: self._left,
            types.MouseButtonPress: self._pressed, types.MouseButtonRelease: self._released,
        }  # fmt: skip
        self._filter = event_filter(self.widget, self._event)

    def size(self) -> tuple[int, int]:
        """The pad's size in pixels: the tab's, less nothing."""
        return int(self.widget.width()), int(self.widget.height())

    def refresh(self) -> None:
        """Draw the pad again at the tab's size."""
        gui = qt_modules()[1]
        width, height = self.size()
        image = gui.QImage.fromData(self._render(width, height))
        self.widget.setPixmap(gui.QPixmap.fromImage(image))
        self._drawn_size = (width, height)

    def drawn_size(self) -> tuple[int, int]:
        """The size the picture showing was drawn at."""
        return self._drawn_size

    def _event(self, event: Any) -> bool:
        handler = self._handlers.get(event.type())
        return handler(event) if handler is not None else False

    def _resized(self, _event: Any) -> bool:
        self._timer.start()
        return False

    def _moved(self, event: Any) -> bool:
        px, py = int(event.position().x()), int(event.position().y())
        self._tell_motion(px, py)
        if event.buttons() & self._core.Qt.MouseButton.LeftButton:
            self._tell_drag("move", px, py)
        return False

    def _left(self, _event: Any) -> bool:
        self._tell_motion(-1, -1)
        return False

    def _pressed(self, event: Any) -> bool:
        if self._right(event):
            self._tell_context(event)
            return True
        if event.button() == self._core.Qt.MouseButton.LeftButton:
            self._tell_drag("start", int(event.position().x()), int(event.position().y()))
        return False

    def _released(self, event: Any) -> bool:
        if event.button() == self._core.Qt.MouseButton.LeftButton:
            self._tell_drag("end", int(event.position().x()), int(event.position().y()))
        return False

    def _tell_drag(self, phase: str, px: int, py: int) -> None:
        for listener in list(self.on_drag):
            listener(phase, px, py)

    def _right(self, event: Any) -> bool:
        return bool(event.button() == self._core.Qt.MouseButton.RightButton)

    def _tell_motion(self, px: int, py: int) -> None:
        for listener in list(self.on_motion):
            listener(px, py)

    def _tell_context(self, event: Any) -> None:
        at, screen = event.position(), event.globalPosition()
        for listener in list(self.on_context):
            listener(int(at.x()), int(at.y()), int(screen.x()), int(screen.y()))
