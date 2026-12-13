"""``REveGeoPolyShape``: a solid that is nothing but its faces, cut in triangles to be drawn.

Any solid can be made one, and one cut out of others - a ``TGeoCompositeShape`` - must be, for
its surface is only known once the cutting has been done.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, ClassVar

import numpy as np

from ...cppstd.contraction import fmuladd
from ...eve.algebra import Vector
from ...eve.buffers import GL_TRIANGLES
from ...eve.csg import Solid, combined, solid
from ...eve.meshes import Mesh, from_faces
from ...eve.tess import triangulate
from ...geom import IDENTITY, Matrix
from ..core.objects import TNamed
from ..geom.shapes import TGeoBBox
from .base import Rooted
from .buffers3d import SEGMENTS, mesh_of

__all__ = ["REveGeoPolyShape", "solid_mesh"]


def solid_mesh(shape: Any, parts: int) -> Mesh:
    """The buffer of any solid: ROOT's own, that of one cut out of others, or a poly shape's."""
    if isinstance(shape, REveGeoPolyShape):
        return shape.as_mesh()
    if not hasattr(shape, "GetBoolNode"):
        return mesh_of(shape, parts)
    made = _cut_out(shape, parts)
    return from_faces(made.points, [face.corners for face in made.faces])


def _cut_out(shape: Any, parts: int, placed: Matrix = IDENTITY) -> Solid:
    """What two solids leave where one is added to the other, taken from it, or both are; any
    other solid as it is. A solid is put in its place once, however deep it is."""
    if not hasattr(shape, "GetBoolNode"):
        mesh = solid_mesh(shape, parts)
        return solid([_put(point, placed) for point in mesh.points], mesh.rings())
    node = shape.GetBoolNode()
    left, right = (
        _cut_out(side, parts, placed @ matrix._xrd if matrix is not None else placed)
        for side, matrix in ((node.GetLeftShape(), node.GetLeftMatrix()),
                             (node.GetRightShape(), node.GetRightMatrix())))  # fmt: skip
    return combined(left, right, node.ClassName()[4:].lower())


def _put(point: Vector, placed: Matrix) -> Vector:
    """A point taken through a placement, to the last bit as ROOT's own code has it."""
    x, y, z = point
    rows = zip(placed.rotation.tolist(), placed.translation.tolist(), strict=True)
    turned = (fmuladd(z, c, fmuladd(y, b, fmuladd(x, a, moved))) for (a, b, c), moved in rows)
    first, second, third = turned
    return first, second, third


