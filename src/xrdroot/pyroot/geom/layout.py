"""A geometry laid out for the navigator: :mod:`xrdroot.geom.navigate`'s volumes and places.

Each ``TGeoVolume`` becomes one engine volume, however often it is placed, and each
``TGeoNode`` one place, which carries the node back to whoever asks where a point is. A box
and an assembly are the solids whose distances are worked out to the last bit as ROOT works
them out; a geometry with any other can be gone about by name - ``cd``, ``CdDown``, physical
nodes and their matrices - but a point or a ray in it is refused, rather than be told of a
neighbouring volume by a distance that is nearly right.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...geom import Matrix
from ...geom.navigate import UNTURNED, Block, Frame, Place, Track, Volume, placed_box
from .changes import changes
from .matrices import TGeoHMatrix

__all__ = ["Layout", "frame_of", "matrix_of", "numbered"]


def frame_of(track: Track, matrix: Any) -> Frame:
    """Where a ``TGeoMatrix`` puts things."""
    turn = tuple(matrix.GetRotationMatrix().tolist())
    return Frame(track, matrix.GetTranslation().tolist(), None if turn == UNTURNED else turn)


def numbered(frames: list[Frame]) -> list[int]:
    """Which level of a branch each of its matrices is of: the last one to move anything."""
    return [next(at for at, one in enumerate(frames) if one is frame) for frame in frames]


def matrix_of(frame: Frame, level: int) -> TGeoHMatrix:
    """A ``TGeoHMatrix`` that puts things where ``frame`` does, called as the navigator's own
    for that level."""
    made = TGeoHMatrix(f"global_{level}")
    made._set(Matrix(np.reshape(frame.turn or UNTURNED, (3, 3)), list(frame.shift)))
    return made


class Layout:
    """The engine's volumes of one geometry, made as each is first wanted, and what in them the
    navigator cannot answer for."""

    def __init__(self, track: Track) -> None:
        self.track, self.made_at = track, changes()
        self._volumes: dict[int, Volume] = {}
        #: Why each volume that cannot be answered for cannot be.
        self._why: dict[int, str] = {}

    def is_current(self) -> bool:
        return self.made_at == changes()

    def refusal(self) -> str:
        """Why a point or ray cannot be followed here; nothing if it can be."""
        return next(iter(self._why.values()), "")

    def volume(self, volume: Any) -> Volume:
        """The engine's volume for ``volume``, made the first time with all that is in it."""
        key = id(volume)
        if key not in self._volumes:
            self._volumes[key] = self._made(volume)
        return self._volumes[key]

    def place(self, node: Any) -> Place:
        matrix = node.GetMatrix()
        if matrix.IsScale():
            self._why[id(node)] = (
                f"The node {node.GetName()} is placed by a TGeoMatrix that stretches it, and "
                f"xrdroot.pyroot's TGeoNavigator follows rays through shifted and turned volumes "
                f"only; give its volume a shape of the size wanted instead."
            )
        return Place(self.volume(node.GetVolume()), frame_of(self.track, matrix),
                     node.GetName(), node.IsOverlapping(), node)  # fmt: skip

    def _solid(self, volume: Any) -> Block | None:
        """The solid of a volume, and none of an assembly; of any other shape only the box
        around it, with the reason why it is not to be asked about."""
        if volume.IsAssembly():
            return None
        shape = volume.GetShape()
        if shape.ClassName() != "TGeoBBox":
            self._why[id(volume)] = (
                f"The volume {volume.GetName()} is a {shape.ClassName()}, and xrdroot.pyroot's "
                f"TGeoNavigator finds points and follows rays in boxes (TGeoBBox) and assemblies "
                f"only, whose distances it works out exactly as ROOT does; the geometry can still "
                f"be built, drawn and gone about by path."
            )
            half, origin = shape._box()
            return Block(self.track, half.tolist(), origin.tolist())
        origin = shape._extra[0] if shape._extra and shape._extra[0] is not None else (0, 0, 0)
        return Block(self.track, shape._values, list(origin)[:3])

    def _made(self, volume: Any) -> Volume:
        if volume.GetFinder() is not None:
            self._why[id(volume)] = (
                f"The volume {volume.GetName()} is divided, and xrdroot.pyroot's TGeoNavigator "
                f"does not find the slice of a divided volume that a point is in; place the "
                f"slices with AddNode instead."
            )
        shape, places = self._solid(volume), [self.place(node) for node in volume._nodes]
        sliced = volume._sliced
        made = Volume(self.track, shape, places, medium=volume.GetMedium(),
                      told=sliced is not False, name=volume.GetName(), tag=volume,
                      boxes=sliced or None, around=volume._around)  # fmt: skip
        volume._around = made.shape.half, made.shape.origin
        made.candidate = volume.IsOverlappingCandidate()
        if sliced is None and places:
            volume._sliced = made.lookup is not None and [
                placed_box(place.volume.shape.half, place.volume.shape.origin, place.frame)
                for place in places]  # fmt: skip
        return made
