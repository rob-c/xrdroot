"""``RGeomViewer`` and ``RGeomHierarchy``: the pages that draw a geometry, and list its nodes.

In batch mode ROOT's viewer makes its description of the geometry and then no window: ``Show``
does nothing, ``Update`` has nobody to tell, and there is no address to give. So here; a picture
of the page, which needs a browser to draw it, is refused.
"""

from __future__ import annotations

from typing import Any, NoReturn

from ...errors import UnsupportedFeatureError
from .geomdata import TERSE, RGeomDescription
from .rwebwindow import _shown

__all__ = ["RGeomHierarchy", "RGeomViewer"]


class RGeomViewer:
    """``ROOT::RGeomViewer``: a geometry, what of it to draw, and a page to draw it in."""

    __cpp_name__ = "ROOT::RGeomViewer"

    def __init__(self, manager: Any = None, name: Any = "") -> None:
        self._manager, self._volume, self._title = None, "", ""
        self._listed = self._columns = True
        self._description = RGeomDescription()
        self._description.SetJsonComp(TERSE)
        if manager is not None:
            self.SetGeometry(manager, name)

    def Description(self) -> RGeomDescription:
        return self._description

    # -- what is drawn

    def SetGeometry(self, manager: Any, name: Any = "") -> None:
        """``SetGeometry``: the geometry to draw, or only the first place of a volume of it."""
        self._manager = manager
        self.SelectVolume(name)

    def SelectVolume(self, name: Any) -> None:
        """``SelectVolume``: draw only the first place of that volume; all of it for no name."""
        self._volume = str(name) if self._manager is not None else ""
        self._description.Build(self._manager, self._volume)
        self.Update()

    def SetOnlyVolume(self, volume: Any) -> None:
        """``SetOnlyVolume``: draw that volume as if it were a geometry of its own."""
        self._manager = None
        self._description.Build(volume)
        self.Update()

    def SetLimits(self, places: Any = 5000, faces: Any = 100000) -> None:
        self._description.config.maxnumnodes = int(places)
        self._description.config.maxnumfaces = int(faces)
        self._description.ClearDrawData()

    def SetVisLevel(self, level: Any = 3) -> None:
        self._description.config.vislevel = int(level)
        self._description.ClearDrawData()

    def SetTopVisible(self, on: Any = True) -> None:
        self._description.config.showtop = bool(on)
        self._description.ClearDrawData()

    def SetDrawOptions(self, options: Any) -> None:
        self._description.config.drawopt = str(options)
        self._description.ClearDrawData()

    # -- the page

    def SetTitle(self, title: Any) -> None:
        self._title = str(title)

    def GetTitle(self) -> str:
        return self._title

    def SetShowHierarchy(self, on: Any = True) -> None:
        self._listed = bool(on)

    def GetShowHierarchy(self) -> bool:
        return self._listed

    def SetShowColumns(self, on: Any = True) -> None:
        self._columns = bool(on)

    def GetShowColumns(self) -> bool:
        return self._columns

    def Show(self, args: Any = "", always_new: Any = False) -> None:
        """``Show``: nothing, as in ROOT's batch mode."""
        del always_new
        _shown("RGeomViewer", args)

    def Update(self) -> None:
        """``Update``: tell the page, of which there is none."""

    def GetWindow(self) -> None:
        """``GetWindow``: none is made in batch mode."""

    def GetWindowAddr(self) -> str:
        return ""

    def GetWindowUrl(self, remote: Any = True) -> str:
        del remote
        return ""

    def ClearOnClose(self, handle: Any) -> None:
        """``ClearOnClose``: let go of ``handle`` when the page is closed; none is open."""

    def SaveImage(self, name: Any = "geometry.png", width: Any = 0, height: Any = 0) -> NoReturn:
        raise UnsupportedFeatureError(
            f"RGeomViewer::SaveImage({str(name)!r}) is not supported: it is the page's own "
            "picture, and xrdroot runs no browser to draw the page in; TGeoVolume::Draw draws "
            "the geometry in a canvas, which SaveAs writes to a picture")

    def SaveAsMacro(self, name: Any) -> NoReturn:
        raise UnsupportedFeatureError(
            f"RGeomViewer::SaveAsMacro({str(name)!r}) is not supported: it writes the whole "
            "geometry as C++, which xrdroot does not; TGeoManager::Export writes it to a ROOT "
            "or a GDML file, and RGeomDescription::SavePrimitive writes what is set here")


class RGeomHierarchy:
    """``ROOT::RGeomHierarchy``: the list of a description's nodes, on a page of its own."""

    __cpp_name__ = "ROOT::RGeomHierarchy"

    def __init__(self, description: RGeomDescription, threads: Any = False) -> None:
        del threads
        self._description = description

    def Description(self) -> RGeomDescription:
        return self._description

    def Show(self, args: Any = "") -> None:
        """``Show``: nothing, as in ROOT's batch mode."""
        _shown("RGeomHierarchy", args)

    def Update(self) -> None:
        """``Update``: tell the page, of which there is none."""

    def BrowseTo(self, name: Any) -> None:
        """``BrowseTo``: have the page open its list at a node; there is no page."""

    def ClearOnClose(self, handle: Any) -> None:
        """``ClearOnClose``: let go of ``handle`` when the page is closed; none is open."""
