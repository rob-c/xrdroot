"""``TGeoVolume`` and ``TGeoNode``: a shape of a medium, and each place it is put.

A volume holds its daughters as nodes, each a volume placed by a matrix
with a copy number, named ``<volume>_<copy>``. An assembly
(``TGeoVolumeAssembly``) is a volume with no shape of its own, only its
daughters. Drawing a volume draws the tree below it as ``TGeoPainter``
does: a wireframe of every visible volume down to the geometry's visible
depth, in each volume's line colour, style and width.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...geom.mesh import Mesh, merged
from ..core.collections import TObjArray
from ..core.objects import TAttFill, TAttLine, TNamed
from .changes import changed
from .materials import filled
from .matrices import TGeoMatrix, gGeoIdentity
from .shapes import TGeoShape

__all__ = ["TGeoShapeAssembly", "TGeoVolume", "TGeoVolumeAssembly", "TGeoVolumeMulti",
           "TGeoNode", "TGeoNodeMatrix", "TGeoNodeOffset"]  # fmt: skip


def _manager() -> Any:
    from .manager import current_manager

    return current_manager()


class TGeoNode(TNamed):
    """``TGeoNode``: a volume placed in its mother by a matrix, with its copy number."""

    def __init__(self, volume: Any, number: int, mother: Any, matrix: Any) -> None:
        super().__init__(f"{volume.GetName()}_{int(number)}", "")
        self._volume, self._number, self._mother = volume, int(number), mother
        self._matrix = matrix if matrix is not None else gGeoIdentity
        self._overlapping = False
        #: Whether an ``Align`` made it, as the copy of another to be moved.
        self._cloned = False

    def replaced(self, mother: Any, volume: Any) -> Any:
        """A copy of this node, of ``volume``, put in its place among ``mother``'s."""
        made = self.copied(mother)
        made._volume, made._cloned = volume, True
        mother._nodes[next(at for at, node in enumerate(mother._nodes) if node is self)] = made
        return made

    def copied(self, mother: Any) -> Any:
        """``MakeCopyNode``, in ``mother``: the same volume placed the same way."""
        made = type(self)(self._volume, self._number, mother, self._matrix)
        made.SetName(self.GetName())
        made.SetOverlapping(self._overlapping)
        return made

    def GetVolume(self) -> Any:
        return self._volume

    def GetMotherVolume(self) -> Any:
        return self._mother

    def GetMatrix(self) -> TGeoMatrix:
        return self._matrix

    def SetMatrix(self, matrix: TGeoMatrix) -> None:
        self._matrix = matrix
        changed()

    def GetNumber(self) -> int:
        return self._number

    def CheckOverlaps(self, ovlp: float = 0.1, option: str = "") -> None:
        """``CheckOverlaps``: every volume below this node checked against the volume it sits in
        and its daughters against each other, leaving what was found in the geometry's list."""
        _manager().GetGeomChecker().CheckOverlaps(self, ovlp, option)

    def IsOverlapping(self) -> bool:
        return self._overlapping

    def SetOverlapping(self, flag: bool = True) -> None:
        self._overlapping = bool(flag)
        changed()

    def GetNdaughters(self) -> int:
        return int(self._volume.GetNdaughters())

    def GetDaughter(self, index: int) -> Any:
        return self._volume.GetNode(index)

    def GetMedium(self) -> Any:
        return self._volume.GetMedium()

    def IsVisible(self) -> bool:
        return bool(self._volume.IsVisible())

    def SetVisibility(self, visible: bool = True) -> None:
        self._volume.SetVisibility(visible)

    def Draw(self, option: str = "") -> None:
        self._volume.Draw(option)

    def IsFolder(self) -> bool:
        """``IsFolder``: a node opens to its daughters, when it has any."""
        return self.GetNdaughters() > 0

    def ls(self, option: str = "") -> None:
        """``ls``: nothing: ``TGeoNode``'s own prints not a word."""

    def Browse(self, b: Any = None) -> None:
        """``TGeoNode::Browse``: each daughter node, with a checkbox saying whether it is shown."""
        if b is None:
            return
        for index in range(self.GetNdaughters()):
            daughter = self.GetDaughter(index)
            b.Add(daughter, daughter.GetName(), int(daughter.IsVisible()))


