"""``TGLSAViewer`` and ``TGLEmbeddedViewer``: the GL viewer in a window, or in a browser tab.

``TGLSAViewer`` is what ``Draw("ogl")`` opens: "ROOT's GL viewer", 780 by 670,
with ROOT's File, Camera and Help menus beside the viewer's own panel. Made while a
browser is filling a tab - its *Execute Plugin* line, ``new TGLSAViewer(gClient->GetRoot(), 0)`` -
it goes in that tab instead, as ROOT's does. ``TGLEmbeddedViewer`` is the viewer
made for a frame: in a browser, its *OpenGL* tab.

In a browser the viewer follows the tree, beyond ROOT's: a volume, node or
geometry double-clicked is shown, one clicked is picked, and a piece picked in the
viewer is the entry highlighted in the tree. The checkboxes ROOT gives a
geometry's volumes hide and show them here as they do there.
"""

from __future__ import annotations

from typing import Any

from ..core.troot import gROOT
from .glpieces import _volume_of
from .glviewer import TGLViewer
from .signals import Signals

__all__ = ["TGLSAViewer", "TGLEmbeddedViewer"]

#: The camera menu's entries, as ``TGLSAViewer::CreateMenus`` names them.
CAMERA_ENTRIES = (
    "Perspective (Floor XOZ)", "Perspective (Floor YOZ)", "Perspective (Floor XOY)",
    "Orthographic (XOY)", "Orthographic (XOZ)", "Orthographic (ZOY)", "Orthographic (ZOX)",
    "Orthographic (XnOY)", "Orthographic (XnOZ)", "Orthographic (ZnOY)", "Orthographic (ZnOX)",
)  # fmt: skip

#: The pictures the *Save* menu offers: the formats the viewer writes.
SAVES = ("viewer.png", "viewer.jpg", "viewer.svg")


def _pad_of(given: tuple[Any, ...]) -> Any:
    """The pad among either constructor's arguments: ``(pad, format)`` or
    ``(parent, pad, ged, format)`` - the first that is a pad, or ``None``."""
    from .pads import TPad

    return next((each for each in given if isinstance(each, TPad)), None)


def _embedding_browser() -> Any:
    from .rootbrowser import embedding_browser

    return embedding_browser()


def _showing() -> bool:
    from ...gui.browser.qt import has_display

    return not gROOT.IsBatch() and has_display()


class _Frame(Signals):
    """What a program connects to of the frame a viewer sits in: that it was closed."""

    signals = frozenset({"CloseWindow()"})


class _Menus:
    """The viewer's menus - ROOT's File, Camera and Help - for its window or its tab."""

    def __init__(self, viewer: TGLSAViewer) -> None:
        self.viewer = viewer

    def file(self) -> list[Any]:
        viewer = self.viewer
        saves = [(name, "", lambda name=name: viewer.SavePicture(name)) for name in SAVES]
        return [("&Hide Menus", "", viewer.ToggleMenuBarHiding, viewer._menus_hidden),
                ("&Edit Object", "", viewer.ToggleEditObject, viewer._panel_shown()), None,
                ("&Close Viewer", "", viewer.CloseWindow), None, ("&Save", saves),
                ("Save &As...", "", viewer.save_as), None,
                ("&Quit ROOT", "", viewer.quit_root)]  # fmt: skip

    def camera(self) -> list[Any]:
        viewer = self.viewer
        made: list[Any] = [(name, "", lambda kind=kind: viewer.SetCurrentCamera(kind),
                            viewer._camera == kind) for kind, name in enumerate(CAMERA_ENTRIES)]
        return [*made, None,
                ("Ortho allow rotate", "", viewer.ToggleOrthoRotate, viewer._ortho_rotate),
                ("Ortho allow dolly", "", viewer.ToggleOrthoDolly,
                 viewer._ortho_dolly)]  # fmt: skip

    def all(self) -> list[tuple[str, list[Any]]]:
        return [("&File", self.file()), ("&Camera", self.camera()),
                ("&Help", [("Help on GL Viewer...", "", self.viewer.help), None,
                           ("&About ROOT...", "", self.viewer.about)])]  # fmt: skip


