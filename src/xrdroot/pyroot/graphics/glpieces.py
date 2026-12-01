"""What the GL viewer shows of an object: its pieces, each named and described.

A volume is the shapes its painter paints, each named by the nodes from the
volume down to it (``ALEF/ECAL_1/EBAR_3``) and described by its volume, shape,
material and copy number; a node is its volume, a geometry its top volume. An
old geometry's ``TNode`` is the solids its picture holds. Anything else a pad
draws - a histogram, a title - is not 3-D, and is not shown. The name of each
piece is kept with what it stands for, so the viewer can say what was picked.
"""

from __future__ import annotations

from typing import Any

__all__ = ["pieces_of"]


def _colour(index: int) -> tuple[float, float, float]:
    from .glviewer import _colour as colour

    return colour(index)


def _volume_of(obj: Any) -> Any:
    """The volume a geometry object draws: itself, a node's, a geometry's top one."""
    kind = obj.ClassName() if hasattr(obj, "ClassName") else ""
    if kind == "TGeoManager":
        return obj.GetTopVolume()
    if hasattr(obj, "GetVolume") and kind.startswith("TGeoNode"):
        return obj.GetVolume()
    return obj if kind.startswith("TGeoVolume") else None


def _details(volume: Any, node: Any) -> dict[str, str]:
    shape, material = volume.GetShape(), volume.GetMaterial()
    said = {"volume": str(volume.GetName()),
            "shape": shape.ClassName() if shape is not None else "",
            "material": str(material.GetName()) if material is not None else ""}  # fmt: skip
    if node is not None:
        said["copy"] = str(node.GetNumber())
    return said


def _volume_pieces(top: Any, depth: int | None, named: dict[str, Any],
                   lineage: dict[str, tuple[Any, ...]]) -> list[Any]:  # fmt: skip
    from ...gui.glviewer import Piece
    from ..geom.painting import placements

    made = []
    for solid, path, level in placements(top, depth):
        name = "/".join([str(top.GetName()), *(str(node.GetName()) for node in path)])
        node = path[-1] if path else None
        volume = node.GetVolume() if node is not None else top
        named[name] = node if node is not None else top
        lineage[name] = (top, *path)
        made.append(Piece(name, solid.mesh, _colour(solid.line_color),
                          1.0 - solid.transparency / 100.0, level,
                          _details(volume, node)))  # fmt: skip
    return made


def _solid_pieces(obj: Any, named: dict[str, Any]) -> list[Any]:
    """An old geometry's pieces: the solids its pad primitive carries."""
    from ...gui.glviewer import Piece

    if type(obj).__name__ != "TNode":
        return []
    drawn = getattr(obj, "_xrd", None)
    solids = getattr(drawn, "members", {}).get("solids", []) if drawn is not None else []
    base = str(obj.GetName()) if hasattr(obj, "GetName") else type(obj).__name__
    made = []
    for index, solid in enumerate(solids):
        name = f"{base}/{solid.name or index}#{index}"
        named[name] = obj
        made.append(Piece(name, solid.mesh, _colour(solid.line_color),
                          1.0 - solid.transparency / 100.0, 1,
                          {"object": base}))  # fmt: skip
    return made


def pieces_of(obj: Any, depth: int | None, named: dict[str, Any],
              lineage: dict[str, tuple[Any, ...]] | None = None) -> list[Any]:  # fmt: skip
    """``obj``'s pieces down to ``depth`` - the geometry's own when ``None`` - each name
    noted in ``named`` with what it stands for, and in ``lineage`` with the volume drawn and
    the nodes down to it."""
    volume = _volume_of(obj)
    if volume is not None:
        return _volume_pieces(volume, depth, named, lineage if lineage is not None else {})
    return _solid_pieces(obj, named)
