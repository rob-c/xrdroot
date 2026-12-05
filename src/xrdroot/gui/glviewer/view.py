"""The 3-D viewer as a Qt widget: the page drawing the scene, and the panel beside it.

``GLView`` is what ROOT's ``TGLViewer`` draws into - a window of its own for the
stand-alone viewer, or a tab of the browser for the embedded one. It knows no ROOT
class: it is given a scene of placed meshes (:mod:`.scene`) and settings, and it
tells whoever listens what was picked, which depth was asked for, and when the
camera should go back to where it started. The page is plotly.js in a
``QWebEngineView``, loaded from a directory of its own - plotly is too large for a
page given as a string, which the engine refuses past two megabytes - and every
scene after the first goes to it as a script file beside the page.
"""

from __future__ import annotations

import atexit
import base64
import json
import sys
import tempfile
import time
import weakref
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ...errors import UnsupportedFeatureError
from .bridge import page_class, wait_until
from .scene import camera_data, scene_data
from .script import PAGE, SCRIPT

__all__ = ["GLView", "DEFAULTS", "PICTURE_FORMATS"]

#: The page's settings as they start: filled, light, no guides, no clip, nothing pulled apart,
#: as opaque as the pieces are, every depth.
DEFAULTS: dict[str, Any] = {
    "style": 0, "background": "#ffffff", "foreground": "#000000", "axes": 0,
    "reference": None, "clip": {"type": 0, "data": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0]},
    "explode": 0.0, "opacity": 1.0, "depth": 1_000_000_000,
}  # fmt: skip

#: The viewers open now, closed before the program ends: a page left alive when Qt's web
#: engine shuts down takes the process with it.
_OPEN: weakref.WeakSet[Any] = weakref.WeakSet()

#: The picture files the page writes itself - plotly's own formats - by suffix.
PICTURE_FORMATS = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp", ".svg": "svg"}

#: How long a picture may take in all - every asking for one, every ping of the page and every
#: plot or page made again after a page went quiet, together: ROOT's viewer gives a picture 30 s
#: and waits no longer than it does.
PICTURE_TIMEOUT = 30.0

#: How long the page is given to answer one asking for a picture: one that cannot make it says
#: so at once, and one that says nothing at all is not answered by waiting longer - it is pinged,
#: and its plot or its page is made again, within what is left of ``PICTURE_TIMEOUT``.
SNAPSHOT_TIMEOUT = 10.0

#: How long the page is given to answer a trivial script: the one thing a page that has stopped
#: running JavaScript cannot do, and a page that has - as the 3-D plot's WebGL context does when
#: a picture of it never settles - answers it in milliseconds.
PING_TIMEOUT = 5.0

#: How long a plot made again, or a page made again, is given to draw what it is showing: a
#: fresh WebGL context takes as long as the first one did, and the picture asked for after it
#: is of that drawing.
REVIVE_TIMEOUT = 10.0


def _close_all() -> None:
    for view in list(_OPEN):
        view.close()


atexit.register(_close_all)


def _engine() -> Any:
    from ..window import web_engine

    engine = web_engine()
    if engine is None:
        raise UnsupportedFeatureError(
            "the 3-D viewer draws with Qt's web engine, which this PySide6 lacks: "
            "pip install PySide6-Addons - or draw the volume in a pad, which needs no viewer"
        )
    return engine


