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
from ...geom.boxes import boxed, sector
from ...geom.composite import parse
from ...geom.mesh import Mesh, merged
from ...geom.navigate import BIG
from ...geom.wavefront import ObjError, read_obj
from ..core.messages import Error
from ..core.objects import TObject
from .matrices import REGISTERED, gGeoIdentity
from .shapes import Box, TGeoShape, _belief, _place
from .vertex import Vertex_t

__all__ = [
    "TGeoBoolNode", "TGeoUnion", "TGeoIntersection", "TGeoSubtraction",
    "TGeoPcon", "TGeoPgon", "TGeoXtru", "TGeoTessellated", "TGeoCompositeShape",
]  # fmt: skip


def _point(given: Any) -> tuple[float, float, float]:
    """A vertex - three numbers, or a ``Vertex_t`` - as three floats."""
    return float(given[0]), float(given[1]), float(given[2])


def _facet_triangles(vertices: list[tuple[float, float, float]],
                     facets: list[tuple[int, ...]]) -> np.ndarray[Any, Any]:  # fmt: skip
    """A tessellated solid's facets as a fan of non-degenerate triangles."""
    points = np.asarray(vertices, dtype=float)
    corners = []
    for facet in facets:
        for at in range(1, len(facet) - 1):
            corners.append(points[[facet[0], facet[at], facet[at + 1]]])
    if not corners:
        return np.empty((0, 3, 3))
    every = np.asarray(corners, dtype=float)
    areas = np.linalg.norm(np.cross(every[:, 1] - every[:, 0],
                                    every[:, 2] - every[:, 0]), axis=1)  # fmt: skip
    return every[areas > 1e-15]


