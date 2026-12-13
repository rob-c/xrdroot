"""A geometry made in memory as a file keeps it: ROOT's ``TGeoManager``, for the writer.

Everything in a geometry is in one of its lists and reached from others besides - a volume from
every node that places it, a matrix from a node and from the list of matrices - and is written
once, where it is met first, and referred back to after that. :class:`Told` keeps the record
made of each object, so that the writer meets the same record again, as
:mod:`~xrdroot.pyroot.geom.legacywrite` does for the first geometry package.

What ROOT works out as it closes a geometry is worked out here as it is written: how many nodes
there are below each volume, how often each is placed, and - when the file is to have them - the
slices that say which of a volume's daughters lie where.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...geom.voxels import overlapping, placed_boxes, sliced
from ...writer import NO_ARRAY, BookedList, Record
from .matrices import LISTED, OWNS, SHIFTS, TURNS, TGeoHMatrix
from .shapewrite import SHAPES, named, shape_id

__all__ = ["Told", "manager_record"]

Members = dict[str, Any]

#: ``TGeoAtt``'s bits: a volume or node shown, its daughters shown, and both tracked in.
SHOWN, DAUGHTERS_SHOWN, TRACKED = 1 << 2, 1 << 3, 3 << 10
#: ``TGeoVolume``'s bits: placed twice or more, sliced along its axes, and placed.
REPLICATED, SLICED, PLACED = 1 << 14, 1 << 20, 1 << 23
#: A ``TGeoMatrix`` that stretches, and one that mirrors.
STRETCHES, MIRRORS = 1 << 19, 1 << 20
#: ``TGeoMaterial::kMatUsed``, and ``TGeoElement``'s ``kElemUsed`` and ``kElemDefined``.
MATERIAL_USED, ELEMENT_USED, ELEMENT_DEFINED = 1 << 17, 1 << 17, 1 << 18
#: ``TGeoNodeOverlap``'s bit on a node that may overlap its neighbours.
OVERLAPS = 1 << 17
#: How many numbers a medium keeps, and the particle codes a geometry has room for.
PARAMETERS, CODES = 20, 1024
#: The depth a geometry of fewer than thirty levels is given room for.
LEVELS = 100
#: The lists of a ``TGeoManager`` that stay empty until something is tracked or aligned.
EMPTY = ("fPhysicalNodes", "fTracks", "fPdgNames", "fOverlaps", "fRegions", "fHashPNE")


class Told:
    """What has been told of so far: the one record of each object, filled in once made."""

    def __init__(self, manager: Any, voxels: bool) -> None:
        self.voxels = voxels
        self.records: dict[int, tuple[Record, Any]] = {}
        self.numbers = {id(shape): at for at, shape in enumerate(manager.GetListOfShapes())}
        self.used = {id(volume.GetMaterial()) for volume in manager.GetListOfVolumes()}
        self.placed = _placements(manager)

    def __call__(self, obj: Any) -> Record | None:
        """The record of ``obj``, or of no object none. The object is kept beside it: one made
        while writing would be gone before its record was, and its identity another's."""
        if obj is None:
            return None
        if id(obj) not in self.records:
            kind = obj.ClassName()
            members: Members = {}
            write = WRITTEN.get(kind)
            if write is None:
                raise UnsupportedFeatureError(
                    f"the geometry holds a {kind}, {obj.GetName()!r}, which xrdroot does not "
                    f"write to a ROOT file; take it out of the geometry, or export the geometry "
                    f"as GDML instead"
                )
            self.records[id(obj)] = (Record(kind, members, str(obj.GetTitle())), obj)
            members.update(write(obj, self))
        return self.records[id(obj)][0]

    def all(self, held: Iterable[Any]) -> BookedList:
        """The records of everything in ``held``, a list even of nothing."""
        return BookedList(self(obj) for obj in held)

    def shape_id(self, shape: Any) -> int:
        """A shape's number, nought for one the geometry does not list."""
        at = self.numbers.get(id(shape))
        return 0 if at is None else shape_id(at)


