"""``TColor``: the colours a session makes for itself, and the palettes it shades with.

Every colour in ROOT is a number into one table. The numbers a session
starts with are :mod:`xrdroot.plot.colors`' - ROOT's own table to the bit;
the ones a macro makes, by ``new TColor(index, r, g, b)``, by
``TColor::GetColor(r, g, b)`` or ``GetColor("#hex")`` or by laying a
gradient with ``CreateGradientColorTable``, go in :data:`MADE`, from
:func:`free_index` up, which is where ROOT's own go too. A pad drawn later
takes them all along, as a canvas ROOT saved carries its ``ListOfColors``.

A palette is a list of those numbers, lowest first: what ``COLZ`` shades a
histogram with. ``SetPalette`` chooses one of ROOT's by number (``kBird``,
57, is the default) or gives one of its own; the gradients here are the
stops ROOT's ``TColor::SetPalette`` lays each of its palettes between.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from ...plot.colors import COLORS

__all__ = [
    "PALETTE_NUMBERS",
    "TColor",
    "free_index",
    "gradient",
    "palette_indices",
    "rgb_of",
]

RGB = tuple[float, float, float]

#: The colours made in this session, by index: red, green and blue as fractions.
MADE: dict[int, RGB] = {}
#: The alpha of each colour made with one other than opaque.
ALPHA: dict[int, float] = {}
#: The ``TColor`` objects made, by index, so that ``gROOT->GetColor(n)`` finds them.
OBJECTS: dict[int, TColor] = {}
#: The palettes laid so far, by ROOT's number, so a second ``SetPalette`` reuses them.
LAID: dict[int, list[int]] = {}
#: ROOT's ``gLastDefinedColors`` as a session starts: what its authors took the making of
#: ROOT's own colours to count.
EXPECTED = 649
#: How far the count must have moved since ``TColor::DefinedColors`` last asked for it to say
#: that colours have been defined.
MANY = 50
#: The two counts of :data:`DEFINED` as a session starts. ROOT's own colours take its count
#: further than ``MANY`` past ``EXPECTED``, which is why the first asking of a session says
#: yes; by how much cannot be asked of ROOT and never shows, so this is the least that does.
STARTED = {"count": EXPECTED + MANY + 1, "asked": EXPECTED}
#: ROOT's ``gDefinedColors`` and ``gLastDefinedColors``: how many times a colour has been made
#: or had its RGB set, and that count when ``TColor::DefinedColors`` last asked - below zero
#: once it has been told to say yes always.
DEFINED = dict(STARTED)

#: ROOT's ``EColorPalette``: every palette a macro may ask for by name.
PALETTE_NUMBERS = {
    "kDeepSea": 51, "kGreyScale": 52, "kDarkBodyRadiator": 53, "kBlueYellow": 54,
    "kRainBow": 55, "kInvertedDarkBodyRadiator": 56, "kBird": 57, "kCubehelix": 58,
    "kGreenRedViolet": 59, "kBlueRedYellow": 60, "kOcean": 61, "kColorPrintableOnGrey": 62,
    "kAlpine": 63, "kAquamarine": 64, "kArmy": 65, "kAtlantic": 66, "kAurora": 67,
    "kAvocado": 68, "kBeach": 69, "kBlackBody": 70, "kBlueGreenYellow": 71,
    "kBrownCyan": 72, "kCMYK": 73, "kCandy": 74, "kCherry": 75, "kCoffee": 76,
    "kDarkRainBow": 77, "kDarkTerrain": 78, "kFall": 79, "kFruitPunch": 80, "kFuchsia": 81,
    "kGreyYellow": 82, "kGreenBrownTerrain": 83, "kGreenPink": 84, "kIsland": 85,
    "kLake": 86, "kLightTemperature": 87, "kLightTerrain": 88, "kMint": 89, "kNeon": 90,
    "kPastel": 91, "kPearl": 92, "kPigeon": 93, "kPlum": 94, "kRedBlue": 95, "kRose": 96,
    "kRust": 97, "kSandyTerrain": 98, "kSienna": 99, "kSolar": 100, "kSouthWest": 101,
    "kStarryNight": 102, "kSunset": 103, "kTemperatureMap": 104, "kThermometer": 105,
    "kValentine": 106, "kVisibleSpectrum": 107, "kWaterMelon": 108, "kCool": 109,
    "kCopper": 110, "kGistEarth": 111, "kViridis": 112, "kCividis": 113,
}  # fmt: skip

#: The nine stops every one of ROOT's own palettes is laid between.
STOPS = (0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)
#: ``TColor::SetPalette``'s red, green and blue at each stop, in 255ths, by number.
GRADIENTS: dict[int, tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]] = {
    51: ((0, 9, 13, 17, 24, 32, 27, 25, 29), (0, 0, 0, 2, 37, 74, 113, 160, 221),
         (28, 42, 59, 78, 98, 129, 154, 184, 221)),
    52: ((0, 32, 64, 96, 128, 160, 192, 224, 255),) * 3,
    53: ((0, 45, 99, 156, 212, 230, 237, 234, 242), (0, 0, 0, 45, 101, 168, 238, 238, 243),
         (0, 1, 1, 3, 9, 8, 11, 95, 230)),
    54: ((0, 22, 44, 68, 93, 124, 160, 192, 237), (0, 16, 41, 67, 93, 125, 162, 194, 241),
         (97, 100, 99, 99, 93, 68, 44, 26, 74)),
    55: ((0, 5, 15, 35, 102, 196, 208, 199, 110), (0, 48, 124, 192, 206, 226, 97, 16, 0),
         (99, 142, 198, 201, 90, 22, 13, 8, 2)),
    56: ((242, 234, 237, 230, 212, 156, 99, 45, 0), (243, 238, 238, 168, 101, 45, 0, 0, 0),
         (230, 95, 11, 8, 9, 3, 1, 1, 0)),
    57: ((53, 15, 20, 6, 46, 135, 208, 253, 249), (42, 91, 128, 163, 183, 191, 186, 200, 250),
         (134, 221, 213, 201, 163, 118, 89, 50, 13)),
    58: ((0, 24, 2, 54, 176, 236, 202, 194, 255), (0, 29, 92, 129, 117, 120, 176, 236, 255),
         (0, 68, 80, 34, 57, 172, 252, 245, 255)),
    59: ((13, 23, 25, 63, 76, 104, 137, 161, 206), (95, 67, 37, 21, 0, 12, 35, 52, 79),
         (4, 3, 2, 6, 11, 22, 49, 98, 208)),
    60: ((0, 61, 89, 122, 143, 160, 185, 204, 231), (0, 0, 0, 0, 14, 37, 72, 132, 235),
         (0, 140, 224, 144, 4, 5, 6, 9, 13)),
    112: ((26, 51, 43, 33, 28, 35, 74, 144, 246), (9, 24, 55, 87, 118, 150, 180, 200, 222),
          (30, 96, 112, 114, 112, 101, 72, 35, 0)),
}  # fmt: skip
#: The palette ``SetPalette(1)`` gives: ROOT's first, fifty colours from violet to red.
PRETTY = [*range(51, 100), 632]
#: The last colour ROOT makes when it starts - the last of ``kBird``'s, which it
#: lays at once - so that the first a macro makes is numbered as in ROOT.
BUILT_IN = 1178
#: How many colours one of ROOT's own palettes has.
PALETTE_SIZE = 255


def _hex_rgb(hexed: str) -> RGB:
    """``"#rrggbb"`` as three fractions."""
    return tuple(int(hexed[at : at + 2], 16) / 255 for at in (1, 3, 5))  # type: ignore[return-value]


def rgb_of(index: int) -> RGB:
    """The colour of ``index``: one made here, one of ROOT's own, or black."""
    if index in MADE:
        return MADE[index]
    return _hex_rgb(COLORS.get(int(index), "#000000"))