class TGLSAViewer(TGLViewer):
    """``TGLSAViewer(pad)``: the viewer in a window of its own - or a browser's tab."""

    #: The window's title, ``TGLSAViewer``'s.
    TITLE = "ROOT's GL viewer"

    def __init__(self, *given: Any) -> None:
        super().__init__(_pad_of(given))
        self._window: Any = None
        self._frame: Any = None
        self._menus_hidden = False
        self._close_entries = True
        browser = _embedding_browser()
        if browser is not None:
            self._frame = _GLFrame(self, browser)
        elif _showing():
            self.Show()

    # -- the window ----------------------------------------------------------------------

    def _made_window(self) -> Any:
        if self._window is None:
            from ...gui.glviewer.window import GLWindow

            made = type("TGLSAFrame", (_Frame, GLWindow), {})
            self._window = made(self._make_view(), self.TITLE, self.WIDTH, self.HEIGHT,
                                _Menus(self).all)  # fmt: skip
        return self._window

    def Show(self) -> None:
        """``Show``: the window opened, the scene built from the pad."""
        self._made_window().show()
        self.UpdateScene(False)

    def GetFrame(self) -> Any:
        """``GetFrame``: what the viewer sits in - its window, or its tab."""
        return self._frame if self._frame is not None else self._made_window()

    def _menus_changed(self) -> None:
        if self._window is not None:
            self._window.rebuild_menus()
        if self._frame is not None:
            self._frame.browser.SwitchMenus()

    def SetCurrentCamera(self, camera: int) -> None:
        super().SetCurrentCamera(camera)
        self._menus_changed()

    def _panel_shown(self) -> bool:
        return self._view is not None and self._view.panel_shown()

    def ToggleEditObject(self) -> None:
        """``ToggleEditObject``: the editor - here, the viewer's panel - shown or hidden."""
        view = self._make_view()
        view.show_panel(not view.panel_shown())
        self._menus_changed()

    def ToggleMenuBarHiding(self) -> None:
        self._menus_hidden = not self._menus_hidden
        if self._window is not None:
            self._window.hide_menus(self._menus_hidden)
        self._menus_changed()

    def EnableMenuBarHiding(self) -> None:
        if not self._menus_hidden:
            self.ToggleMenuBarHiding()

    def DisableMenuBarHiding(self) -> None:
        if self._menus_hidden:
            self.ToggleMenuBarHiding()

    def ToggleOrthoRotate(self) -> None:
        self._ortho_rotate = not self._ortho_rotate
        self._menus_changed()

    def ToggleOrthoDolly(self) -> None:
        self._ortho_dolly = not self._ortho_dolly
        self._menus_changed()

    def DisableCloseMenuEntries(self) -> None:
        self._close_entries = False

    def CloseWindow(self) -> None:
        """``CloseWindow``: the window - or tab - closed, and the viewer with it."""
        if self._frame is not None:
            self._frame.browser.RemoveTab(*self._frame.place())
        if self._window is not None:
            self._window.Emit("CloseWindow()")
            self._window.close()
            self._window = None
        self.Close()
        if self.fPad is not None and getattr(self.fPad, "_viewer3d", None) is self:
            self.fPad._viewer3d = None

    def save_as(self) -> None:
        from ...gui.window import qt_modules

        chosen, _filter = qt_modules()[2].QFileDialog.getSaveFileName(
            None, "Save the viewer's picture", self.fPictureFileName,
            "Pictures (*.png *.jpg *.svg *.gif)",
        )
        if chosen:
            self.SavePicture(chosen)

    def quit_root(self) -> None:
        from .rootbrowser import _terminate

        self.CloseWindow()
        _terminate(0)

    def help(self) -> None:
        _told("Help on GL Viewer", HELP)

    def about(self) -> None:
        _told("About ROOT", "xrdroot: ROOT's classes in Python. The GL viewer draws with plotly "
                            "in Qt's web engine.")  # fmt: skip


