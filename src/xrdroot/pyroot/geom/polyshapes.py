"""The ``TGeo`` solids built up after they are made: section by section, facet by facet.

A polycone or polygon (``TGeoPcon``, ``TGeoPgon``) is given its sections
with ``DefineSection``, an extruded polygon (``TGeoXtru``) its outline
with ``DefinePolygon`` and its sections after, a tessellated solid
(``TGeoTessellated``) its facets with ``AddFacet`` - or all at once from
a Wavefront ``.obj`` file - and a composite (``TGeoCompositeShape``) is a
Boolean expression over other shapes, drawn as its components are.
"""

from __future__ import annotations

import math
from typing import Any, ClassVar

import numpy as np

from ...geom import shapes as build
from ...geom.composite import parse
from ...geom.mesh import Mesh, merged
from ...geom.wavefront import ObjError, read_obj
from ..core.messages import Error
from ..core.objects import TNamed
from .matrices import REGISTERED, gGeoIdentity
from .shapes import TGeoShape

__all__ = [
    "TGeoBoolNode", "TGeoUnion", "TGeoIntersection", "TGeoSubtraction",
    "TGeoPcon", "TGeoPgon", "TGeoXtru", "TGeoTessellated", "TGeoCompositeShape",
]  # fmt: skip


def _point(given: Any) -> tuple[float, float, float]:
    """A vertex - three numbers, or a ``Vertex_t`` - as three floats."""
    return float(given[0]), float(given[1]), float(given[2])


class TGeoPcon(TGeoShape):
    """``TGeoPcon(phi, dphi, nz)``: a polycone, its ``nz`` sections given by ``DefineSection``."""

    PARAMETERS: ClassVar[tuple[str, ...]] = ("Phi1", "Dphi", "Nz")

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self._sections = [[0.0, 0.0, 0.0] for _ in range(int(self._values[-1]))]

    def DefineSection(self, index: int, z: float, rmin: float, rmax: float) -> None:
        self._sections[int(index)] = [float(z), float(rmin), float(rmax)]

    def GetZ(self, index: int = 0) -> float:
        return self._sections[int(index)][0]

    def GetRmin(self, index: int = 0) -> float:
        return self._sections[int(index)][1]

    def GetRmax(self, index: int = 0) -> float:
        return self._sections[int(index)][2]

    def _mesh(self, steps: int) -> Mesh:
        return build.pcon(self._values[0], self._values[1], self._sections, steps)


class TGeoPgon(TGeoPcon):
    """``TGeoPgon(phi, dphi, nedges, nz)``: a polycone of ``nedges`` flat sides."""

    PARAMETERS = ("Phi1", "Dphi", "Nedges", "Nz")

    def _mesh(self, steps: int) -> Mesh:
        return build.pgon(self._values[0], self._values[1], int(self._values[2]), self._sections)

    def _box(self) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """The box of the circle about the sides, or of the part of it there is."""
        start, turn, sides = self._values[:3]
        planes = np.asarray(self._sections)
        outer = planes[:, 2].max() / math.cos(math.radians(0.5 * turn / sides))
        ends = np.radians([start, start + turn])
        corners = np.array([radius * np.array([np.cos(ends), np.sin(ends)])
                            for radius in (outer, planes[:, 1].min())])  # fmt: skip
        low, high = corners.min(axis=(0, 2)), corners.max(axis=(0, 2))
        for side, axis in ((high, 0), (high, 1), (low, 0), (low, 1)):
            towards = 90.0 * axis + (180.0 if side is low else 0.0)
            if (towards - start) % 360.0 <= turn:
                side[axis] = outer if side is high else -outer
        least = np.array([*low, planes[:, 0].min()])
        most = np.array([*high, planes[:, 0].max()])
        return 0.5 * (most - least), 0.5 * (most + least)