def _segment_d2(point: np.ndarray[Any, Any], start: np.ndarray[Any, Any],
                end: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:  # fmt: skip
    """How far each segment's nearest point is from ``point``, squared."""
    along = end - start
    length = np.einsum("ij,ij->i", along, along)
    at = np.clip(np.einsum("ij,ij->i", along, point - start)
                 / np.where(length == 0.0, 1.0, length), 0.0, 1.0)  # fmt: skip
    nearest = start + at[:, None] * along
    apart = point - nearest
    return np.einsum("ij,ij->i", apart, apart)


def _triangle_d2(point: np.ndarray[Any, Any], tris: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """How far each triangle's nearest point is from ``point``, squared."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    ab, ac = b - a, c - a
    normal = np.cross(ab, ac)
    denom = np.einsum("ij,ij->i", normal, normal)
    offset = point - a
    height = np.einsum("ij,ij->i", offset, normal) / denom
    flat = point - height[:, None] * normal
    rel = flat - a
    d00 = np.einsum("ij,ij->i", ab, ab)
    d01 = np.einsum("ij,ij->i", ab, ac)
    d11 = np.einsum("ij,ij->i", ac, ac)
    d20 = np.einsum("ij,ij->i", rel, ab)
    d21 = np.einsum("ij,ij->i", rel, ac)
    v = (d11 * d20 - d01 * d21) / denom
    w = (d00 * d21 - d01 * d20) / denom
    within = (v >= 0.0) & (w >= 0.0) & (v + w <= 1.0)
    sides = [_segment_d2(point, start, end) for start, end in ((a, b), (b, c), (c, a))]
    outside = np.minimum(np.minimum(sides[0], sides[1]), sides[2])
    return np.where(within, height * height * denom, outside)


def _ray_hits(point: np.ndarray[Any, Any], direction: np.ndarray[Any, Any],
              tris: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:  # fmt: skip
    """The distances along ``direction`` at which a ray meets each triangle."""
    if not len(tris):
        return np.empty(0)
    first = tris[:, 1] - tris[:, 0]
    second = tris[:, 2] - tris[:, 0]
    across = np.cross(np.broadcast_to(direction, first.shape), second)
    det = np.einsum("ij,ij->i", first, across)
    valid = np.abs(det) > 1e-18
    inv = 1.0 / np.where(valid, det, 1.0)
    offset = point - tris[:, 0]
    u = inv * np.einsum("ij,ij->i", offset, across)
    q = np.cross(offset, first)
    v = inv * np.einsum("ij,j->i", q, direction)
    t = inv * np.einsum("ij,ij->i", second, q)
    hit = valid & (u >= -1e-12) & (v >= -1e-12) & (u + v <= 1.0 + 1e-12)
    return t[hit]


def _closest_normal(point: np.ndarray[Any, Any],
                    tris: np.ndarray[Any, Any]) -> np.ndarray[Any, Any] | None:  # fmt: skip
    """The outward normal of the facet nearest ``point``, or ``None`` with no facets."""
    if not len(tris):
        return None
    nearest = tris[int(np.argmin(_triangle_d2(point, tris)))]
    normal = np.cross(nearest[1] - nearest[0], nearest[2] - nearest[0])
    return normal / float(np.linalg.norm(normal))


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

    def _outermost(self) -> float:
        return max(rmax for _, _, rmax in self._sections)

    def _box(self) -> Box:
        z, rmin, _ = zip(*self._sections, strict=True)
        start, turn = self._values[:2]
        return boxed(sector(min(rmin), self._outermost(), start, turn), min(z), max(z))


class TGeoPgon(TGeoPcon):
    """``TGeoPgon(phi, dphi, nedges, nz)``: a polycone of ``nedges`` flat sides."""

    PARAMETERS = ("Phi1", "Dphi", "Nedges", "Nz")

    def _mesh(self, steps: int) -> Mesh:
        return build.pgon(self._values[0], self._values[1], int(self._values[2]), self._sections)

    def _outermost(self) -> float:
        """The circle about the sides, which are ``rmax`` away where they are nearest."""
        _, turn, sides = self._values[:3]
        return super()._outermost() / math.cos(math.radians(0.5 * turn / sides))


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

    #: The vertex type ``AddFacet`` takes, which ROOT also names at its own scope.
    Vertex_t = Vertex_t

    def __init__(self, name: Any = "", given: Any = 0) -> None:
        super().__init__(str(name))
        self._vertices: list[tuple[float, float, float]] = []
        if not isinstance(given, (int, float)):
            self._vertices = [_point(vertex) for vertex in given]
        self._facets: list[tuple[int, ...]] = []
        self._closed_body = False
        self._defined = False

    def AddFacet(self, *corners: Any) -> bool:
        """``AddFacet`` by three or four vertex indices, or by three or four points."""
        if corners and not isinstance(corners[0], (int, np.integer)):
            corners = tuple(self._vertex(_point(point)) for point in corners)
        self._facets.append(tuple(int(i) for i in corners))
        return True

    def _vertex(self, point: tuple[float, float, float]) -> int:
        """Which vertex a point is: the one already there, or one more."""
        if point not in self._vertices:
            self._vertices.append(point)
        return self._vertices.index(point)

    def CloseShape(self, check: bool = True, fixFlipped: bool = True,
                   verbose: bool = True) -> None:  # fmt: skip
        """``CloseShape``: whether the facets shut something in is found out, if ``check`` says
        so; the box is found from them whenever it is asked for."""
        self._defined = True
        if check:
            self._closed_body = not self._open_edges()

    def IsDefined(self) -> bool:
        """``IsDefined``: whether ``CloseShape`` has finished describing the solid."""
        return self._defined

    def _open_edges(self) -> set[tuple[int, int]]:
        """The edges gone along one way by a facet, and back by none."""
        edges = {(one, other) for facet in self._facets
                 for one, other in zip(facet, (*facet[1:], facet[0]), strict=True)}  # fmt: skip
        return {(one, other) for one, other in edges if (other, one) not in edges}

    def IsClosedBody(self) -> bool:
        return self._closed_body

    def GetNvertices(self) -> int:
        return len(self._vertices)

    def GetNfacets(self) -> int:
        return len(self._facets)

    def Capacity(self) -> float:
        """``Capacity``: the solid's signed volume, from its facets' triangle fan."""
        tris = _facet_triangles(self._vertices, self._facets)
        a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)

    def DistFromInside(self, point: Any, direction: Any, iact: int = 1,
                       step: float = BIG, safe: Any = None) -> float:  # fmt: skip
        """``DistFromInside``: how far along ``direction`` the surface is, from within."""
        del iact, step, safe
        hits = _ray_hits(np.asarray(point, dtype=float)[:3],
                         np.asarray(direction, dtype=float)[:3],
                         _facet_triangles(self._vertices, self._facets))  # fmt: skip
        ahead = hits[hits > 1e-12]
        return float(ahead.min()) if len(ahead) else BIG

    def DistFromOutside(self, point: Any, direction: Any, iact: int = 1,
                        stepmax: float = BIG, safe: Any = None) -> float:  # fmt: skip
        """``DistFromOutside``: how far along ``direction`` the surface is, from outside."""
        del iact, stepmax, safe
        hits = _ray_hits(np.asarray(point, dtype=float)[:3],
                         np.asarray(direction, dtype=float)[:3],
                         _facet_triangles(self._vertices, self._facets))  # fmt: skip
        near = hits[hits >= -1e-9]
        return max(0.0, float(near.min())) if len(near) else BIG

    def ComputeNormal(self, point: Any, direction: Any, norm: Any) -> None:
        """``ComputeNormal``: the nearest facet's outward normal, turned toward ``direction``."""
        normal = _closest_normal(np.asarray(point, dtype=float)[:3],
                                 _facet_triangles(self._vertices, self._facets))  # fmt: skip
        if normal is None:
            normal = np.array([1.0, 0.0, 0.0])
        elif float(np.dot(normal, np.asarray(direction, dtype=float)[:3])) < 0.0:
            normal = -normal
        norm[:3] = normal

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


class TGeoBoolNode(TObject):
    """Two shapes, each where a matrix puts it, and what is made of them."""

    #: ``EGeoBoolType``.
    kGeoUnion, kGeoIntersection, kGeoSubtraction = range(3)
    OPERATOR: ClassVar[int]
    #: The sign of it in an expression.
    SIGN: ClassVar[str]

    def __init__(self, left: Any, right: Any, lmat: Any = None, rmat: Any = None) -> None:
        super().__init__()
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

    #: Whether the join of two answers holds - what the operator means as a set.
    def holds(self, left: bool, right: bool) -> bool:
        """Whether a point in the parts' own terms is in what the two make together."""
        raise NotImplementedError

    def safety(self, sides: list[tuple[bool, float]], inside: bool) -> float:
        """How near the surface of what the two make together a point is, given each part's own
        say: whether that part holds the point, and how far its own surface is from it.

        ROOT asks each part this way and combines the answers, because no one part knows what the
        join looks like: it is asked for the distance to a surface that may be no edge at all."""
        raise NotImplementedError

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

    def holds(self, left: bool, right: bool) -> bool:
        return left or right

    def safety(self, sides: list[tuple[bool, float]], inside: bool) -> float:
        (in_first, first), (in_second, second) = sides
        if (in_first or in_second) != inside:
            return 0.0
        if in_first and in_second:
            return min(first, second)
        if in_first:
            return first
        if in_second:
            return second
        return min(first, second)

    def joined(self) -> Corners:
        (low, high), (below, above) = self.boxes()
        return np.minimum(low, below), np.maximum(high, above)


class TGeoIntersection(TGeoBoolNode):
    """All that is in both."""

    OPERATOR, SIGN = TGeoBoolNode.kGeoIntersection, "*"

    def holds(self, left: bool, right: bool) -> bool:
        return left and right

    def safety(self, sides: list[tuple[bool, float]], inside: bool) -> float:
        (in_first, first), (in_second, second) = sides
        if (in_first and in_second) != inside:
            return 0.0
        if in_first and in_second:
            return min(first, second)
        if in_first:
            return second
        if in_second:
            return first
        return max(first, second)

    def joined(self) -> Corners:
        """Where the two overlap, and nothing at all where they do not."""
        (low, high), (below, above) = self.boxes()
        low, high = np.maximum(low, below), np.minimum(high, above)
        return (low, high) if bool((low < high).all()) else (np.zeros(3), np.zeros(3))


class TGeoSubtraction(TGeoBoolNode):
    """All of the first that is not in the second."""

    OPERATOR, SIGN = TGeoBoolNode.kGeoSubtraction, "-"

    def holds(self, left: bool, right: bool) -> bool:
        return left and not right

    def safety(self, sides: list[tuple[bool, float]], inside: bool) -> float:
        (in_first, first), (in_second, second) = sides
        if (in_first and not in_second) != inside:
            return 0.0
        if in_first and in_second:
            return second
        if in_first:
            return min(first, second)
        if in_second:
            return max(first, second)
        return first

    def joined(self) -> Corners:
        return self.boxes()[0]


#: The node each sign of an expression makes.
SIGNS = {kind.SIGN: kind for kind in (TGeoUnion, TGeoIntersection, TGeoSubtraction)}


def _local(matrix: Any, point: list[float]) -> list[float]:
    """A point of the composite's own frame, in the frame a part is placed in."""
    return list((matrix or gGeoIdentity)._xrd.inverse().to_master([point])[0])


def _into(shape: Any, matrix: Any, point: list[float]) -> bool:
    """Whether a point of the composite's own frame is within one of its parts, which stands
    where the part's matrix puts it."""
    return bool(shape.Contains(_local(matrix, point)))


class TGeoCompositeShape(TGeoShape):
    """``TGeoCompositeShape([name,] expression)``, of shapes joined by ``+``, ``-`` and ``*``,
    or ``(name, node)`` of a ``TGeoBoolNode``."""

    def __init__(self, *args: Any) -> None:
        name, given = (args[0], args[1]) if len(args) > 1 else ("", args[0] if args else "")
        super().__init__(str(name))
        self._node: Any = None
        self._tree: Any = None
        if isinstance(given, TGeoBoolNode):
            self._node = given
        elif str(given):
            self._made_by(str(given))

    def _made_by(self, expression: str) -> None:
        """What an expression says it is, with a shape of its own for each part of it that is
        itself of two."""
        self.SetTitle(expression)
        self._tree = parse(expression)
        if self._tree.matrix:
            self.Warning("MakeNode", "no geometrical transformation allowed at this level")
        if len(self._tree) == 3:
            self._node = self._joined(self._tree)

    def GetBoolNode(self) -> Any:
        """The node it was made of, or the one its expression says."""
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

        matrix = REGISTERED.get(tree.matrix) if tree.matrix else None
        if len(tree) == 2:
            shape = current_manager().GetShape(tree[0])
            if shape is None:
                raise ValueError(f"the composite shape {self.GetName()!r} names a shape "
                                 f"{tree[0]!r} that the geometry does not have")  # fmt: skip
            return shape, matrix
        return TGeoCompositeShape(tree.text), matrix

    def IsComposite(self) -> bool:
        return True

    def GetExpression(self) -> str:
        """``GetExpression``: what it was made by, which is its title."""
        return str(self.GetTitle())

    def _mesh(self, steps: int) -> Mesh:
        return merged([shape._mesh(steps).transformed((matrix or gGeoIdentity)._xrd)
                       for shape, matrix in self._parts()])  # fmt: skip

    def _parts(self) -> list[tuple[Any, Any]]:
        """Its shapes, each with the matrix that places it."""
        node = self.GetBoolNode()
        if node is not None:
            return [(node.GetLeftShape(), node.GetLeftMatrix()),
                    (node.GetRightShape(), node.GetRightMatrix())]  # fmt: skip
        return [self._said(self._tree)] if self._tree else []  # a shape alone

    def Contains(self, *args: Any) -> bool:
        """``Contains``: what the expression says of a point - in either part for a union, in
        both for an intersection, in the first and not the second for a subtraction. Asking the
        parts one at a time is the only right way to it: a union draws the walls of both parts
        through its own middle, so a point in both lies inside a doubled surface."""
        point = _place(args)
        node = self.GetBoolNode()
        if node is None:
            return super().Contains(*args)
        sides = [_into(shape, matrix, point) for shape, matrix in self._parts()]
        return bool(node.holds(*sides)) if len(sides) == 2 else bool(sides[0])

    def Safety(self, *args: Any) -> float:
        """``Safety``: how near the surface of what the parts make together a point is.

        Each part is asked whether it holds the point and how far its own surface is, and the
        expression combines the two answers - a part's surface may lie inside a union or outside
        a subtraction, where it is no edge of the solid at all. ROOT answers 0 rather than guess
        when the point is on the side the caller did not name."""
        point, inside = _belief(args)
        node = self.GetBoolNode()
        if node is None:
            return super().Safety(*args)
        sides = [(bool(shape.Contains(local)), float(shape.Safety(local, shape.Contains(local))))
                 for shape, matrix in self._parts()
                 for local in [_local(matrix, point)]]  # fmt: skip
        return node.safety(sides, inside) if len(sides) == 2 else sides[0][1]
