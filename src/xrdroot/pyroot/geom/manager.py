"""``TGeoManager`` and ``gGeoManager``: the geometry being built, and everything in it.

Making a ``TGeoManager`` makes it the current geometry, ``gGeoManager``,
as ROOT's constructor does; making a material with no geometry yet makes a
default one first. The manager lists every material, medium, shape,
volume and matrix made while it is current, makes volumes of each shape
(``MakeBox``, ``MakeTube``...), and holds the settings drawing reads - the
visible depth, the visualisation option, the segments a circle is drawn
in. Closing it counts its nodes and levels and says so on standard error,
in ROOT's words, and lays its volumes out for its navigator, which says
where a point is and where a ray goes (:mod:`.aligning`).
"""

from __future__ import annotations

import threading
import weakref
from typing import Any

from ...errors import UnsupportedFeatureError
from ..core.collections import THashList, TObjArray
from ..core.messages import Fatal, Info, Warning
from ..core.objects import TNamed
from .aligning import Aligning
from .changes import changed
from .makers import Makers
from .matrices import LISTED, TGeoHMatrix, gGeoIdentity
from .navigation import TGeoNavigatorArray
from .optical import OpticalTables
from .painting import walk
from .shapewrite import ROOM

__all__ = ["TGeoManager", "gGeoManager", "current_manager", "TVirtualGeoPainter"]

#: The geometry being built: ``gGeoManager``, or nothing yet.
_CURRENT: list[TGeoManager] = []
#: ``TGeoManager::SetVerboseLevel``'s level - reports are said at 1 and above - and
#: ``SetExportPrecision``'s digits, kept to be asked back.
_SETTINGS = {"verbose": 1, "precision": 17, "units": 1, "units_locked": False}
#: Whether the navigator's cache has been built yet: ROOT makes room for one depth of geometry
#: per process, so only the first geometry is told what depth that is.
_CACHE = {"said": False}


def _said(place: str, text: str) -> None:
    """One of ``TGeoManager``'s reports, on standard error, unless it was told to be quiet."""
    if _SETTINGS["verbose"] > 0:
        Info(place, text)


def _navigator_cache() -> tuple[str, str] | None:
    """``TGeoNavigator::BuildCache``'s report, the first time there is one in a process."""
    if _CACHE["said"]:
        return None
    _CACHE["said"] = True
    return ("TGeoNavigator::BuildCache", "--- Maximum geometry depth set to 100")


class TVirtualGeoPainter(TNamed):
    """``GetGeomPainter()``: what draws the geometry, and the plugin it walks the tree with."""

    def __init__(self) -> None:
        super().__init__("", "")
        self.plugin: Any = None
        self.top: Any = None

    def SetIteratorPlugin(self, plugin: Any) -> None:
        self.plugin = plugin

    def ModifiedPad(self, update: bool = False) -> None:
        """``ModifiedPad``: the pad is repainted from the tree whenever it is drawn."""

    def SetRaytracing(self, flag: bool = True) -> None:
        """``SetRaytracing``: ROOT's ray-traced picture is not drawn here; the wireframe stays."""


