"""A ``TGeoManager`` made again from the members a ROOT file records of it.

:mod:`~xrdroot.pyroot.geom.managerwrite` the other way about: its materials, its media, its
matrices, its volumes and the nodes that place them, and every solid as ROOT's class for the
kind the file names. Each is written once and referred back to from wherever else it is
reached, so :class:`Found` makes one object of each record, and the lists are filled in the
order ROOT had them.

The numbers ``CloseGeometry`` reports are counted from the tree the file describes, not by
walking the instances it makes: the file keeps the node count ROOT itself counted, and the
deepest level and the volume with most daughters come from the volumes' own daughter lists,
which are a few thousand where the placements those daughters make run to millions.

Each node is placed where the file puts it: by its matrix - a translation, a rotation, both, or
a general matrix - or, for a division, by its pattern finder and its index, as
``TGeoPatternFinder::cd`` places a slice. Each volume keeps the colours, line and visibility
the file gave it, and each material its transparency, so an imported geometry draws as ROOT's
does.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from ...geom import Matrix
from . import matrices, polyshapes
from .elements import TGeoElement, TGeoIsotope
from .manager import TGeoManager
from .managerwrite import ELEMENT_DEFINED, ELEMENT_USED, OVERLAPS
from .materials import TGeoMaterial, TGeoMedium, TGeoMixture
from .matrices import LISTED, OWNS, REGISTERED, SHIFTS
from .optical import TGDMLMatrix, TGeoBorderSurface, TGeoOpticalSurface, TGeoSkinSurface
from .shaperead import made_shape
from .volumes import TGeoVolume, TGeoVolumeAssembly, TGeoVolumeMulti

__all__ = ["Found", "built"]


class Found:
    """What has been made so far: the one object of each record. The record is kept beside it,
    so that no other is ever at the same address."""

    def __init__(self) -> None:
        self.made: dict[int, tuple[Any, Any]] = {}

    def __call__(self, entry: Any, make: Callable[[Any, Found], Any]) -> Any:
        """The object of ``entry``, by ``make`` the first time; of no record there is none."""
        if not isinstance(entry, dict):
            return None
        if id(entry) not in self.made:
            self.made[id(entry)] = (make(entry, self), entry)
        return self.made[id(entry)][0]

    def named(self, entry: Any, make: Callable[[Any, Found], Any]) -> Any:
        """The object of ``entry``, which a record of its own, of the name of one there is
        already, says again."""
        if entry is None or id(entry) in self.made:
            return self(entry, make)
        name = _named(entry).get("fName")
        told = (one for one, record in self.made.values()
                if type(one) in (TGeoMaterial, TGeoMixture, TGeoMedium) and one.GetName() == name)
        return next(told, None) or self(entry, make)

    def all(self, entries: Any, make: Callable[[Any, Found], Any]) -> list[Any]:
        return [self(entry, make) for entry in entries or []]


def _named(entry: Any) -> dict[str, Any]:
    """A record's name and title, which a class deriving from another keeps in its base's part."""
    bases = ("TGeoMaterial", "TGeoMatrix", "TGeoVolume", "TGeoNode")
    return entry.get("TNamed") or next((_named(entry[base]) for base in bases if base in entry), {})


def _called(made: Any, entry: Any) -> Any:
    """``made``, by the name and title the file gives it."""
    named = _named(entry)
    made.SetNameTitle(named.get("fName", ""), named.get("fTitle", ""))
    return made


# -- what things are made of -------------------------------------------------------------


def _isotope(entry: Any, _found: Found) -> Any:
    """An isotope, which is not one more of the table's for having been read."""
    made = TGeoIsotope()
    made._z, made._n, made._a = int(entry["fZ"]), int(entry["fN"]), float(entry["fA"])
    return _called(made, entry)


def _element(entry: Any, found: Found) -> Any:
    named = _named(entry)
    made = TGeoElement(named["fName"], named["fTitle"], int(entry["fZ"]), int(entry["fN"]),
                       float(entry["fA"]))  # fmt: skip
    isotopes = found.all(entry.get("fIsotopes"), _isotope)
    made._isotopes = list(zip(isotopes, map(float, entry.get("fAbundances", [])), strict=True))
    made._expected = len(isotopes)
    bits = int(named.get("fBits", 0))
    made.SetUsed(bool(bits & ELEMENT_USED))
    made.SetDefined(bool(bits & ELEMENT_DEFINED))
    return made


