"""What drawing a volume paints: ``TGeoPainter::PaintVolume``'s walk of the tree.

From the volume drawn, each placed volume below it is visited depth first
through the matrices above it. With the default visualisation option
(``kGeoVisLeaves``, 1) a visible volume is painted where the walk stops -
at a leaf, at the visible depth, or where daughters are hidden; with
``kGeoVisDefault`` (0) every visible volume down to the depth is; with
``kGeoVisOnly`` (2) the volume drawn alone. The volume drawn is painted
itself only when it is visible and the geometry says so
(``SetTopVisible``), or when it has nothing below it to paint. An iterator
plugin (``TGeoIteratorPlugin``) sees each volume before it is painted and
may change its look for that painting only, as ROOT's does.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ...canvas import Primitive
from ...geom import IDENTITY, Matrix, Solid

__all__ = ["solids", "placements", "primitive", "draw_object", "draw_volume", "on_screen", "walk"]

#: The visualisation options, as ``TVirtualGeoPainter``'s enumeration numbers them.
VIS_DEFAULT, VIS_LEAVES, VIS_ONLY = 0, 1, 2


def _manager() -> Any:
    from .manager import current_manager

    return current_manager()


#: A node met on a walk: the node, its placement in the world, its depth, its path.
Visit = tuple[Any, Matrix, int, tuple[Any, ...]]


def walk(volume: Any, matrix: Matrix = IDENTITY, level: int = 1,
         path: tuple[Any, ...] = ()) -> Iterator[Visit]:  # fmt: skip
    """Every node below ``volume``, depth first: the node, its placement in the world, its
    depth (1 for a daughter) and the nodes from the top down to it."""
    for node in volume._nodes:
        placed = matrix @ node.GetMatrix()._xrd
        below = (*path, node)
        yield node, placed, level, below
        yield from walk(node.GetVolume(), placed, level + 1, below)


def _solid(volume: Any, matrix: Matrix, meshes: dict[int, Any] | None = None) -> Solid:
    """A volume's solid where ``matrix`` puts it - its shape's mesh made once a painting, in
    ``meshes``, however many times the shape is placed."""
    shape = volume.GetShape()
    held = meshes if meshes is not None else {}
    if id(shape) not in held:
        held[id(shape)] = shape.mesh()
    mesh = held[id(shape)].transformed(matrix)
    return Solid(mesh, int(volume.GetLineColor()), int(volume.GetLineWidth()),
                 int(volume.GetLineStyle()), int(volume.GetFillColor()),
                 int(volume.GetTransparency()), volume.GetName())  # fmt: skip


def _painted(node: Any, level: int, depth: int, option: int) -> tuple[bool, bool]:
    """Whether a node is painted, and whether the walk stops below it."""
    volume = node.GetVolume()
    visible = volume.IsVisible() and not volume.IsAssembly()
    hidden_below = not volume.IsVisDaughters()
    if option == VIS_DEFAULT:
        return visible and level <= depth, level >= depth or hidden_below
    last = not volume.GetNdaughters() or level >= depth or hidden_below
    return visible and last, last


def _plugged(plugin: Any, volume: Any, path: tuple[Any, ...], level: int) -> tuple[int, ...]:
    """The look ``plugin`` is shown, and the look to put back once painted."""
    kept = (volume.GetLineColor(), volume.GetLineWidth(), volume.GetLineStyle())
    plugin._visit(path, level)
    plugin.ProcessNode()
    return kept


def _below(top: Any, depth: int, option: int, matrix: Matrix = IDENTITY, level: int = 1,
           path: tuple[Any, ...] = ()) -> Iterator[Visit]:  # fmt: skip
    """The nodes below ``top`` that are painted, depth first - not going below where ROOT's
    walk stops, so a detector of a million placements costs only the ones drawn."""
    for node in top._nodes:
        placed = matrix @ node.GetMatrix()._xrd
        below = (*path, node)
        paint, stop = _painted(node, level, depth, option)
        if paint:
            yield node, placed, level, below
        if not stop:
            yield from _below(node.GetVolume(), depth, option, placed, level + 1, below)


def _top(top: Any, manager: Any, option: int) -> tuple[list[Solid], bool]:
    """The volume drawn, if it is painted itself, and whether it is painted alone."""
    shown = top.IsVisible() and not top.IsAssembly()
    alone = not top.GetNdaughters() or not top.IsVisDaughters() or option == VIS_ONLY
    solid = not (top.GetShape() is None or top.IsAssembly())
    painted = solid and ((manager.GetTopVisible() and shown) or alone)
    return ([_solid(top, IDENTITY)] if painted else []), alone


def _counted(volume: Any, levels: int, option: int, seen: dict[tuple[int, int], int]) -> int:
    """``TGeoPainter::CountNodes`` below ``volume``: the nodes painted ``levels`` deep - each
    sub-tree counted once, however often its volume is placed."""
    key = (id(volume), levels)
    if key in seen:
        return seen[key]
    count = 0
    for node in volume._nodes:
        below = node.GetVolume()
        paint, stop = _painted(node, 1, levels, option)
        count += int(paint)
        if not stop:
            count += _counted(below, levels - 1, option, seen)
    seen[key] = count
    return count


def visible_depth(top: Any) -> int:
    """``TGeoPainter::CountVisibleNodes``: the depth drawing ``top`` paints to. With the
    automatic depth on - ``SetMaxVisNodes``, ROOT's default of 10000 - the deepest at which
    no more than that many nodes are painted, stopping once two depths more add nothing;
    with it off, the geometry's own ``SetVisLevel``."""
    manager = _manager()
    most, option = manager.GetMaxVisNodes(), manager.GetVisOption()
    if most <= 0 or option == VIS_ONLY:
        return int(manager.GetVisLevel())
    seen: dict[tuple[int, int], int] = {}
    first, _alone = _top(top, manager, option)
    previous, again, depth = -1, False, 1
    for depth in range(1, 20):
        count = len(first) + _counted(top, depth, option, seen)
        if count > most:
            return depth - 1
        if count == previous:
            if again:
                break
            again = True
        previous = count
    return depth


