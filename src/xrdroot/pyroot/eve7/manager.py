"""``REveManager``: the one event display there is - its scenes, its viewers, its geometries.

``REveManager::Create`` makes it and sets ``gEve``. In ROOT it then serves pages to web browsers;
in batch mode, as here, it serves none, and everything else is the same: the scenes are built and
numbered, and each element can say what a page would have been sent of it.
"""

from __future__ import annotations

import os
from typing import Any

from ..graphics.colors import TColor
from .base import Rooted
from .element import MANAGER, REveElement, live_manager
from .scene import REveScene, REveSceneList, REveViewer, REveViewerList
from .selection import REveSelection

__all__ = ["REveManager"]

#: How near in each channel a colour asked for is to one there is and is that one, once there is
#: a display, which may have as many colours as it has elements.
COLOR_THRESHOLD = 0.1
#: What ROOT prints where a window is opened to other machines than this one.
WARNING = """
WARNING!
Disabling loopback mode may leads to security problem.
See https://root.cern/about/security/ for more information.
"""


class REveManager(Rooted):
    """``REveManager``: made once, by ``Create``."""

    class ChangeGuard:
        """``REveManager::ChangeGuard``: changes are made for as long as it is there."""

        def __init__(self) -> None:
            live_manager().BeginChange()
            self._open = True

        def __enter__(self) -> Any:
            return self

        def __exit__(self, *how: Any) -> None:
            if self._open:
                self._open = False
                live_manager().EndChange()

        def __del__(self) -> None:
            if live_manager() is not None:
                self.__exit__()

    def __init__(self) -> None:
        if MANAGER:
            raise ValueError("REveManager::REveManager there can be only one REve!")
        MANAGER.append(self)
        TColor.SetColorThreshold(COLOR_THRESHOLD)
        self.fElementIdMap: dict[int, Any] = {}
        self.fLastElementId = 0
        self.fVizDB: dict[str, Any] = {}
        self.fVizDBReplace = self.fVizDBUpdate = True
        self.fGeometries: dict[str, Any] = {}
        self.fGeometryAliases: dict[str, str] = {}
        self.fWebWindow: Any = None
        self._build()

    def _build(self) -> None:
        """The tree every display starts with, in the order its numbers come from."""
        self.fWorld = REveScene("EveWorld", "Top-level Eve Scene")
        self.AssignElementId(self.fWorld)
        self.fSelectionList = REveElement("Selection List")
        self.fSelectionList.SetChildClass(REveSelection.Class())
        self.fWorld.AddElement(self.fSelectionList)
        self.fSelection = REveSelection("Global Selection", "", 632, 880)
        self.fSelection.SetIsMaster(True)
        self.fSelectionList.AddElement(self.fSelection)
        self.fHighlight = REveSelection("Global Highlight", "", 416, 432)
        self.fHighlight.SetIsHighlight(True)
        self.fSelectionList.AddElement(self.fHighlight)
        self.fViewers = REveViewerList("Viewers")
        self.fWorld.AddElement(self.fViewers)
        self.fScenes = REveSceneList("Scenes")
        self.fWorld.AddElement(self.fScenes)
        self.fGlobalScene = self.SpawnNewScene("Geometry scene")
        self.fEventScene = self.SpawnNewScene("Event scene")
        viewer = self.SpawnNewViewer("Default Viewer")
        viewer.AddScene(self.fGlobalScene)
        viewer.AddScene(self.fEventScene)

    @staticmethod
    def Create() -> REveManager:
        """``Create``: make the display, or give the one there is."""
        return live_manager() if MANAGER else REveManager()

    @staticmethod
    def Terminate() -> None:
        """``Terminate``: the display is gone, and ``gEve`` with it."""
        MANAGER.clear()

    # -- its parts

    def GetWorld(self) -> REveScene:
        return self.fWorld

    def GetScenes(self) -> REveSceneList:
        return self.fScenes

    def GetViewers(self) -> REveViewerList:
        return self.fViewers

    def GetGlobalScene(self) -> REveScene:
        return self.fGlobalScene

    def GetEventScene(self) -> REveScene:
        return self.fEventScene

    def GetSelection(self) -> REveSelection:
        return self.fSelection

    def GetHighlight(self) -> REveSelection:
        return self.fHighlight

    def GetDefaultViewer(self) -> Any:
        return self.fViewers.FirstChild()

    def SpawnNewScene(self, name: Any, title: Any = "") -> REveScene:
        scene = REveScene(name, title)
        self.fScenes.AddElement(scene)
        return scene

    def SpawnNewViewer(self, name: Any, title: Any = "") -> REveViewer:
        viewer = REveViewer(name, title)
        self.fViewers.AddElement(viewer)
        return viewer

    # -- elements

    def AssignElementId(self, element: Any) -> None:
        self.fLastElementId += 1
        element.fElementId = self.fLastElementId
        self.fElementIdMap[self.fLastElementId] = element

    def FindElementById(self, number: int) -> Any:
        return self.fElementIdMap.get(int(number))

    def PreDeleteElement(self, element: Any) -> None:
        """``PreDeleteElement``: an element is going: it has no number and is not selected."""
        if isinstance(element, REveScene):
            self.fViewers.SceneDestructing(element)
        self.fElementIdMap.pop(element.fElementId, None)
        element.fElementId = 0

    def AddElement(self, element: Any, parent: Any = None) -> None:
        (self.fEventScene if parent is None else parent).AddElement(element)

    def AddGlobalElement(self, element: Any, parent: Any = None) -> None:
        self.AddElement(element, self.fGlobalScene if parent is None else parent)

    def RemoveElement(self, element: Any, parent: Any) -> None:
        parent.RemoveElement(element)

    def ClearAllSelections(self) -> None:
        self.fSelection.ClearSelection()
        self.fHighlight.ClearSelection()

    # -- changes

    def BeginChange(self) -> None:
        self.fWorld.BeginAcceptingChanges()
        self.fScenes.BeginAcceptingChanges()

    def EndChange(self) -> None:
        self.fScenes.EndAcceptingChanges()
        self.fWorld.EndAcceptingChanges()

    def FullRedraw3D(self, cameras: Any = False, logicals: Any = False) -> None:
        """``FullRedraw3D``: what the classic display had and this one has no need of, which is
        all ROOT does with it: say so."""
        del cameras, logicals
        print("REveManager::FullRedraw3D() obsolete")

    def DoRedraw3D(self) -> None:
        print("REveManager::DoRedraw3D() obsolete")

    def RegisterRedraw3D(self) -> None:
        print("REveManager::RegisterRedraw3D() obsolete")

    def DisableRedraw(self) -> None:
        print("REveManager::DisableRedraw obsolete ")

    def EnableRedraw(self) -> None:
        print("REveManager::EnableRedraw obsolete ")

    def Redraw3D(self, cameras: Any = False, logicals: Any = False) -> None:
        print(f"REveManager::Redraw3D oboslete {int(bool(cameras))} {int(bool(logicals))}")

    # -- models of how elements look, kept by a tag

    def InsertVizDBEntry(self, tag: Any, model: Any, replace: Any = None,
                         update: Any = None) -> bool:  # fmt: skip
        """``InsertVizDBEntry``: keep a model under a tag; whether it was kept. One kept there
        already is replaced, or given the new one's looks, or left as it is."""
        replace = self.fVizDBReplace if replace is None else bool(replace)
        update = self.fVizDBUpdate if update is None else bool(update)
        before = self.fVizDB.get(str(tag))
        if before is not None and not replace:
            return False
        if before is not None and update:
            before.CopyVizParams(model)
            return True
        model.IncDenyDestroy()
        model.SetRnrChildren(False)
        model.SetVizTag(tag)
        self.fVizDB[str(tag)] = model
        return True

    def FindVizDBEntry(self, tag: Any) -> Any:
        return self.fVizDB.get(str(tag))

    def GetVizDBReplace(self) -> bool:
        return self.fVizDBReplace

    def SetVizDBReplace(self, on: Any) -> None:
        self.fVizDBReplace = bool(on)

    def GetVizDBUpdate(self) -> bool:
        return self.fVizDBUpdate

    def SetVizDBUpdate(self, on: Any) -> None:
        self.fVizDBUpdate = bool(on)

    # -- geometries

    def GetGeometry(self, filename: Any) -> Any:
        """``GetGeometry``: the geometry a file holds, read once, with ROOT's line on it."""
        from ..geom import TGeoManager

        name = os.path.expandvars(str(filename))
        if name in self.fGeometries:
            return self.fGeometries[name]
        print(f"REveManager::GetGeometry loading: '{filename}' -> '{name}'.")
        found = TGeoManager.Import(name)
        if found is None:
            raise ValueError(f"REveManager::GetGeometry TGeoManager::Import() failed for '{name}'.")
        self.fGeometries[name] = found
        return found

    def RegisterGeometryAlias(self, alias: Any, filename: Any) -> None:
        self.fGeometryAliases[str(alias)] = str(filename)

    def GetGeometryByAlias(self, alias: Any) -> Any:
        if str(alias) not in self.fGeometryAliases:
            raise ValueError(f"REveManager::GetGeometry geometry alias '{alias}' not registered.")
        return self.GetGeometry(self.fGeometryAliases[str(alias)])

    def GetDefaultGeometry(self) -> Any:
        return self.GetGeometryByAlias("Default")

    # -- the page

    def AllowMultipleRemoteConnections(self, loopback: Any = True, key: Any = True) -> None:
        """``AllowMultipleRemoteConnections``: nobody connects here; opening the display to
        other machines is warned of, as ROOT warns."""
        del key
        if not loopback:
            print(WARNING)

    def AddLocation(self, name: Any, path: Any) -> None:
        """``AddLocation``: where the page would find its own files; none is served."""

    SetDefaultHtmlPage = SetClientVersion = SetHttpPublic = AddLocation

    def GetWebWindow(self) -> Any:
        """``GetWebWindow``: the window the display is in, which nobody is connected to."""
        if self.fWebWindow is None:
            from ..web import RWebWindow

            self.fWebWindow = RWebWindow.Create()
        return self.fWebWindow

    def Show(self, args: Any = "") -> None:
        """``Show``: open the display in a browser, which ROOT does not do in batch mode: the
        scenes are there and nobody is sent them."""
        del args
        self.GetWebWindow()
