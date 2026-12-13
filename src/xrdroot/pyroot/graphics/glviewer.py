"""``TGLViewer``: ROOT's OpenGL viewer of a pad's 3-D objects - geometries above all.

ROOT draws a pad's 3-D objects in a viewer of their own: ``vol->Draw("ogl")`` or
``gPad->GetViewer3D("ogl")`` opens one, and the program sets its style (filled,
outlined, wireframe), its camera - one of eleven, perspective or orthographic -
its colours, its guides, a clip plane or box, and saves pictures of it. This is
that viewer, with ROOT's names and defaults, drawing with :mod:`xrdroot.gui.glviewer`:
plotly in Qt's web engine, which turns, zooms and picks with the mouse as ROOT's
does. Beyond ROOT's, a picked piece can be hidden or isolated, the scene pulled
apart or made see-through, and its depth chosen, from the panel or from here.

Each volume drawn becomes pieces, one for each shape the painter would paint
(:func:`xrdroot.pyroot.geom.painting.placements`), named by the path of nodes to
it, so a piece picked in the viewer is a node the browser can find, and a volume
hidden by the browser's checkbox leaves the viewer as it leaves ROOT's.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from ...errors import UnsupportedFeatureError
from ..core.objects import TObject
from ..core.troot import gROOT
from .gllights import TGLLightSet

__all__ = ["TGLViewer", "TGLRnrCtx", "TGLUtil", "TGLClip", "TGLClipSet", "TGLFaceSet", "TGLCamera",
           "TGLOrthoCamera", "TGLPerspectiveCamera",
           "TGLAutoRotator", "TViewer3DPad", "viewer_for_pad"]  # fmt: skip


class TGLRnrCtx:
    """``TGLRnrCtx``: the draw styles and levels of detail."""

    kStyleUndef, kFill, kOutline, kWireFrame = -1, 0, 1, 2
    kLODUndef, kLODPixel, kLODLow, kLODMed, kLODHigh = -1, 0, 20, 50, 100

    @staticmethod
    def StyleName(style: int) -> str:
        return {0: "Fill", 1: "Outline", 2: "WireFrame"}.get(int(style), "Oogaa-Booga")


class TGLUtil:
    """``TGLUtil``: the kinds of axes the viewer's guides draw."""

    kAxesNone, kAxesEdge, kAxesOrigin = 0, 1, 2


class TGLClip:
    """``TGLClip``: what clips the scene - nothing, a plane or a box - and which side goes."""

    kClipNone, kClipPlane, kClipBox = 0, 1, 2
    kOutside, kInside = 0, 1


class TGLFaceSet:
    """``TGLFaceSet``: whether a solid's faces are cut into triangles before they are drawn, as
    this viewer's always are; a solid comes out the same either way."""

    _triangles = False

    @classmethod
    def SetEnforceTriangles(cls, on: bool) -> None:
        cls._triangles = bool(on)

    @classmethod
    def GetEnforceTriangles(cls) -> bool:
        return cls._triangles


def _colour(index: int) -> tuple[float, float, float]:
    """A ROOT colour index as red, green and blue - colours made at run time included."""
    found = gROOT.GetColor(int(index))
    if found is not None:
        return float(found.GetRed()), float(found.GetGreen()), float(found.GetBlue())
    from ...colors import rgb

    return rgb(int(index))


def _hex(index: int) -> str:
    return "#" + "".join(f"{round(255 * c):02x}" for c in _colour(index))