class TGeoNodeMatrix(TGeoNode):
    """``TGeoNodeMatrix``: a volume placed by a matrix, as every one ``AddNode`` places is."""


def _described(volume: Any) -> str:
    """The title ROOT gives a daughter it browses: an assembly's count, or a volume's shape
    and how many daughters it has."""
    if volume.IsAssembly():
        return f"Assembly with {volume.GetNdaughters()} daughter(s)"
    shape = volume.GetShape()
    kind = shape.ClassName() if shape is not None else "no"
    finder = volume.GetFinder()
    if finder is not None:
        slices = finder.ClassName().replace("TGeoPattern", "")
        return f"Volume having {kind} shape divided in {volume.GetNdaughters()} {slices} slices"
    return f"Volume with {kind} shape having {volume.GetNdaughters()} daughter(s)"


class TGeoVolume(TNamed, TAttLine, TAttFill):
    """``TGeoVolume(name, shape[, medium])``: a shape of a medium, and its daughters."""

    def __init__(self, name: Any = "", shape: Any = None, medium: Any = None) -> None:
        super().__init__(str(name), "")
        self._shape, self._medium = shape, medium
        self._nodes: list[TGeoNode] = []
        self._visible, self._daughters_visible = True, True
        filled(self)
        #: ``ResetTransparency``'s percent; below nought, the material's is the volume's.
        self._transparency = -1
        self._number = self._references = 0
        self._finder: Any = None
        #: What the navigator found the daughters to take up: six numbers of the box of each -
        #: none when that is to be worked out again, and false when they were never sliced, or
        #: cannot be - and, of an assembly, the box around them all.
        self._sliced: Any = False
        self._around: Any = None
        self._candidate = False
        _manager().AddVolume(self)

    def GetNumber(self) -> int:
        """``GetNumber``: the volume's identifier, which volumes of one name share."""
        return self._number

    def SetNumber(self, number: int) -> None:
        self._number = int(number)

    def Grab(self) -> None:
        """``Grab``: counted once more, as each place the volume is put and each it holds is."""
        self._references += 1

    def Release(self) -> None:
        self._references -= 1

    def GetRefCount(self) -> int:
        return self._references

    # -- what it is ---------------------------------------------------------------

    def GetShape(self) -> Any:
        return self._shape

    def SetShape(self, shape: Any) -> None:
        self._shape = shape
        changed()

    def GetMedium(self) -> Any:
        return self._medium

    def SetMedium(self, medium: Any) -> None:
        self._medium = medium
        changed()

    def GetMaterial(self) -> Any:
        return self._medium.GetMaterial() if self._medium is not None else None

    def IsAssembly(self) -> bool:
        return False

    def InspectShape(self) -> None:
        """``InspectShape``: what the shape is, on standard output."""
        self._shape.InspectShape()

    def MakeCopyVolume(self, newshape: Any) -> Any:
        """``MakeCopyVolume``: a volume of another shape with this one's looks and daughters."""
        from .runtimeshapes import copied

        return copied(self, newshape)

    def CheckShapes(self) -> None:
        """``CheckShapes``: the solids put in it with a size below zero made to fit."""
        from .runtimeshapes import settle

        settle(self)

    # -- its daughters ------------------------------------------------------------

    def AddNode(self, volume: Any, number: int = 0, matrix: Any = None, option: str = "") -> Any:
        """``AddNode``: place ``volume`` in this one, by ``matrix`` (none: at the centre)."""
        if matrix is not None:
            matrix.RegisterYourself()
        node = TGeoNodeMatrix(volume, number, self, matrix)
        self._nodes.append(node)
        self._unsliced()
        self._around = None
        changed()
        self.Grab()
        volume.Grab()
        return node

    def AddNodeOverlap(self, volume: Any, number: int = 0, matrix: Any = None,
                       option: str = "") -> Any:  # fmt: skip
        """``AddNodeOverlap``: as ``AddNode``, of a volume that may reach into its neighbours; an
        assembly is not let, nor is anything in one."""
        if volume.IsAssembly() or self.IsAssembly():
            self.Warning("AddNodeOverlap", f"Declaring assembly {volume.GetName()} as possibly "
                                           f"overlapping inside {self.GetName()} not allowed. "
                                           f"Using AddNode instead !")  # fmt: skip
            return self.AddNode(volume, number, matrix)
        node = self.AddNode(volume, number, matrix)
        node.SetOverlapping()
        self.Release()  # only AddNode counts the mother as well as what is put in her
        return node

    def RemoveNode(self, node: Any) -> None:
        """``RemoveNode``: one daughter taken out again, if it is one."""
        self._nodes = [one for one in self._nodes if one is not node]
        self._unsliced()
        self._around = None
        changed()

    def _unsliced(self) -> None:
        """Its daughters are to be sliced again, if they ever were."""
        if self._sliced is not False:
            self._sliced = None

    def IsOverlappingCandidate(self) -> bool:
        """``IsOverlappingCandidate``: whether a parallel world's node may reach into it."""
        return self._candidate

    def SetOverlappingCandidate(self, flag: bool) -> None:
        self._candidate = bool(flag)
        changed()

    def GetNdaughters(self) -> int:
        return len(self._nodes)

    def GetNodes(self) -> Any:
        """``GetNodes``: the daughters themselves, as an array; a volume without any has none."""
        if not self._nodes:
            return None
        array = TObjArray()
        array._items = self._nodes
        return array

    def GetNode(self, which: Any) -> Any:
        """The daughter at ``which``, or the one named ``which``; ``None`` if there is none."""
        if isinstance(which, str):
            return next((node for node in self._nodes if node.GetName() == which), None)
        index = int(which)
        return self._nodes[index] if 0 <= index < len(self._nodes) else None

    def FindNode(self, name: Any) -> Any:
        """``FindNode``: the daughter of that name; ``None`` if there is none."""
        return self.GetNode(str(name))

    def GetIconName(self) -> str:
        """``GetIconName``: the shape's name, which picks the shape's icon."""
        shape = self._shape
        if shape is None:
            return ""
        return str(shape.GetName())

    def IsFolder(self) -> bool:
        """``IsFolder``: a volume always opens - to its daughters, which it may have none of."""
        return True

    def Browse(self, b: Any = None) -> None:
        """``TGeoVolume::Browse``: each daughter's volume, with a checkbox for whether it is
        shown, and a title saying what it is - as ROOT titles a daughter that has one."""
        if b is None:
            return
        for node in self._nodes:
            daughter = node.GetVolume()
            if daughter.GetTitle():
                daughter.SetTitle(_described(daughter))
            b.Add(daughter, daughter.GetName(), int(daughter.IsVisible()))

    def GetNtotal(self) -> int:
        """Every node below this volume, counting itself, as ``CountNodes`` does."""
        return 1 + sum(int(node.GetVolume().GetNtotal()) for node in self._nodes)

    def GetFinder(self) -> Any:
        """``GetFinder``: the pattern this volume is divided by, or ``None`` if it is not."""
        return self._finder

    def SetFinder(self, finder: Any) -> None:
        self._finder = finder

    def Divide(self, *args: Any) -> Any:
        raise UnsupportedFeatureError(
            "TGeoVolume::Divide - slicing a volume into divisions - is not supported by "
            "xrdroot.pyroot; place the slices with AddNode instead"
        )

    # -- how it looks ------------------------------------------------------------

    def SetVisibility(self, visible: bool = True) -> None:
        self._visible = bool(visible)

    def IsVisible(self) -> bool:
        return self._visible

    def VisibleDaughters(self, visible: bool = True) -> None:
        self._daughters_visible = bool(visible)

    def IsVisDaughters(self) -> bool:
        return self._daughters_visible

    def InvisibleAll(self, flag: bool = True) -> None:
        """``InvisibleAll``: hide this volume and those placed in it, or show them; what is in
        those is left as it was."""
        for volume in (self, *(node.GetVolume() for node in self._nodes)):
            volume.SetVisibility(not flag)

    def SetTransparency(self, transparency: int = 0) -> None:
        """``SetTransparency(percent)``: the material's, so every volume made of it changes;
        a volume of no medium has none to set."""
        material = self.GetMaterial()
        if material is not None:
            material.SetTransparency(transparency)

    def ResetTransparency(self, transparency: int = -1) -> None:
        """``ResetTransparency(percent)``: this volume's alone; below nought, the material's."""
        self._transparency = int(transparency)

    def GetTransparency(self) -> int:
        material = self.GetMaterial()
        if self._transparency >= 0 or material is None:
            return max(self._transparency, 0)
        return int(material.GetTransparency())

    def SetVisContainers(self, flag: bool = True) -> None:
        _manager().SetVisOption(0 if flag else 1)

    def SetVisLeaves(self, flag: bool = True) -> None:
        _manager().SetVisOption(1 if flag else 0)

    def SetVisOnly(self, flag: bool = True) -> None:
        _manager().SetVisOption(2 if flag else 0)

    @property
    def _xrd(self) -> Any:
        """What a pad paints of this volume: the solids of the tree below it, as they are now."""
        from .painting import primitive

        return primitive(self)

    def Draw(self, option: str = "") -> None:
        """``Draw``: into the current pad - cleared first unless ``same`` - as a wireframe."""
        from .painting import draw_volume

        draw_volume(self, str(option))

    def Raytrace(self, flag: bool = True) -> None:
        """``Raytrace``: ROOT's ray-traced picture is not drawn here; the wireframe stays."""

    def RandomRays(self, nrays: int = 10000, *args: Any) -> None:
        """``RandomRays``: ``TGeoManager``'s, with this the top volume for as long as it takes."""
        manager = _manager()
        top = manager.GetTopVolume()
        manager.SetTopVolume(self)
        try:
            manager.RandomRays(nrays, *args)
        finally:
            manager.SetTopVolume(top)

    def CheckOverlaps(self, *args: Any) -> None:
        raise UnsupportedFeatureError(
            "TGeoVolume::CheckOverlaps needs ROOT's TGeoChecker, which samples the surface "
            "of every shape and which xrdroot.pyroot does not have; FindNode says which volume a "
            "point is in, and drawing the volumes shows where they meet."
        )


