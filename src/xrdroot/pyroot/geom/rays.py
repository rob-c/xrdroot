"""``RandomRays``: rays sent every way from one point, and where they cross a volume, drawn.

``TGeoChecker::RandomRays`` follows each ray through the geometry until it is outside, and
draws the part of it in each volume that is on the screen - or in the one volume asked for -
in that volume's colour. The directions are ``gRandom``'s, in ROOT's order, so the same rays
are followed and the same number of segments is drawn.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from ...cppstd.contraction import fmuladd
from ...errors import UnsupportedFeatureError
from ...geom.navigate import TOLERANCE
from ..core.randoms import current_generator

__all__ = ["random_rays"]

#: How many rays are sent when none are asked for, each from its own place in the top volume.
MANY = 100000
#: How many steps of no length in a row end a ray that is going nowhere.
STUCK = 5


def _direction(random: Callable[[], float]) -> tuple[float, float, float]:
    """Any direction, each as likely."""
    phi = 2 * math.pi * random()
    theta = math.acos(1.0 - 2.0 * random())
    across = math.sin(theta)
    return across * math.cos(phi), across * math.sin(phi), math.cos(theta)


def _anywhere(half: Any, origin: Any, random: Callable[[], float]) -> tuple[float, ...]:
    """A place in the box of half sides ``half`` about ``origin``."""
    return tuple(fmuladd(2 * d, random(), o - d) for d, o in zip(half, origin, strict=True))


def _segments(navigator: Any, start: Any, direction: Any, shown: Callable[[Any], bool],
              draw: Callable[[Any, list[float]], Any]) -> None:  # fmt: skip
    """One ray followed until it leaves the geometry, with each part of it in a node that is
    ``shown`` drawn. One still in such a node as it leaves has no end, and ROOT's line then
    ends at the centre of the world."""
    node, line = navigator.InitTrack(*start, *direction), None
    point, still = navigator.GetCurrentPoint(), 0
    if node is not None and shown(node):
        line = draw(node, point)
    while (node := navigator.FindNextBoundaryAndStep()) is not None:
        still = still + 1 if navigator.GetStep() < TOLERANCE else 0
        if still > STUCK:
            break
        if line is not None:
            line.SetPoint(1, *point)
        line = draw(node, point) if shown(node) else None


def _chosen(manager: Any, target: str | None) -> Callable[[Any], bool]:
    """Which nodes a ray is drawn in: those of the volume named, or all the painter painted.

    xrdroot's painter has one visualisation option for the geometry, where ROOT's keeps one for
    each volume and ``SetVisOption`` sets that of the volume drawn last: once the option is not
    ROOT's default of leaves alone, rays drawn from another volume may be shown in more."""
    if target is not None:
        return lambda node: bool(node.GetVolume().GetName() == target)
    from .painting import on_screen

    painted = on_screen(manager.GetTopVolume())
    return lambda node: id(node.GetVolume()) in painted


def random_rays(manager: Any, count: int, start: tuple[float, ...], target: str | None,
                normals: bool) -> None:  # fmt: skip
    """``count`` rays from ``start``, or :data:`MANY` from anywhere when it is nought or less."""
    if normals:
        raise UnsupportedFeatureError(
            "RandomRays with check_norm draws the normal at each surface a ray meets, from "
            "TGeoNavigator::FindNormalFast, which xrdroot.pyroot does not have; leave "
            "check_norm false to draw the rays alone."
        )
    from ..graphics.views3d import TPolyLine3D

    navigator = manager.GetCurrentNavigator()
    box = navigator._asked.top.volume.shape
    manager.GetTopVolume().Draw()
    anywhere, count = count <= 0, count if count > 0 else MANY
    print(f"Start... {count} rays")
    shown, random, lines = _chosen(manager, target), current_generator().rndm, []

    def draw(node: Any, point: list[float]) -> Any:
        line = TPolyLine3D(2)
        line.SetLineColor(node.GetVolume().GetLineColor())
        line.SetPoint(0, *point)
        lines.append(line)
        return line

    tenth = count // 10
    for sent in range(1, count + 1):
        if tenth and not sent % tenth:
            print(f"{100 * sent // count} percent")
        place = _anywhere(box.half, box.origin, random) if anywhere else start
        _segments(navigator, place, _direction(random), shown, draw)
    for line in lines:
        line.Draw("SAME")
    print(f"number of segments : {len(lines)}")
