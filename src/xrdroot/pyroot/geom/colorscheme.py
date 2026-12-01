"""``TGeoColorScheme``: the colours and transparencies ``TGeoManager::DefaultColors`` gives.

ROOT 6.40 colours a geometry by what its volumes are made of: a material's name is
read for the kind of thing it is - copper, aluminium, steel, a laminate, a foam, a
gas - and given that kind's colour, and anything not recognised is coloured by its
atomic number. Gases are made 60% transparent. There are three sets of colours:
natural, flashy and high-contrast. This is that scheme, rule for rule and colour for
colour, with ROOT's hooks for a program's own rules.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

__all__ = ["EGeoColorSet", "TGeoColorScheme"]


class EGeoColorSet:
    """``EGeoColorSet``: natural colours, bright ones, or dark ones for a light background."""

    kNatural, kFlashy, kHighContrast = 0, 1, 2


# fmt: off
#: The kinds of material a name says, in the order ``ClassFromName`` asks, each with the
#: fragments of a name that say it. A fragment list of tuples needs all of the tuple.
KINDS: tuple[tuple[str, tuple[Any, ...]], ...] = (
    ("vacuum", ("vacuum",)), ("air", ("air",)),
    ("gas", ("c6f14", "cf4", "co2", "argon", "gas", "dead_")),
    ("tungsten", ("hmp_w", "tungsten", "_w_", "_w")),
    ("copper", ("hmp_cu", "copper", "_cu")),
    ("aluminium", ("hmp_al", "aluminium", "aluminum", "2219", "_al")),
    ("steel", ("steel", "stainless")),
    ("iron", ("cast_iron", "iron")),
    ("fr4", ("g10", "fr4", "textolit")),
    ("carbonfibre", ("carbon_fibre", "carbon_fiber")), ("epoxy", ("epoxy",)),
    ("boratedpe", (("borated", "polyethyl"), ("borated", "polyethylene"), ("borated", "pe"))),
    ("polyimide", ("polyimide", "kapton")), ("polyurethane", ("polyurethane",)),
    ("pvc", ("pvc",)), ("pe", ("polyethyl", "polyethylene")), ("nomex", ("nomex",)),
    ("tyvek", ("tyvek",)), ("foam", ("foam",)), ("rohacell", ("roha", "rohacell")),
    ("sio2", ("sio2", "quartz", "silica")), ("aln", ("aluminium_nitride", "aln")),
    ("ceramic", ("ceramic",)), ("cables", ("cables", "cable")),
    ("thermalscreen", ("thermalscreen", "thermal_screen", "thermal")),
)

#: Each kind's colour in each set, as ``(red, green, blue)`` out of 255; missing means none.
KIND_COLOURS: dict[int, dict[str, tuple[int, int, int]]] = {
    EGeoColorSet.kNatural: {
        "gas": (190, 230, 240), "air": (210, 210, 210), "vacuum": (230, 230, 230),
        "copper": (184, 115, 51), "aluminium": (190, 190, 195), "tungsten": (45, 45, 50),
        "steel": (120, 125, 135), "iron": (90, 95, 105), "fr4": (35, 115, 55),
        "carbonfibre": (35, 35, 38), "epoxy": (140, 95, 55), "pe": (220, 215, 205),
        "boratedpe": (215, 205, 185), "pvc": (200, 200, 205), "polyurethane": (230, 225, 185),
        "polyimide": (185, 140, 50), "nomex": (220, 185, 90), "tyvek": (235, 240, 245),
        "foam": (245, 245, 240), "rohacell": (245, 240, 235), "sio2": (230, 235, 240),
        "aln": (235, 235, 225), "ceramic": (225, 225, 220), "cables": (55, 55, 60),
        "thermalscreen": (195, 205, 215),
    },
    EGeoColorSet.kFlashy: {
        "gas": (120, 220, 255), "air": (170, 240, 255), "vacuum": (245, 245, 245),
        "copper": (255, 140, 60), "aluminium": (210, 210, 220), "tungsten": (80, 80, 90),
        "steel": (160, 160, 175), "iron": (130, 135, 150), "fr4": (0, 200, 70),
        "carbonfibre": (120, 120, 130), "epoxy": (255, 180, 80), "boratedpe": (255, 240, 160),
        "polyimide": (255, 200, 40), "tyvek": (230, 250, 255), "foam": (255, 230, 230),
        "rohacell": (230, 255, 230), "sio2": (210, 235, 255), "aln": (255, 255, 210),
        "cables": (255, 80, 80), "thermalscreen": (180, 220, 255),
    },
    EGeoColorSet.kHighContrast: {
        "gas": (20, 90, 110), "air": (70, 70, 75), "vacuum": (110, 110, 115),
        "copper": (110, 45, 10), "aluminium": (90, 95, 105), "tungsten": (30, 30, 35),
        "steel": (60, 65, 75), "iron": (50, 55, 65), "fr4": (10, 80, 30),
        "carbonfibre": (25, 25, 28), "epoxy": (85, 55, 25), "boratedpe": (110, 95, 55),
        "polyimide": (100, 70, 10), "tyvek": (80, 95, 110), "foam": (100, 80, 80),
        "rohacell": (85, 105, 85), "sio2": (70, 85, 100), "aln": (90, 90, 70),
        "cables": (80, 20, 20), "thermalscreen": (70, 85, 100),
    },
}

#: ``ColorForZ``: the highest ``Z`` of each band and its colour, by set; a ``None`` colour
#: is ROOT's ``kGray + 2``. Natural has a band of its own for copper, ``Z`` 29.
Z_BANDS: dict[int, tuple[tuple[int, Any], ...]] = {
    EGeoColorSet.kNatural: (
        (2, None), (6, (60, 60, 60)), (8, (90, 110, 130)), (10, (120, 140, 155)),
        (14, (40, 85, 170)), (16, (140, 160, 120)), (20, (175, 175, 175)),
        (26, (110, 120, 130)), (28, (95, 105, 115)), (29, (184, 115, 51)),
        (30, (150, 150, 155)), (35, (160, 130, 70)), (40, (140, 145, 150)),
        (50, (120, 125, 130)), (56, (105, 110, 120)), (74, (45, 45, 50)),
        (79, (130, 110, 30)), (82, (90, 80, 95)), (109, (80, 85, 90)),
    ),
    EGeoColorSet.kFlashy: (
        (2, (120, 220, 255)), (6, (255, 120, 220)), (10, (80, 140, 255)), (14, (80, 200, 255)),
        (20, (80, 240, 140)), (26, (255, 240, 100)), (30, (255, 170, 60)), (40, (255, 90, 90)),
        (56, (140, 255, 200)), (74, (200, 140, 255)), (109, (255, 160, 220)),
    ),
    EGeoColorSet.kHighContrast: (
        (2, (30, 30, 30)), (6, (70, 20, 20)), (10, (15, 45, 90)), (14, (10, 65, 120)),
        (20, (25, 80, 35)), (26, (90, 70, 15)), (30, (110, 45, 10)), (40, (110, 15, 35)),
        (56, (55, 20, 85)), (74, (35, 35, 45)), (109, (60, 50, 70)),
    ),
}
# fmt: on

#: ROOT's ``kGray``.
GRAY = 920


def _rgb(colour: tuple[int, int, int]) -> int:
    """``TColor::GetColor(r, g, b)``: the colour index of that colour, made if it is new."""
    from ..graphics.colors import TColor

    red, green, blue = colour
    return int(TColor.GetColor(red / 255.0, green / 255.0, blue / 255.0))


def _normal(name: str) -> str:
    """``Norm``: lower case, with dashes, spaces, dots, slashes and commas as underscores."""
    table = str.maketrans(dict.fromkeys("- ./\\,", "_"))
    return name.lower().translate(table)


def _says(name: str, fragment: Any) -> bool:
    if isinstance(fragment, tuple):
        return all(part in name for part in fragment)
    return fragment in name


def material_kind(material: Any) -> str | None:
    """``ClassFromName``: the kind of material a material's name says, or ``None``."""
    name = _normal(str(material.GetName())) if material is not None else ""
    for kind, fragments in KINDS:
        if kind == "iron" and "iridium" in name:
            continue
        if any(_says(name, fragment) for fragment in fragments):
            return kind
    return None