class TGLClipSet(TObject):
    """``TGLClipSet``: the viewer's clip - its kind, and the plane's or box's numbers."""

    def __init__(self, viewer: Any) -> None:
        super().__init__()
        self._viewer = viewer
        self._type = TGLClip.kClipNone
        self._states = {TGLClip.kClipPlane: [1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                        TGLClip.kClipBox: [0.0, 0.0, 0.0, 1.0, 1.0, 1.0]}  # fmt: skip
        self._auto_update, self._show_manip, self._show_clip = True, True, False

    def GetClipType(self) -> int:
        return self._type

    def SetClipType(self, kind: int) -> None:
        """``SetClipType``: none, the plane, or the box - each keeping its own numbers."""
        self._type = int(kind)
        self._viewer._send(clip=self.page_clip())

    def GetClipState(self, kind: int, data: Any) -> None:
        """``GetClipState(type, data)``: the plane's ``a b c d`` or the box's centre and sizes,
        written into ``data``."""
        for index, value in enumerate(self._states.get(int(kind), [0.0] * 6)):
            data[index] = value

    def SetClipState(self, kind: int, data: Any) -> None:
        """``SetClipState(type, data)``: a plane ``a x + b y + c z + d = 0``, whose side its
        normal points to is cut away, or a box - centre and full sizes - cut out."""
        size = 4 if int(kind) == TGLClip.kClipPlane else 6
        if int(kind) in self._states:
            self._states[int(kind)][:size] = [float(data[i]) for i in range(size)]
            self._viewer._send(clip=self.page_clip())

    def GetAutoUpdate(self) -> bool:
        return self._auto_update

    def SetAutoUpdate(self, update: bool) -> None:
        self._auto_update = bool(update)

    def GetShowManip(self) -> bool:
        return self._show_manip

    def SetShowManip(self, show: bool) -> None:
        self._show_manip = bool(show)

    def GetShowClip(self) -> bool:
        return self._show_clip

    def SetShowClip(self, show: bool) -> None:
        self._show_clip = bool(show)

    def page_clip(self) -> dict[str, Any]:
        """The clip as the viewer's page takes it."""
        data = self._states.get(self._type, [1.0, 0.0, 0.0, 0.0, 0.0, 0.0])
        return {"type": self._type, "data": list(data)}


class TGLCamera(TObject):
    """``TGLCamera``: one of the viewer's cameras - put back, turned, moved nearer."""

    def __init__(self, viewer: Any, kind: int) -> None:
        super().__init__()
        self._viewer, self._kind = viewer, int(kind)
        self._external, self._centre = False, (0.0, 0.0, 0.0)

    def _current(self) -> bool:
        return bool(self._viewer._camera == self._kind)

    def IsPerspective(self) -> bool:
        return self._kind <= TGLViewer.kCameraPerspXOY

    def IsOrthographic(self) -> bool:
        return not self.IsPerspective()

    def Reset(self) -> None:
        """``Reset``: the camera back where it starts, looking at the whole scene."""
        if self._current():
            self._viewer._view_call("reset_camera")

    def RotateRad(self, horizontal: float, vertical: float) -> bool:
        """``RotateRad(hRotate, vRotate)``: about the up direction, then across it."""
        if self._current():
            self._viewer._view_call("turn", float(horizontal), float(vertical))
        return True

    def Dolly(self, delta: float, mod1: bool = False, mod2: bool = False) -> bool:
        """``Dolly``: nearer for a positive ``delta``, further for a negative one - a few per
        cent a step, more with a modifier, as ROOT's mouse wheel moves it."""
        step = 0.1 if mod1 else (0.01 if mod2 else 0.03)
        if self._current():
            self._viewer._view_call("dolly", (1.0 - step) ** float(delta))
        return True

    def Zoom(self, delta: float, mod1: bool = False, mod2: bool = False) -> bool:
        return self.Dolly(delta, mod1, mod2)

    def SetExternalCenter(self, external: bool) -> None:
        self._external = bool(external)

    def GetExternalCenter(self) -> bool:
        return self._external

    def SetCenterVec(self, x: float, y: float, z: float) -> None:
        self._centre = (float(x), float(y), float(z))

    def Configure(self, fov: float, dolly: float, centre: Any, horizontal: float,
                  vertical: float) -> None:  # fmt: skip
        """``TGLPerspectiveCamera::Configure``: the camera reset, then turned as given."""
        del fov, dolly, centre
        self.Reset()
        self.RotateRad(horizontal, vertical)


class TGLPerspectiveCamera(TGLCamera):
    """``TGLPerspectiveCamera``: the three that see nearer things larger."""


class TGLOrthoCamera(TGLCamera):
    """``TGLOrthoCamera``: the eight that look along an axis, every distance to one scale.

    They start unable to turn. What they may do is the viewer's *Camera* menu's to say of them
    all at once, and here it is the viewer's alone."""

    def SetEnableRotate(self, allowed: bool) -> None:
        self._viewer._ortho_rotate = bool(allowed)

    def GetEnableRotate(self) -> bool:
        return bool(self._viewer._ortho_rotate)

    def SetDollyToZoom(self, zooms: bool) -> None:
        self._viewer._ortho_dolly = not zooms

    def GetDollyToZoom(self) -> bool:
        return not self._viewer._ortho_dolly


class TGLAutoRotator(TObject):
    """``TGLAutoRotator``: the camera turning on its own, ``WPhi`` radians a second."""

    def __init__(self, viewer: Any) -> None:
        super().__init__()
        self._viewer = viewer
        self.fDt, self.fWPhi, self.fWTheta, self.fATheta = 0.01, 0.40, 0.15, 0.5
        self.fWDolly, self.fADolly, self._running = 0.30, 0.4, False

    def Start(self) -> None:
        self._running = True
        self._viewer._view_call("rotate", True, self.fWPhi * 0.04)  # the page turns every 40 ms

    def Stop(self) -> None:
        self._running = False
        self._viewer._view_call("rotate", False)

    def IsRunning(self) -> bool:
        return self._running

    def GetDt(self) -> float:
        return self.fDt

    def SetDt(self, dt: float) -> None:
        self.fDt = float(dt)

    def GetWPhi(self) -> float:
        return self.fWPhi

    def SetWPhi(self, w: float) -> None:
        self.fWPhi = float(w)
        if self._running:
            self.Start()

    def GetWTheta(self) -> float:
        return self.fWTheta

    def SetWTheta(self, w: float) -> None:
        self.fWTheta = float(w)

    def GetATheta(self) -> float:
        return self.fATheta

    def SetATheta(self, a: float) -> None:
        self.fATheta = float(a)

    def GetWDolly(self) -> float:
        return self.fWDolly

    def SetWDolly(self, w: float) -> None:
        self.fWDolly = float(w)

    def GetADolly(self) -> float:
        return self.fADolly

    def SetADolly(self, a: float) -> None:
        self.fADolly = float(a)


class TGLViewer(TObject):
    """``TGLViewer(pad)``: the 3-D objects of ``pad`` - or of what it is shown - in OpenGL's
    place: style, camera, colours, guides, clip, pictures."""

    (kCameraPerspXOZ, kCameraPerspYOZ, kCameraPerspXOY, kCameraOrthoXOY, kCameraOrthoXOZ,
     kCameraOrthoZOY, kCameraOrthoZOX, kCameraOrthoXnOY, kCameraOrthoXnOZ, kCameraOrthoZnOY,
     kCameraOrthoZnOX) = range(11)  # fmt: skip
    #: The type those are of, which a program declares a camera of, or casts a number to.
    ECameraType = int
    kPushStd, kPushCamCenter, kPushAnnotate = 0, 1, 2
    kDragNone, kDragCameraRotate, kDragCameraTruck, kDragCameraDolly, kDragOverlay = range(5)

    #: ``fgInitW``, ``fgInitH``: the viewer's window's size when it opens.
    WIDTH, HEIGHT = 780, 670

    #: Its pictures' size: the GL area of that window - less ROOT's editor and menu bar -
    #: in the screen's points, times the screen's pixels to a point, as ROOT saves them.
    PICTURE_WIDTH, PICTURE_HEIGHT = 574, 643

    def __init__(self, pad: Any = None, *geometry: Any) -> None:
        super().__init__()
        from ..geom.manager import on_modified

        self.fPad = pad
        self._style, self._camera = TGLRnrCtx.kFill, self.kCameraPerspXOZ
        self._axes = TGLUtil.kAxesNone
        self._reference: list[float] | None = None
        self._depth: int | None = None
        self._clip_set = TGLClipSet(self)
        self._rotator: TGLAutoRotator | None = None
        self._lights = TGLLightSet()
        self._ortho_rotate = self._ortho_dolly = False
        self._shown: list[Any] = []
        self._by_path: dict[str, Any] = {}
        #: Each piece's volume drawn and the nodes down to it, for finding what is beneath.
        self._lineage: dict[str, tuple[Any, ...]] = {}
        self._extent: Any = None
        self._listeners: dict[str, list[Callable[..., Any]]] = {"Clicked": []}
        self._looks: dict[str, Any] = {}
        self._view: Any = None
        self._stale = True
        self.fResetCamerasOnUpdate, self.fPictureFileName = True, "viewer.jpg"
        self._width, self._height = (int(geometry[2]), int(geometry[3])) if len(geometry) >= 4 \
            else (self.PICTURE_WIDTH, self.PICTURE_HEIGHT)  # fmt: skip
        self._colours_for(pad)
        on_modified(self._geometry_changed)

    def _colours_for(self, pad: Any) -> None:
        """ROOT's start: a viewer of a pad takes the pad's colours, one of its own is dark."""
        if pad is None:
            self.UseDarkColorSet()
            return
        self._background = _hex(int(pad.GetFillColor()))
        self._foreground = _hex(int(pad.GetLineColor()))

    # -- the view it draws into ----------------------------------------------------------

    def _make_view(self, parent: Any = None) -> Any:
        """The widget this viewer draws into, made the first time it is needed."""
        if self._view is None:
            _application()
            from ...gui.glviewer import GLView

            self._view = GLView(parent)
            self._view.on_picked.append(self._picked)
            self._view.on_depth.append(self._depth_asked)
            self._view.apply(**self._settings())
            self._view.camera(self._camera)
            self._stale = True
        return self._view

    def _settings(self) -> dict[str, Any]:
        return {"style": self._style, "background": self._background,
                "foreground": self._foreground, "axes": self._axes,
                "reference": self._reference, "clip": self._clip_set.page_clip(),
                **self._looks}  # fmt: skip

    def _send(self, **changes: Any) -> None:
        if self._view is not None:
            self._view.apply(**changes)

    def _view_call(self, name: str, *args: Any) -> None:
        if self._view is not None:
            getattr(self._view, name)(*args)

    def GetView(self) -> Any:
        """xrdroot's: the Qt widget the viewer draws into - :class:`xrdroot.gui.glviewer.GLView`
        - with the scene built in it."""
        view = self._make_view()
        self._refresh()
        return view

    # -- what it shows ---------------------------------------------------------------------

    def _objects(self) -> list[Any]:
        if self._shown:
            return list(self._shown)
        return list(self.fPad.GetListOfPrimitives()) if self.fPad is not None else []

    def show_object(self, obj: Any) -> None:
        """xrdroot's: show ``obj`` - a volume, node or geometry - whatever pad there is."""
        self._shown = [obj]
        self._stale = True
        self._refresh()

    def _pieces(self) -> list[Any]:
        from .glpieces import pieces_of

        self._by_path, self._lineage = {}, {}
        made: list[Any] = []
        for obj in self._objects():
            made += pieces_of(obj, self._depth, self._by_path, self._lineage)
        return made

    def _refresh(self) -> None:
        """The scene built again - once, however many changes asked for it - and shown."""
        if self._view is None or not self._stale:
            return
        self._stale = False
        pieces = self._pieces()
        extent = _extent_of(pieces)
        first = self._extent is None
        self._view.load(pieces, reset=first)
        if pieces and self._view.panel is not None:  # the depth drawn, chosen or automatic
            self._view.panel.show_depth(max(piece.depth for piece in pieces))
        if first or (self.fResetCamerasOnUpdate and extent != self._extent):
            self._view.reset_camera()
        self._extent = extent

    def _geometry_changed(self, manager: Any) -> None:
        del manager
        self._stale = True
        if self._view is not None:
            from ...gui.browser.qt import single_shot

            single_shot(0, self._refresh)

    # -- ROOT's interface: drawing ---------------------------------------------------------

    def PadPaint(self, pad: Any) -> None:
        """``PadPaint``: the pad's objects drawn again, as ``TPad::Update`` asks."""
        self.fPad = pad
        self._geometry_changed(None)

    def UpdateScene(self, redraw: bool = True) -> None:
        """``UpdateScene``: what is shown built again from the pad - or the object shown."""
        self._stale = True
        self._make_view()
        self._refresh()
        if redraw:
            self.RequestDraw()

    def RequestDraw(self, lod: int = TGLRnrCtx.kLODMed) -> None:
        """``RequestDraw``: everything asked of the viewer drawn now."""
        del lod
        if self._view is not None:
            self._refresh()
            self._view.settle()

    def DoDraw(self, swap_buffers: bool = True) -> None:
        del swap_buffers
        self.RequestDraw()

    def ResetCameras(self) -> None:
        self._view_call("reset_camera")

    def ResetCamerasAfterNextUpdate(self) -> None:
        self._extent = None

    def ResetCurrentCamera(self) -> None:
        """``ResetCurrentCamera``: the camera in use put back where it starts."""
        self._view_call("reset_camera")

    def GetResetCamerasOnUpdate(self) -> bool:
        return self.fResetCamerasOnUpdate

    def SetResetCamerasOnUpdate(self, reset: bool) -> None:
        """Whether the camera goes back to the start when the scene changes size - when its
        contents only change it stays where it is looking, as a user turning it expects."""
        self.fResetCamerasOnUpdate = bool(reset)

    # -- style and camera ------------------------------------------------------------------

    def SetStyle(self, style: int) -> None:
        """``SetStyle``: ``TGLRnrCtx::kFill``, ``kOutline`` or ``kWireFrame``."""
        self._style = int(style)
        self._send(style=self._style)

    def Style(self) -> int:
        return self._style

    def SetCurrentCamera(self, camera: int) -> None:
        """``SetCurrentCamera(TGLViewer::ECameraType)``: look through another camera."""
        if not 0 <= int(camera) <= self.kCameraOrthoZnOX:
            from ..core.messages import Error

            Error("TGLViewer::SetCurrentCamera", "invalid camera type")
            return
        self._camera = int(camera)
        self._view_call("camera", self._camera)

    def CurrentCamera(self) -> TGLCamera:
        return self.RefCamera(self._camera)

    def RefCamera(self, camera: int) -> TGLCamera:
        made = TGLPerspectiveCamera if camera <= self.kCameraPerspXOY else TGLOrthoCamera
        return made(self, int(camera))

    def GetLightSet(self) -> TGLLightSet:
        return self._lights

    def GetAutoRotator(self) -> TGLAutoRotator:
        if self._rotator is None:
            self._rotator = TGLAutoRotator(self)
        return self._rotator

    def SetAutoRotator(self, rotator: TGLAutoRotator) -> None:
        self._rotator = rotator

    # -- colours and guides ----------------------------------------------------------------

    def UseDarkColorSet(self) -> None:
        self._background, self._foreground = "#000000", "#ffffff"
        self._send(background=self._background, foreground=self._foreground)

    def UseLightColorSet(self) -> None:
        self._background, self._foreground = "#ffffff", "#000000"
        self._send(background=self._background, foreground=self._foreground)

    def SwitchColorSet(self) -> None:
        if self.IsColorSetDark():
            self.UseLightColorSet()
        else:
            self.UseDarkColorSet()

    def IsColorSetDark(self) -> bool:
        red, green, blue = (int(self._background[at: at + 2], 16) for at in (1, 3, 5))
        return 0.3 * red + 0.59 * green + 0.11 * blue < 128

    def SetClearColor(self, colour: int) -> None:
        """``SetClearColor``: the background, as a ROOT colour index."""
        self._background = _hex(int(colour))
        self._send(background=self._background)

    def SetGuideState(self, axes: int, depth_test: bool, reference: bool,
                      position: Any = None) -> None:  # fmt: skip
        """``SetGuideState(axesType, axesDepthTest, referenceOn, referencePos)``."""
        del depth_test
        self._axes = int(axes)
        where = [float(position[i]) for i in range(3)] if position is not None else [0.0] * 3
        self._reference = where if reference else None
        self._send(axes=self._axes, reference=self._reference)

    def SetDrawCameraCenter(self, draw: bool) -> None:
        """``SetDrawCameraCenter``: a marker where the camera looks - the scene's centre."""
        self._reference = list(_centre(self._extent)) if draw else None
        self._send(reference=self._reference)

    def GetClipSet(self) -> TGLClipSet:
        return self._clip_set

    # -- xrdroot's own: looking inside -------------------------------------------------------

    def SetExplode(self, factor: float) -> None:
        """xrdroot's: each piece moved out from the centre by ``factor`` of its distance."""
        self._looks["explode"] = float(factor)
        self._send(explode=float(factor))

    def SetOpacity(self, factor: float) -> None:
        """xrdroot's: every piece's opacity multiplied by ``factor``."""
        self._looks["opacity"] = float(factor)
        self._send(opacity=float(factor))

    def SetVisLevel(self, depth: int) -> None:
        """xrdroot's: shown down to ``depth`` - for this viewer, whatever the geometry's is."""
        self._depth_asked(int(depth))
        if self._view is not None and self._view.panel is not None:
            self._view.panel.show_depth(int(depth))

    def _depth_asked(self, depth: int) -> None:
        self._depth = int(depth)
        self._stale = True
        self._refresh()

    def path_of(self, obj: Any) -> str:
        """xrdroot's: the first piece that is ``obj`` - a node, or a volume - or lies beneath
        it, as a divided volume's slices lie beneath it; ``""`` when nothing shown does."""
        for path, shown in self._by_path.items():
            line = self._lineage.get(path, (shown,))
            if any(_is(each, obj) for each in line):
                return path
        return ""

    def Pick(self, path: str) -> None:
        """xrdroot's: pick the piece at ``path`` (``ALEF/ECAL_1``), as a click does."""
        self._view_call("pick", str(path))

    def HidePicked(self) -> None:
        self._view_call("hide_picked")

    def IsolatePicked(self) -> None:
        self._view_call("isolate_picked")

    def ShowAll(self) -> None:
        self._view_call("show_all")

    # -- picking ----------------------------------------------------------------------------

    def _picked(self, path: str) -> None:
        picked = self._by_path.get(path)
        for slot in list(self._listeners["Clicked"]):
            slot(picked)

    def GetSelected(self) -> Any:
        """``GetSelected``: the node - or volume - picked, or ``None``."""
        return self._by_path.get(self._view.picked) if self._view is not None else None

    def Connect(self, signal: str, slot: Callable[..., Any]) -> None:
        """Listen to ``Clicked(TObject*)``: what a click in the viewer picked."""
        self._listeners.setdefault(signal.split("(")[0], []).append(slot)

    # -- pictures ---------------------------------------------------------------------------

    def GetPictureFileName(self) -> str:
        return self.fPictureFileName

    def SetPictureFileName(self, name: str) -> None:
        self.fPictureFileName = str(name)

    def SavePicture(self, name: Any = None) -> bool:
        """``SavePicture``: what the viewer shows saved, at its size in the screen's pixels."""
        ratio = self._pixel_ratio()
        return self._saved(str(name) if name is not None else self.fPictureFileName,
                           round(self._width * ratio), round(self._height * ratio))  # fmt: skip

    def _pixel_ratio(self) -> float:
        """The screen's pixels to a point: 2 on a Retina screen, 1 off a screen."""
        view = self._make_view()
        return float(view.widget.devicePixelRatioF())

    def SavePictureWidth(self, name: str, width: int, scale: bool = True) -> bool:
        del scale
        return self._saved(str(name), int(width), round(int(width) * self._height / self._width))

    def SavePictureHeight(self, name: str, height: int, scale: bool = True) -> bool:
        del scale
        return self._saved(str(name), round(int(height) * self._width / self._height), int(height))

    def SavePictureScale(self, name: str, scale: float) -> bool:
        return self._saved(str(name), round(self._width * scale), round(self._height * scale))

    def _saved(self, name: str, width: int, height: int) -> bool:
        view = self._make_view()
        self._refresh()
        if name.lower().endswith(".gif"):
            return _gif(view, name, width, height)
        return bool(view.picture(name, width, height))

    def Close(self) -> None:
        if self._view is not None:
            self._view.close()
            self._view = None


class TViewer3DPad(TObject):
    """``TViewer3DPad``: the pad's own drawing of its 3-D objects - which is the pad."""

    def __init__(self, pad: Any) -> None:
        super().__init__()
        self.fPad = pad

    def PadPaint(self, pad: Any) -> None:
        """Nothing to do: the pad paints its own 3-D objects as it paints the rest."""

    def PreferLocalFrame(self) -> bool:
        return False

    def BeginScene(self) -> None:
        """Nothing to begin: the pad paints its objects itself."""

    def EndScene(self) -> None:
        """Nothing to end: the pad paints its objects itself."""


def _is(placed: Any, obj: Any) -> bool:
    """Whether ``placed`` - a node or a volume - is ``obj``, or places it."""
    return placed is obj or getattr(placed, "GetVolume", lambda: None)() is obj


def _application() -> Any:
    """Qt's application, made off a screen where there is none - pictures need no screen."""
    from ...gui.browser.qt import application, has_display

    if not has_display():
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return application()


def _extent_of(pieces: list[Any]) -> Any:
    if not pieces:
        return None
    import numpy as np

    every = np.concatenate([np.asarray(piece.mesh.points) for piece in pieces])
    return tuple(every.min(axis=0).round(6)), tuple(every.max(axis=0).round(6))


def _centre(extent: Any) -> tuple[float, float, float]:
    if extent is None:
        return 0.0, 0.0, 0.0
    low, high = extent
    return tuple((float(a) + float(b)) / 2 for a, b in zip(low, high, strict=True))  # type: ignore[return-value]


def _gif(view: Any, name: str, width: int, height: int) -> bool:
    """A GIF, which the page cannot write: its PNG, converted by Pillow."""
    try:
        from PIL import Image
    except ImportError:
        raise UnsupportedFeatureError(
            "saving the 3-D viewer as a GIF needs Pillow, which is not installed: "
            "pip install pillow - or save it as a PNG"
        ) from None
    png = name[:-4] + ".xrdroot-tmp.png"
    if not view.picture(png, width, height):
        return False
    with Image.open(png) as image:
        image.convert("RGB").save(name)
    os.remove(png)
    return True


def viewer_for_pad(pad: Any, kind: str = "") -> Any:
    """``TVirtualPad::GetViewer3D(type)``: the pad's GL viewer - opened as a window of its
    own, as ROOT opens one - for ``"ogl"``, or the pad's own drawing for ``"pad"``."""
    wanted = str(kind or "pad").lower()
    held = getattr(pad, "_viewer3d", None)
    if wanted in ("ogl", "gl"):
        if not isinstance(held, TGLViewer):
            from .glwindows import TGLSAViewer

            held = TGLSAViewer(pad)
            pad._viewer3d = held
        return held
    if wanted == "x3d":
        raise UnsupportedFeatureError(
            "the X3D viewer is not supported by xrdroot: use GetViewer3D(\"ogl\"), whose "
            "viewer turns, clips and saves pictures"
        )
    if held is None:
        held = TViewer3DPad(pad)
        pad._viewer3d = held
    return held