def free_index() -> int:
    """``TColor::GetFreeColorIndex``: the first index above every colour there is."""
    return max(BUILT_IN, max(MADE, default=0)) + 1


def _register(index: int, rgb: RGB, alpha: float = 1.0) -> int:
    MADE[index] = rgb
    if alpha != 1.0:
        ALPHA[index] = alpha
    return index


def gradient(
    stops: Sequence[float],
    red: Sequence[float],
    green: Sequence[float],
    blue: Sequence[float],
    count: int,
    alpha: float = 1.0,
) -> list[int]:
    """``TColor::CreateGradientColorTable``: ``count`` new colours laid between the stops.

    Between each two stops go as many colours as their share of ``count``,
    each a step of the straight line between the two, as ROOT lays them.
    """
    first = free_index()
    made: list[int] = []
    for at in range(1, len(stops)):
        between = math.floor(count * stops[at]) - math.floor(count * stops[at - 1])
        for step in range(between):
            channels = tuple(
                float(c[at - 1] + step * (c[at] - c[at - 1]) / between) for c in (red, green, blue)
            )
            made.append(_register(first + len(made), channels, alpha))  # type: ignore[arg-type]
    # ROOT makes these with the constructor that sets no RGB, which counts each one once.
    DEFINED["count"] += len(made)
    return made


