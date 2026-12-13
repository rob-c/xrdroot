"""``REveGeoShape``: a geometry's solid in the display, and the outline it has on a plane."""

from __future__ import annotations

from typing import Any

from ...eve.buffers import GL_LINE_LOOP, GL_TRIANGLES
from ...eve.meshes import Mesh
from ...eve.polygons import Flat, flatten
from ...eve.tess import triangulate
from ..core.files import TFile
from ..core.troot import gROOT
from ..graphics.colors import TColor
from .buffers3d import SEGMENTS
from .element import REveElement
from .extracts import REveGeoShapeExtract
from .polyshape import REveGeoPolyShape, solid_mesh
from .projected import REveProjectable, REveProjected
from .solids import REveShape

__all__ = ["REveGeoShape", "REvePolygonSetProjected"]


class REveGeoShape(REveProjectable, REveShape):
    """``REveGeoShape``: a solid, filled and framed; its circles are cut in ``GetNSegments()``."""

    def __init__(self, name: Any = "REveGeoShape", title: Any = "") -> None:
        super().__init__(name, title)
        self.fNSegments = 0
        self.fShape: Any = None
        self.fCompositeShape: Any = None
        self.InitMainTrans()

    def GetNSegments(self) -> int:
        return self.fNSegments

    def SetNSegments(self, parts: Any) -> None:
        """``SetNSegments``: how finely circles are cut from now on: a solid cut out of others
        has been cut already, when it was given."""
        self.fNSegments = int(parts)

    def GetShape(self) -> Any:
        return self.fShape

    def SetShape(self, shape: Any) -> None:
        """``SetShape``: the solid; one cut out of others is worked out here and now, and what
        ``GetShape`` gives is the surface that is left."""
        if self.fCompositeShape is not None:
            self.fShape, self.fCompositeShape = self.fCompositeShape, None
        _counted(self.fShape, -1)
        _counted(shape, +1)
        if hasattr(shape, "GetBoolNode"):
            self.fCompositeShape = shape
            shape = REveGeoPolyShape()
            shape.BuildFromComposite(self.fCompositeShape, self._parts())
        self.fShape = shape
        self.StampObjProps()

    def _parts(self) -> int:
        return self.fNSegments if self.fNSegments > 2 else SEGMENTS

    def placed_mesh(self) -> Mesh:
        """The solid's buffer, taken through the element's placement."""
        return solid_mesh(self.fShape, self._parts()).placed(self.RefMainTrans().matrix)

    def BuildRenderData(self) -> None:
        if self.fShape is None:
            return
        surface = self.fShape
        if self.fCompositeShape is None:
            surface = REveGeoPolyShape()
            surface.BuildFromShape(self.fShape, self._parts())
        buffers = self._drawn_by("makeEveGeoShape")
        buffers.place(self.RefMainTrans().Array())
        surface.FillRenderData(buffers)

    def ProjectedClass(self, projection: Any) -> type | None:
        return REvePolygonSetProjected

    def extracted(self) -> REveGeoShapeExtract:
        """The element and those below it, as a file keeps them."""
        made = REveGeoShapeExtract(self.GetName(), self.GetTitle())
        made.SetTrans(self.RefMainTrans().Array())
        made.SetRGBA([*_parts_of(self.GetMainColor()), 1.0 - self.GetMainTransparency() / 100.0])
        made.SetRGBALine([*_parts_of(self.GetLineColor()), 1.0])
        made.SetRnrSelf(self.GetRnrSelf())
        made.SetRnrElements(self.GetRnrChildren())
        made.SetRnrFrame(self.GetDrawFrame())
        made.SetMiniFrame(self.GetMiniFrame())
        made.SetShape(self.fShape)
        for child in self.RefChildren():
            made.AddElement(child.extracted())
        return made

    def WriteExtract(self, name: Any) -> None:
        """``WriteExtract``: the element and those below it into the current directory."""
        self.extracted().Write(str(name))

    def SaveExtract(self, file: Any, name: Any) -> None:
        """``SaveExtract``: the same into a file of their own, made anew."""
        target = TFile(str(file), "RECREATE")
        target.WriteTObject(self.extracted(), str(name))
        target.Close()

    @classmethod
    def ImportShapeExtract(cls, extract: Any, parent: Any = None) -> REveGeoShape:
        """``ImportShapeExtract``: the elements an extract describes, below ``parent`` if any."""
        made = REveGeoShape(extract.GetName(), extract.GetTitle())
        made.RefMainTrans().SetFromArray(extract.GetTrans())
        red, green, blue, alpha = extract.GetRGBA()
        made.SetMainColorRGB(red, green, blue)
        made.SetMainAlpha(alpha)
        made.SetLineColor(TColor.GetColor(*extract.GetRGBALine()[:3]))
        made.SetRnrSelf(extract.GetRnrSelf())
        made.SetRnrChildren(extract.GetRnrElements())
        made.SetDrawFrame(extract.GetRnrFrame())
        made.SetMiniFrame(extract.GetMiniFrame())
        made.SetShape(extract.GetShape())
        if parent is not None:
            parent.AddElement(made)
        for one in extract.GetElements() or ():
            cls.ImportShapeExtract(one, made)
        made.StampObjProps()
        return made


def _counted(shape: Any, by: int) -> None:
    """Count an element more or fewer that shows a solid, where ROOT keeps the count: in the
    solid's own number, which a file has too."""
    if shape is not None:
        shape.SetUniqueID(shape.GetUniqueID() + by)


def _parts_of(color: int) -> list[float]:
    """A colour's red, green and blue, or ROOT's red where there is no such colour."""
    found = gROOT.GetColor(color)
    return [found.GetRed(), found.GetGreen(), found.GetBlue()] if found else [1.0, 0.0, 0.0]


class REvePolygonSetProjected(REveProjected, REveShape):
    """``REvePolygonSetProjected``: the polygons a solid is on a plane."""

    def __init__(self, name: Any = "REvePolygonSetProjected", title: Any = "") -> None:
        REveShape.__init__(self, name, title)
        self.flat = Flat()

    def SetProjection(self, manager: Any, model: Any) -> None:
        super().SetProjection(manager, model)
        self.CopyVizParams(model)

    def UpdateProjection(self) -> None:
        projection = self.fManager.GetProjection()
        self.flat = flatten(self.fProjectable.placed_mesh(), projection.engine, self.fDepth,
                            projection.mode)  # fmt: skip

    def BuildRenderData(self) -> None:
        triangles, _ = triangulate(self.flat.points, self.flat.polygons)
        buffers = self._drawn_by("makePolygonSetProjected")
        for point in self.flat.points:
            buffers.add_vertices(point)
        buffers.add_indices((GL_TRIANGLES, len(triangles)))
        for triangle in triangles:
            buffers.add_indices(triangle)
        for ring in self.flat.polygons:
            buffers.add_indices((GL_LINE_LOOP, len(ring), *ring))

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = REveElement.WriteCoreJson(self, core, offset)
        core["fNPnts"] = len(self.flat.points)
        return size
