"""``InspectShape``: what each solid says of itself, and which solids leave a size to their mother.

``InspectShape`` prints a solid's numbers, then its bounding box's. A solid
given a negative size - GEANT 3's way of asking for whatever fits - is a
*run-time* shape: it has no size of its own until its volume is placed in
another, when ``TGeoManager::CloseGeometry`` makes the solid that fits there
(see :mod:`.runtimeshapes`).
"""

from __future__ import annotations

from typing import Any

import numpy as np

__all__ = ["NEGATIVE", "box_of", "corners_of", "inspected", "is_run_time"]

#: What ``InspectShape`` writes before each of a solid's numbers, and the number's getter.
LABELS: dict[str, tuple[tuple[str, str], ...]] = {
    "TGeoTrd1": (("dx1 =", "Dx1"), ("dx2 =", "Dx2"), ("dy  =", "Dy"), ("dz  =", "Dz")),
    "TGeoTrd2": (("dx1 =", "Dx1"), ("dx2 =", "Dx2"), ("dy1 =", "Dy1"), ("dy2 =", "Dy2"),
                 ("dz  =", "Dz")),
    "TGeoPara": (("dX =", "X"), ("dY =", "Y"), ("dZ =", "Z"), ("alpha =", "Alpha"),
                 ("theta =", "Theta"), ("phi   =", "Phi")),
    "TGeoTube": (("Rmin =", "Rmin"), ("Rmax =", "Rmax"), ("dz   =", "Dz")),
    "TGeoTubeSeg": (("Rmin =", "Rmin"), ("Rmax =", "Rmax"), ("dz   =", "Dz"),
                    ("phi1 =", "Phi1"), ("phi2 =", "Phi2")),
    "TGeoCtub": (("lx =", "Nlowx"), ("ly =", "Nlowy"), ("lz =", "Nlowz"), ("tx =", "Nhighx"),
                 ("ty =", "Nhighy"), ("tz =", "Nhighz")),
    "TGeoCone": (("dz    =:", "Dz"), ("Rmin1 =", "Rmin1"), ("Rmax1 =", "Rmax1"),
                 ("Rmin2 =", "Rmin2"), ("Rmax2 =", "Rmax2")),
    "TGeoConeSeg": (("dz    =", "Dz"), ("Rmin1 =", "Rmin1"), ("Rmax1 =", "Rmax1"),
                    ("Rmin2 =", "Rmin2"), ("Rmax2 =", "Rmax2"), ("phi1  =", "Phi1"),
                    ("phi2  =", "Phi2")),
    "TGeoSphere": (("Rmin =", "Rmin"), ("Rmax =", "Rmax"), ("Th1  =", "Theta1"),
                   ("Th2  =", "Theta2"), ("Ph1  =", "Phi1"), ("Ph2  =", "Phi2")),
    "TGeoTorus": (("R    =", "R"), ("Rmin =", "Rmin"), ("Rmax =", "Rmax"), ("Phi1 =", "Phi1"),
                  ("Dphi =", "Dphi")),
    "TGeoEltu": (("A    =", "A"), ("B    =", "B"), ("dz   =", "Dz")),
    "TGeoParaboloid": (("rlo    =", "Rlo"), ("rhi    =", "Rhi"), ("dz     =", "Dz")),
    "TGeoHype": (("Rin  =", "Rmin"), ("sin  =", "StIn"), ("Rout =", "Rmax"),
                 ("sout =", "StOut"), ("dz   =", "Dz")),
}  # fmt: skip

#: Which of its numbers a solid may be given below zero, to be found from its mother.
NEGATIVE: dict[str, tuple[str, ...]] = {
    "TGeoBBox": ("DX", "DY", "DZ"), "TGeoTrd1": ("Dx1", "Dx2", "Dy", "Dz"),
    "TGeoTrd2": ("Dx1", "Dx2", "Dy1", "Dy2", "Dz"), "TGeoPara": ("X", "Y", "Z"),
    "TGeoTrap": ("Dz", "H1", "Bl1", "Tl1", "H2", "Bl2", "Tl2"),
    "TGeoGtra": ("Dz", "H1", "Bl1", "Tl1", "H2", "Bl2", "Tl2"),
    "TGeoTube": ("Rmin", "Rmax", "Dz"), "TGeoTubeSeg": ("Rmin", "Rmax", "Dz"),
    "TGeoCtub": ("Rmin", "Rmax", "Dz"),
    "TGeoCone": ("Dz", "Rmin1", "Rmax1", "Rmin2", "Rmax2"),
    "TGeoConeSeg": ("Dz", "Rmin1", "Rmax1", "Rmin2", "Rmax2"), "TGeoTorus": ("Rmin", "Rmax"),
    "TGeoEltu": ("A", "B", "Dz"), "TGeoHype": ("Rmin", "Rmax", "Dz"),
}  # fmt: skip

#: The solids whose box is not worked out while a size of theirs is still to be found.
UNBOXED = {"TGeoTrd1", "TGeoTrd2", "TGeoPara", "TGeoTrap", "TGeoGtra", "TGeoCone"}


def is_run_time(shape: Any) -> bool:
    """``IsRunTimeShape``: whether the solid leaves one of its sizes to its mother."""
    given = dict(zip(shape.PARAMETERS, shape._values, strict=False))
    return any(given[name] < 0 for name in NEGATIVE.get(shape.ClassName(), ()))