#: A piece painted: its solid, the nodes from the volume drawn down to it (none for that
#: volume itself) and its depth (0 for that volume, 1 for a daughter).
Placed = tuple[Solid, tuple[Any, ...], int]


def placements(top: Any, depth: int | None = None) -> list[Placed]:
    """What painting ``top`` paints - each shape where the tree puts it, with the path to it
    and its depth - down to ``depth``, or the geometry's visible depth."""
    manager = _manager()
    option = manager.GetVisOption()
    deepest = visible_depth(top) if depth is None else int(depth)
    if deepest <= 0:
        return []  # ROOT's painter paints nothing at depth 0
    found, alone = _top(top, manager, option)
    placed: list[Placed] = [(solid, (), 0) for solid in found]
    if alone:
        return placed
    plugin, meshes = manager.GetGeomPainter().plugin, dict[int, Any]()
    return placed + [(_through(plugin, node.GetVolume(), matrix, path, level, meshes), path, level)
                     for node, matrix, level, path in _below(top, deepest, option)]  # fmt: skip


def on_screen(top: Any) -> set[int]:
    """Which volumes painting ``top`` paints anywhere - ROOT's ``kVisOnScreen`` - by ``id``."""
    manager = _manager()
    option, deepest = manager.GetVisOption(), visible_depth(top)
    if deepest <= 0:
        return set()
    itself, alone = _top(top, manager, option)
    below = [] if alone else _below(top, deepest, option)
    return {id(top) for _solid in itself} | {id(node.GetVolume()) for node, *_ in below}


def solids(top: Any) -> list[Solid]:
    """What painting ``top`` paints, each shape where the tree puts it."""
    return [solid for solid, _path, _level in placements(top)]


def _through(plugin: Any, volume: Any, matrix: Matrix, path: tuple[Any, ...], level: int,
             meshes: dict[int, Any] | None = None) -> Solid:  # fmt: skip
    """One volume painted, its plugin - if there is one - allowed to change how, for now."""
    if plugin is None:
        return _solid(volume, matrix, meshes)
    color, width, style = _plugged(plugin, volume, path, level)
    made = _solid(volume, matrix, meshes)
    volume.SetLineColor(color)
    volume.SetLineWidth(width)
    volume.SetLineStyle(style)
    return made


def primitive(volume: Any) -> Primitive:
    """A drawn volume as the canvas paints it: the solids of the tree below it."""
    return Primitive("TGeoVolume", {"fName": volume.GetName(), "solids": solids(volume)})


def draw_object(obj: Any, option: str) -> Any:
    """``TGeoPainter::DrawVolume``, ``TNode::Draw``: the pad cleared unless ``same``, a
    perspective view made for it if it has none, and ``obj`` put in it - the pad returned."""
    from ..core import hooks
    from ..graphics.canvas import default_canvas
    from ..graphics.pads import current
    from ..graphics.views3d import PERSPECTIVE, TView3D

    pad = current() or default_canvas()
    if "same" not in option.lower():
        pad.Clear()
    if pad.GetView() is None:
        TView3D(PERSPECTIVE)
    hooks.draw_hook(obj, option)
    return pad


def draw_volume(volume: Any, option: str) -> None:
    """A volume drawn: the painter told which, then drawn as any 3-D object is - and with
    ``"ogl"``, the pad's OpenGL viewer opened on it, as ``TGeoPainter::DrawVolume`` opens it."""
    _manager().GetGeomPainter().top = volume
    pad = draw_object(volume, option)
    if "ogl" in option.lower():
        pad.GetViewer3D("ogl")