def _listed(held: Any, entries: Any) -> None:
    """Properties, each a name and what it refers to."""
    from ..core.objects import TNamed

    for entry in entries or []:
        held.Add(TNamed(entry["fName"], entry["fTitle"]))


#: The numbers a material is given or works out, by the member ROOT keeps each as.
MEASURED = {"fA": "_a", "fZ": "_z", "fDensity": "_density", "fRadLen": "_radlen",
            "fIntLen": "_intlen", "fTemperature": "_temperature",
            "fPressure": "_pressure"}  # fmt: skip


def _material(entry: Any, found: Found) -> Any:
    """A ``TGeoMaterial`` - one element - or the ``TGeoMixture`` a material of parts is."""
    name, base = _named(entry)["fName"], entry.get("TGeoMaterial", entry)
    if "fNelements" in entry:
        made: Any = TGeoMixture(name, int(entry["fNelements"]), float(base["fDensity"]))
        _parts(made, entry, found)
    else:
        made = TGeoMaterial(name)
        made._element = found(base.get("fElement"), _element)
    for member, kept in MEASURED.items():
        if member in base:
            setattr(made, kept, float(base[member]))
    made._state = int(base.get("fState", 0))
    made.SetTitle(_named(entry).get("fTitle", ""))
    _filled(made, base)
    _listed(made.GetProperties(), base.get("fProperties"))
    _listed(made.GetConstProperties(), base.get("fConstProperties"))
    return made


def _parts(mixture: Any, entry: Any, found: Found) -> None:
    """Each part's numbers, and - where the mixture was told them - its element and how many
    of its atoms there are."""
    mixture._as, mixture._zs, mixture._weights = (
        [float(number) for number in np.ravel(entry[name])]
        for name in ("fAmixture", "fZmixture", "fWeights"))  # fmt: skip
    mixture._natoms = [int(count) for count in np.ravel(entry.get("fNatoms", []))]
    if entry.get("fElements"):
        mixture._held = found.all(entry["fElements"], _element)
    mixture.AverageProperties()


def _filled(obj: Any, entry: Any) -> None:
    """How it is filled, which for a material is how much shows through it as well."""
    fill = entry.get("TAttFill") or {}
    obj.SetFillColor(int(fill.get("fFillColor", 19)))
    obj.SetFillStyle(int(fill.get("fFillStyle", 1001)))


def _medium(entry: Any, found: Found) -> Any:
    """A ``TGeoMedium``: its number, its material and the parameters a transport code reads."""
    named = _named(entry)
    made = TGeoMedium(named["fName"], int(entry.get("fId", 0)),
                      found.named(entry.get("fMaterial"), _material), entry.get("fParams"))
    made.SetTitle(named.get("fTitle", ""))
    return made


# -- where things are --------------------------------------------------------------------


#: A matrix's class by the name ROOT gives it; any other is a general one.
_PLACES: dict[str, type] = {
    "TGeoTranslation": matrices.TGeoTranslation, "TGeoRotation": matrices.TGeoRotation,
    "TGeoCombiTrans": matrices.TGeoCombiTrans, "TGeoScale": matrices.TGeoScale,
}  # fmt: skip


def _matrix(entry: Any, found: Found) -> Any:
    """The matrix the file records, of the class it names, or ``None`` for the identity."""
    turn = found(entry.get("fRotation"), _matrix)
    rotation = entry.get("fRotationMatrix")
    if rotation is None and turn is not None:
        rotation = turn.GetRotationMatrix()
    parts = rotation, entry.get("fTranslation"), entry.get("fScale")
    if all(part is None for part in parts):
        return None
    made = _called(_PLACES.get(getattr(entry, "classname", ""), matrices.TGeoHMatrix)(), entry)
    if turn is not None:
        made._rotation = turn
    made._set(_whole(*parts))
    bits = int(_named(entry).get("fBits", 0))
    for bit in (SHIFTS, LISTED, OWNS):
        made.SetBit(bit, bool(bits & bit))
    return made