class TGLEmbeddedViewer(TGLSAViewer):
    """``TGLEmbeddedViewer(parent, pad, ged, border)``: the viewer in a frame - in a browser,
    its tab. Made with no browser filling a tab, it opens as the stand-alone one does."""


class _GLFrame(_Frame):
    """The viewer as one of a browser's right-hand tabs: its menus, and the tree it follows."""

    kind = "opengl"

    def __init__(self, viewer: TGLSAViewer, browser: Any) -> None:
        self.viewer, self.browser, self.name = viewer, browser, "OpenGL"
        self.widget = viewer._make_view().widget
        self._place = (browser.fEditPos, browser.fEditSubPos)
        browser._embed(self)
        self._tree: Any = None
        viewer.Connect("Clicked(TObject*)", self._picked)
        self._follow(browser)

    def place(self) -> tuple[int, int]:
        return self._place

    def menus(self) -> list[tuple[str, list[Any]]]:
        return _Menus(self.viewer).all()[:2]

    def refresh(self) -> None:
        self.viewer.RequestDraw()

    def close(self) -> None:
        self.viewer.Close()

    def _follow(self, browser: Any) -> None:
        files = browser.file_browser()
        if files is None:
            return
        self._tree = files.fListTree
        self._tree.on_clicked.append(self._clicked)
        self._tree.on_double_clicked.append(self._double_clicked)

    def _clicked(self, item: Any, *_rest: Any) -> None:
        """An entry clicked in the tree: the piece it stands for picked in the viewer."""
        path = self.viewer.path_of(item.GetUserData())
        if path:
            self.viewer.Pick(path)

    def _double_clicked(self, item: Any, *_rest: Any) -> None:
        """A geometry double-clicked in the tree - a volume, a node, or a file's geometry,
        which the file browser has just read - shown in the viewer."""
        shown = _geometry_of(item.GetUserData())
        if shown is not None:
            self.viewer.show_object(shown)

    def _picked(self, obj: Any) -> None:
        """A piece picked in the viewer: its node - or its volume - highlighted in the tree."""
        if self._tree is None or obj is None:
            return
        first = self._tree.GetFirstItem()
        found = self._tree.FindItemByObj(first, obj)
        if found is None and hasattr(obj, "GetVolume"):
            found = self._tree.FindItemByObj(first, obj.GetVolume())
        if found is not None:
            self._tree.HighlightItem(found)
            self._tree.AdjustPosition(found)


def _geometry_of(obj: Any) -> Any:
    """What a tree entry shows in 3-D: a volume, node or geometry itself, or - for a file's
    key of a geometry - the geometry reading it made current, if it is that one."""
    if obj is None:
        return None
    if _volume_of(obj) is not None:
        return obj
    named = getattr(obj, "GetClassName", None)
    if not callable(named) or named() != "TGeoManager":
        return None
    from ..geom.manager import _CURRENT

    read = _CURRENT[0] if _CURRENT else None
    return read if read is not None and read.GetName() == obj.GetName() else None


#: What *Help on GL Viewer* says: the mouse and the keys, as ROOT's help gives them.
HELP = """The viewer turns with the left button held, moves with the middle one (or the
right), and comes nearer or goes further with the wheel. A click picks a piece: its
path, volume, shape and material show below the picture, and the panel can hide it,
or hide everything else.

Keys, as ROOT's: R filled, T outlined, W wireframe; E dark or light background;
+ or J nearer, - or K further; the arrows move the camera; Home puts it back.

Beyond ROOT's viewer, the panel pulls the scene apart, makes it see-through, shows
it deeper or shallower, clips it with a plane or a box, and sets it turning."""


def _told(title: str, text: str) -> None:
    from ...gui.window import qt_modules

    qt_modules()[2].QMessageBox.information(None, title, text)