def _placements(manager: Any) -> dict[int, int]:
    """How often each volume is placed, the top one once by the geometry itself."""
    found = {id(manager.GetTopVolume()): 1}
    for volume in manager.GetListOfVolumes():
        for node in volume._nodes:
            at = id(node.GetVolume())
            found[at] = found.get(at, 0) + 1
    return found


# -- placements --------------------------------------------------------------------------


def _matrix(obj: Any, *_: Any) -> Members:
    """The ``TGeoMatrix`` under each kind, whose bits say what the matrix does."""
    bits = obj._bitword() & (SHIFTS | LISTED | OWNS)
    for does, bit in ((obj.IsTranslation(), SHIFTS), (obj.IsRotation(), TURNS),
                      (obj.IsScale(), STRETCHES), (obj.IsReflection(), MIRRORS)):  # fmt: skip
        bits |= bit if does else 0
    return {"TGeoMatrix": {"TNamed": named(obj, bits)}}


def _shift(obj: Any) -> Any:
    return np.array(obj.GetTranslation(), dtype=float)


def _translation(obj: Any, _told: Told) -> Members:
    return {**_matrix(obj), "fTranslation": _shift(obj)}


def _rotation(obj: Any, _told: Told) -> Members:
    return {**_matrix(obj), "fRotationMatrix": np.array(obj.GetRotationMatrix())}


def _scale(obj: Any, _told: Told) -> Members:
    return {**_matrix(obj), "fScale": obj.parts()[1]}


def _combined(obj: Any, told: Told) -> Members:
    return {**_translation(obj, told), "fRotation": told(obj.GetRotation())}


def _general(obj: Any, told: Told) -> Members:
    rotation, scale = obj.parts()
    return {**_translation(obj, told), "fRotationMatrix": rotation.reshape(9), "fScale": scale}


# -- what things are made of -------------------------------------------------------------


def _isotope(obj: Any, _told: Told) -> Members:
    return {"TNamed": named(obj), "fZ": obj.GetZ(), "fN": obj.GetN(), "fA": obj.GetA()}


def _element(obj: Any, told: Told) -> Members:
    bits = (ELEMENT_USED if obj.IsUsed() else 0) | (ELEMENT_DEFINED if obj.IsDefined() else 0)
    count = obj.GetNisotopes()
    isotopes = [obj.GetIsotope(at) for at in range(count)]
    shares = np.array([obj.GetRelativeAbundance(at) for at in range(count)], dtype=float)
    return {"TNamed": named(obj, bits), "fZ": obj.Z(), "fN": obj.N(), "fNisotopes": count,
            "fA": obj.A(), "fIsotopes": told.all(isotopes) if isotopes else None,
            "fAbundances": shares, "fCoulomb": obj.GetfCoulomb(),
            "fRadTsai": obj.GetfRadTsai()}  # fmt: skip


def _refers(obj: Any) -> Members:
    """The properties of a material or a surface, each a name and the matrix it refers to."""
    lists = {"fProperties": obj.GetProperties(), "fConstProperties": obj.GetConstProperties()}
    return {name: BookedList(Record("TNamed", named(one), one.GetTitle()) for one in held)
            for name, held in lists.items()}  # fmt: skip


def _fill(obj: Any) -> Members:
    return {"fFillColor": obj.GetFillColor(), "fFillStyle": obj.GetFillStyle()}


def _material(obj: Any, told: Told) -> Members:
    bits = MATERIAL_USED if id(obj) in told.used else 0
    return {"TNamed": named(obj, bits), "TAttFill": _fill(obj), "fIndex": obj.GetIndex(),
            "fA": obj.GetA(), "fZ": obj.GetZ(), "fDensity": obj.GetDensity(),
            "fRadLen": obj.GetRadLen(), "fIntLen": obj.GetIntLen(),
            "fTemperature": obj.GetTemperature(), "fPressure": obj.GetPressure(),
            "fState": obj.GetState(), "fShader": None, "fCerenkov": None,
            "fElement": told(obj.GetBaseElement()), **_refers(obj)}  # fmt: skip