def _whole(rotation: Any, translation: Any, scale: Any) -> Matrix:
    """The placement of those parts of one that are recorded."""
    turned = np.eye(3) if rotation is None else np.reshape(rotation, (3, 3)).astype(float)
    return Matrix(turned * (1.0 if scale is None else np.asarray(scale)),
                  (0.0, 0.0, 0.0) if translation is None else translation)  # fmt: skip


def _placement(node: Any, found: Found) -> Any:
    """Where a node puts its volume: its matrix, or - a division's - its slice's; ``None`` at
    the centre."""
    if not isinstance(node, dict):
        return None
    if node.get("fMatrix") is not None:
        return found(node["fMatrix"], _matrix)
    finder = node.get("fFinder")
    return _division(finder, int(node.get("fIndex", 0))) if finder is not None else None


def _division(finder: Any, index: int) -> Any:
    """``TGeoPatternFinder::cd(index)``: the slice's place - along an axis for ``X``, ``Y``,
    ``Z`` and the parallelepiped and trapezoid patterns, turned about ``z`` for ``CylPhi`` and
    ``SphPhi``, and at the centre for the radial and polar ones."""
    import math

    base = finder.get("TGeoPatternFinder", finder) if isinstance(finder, dict) else {}
    kind = str(getattr(finder, "classname", ""))
    where = float(base.get("fStart", 0.0)) + (index + 0.5) * float(base.get("fStep", 0.0))
    made = matrices.TGeoHMatrix()
    if kind.endswith("Phi"):
        angle = math.radians(where)
        c, s = math.cos(angle), math.sin(angle)
        made._set(Matrix([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]))
    elif kind[-1:] in "XYZ" and kind.startswith("TGeoPattern"):
        slant = finder if "Para" in kind or "Trap" in kind else {}
        made._set(Matrix(None, _along(kind[-1], where, slant)))
    return made


def _along(axis: str, where: float, slant: Any) -> tuple[float, float, float]:
    """A slice's translation along ``axis``, with a parallelepiped's or trapezoid's slant."""
    if axis == "X":
        return where, 0.0, 0.0
    if axis == "Y":
        return float(slant.get("fTxy", 0.0)) * where, where, 0.0
    return float(slant.get("fTxz", 0.0)) * where, float(slant.get("fTyz", 0.0)) * where, where


# -- the solids ----------------------------------------------------------------------------


def _joint(entry: Any, found: Found) -> Any:
    """What two shapes of a composite are joined by."""
    base = entry["TGeoBoolNode"]
    joins: Any = getattr(polyshapes, entry.classname)
    return joins(*(found(base[side], _shape) for side in ("fLeft", "fRight")),
                 *(found(base[side], _matrix) for side in ("fLeftMat", "fRightMat")))  # fmt: skip


def _shape(entry: Any, found: Found) -> Any:
    return made_shape(entry, lambda node: found(node, _joint)) if entry else None


# -- the tree ------------------------------------------------------------------------------


#: The volumes that are more than a solid of a medium, by the name ROOT gives each.
_VOLUMES: dict[str, type] = {
    "TGeoVolumeAssembly": TGeoVolumeAssembly, "TGeoVolumeMulti": TGeoVolumeMulti,
}  # fmt: skip


def _volume(entry: Any, found: Found) -> Any:
    """A volume of its solid and its medium, with nothing in it yet."""
    base, kind = entry.get("TGeoVolume", entry), getattr(entry, "classname", "")
    name = _named(entry)["fName"]
    if kind == "TGeoVolumeAssembly":
        made: Any = TGeoVolumeAssembly(name)
    else:
        made = _VOLUMES.get(kind, TGeoVolume)(name, found(base.get("fShape"), _shape))
    made.SetMedium(found.named(base.get("fMedium"), _medium))
    made.SetTitle(_named(entry)["fTitle"])
    made.SetNumber(base["fNumber"])
    made.ResetTransparency(base.get("fTransparency", -1))
    _dressed(made, base)
    _divided(made, base.get("fFinder"))
    return made


def _divided(volume: Any, finder: Any) -> None:
    """A divided volume's pattern, kept with it as ``TGeoVolume::GetFinder`` answers it."""
    from .patterns import pattern_from_record

    if isinstance(finder, dict):
        record = finder.get("TGeoPatternFinder", finder)
        volume.SetFinder(pattern_from_record(getattr(finder, "classname", ""), record, volume))