class TGeoManager(Makers, OpticalTables, Aligning):
    """``TGeoManager(name, title)``: a geometry, made current as it is made."""

    #: ``EDefaultUnits``: which lengths a material's radiation and interaction lengths are in.
    kG4Units, kRootUnits = range(2)

    def __init__(self, name: Any = "Geometry", title: Any = "default geometry",
                 _hello: bool = True) -> None:  # fmt: skip
        """``_hello`` is false for a geometry made to hold what a file already describes: ROOT
        says nothing of one it reads back, only what closing it afterwards says."""
        super().__init__(str(name), str(title))
        self._lists: dict[str, Any] = {
            "materials": THashList(), "media": THashList(), "shapes": TObjArray(ROOM),
            "volumes": TObjArray(ROOM), "matrices": TObjArray(ROOM), "overlaps": TObjArray(),
        }  # fmt: skip
        gGeoIdentity.SetBit(LISTED)
        self._lists["matrices"].Add(gGeoIdentity)
        #: The volume drawn, and the one set first, which stays the whole geometry's.
        self._top: Any = None
        self._master: Any = None
        #: Each volume's identifier, by its name.
        self._numbers: dict[str, int] = {}
        #: The checker that samples this geometry, made when a check first asks for one.
        self._checker: Any = None
        #: Whether an overlap check is running - ROOT's ``fIsChecking``.
        self._checking = False
        self._loaded: tuple[int, int, int, int] | None = None
        #: The name, title and members of the file this geometry was read from, and the
        #: layouts that file described its classes with - what ``Export`` writes back.
        self._recorded: tuple[str, str, dict[str, Any], dict[str, Any]] | None = None
        self._settings = {"nsegments": 20, "vislevel": 3, "visoption": 1, "topvisible": False,
                          "maxvisnodes": 10000}  # fmt: skip
        self._closed = False
        self._elements: Any = None
        #: Whether this geometry was made from a record a file keeps, by ``TFile::Get``.
        self._from_record = False
        #: ``GetTopNode``'s node, made the first time it is asked for.
        self._top_node: Any = None
        self._painter = TVirtualGeoPainter()
        #: This thread's navigators, and the lock guarding the map every thread shares.
        self._navigators: dict[int, TGeoNavigatorArray] = {}
        self._navigator_lock = threading.Lock()
        self._guide = None
        self._multi_thread = False
        self._max_threads = 0
        from ..core.troot import gROOT

        previous = _CURRENT[0] if _CURRENT else None
        if previous is not None:
            gone = f"Deleting previous geometry: {previous.GetName()}/{previous.GetTitle()}"
            Warning("TGeoManager::Init", gone)
            gROOT.GetListOfGeometries().Remove(previous)
        _CURRENT[:] = [self]
        gROOT.GetListOfGeometries().Add(self)
        if _hello:
            _said("TGeoManager::TGeoManager",
                  f"Geometry {self.GetName()}, {self.GetTitle()} created")  # fmt: skip

    # -- what it lists ------------------------------------------------------------

    def _add(self, kind: str, obj: Any) -> int:
        """``obj`` at the end of a list, and its place there - the last, as ROOT's
        ``GetEntriesFast`` has it. Counting the filled slots for each matrix added takes a
        time that grows as their number squared, which ``roottest``'s ``alice.root`` was
        still waiting for after five minutes."""
        listed = self._lists[kind]
        listed.Add(obj)
        return len(listed) - 1

    def AddMaterial(self, material: Any) -> int:
        return self._add("materials", material)

    def AddMedium(self, medium: Any) -> int:
        return self._add("media", medium)

    def AddShape(self, shape: Any) -> int:
        return self._add("shapes", shape)

    def AddVolume(self, volume: Any) -> int:
        """``AddVolume``: the volume listed, and numbered from one - as another of its name is,
        if there is one."""
        volume.SetNumber(self._numbers.setdefault(volume.GetName(), len(self._numbers) + 1))
        self._add("volumes", volume)
        return int(volume.GetNumber())

    def AddTransformation(self, matrix: Any) -> int:
        return self._add("matrices", matrix)

    def GetListOfMaterials(self) -> Any:
        return self._lists["materials"]

    def GetListOfMedia(self) -> Any:
        return self._lists["media"]

    def GetListOfShapes(self) -> Any:
        return self._lists["shapes"]

    def GetListOfVolumes(self) -> Any:
        return self._lists["volumes"]

    def GetListOfMatrices(self) -> Any:
        return self._lists["matrices"]

    def _named(self, kind: str, name: Any) -> Any:
        if isinstance(name, int):
            listed = self._lists[kind]
            return listed.At(name) if 0 <= name < listed.GetEntries() else None
        return next((obj for obj in self._lists[kind] if obj.GetName() == str(name)), None)

    def GetMaterial(self, name: Any) -> Any:
        return self._named("materials", name)

    def GetMedium(self, name: Any) -> Any:
        return self._named("media", name)

    def GetVolume(self, name: Any) -> Any:
        return self._named("volumes", name)

    def GetShape(self, name: Any) -> Any:
        """The first shape of that name, as ROOT's list search finds it."""
        return self._named("shapes", name)

    def GetGeomPainter(self) -> TVirtualGeoPainter:
        return self._painter

    # -- the tree -----------------------------------------------------------------

    def SetTopVolume(self, volume: Any) -> None:
        """``SetTopVolume``: what is drawn, and - the first set - the geometry's master volume,
        with a navigator made to find the way about it."""
        if volume is self._top:
            return
        if self._top is not None:
            self._top.SetTitle("")
        self._top = volume
        volume.SetTitle("Top volume")
        if self._master is None:
            self._master = volume
            volume.Grab()
            _said("TGeoManager::SetTopVolume",
                  f"Top volume is {volume.GetName()}. Master volume is {volume.GetName()}")
            depth = _navigator_cache()
            if depth is not None:
                _said(*depth)
            self._navigator()

    def _navigator(self) -> None:
        """The two matrices a ``TGeoNavigator`` registers as it is made: where it has got to,
        which is nowhere yet, and where it is within a division."""
        for name in (gGeoIdentity.GetName(), ""):
            TGeoHMatrix(name).RegisterYourself()

    def GetTopVolume(self) -> Any:
        return self._top

    def GetTopNode(self) -> Any:
        """``GetTopNode``: the top volume placed at the centre of the world, as node ``_1``."""
        from .volumes import TGeoNodeMatrix

        if self._top is None:
            return None
        if self._top_node is None or self._top_node.GetVolume() is not self._top:
            self._top_node = TGeoNodeMatrix(self._top, 1, None, None)
            self._top_node.SetTitle("Top logical node")
        return self._top_node

    def IsFolder(self) -> bool:
        """``IsFolder``: a geometry opens to its lists and its volumes."""
        return True

    def Browse(self, b: Any = None) -> None:
        """``TGeoManager::Browse``: the materials, media and transformations, the master and
        top volumes with a checkbox each, and the top node - and the browser's checkboxes
        made to show and hide volumes, as ROOT connects them to ``SetVisibility``."""
        if b is None:
            return
        for kind, title in (("materials", "Materials"), ("media", "Media"),
                            ("matrices", "Local transformations")):  # fmt: skip
            b.Add(self._lists[kind], title)
        master, top = self.GetMasterVolume(), self.GetTopVolume()
        if master is not None:
            b.Add(master, "Master Volume", int(master.IsVisible()))
        if top is not None:
            b.Add(top, "Top Volume", int(top.IsVisible()))
            b.Add(self.GetTopNode())
        from ..graphics.rootbrowser import connect_class

        connect_class("Checked(TObject*,Bool_t)", self.SetVisibility)

    def SetVisibility(self, obj: Any, visible: bool) -> None:
        """``SetVisibility(obj, vis)``: a volume or node shown or hidden, from a checkbox, and
        what draws the geometry told to draw again."""
        from .volumes import TGeoNode, TGeoVolume

        if not isinstance(obj, (TGeoVolume, TGeoNode)):
            return
        obj.SetVisibility(bool(visible))
        self.ModifiedPad()

    def ModifiedPad(self) -> None:
        """``ModifiedPad``: the pad and every viewer showing this geometry drawn again."""
        from ..core.hooks import update_pad

        for held in list(_REDRAWN):
            listener = held()
            if listener is not None:
                listener(self)
        update_pad()

    def GetMasterVolume(self) -> Any:
        return self._master

    def _loaded_from_file(self, top: Any, counts: tuple[int, int, int, int]) -> None:
        """The top volume and the counts a file gave: a geometry read back is not counted and
        voxelised again, since the file holds all of that already."""
        self._top = self._master = top
        self._loaded = counts
        self._navigator()

    def CloseGeometry(self, option: str = "d") -> None:
        """``CloseGeometry``: the tree counted - nodes, volumes and depth - as ROOT reports it."""
        if self._top is None:
            self.Error("CloseGeometry", "you have to define the top volume first")
            return
        if self._loaded is not None:
            self._report_loaded()
            self._slice()
            return
        if self._master.GetRefCount() > 1:
            self._master.Release()  # what SetTopVolume counted, now its daughters are counted
        self._check_geometry()
        nodes = list(walk(self._top))
        depth = max((level for *_, level, _ in nodes), default=0)
        widest = max((volume.GetNdaughters() for volume in self._lists["volumes"]), default=0)
        for place, said in (
            ("CloseGeometry", "Counting nodes..."), ("Voxelize", "Voxelizing..."),
            ("CloseGeometry", "Building cache..."),
            ("CountLevels", f"max level = {depth}, max placements = {widest}"),
            ("CloseGeometry", f"{len(nodes) + 1} nodes/ {self._unique_volumes()} "
                              f"volume UID's in {self.GetTitle()}"),
            ("CloseGeometry", "----------------modeler ready----------------"),
        ):  # fmt: skip
            _said(f"TGeoManager::{place}", said)
        self._slice()

    def _slice(self) -> None:
        """``Voxelize``: in every volume the daughters that may overlap put behind the rest - a
        file's are already - and all to be sliced, when the navigator first comes to them."""
        for volume in self._lists["volumes"]:
            volume._nodes.sort(key=lambda node: bool(node.IsOverlapping()))
            volume._sliced = volume._around = None
        changed()
        self._closed = True

    def _check_geometry(self) -> None:
        """``CheckGeometry``: the solids with a size below zero made to fit their mothers."""
        _said("TGeoManager::CheckGeometry", "Fixing runtime shapes...")
        if any(shape.IsRunTimeShape() for shape in self._lists["shapes"]):
            self._top.CheckShapes()
        else:
            _said("TGeoManager::CheckGeometry", "...Nothing to fix")

    def _report_loaded(self) -> None:
        """What ROOT says closing a geometry read from a file: where the tree came from, and
        the numbers the file's own count of it gives."""
        nodes, uids, level, widest = self._loaded or (0, 0, 0, 0)
        top = self._top.GetName()
        depth = _navigator_cache()
        told = [
            ("TGeoManager::CloseGeometry", "Geometry loaded from file..."),
            ("TGeoManager::SetTopVolume", f"Top volume is {top}. Master volume is {top}"),
            ("TGeoManager::CloseGeometry", "Voxelization retrieved from file"),
            ("TGeoManager::CountLevels", f"max level = {level}, max placements = {widest}"),
            ("TGeoManager::CloseGeometry", f"{nodes} nodes/ {uids} volume UID's in "
                                            f"{self.GetTitle()}"),
            ("TGeoManager::CloseGeometry", "----------------modeler ready----------------"),
        ]  # fmt: skip
        if depth is not None:
            told.insert(2, depth)
        for place, said in told:
            _said(place, said)

    def _unique_volumes(self) -> int:
        """How many volume UIDs there are: volumes of one name share one, as ROOT's do."""
        return len({volume.GetName() for volume in self._lists["volumes"]})

    def IsClosed(self) -> bool:
        return self._closed

    def _destruct(self) -> None:
        """``~TGeoManager``: ``gGeoManager`` is null again, and the geometry is unlisted."""
        if _CURRENT and _CURRENT[0] is self:
            _CURRENT.clear()
        from ..core.troot import gROOT

        gROOT.GetListOfGeometries().Remove(self)

    # -- how it is drawn ----------------------------------------------------------

    def SetVisLevel(self, level: int = 3) -> None:
        """``SetVisLevel(n)``: drawn down to depth ``n``, however many nodes that is - which
        turns the automatic depth off; 0 turns it back on."""
        if int(level) > 0:
            self._settings["vislevel"] = int(level)
            self._settings["maxvisnodes"] = 0
            _said("TGeoManager::SetVisLevel", "Automatic visible depth disabled")
        else:
            self.SetMaxVisNodes()

    def GetVisLevel(self) -> int:
        return int(self._settings["vislevel"])

    def SetVisOption(self, option: int = 0) -> None:
        self._settings["visoption"] = int(option)

    def GetVisOption(self) -> int:
        return int(self._settings["visoption"])

    def SetNsegments(self, count: int) -> None:
        self._settings["nsegments"] = max(int(count), 3)

    def GetNsegments(self) -> int:
        return int(self._settings["nsegments"])

    def SetTopVisible(self, visible: bool = True) -> None:
        self._settings["topvisible"] = bool(visible)

    def GetTopVisible(self) -> bool:
        return bool(self._settings["topvisible"])

    IsTopVisible = GetTopVisible

    def SetMaxVisNodes(self, count: int = 10000) -> None:
        """``SetMaxVisNodes(n)``: the depth chosen when drawing - the deepest with no more
        than ``n`` nodes to paint - and, once a volume has been drawn, the depth it gives."""
        from .painting import visible_depth

        self._settings["maxvisnodes"] = int(count)
        if int(count) > 0:
            _said("TGeoManager::SetMaxVisNodes", f"Automatic visible depth for {int(count)} "
                                                 "visible nodes")  # fmt: skip
        drawn = self.GetGeomPainter().top
        if drawn is not None:
            self._settings["vislevel"] = visible_depth(drawn)

    def GetMaxVisNodes(self) -> int:
        return int(self._settings["maxvisnodes"])

    def DefaultColors(self, scheme: Any = None) -> None:
        """``DefaultColors(cs)``: each volume coloured - and a gas made transparent - by
        ``TGeoColorScheme``'s rules: its natural colours unless a scheme is given."""
        from .colorscheme import TGeoColorScheme

        chosen = scheme if scheme is not None else TGeoColorScheme()
        for volume in self._lists["volumes"]:
            colour = chosen.Color(volume)
            if colour >= 0:
                volume.SetLineColor(colour)
            transparency = chosen.Transparency(volume)
            if transparency >= 0:
                volume.SetTransparency(transparency)
        self.ModifiedPad()  # as ROOT's ends: whatever shows the geometry, drawn again

    # -- overlaps: what shares space with what ------------------------------------

    def GetGeomChecker(self) -> Any:
        """``GetGeomChecker``: the checker sampling this geometry, made when first asked for."""
        if self._checker is None:
            from .checks import TGeoChecker

            self._checker = TGeoChecker(self)
        return self._checker

    def CheckOverlaps(self, ovlp: float = 0.1, option: str = "") -> None:
        """``CheckOverlaps``: every volume below the top one checked against its daughters and
        its daughters against each other, sampling each shape's surface as ROOT does.

        What was found is left in :meth:`GetListOfOverlaps`, worst first, and
        ``ovlp`` is how far two shapes must reach into one another to count."""
        node = self.GetTopNode()
        if node is None:
            self.Error("CheckOverlaps", "Top node not set")
            return
        node.CheckOverlaps(ovlp, option)

    def GetListOfOverlaps(self) -> Any:
        """``GetListOfOverlaps``: what the last check found; a check throws the old list away."""
        return self._lists["overlaps"]

    def AddOverlap(self, overlap: Any) -> int:
        """``AddOverlap``: one more found overlap, answering the place it was put at."""
        overlaps = self._lists["overlaps"]
        at = overlaps.GetEntriesFast()
        overlaps.Add(overlap)
        return int(at)

    def ClearOverlaps(self) -> None:
        """``ClearOverlaps``: ROOT throws the list away and starts another, so a reference taken
        before a fresh check is left behind, as it is in ROOT."""
        self._lists["overlaps"].Delete()
        self._lists["overlaps"] = TObjArray()

    def SortOverlaps(self) -> None:
        """``SortOverlaps``: the overlaps in ROOT's order, which ``TGeoOverlap::Compare`` gives."""
        self._lists["overlaps"].Sort()

    def PrintOverlaps(self) -> None:
        """``PrintOverlaps``: each overlap found, one to a line; nothing when there is none."""
        if self._lists["overlaps"].GetEntries():
            self.GetGeomChecker().PrintOverlaps()

    def IsCheckingOverlaps(self) -> bool:
        """``IsCheckingOverlaps``: whether a check is running, which a navigation may not do."""
        return self._checking

    def SetCheckingOverlaps(self, flag: bool) -> None:
        self._checking = bool(flag)

    @staticmethod
    def LockDefaultUnits(new_value: bool) -> bool:
        """Whether the system of units was locked, and lock or unlock it as ``new_value`` says."""
        was = _SETTINGS["units_locked"]
        _SETTINGS["units_locked"] = bool(new_value)
        return bool(was)

    @staticmethod
    def GetDefaultUnits() -> int:
        return int(_SETTINGS["units"])

    @staticmethod
    def SetDefaultUnits(new_value: int) -> None:
        """Change the system of units once, before any element or material is made.

        Asking for the system already in force locks it, as ROOT's own does - which is how a
        script pins the units before making anything - and asking for another once it is
        locked ends the program.
        """
        if _SETTINGS["units"] == new_value:
            _SETTINGS["units_locked"] = True
            return
        if _SETTINGS["units_locked"]:
            # ROOT ends the program here, so nothing follows the Fatal.
            Fatal("TGeoManager", "The system of units may only be changed once, \n"
                  "BEFORE any elements and materials are created! \n"
                  "Alternatively unlock the default units at own risk.")  # fmt: skip
        if new_value == TGeoManager.kG4Units:
            Info("TGeoManager", "Changing system of units to Geant4 units (mm, ns, MeV).")
        elif new_value == TGeoManager.kRootUnits:
            Info("TGeoManager", "Changing system of units to ROOT units (cm, s, GeV).")
        _SETTINGS["units"] = int(new_value)

    @staticmethod
    def SetVerboseLevel(level: int = 1) -> None:
        _SETTINGS["verbose"] = int(level)

    @staticmethod
    def GetVerboseLevel() -> int:
        return _SETTINGS["verbose"]

    @staticmethod
    def SetExportPrecision(precision: int) -> None:
        _SETTINGS["precision"] = int(precision)

    @staticmethod
    def GetExportPrecision() -> int:
        return _SETTINGS["precision"]

    @staticmethod
    def Import(filename: str, name: str = "", option: str = "") -> Any:
        """``Import``: the geometry at ``filename`` - a GDML file, or a ROOT file holding a
        ``TGeoManager`` - made current.

        ROOT's ``name`` and ``option`` neither rename nor change what the file describes: the
        GDML's ``<setup>``, or the manager the ROOT file holds, names the geometry.
        """
        from .imported import from_gdml
        from .rootfile import from_file

        _said("TGeoManager::Import", f"Reading geometry from file: {filename}")
        if str(filename).lower().endswith((".gdml", ".xml")):
            return from_gdml(str(filename))
        return from_file(str(filename))

    def GetElementTable(self) -> Any:
        """``GetElementTable``: the elements, and the radionuclides, by number; made when first
        asked for, and this geometry's own, as its materials mark the ones they use."""
        if self._elements is None:
            from .elementtable import TGeoElementTable

            self._elements = TGeoElementTable()
        return self._elements

    def Export(self, filename: str, name: str = "", option: str = "vg") -> Any:
        """``Export``: the geometry written as the file ``filename`` names.

        A ``.gdml`` name is written by ``TGDMLWrite`` as ROOT's ``Export`` does, and
        read back by ``Import``. A ``.root`` one is ROOT's ``TGeoManager`` record in a key
        called ``name`` - the one the geometry was read from, or one made of a geometry made in
        memory, with the slices of its volumes when ``option`` has a ``v``. A ``.xml`` name is
        the XML flavour of ROOT's file format, which xrdroot does not write, and a ``.C`` one a
        C++ script - both are refused by name, since writing a file ROOT would misread is worse
        than saying so.
        """
        from .gdmlwrite import to_gdml

        target = str(filename)
        if target.endswith(".gdml"):
            _said("TGeoManager::Export", f"Exporting {self.GetName()} {self.GetTitle()} as "
                                         f"gdml code")
            to_gdml(self, target, _SETTINGS["precision"])
            return 1
        if target.endswith(".C"):
            raise UnsupportedFeatureError(
                f"TGeoManager::Export writes a .C name as a C++ script that rebuilds the "
                f"geometry - ROOT's TGeoVolume::SaveAs - and xrdroot.pyroot does not write "
                f"geometry as C++ code; export the geometry to {target[:-2]}.gdml instead"
            )
        if target.endswith(".xml"):
            raise UnsupportedFeatureError(
                f"TGeoManager::Export writes a .xml name as the XML flavour of ROOT's own "
                f"file format - the same TGeoManager record TXMLFile streams as text - and "
                f"xrdroot's writer writes ROOT's binary flavour only, so {target!r} was not "
                f"written; name the file {target[:-4]}.root, or export the geometry to "
                f"{target}.gdml instead"
            )
        from .rootfile import to_file

        voxels = "v" in str(option).lower()
        _said("TGeoManager::Export", f"Exporting {self.GetName()} {self.GetTitle()} as root file. "
                                     f"Optimizations {'' if voxels else 'not '}streamed.")
        return to_file(self, target, str(name), voxels)