def _mixture(obj: Any, told: Told) -> Members:
    """A mixture, which has each part's atoms only if it was said how many there are, and the
    elements only if one was given as such and not as its numbers."""
    count, atoms = obj.GetNelements(), obj.GetNmixt()
    given = obj._held is not None
    elements = told.all(obj.GetElement(at) for at in range(count)) if given else None
    return {"TGeoMaterial": _material(obj, told), "fNelements": count,
            "fZmixture": obj.GetZmixt(), "fAmixture": obj.GetAmixt(), "fWeights": obj.GetWmixt(),
            "fNatoms": NO_ARRAY if atoms is None else atoms, "fVecNbOfAtomsPerVolume": NO_ARRAY,
            "fElements": elements}  # fmt: skip


def _medium(obj: Any, told: Told) -> Members:
    numbers = np.array([obj.GetParam(at) for at in range(PARAMETERS)], dtype=float)
    return {"TNamed": named(obj), "fId": obj.GetId(), "fParams": numbers,
            "fMaterial": told(obj.GetMaterial())}  # fmt: skip


# -- the tree ------------------------------------------------------------------------------


def _joint(obj: Any, told: Told) -> Members:
    """What two shapes of a composite are joined by."""
    plain = {"TObject": {"fUniqueID": 0, "fBits": 0}}
    return {"TGeoBoolNode": {**plain, "fLeft": told(obj.GetLeftShape()),
                             "fRight": told(obj.GetRightShape()),
                             "fLeftMat": told(obj.GetLeftMatrix()),
                             "fRightMat": told(obj.GetRightMatrix())}}  # fmt: skip


def _boxes(volume: Any) -> Any:
    """Where each daughter of a volume is, as the six numbers of its box."""
    return placed_boxes(
        (*node.GetVolume().GetShape()._box(), node.GetMatrix()._xrd) for node in _ordered(volume)
    )


def _ordered(volume: Any) -> list[Any]:
    """A volume's nodes as closing a geometry leaves them: those that may overlap last."""
    return sorted(volume._nodes, key=lambda node: bool(node.IsOverlapping()))


#: The members of one axis of a ``TGeoVoxelFinder``, as each is called with the axis's letter,
#: small or capital.
AXIS = {"f{1}b": "edges", "fOB{0}": "starts", "fOE{0}": "extra_starts", "fExtra{1}": "extra",
        "fNslice{1}": "counts", "fIndc{1}": "bits"}  # fmt: skip


def _voxels(volume: Any, told: Told) -> Record | None:
    """The slices of a volume's daughters, if they can be told apart by them."""
    boxes = _boxes(volume)
    found = sliced(boxes, *volume.GetShape()._box())
    if found is None:
        return None
    members: Members = {"TObject": {"fUniqueID": 0, "fBits": 0}, "fVolume": told(volume)}
    for axis, one in zip("xyz", found, strict=True):
        members[f"fIb{axis}"] = len(one.edges)
        for count, held in ((f"fNo{axis}", one.starts), (f"fNe{axis}", one.extra),
                            (f"fN{axis}", one.bits)):  # fmt: skip
            members[count] = len(held)
        members.update({name.format(axis, axis.upper()): getattr(one, part)
                        for name, part in AXIS.items()})  # fmt: skip
    members |= {"fNboxes": boxes.size, "fBoxes": boxes.reshape(-1),
                "fPriority": np.array([one.priority for one in found], dtype=np.int32)}  # fmt: skip
    return Record("TGeoVoxelFinder", members)


def _shown(volume: Any) -> int:
    return (TRACKED | (SHOWN if volume.IsVisible() else 0)
            | (DAUGHTERS_SHOWN if volume.IsVisDaughters() else 0))  # fmt: skip


def _placed(volume: Any, told: Told) -> int:
    """The bits that say a volume is placed somewhere, and in more than one place."""
    times = told.placed.get(id(volume), 0)
    return (PLACED if times else 0) | (REPLICATED if times > 1 else 0)