#: ``TGeoAtt``'s bits for a volume shown, and its daughters shown.
VIS_THIS, VIS_DAUGHTERS = 1 << 2, 1 << 3


def _dressed(volume: Any, entry: Any) -> None:
    """The volume's look as the file keeps it: line and fill, and whether it and its
    daughters are shown (``TGeoAtt::kVisThis``, ``kVisDaughters``)."""
    line = entry.get("TAttLine") or {}
    volume.SetLineColor(int(line.get("fLineColor", 1)))
    volume.SetLineStyle(int(line.get("fLineStyle", 1)))
    volume.SetLineWidth(int(line.get("fLineWidth", 1)))
    _filled(volume, entry)
    bits = int((entry.get("TGeoAtt") or {}).get("fGeoAtt", VIS_THIS | VIS_DAUGHTERS))
    volume.SetVisibility(bool(bits & VIS_THIS))
    volume.VisibleDaughters(bool(bits & VIS_DAUGHTERS))


def _copy_number(node: Any, index: int) -> int:
    """A node's copy number, as the file numbers it; its place in the list where it has none."""
    part = node.get("TGeoNode", {}) if isinstance(node, dict) else {}
    return int(part.get("fNumber", index)) if isinstance(part, dict) else index


class _Tree:
    """The volumes a file lists, and what is placed in which.

    A node says the volume it places by referring to its record, and a record of none that is
    listed by the number both have.
    """

    def __init__(self, members: Any, found: Found) -> None:
        self.found = found
        self.numbers: dict[int, Any] = {}
        self.volumes: list[Any] = []
        self.entries: list[Any] = []
        for entry in members.get("fVolumes") or []:
            self._listed(entry)
        self._filled()
        named = _named(members.get("fMasterVolume") or {}).get("fName")
        self.top = next((one for one in self.volumes if one.GetName() == named), self.volumes[0])

    def _filled(self) -> None:
        """Each volume's daughters, and then how often the file says it is held, which making
        them has changed."""
        for volume, base in zip(self.volumes, self.entries, strict=True):
            self._placed(volume, base)
        for volume, base in zip(self.volumes, self.entries, strict=True):
            volume._references = int(base.get("fRefCount", volume.GetRefCount()))

    def _listed(self, entry: Any) -> None:
        """A volume made, unless it is only the number of one, again."""
        base = entry.get("TGeoVolume", entry)
        if "fShape" not in base and int(base["fNumber"]) in self.numbers:
            return
        volume = self.found(entry, _volume)
        self.numbers.setdefault(volume.GetNumber(), volume)
        self.volumes.append(volume)
        self.entries.append(base)

    def volume(self, entry: Any) -> Any:
        """The volume ``entry`` is the record, or has the number, of."""
        if not isinstance(entry, dict):
            return None
        if id(entry) in self.found.made:
            return self.found.made[id(entry)][0]
        return self.numbers.get(int(entry.get("TGeoVolume", entry)["fNumber"]))

    def _placed(self, volume: Any, base: Any) -> None:
        """Put into ``volume`` each of the daughters its record says it has."""
        for index, node in enumerate(base.get("fNodes") or []):
            part = node.get("TGeoNode", node) if isinstance(node, dict) else {}
            daughter = self.volume(part.get("fVolume"))
            if daughter is None:
                continue
            made = volume.AddNode(daughter, _copy_number(node, index),
                                  _placement(node, self.found))  # fmt: skip
            named = _named(part)
            made.SetNameTitle(named.get("fName") or made.GetName(), named.get("fTitle", ""))
            made.SetOverlapping(int(named.get("fBits", 0)) & OVERLAPS)
            self.found.made[id(node)] = (made, node)

    def level(self) -> int:
        """How many levels of daughters hang below the top volume, as ``CountLevels`` counts."""
        depth: dict[int, int] = {}

        def deepest(volume: Any) -> int:
            if id(volume) not in depth:
                depth[id(volume)] = 0  # one being counted answers with no daughters below it
                depth[id(volume)] = max((1 + deepest(node.GetVolume())
                                         for node in volume.GetNodes()), default=0)  # fmt: skip
            return depth[id(volume)]

        return deepest(self.top)

    def widest(self) -> int:
        """The most daughters any one volume has, as ``CountLevels`` counts them."""
        return max((len(base.get("fNodes") or []) for base in self.entries), default=0)


