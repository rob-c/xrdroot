"""ROOT's geometry package: ``TGeoManager``, the ``TGeo`` solids, volumes and matrices.

    >>> import xrdroot.pyroot as ROOT
    >>> geom = ROOT.TGeoManager("world", "a box in a box")           # doctest: +SKIP
    >>> vacuum = ROOT.TGeoMedium("Vacuum", 1, ROOT.TGeoMaterial("Vacuum", 0, 0, 0))
    >>> top = geom.MakeBox("TOP", vacuum, 100, 100, 100)             # doctest: +SKIP
    >>> geom.SetTopVolume(top); geom.CloseGeometry(); top.Draw()     # doctest: +SKIP

A geometry is built here as ROOT builds it, with ROOT's names and
arguments, and drawn in a pad as ROOT draws one there in batch - a
wireframe in the pad's perspective - or handed to plotly or pyvista as a
scene (:mod:`xrdroot.geom.backends`). Where a point is and where a ray goes, in
boxes and assemblies, are ``TGeoNavigator``'s to say, with nodes moved one at a
time (``TGeoPhysicalNode``) and put before what they reach into
(``TGeoParallelWorld``). ``CheckOverlaps`` samples the surface each shape is drawn
with, as ROOT's own checker does, so it is as exact as the tessellation is and no
more.
The older geometry classes, ``TGeometry``, ``TNode`` and ``TBRIK`` and
theirs, are in :mod:`.legacy`.
"""

from __future__ import annotations

from . import legacyread, legacywrite  # noqa: F401 - a TGeometry is written and read again
from .checks import TGeoChecker, TGeoOverlap
from .colorscheme import EGeoColorSet, TGeoColorScheme
from .elements import TGeoElement, TGeoIsotope
from .elementtable import TGeoElementTable
from .iterators import TGeoIterator, TGeoIteratorPlugin
from .manager import TGeoManager, TVirtualGeoPainter, gGeoManager
from .materials import TGeoMaterial, TGeoMedium, TGeoMixture
from .matrices import (
    TGeoCombiTrans,
    TGeoHMatrix,
    TGeoIdentity,
    TGeoMatrix,
    TGeoRotation,
    TGeoScale,
    TGeoTranslation,
    gGeoIdentity,
)
from .navigation import TGeoNavigator, TGeoNavigatorArray
from .nuclides import TGeoBatemanSol, TGeoDecayChannel, TGeoElementRN, TGeoElemIter
from .optical import TGDMLMatrix, TGeoBorderSurface, TGeoOpticalSurface, TGeoSkinSurface
from .parallelworld import TGeoParallelWorld
from .patterns import PATTERNS, TGeoPatternFinder
from .physicalnode import TGeoPhysicalNode
from .polyshapes import (
    TGeoBoolNode,
    TGeoCompositeShape,
    TGeoIntersection,
    TGeoPcon,
    TGeoPgon,
    TGeoSubtraction,
    TGeoTessellated,
    TGeoUnion,
    TGeoXtru,
)
from .shapes import (
    TGeoArb8,
    TGeoBBox,
    TGeoCone,
    TGeoConeSeg,
    TGeoCtub,
    TGeoEltu,
    TGeoGtra,
    TGeoHype,
    TGeoPara,
    TGeoParaboloid,
    TGeoShape,
    TGeoSphere,
    TGeoTorus,
    TGeoTrap,
    TGeoTrd1,
    TGeoTrd2,
    TGeoTube,
    TGeoTubeSeg,
)  # fmt: skip
from .units import TGeant4Unit, TGeoUnit
from .vertex import Geom
from .volumes import (
    TGeoNode,
    TGeoNodeMatrix,
    TGeoNodeOffset,
    TGeoShapeAssembly,
    TGeoVolume,
    TGeoVolumeAssembly,
    TGeoVolumeMulti,
)

__all__ = [
    "TGeoManager", "gGeoManager", "TVirtualGeoPainter", "TGeoIterator", "TGeoIteratorPlugin",
    "TGeoElement", "TGeoIsotope", "TGeoElementTable", "TGeoElementRN", "TGeoDecayChannel",
    "TGeoBatemanSol", "TGeoElemIter", "TGeoMaterial", "TGeoMixture", "TGeoMedium",
    "TGeoUnit", "TGeant4Unit",
    "TGeoMatrix", "TGeoIdentity", "TGeoTranslation", "TGeoRotation", "TGeoCombiTrans",
    "TGeoHMatrix", "TGeoScale", "gGeoIdentity",
    "TGeoShape", "TGeoBBox", "TGeoArb8", "TGeoTrd1", "TGeoTrd2", "TGeoPara", "TGeoTrap",
    "TGeoGtra", "TGeoTube", "TGeoTubeSeg", "TGeoCtub", "TGeoCone", "TGeoConeSeg", "TGeoSphere",
    "TGeoTorus", "TGeoEltu", "TGeoParaboloid", "TGeoHype", "TGeoPcon", "TGeoPgon", "TGeoXtru",
    "TGeoTessellated", "TGeoCompositeShape",
    "TGeoBoolNode", "TGeoUnion", "TGeoIntersection", "TGeoSubtraction",
    "TGDMLMatrix", "TGeoOpticalSurface", "TGeoSkinSurface", "TGeoBorderSurface",
    "TGeoShapeAssembly", "TGeoVolume", "TGeoVolumeAssembly", "TGeoNode", "TGeoNodeMatrix",
    "TGeoPatternFinder", "TGeoNavigator", "TGeoNavigatorArray", "TGeoParallelWorld",
    "TGeoPhysicalNode",
    "TGeoChecker", "TGeoOverlap",
    "Geom", "TGeoColorScheme", "EGeoColorSet", "TGeoNodeOffset", "TGeoVolumeMulti", *PATTERNS,
]  # fmt: skip

globals().update(PATTERNS)