def _volume(obj: Any, told: Told) -> Members:
    if obj.GetFinder() is not None:
        raise UnsupportedFeatureError(
            f"the volume {obj.GetName()!r} is divided by a {obj.GetFinder().ClassName()}, which "
            f"xrdroot does not write to a ROOT file; place its slices with AddNode instead"
        )
    looked = told.voxels and obj.GetNdaughters() > 0
    nodes = _ordered(obj)
    line = {f"fLine{part}": getattr(obj, f"GetLine{part}")()
            for part in ("Color", "Style", "Width")}  # fmt: skip
    return {"TNamed": named(obj, _placed(obj, told) | (SLICED if looked else 0)),
            "TGeoAtt": {"fGeoAtt": _shown(obj)}, "TAttLine": line, "TAttFill": _fill(obj),
            "TAtt3D": {}, "fNodes": told.all(nodes) if nodes else None,
            "fShape": told(obj.GetShape()), "fMedium": told(obj.GetMedium()), "fFinder": None,
            "fVoxels": _voxels(obj, told) if looked else None,
            "fNumber": obj.GetNumber(), "fNtotal": obj.GetNtotal(),
            "fRefCount": obj.GetRefCount(), "fTransparency": obj._transparency}  # fmt: skip


def _assembly(obj: Any, told: Told) -> Members:
    return {"TGeoVolume": _volume(obj, told)}


def _node(obj: Any, told: Told) -> Members:
    met = _met(obj) if obj.IsOverlapping() else []
    node = {"TNamed": named(obj, OVERLAPS if obj.IsOverlapping() else 0),
            "TGeoAtt": {"fGeoAtt": TRACKED | SHOWN | DAUGHTERS_SHOWN},
            "fVolume": told(obj.GetVolume()), "fMother": told(obj.GetMotherVolume()),
            "fNumber": obj.GetNumber(), "fNovlp": len(met),
            "fOverlaps": np.array(met, dtype=np.int32)}  # fmt: skip
    return {"TGeoNode": node, "fMatrix": told(obj.GetMatrix())}


def _met(node: Any) -> list[int]:
    """The neighbours whose boxes a node that may overlap reaches into."""
    mother = node.GetMotherVolume()
    return overlapping(_boxes(mother), _ordered(mother).index(node))


# -- surfaces ------------------------------------------------------------------------------


def _table(obj: Any, _told: Told) -> Members:
    rows, columns = obj.GetRows(), obj.GetCols()
    values = [obj.Get(row, column) for row in range(rows) for column in range(columns)]
    return {"TNamed": named(obj), "fNelem": rows * columns, "fNrows": rows, "fNcols": columns,
            "fMatrix": np.array(values, dtype=float)}  # fmt: skip


def _surface(obj: Any, _told: Told) -> Members:
    return {"TNamed": named(obj), "fName": "", "fType": obj.GetType(), "fModel": obj.GetModel(),
            "fFinish": obj.GetFinish(), "fValue": obj.GetValue(),
            "fSigmaAlpha": obj.GetSigmaAlpha(), "fPolish": obj.GetPolish(),
            **_refers(obj)}  # fmt: skip


def _skin(obj: Any, told: Told) -> Members:
    return {"TNamed": named(obj), "fSurface": told(obj.GetSurface()),
            "fVolume": told(obj.GetVolume())}  # fmt: skip


def _border(obj: Any, told: Told) -> Members:
    return {"TNamed": named(obj), "fSurface": told(obj.GetSurface()),
            "fNode1": told(obj.GetNode1()), "fNode2": told(obj.GetNode2())}  # fmt: skip