#: What is told a geometry changed - its visibility, its colours - to draw it again: each
#: 3-D viewer's method, held weakly so a viewer let go stops listening.
_REDRAWN: list[weakref.WeakMethod[Any]] = []


def on_modified(listener: Any) -> None:
    """Have the bound method ``listener`` told, with the geometry, whenever ``ModifiedPad``
    says a geometry changed."""
    _REDRAWN[:] = [held for held in _REDRAWN if held() is not None]
    if all(held() != listener for held in _REDRAWN):
        _REDRAWN.append(weakref.WeakMethod(listener))


def current_manager() -> TGeoManager:
    """``gGeoManager``, made - as a default geometry - if there is none yet."""
    if not _CURRENT:
        TGeoManager()
    return _CURRENT[0]


class _Current:
    """``gGeoManager``: the geometry made last, whenever it is asked; false when there is none."""

    def __getattr__(self, name: str) -> Any:
        if not _CURRENT:
            raise AttributeError(f"gGeoManager is null - no geometry has been made - so it "
                                 f"has no {name}")  # fmt: skip
        return getattr(_CURRENT[0], name)

    def __bool__(self) -> bool:
        return bool(_CURRENT)

    def __eq__(self, other: object) -> bool:
        return (_CURRENT[0] if _CURRENT else None) is other

    def __hash__(self) -> int:
        return id(self)


gGeoManager: Any = _Current()
