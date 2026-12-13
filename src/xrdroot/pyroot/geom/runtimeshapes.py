"""Solids that take a size from the volume they are put in, found as a geometry is closed.

GEANT 3 let a solid be given a size below zero, meaning as much of it as its
mother allows, and ROOT keeps the habit: ``TGeoManager::CloseGeometry`` makes,
for each place such a volume is put, a solid with its mother's size in place of
the negative one, and a volume of it. A solid that cannot be fitted - put in
a solid of another kind, or turned - stays as it was, and ROOT says so.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from .inspecting import NEGATIVE, is_run_time

__all__ = ["cloned", "copied", "resolved", "settle"]

#: The solids each kind takes its sizes from - what ROOT calls the same shape bit.
MOTHERS = {
    "TGeoTrd1": ("TGeoTrd1",), "TGeoTrd2": ("TGeoTrd2",), "TGeoPara": ("TGeoPara",),
    "TGeoCone": ("TGeoCone", "TGeoConeSeg"), "TGeoConeSeg": ("TGeoConeSeg",),
    "TGeoTubeSeg": ("TGeoTube", "TGeoTubeSeg", "TGeoCtub"),
    "TGeoCtub": ("TGeoTube", "TGeoTubeSeg", "TGeoCtub"), "TGeoEltu": ("TGeoEltu",),
}  # fmt: skip

#: What ROOT's own code reads from whatever the mother is, and which are read here.
READ = {
    "TGeoTrap": ("TGeoTrap", "TGeoGtra"), "TGeoGtra": ("TGeoTrap", "TGeoGtra"),
    "TGeoBBox": ("TGeoBBox",),
    "TGeoTube": ("TGeoBBox", "TGeoTube", "TGeoTubeSeg", "TGeoCone", "TGeoConeSeg"),
    "TGeoHype": ("TGeoBBox", "TGeoTube", "TGeoTubeSeg", "TGeoCone", "TGeoConeSeg"),
}  # fmt: skip

#: The sizes a solid also takes from its mother when the other is not below them.
PAST = {
    "TGeoTubeSeg": (("Rmax", "Rmin"),), "TGeoCtub": (("Rmax", "Rmin"),),
    "TGeoConeSeg": (("Rmax1", "Rmin1"), ("Rmax2", "Rmin2")),
}  # fmt: skip

#: The solids whose fitted copy keeps the name.
NAMED = ("TGeoTube", "TGeoTubeSeg", "TGeoCone", "TGeoConeSeg", "TGeoHype")


def resolved(shape: Any, mother: Any, matrix: Any) -> Any:
    """``GetMakeRuntimeShape``: the solid of ``shape``'s kind that fits ``mother`` where
    ``matrix`` puts it, or ``None`` - the reason said - when there is none."""
    if not is_run_time(shape):
        return None
    kind = shape.ClassName()
    if kind == "TGeoTorus":
        shape.Error("GetMakeRuntimeShape", "parametrized toruses not supported")
        return None
    if kind in MOTHERS and mother.ClassName() not in MOTHERS[kind]:
        segment = kind in ("TGeoTubeSeg", "TGeoCtub")
        shape.Error("GetMakeRuntimeShape",
                    f"Invalid mother for shape {shape.GetName()}" if segment else "invalid mother")
        return None
    values = _sizes(shape, mother, matrix)
    if values is None:
        return None
    return type(shape)(*([shape.GetName()] if kind in NAMED else []), *values)


def _sizes(shape: Any, mother: Any, matrix: Any) -> list[float] | None:
    """The constructor's numbers with the mother's where the solid's own are not given."""
    kind = shape.ClassName()
    if mother.ClassName() not in READ.get(kind, (mother.ClassName(),)):
        raise UnsupportedFeatureError(
            f"The {kind} {shape.GetName()!r} has a negative size, to be taken from its mother, "
            f"a {mother.ClassName()}, which xrdroot.pyroot cannot fit it in; give it its size."
        )
    if kind == "TGeoBBox":
        return _box(shape, mother, matrix)
    if kind in ("TGeoTube", "TGeoHype"):
        return _ranged(shape, mother)
    return _taken(shape, mother)


def _taken(shape: Any, mother: Any) -> list[float]:
    """The numbers wanted, read from a mother of the same kind; the rest the solid's own."""
    given = dict(zip(shape.PARAMETERS, shape._values, strict=True))
    source = {name: name for name in _wanted(shape.ClassName(), given)}
    if shape.ClassName() == "TGeoEltu" and "B" in source:
        source["A"] = source.pop("B")  # ROOT gives A the mother's B, and leaves B alone
    return [float(getattr(mother, f"Get{source[name]}")()) if name in source else value
            for name, value in given.items()]  # fmt: skip


