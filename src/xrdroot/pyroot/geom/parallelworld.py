"""``TGeoParallelWorld``: volumes that come before the geometry they are in.

A geometry whose volumes have been moved to where a survey found them has some that reach into
others, and the navigator may then take a ray through a support and miss the sensor buried in
it. The nodes named to a parallel world are asked first: a point in one of them is in it, and a
ray meets it, whatever else is there.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from ...geom.navigate import Navigator, Priority
from ..core.messages import Fatal
from ..core.objects import TNamed
from .changes import changed
from .physicalnode import TGeoPhysicalNode

__all__ = ["TGeoParallelWorld"]


class TGeoParallelWorld(TNamed):
    """``TGeoParallelWorld(name, manager)``: what ``TGeoManager::CreateParallelWorld`` makes."""

    class AccelerationMode:
        """How the prioritised nodes are searched: by slices, or by a tree of boxes."""

        kVoxelFinder, kBVH = 0, 1

    def __init__(self, name: str, manager: Any) -> None:
        super().__init__(str(name), "")
        self._manager = manager
        self._paths: list[str] = []
        self._physical: list[TGeoPhysicalNode] = []
        self._declared = self._is_closed = False
        #: How many nodes had been aligned when the physical nodes were last looked up.
        self._as_of = 0

    # -- what it holds ---------------------------------------------------------

    def AddNode(self, path: str) -> None:
        """``AddNode``: the node at ``path`` before whatever it reaches into."""
        if self._is_closed:
            Fatal("TGeoParallelWorld::AddNode", "Cannot add nodes to a closed parallel geometry")
        if not self._manager.CheckPath(path):
            self.Error("AddNode", f"Path {path} not valid.\nCannot add to parallel world!")
            return
        self._paths.append(str(path))

    def AddOverlap(self, volume: Any, activate: bool = True) -> None:
        """``AddOverlap``: a volume, or every one of a name, that a prioritised node may reach
        into. Once one is declared only those declared are ever checked."""
        self._declared = self._declared or bool(activate)
        named = isinstance(volume, str)
        for one in self._manager.GetListOfVolumes() if named else [volume]:
            if not named or one.GetName() == volume:
                one.SetOverlappingCandidate(True)

    def ResetOverlaps(self) -> None:
        for volume in self._manager.GetListOfVolumes():
            volume.SetOverlappingCandidate(False)

    def PrintDetectedOverlaps(self) -> int:
        """``PrintDetectedOverlaps``: the volumes declared, or found by rays, to be reached into;
        how many they are."""
        found = self._candidates()
        if found:
            self.Info("PrintDetectedOverlaps",
                      "List of detected volumes overlapping with the PW")  # fmt: skip
        for volume in found:
            print(f"volume: {volume.GetName()} at index: {volume.GetNumber()}")
        return len(found)

    def _candidates(self) -> list[Any]:
        return [one for one in self._manager.GetListOfVolumes() if one.IsOverlappingCandidate()]

    def CloseGeometry(self) -> bool:
        """``CloseGeometry``: the nodes looked up where they now are, ready to be asked."""
        if self._is_closed:
            return True
        if not self._manager.IsClosed():
            Fatal("TGeoParallelWorld::CloseGeometry", "Main geometry must be closed first")
        if not self._paths:
            self.Error("CloseGeometry", "List of paths is empty")
            return False
        self.RefreshPhysicalNodes()
        self._is_closed = True
        count = len(self._paths)
        for said in (
            f"Parallel world {self.GetName()} contains {count} prioritised objects",
            f"Number of declared overlaps: {len(self._candidates())}",
            "Parallel world will use declared overlaps" if self._declared
            else "Parallel world will detect overlaps with other volumes",
            f"Parallel world has {count} volumes",
        ):  # fmt: skip
            self.Info("CloseGeometry", said)
        return True

    def RefreshPhysicalNodes(self) -> None:
        """``RefreshPhysicalNodes``: the nodes looked up again, as they must be once any node has
        been aligned."""
        self._physical = [TGeoPhysicalNode(path) for path in self._paths]
        self._as_of = self._manager._alignments
        changed()

    def IsClosed(self) -> bool:
        return self._is_closed

    def IsUsingOverlaps(self) -> bool:
        return self._declared

    def GetGeometry(self) -> Any:
        return self._manager

    def SetAccelerationMode(self, mode: int) -> None:
        """``SetAccelerationMode``: slices, ROOT's own choice, are the only way here."""
        if int(mode) != self.AccelerationMode.kVoxelFinder:
            raise UnsupportedFeatureError(
                "TGeoParallelWorld::SetAccelerationMode(kBVH) - a parallel world searched by a "
                "tree of boxes in single precision - is not supported by xrdroot.pyroot; keep "
                "kVoxelFinder, which is ROOT's default and finds the same nodes."
            )

    def GetAccelerationMode(self) -> int:
        return self.AccelerationMode.kVoxelFinder

    # -- what it answers -------------------------------------------------------

    def _unready(self, way: Navigator) -> str:
        """Why ``way``'s geometry cannot be gone about with this world; nothing when it can."""
        if self._as_of != self._manager._alignments:
            return (
                f"A node has been aligned since the parallel world {self.GetName()} looked up its "
                f"own, and ROOT would go on with the places they used to have; call "
                f"TGeoManager::RefreshPhysicalNodes first, as ROOT says must be done."
            )
        if self._physical[0].GetNode(0) is not way.top.tag:
            return (
                f"The parallel world {self.GetName()} prioritises nodes of another top volume than "
                f"{way.top.tag.GetVolume().GetName()}, and xrdroot.pyroot does not navigate part "
                f"of a geometry with it; call TGeoManager::SetUseParallelWorldNav(false) first, or "
                f"navigate from the top volume the nodes' paths start at."
            )
        return ""

    def _entered(self, way: Navigator) -> Priority:
        """The prioritised places, in ``way``'s geometry."""
        return Priority(way, [way.route(path)[0] for path in self._paths], self._declared,
                        self._reached)  # fmt: skip

    @staticmethod
    def _reached(volume: Any) -> None:
        """A ray has met a prioritised node from inside ``volume``."""
        volume.tag._candidate = True

    def FindNode(self, point: Any) -> Any:
        """``FindNode``: the prioritised physical node that holds a point of the world's."""
        if not self._is_closed:
            Fatal("TGeoParallelWorld::FindNode", "Parallel geometry must be closed first")
        priority = self._manager.GetCurrentNavigator()._prioritised()
        found = priority.find([float(point[at]) for at in range(3)])
        return None if found is None else self._physical[priority.entries.index(found)]
