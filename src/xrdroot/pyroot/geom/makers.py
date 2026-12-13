"""``TGeoManager::MakeBox`` and its kin: a volume of a new shape of the same name, in one call.

Each ``Make<Shape>(name, medium, parameters...)`` makes the shape with
those parameters, named as the volume is, and the volume of it in
``medium`` - which is all ROOT's do.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..core.messages import Error
from . import polyshapes, shapes
from .volumes import TGeoVolume, TGeoVolumeAssembly, TGeoVolumeMulti

__all__ = ["Makers", "MAKERS"]

#: Each maker's name, and the shape it makes.
MAKERS: dict[str, type] = {
    "MakeBox": shapes.TGeoBBox, "MakeArb8": shapes.TGeoArb8, "MakeTrd1": shapes.TGeoTrd1,
    "MakeTrd2": shapes.TGeoTrd2, "MakePara": shapes.TGeoPara, "MakeTrap": shapes.TGeoTrap,
    "MakeGtra": shapes.TGeoGtra, "MakeTube": shapes.TGeoTube, "MakeTubs": shapes.TGeoTubeSeg,
    "MakeCtub": shapes.TGeoCtub, "MakeCone": shapes.TGeoCone, "MakeCons": shapes.TGeoConeSeg,
    "MakeSphere": shapes.TGeoSphere, "MakeTorus": shapes.TGeoTorus, "MakeEltu": shapes.TGeoEltu,
    "MakeParaboloid": shapes.TGeoParaboloid, "MakeHype": shapes.TGeoHype,
    "MakePcon": polyshapes.TGeoPcon, "MakePgon": polyshapes.TGeoPgon,
    "MakeXtru": polyshapes.TGeoXtru,
}  # fmt: skip


#: The makers whose volume is a ``TGeoVolumeMulti`` - one for each place it is put - when a
#: size of its shape is below zero, and so its mother's to say.
SEVERAL = {"MakeBox", "MakePara", "MakeTube", "MakeTubs", "MakeEltu", "MakeHype", "MakeCone",
           "MakeCons", "MakeTrd1", "MakeTrd2"}  # fmt: skip


def _maker(made: str, shape: type) -> Callable[..., Any]:
    def make(self: Any, name: Any, medium: Any, *parameters: Any) -> Any:
        if made == "MakeTube" and parameters[0] > parameters[1]:
            Error("TGeoBuilder::MakeTube", f"tube {name}, Rmin={parameters[0]:g} greater than "
                  f"Rmax={parameters[1]:g}")  # fmt: skip
        solid = shape(str(name), *parameters)
        several = made in SEVERAL and solid.IsRunTimeShape()
        return (TGeoVolumeMulti if several else TGeoVolume)(name, solid, medium)

    make.__doc__ = f"A volume of a new ``{shape.__name__}`` of the same name, in ``medium``."
    return make


class Makers:
    """``TGeoManager``'s ``Make`` methods, one per shape, and one for an assembly of none."""

    def MakeVolumeAssembly(self, name: Any) -> TGeoVolumeAssembly:
        """A volume that is only what is put in it."""
        return TGeoVolumeAssembly(name)


for _name, _shape in MAKERS.items():
    setattr(Makers, _name, _maker(_name, _shape))
