"""Scenes and viewers: the trees that are shown, and the cameras they are shown to.

A scene of ROOT's notes which of its elements changed for the pages that show it, and notes no
change while there are none, as in batch mode; only what was taken out of it is noted always.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from .base import accessors
from .element import REveElement, live_manager
from .vectors import REveVector

__all__ = ["REveScene", "REveSceneInfo", "REveSceneList", "REveViewer", "REveViewerList"]


@accessors(Mandatory=bool, IsOverlay=bool, Hierarchical=bool)
class REveScene(REveElement):
    """``REveScene``: a tree of elements that is shown, and what changed in it."""

    def __init__(self, name: Any = "REveScene", title: Any = "") -> None:
        super().__init__(name, title)
        self.fScene = self
        self.fMandatory, self.fIsOverlay, self.fHierarchical = True, False, False
        self.fRemovedElements: list[int] = []
        self.fCommands: list[dict[str, Any]] = []
        self.fDenyDestroy = 1

    def SingleRnrState(self) -> bool:
        return True

    def AddCommand(self, name: Any, icon: Any, element: Any, action: Any) -> None:
        """``AddCommand``: a button of the page's: what it says, and the method it calls."""
        self.fCommands.append({
            "name": str(name), "icon": str(icon), "func": str(action),
            "elementid": element.GetElementId(), "elementclass": element.IsA().GetName(),
        })  # fmt: skip

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core.update(Mandatory=self.fMandatory, IsOverlay=self.fIsOverlay)
        return size

    def IsChanged(self) -> bool:
        return bool(self.fRemovedElements)

    def HasSubscribers(self) -> bool:
        """``HasSubscribers``: does a page show the scene? None does, in batch mode."""
        return False

    def IsAcceptingChanges(self) -> bool:
        """``IsAcceptingChanges``: are changes noted? Not while no page shows the scene."""
        return self.HasSubscribers()

    def BeginAcceptingChanges(self) -> None:
        """``BeginAcceptingChanges``: note the changes from now on, for the pages there are."""

    def EndAcceptingChanges(self) -> None:
        """``EndAcceptingChanges``: note no more of them."""

    def SceneElementChanged(self, element: Any) -> None:
        """``SceneElementChanged``: note that one, which nothing calls for while no page does."""

    def SceneElementRemoved(self, number: int) -> None:
        self.fRemovedElements.append(number)


class REveSceneList(REveElement):
    """``REveSceneList``: every scene there is."""

    def __init__(self, name: Any = "REveSceneList", title: Any = "") -> None:
        super().__init__(name, title)
        self.SetChildClass(REveScene.Class())

    def AnyChanges(self) -> bool:
        return any(scene.IsChanged() for scene in self.fChildren)

    def BeginAcceptingChanges(self) -> None:
        """``BeginAcceptingChanges``: each scene's, for the pages there are."""

    def EndAcceptingChanges(self) -> None:
        """``EndAcceptingChanges``: each scene's."""

    def DestroyScenes(self) -> None:
        for scene in list(self.fChildren):
            scene.fDenyDestroy = 0
            scene.Destroy()


class REveSceneInfo(REveElement):
    """``REveSceneInfo``: that a viewer shows a scene."""

    def __init__(self, viewer: Any, scene: Any) -> None:
        super().__init__(f"SI - {scene.GetName()}",
                         f"REveSceneInfo of scene '{scene.GetName()}'")  # fmt: skip
        self.fViewer, self._shows = viewer, scene

    def GetViewer(self) -> Any:
        return self.fViewer

    def GetScene(self) -> Any:
        return self._shows

    def SingleRnrState(self) -> bool:
        return True

    def AcceptElement(self, element: Any) -> bool:
        del element
        return False

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core["fSceneId"] = self._shows.GetElementId()
        return size


#: The cameras: each one's name, and the two directions it starts from.
CAMERAS = (
    ("PerspXOZ", (-1, 0, 0), (0, 1, 0)), ("PerspYOZ", (0, -1, 0), (0, 0, 1)),
    ("PerspXOY", (-1, 0, 0), (0, 1, 0)), ("OrthoXOY", (0, 0, 1), (0, 1, 0)),
    ("OrthoXOZ", (0, -1, 0), (0, 0, 1)), ("OrthoZOY", (-1, 0, 0), (0, 1, 0)),
    ("OrthoZOX", (0, -1, 0), (1, 0, 0)), ("OrthoXnOY", (0, 0, -1), (0, 1, 0)),
    ("OrthoXnOZ", (0, 1, 0), (0, 0, 1)), ("OrthoZnOY", (1, 0, 0), (0, 1, 0)),
    ("OrthoZnOX", (0, 1, 0), (1, 0, 0)),
)  # fmt: skip


@accessors(Mandatory=bool)
class REveViewer(REveElement):
    """``REveViewer``: a camera, and the scenes before it."""

    (kCameraPerspXOZ, kCameraPerspYOZ, kCameraPerspXOY, kCameraOrthoXOY, kCameraOrthoXOZ,
     kCameraOrthoZOY, kCameraOrthoZOX, kCameraOrthoXnOY, kCameraOrthoXnOZ, kCameraOrthoZnOY,
     kCameraOrthoZnOX) = range(11)  # fmt: skip
    kAxesNone, kAxesOrigin, kAxesEdge = range(3)

    def __init__(self, name: Any = "REveViewer", title: Any = "") -> None:
        super().__init__(name, title)
        self.fCamera = self.fAxesType = 0
        self.fBlackBackground, self.fMandatory = False, True

    def AddScene(self, scene: Any) -> None:
        """``AddScene``: show a scene too, unless it is shown already."""
        if any(info.GetScene() is scene for info in self.fChildren):
            raise ValueError("REveViewer::AddScene scene already in the viewer.")
        self.AddElement(REveSceneInfo(self, scene))

    def SetCameraType(self, kind: int) -> None:
        self.fCamera = int(kind)

    def GetCameraType(self) -> int:
        return self.fCamera

    def SetAxesType(self, kind: int) -> None:
        """``SetAxesType``: axes at the edges, or none; those at the origin are refused."""
        if int(kind) == self.kAxesOrigin:
            raise UnsupportedFeatureError(
                "REveViewer::SetAxesType(kAxesOrigin) draws the axes' labels from a font rendered "
                "to a texture by ROOT's OpenGL library, which xrdroot does not make; kAxesEdge "
                "draws the axes at the edges of the scene"
            )
        self.fAxesType = int(kind)

    def SetBlackBackground(self, on: Any) -> None:
        self.fBlackBackground = bool(on)
        self.StampObjProps()

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        name, *axes = CAMERAS[self.fCamera]
        first, second = (list(REveVector(*axis)) for axis in axes)
        core.update(Mandatory=self.fMandatory, AxesType=self.fAxesType,
                    BlackBg=self.fBlackBackground, UT_PostStream="UT_EveViewerUpdate",
                    camera={"type": name, "V1": first, "V2": second})  # fmt: skip
        return size


class REveViewerList(REveElement):
    """``REveViewerList``: every viewer there is."""

    def __init__(self, name: Any = "REveViewerList", title: Any = "") -> None:
        super().__init__(name, title)
        self.SetChildClass(REveViewer.Class())

    def SceneDestructing(self, scene: Any) -> None:
        """``SceneDestructing``: a scene is going, and no viewer shows it any more."""
        for viewer in self.fChildren:
            for info in list(viewer.RefChildren()):
                if info.GetScene() is scene:
                    viewer.RemoveElement(info)
                    live_manager().PreDeleteElement(info)
