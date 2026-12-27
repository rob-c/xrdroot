"""``CanvasWindow``: a Qt window over one canvas or pad, painting what the batch path paints.

The window draws nothing itself. It is given a canvas or a pad - what a session
has after ``h.Draw()`` - and paints the rasteriser's own pixels of it, so what is
on screen is the same picture ``SaveAs`` writes with no window open: one renderer,
:mod:`xrdroot.canvas`, and no second implementation of a histogram. The menu's
edits write the way ROOT's do - ``SetLogy`` for a scale, ``SetUxmin`` and friends
for a range, and the stat box and the title, which belong to ``gStyle``, through
the style provider the session installs - and the next ``refresh`` re-renders it.

The window has a second rendering. ``SetRendering("interactive")`` shows the pad's
data as the plotly page :mod:`.pads` builds, which is what a ``LEGO``, ``SURF`` or
``ISO`` option asked for - the surface turns over in a live window - and
``"auto"`` picks it exactly when the pad's data is that deep. The raster stays the
default, and the menu's edits write to the pad and refresh whichever is showing.

``gVirtualX`` answers ``qt`` while the window is open and whatever it was before
once it closes, through the seam in :mod:`xrdroot.canvas.virtualx`, the lowest
component that knows both - so this leaf never imports pyroot except through
the provider table.
"""

from __future__ import annotations

import os
from typing import Any

from ..canvas import render
from ..canvas.virtualx import set_virtual_x, virtual_x
from ..errors import UnsupportedFeatureError
from ..plugins import require

__all__ = ["CanvasWindow", "qt_modules", "web_engine"]

#: What the refusal says when Qt is missing.
INSTALL = "pip install xrdroot[gui]"

#: The ``gStyle`` option each style toggle writes, and the number that means it on.
OPTIONS = {"stat": ("SetOptStat", 1111), "title": ("SetOptTitle", 1)}


#: Chromium's flags for drawing without a screen: WebGL through ANGLE on SwiftShader, its
#: software renderer. Off a screen the GPU's context is lost after the first picture or two;
#: this draws every time. On a screen the GPU is left to do it, and flags a user set win.
OFFSCREEN_FLAGS = ("--use-gl=angle --use-angle=swiftshader-webgl --enable-unsafe-swiftshader "
                   "--ignore-gpu-blocklist")  # fmt: skip


def web_engine() -> Any:
    """``QtWebEngineWidgets`` from PySide6, or ``None`` where this install lacks it.

    The binding ships the web engine as a separate piece on some platforms, so the
    interactive rendering asks rather than assumes, and says what is missing when it
    is asked for by name. Chromium reads its flags once, when the engine starts, so
    off a screen they are set here, before it can.
    """
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", OFFSCREEN_FLAGS)
    try:
        from PySide6 import QtWebEngineWidgets
    except ImportError:
        return None
    return QtWebEngineWidgets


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