def laid_at_start(shades: Sequence[RGB]) -> list[int]:
    """Colours ROOT has from the start of a session and this one makes when first asked for
    them - its default palette: in the table like any made, the last of those it is built
    with, and counted by nothing, since to ``TColor::DefinedColors`` they are not new."""
    first = BUILT_IN + 1 - len(shades)
    return [_register(first + at, shade) for at, shade in enumerate(shades)]


def transparent_palette(number: int, alpha: float) -> list[int]:
    """ROOT's palette ``number`` - ``kBird`` for one not among the gradients here - laid
    afresh in colours of opacity ``alpha``, as ``SetPalette(n, nullptr, alpha)`` lays it."""
    channels = GRADIENTS.get(number, GRADIENTS[57])
    red, green, blue = ([c / 255 for c in channel] for channel in channels)
    return gradient(STOPS, red, green, blue, PALETTE_SIZE, alpha)


def palette_indices(number: int) -> list[int] | None:
    """The colour indices of ROOT's palette ``number``, laid the first time it is asked for.

    ``None`` is the default, ``kBird``, which a pad shades with unless told
    otherwise; ``1`` is ROOT's first palette. A palette not among the
    gradients here is laid as ``kBird``.
    """
    if number == 1:
        return list(PRETTY)
    if number <= 0 or number == PALETTE_NUMBERS["kBird"]:
        return None
    if number not in LAID:
        red, green, blue = (
            [c / 255 for c in channel] for channel in GRADIENTS.get(number, GRADIENTS[57])
        )
        LAID[number] = gradient(STOPS, red, green, blue, PALETTE_SIZE)
    return list(LAID[number])


def _eighths(fraction: float) -> float:
    """A channel to the 255ths a screen of eight bits shows: ``Int_t(r * 255 + 0.5) / 255``."""
    return int(min(max(fraction, 0.0), 1.0) * 255 + 0.5) / 255


def _channel(value: Any) -> float:
    """A channel as a fraction, from a fraction or from an integer out of 255."""
    number = float(value)
    return number / 255 if isinstance(value, int) or number > 1 else number


#: ``TColor::GetColor``'s tolerance on a screen of eight bits a colour: a colour within one
#: 255th of another in each channel is that colour - ROOT's grey 18, 0.9, is ``#e6e6e6``.
THRESHOLD = 1.0 / 255.0


def _near(index: int, rgb: RGB) -> bool:
    return all(abs(have - want) <= THRESHOLD for have, want in zip(rgb_of(index), rgb, strict=True))


def _closest(rgb: RGB) -> int | None:
    """The first colour of the table within ``THRESHOLD`` of ``rgb``, or ``None``."""
    for index in sorted(set(COLORS) | set(MADE)):
        opaque = ALPHA.get(index, 1.0) == 1.0  # one made see-through is not this colour
        if opaque and _near(index, rgb):
            return index
    return None


def _get_color(*args: Any) -> int:
    """``TColor::GetColor``: the index of a colour, made if no colour is it yet.

    A fourth number is its opacity, which a colour already made must share
    to be the one found, as ROOT's search asks.
    """
    if len(args) == 1:
        return _get_hex_color(str(args[0]))
    if len(args) in (3, 4):
        rgb = (_channel(args[0]), _channel(args[1]), _channel(args[2]))
    else:
        raise TypeError(
            f"TColor::GetColor takes '#rrggbb', or red, green and blue and perhaps an opacity, "
            f"not {len(args)} arguments"
        )
    alpha = min(max(float(args[3]), 0.0), 1.0) if len(args) == 4 else 1.0
    found = _closest(rgb) if alpha == 1.0 else _closest_alpha(rgb, alpha)
    if found is not None:
        return found
    return TColor(free_index(), *rgb, a=alpha).GetNumber()


