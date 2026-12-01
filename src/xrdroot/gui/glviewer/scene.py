"""What a 3-D viewer shows, as plain data its page draws.

A viewer shows placed shapes: each a mesh where the geometry puts it, a colour, an
opacity, how deep in the tree it sits and what it is. Its page is JavaScript, so
each shape goes to it as compact arrays - the points as 32-bit floats, the
triangles and edges as 32-bit indices, each base64 - which the page turns back
into typed arrays without parsing a number at a time. A detector of thousands of
shapes is then a few megabytes, read in a blink.

The cameras are ROOT's eleven (``TGLViewer::ECameraType``), each the direction the
eye looks from and the way that is up, as ``TGLViewer``'s constructor sets them.
"""

from __future__ import annotations

import base64
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

__all__ = ["Piece", "CAMERAS", "scene_data", "camera_data"]


@dataclass(frozen=True)
class Piece:
    """One shape placed in the scene: ``path`` names it (``ALEF_1/ECAL_1``), ``mesh`` is
    where it is, and ``details`` - its volume, shape, material - are what picking it shows."""

    path: str
    mesh: Any
    colour: tuple[float, float, float]
    opacity: float = 1.0
    depth: int = 1
    details: Mapping[str, str] = field(default_factory=dict)


#: ``TGLViewer::ECameraType`` in its order: the name, the direction from the centre to the eye,
#: the direction that is up, and whether the view is orthographic.
CAMERAS: tuple[tuple[str, tuple[int, int, int], tuple[int, int, int], bool], ...] = (
    ("kCameraPerspXOZ", (-1, 0, 0), (0, 1, 0), False),
    ("kCameraPerspYOZ", (0, -1, 0), (1, 0, 0), False),
    ("kCameraPerspXOY", (-1, 0, 0), (0, 0, 1), False),
    ("kCameraOrthoXOY", (0, 0, 1), (0, 1, 0), True),
    ("kCameraOrthoXOZ", (0, -1, 0), (0, 0, 1), True),
    ("kCameraOrthoZOY", (-1, 0, 0), (0, 1, 0), True),
    ("kCameraOrthoZOX", (0, -1, 0), (1, 0, 0), True),
    ("kCameraOrthoXnOY", (0, 0, -1), (0, 1, 0), True),
    ("kCameraOrthoXnOZ", (0, 1, 0), (0, 0, 1), True),
    ("kCameraOrthoZnOY", (1, 0, 0), (0, 1, 0), True),
    ("kCameraOrthoZnOX", (0, 1, 0), (1, 0, 0), True),
)

#: How far the eye stands from the centre, in the page's units of the scene's size: where,
#: through ROOT's 30 degrees, the scene fills the picture as ROOT's camera frames it.
EYE_DISTANCE = 2.05


def _packed(values: Any, kind: Any) -> str:
    return base64.b64encode(np.ascontiguousarray(values, dtype=kind).tobytes()).decode("ascii")


def _hex(colour: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{round(255 * min(max(c, 0.0), 1.0)):02x}" for c in colour)


def _topology(mesh: Any, held: dict[int, tuple[str, str]]) -> tuple[str, str]:
    """A mesh's triangles and edges, packed - once for every mesh sharing its faces, as the
    placements of one shape do."""
    key = id(mesh.faces)
    if key not in held:
        held[key] = (_packed(mesh.triangles(), np.int32), _packed(mesh.edges(), np.int32))
    return held[key]


def _piece_data(index: int, piece: Piece, held: dict[int, tuple[str, str]]) -> dict[str, Any]:
    points = np.asarray(piece.mesh.points, dtype=float)
    low, high = points.min(axis=0), points.max(axis=0)
    triangles, edges = _topology(piece.mesh, held)
    return {
        "id": index, "path": piece.path, "colour": _hex(piece.colour),
        "opacity": float(piece.opacity), "depth": int(piece.depth),
        "details": dict(piece.details), "centre": ((low + high) / 2).tolist(),
        "p": _packed(points, np.float32), "t": triangles, "e": edges,
    }  # fmt: skip


def scene_data(pieces: Sequence[Piece]) -> dict[str, Any]:
    """The pieces as the page takes them, and the box they fill (a unit box when empty)."""
    shown = [piece for piece in pieces if len(piece.mesh.points)]
    if not shown:
        return {"pieces": [], "lo": [-1.0, -1.0, -1.0], "hi": [1.0, 1.0, 1.0]}
    every = np.concatenate([np.asarray(piece.mesh.points, dtype=float) for piece in shown])
    held: dict[int, tuple[str, str]] = {}
    return {"pieces": [_piece_data(index, piece, held) for index, piece in enumerate(shown)],
            "lo": every.min(axis=0).tolist(), "hi": every.max(axis=0).tolist()}  # fmt: skip


def camera_data(camera: int) -> dict[str, Any]:
    """A camera as plotly's scene takes one: the eye, the up direction, the projection."""
    _name, eye, up, ortho = CAMERAS[camera]
    return {
        "eye": dict(zip("xyz", (EYE_DISTANCE * float(c) for c in eye), strict=True)),
        "up": dict(zip("xyz", (float(c) for c in up), strict=True)),
        "center": {"x": 0.0, "y": 0.0, "z": 0.0},
        "projection": {"type": "orthographic" if ortho else "perspective"},
    }
