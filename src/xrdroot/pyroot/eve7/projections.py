"""``REveProjection`` and its manager: a plane, and everything drawn on it.

The manager is an element whose children are the projections of what it was given, each of the
kind ROOT has for it, and each a little nearer than the one before so that none hides another.
"""

from __future__ import annotations

from typing import Any

from ...eve.project import Projection
from .base import Rooted
from .element import REveElement
from .projected import REveProjectable
from .vectors import REveVector, triple

__all__ = ["REveProjection", "REveProjectionManager"]

#: The engine's name for each of ``EPType_e``, which is ROOT's too, but for one.
KINDS = ("Unknown", "RhoZ", "RPhi", "XZ", "YZ", "ZX", "ZY", "3D")
NAMES = {"RPhi": "RhoPhi"}


class REveProjection(Rooted):
    """``REveProjection``: how points are brought to the plane, and pulled about on it."""

    (kPT_Unknown, kPT_RhoZ, kPT_RPhi, kPT_XZ, kPT_YZ, kPT_ZX, kPT_ZY, kPT_3D,
     kPT_End) = range(9)  # fmt: skip
    kPP_Plane, kPP_Distort, kPP_Full = range(3)
    kGM_Unknown, kGM_Polygons, kGM_Segments = range(3)

    def __init__(self, kind: int = 0) -> None:
        self.fType = int(kind)
        self.engine = Projection(KINDS[self.fType] if self.fType else "RPhi")
        flat = self.kPT_RPhi <= self.fType <= self.kPT_ZY
        self.fGeoMode = self.kGM_Polygons if flat else self.kGM_Unknown
        self.fName = NAMES.get(KINDS[self.fType], KINDS[self.fType])
        self.fMaxTrackStep = 25.0

    @property
    def mode(self) -> str:
        """What solids' outlines are made from, as the engine says it."""
        return ("", "faces", "edges")[self.fGeoMode]

    def GetName(self) -> str:
        return self.fName

    def SetName(self, name: Any) -> None:
        self.fName = str(name)

    def GetType(self) -> int:
        return self.fType

    def Is2D(self) -> bool:
        return self.fType != self.kPT_3D

    def Is3D(self) -> bool:
        return not self.Is2D()

    def HasSeveralSubSpaces(self) -> bool:
        return self.engine.split

    def GetGeoMode(self) -> int:
        return self.fGeoMode

    def SetGeoMode(self, mode: int) -> None:
        self.fGeoMode = int(mode)

    def GetMaxTrackStep(self) -> float:
        return self.fMaxTrackStep

    def SetMaxTrackStep(self, step: Any) -> None:
        self.fMaxTrackStep = max(float(step), 1.0)

    def ProjectVector(self, *given: Any) -> None:
        """``ProjectVector``: bring a vector to the plane, through a placement where one is
        given before it, with its depth."""
        *placed, vector, depth = given
        if placed and placed[0] is not None:
            placed[0].MultiplyIP(vector)
        vector.Set(*self.engine.project(triple(vector), float(depth)))

    def ProjectPoint(self, x: Any, y: Any, z: Any, depth: Any, stage: int = kPP_Full) -> None:
        """``ProjectPoint``: bring a point to the plane, pull it about there, or do both, and
        put it into the three coordinates given."""
        point, depth = (float(x.value), float(y.value), float(z.value)), float(depth)
        if self.Is2D() and stage == self.kPP_Plane:
            point = (*self.engine.flat(point)[:2], depth)
        elif self.Is2D() and stage == self.kPP_Distort:
            point = self.engine.distort(point, depth)
        else:
            point = self.engine.project(point, depth)
        x.value, y.value, z.value = point

    # -- the centre

    def RefCenter(self) -> REveVector:
        return REveVector(*self.engine.center)

    def SetCenter(self, center: Any) -> None:
        self.engine.center = triple(center)

    def GetDisplaceOrigin(self) -> bool:
        return self.engine.displaced

    def SetDisplaceOrigin(self, on: Any) -> None:
        self.engine.displaced = bool(on)

    # -- scales

    def GetUsePreScale(self) -> bool:
        return self.engine.prescaled

    def SetUsePreScale(self, on: Any) -> None:
        self.engine.prescaled = bool(on)

    def AddPreScaleEntry(self, axis: int, start: Any, factor: Any) -> None:
        self.engine.add_scale(int(axis), float(start), float(factor))

    def ChangePreScaleEntry(self, axis: int, entry: int, factor: Any) -> None:
        self.engine.change_scale(int(axis), int(entry), float(factor))

    def ClearPreScales(self) -> None:
        for parts in self.engine.scales:
            parts.clear()

    # -- the fish-eye

    def GetDistortion(self) -> float:
        return self.engine.distortion

    def SetDistortion(self, amount: Any) -> None:
        self.engine.distortion = float(amount)

    def GetFixR(self) -> float:
        return self.engine.fix_r

    def SetFixR(self, radius: Any) -> None:
        self.engine.fix_r = float(radius)

    def GetFixZ(self) -> float:
        return self.engine.fix_z

    def SetFixZ(self, depth: Any) -> None:
        self.engine.fix_z = float(depth)

    def GetPastFixRFac(self) -> float:
        return self.engine.past_r

    def SetPastFixRFac(self, power: Any) -> None:
        self.engine.past_r = float(power)

    def GetPastFixZFac(self) -> float:
        return self.engine.past_z

    def SetPastFixZFac(self, power: Any) -> None:
        self.engine.past_z = float(power)