def _get_hex_color(text: str) -> int:
    """``#rrggbb``, or ``#rrggbbaa`` with an opacity in its last two digits."""
    if not text.startswith("#") or len(text) not in (7, 9):
        raise ValueError(f"a colour by name is '#rrggbb' or '#rrggbbaa', which {text!r} is not")
    if len(text) == 9:
        return _get_color(*_hex_rgb(text), int(text[7:], 16) / 255)
    return _get_color(*_hex_rgb(text))


def _closest_alpha(rgb: RGB, alpha: float) -> int | None:
    """A colour made with this opacity and within ``THRESHOLD`` of ``rgb``, or ``None``."""
    return next((index for index in sorted(MADE) if ALPHA.get(index) == alpha
                 and _near(index, rgb)), None)  # fmt: skip


class TColor:
    """A colour of the table, and ROOT's static functions over the whole table.

    >>> TColor.GetColor("#ff0000"), TColor.GetColor(255, 0, 0)
    (2, 2)
    """

    def ClassName(self) -> str:
        """``TColor``, which ROOT asks of anything it writes."""
        return "TColor"


    def __init__(
        self, index: int = -1, r: float = 0.0, g: float = 0.0, b: float = 0.0,
        name: str = "", a: float = 1.0,
    ) -> None:  # fmt: skip
        number = free_index() if index < 0 else int(index)
        self._number = number
        self._name = name or f"Color{number}"
        # ROOT counts a colour twice as it is made: once for its constructor, and once for
        # the SetRGB in it, which is all there is to making one over a colour there is.
        DEFINED["count"] += 1 if number in MADE or number in COLORS else 2
        _register(number, (float(r), float(g), float(b)), float(a))
        OBJECTS[number] = self

    # -- this colour -----------------------------------------------------------

    def GetNumber(self) -> int:
        return self._number

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        """``GetTitle``: ``#rrggbb``, which ROOT titles a colour with as its RGB is set."""
        return self.AsHexString()

    def GetRed(self) -> float:
        return rgb_of(self._number)[0]

    def GetGreen(self) -> float:
        return rgb_of(self._number)[1]

    def GetBlue(self) -> float:
        return rgb_of(self._number)[2]

    def GetAlpha(self) -> float:
        return ALPHA.get(self._number, 1.0)

    def SetRGB(self, r: float, g: float, b: float) -> None:
        DEFINED["count"] += 1
        _register(self._number, (float(r), float(g), float(b)), self.GetAlpha())

    def SetAlpha(self, a: float) -> None:
        ALPHA[self._number] = float(a)

    def AsHexString(self) -> str:
        """``#rrggbb``, each channel truncated as ROOT truncates it."""
        return "#" + "".join(f"{int(c * 255):02x}" for c in rgb_of(self._number))

    def __repr__(self) -> str:
        return f"<TColor {self._number} {self.AsHexString()}>"

    # -- the whole table --------------------------------------------------------

    @staticmethod
    def GetColor(*args: Any) -> int:
        """The index of a colour, by ``"#rrggbb"`` or red, green and blue, made if new.

        One number is a pixel of the screen's, whose colour the window system tells: with
        none, as in ROOT's batch mode, every pixel is black.
        """
        if len(args) == 1 and isinstance(args[0], int):
            return _get_color(0, 0, 0)
        if len(args) in (3, 4):  # ROOT's takes the channels to the 255ths it searches with
            args = (*(_eighths(_channel(c)) for c in args[:3]), *args[3:])
        return _get_color(*args)

    def GetPixel(self) -> int:
        """``GetPixel``: the screen's number for this colour, 0 where there is no screen."""
        return 0

    @staticmethod
    def Number2Pixel(index: int) -> int:
        """``Number2Pixel``: the screen's number for a colour's index, 0 without a screen."""
        del index
        return 0

    @staticmethod
    def RGB2Pixel(red: float, green: float, blue: float) -> int:
        """``RGB2Pixel``: the screen's number for a red, green and blue, 0 without a screen."""
        del red, green, blue
        return 0

    @staticmethod
    def GetFreeColorIndex() -> int:
        return free_index()

    @staticmethod
    def DefinedColors(set_always_on: int = 0) -> bool:
        """``TColor::DefinedColors``: whether colours have been defined since this was last
        asked - whether, as ROOT counts, one has been made or had its RGB set more than
        fifty times. ``1`` makes it say yes from then on, and ``-1`` ends that and counts
        from now.

        ROOT asks it as it writes a canvas, to leave the table of colours out of one drawn in
        ROOT's own, and telling it ``1`` is how a session has them written always. A canvas
        written here carries every colour the session made, so nothing here asks.
        """
        if set_always_on > 0:
            DEFINED["asked"] = -1
        elif set_always_on < 0:
            DEFINED["asked"] = DEFINED["count"]
        if DEFINED["asked"] < 0:
            return True
        changed = DEFINED["count"] - DEFINED["asked"] > MANY
        DEFINED["asked"] = DEFINED["count"]
        return changed

    @staticmethod
    def GetLinearGradient(angle: float, colors: Any, positions: Any = ()) -> int:
        """``GetLinearGradient(angle, colors[, positions])``: a new colour shading along
        ``angle`` degrees across whatever it fills; see :mod:`.gradients`."""
        from .gradients import linear_gradient

        return linear_gradient(angle, colors, positions)

    @staticmethod
    def GetRadialGradient(radius: float, colors: Any, positions: Any = ()) -> int:
        """``GetRadialGradient(r, colors[, positions])``: a new colour shading out from the
        middle of whatever it fills; see :mod:`.gradients`."""
        from .gradients import radial_gradient

        return radial_gradient(radius, colors, positions)

    @staticmethod
    def CreateGradientColorTable(
        number: int,
        stops: Sequence[float],
        red: Sequence[float],
        green: Sequence[float],
        blue: Sequence[float],
        ncolors: int,
        alpha: float = 1.0,
        setPalette: bool = True,
    ) -> int:
        """Lay ``ncolors`` colours between ``number`` stops; the first one's index.

        Unless told not to, the colours become the palette, as ROOT makes them.
        """
        made = gradient(stops[:number], red[:number], green[:number], blue[:number], ncolors, alpha)
        if setPalette:
            from .style import gStyle

            gStyle.SetPalette(len(made), made)
        return made[0]

    @staticmethod
    def GetColorBright(n: int) -> int:
        """A lighter version of colour ``n``, made the first time it is asked for."""
        return _get_color(*(min(1.0, c * 1.2 + 0.1) for c in rgb_of(n)))

    @staticmethod
    def GetColorDark(n: int) -> int:
        """A darker version of colour ``n``, made the first time it is asked for."""
        return _get_color(*(c * 0.7 for c in rgb_of(n)))

    @staticmethod
    def GetColorTransparent(n: int, a: float) -> int:
        """Colour ``n`` at opacity ``a``, as a colour of its own: the first there already is
        of that colour and that opacity, or else a new one."""
        wanted = rgb_of(n)
        for index in sorted({*COLORS, *MADE}):
            if ALPHA.get(index, 1.0) == a and rgb_of(index) == wanted:
                return int(index)
        return int(TColor(free_index(), *wanted, a=a).GetNumber())

    @staticmethod
    def SetPalette(ncolors: int, colors: Any = None, alpha: float = 1.0) -> None:
        from .style import gStyle

        gStyle.SetPalette(ncolors, colors, alpha)

    @staticmethod
    def GetPalette() -> list[int]:
        from .style import gStyle

        return list(gStyle.palette())

    @staticmethod
    def GetColorPalette(i: int) -> int:
        """``GetColorPalette(i)``: the palette's colour ``i``, as ``gStyle`` has it."""
        from .style import gStyle

        return int(gStyle.GetColorPalette(i))

    @staticmethod
    def GetNumberOfColors() -> int:
        from .style import gStyle

        return int(gStyle.GetNumberOfColors())

def color_object(index: Any) -> TColor | None:
    """``gROOT->GetColor(n)``: colour ``n`` as a ``TColor`` - one made, or one of ROOT's own -
    or ``None`` for an index no colour has."""
    number = int(index)
    if number not in OBJECTS and (number in MADE or number in COLORS):
        seen = TColor.__new__(TColor)
        seen._number, seen._name = number, f"Color{number}"
        OBJECTS[number] = seen
    return OBJECTS.get(number)


