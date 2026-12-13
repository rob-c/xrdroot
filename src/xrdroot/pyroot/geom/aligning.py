"""What ``TGeoManager`` does with its navigator: physical nodes, parallel worlds, rays.

A physical node is one placed volume to be moved (:mod:`.physicalnode`), a parallel world the
nodes that come before whatever they reach into once moved (:mod:`.parallelworld`), and the
questions of where a point is and where a ray goes are the navigator's (:mod:`.navigation`).
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from ..core.collections import TObjArray
from ..core.objects import TObject
from .changes import changed
from .navigation import Navigating
from .parallelworld import TGeoParallelWorld
from .physicalnode import TGeoPhysicalNode
from .rays import random_rays

__all__ = ["Aligning"]

#: Whether geometries are locked: one lock for all of them, as ``TGeoManager``'s is.
_LOCKED = [False]


class Aligning(TObject, Navigating):
    """The half of ``TGeoManager`` that needs a navigator."""

    _physical_nodes: Any = None
    _parallel: TGeoParallelWorld | None = None
    _uses_parallel = False
    _closed = False
    #: How many nodes have been aligned, which a parallel world must be told of.
    _alignments = 0

    # -- physical nodes --------------------------------------------------------

    def MakePhysicalNode(self, path: str | None = None) -> Any:
        """``MakePhysicalNode``: the node at ``path``, or where the navigator is now."""
        if path is not None and not self.GetCurrentNavigator().CheckPath(path):
            self.Error("MakePhysicalNode", f"path: {path} not valid")
            return None
        node = TGeoPhysicalNode(self.GetCurrentNavigator().GetPath() if path is None else path)
        self.GetListOfPhysicalNodes().Add(node)
        return node

    def GetListOfPhysicalNodes(self) -> Any:
        if self._physical_nodes is None:
            self._physical_nodes = TObjArray()
        return self._physical_nodes

    def RefreshPhysicalNodes(self, lock: bool = True) -> None:
        """``RefreshPhysicalNodes``: every path followed again, and the parallel world's, after
        nodes were aligned; and the geometry locked against aligning more, unless told not to."""
        for node in self.GetListOfPhysicalNodes():
            node.Refresh()
        if self._parallel is not None and self._parallel.IsClosed():
            self._parallel.RefreshPhysicalNodes()
        if lock:
            self.LockGeometry()

    def ClearPhysicalNodes(self, mustdelete: bool = False) -> None:
        self.GetListOfPhysicalNodes().Clear()

    @staticmethod
    def LockGeometry() -> None:
        _LOCKED[0] = True

    @staticmethod
    def UnlockGeometry() -> None:
        _LOCKED[0] = False

    @staticmethod
    def IsLocked() -> bool:
        return _LOCKED[0]

    def _moved(self) -> None:
        """A node has been aligned: the navigator starts again from the top."""
        self._alignments += 1
        changed()
        self.GetCurrentNavigator().CdTop()

    # -- the parallel world ----------------------------------------------------

    def CreateParallelWorld(self, name: str) -> TGeoParallelWorld:
        """``CreateParallelWorld``: the geometry's one parallel world, empty."""
        self._parallel = TGeoParallelWorld(name, self)
        return self._parallel

    def GetParallelWorld(self) -> TGeoParallelWorld | None:
        return self._parallel

    def SetUseParallelWorldNav(self, flag: bool) -> None:
        """``SetUseParallelWorldNav``: the parallel world asked before the geometry, from now on;
        it is closed first if it was not."""
        if self._parallel is None:
            self.Error("SetUseParallelWorldNav",
                       "No parallel world geometry defined. Use CreateParallelWorld.")  # fmt: skip
        elif not flag:
            self._uses_parallel = False
        elif not self._closed:
            self.Error("SetUseParallelWorldNav", "The geometry must be closed first")
        elif self._parallel.CloseGeometry():
            self._uses_parallel = True

    def IsParallelWorldNav(self) -> bool:
        return self._uses_parallel

    def _world_state(self) -> tuple[Any, bool, bool]:
        """The parallel world, whether it is closed, and whether it is used."""
        world = self._parallel
        return world, world is not None and world.IsClosed(), self._uses_parallel

    # -- rays ------------------------------------------------------------------

    def RandomRays(self, nrays: int = 1000, startx: float = 0, starty: float = 0,
                   startz: float = 0, target_vol: str | None = None,
                   check_norm: bool = False) -> None:  # fmt: skip
        """``RandomRays``: rays every way from one point, or from anywhere when ``nrays`` is nought
        or less, drawn where they cross the volume named, or all that are on the screen."""
        random_rays(self, int(nrays), (float(startx), float(starty), float(startz)),
                    target_vol, bool(check_norm))  # fmt: skip

    def Step(self, *args: Any) -> Any:
        raise UnsupportedFeatureError(
            "TGeoManager::Step - a step of the length SetStep gave, or across the boundary "
            "FindNextBoundary met - is not supported by xrdroot.pyroot; call "
            "FindNextBoundaryAndStep, with the greatest step wanted, instead."
        )

    def FindNormal(self, forward: bool = True) -> Any:
        raise UnsupportedFeatureError(
            "TGeoManager::FindNormal - the normal of the surface a ray meets - is not supported by "
            "xrdroot.pyroot; FindNextBoundaryAndStep gives the point it is met at, in "
            "GetCurrentPoint()."
        )

    def FindNormalFast(self) -> Any:
        return self.FindNormal()
