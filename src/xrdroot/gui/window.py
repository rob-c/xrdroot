"""``CanvasWindow``: a Qt window showing one object, with the edits a tutorial makes.

The window draws nothing itself. It asks :func:`xrdroot.plot.plot` for a matplotlib
figure, saves that figure to PNG bytes and hands them to a ``QImage`` - so what is on
screen is the same picture the plots already produce, and a change of axis or scale is
a change to the style dictionary the next draw uses. One renderer, one set of numbers,
no second implementation of a histogram.

``gVirtualX`` is not switched here: the seam in :mod:`xrdroot.pyroot.graphics.virtualx`
belongs to a lower component than this one, so a window cannot reach it without an
upward import the component graph forbids. A session that wants ``gVirtualX`` to say
``qt`` calls ``set_virtual_x("qt")`` itself; the seam answers ``TGQt`` either way.
"""

from __future__ import annotations

from typing import Any

from ..canvas.virtualx import set_virtual_x, virtual_x
from ..errors import UnsupportedFeatureError

__all__ = ["CanvasWindow", "qt_modules"]

#: What the refusal says when Qt is missing.
INSTALL = "pip install xrdroot[gui]"


def qt_modules() -> Any:
    """``(QtCore, QtGui, QtWidgets)`` from PySide6, or a refusal naming the extra."""
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
    except ImportError:
        raise UnsupportedFeatureError(
            "a window needs Qt, which xrdroot reaches through PySide6, and it is not "
            f"installed: {INSTALL}. Everything except the window works without it - "
            "draw with .plot() or canvas.render() and save a picture."
        ) from None
    return QtCore, QtGui, QtWidgets


def _image_bytes(obj: Any, style: dict[str, Any]) -> bytes:
    """The object drawn by the matplotlib backend, as PNG bytes."""
    import io

    from ..plot import plot

    axes = plot(obj, backend="matplotlib", **style)
    figure = getattr(axes, "figure", axes)
    target = io.BytesIO()
    figure.savefig(target, format="png", dpi=110)
    return target.getvalue()


class CanvasWindow:
    """``TCanvas``'s window: a view of one object, and the edits a session makes to it."""

    def __init__(self, obj: Any, *, title: str | None = None, width: int = 700,
                 height: int = 500) -> None:  # fmt: skip
        self._QtCore, self._QtGui, self._QtWidgets = qt_modules()
        self._obj = obj
        self.style: dict[str, Any] = {}
        self._app = self._QtWidgets.QApplication.instance() or self._QtWidgets.QApplication([])
        self._window = self._QtWidgets.QMainWindow()
        self._window.resize(width, height)
        self._window.setWindowTitle(title or f"xrdroot - {getattr(obj, 'name', 'canvas')}")
        self._label = self._QtWidgets.QLabel()
        self._label.setAlignment(self._QtCore.Qt.AlignmentFlag.AlignCenter)
        self._window.setCentralWidget(self._label)
        self._actions = self._QtWidgets.QMenuBar()
        self._window.setMenuBar(self._actions)
        self._build_menu()
        self.visible = False
        self.refresh()
        self._previous = virtual_x().GetName()
        set_virtual_x("qt")

    # -- the menu a session's clicks map to ------------------------------------

    def _build_menu(self) -> None:
        """Log scales and a save action: the edits a tutorial makes to a pad."""
        view = self._actions.addMenu("View")
        for axis in ("x", "y", "z"):
            action = view.addAction(f"Log {axis}")
            action.triggered.connect(self._toggle(axis))
        file_menu = self._actions.addMenu("File")
        file_menu.addAction("Save...").triggered.connect(self._save_clicked)

    def _toggle(self, axis: str) -> Any:
        """A slot that flips one axis's scale."""

        def flip(*_args: Any) -> None:
            self.set_log(axis, not self.log(axis))

        return flip

    def _save_clicked(self, *_args: Any) -> None:
        """The Save action: write beside the working directory, as ROOT's does."""
        self.save("xrdroot-canvas.png")

    # -- what a session asks of it --------------------------------------------

    def set_log(self, axis: str, on: bool) -> None:
        """``gPad::SetLogy`` and friends: change the scale and redraw."""
        self.style[f"log{axis}"] = bool(on)
        self.refresh()

    def log(self, axis: str) -> bool:
        """Whether that axis is logarithmic."""
        return bool(self.style.get(f"log{axis}", False))

    def refresh(self) -> None:
        """Redraw the object into the window, at the current style."""
        image = self._QtGui.QImage.fromData(_image_bytes(self._obj, self.style))
        self._label.setPixmap(self._QtGui.QPixmap.fromImage(image))

    def show(self) -> CanvasWindow:
        """Map the window, as ``TCanvas::Draw`` maps the canvas."""
        self._window.show()
        self.visible = True
        self._app.processEvents()
        return self

    def save(self, path: Any) -> str:
        """``TCanvas::SaveAs``: write the picture the window shows, and say where."""
        from pathlib import Path

        written = Path(path)
        written.write_bytes(_image_bytes(self._obj, self.style))
        return str(written)

    def close(self) -> None:
        """Close the window; the picture it holds is still on disk if it was saved."""
        self._window.close()
        self.visible = False
        set_virtual_x(self._previous)