class TGeoColorScheme:
    """``TGeoColorScheme(set)``: a volume's colour and transparency, by its material."""

    classname = "TGeoColorScheme"

    def __init__(self, colour_set: int = EGeoColorSet.kNatural) -> None:
        self.fSet = int(colour_set)
        self._colour_hook: Callable[[Any], int] | None = None
        self._transparency_hook: Callable[[Any], int] | None = None
        self._z_hook: Callable[[int, int], int] | None = None

    def ClassName(self) -> str:
        return self.classname

    def GetSet(self) -> int:
        return self.fSet

    def SetSet(self, colour_set: int) -> None:
        self.fSet = int(colour_set)

    def SetColorHook(self, hook: Callable[[Any], int] | None) -> None:
        """A program's own colour for a volume, asked first; below 0 means "no opinion"."""
        self._colour_hook = hook

    def SetTransparencyHook(self, hook: Callable[[Any], int] | None) -> None:
        self._transparency_hook = hook

    def SetZFallbackHook(self, hook: Callable[[int, int], int] | None) -> None:
        self._z_hook = hook

    @staticmethod
    def GetMaterial(volume: Any) -> Any:
        """The volume's material, through its medium; ``None`` without one."""
        medium = volume.GetMedium() if volume is not None else None
        return medium.GetMaterial() if medium is not None else None

    def Color(self, volume: Any) -> int:
        """``Color(vol)``: the hook's colour, the material kind's, or the colour of its ``Z``;
        -1 when the volume has no material to colour it by."""
        if volume is None:
            return -1
        if self._colour_hook is not None:
            chosen = int(self._colour_hook(volume))
            if chosen >= 0:
                return chosen
        material = self.GetMaterial(volume)
        if material is None:
            return -1
        kind = material_kind(material)
        coloured = KIND_COLOURS[self.fSet].get(kind or "")
        if coloured is not None:
            return _rgb(coloured)
        return self.ColorForZ(int(material.GetZ()), self.fSet)

    def Transparency(self, volume: Any) -> int:
        """``Transparency(vol)``: the hook's, else 60 for a gas (density below 0.1), else -1."""
        if volume is None:
            return -1
        if self._transparency_hook is not None:
            chosen = int(self._transparency_hook(volume))
            if chosen >= 0:
                return min(chosen, 100)
        material = self.GetMaterial(volume)
        if material is None:
            return -1
        return 60 if material.GetDensity() < 0.1 else -1

    def ColorForZ(self, z: int, colour_set: int) -> int:
        """``ColorForZ``: the colour of the band ``z`` falls in."""
        if self._z_hook is not None:
            chosen = int(self._z_hook(int(z), int(colour_set)))
            if chosen >= 0:
                return chosen
        if z <= 0:
            return GRAY + 1
        # every set's last band reaches 109, which is as high as ROOT takes Z
        colour = next(colour for highest, colour in Z_BANDS[int(colour_set)]
                      if min(z, 109) <= highest)  # fmt: skip
        return GRAY + 2 if colour is None else _rgb(colour)