class REveProjectionManager(REveElement):
    """``REveProjectionManager``: makes and keeps the projections of the elements it is given."""

    def __init__(self, kind: int = REveProjection.kPT_Unknown) -> None:
        super().__init__("REveProjectionManager", "")
        self.fProjections: dict[int, REveProjection] = {}
        self.fProjection: Any = None
        self.fCurrentDepth, self.fCenter = 0.0, REveVector()
        self.fImportEmpty = False
        if kind != REveProjection.kPT_Unknown:
            self.SetProjection(kind)

    def GetProjection(self) -> Any:
        return self.fProjection

    def SetProjection(self, kind: int) -> None:
        """``SetProjection``: draw on another plane; each kind keeps its own settings."""
        kind = int(kind)
        if not REveProjection.kPT_Unknown < kind < REveProjection.kPT_End:
            raise ValueError("REveProjectionManager::SetProjection projection type not valid.")
        if kind not in self.fProjections:
            self.fProjections[kind] = REveProjection(kind)
        self.fProjection = self.fProjections[kind]
        self.fProjection.SetCenter(self.fCenter)
        named = self.fProjection.GetName()
        self.fName = f"{named} ({self.fProjection.GetDistortion() * 1000:3.1f})" \
            if self.fProjection.Is2D() else named
        self.ProjectChildren()

    def GetCenter(self) -> REveVector:
        return self.fCenter

    def SetCenter(self, *given: Any) -> None:
        self.fCenter = REveVector(*given)
        self.fProjection.SetCenter(self.fCenter)
        self.ProjectChildren()

    def GetCurrentDepth(self) -> float:
        return self.fCurrentDepth

    def SetCurrentDepth(self, depth: Any) -> None:
        self.fCurrentDepth = float(depth)

    def GetImportEmpty(self) -> bool:
        return self.fImportEmpty

    def SetImportEmpty(self, on: Any) -> None:
        self.fImportEmpty = bool(on)

    def ShouldImport(self, element: Any) -> bool:
        """``ShouldImport``: is the element one a projection is made of, or one of its branches?"""
        if self.fImportEmpty:
            return True
        if isinstance(element, REveProjectable):
            return True
        return any(self.ShouldImport(child) for child in element.RefChildren())

    def ImportElements(self, element: Any, parent: Any = None) -> Any:
        """``ImportElements``: make the projections of an element and its branches, under
        ``parent`` or the manager; the topmost one made, or nothing where none is."""
        made = self._imported(element, self if parent is None else parent)
        if made is not None:
            self.ProjectChildrenRecurse(made)
        return made

    def _imported(self, element: Any, parent: Any) -> Any:
        if not self.ShouldImport(element):
            return None
        made = self._stands_for(element)
        made.SetRnrSelfChildren(element.GetRnrSelf(), element.GetRnrChildren())
        made.SetPickable(element.IsPickable())
        parent.AddElement(made)
        for child in element.RefChildren():
            self._imported(child, made)
        return made

    def _stands_for(self, element: Any) -> Any:
        """The element a projection puts in place of one: of the kind made for it, or a plain
        one to hold its branches'."""
        kind = None
        if isinstance(element, REveProjectable):
            kind = element.ProjectedClass(self.fProjection)
        made = kind() if kind is not None else REveElement()
        made.SetNameTitle(f"{element.GetName()} [P]", f"Projected replica.\n{element.GetTitle()}")
        if kind is not None:
            made.SetProjection(self, element)
            made.SetDepth(self.fCurrentDepth)
        return made

    def SubImportElements(self, element: Any, parent: Any) -> Any:
        """``SubImportElements``: the same, for an element added to one projected already."""
        return self.ImportElements(element, parent)

    def SubImportChildren(self, element: Any, parent: Any) -> int:
        found = [self.ImportElements(child, parent) for child in element.RefChildren()]
        return len([one for one in found if one is not None])

    def ProjectChildren(self) -> None:
        for child in self.fChildren:
            self.ProjectChildrenRecurse(child)

    def ProjectChildrenRecurse(self, element: Any) -> None:
        """``ProjectChildrenRecurse``: work out again where an element and its branches are."""
        if hasattr(element, "UpdateProjection"):
            element.UpdateProjection()
        for child in element.RefChildren():
            self.ProjectChildrenRecurse(child)