class CanvasWindow:
    """``TCanvas``'s window: one canvas or pad shown, and the edits a session makes to it."""

    def __init__(self, pad: Any, *, title: str | None = None, width: int = 700,
                 height: int = 500) -> None:  # fmt: skip
        self._QtCore, self._QtGui, self._QtWidgets = qt_modules()
        self._pad = pad
        self._app = self._QtWidgets.QApplication.instance() or self._QtWidgets.QApplication([])
        self._window = self._QtWidgets.QMainWindow()
        self._window.resize(width, height)
        self._window.setWindowTitle(title or f"xrdroot - {self._named()}")
        self._label = self._QtWidgets.QLabel()
        self._label.setAlignment(self._QtCore.Qt.AlignmentFlag.AlignCenter)
        self._window.setCentralWidget(self._label)
        self._rendering = "raster"
        self._view: Any = None  # the turning page's view, made when interactive first asks
        self._closed = False
        self._actions = self._QtWidgets.QMenuBar()
        self._window.setMenuBar(self._actions)
        self._build_menu()
        self.visible = False
        self.refresh()
        self._previous = virtual_x().GetName()
        set_virtual_x("qt")

    # -- the menu a session's clicks map to ------------------------------------

    def _build_menu(self) -> None:
        """The edits a tutorial makes: log scales, a range each way, the style's box and
        title, and a save."""
        view = self._actions.addMenu("View")
        for axis in ("x", "y", "z"):
            view.addAction(f"Log {axis}").triggered.connect(self._toggle(axis))
        for axis in ("x", "y"):
            view.addAction(f"Range {axis}...").triggered.connect(self._range_edit(axis))
        for label, which in (("Stat box", "stat"), ("Title", "title")):
            view.addAction(label).triggered.connect(self._flip_opt(which))
        file_menu = self._actions.addMenu("File")
        file_menu.addAction("Save...").triggered.connect(self._save_clicked)

    def _toggle(self, axis: str) -> Any:
        """A slot that flips one axis's scale."""

        def flip(*_args: Any) -> None:
            self.set_log(axis, not self.log(axis))

        return flip

    def _range_edit(self, axis: str) -> Any:
        """A slot that asks for a range and writes it to the pad."""

        def edit(*_args: Any) -> None:
            text, taken = self._QtWidgets.QInputDialog.getText(
                self._window, f"Range {axis}", "min, max"
            )  # fmt: skip
            if not taken:
                return
            try:
                low, high = (float(part) for part in str(text).split(","))
            except ValueError:
                return
            self.set_range(axis, (low, high))

        return edit

    def _save_clicked(self, *_args: Any) -> None:
        """The Save action: write beside the working directory, as ROOT's does."""
        self.save("xrdroot-canvas.png")

    def _flip_opt(self, which: str) -> Any:
        """A slot that flips one of the style's options."""

        def flip(*_args: Any) -> None:
            self.set_opt(which, not self.opt(which))

        return flip

    # -- the pad, and what is written to it ------------------------------------

    def _named(self) -> str:
        """The pad's own name, for the window's title."""
        name = getattr(self._pad, "name", None)
        if name:
            return str(name)
        getter = getattr(self._pad, "GetName", None)
        return str(getter()) if getter is not None else "canvas"

    def _members(self) -> Any:
        """The pad's members: itself, when what was given is the members of one already."""
        return getattr(self._pad, "members", self._pad)

    def _known(self, axis: str) -> tuple[float, float]:
        """The axis's ends as they stand: a pyroot pad computes them, an engine pad knows
        its frame, and bare members say what they hold."""
        low = getattr(self._pad, f"GetU{axis}min", None)
        if low is not None:
            return float(low()), float(getattr(self._pad, f"GetU{axis}max")())
        frame = getattr(self._pad, "frame", None)
        if frame is not None:
            at = 0 if axis == "x" else 1
            return float(frame[at]), float(frame[at + 2])
        members = self._members()
        return float(members.get(f"fU{axis}min", 0.0)), float(members.get(f"fU{axis}max", 0.0))

    def _ends(self, axis: str, low: float, high: float) -> None:
        """One axis's ends on the pad: ROOT's setter where it has one, the member otherwise."""
        setter = getattr(self._pad, f"SetU{axis}min", None)
        if setter is not None:
            setter(low)
            getattr(self._pad, f"SetU{axis}max")(high)
            return
        members = self._members()
        members[f"fU{axis}min"], members[f"fU{axis}max"] = low, high

    # -- what a session asks of it --------------------------------------------

    def SetRendering(self, mode: str = "raster") -> None:
        """How the window shows the pad: the rasteriser's pixels, or the page that turns.

        ``"raster"`` is the default and shows exactly what ``SaveAs`` writes.
        ``"interactive"`` shows the pad's data as plotly's page - the drawing a
        ``LEGO``, ``SURF`` or ``ISO`` option asked for, which the flat raster skips -
        and needs the web engine, named in the refusal when the install lacks it.
        ``"auto"`` is interactive only when the pad's data is that deep.
        """
        chosen = str(mode)
        if chosen not in ("raster", "interactive", "auto"):
            raise UnsupportedFeatureError(
                f"{chosen!r} is not a rendering this window knows; pass 'raster', "
                "'interactive' or 'auto' (interactive only where the pad's data is deep)"
            )
        if chosen == "interactive" and web_engine() is None:
            raise UnsupportedFeatureError(
                "the interactive rendering shows plotly's page in Qt's web engine, and "
                "this install's PySide6 does not ship it; reinstall PySide6 with the web "
                "engine, or keep the raster and open the page a browser turns over"
            )
        self._rendering = chosen
        self.refresh()

    def _interactive(self) -> bool:
        """Whether this window is to show the turning page rather than the raster."""
        if self._rendering == "raster":
            return False
        if self._rendering == "interactive":
            return True
        from .pads import deep

        return deep(self._pad)

    def _refresh_page(self) -> None:
        """Load the pad's page into the view, making the view if this is its first."""
        engine = web_engine()
        if self._view is None:
            self._QtCore.QCoreApplication.setAttribute(
                self._QtCore.Qt.ApplicationAttribute.AA_ShareOpenGLContexts
            )
            self._label.setParent(None)  # keep the label; QMainWindow would delete it
            self._view = engine.QWebEngineView()
            self._window.setCentralWidget(self._view)
        from .pads import page

        self._view.setHtml(page(self._pad))

    def _release_view(self, view: Any) -> None:
        """Take the web view off the page and destroy it before its window goes.

        A view merely dropped from sight stays a child of the window, with its page
        loading and its renderer still attached.  Leaving one behind for the next
        test - or for interpreter shutdown - is what makes Qt's event loop walk into
        a half-destroyed web engine; the page is sent away first and the deferred
        delete is delivered while the application is still here to do it.
        """
        self._view = None
        view.setUrl(self._QtCore.QUrl("about:blank"))
        view.hide()
        view.deleteLater()
        self._QtCore.QCoreApplication.sendPostedEvents(
            None, self._QtCore.QEvent.Type.DeferredDelete
        )

    def style_of(self) -> Any:
        """The session's style, reached through the provider the session installed -
        the way a window below writes style options back through ``gStyle``."""
        return require("display.style")()

    def set_opt(self, which: str, on: bool) -> None:
        """``gStyle->SetOptStat``/``SetOptTitle``: write the option through the session's
        style, which the stat box and the title belong to, and redraw."""
        if which not in OPTIONS:
            raise ValueError(f"the style options are stat and title, and this is {which!r}")
        setter, number = OPTIONS[which]
        getattr(self.style_of(), setter)(number if on else 0)
        self.refresh()

    def opt(self, which: str) -> bool:
        """Whether the style option is on: the number ``gStyle`` keeps, as a yes or no."""
        if which not in OPTIONS:
            raise ValueError(f"the style options are stat and title, and this is {which!r}")
        setter, _number = OPTIONS[which]
        return bool(int(getattr(self.style_of(), f"Get{setter[3:]}")()))

    def set_log(self, axis: str, on: bool) -> None:
        """``gPad::SetLogy`` and friends: change the scale on the pad and redraw."""
        setter = getattr(self._pad, f"SetLog{axis}", None)
        if setter is not None:
            setter(int(bool(on)))
        else:
            self._members()[f"fLog{axis}"] = int(bool(on))
        self.refresh()

    def log(self, axis: str) -> bool:
        """Whether that axis of the pad is logarithmic."""
        return bool(self._members().get(f"fLog{axis}", 0))

    def set_range(self, axis: str, ends: tuple[float, float]) -> None:
        """``SetUxmin`` and friends: the zoom a session drags, written to the pad.

        The other axis's ends are written as they stand, because the rasteriser
        takes a frame whose ends are all set or none at all.
        """
        if axis not in ("x", "y"):
            raise ValueError(f"a pad ranges over x or y, and this is {axis!r}")
        low, high = float(ends[0]), float(ends[1])
        other = "y" if axis == "x" else "x"
        self._ends(axis, low, high)
        self._ends(other, *self._known(other))
        self.refresh()

    def _written(self, path: Any) -> Any:
        """The pad saved by its own batch path: ``SaveAs``, ``save_as``, or the rasteriser."""
        save = getattr(self._pad, "SaveAs", None) or getattr(self._pad, "save_as", None)
        if save is not None:
            return save(str(path))
        return render(self._pad, path)

    def _image_bytes(self) -> bytes:
        """The pad's picture as PNG bytes, written the batch way and read back."""
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as held:
            target = Path(held) / "canvas.png"
            self._written(target)
            return target.read_bytes()

    def refresh(self) -> None:
        """Re-render the pad into the window: the page that turns, or the raster."""
        if self._interactive() and web_engine() is not None:
            self._refresh_page()
            return
        if self._view is not None:  # the raster is asked for again: give the label back
            self._release_view(self._view)
            self._window.setCentralWidget(self._label)
        image = self._QtGui.QImage.fromData(self._image_bytes())
        self._label.setPixmap(self._QtGui.QPixmap.fromImage(image))

    def show(self) -> CanvasWindow:
        """Map the window, as ``TCanvas::Draw`` maps the canvas."""
        self._window.show()
        self.visible = True
        self._app.processEvents()
        return self

    def save(self, path: Any) -> str:
        """``TCanvas::SaveAs``: the batch picture of the pad, written again, and where."""
        self._written(path)
        return str(path)

    def close(self) -> None:
        """Close the window and destroy it; closing one already closed does nothing."""
        if self._closed:
            return
        self._closed = True
        if self._view is not None:
            self._release_view(self._view)
            self._window.setCentralWidget(self._label)
        self._window.close()
        self.visible = False
        set_virtual_x(self._previous)
        self._window.deleteLater()
        self._QtCore.QCoreApplication.sendPostedEvents(
            None, self._QtCore.QEvent.Type.DeferredDelete
        )