class TGeoXtru(TGeoShape):
    """``TGeoXtru(nz)``: a polygon (``DefinePolygon``) extruded through ``nz`` sections."""

    PARAMETERS = ("Nz",)

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self._polygon: list[tuple[float, float]] = []
        self._sections = [[0.0, 0.0, 0.0, 1.0] for _ in range(int(self._values[0]))]

    def DefinePolygon(self, count: int, x: Any, y: Any) -> bool:
        self._polygon = [(float(x[i]), float(y[i])) for i in range(int(count))]
        return True

    def DefineSection(self, index: int, z: float, x0: float = 0.0, y0: float = 0.0,
                      scale: float = 1.0) -> None:  # fmt: skip
        self._sections[int(index)] = [float(z), float(x0), float(y0), float(scale)]

    def GetNvert(self) -> int:
        return len(self._polygon)

    def GetX(self, index: int) -> float:
        return self._polygon[int(index)][0]

    def GetY(self, index: int) -> float:
        return self._polygon[int(index)][1]

    def GetZ(self, index: int = 0) -> float:
        return self._sections[int(index)][0]

    def GetXOffset(self, index: int) -> float:
        return self._sections[int(index)][1]

    def GetYOffset(self, index: int) -> float:
        return self._sections[int(index)][2]

    def GetScale(self, index: int) -> float:
        return self._sections[int(index)][3]

    def _mesh(self, steps: int) -> Mesh:
        return build.xtru(self._polygon, self._sections)


class TGeoTessellated(TGeoShape):
    """``TGeoTessellated(name, nfacets)`` or ``(name, vertices)``: a solid of flat facets."""

    def __init__(self, name: Any = "", given: Any = 0) -> None:
        super().__init__(str(name))
        self._vertices: list[tuple[float, float, float]] = []
        if not isinstance(given, (int, float)):
            self._vertices = [_point(vertex) for vertex in given]
        self._facets: list[tuple[int, ...]] = []

    def AddFacet(self, *corners: Any) -> bool:
        """``AddFacet`` by three or four vertex indices, or by three or four points."""
        if corners and not isinstance(corners[0], (int, np.integer)):
            start = len(self._vertices)
            self._vertices += [_point(point) for point in corners]
            corners = tuple(range(start, len(self._vertices)))
        self._facets.append(tuple(int(i) for i in corners))
        return True

    def CloseShape(self, check: bool = False, fixFlipped: bool = True,
                   verbose: bool = True) -> None:  # fmt: skip
        """``CloseShape``: the box is found from the facets whenever it is asked for."""

    def GetNvertices(self) -> int:
        return len(self._vertices)

    def GetNfacets(self) -> int:
        return len(self._facets)

    def ResizeCenter(self, maxsize: float) -> None:
        """``ResizeCenter``: centred on the origin, the longest side of its box ``2 maxsize``."""
        half, origin = self._box()
        scale = float(maxsize) / float(max(half))
        points = (np.asarray(self._vertices) - origin) * scale
        self._vertices = [tuple(point) for point in points]

    def Print(self, option: str = "") -> None:
        print(f"=== Tessellated shape {self.GetName()} having {self.GetNvertices()} vertices "
              f"and {self.GetNfacets()} facets")  # fmt: skip

    def _mesh(self, steps: int) -> Mesh:
        return build.tessellated(self._vertices, self._facets)

    @staticmethod
    def ImportFromObjFormat(path: Any, check: bool = False, verbose: bool = False) -> Any:
        """A tessellated solid from a Wavefront ``.obj`` file, printed - ``None`` if refused."""
        try:
            vertices, faces = read_obj(str(path))
        except ObjError as refused:
            Error("TGeoTessellated::ImportFromObjFormat", str(refused))
            return None
        if verbose:
            print(f"Read {len(vertices)} vertices and {len(faces)} facets from {path}")
        name = str(path).rsplit(".", 1)[0]
        made = TGeoTessellated(name, vertices)
        for face in faces:
            made.AddFacet(*face)
        made.Print()
        return made


#: The least and the greatest corner of a box.
Corners = tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]
#: The eight corners of a box, in halves of its sides.
CORNERS = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], dtype=float)


def _turned_box(shape: Any, matrix: Any) -> Corners:
    half, origin = shape._box()
    points = matrix._xrd.to_master(origin + CORNERS * half)
    return points.min(axis=0), points.max(axis=0)


class TGeoBoolNode:
    """Two shapes, each where a matrix puts it, and what is made of them."""

    #: ``EGeoBoolType``.
    kGeoUnion, kGeoIntersection, kGeoSubtraction = range(3)
    OPERATOR: ClassVar[int]
    #: The sign of it in an expression.
    SIGN: ClassVar[str]

    def __init__(self, left: Any, right: Any, lmat: Any = None, rmat: Any = None) -> None:
        self._left, self._right = left, right
        self._lmat, self._rmat = lmat or gGeoIdentity, rmat or gGeoIdentity

    def GetBooleanOperator(self) -> int:
        return self.OPERATOR

    def GetLeftShape(self) -> Any:
        return self._left

    def GetRightShape(self) -> Any:
        return self._right

    def GetLeftMatrix(self) -> Any:
        return self._lmat

    def GetRightMatrix(self) -> Any:
        return self._rmat

    def boxes(self) -> tuple[Corners, Corners]:
        """The least and greatest corner of each shape's own box, once it is turned: ROOT's way
        of it, which is no tighter than the box was to begin with."""
        left = _turned_box(self._left, self._lmat)
        return left, _turned_box(self._right, self._rmat)

    def joined(self) -> Corners:
        """The box of what is made of the two."""
        raise NotImplementedError