class REveGeoPolyShape(Rooted, TGeoBBox):
    """``REveGeoPolyShape``: the corners, and the faces as indices into them."""

    fgAutoEnforceTriangles: ClassVar[bool] = True
    fgAutoCalculateNormals: ClassVar[bool] = False

    def __init__(self) -> None:
        TNamed.__init__(self, "", "")
        self._values, self._extra = [0.0, 0.0, 0.0], []
        self.fVertices: list[float] = []
        self.fNormals: list[float] = []
        self.rings: list[list[int]] = []
        self._middle = np.zeros(3)

    def ClassName(self) -> str:
        return "ROOT::Experimental::REveGeoPolyShape"

    def take(self, points: Iterable[Vector], rings: list[list[int]]) -> None:
        """Be the solid of those corners and faces, in triangles where that is asked for."""
        self.fVertices = [x for point in points for x in point]
        self.rings = rings
        if self.fgAutoEnforceTriangles:
            self.EnforceTriangles()
        if self.fgAutoCalculateNormals:
            self.CalculateNormals()

    def keep(self, members: Any) -> None:
        """Be the solid a file's record describes, as it was written."""
        box = members["TGeoBBox"]
        self.SetName(box["TGeoShape"]["TNamed"]["fName"])
        self._values = [float(box[name]) for name in ("fDX", "fDY", "fDZ")]
        self._middle = np.array(box["fOrigin"], dtype=float)
        self.fVertices = [float(x) for x in members["fVertices"]]
        self.fNormals = [float(x) for x in members["fNormals"]]
        words = iter(int(x) for x in members["fPolyDesc"])
        self.rings = [[next(words) for _ in range(count)] for count in words]

    def as_mesh(self) -> Mesh:
        """The buffer ``MakeBuffer3D`` makes of it: its edges in the order of their corners, and
        each face's in the order of its own, where another solid's are in the opposite one: one
        made of it is inside out."""
        made = from_faces(self.corners(), self.rings)
        pairs = [(min(edge), max(edge)) for edge in made.edges]
        order = sorted(range(len(pairs)), key=pairs.__getitem__)
        number = {before: now for now, before in enumerate(order)}
        faces = [[number[edge] for edge in reversed(face)] for face in made.faces]
        return Mesh(made.points, [pairs[i] for i in order], faces)

    def corners(self) -> list[tuple[float, float, float]]:
        at = iter(self.fVertices)
        return list(zip(at, at, at, strict=True))

    def _box(self) -> tuple[Any, Any]:
        return np.array(self._values), self._middle

    def _mesh(self, steps: int) -> Any:
        from ...geom.mesh import Mesh as Surface

        del steps
        return Surface(self.corners(), self.rings)

    def BuildFromShape(self, shape: Any, parts: int = 60) -> None:
        """``BuildFromShape``: be another solid, its circles cut in ``parts`` - and as large as it
        is, round as it was."""
        half, self._middle = (np.array(end, dtype=float) for end in shape._box())
        self._values = [float(x) for x in half]
        made = _cut_out(shape, parts if parts > 2 else SEGMENTS)
        self.take(made.points, [face.corners for face in made.faces])

    BuildFromComposite = BuildFromShape

    def EnforceTriangles(self) -> None:
        """``EnforceTriangles``: cut every face in triangles; ROOT says of each face that
        crosses itself that it could not, and draws the solid without it."""
        triangles, refused = triangulate(self.corners(), self.rings)
        for _ in range(refused):
            print("Catch exception gluTessEndPolygon!")
        self.rings = [list(t) for t in triangles]

    def CalculateNormals(self) -> None:
        """``CalculateNormals``: one normal for each face, of length one."""
        corners = np.reshape(self.fVertices, (-1, 3))
        self.fNormals = []
        for ring in self.rings:
            a, b, c = (corners[i] for i in ring[:3])
            normal = np.cross(b - a, c - a)
            self.fNormals += [float(x) for x in normal / (np.linalg.norm(normal) or 1.0)]

    def GetNumFaces(self) -> int:
        return len(self.rings)

    def GetVertices(self) -> list[float]:
        return self.fVertices

    def GetPolyDesc(self) -> list[int]:
        return [x for ring in self.rings for x in (len(ring), *ring)]

    def FillRenderData(self, buffers: Any) -> None:
        """``FillRenderData``: the corners, and the triangles after how many there are: of a face
        that was not cut in triangles, its first three corners, as ROOT has it."""
        buffers.PushV(self.fVertices)
        buffers.PushN(self.fNormals)
        buffers.PushI(GL_TRIANGLES, len(self.rings))
        for ring in self.rings:
            buffers.PushI(ring[:3])

    @staticmethod
    def SetAutoEnforceTriangles(on: Any) -> None:
        REveGeoPolyShape.fgAutoEnforceTriangles = bool(on)

    @staticmethod
    def GetAutoEnforceTriangles() -> bool:
        return REveGeoPolyShape.fgAutoEnforceTriangles

    @staticmethod
    def SetAutoCalculateNormals(on: Any) -> None:
        REveGeoPolyShape.fgAutoCalculateNormals = bool(on)

    @staticmethod
    def GetAutoCalculateNormals() -> bool:
        return REveGeoPolyShape.fgAutoCalculateNormals

    def Draw(self, option: Any = "") -> None:
        """``Draw``: in a canvas, as any solid is drawn."""
        TGeoBBox.Draw(self, option)
