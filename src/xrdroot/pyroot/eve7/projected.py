"""The two sides of a projection: the element projected, and what stands for it on a plane."""

from __future__ import annotations

from typing import Any

__all__ = ["REveProjectable", "REveProjected"]


class REveProjectable:
    """``REveProjectable``: an element a projection of which can be made; it knows them all."""

    @property
    def fProjectedList(self) -> list[Any]:
        made: list[Any] = self.__dict__.setdefault("_projected_list", [])
        return made

    def HasProjecteds(self) -> bool:
        return bool(self.fProjectedList)

    def RefProjecteds(self) -> list[Any]:
        return self.fProjectedList

    def _projecteds(self) -> list[Any]:
        return self.fProjectedList

    def AddProjected(self, projected: Any) -> None:
        self.fProjectedList.append(projected)

    def RemoveProjected(self, projected: Any) -> None:
        self.fProjectedList[:] = [p for p in self.fProjectedList if p is not projected]

    def AnnihilateProjecteds(self) -> None:
        for projected in list(self.fProjectedList):
            projected.Destroy()

    _unstood = AnnihilateProjecteds

    def ProjectedClass(self, projection: Any) -> type | None:
        """``ProjectedClass``: the kind of element that stands for this one on a plane, or none
        where this is an element that is not projected itself, its children only."""
        raise NotImplementedError


class REveProjected:
    """``REveProjected``: what stands for an element on the plane of a projection."""

    fManager: Any = None
    fProjectable: Any = None
    fDepth = 0.0

    def GetManager(self) -> Any:
        return self.fManager

    def GetProjectable(self) -> Any:
        return self.fProjectable

    def GetDepth(self) -> float:
        return self.fDepth

    def SetProjection(self, manager: Any, model: Any) -> None:
        self.fManager, self.fProjectable = manager, model
        model.AddProjected(self)

    def GetProjectedAsElement(self) -> Any:
        return self

    def SetDepth(self, depth: Any) -> None:
        self.fDepth = float(depth)

    def UpdateProjection(self) -> None:
        """Work out again where everything is drawn, after the projection changed."""

    def _placed(self, point: Any) -> Any:
        """A point of the element projected where its placement puts it."""
        from .vectors import triple

        placed = self.fProjectable.PtrMainTrans(False)
        if placed is None:
            return triple(point)
        moved = list(triple(point))
        placed.MultiplyIP(moved)
        return triple(moved)

    def _project(self, point: Any) -> Any:
        """Where a point of the element projected is drawn, its placement taken in."""
        engine = self.fManager.GetProjection().engine
        return engine.project(self._placed(point), self.fDepth)

    def _master(self) -> Any:
        return self.fProjectable.GetSelectionMaster() if self.fProjectable is not None else self