class TGeoShapeAssembly(TGeoShape):
    """``TGeoShapeAssembly(volume)``: whatever an assembly's daughters take up. It is no shape
    of the geometry's, so it is not among the manager's."""

    def __init__(self, volume: Any) -> None:
        TNamed.__init__(self, "", "")
        self._values: list[float] = []
        self._extra: list[Any] = []
        self._volume = volume

    def IsAssembly(self) -> bool:
        return True

    def _mesh(self, steps: int) -> Mesh:
        return merged([node.GetVolume().GetShape()._mesh(steps).transformed(node.GetMatrix()._xrd)
                       for node in self._volume._nodes])  # fmt: skip

    def _box(self) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """Nothing at all until there is a daughter."""
        return super()._box() if self._volume.GetNdaughters() else (np.zeros(3), np.zeros(3))


class TGeoVolumeAssembly(TGeoVolume):
    """``TGeoVolumeAssembly(name)``: daughters grouped, its shape only what they take up."""

    def __init__(self, name: Any = "") -> None:
        super().__init__(name, TGeoShapeAssembly(self), None)

    def IsAssembly(self) -> bool:
        return True

    def IsVisible(self) -> bool:
        """``IsVisible``: never: there is nothing of its own to be seen."""
        return False


class TGeoNodeOffset(TGeoNode):
    """``TGeoNodeOffset``: one slice of a divided volume, placed by its pattern and index."""


class TGeoVolumeMulti(TGeoVolume):
    """``TGeoVolumeMulti``: the volumes a division makes, as one - ROOT's bookkeeping for a
    division whose slices differ; a file's is read as the volume it stands for."""
