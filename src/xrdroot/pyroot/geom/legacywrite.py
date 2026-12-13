"""The first geometry package as a file keeps it: each object's members, for the writer.

A ``TGeometry`` is written whole - its materials, matrices and shapes, then the tree of nodes
standing on them - and within it one object met twice is one object: a node's shape is the one
in the list of shapes, written there and referred back to from the node, and a node's parent is
the node it was reached from. :class:`Told` keeps the record made of each, so that the writer
meets the same record again and refers back to it as ROOT does.

The numbers are the ones each constructor leaves in ROOT, which are not always those it was
given: a ``TTRAP`` keeps its angles in the half lengths of the ``TBRIK`` it derives from, and a
``TELTU`` is a ``TTUBE`` whose aspect ratio is its ``ry / rx``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from ...writer import BookedList, Record
from ..core.records import MEMBERS, tobject_members

__all__ = ["Told", "members_of"]

Members = dict[str, Any]


class Told:
    """What has been told of so far: the one record of each object, filled in once made.

    A record is kept before its members are worked out, because a node's daughters name the
    node as their parent.
    """

    def __init__(self) -> None:
        self.records: dict[int, Record] = {}

    def __call__(self, obj: Any) -> Record | None:
        """The record of ``obj``, or of no object none."""
        if obj is None:
            return None
        if id(obj) not in self.records:
            members: Members = {}
            self.records[id(obj)] = Record(obj.ClassName(), members, obj.GetTitle())
            members.update(WRITTEN[obj.ClassName()](obj, self))
        return self.records[id(obj)]

    def all(self, held: Any) -> BookedList:
        """The records of everything in ``held``: a list ROOT books, so one even of nothing."""
        return BookedList(self(obj) for obj in held)


def _named(obj: Any) -> Members:
    """The ``TNamed`` an object of this package is, its bits with it: whether a matrix mirrors
    and whether a node hides its daughters are kept there."""
    return {**tobject_members(obj), "fName": obj.GetName(), "fTitle": obj.GetTitle()}


def _look(obj: Any, *kinds: str) -> Members:
    """The line or fill attributes of ``obj``, each the parts ROOT streams of it."""
    parts = {"Line": ("Color", "Style", "Width"), "Fill": ("Color", "Style")}
    return {
        f"TAtt{kind}": {f"f{kind}{part}": getattr(obj, f"Get{kind}{part}")()
                        for part in parts[kind]}
        for kind in kinds
    }  # fmt: skip


def _material(obj: Any, _told: Told) -> Members:
    return {"TNamed": _named(obj), "fNumber": obj.GetNumber(), "fA": obj.GetA(),
            "fZ": obj.GetZ(), "fDensity": obj.GetDensity(), **_look(obj, "Fill"),
            "fRadLength": obj.GetRadLength(),
            "fInterLength": obj.GetInterLength()}  # fmt: skip


def _mixture(obj: Any, told: Told) -> Members:
    parts = np.array(obj._elements, dtype=np.float32).reshape(-1, 3)
    return {"TMaterial": _material(obj, told), "fNmixt": obj.GetNmixt(),
            "fAmixt": parts[:, 0], "fZmixt": parts[:, 1], "fWmixt": parts[:, 2]}  # fmt: skip


def _matrix(obj: Any, _told: Told) -> Members:
    theta, phi, psi = obj._angles
    return {"TNamed": _named(obj), "fNumber": obj.GetNumber(), "fType": obj.GetType(),
            "fTheta": theta, "fPhi": phi, "fPsi": psi,
            "fMatrix": np.array(obj.GetMatrix())}  # fmt: skip


def _shape(obj: Any, told: Told) -> Members:
    return {"TNamed": _named(obj), **_look(obj, "Line", "Fill"), "TAtt3D": {},
            "fNumber": obj.GetNumber(), "fVisibility": obj.GetVisibility(),
            "fMaterial": told(obj.GetMaterial())}  # fmt: skip


def _brik(obj: Any, told: Told, *half: float) -> Members:
    """A box of the half lengths ``half``, as every shape of six faces derives from one."""
    return {"TShape": _shape(obj, told), **dict(zip(("fDx", "fDy", "fDz"), half, strict=True))}


def _tube(obj: Any, told: Told, rmin: float, rmax: float, dz: float,
          aspect: float = 1.0) -> Members:  # fmt: skip
    """A tube, which a cone and a cut or elliptic tube derive from: it draws itself in as many
    steps as ``fNdiv`` says, and says none until it is told how many."""
    return {"TShape": _shape(obj, told), "fRmin": rmin, "fRmax": rmax, "fDz": dz, "fNdiv": 0,
            "fAspectRatio": aspect}  # fmt: skip


def _segment(obj: Any, told: Told, *values: float) -> Members:
    rmin, rmax, dz, phi1, phi2 = values
    return {"TTUBE": _tube(obj, told, rmin, rmax, dz), "fPhi1": phi1, "fPhi2": phi2}


def _trd1(obj: Any, told: Told) -> Members:
    dx1, dx2, dy, dz = obj._values
    return {"TBRIK": _brik(obj, told, dx1, dy, dz), "fDx2": dx2}


def _trd2(obj: Any, told: Told) -> Members:
    dx1, dx2, dy1, dy2, dz = obj._values
    return {"TBRIK": _brik(obj, told, dx1, dy1, dz), "fDx2": dx2, "fDy2": dy2}


#: A trapezoid's members after its ``TBRIK``, in the order its constructor is given them.
CORNERS = ("fH1", "fBl1", "fTl1", "fAlpha1", "fH2", "fBl2", "fTl2", "fAlpha2")


def _trap(obj: Any, told: Told) -> Members:
    dz, theta, phi, *corners = obj._values
    return {"TBRIK": _brik(obj, told, theta, phi, dz), **dict(zip(CORNERS, corners, strict=True))}


def _gtra(obj: Any, told: Told) -> Members:
    dz, theta, phi, twist, *corners = obj._values
    return {"TBRIK": _brik(obj, told, theta, phi, dz), "fTwist": twist,
            **dict(zip(CORNERS, corners, strict=True))}  # fmt: skip


def _para(obj: Any, told: Told) -> Members:
    angles = dict(zip(("fAlpha", "fTheta", "fPhi"), obj._values[3:], strict=True))
    return {"TBRIK": _brik(obj, told, *obj._values[:3]), **angles}


def _cone(obj: Any, told: Told) -> Members:
    dz, rmin, rmax, rmin2, rmax2 = obj._values
    return {"TTUBE": _tube(obj, told, rmin, rmax, dz), "fRmin2": rmin2, "fRmax2": rmax2}


def _cons(obj: Any, told: Told) -> Members:
    dz, rmin, rmax, rmin2, rmax2, phi1, phi2 = obj._values
    return {"TTUBS": _segment(obj, told, rmin, rmax, dz, phi1, phi2), "fRmin2": rmin2,
            "fRmax2": rmax2}  # fmt: skip


def _sphere(obj: Any, told: Told) -> Members:
    names = ("fRmin", "fRmax", "fThemin", "fThemax", "fPhimin", "fPhimax")
    return {"TShape": _shape(obj, told), "fNdiv": 20, "fAspectRatio": 1.0,
            **dict(zip(names, obj._values, strict=True)),
            "faX": 1.0, "faY": 1.0, "faZ": 1.0}  # fmt: skip


def _eltu(obj: Any, told: Told) -> Members:
    rx, ry, dz = obj._values
    return {"TTUBE": _tube(obj, told, 0.0, rx, dz, ry / rx if rx else 1.0)}


def _unit(normal: Any) -> Any:
    """``TMath::Normalize`` of three floats: over the largest of them, then by the length."""
    given = np.array(normal, dtype=np.float32)
    largest = np.abs(given).max()
    if not largest:
        return given
    length = largest * np.sqrt(np.float32(np.square(given / largest).sum()))
    return given / length


def _ctub(obj: Any, told: Told) -> Members:
    values = obj._values
    return {"TTUBS": _segment(obj, told, *values[:5]), "fCosLow": _unit(values[5:8]),
            "fCosHigh": _unit(values[8:])}  # fmt: skip


def _polycone(obj: Any, told: Told, sides: int = 0) -> Members:
    z, rmin, rmax = np.array(obj._sections, dtype=np.float32).reshape(-1, 3).T
    return {"TShape": _shape(obj, told), "fPhi1": obj._values[0], "fDphi1": obj._values[1],
            "fNdiv": sides, "fNz": len(z), "fRmin": rmin, "fRmax": rmax, "fDz": z}  # fmt: skip


def _extruded(obj: Any, told: Told) -> Members:
    x, y = np.array(obj._outline, dtype=np.float32).reshape(-1, 2).T
    z, x0, y0, scale = np.array(obj._sections, dtype=np.float32).reshape(-1, 4).T
    return {"TShape": _shape(obj, told), "fNxy": len(x), "fNxyAlloc": len(x), "fNz": len(z),
            "fNzAlloc": len(z), "fXvtx": x, "fYvtx": y, "fZ": z, "fScale": scale, "fX0": x0,
            "fY0": y0, "fPolygonShape": 0, "fZOrdering": 0, "fSplitConcave": False}  # fmt: skip


def _node(obj: Any, told: Told) -> Members:
    x, y, z = obj._at
    daughters = obj.GetListOfNodes()
    return {"TNamed": _named(obj), **_look(obj, "Line", "Fill"), "TAtt3D": {}, "fX": x,
            "fY": y, "fZ": z, "fMatrix": told(obj.GetMatrix()), "fShape": told(obj.GetShape()),
            "fParent": told(obj.GetParent()),
            "fNodes": told.all(daughters) if daughters else None, "fOption": obj.GetOption(),
            "fVisibility": obj.GetVisibility()}  # fmt: skip


def _geometry(obj: Any, told: Told) -> Members:
    return {"TNamed": _named(obj), "fMaterials": told.all(obj.GetListOfMaterials()),
            "fMatrices": told.all(obj.GetListOfMatrices()),
            "fShapes": told.all(obj.GetListOfShapes()),
            "fNodes": told.all(obj.GetListOfNodes()), "fBomb": obj.GetBomb()}  # fmt: skip


#: How each class is made into members, by the name ROOT gives it.
WRITTEN: dict[str, Callable[[Any, Told], Members]] = {
    "TGeometry": _geometry,
    "TNode": _node,
    "TMaterial": _material,
    "TMixture": _mixture,
    "TRotMatrix": _matrix,
    "TBRIK": lambda obj, told: _brik(obj, told, *obj._values),
    "TTRD1": _trd1,
    "TTRD2": _trd2,
    "TTRAP": _trap,
    "TGTRA": _gtra,
    "TPARA": _para,
    "TTUBE": lambda obj, told: _tube(obj, told, *obj._values),
    "TTUBS": lambda obj, told: _segment(obj, told, *obj._values),
    "TCONE": _cone,
    "TCONS": _cons,
    "TSPHE": _sphere,
    "TELTU": _eltu,
    "TCTUB": _ctub,
    "TPCON": _polycone,
    "TPGON": lambda obj, told: {"TPCON": _polycone(obj, told, int(obj._values[2]))},
    "TXTRU": _extruded,
}


def members_of(obj: Any, _writer: Any) -> Members:
    """The members of one object of the old package and, inside them, of all it holds."""
    found = Told()(obj)
    assert found is not None  # only no object at all has no record
    return dict(found.members)


MEMBERS.update(dict.fromkeys(WRITTEN, members_of))