class GLView:
    """The viewer's widget: the scene's page, and - unless asked not to - its panel."""

    def __init__(self, parent: Any = None, *, panel: bool = True) -> None:
        from PySide6 import QtCore, QtWidgets

        engine = _engine()
        self.settings: dict[str, Any] = json.loads(json.dumps(DEFAULTS))
        self.camera_type, self.picked = 0, ""
        #: The box the scene fills, lowest and highest corner, for the panel's clips.
        self.extent: tuple[list[float], list[float]] = ([-1.0] * 3, [1.0] * 3)
        self.on_picked: list[Callable[[str], None]] = []
        self.on_depth: list[Callable[[int], None]] = []
        #: Whether the page has drawn its first scene, how many tickets calls were given, and
        #: how many the page has answered - in whatever order their calls finished.
        self._drawn, self._asked, self._done = 0, 0, 0
        self._waiting: list[str] = []
        #: Whether the page has answered the snapshot it was last asked for, and why it could
        #: not make the picture when it could not - the page says so as soon as it knows. Each
        #: asking is ticketed, so that an answer to an earlier one is left alone.
        self._picture_ready, self._picture_reason, self._picture_ticket = False, "", 0
        self._serial = 0
        #: The scene file the page is showing, so that a page made again can be given it back,
        #: and the profiles of the pages made again - each a process of its own - which are let
        #: go only once the views and pages they belong to have gone.
        self._scene = ""
        self._profiles: list[Any] = []
        self._directory = tempfile.TemporaryDirectory(prefix="xrdroot-gl-")
        self.widget = QtWidgets.QWidget(parent)
        self.view = engine.QWebEngineView(self.widget)
        self.page = page_class()(self._event, self.view)
        self.view.setPage(self.page)
        self.panel: Any = None
        self.panel = self._panel() if panel else None
        self._lay_out(QtWidgets)
        self.view.load(QtCore.QUrl.fromLocalFile(str(self._written())))
        self.closed = False
        _OPEN.add(self)

    def _panel(self) -> Any:
        from .panel import Panel

        return Panel(self)

    def _lay_out(self, widgets: Any) -> None:
        """The panel at the left, scrolling when the window is shorter than it - as ROOT's
        editor sits - and the page filling the rest."""
        layout = widgets.QHBoxLayout(self.widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        #: Held, so that a page made again can put its view where the one it replaces was.
        self.box = layout
        self.panel_area = widgets.QScrollArea()
        self.panel_area.setFrameShape(widgets.QFrame.Shape.NoFrame)
        self.panel_area.setWidgetResizable(True)
        if self.panel is not None:
            self.panel_area.setWidget(self.panel.widget)
            self.panel_area.setFixedWidth(self.panel.widget.width() + 16)
        else:
            self.panel_area.hide()
        layout.addWidget(self.panel_area)
        layout.addWidget(self.view, 1)

    def panel_shown(self) -> bool:
        return self.panel is not None and not self.panel_area.isHidden()

    def show_panel(self, shown: bool) -> None:
        """The panel shown or put away - ``Edit Object`` in ROOT's File menu."""
        self.panel_area.setVisible(bool(shown) and self.panel is not None)

    def _written(self) -> Path:
        """The page's directory: the page, plotly, the viewer's script and an empty scene."""
        from plotly.offline import get_plotlyjs

        folder = Path(self._directory.name)
        (folder / "plotly.min.js").write_text(get_plotlyjs(), encoding="utf-8")
        (folder / "viewer.js").write_text(SCRIPT, encoding="utf-8")
        (folder / "scene.js").write_text(f"xrd.load({json.dumps(scene_data([]))}, true);",
                                         encoding="utf-8")  # fmt: skip
        (folder / "index.html").write_text(PAGE, encoding="utf-8")
        return folder / "index.html"

    # -- the page -------------------------------------------------------------------

    def _event(self, event: dict[str, Any]) -> None:
        """What the page said: drawn, picked, its settings changed by a key, a reset."""
        kind = event.get("event")
        if kind == "drawn":
            self._drawn = max(self._drawn, int(event.get("count", 0)))
            self._flush()
        elif kind == "done":
            self._done += 1
        elif kind == "picked":
            self._picked(str(event.get("path", "")))
        elif kind == "settings":
            self.settings.update({k: event[k] for k in ("style", "background") if k in event})
            self._synced()
        elif kind == "reset":
            self.reset_camera()
        elif kind == "picture":
            self._answered(event)

    def _answered(self, event: dict[str, Any]) -> None:
        """The page's answer to a snapshot - if it is the answer to the one being waited on:
        a slow one asked for earlier can still arrive, and is not to be taken for this."""
        if int(event.get("ticket", 0)) != self._picture_ticket:
            return
        self._picture_ready = True
        self._picture_reason = "" if event.get("ok", True) else str(
            event.get("reason") or "the page gave no reason")  # fmt: skip

    def _flush(self) -> None:
        waiting, self._waiting = self._waiting, []
        for script in waiting:
            self.page.runJavaScript(script)

    def call(self, script: str) -> None:
        """Run ``script`` on the page - once its first scene is drawn - with a ticket the page
        answers when what it started has finished: a drawing, a turn of the camera, a load."""
        self._asked += 1
        ticketed = f"xrd.ticket({self._asked}, () => {script})"
        if self._drawn:
            self.page.runJavaScript(ticketed)
        else:
            self._waiting.append(ticketed)

    def settle(self, timeout: float = 30.0) -> bool:
        """Wait until the page has drawn its first scene and finished everything asked of it."""
        return wait_until(lambda: bool(self._drawn) and self._done >= self._asked, timeout)

    def evaluate(self, script: str, timeout: float = 30.0) -> Any:
        """What ``script`` comes to on the page, once everything asked is drawn."""
        self.settle(timeout)
        found: list[Any] = []
        self.page.runJavaScript(script, 0, found.append)
        wait_until(lambda: bool(found), timeout)
        return found[0] if found else None

    def summary(self) -> dict[str, Any]:
        """What the page shows: its pieces, traces, triangles, settings and camera."""
        said = self.evaluate("xrd.summary()")
        return json.loads(said) if isinstance(said, str) else {}

    # -- the scene and its settings ---------------------------------------------------

    def load(self, pieces: Any, reset: bool = True) -> None:
        """Show these pieces - all new with ``reset``, else keeping what is hidden and picked."""
        self._serial += 1
        name = f"scene-{self._serial}.js"
        data = scene_data(pieces)
        self.extent = (data["lo"], data["hi"])
        text = f"xrd.loading = xrd.load({json.dumps(data)}, {json.dumps(bool(reset))});"
        (Path(self._directory.name) / name).write_text(text, encoding="utf-8")
        self._scene = name
        self.call(f"xrd.include({json.dumps(name)})")

    def apply(self, **changes: Any) -> None:
        """Change settings - ``style``, ``background``, ``axes``, ``clip``, ``explode`` … -
        and draw again."""
        self.settings.update(changes)
        self._synced()
        self.call(f"xrd.set({json.dumps(changes)})")

    def _synced(self) -> None:
        if self.panel is not None:
            self.panel.show_settings()

    def camera(self, camera_type: int) -> None:
        """Look through one of ROOT's eleven cameras, from where it starts."""
        self.camera_type = int(camera_type)
        if self.panel is not None:
            self.panel.show_camera()
        self.call(f"xrd.setCamera({json.dumps(camera_data(self.camera_type))})")

    def reset_camera(self) -> None:
        self.camera(self.camera_type)

    def turn(self, horizontal: float, vertical: float = 0.0) -> None:
        """``TGLCamera::RotateRad``: about the up direction, then across it, in radians."""
        self.call(f"xrd.turn({float(horizontal)!r}, {float(vertical)!r})")

    def dolly(self, factor: float) -> None:
        """Nearer (below 1) or further (above 1), by that factor."""
        self.call(f"xrd.dolly({float(factor)!r})")

    def rotate(self, on: bool, step: float = 0.0) -> None:
        """``TGLAutoRotator``: the camera turned about the up direction, on or off."""
        self.call(f"xrd.rotate({json.dumps(bool(on))}, {float(step)!r})")
        if self.panel is not None:
            self.panel.show_rotating(bool(on))

    # -- picking ------------------------------------------------------------------

    def _picked(self, path: str) -> None:
        self.picked = path
        if self.panel is not None:
            self.panel.show_picked(path)
        for listener in list(self.on_picked):
            listener(path)

    def pick(self, path: str) -> None:
        """Pick the piece at ``path`` - from the browser's tree - or nothing for ``""``."""
        self.picked = path
        if self.panel is not None:
            self.panel.show_picked(path)
        self.call(f"xrd.pickPath({json.dumps(path)})")

    def hide_picked(self) -> None:
        """The picked piece hidden - this view only; the geometry is not changed."""
        self.call("xrd.hidePicked()")

    def isolate_picked(self) -> None:
        """Everything but the picked piece hidden."""
        self.call("xrd.isolatePicked()")

    def show_all(self) -> None:
        self.call("xrd.showAll()")

    def depth_asked(self, depth: int) -> None:
        """The panel's depth changed: the page shows down to it, and listeners - which may
        build a deeper scene - are told."""
        self.apply(depth=int(depth))
        for listener in list(self.on_depth):
            listener(int(depth))

    # -- pictures -------------------------------------------------------------------

    def picture(self, path: Any, width: int = 780, height: int = 670) -> bool:
        """Save what the viewer shows as ``path``, ``width`` by ``height`` pixels."""
        target = Path(str(path))
        kind = PICTURE_FORMATS.get(target.suffix.lower())
        if kind is None:
            raise UnsupportedFeatureError(
                f"the 3-D viewer saves pictures as {', '.join(sorted(PICTURE_FORMATS))}, not "
                f"{target.suffix or 'a file without a suffix'}; save it as a PNG and convert it"
            )
        url = self._snapshot(width, height, kind)
        return url is not None and _written_picture(target, url, kind)

    def _snapshot(self, width: int, height: int, kind: str) -> str | None:
        """What the page shows as a data URL, or ``None``: asked twice, since a page still
        settling can fail the first - and a second failure is told on stderr with its reason.

        A page that says why it cannot make the picture is asked again at once, since it has
        answered. A page that says nothing at all is the WebGL plot that never settles: it is
        pinged and its plot made again, or, if it does not answer even that, rebuilt - asking
        it a second time the same question would only wait out the same silence.
        """
        deadline = time.monotonic() + PICTURE_TIMEOUT
        reason = ""
        for _asking in (1, 2):
            url, heard = self._one_snapshot(width, height, kind, deadline)
            if url is not None:
                return url
            if heard:
                reason = self._picture_reason  # the page said why: asking again costs nothing
                continue
            reason = f"the page did not answer within {SNAPSHOT_TIMEOUT:.0f} s"
            if not self._revive(deadline):
                break
        sys.stderr.write(f"Error in <TGLViewer::SavePicture>: {reason}\n")
        return None

    def _one_snapshot(self, width: int, height: int, kind: str,
                      deadline: float) -> tuple[str | None, bool]:  # fmt: skip
        """One asking for a picture: the data URL the page made - or ``None`` - and whether the
        page answered the asking at all, a refusal being an answer and a silence not one."""
        self._picture_ready, self._picture_reason = False, ""
        self._picture_ticket += 1
        self.settle(_budget(deadline, SNAPSHOT_TIMEOUT))
        self.page.runJavaScript(_snapshot_script(width, height, kind, self._picture_ticket))
        if not wait_until(lambda: self._picture_ready, _budget(deadline, SNAPSHOT_TIMEOUT)):
            return None, False
        if self._picture_reason:
            return None, True
        return str(self.evaluate(f"xrd.pictures[{self._picture_ticket}]",
                                 _budget(deadline, SNAPSHOT_TIMEOUT)) or ""), True  # fmt: skip

    def _revive(self, deadline: float) -> bool:
        """The page went quiet over the picture it was asked for: make it a page that answers,
        and say whether it is one - a page that answers a trivial script has a dead WebGL
        context and needs its plot made again, and one that does not answer even that has
        stopped running JavaScript and needs its page made again. A picture with no time left
        of its own is not revived: there would be none left to ask again in."""
        if deadline <= time.monotonic():
            return False
        if self._answers(deadline) and self._reload_plot(deadline):
            return True
        return self._rebuild(deadline)

    def _answers(self, deadline: float) -> bool:
        """Whether the page runs a trivial script at all: what a page whose renderer has gone
        quiet does not do, and the only question worth asking it before rebuilding it."""
        heard: list[Any] = []
        self.page.runJavaScript("1 + 1", 0, heard.append)
        return wait_until(lambda: bool(heard), _budget(deadline, PING_TIMEOUT))

    def _reload_plot(self, deadline: float) -> bool:
        """The page's plot purged and the same scene drawn into a new one - a fresh WebGL
        context, which is what a picture of a 3-D plot that never settled needs - and waited
        for, since the picture that follows is of it."""
        self.call("xrd.reloadPlot()")
        return self.settle(_budget(deadline, REVIVE_TIMEOUT))

    def _rebuild(self, deadline: float) -> bool:
        """The view and its page made again, the page loaded, and the scene it was showing put
        back into it with the settings and the camera: what a page that no longer runs
        JavaScript needs, and the last thing tried before the picture is given up on. The new
        page has a profile and so a process of its own - one for the wedged page to stop."""
        from PySide6 import QtCore, QtWebEngineCore

        held = self.view
        self.page.silence()  # a page replaced has nothing left to say to this viewer
        profile = QtWebEngineCore.QWebEngineProfile()
        self._profiles.append(profile)
        self.view = _engine().QWebEngineView(self.widget)
        self.page = page_class()(self._event, self.view, profile)
        self.view.setPage(self.page)
        self.box.removeWidget(held)
        self.box.addWidget(self.view, 1)
        self._drawn, self._asked, self._done, self._waiting = 0, 0, 0, []
        self.view.load(QtCore.QUrl.fromLocalFile(str(Path(self._directory.name) / "index.html")))
        # asked of a page that has drawn nothing yet, these wait for its first drawing - and are
        # asked of it whether or not this rebuild is waited out, so a slow page still gets its
        # scene back
        self._restored()
        try:
            return self.settle(_budget(deadline, REVIVE_TIMEOUT))
        finally:
            held.deleteLater()  # the page that went quiet, once the new one has been asked

    def _restored(self) -> None:
        """What a page made again would otherwise have lost: the scene, the settings and the
        camera, asked of it in that order - a setting asked of a page with no scene asks it to
        draw nothing at all."""
        if self._scene:
            self.call(f"xrd.include({json.dumps(self._scene)})")
        self.apply(**self.settings)
        self.camera(self.camera_type)

    def close(self) -> None:
        """Let the page go - with the view that holds it - and take its directory away."""
        import shiboken6
        from PySide6 import QtCore

        if self.closed:
            return
        self.closed = True
        _OPEN.discard(self)
        if shiboken6.isValid(self.widget):  # Qt may have taken it down already, at exit
            self.widget.hide()
            self.widget.deleteLater()  # the view, and the page it holds, with it
            # a deletion waits for an event loop; there may be none running, so do it now
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self._profiles.clear()  # their pages are gone; the profiles and their processes now
        self._directory.cleanup()


def _budget(deadline: float, timeout: float) -> float:
    """How long one step of a picture may still wait: its own timeout, or what is left of the
    picture's - so that the steps together cannot outlast ``PICTURE_TIMEOUT``."""
    return max(0.0, min(float(timeout), deadline - time.monotonic()))


def _snapshot_script(width: int, height: int, kind: str, ticket: int) -> str:
    """The call asking the page for a picture, guarded: a page whose script has not run yet
    has no ``xrd`` to ask, and that is said at once rather than waited on for. The ticket
    names the asking, so an answer to an earlier one is known for what it is."""
    missing = json.dumps({"event": "picture", "ticket": int(ticket), "ok": False,
                          "reason": "the page has no script yet"})  # fmt: skip
    return (
        "(function () {\n"
        "  if (!window.xrd || !window.xrd.snapshot) {\n"
        f"    console.log('xrd:' + JSON.stringify({missing}));\n"
        "    return;\n"
        "  }\n"
        f"  xrd.snapshot({int(width)}, {int(height)}, {json.dumps(kind)}, {int(ticket)});\n"
        "})()"
    )


def _written_picture(target: Path, url: str, kind: str) -> bool:
    """A data URL the page made, written out as the file asked for."""
    head, _comma, body = url.partition(",")
    if not body:
        return False
    if kind == "svg" and "base64" not in head:
        from urllib.parse import unquote

        target.write_text(unquote(body), encoding="utf-8")
    else:
        target.write_bytes(base64.b64decode(body))
    return True