def _wanted(kind: str, given: dict[str, float]) -> list[str]:
    """Which numbers are the mother's to say: those below zero, and an outer radius that is
    not past the inner one."""
    past = [name for name, least in PAST.get(kind, ()) if given[name] < given[least]]
    return [name for name in NEGATIVE[kind] if given[name] < 0] + past


def _ranged(shape: Any, mother: Any) -> list[float] | None:
    """A tube's sizes, or a hyperboloid's, from how far the mother goes out from the axis and
    along it: a cone has no one radius to give, and what a box gives is a side's half."""
    given = dict(zip(shape.PARAMETERS, shape._values, strict=True))
    radii = {"TGeoBBox": (-1.0, mother._values[0]), "TGeoCone": (0.0, 0.0)}
    cone = mother.ClassName().startswith("TGeoCone")
    low, high = radii.get("TGeoCone" if cone else mother.ClassName(), mother._values[:2])
    reach = {"Rmin": low, "Rmax": high if high > 0 else -1.0,
             "Dz": mother.GetDz()}  # fmt: skip
    for name in NEGATIVE["TGeoTube"]:
        if given[name] < 0:
            given[name] = reach[name]
            if reach[name] < 0:
                return None
    return list(given.values())


def _box(shape: Any, mother: Any, matrix: Any) -> list[float] | None:
    """``GetFittingBox``: as far as the nearer side of the mother, along each axis wanted."""
    said = ""
    half, middle = mother._box()
    centre = np.asarray(matrix.GetTranslation(), dtype=np.float64) - middle
    if matrix.IsRotation():
        said = "cannot handle parametrized rotated volumes"
    elif np.any(np.abs(centre) > half):
        said = "wrong matrix - parametrized box is outside this"
    if said:
        mother.Error("GetFittingBox", said)
        shape.Error("GetMakeRuntimeShape", "cannot fit this to mother")
        return None
    room = half - np.abs(centre)
    return [float(size if size >= 0 else room[at]) for at, size in enumerate(shape._values)]


def copied(volume: Any, shape: Any) -> Any:
    """``MakeCopyVolume``: a volume of ``shape`` that looks, and holds, what ``volume`` does."""
    from .volumes import TGeoVolume

    made = TGeoVolume(volume.GetName(), shape, volume.GetMedium())
    made.SetVisibility(volume.IsVisible())
    _look_like(made, volume)
    made._finder = volume._finder
    made._nodes = [node.copied(made) for node in volume._nodes]
    return made


def cloned(volume: Any) -> Any:
    """``CloneVolume``: a volume of the same shape and number, holding the same nodes - not
    copies of them - until one is replaced; an assembly takes none of the looks but whether it
    is seen."""
    from .volumes import TGeoVolume

    if volume.IsAssembly():
        made = type(volume)(volume.GetName())
    else:
        made = TGeoVolume(volume.GetName(), volume.GetShape(), volume.GetMedium())
        made.SetTitle(volume.GetTitle())
        _look_like(made, volume)
    made._visible, made._daughters_visible = volume._visible, volume._daughters_visible
    made._nodes, made._finder = list(volume._nodes), volume._finder
    made._sliced = None if volume._sliced is not False else False
    made._candidate = volume._candidate
    made.SetNumber(volume.GetNumber())
    return made


def _look_like(made: Any, volume: Any) -> None:
    for look in ("LineColor", "LineStyle", "LineWidth", "FillColor", "FillStyle"):
        getattr(made, f"Set{look}")(getattr(volume, f"Get{look}")())


def settle(volume: Any) -> None:
    """``CheckShapes``: every run-time solid below ``volume`` made to fit where it is put."""
    shape = volume.GetShape()
    if is_run_time(shape):
        volume.Error("CheckShapes", f"volume {volume.GetName()} has run-time shape")
        shape.InspectShape()
    else:
        for at, node in enumerate(volume._nodes):
            _fitted(volume, at, node)
    for node in list(volume._nodes):
        settle(node.GetVolume())


def _fitted(volume: Any, at: int, node: Any) -> None:
    """One daughter's volume replaced by one that fits, in a node of its own."""
    old = node.GetVolume()
    if not is_run_time(old.GetShape()):
        return
    shape = resolved(old.GetShape(), volume.GetShape(), node.GetMatrix())
    if shape is None:
        volume.Error("CheckShapes", "cannot resolve runtime shape for volume "
                     f"{volume.GetName()}/{old.GetName()}\n")
        return
    made = node.copied(volume)
    made._volume = copied(old, shape)
    volume._nodes[at] = made