def box_of(shape: Any) -> Any:
    """The box's half-sides and its middle as ROOT's constructor leaves them: a solid with a
    size still to be found has none, or the one its numbers give as they stand."""
    if not is_run_time(shape):
        return shape._box()
    kind, middle = shape.ClassName(), np.zeros(3)
    if kind in UNBOXED:
        return middle, middle
    if kind == "TGeoBBox":
        return np.array(shape._values), middle
    if kind == "TGeoEltu":
        return np.array(shape._values), middle
    if kind == "TGeoTube":
        return np.array([shape.GetRmax(), shape.GetRmax(), shape.GetDz()]), middle
    half, middle = shape._box()
    return np.array([*half[:2], shape.GetDz() if kind == "TGeoHype" else half[2]]), middle


def corners_of(shape: Any) -> np.ndarray[Any, Any]:
    """The eight corners of an ``TGeoArb8`` or of a trapezoid, which is one."""
    return np.asarray(shape._mesh(1).points[:8])


def _twisted(corners: Any) -> bool:
    """``IsTwisted``: whether any side's lower edge and its upper one point different ways."""
    for i in range(4):
        low, high = corners[(i + 1) % 4] - corners[i], corners[4 + (i + 1) % 4] - corners[4 + i]
        if abs(low[1] * high[0] - low[0] * high[1]) >= 1e-10:
            return True
    return False


def _arb8(shape: Any) -> list[str]:
    corners = corners_of(shape)
    said = ["  = TWISTED"] if _twisted(corners) else []
    return said + [f"    point #{at} : x={x:11.5f} y={y:11.5f} z={z:11.5f}"
                   for at, (x, y, z) in enumerate(corners)]  # fmt: skip


def _pcon(shape: Any) -> list[str]:
    planes = [f"     plane {at}: z={z:11.5f} Rmin={rmin:11.5f} Rmax={rmax:11.5f}"
              for at, (z, rmin, rmax) in enumerate(shape._sections)]  # fmt: skip
    return [f"    Nz    = {len(planes)}", f"    phi1  = {shape.GetPhi1():11.5f}",
            f"    dphi  = {shape.GetDphi():11.5f}", *planes]  # fmt: skip


def _pgon(shape: Any) -> list[str]:
    return [f"    Nedges = {int(shape.GetNedges())}", _heading(shape, "TGeoPcon"), *_pcon(shape)]


def _xtru(shape: Any) -> list[str]:
    planes = [f"     plane {at}: z={z:11.5f} x0={x:11.5f} y0={y:11.5f} scale={scale:11.5f}"
              for at, (z, x, y, scale) in enumerate(shape._sections)]  # fmt: skip
    return [f"    Nz    = {len(planes)}", "    List of (x,y) of polygon vertices:",
            *(f"    x = {x:11.5f}  y = {y:11.5f}" for x, y in shape._polygon),
            *planes]  # fmt: skip


def _ctub(shape: Any) -> list[str]:
    return [*_numbers(shape, "TGeoCtub"), _heading(shape, "TGeoTubeSeg"),
            *_numbers(shape, "TGeoTubeSeg")]  # fmt: skip


def _assembly(shape: Any) -> list[str]:
    volume = shape._volume
    return [f"    Volume assembly {volume.GetName()} with {volume.GetNdaughters()} nodes"]


#: The solids that say more of themselves than a number to a line.
SAYING = {"TGeoArb8": _arb8, "TGeoTrap": _arb8, "TGeoGtra": _arb8, "TGeoPcon": _pcon,
          "TGeoPgon": _pgon, "TGeoXtru": _xtru, "TGeoCtub": _ctub,
          "TGeoShapeAssembly": _assembly}  # fmt: skip


def _numbers(shape: Any, kind: str) -> list[str]:
    return [f"    {label} {getattr(shape, 'Get' + name)():11.5f}" for label, name in LABELS[kind]]


def _heading(shape: Any, kind: str) -> str:
    colon = "" if kind == "TGeoCone" else ":"  # which ROOT's own line for a cone leaves out
    return f"*** Shape {shape.GetName()}{colon} {kind} ***"


def _boxed(shape: Any) -> list[str]:
    (dx, dy, dz), (x, y, z) = box_of(shape)
    return [_heading(shape, "TGeoBBox"), f"    dX = {dx:11.5f}", f"    dY = {dy:11.5f}",
            f"    dZ = {dz:11.5f}",
            f"    origin: x={x:11.5f} y={y:11.5f} z={z:11.5f}"]  # fmt: skip


def inspected(shape: Any) -> list[str]:
    """The lines ``InspectShape`` prints: the solid's own, then its bounding box's."""
    kind = shape.ClassName()
    if kind == "TGeoBBox":
        return _boxed(shape)
    if kind == "TGeoCompositeShape":
        said = [f"*** TGeoCompositeShape : {shape.GetName()} = {shape.GetTitle()}"]
    elif kind in SAYING:
        named = "TGeoArb8" if SAYING[kind] is _arb8 else kind
        said = [_heading(shape, named), *SAYING[kind](shape)]
    elif kind in LABELS:
        said = [_heading(shape, kind), *_numbers(shape, kind)]
    else:
        return _boxed(shape)
    return [*said, " Bounding box:", *_boxed(shape)]
