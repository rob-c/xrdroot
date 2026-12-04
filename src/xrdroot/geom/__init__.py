"""Detector geometry: ROOT's ``TGeo`` solids, placements and pictures, over NumPy.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Every module of this package is imported here first, so each wrapper registers its
alias before anything can ask for a submodule by name.
"""

from __future__ import annotations

from importlib import import_module as _import_module

import pygeom as _engine

from . import (
    composite,
    gdml,
    matrix,
    mesh,
    projection,
    scene,
    shapes,
    view,
    wavefront,
)

IDENTITY = _engine.IDENTITY
Matrix = _engine.Matrix
Mesh = _engine.Mesh
Solid = _engine.Solid
composite = _import_module("pygeom.composite")  # the engine's own object  # noqa: F811 - the engine's own binding
gdml = _import_module("pygeom.gdml")  # the engine's own object  # noqa: F811 - the engine's own binding
matrix = _import_module("pygeom.matrix")  # the engine's own object  # noqa: F811 - the engine's own binding
mesh = _import_module("pygeom.mesh")  # the engine's own object  # noqa: F811 - the engine's own binding
projection = _import_module("pygeom.projection")  # the engine's own object  # noqa: F811 - the engine's own binding
scene = _import_module("pygeom.scene")  # the engine's own object  # noqa: F811 - the engine's own binding
shapes = _import_module("pygeom.shapes")  # the engine's own object  # noqa: F811 - the engine's own binding
view = _import_module("pygeom.view")  # the engine's own object  # noqa: F811 - the engine's own binding
wavefront = _import_module("pygeom.wavefront")  # the engine's own object  # noqa: F811 - the engine's own binding

__all__ = [
    "IDENTITY",
    "Matrix",
    "Mesh",
    "Solid",
    "composite",
    "gdml",
    "matrix",
    "mesh",
    "projection",
    "scene",
    "shapes",
    "view",
    "wavefront",
]