def _uids(members: Any, volumes: list[Any]) -> int:
    """How many volume UIDs the geometry has: ROOT keeps them in a list whose first slot is
    free, and a file that does not keep it is counted by the volume numbers it wrote."""
    unique = members.get("fUniqueVolumes")
    return len(unique) - 1 if unique else len(volumes)


# -- surfaces, and what they and the materials refer to ------------------------------------


def _table(entry: Any, _found: Found) -> Any:
    made = _called(TGDMLMatrix("", int(entry["fNrows"]), int(entry["fNcols"])), entry)
    for at, value in enumerate(np.ravel(entry["fMatrix"])):
        made.Set(*divmod(at, int(entry["fNcols"])), value)
    return made


def _surface(entry: Any, _found: Found) -> Any:
    made = TGeoOpticalSurface("", *(entry[name] for name in ("fModel", "fFinish", "fType",
                                                             "fValue")))  # fmt: skip
    made.SetSigmaAlpha(entry["fSigmaAlpha"])
    made.SetPolish(entry["fPolish"])
    _listed(made.GetProperties(), entry["fProperties"])
    _listed(made.GetConstProperties(), entry["fConstProperties"])
    return _called(made, entry)


def _skin(entry: Any, found: Found) -> Any:
    return _called(TGeoSkinSurface("", "", found(entry["fSurface"], _surface),
                                   found(entry["fVolume"], _volume)), entry)  # fmt: skip


def _border(entry: Any, found: Found) -> Any:
    """A surface between two nodes, which are made already if they are in the tree."""
    nodes = (found.made.get(id(entry[end]), (None, None))[0] for end in ("fNode1", "fNode2"))
    return _called(TGeoBorderSurface("", "", found(entry["fSurface"], _surface), *nodes), entry)


# -- the whole of it -----------------------------------------------------------------------


#: How the geometry is drawn, by the member that says so.
SETTINGS = {"fNsegments": "nsegments", "fVisLevel": "vislevel", "fVisOption": "visoption",
            "fMaxVisNodes": "maxvisnodes"}  # fmt: skip


def _refilled(listed: Any, held: list[Any]) -> None:
    """What a list holds, in the file's order, and not the order it was all made in."""
    listed.Clear()
    for one in held:
        listed.Add(one)


def built(members: Any) -> TGeoManager:
    """The manager, and everything in it, made from the members ROOT's file records."""
    named = members["TNamed"]
    manager, found = TGeoManager(named["fName"], named["fTitle"], _hello=False), Found()
    tree = _contents(manager._lists, members, found)
    for held, name, make in (
        (manager.GetListOfGDMLMatrices(), "fGDMLMatrices", _table),
        (manager.GetListOfOpticalSurfaces(), "fOpticalSurfaces", _surface),
        (manager.GetListOfSkinSurfaces(), "fSkinSurfaces", _skin),
        (manager.GetListOfBorderSurfaces(), "fBorderSurfaces", _border),
    ):
        _refilled(held, found.all(members.get(name), make))
    manager._constants.update(members.get("fProperties") or {})
    manager._settings.update({setting: int(members[name]) for name, setting in SETTINGS.items()
                              if name in members})  # fmt: skip
    manager._loaded_from_file(tree.top, (int(members.get("fNNodes", 0)),
                                         _uids(members, tree.volumes), tree.level(),
                                         tree.widest()))  # fmt: skip
    manager.CloseGeometry()
    return manager


def _contents(kept: dict[str, Any], members: Any, found: Found) -> _Tree:
    """Materials, media, solids, matrices and volumes, each list ``kept`` in the file's order."""
    _refilled(kept["materials"], found.all(members.get("fMaterials"), _material))
    _refilled(kept["media"], found.all(members.get("fMedia"), _medium))
    solids = found.all(members.get("fShapes"), _shape)
    places = [one or matrices.gGeoIdentity for one in found.all(members.get("fMatrices"), _matrix)]
    tree = _Tree(members, found)
    _refilled(kept["volumes"], tree.volumes)
    if "fShapes" in members:
        _refilled(kept["shapes"], solids)
    if "fMatrices" in members:
        _refilled(kept["matrices"], places)
        REGISTERED.update({one.GetName(): one for one in places})
    return tree