#: How each class is made into members, by the name ROOT gives it.
WRITTEN: dict[str, Callable[[Any, Told], Members]] = {
    "TGeoIdentity": _matrix, "TGeoTranslation": _translation, "TGeoRotation": _rotation,
    "TGeoScale": _scale, "TGeoCombiTrans": _combined, "TGeoHMatrix": _general,
    "TGeoIsotope": _isotope, "TGeoElement": _element, "TGeoMaterial": _material,
    "TGeoMixture": _mixture, "TGeoMedium": _medium, "TGeoUnion": _joint,
    "TGeoIntersection": _joint, "TGeoSubtraction": _joint, "TGeoVolume": _volume,
    "TGeoVolumeAssembly": _assembly, "TGeoNodeMatrix": _node, "TGDMLMatrix": _table,
    "TGeoOpticalSurface": _surface, "TGeoSkinSurface": _skin, "TGeoBorderSurface": _border,
    **SHAPES,
}  # fmt: skip


# -- the whole of it -----------------------------------------------------------------------


def _settings(manager: Any) -> Members:
    """The numbers a geometry has of itself: how it is drawn, and what nothing has changed."""
    if manager.GetParallelWorld() is not None or manager.GetListOfPhysicalNodes().GetEntries():
        raise UnsupportedFeatureError(
            "A geometry with physical nodes or a parallel world is not written to a ROOT file by "
            "xrdroot.pyroot, which would leave them out; export it to a .gdml file, which keeps "
            "the volumes where they were aligned to, or write it before making them."
        )
    nodes = manager.GetTopVolume().GetNtotal() if manager.IsClosed() else 0
    return {"fNNodes": nodes, "fVisDensity": 0.0, "fExplodedView": 0,
            "fVisOption": manager.GetVisOption(), "fVisLevel": manager.GetVisLevel(),
            "fNsegments": manager.GetNsegments(), "fNtracks": 0,
            "fMaxVisNodes": manager.GetMaxVisNodes(), "fNpdg": 0,
            "fPdgId": np.zeros(CODES, dtype=np.int32), "fPhiCut": False, "fTimeCut": False,
            "fNLevel": LEVELS, "fSizePNEId": 0, "fNPNEId": 0,
            "fKeyPNEId": np.zeros(0, dtype=np.int32), "fValuePNEId": np.zeros(0, dtype=np.int32),
            "fUsePWNav": False, "fParallelWorld": None}  # fmt: skip


def _unique(manager: Any) -> list[Any]:
    """The master volume, and then the first volume of each name by its number."""
    first: dict[int, Any] = {}
    for volume in manager.GetListOfVolumes():
        first.setdefault(volume.GetNumber(), volume)
    return [manager.GetMasterVolume(), *(first[number] for number in sorted(first))]


def manager_record(manager: Any, voxels: bool = True) -> Record:
    """``manager`` as the writer takes it, with the slices of its volumes if it is closed and
    ``voxels`` says so."""
    if manager.GetTopVolume() is None:
        raise UnsupportedFeatureError(
            f"the geometry {manager.GetName()!r} has no top volume, so there is no tree of it to "
            f"write to a ROOT file; say which volume is the whole of it with SetTopVolume first"
        )
    told = Told(manager, voxels and manager.IsClosed())
    lists = {"fMatrices": manager.GetListOfMatrices(), "fShapes": manager.GetListOfShapes(),
             "fVolumes": manager.GetListOfVolumes(),
             "fGDMLMatrices": manager.GetListOfGDMLMatrices(),
             "fOpticalSurfaces": manager.GetListOfOpticalSurfaces(),
             "fSkinSurfaces": manager.GetListOfSkinSurfaces(),
             "fBorderSurfaces": manager.GetListOfBorderSurfaces(),
             "fMaterials": manager.GetListOfMaterials(), "fMedia": manager.GetListOfMedia(),
             "fNodes": [manager.GetTopNode()], "fUniqueVolumes": _unique(manager)}  # fmt: skip
    members = {"TNamed": named(manager), **_settings(manager), "fStreamVoxels": voxels,
               **{name: BookedList() for name in EMPTY},
               **{name: told.all(held) for name, held in lists.items()},
               "fMasterVolume": told(manager.GetMasterVolume()), "fGLMatrix": told(TGeoHMatrix()),
               "fProperties": dict(sorted(manager._constants.items()))}  # fmt: skip
    return Record("TGeoManager", members, manager.GetTitle())