class TGeoUnion(TGeoBoolNode):
    """All that is in either."""

    OPERATOR, SIGN = TGeoBoolNode.kGeoUnion, "+"

    def joined(self) -> Corners:
        (low, high), (below, above) = self.boxes()
        return np.minimum(low, below), np.maximum(high, above)


class TGeoIntersection(TGeoBoolNode):
    """All that is in both."""

    OPERATOR, SIGN = TGeoBoolNode.kGeoIntersection, "*"

    def joined(self) -> Corners:
        """Where the two overlap, and nothing at all where they do not."""
        (low, high), (below, above) = self.boxes()
        low, high = np.maximum(low, below), np.minimum(high, above)
        return (low, high) if bool((low < high).all()) else (np.zeros(3), np.zeros(3))


class TGeoSubtraction(TGeoBoolNode):
    """All of the first that is not in the second."""

    OPERATOR, SIGN = TGeoBoolNode.kGeoSubtraction, "-"

    def joined(self) -> Corners:
        return self.boxes()[0]


#: The node each sign of an expression makes.
SIGNS = {kind.SIGN: kind for kind in (TGeoUnion, TGeoIntersection, TGeoSubtraction)}


class TGeoCompositeShape(TGeoShape):
    """``TGeoCompositeShape([name,] expression)``, of shapes joined by ``+``, ``-`` and ``*``,
    or ``(name, node)`` of a ``TGeoBoolNode``."""

    def __init__(self, *args: Any) -> None:
        name, given = (args[0], args[1]) if len(args) > 1 else ("", args[0] if args else "")
        super().__init__(str(name))
        self._node = given if isinstance(given, TGeoBoolNode) else None
        self._expression = "" if self._node is not None else str(given)
        self._tree = parse(self._expression) if self._expression else None

    def GetBoolNode(self) -> Any:
        """The node it was made of, or the one its expression says."""
        if self._node is None and self._tree is not None and len(self._tree) == 3:
            self._node = self._joined(self._tree)
        return self._node

    def _joined(self, tree: Any) -> TGeoBoolNode:
        (left, lmat), (right, rmat) = self._said(tree[1]), self._said(tree[2])
        return SIGNS[tree[0]](left, right, lmat, rmat)

    def _box(self) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        node = self.GetBoolNode()
        if node is None:
            return super()._box()
        low, high = node.joined()
        return 0.5 * (high - low), 0.5 * (high + low)

    def _said(self, tree: Any) -> tuple[Any, Any]:
        """A part of the expression: its shape, and the matrix it is placed by."""
        from .manager import current_manager

        if len(tree) == 2:
            shape = current_manager().GetShape(tree[0])
            if shape is None:
                raise ValueError(f"the composite shape {self.GetName()!r} names a shape "
                                 f"{tree[0]!r} that the geometry does not have")  # fmt: skip
            return shape, REGISTERED.get(tree[1]) if tree[1] else None
        return _Part(self._joined(tree)), None

    def IsComposite(self) -> bool:
        return True

    def GetExpression(self) -> str:
        return self._expression

    def _mesh(self, steps: int) -> Mesh:
        node = self.GetBoolNode()
        if node is not None:
            parts = [(node.GetLeftShape(), node.GetLeftMatrix()),
                     (node.GetRightShape(), node.GetRightMatrix())]  # fmt: skip
        else:
            parts = [self._said(self._tree)] if self._tree else []
        return merged([shape._mesh(steps).transformed((matrix or gGeoIdentity)._xrd)
                       for shape, matrix in parts])  # fmt: skip


class _Part(TGeoCompositeShape):
    """What a bracket of an expression joins, which is no shape of the geometry's own."""

    def __init__(self, node: TGeoBoolNode) -> None:
        TNamed.__init__(self, "", "")
        self._node, self._expression, self._tree = node, "", None
