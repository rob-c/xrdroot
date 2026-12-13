"""What ``TASImage`` does to a whole picture: sizes, turns, cuts, merges and recolours it.

Each makes a new picture of the old one, as ROOT does, so a pad shows it whole again and an
array of its pixels taken before is not its any more. Colours are written as libAfterImage
reads them: ``#rrggbb``, ``#aarrggbb`` or a name.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np

from ..core.messages import message
from ..core.refs import store
from .imagepalette import TImagePalette

__all__ = ["ImageEditing", "colour"]

Colour = tuple[int, int, int, int]
#: The most pixels a side of a picture resampled may have.
MOST = 30000
WHITE = (255, 255, 255, 255)
#: What a picture just made is until it is drawn on.
BLACK = (0, 0, 0, 255)


def colour(text: Any, otherwise: Colour = WHITE) -> Colour:
    """The colour written so, or ``otherwise`` for one that cannot be read."""
    from ...canvas.picture import colour_named

    return colour_named(str(text or "")) or otherwise


def _side(pixels: int) -> int:
    return min(max(int(pixels), 1), MOST)


class ImageEditing:
    """The operations that give ``TASImage`` another picture in place of the one it has."""

    _picture: Any
    _values: Any
    _palette: Any
    _range: tuple[float, float]
    _zoom: tuple[int, int, int, int]
    _as_it_is: bool
    _quality: int
    _grey: Any
    _is_grey: bool
    rgba: Any
    _none: Any
    _replace: Any
    GetWidth: Any
    GetHeight: Any

    def _level(self) -> int:
        """The quality the arithmetic is done at: ROOT's own, where its default is good."""
        return 2 if self._quality < 0 else self._quality

    # -- what part of it is shown ------------------------------------------------

    def Zoom(self, x: int, y: int, width: int, height: int) -> None:
        """Only the part ``width`` by ``height`` shown, its corner ``x`` from the left and ``y``
        from the bottom."""
        if self._none("Zoom", "Image not valid"):
            return
        whole = self.GetWidth(), self.GetHeight()
        wide, tall = (min(max(int(size), 1), side) for size, side in
                      zip((width, height), whole, strict=True))  # fmt: skip
        self._zoom = min(int(x), whole[0] - wide), min(int(y), whole[1] - tall), wide, tall
        self._as_it_is = False

    def UnZoom(self) -> None:
        if not self._none("UnZoom", "Image not valid"):
            self._zoom = (0, 0, self.GetWidth(), self.GetHeight())
            self._as_it_is = False

    def GetZoomPosition(self, x: Any, y: Any, width: Any, height: Any) -> None:
        """The part shown: its corner, from the left and the bottom, and its size."""
        for given, found in zip((x, y, width, height), self._zoom, strict=True):
            store(given, found)

    # -- its size and which way up it is -----------------------------------------

    def _resized(self, rgba: Any) -> None:
        """A picture of a size asked for, which a pad draws at that size the first time."""
        self._replace(rgba)
        self._as_it_is = True

    def Scale(self, width: int, height: int) -> None:
        from ...canvas.picture import scaled

        if not self._none("Scale"):
            self._resized(scaled(self.rgba, _side(width), _side(height), self._level()))

    def Tile(self, width: int, height: int) -> None:
        from ...canvas.picture import tiled

        if not self._none("Tile"):
            self._resized(tiled(self.rgba, _side(width), _side(height), quality=self._level()))

    def Crop(self, x: int = 0, y: int = 0, width: int = 0, height: int = 0) -> None:
        from ...canvas.picture import cropped

        if self._none("Crop", "No image"):
            return
        left, top = max(int(x), 0), max(int(y), 0)
        whole = self.GetWidth(), self.GetHeight()
        size = min(int(width), whole[0] - left), min(int(height), whole[1] - top)
        if size == whole:
            message("Warning", "TASImage::Crop", "input size larger than image")
            return
        self._resized(cropped(self.rgba, left, top, *size))

    def Pad(self, text: str = "#00FFFFFF", left: int = 0, right: int = 0, top: int = 0,
            bottom: int = 0) -> None:  # fmt: skip
        """A border of one colour round it, or round a white one if there is no picture."""
        self._or_blank(100, 100)
        rgba = self.rgba
        whole = np.empty((rgba.shape[0] + int(top) + int(bottom),
                          rgba.shape[1] + int(left) + int(right), 4), np.uint8)  # fmt: skip
        whole[:] = colour(text)
        whole[int(top) : int(top) + rgba.shape[0], int(left) : int(left) + rgba.shape[1]] = rgba
        self._replace(whole, opacity=True)
        self._as_it_is = True

    def _or_blank(self, width: int, height: int, fill: Colour = WHITE) -> None:
        """A picture of one colour, where there is none."""
        if self._picture is None:
            self._replace(np.full((height, width, 4), fill, np.uint8))

    def Flip(self, angle: int = 180) -> None:
        """Turned anticlockwise by a multiple of 90 degrees."""
        from ...canvas.picture import turned

        if not self._fixed("Flip", "flip does not work for data images"):
            self._replace(turned(self.rgba, int(angle) // 90))

    def Mirror(self, upside_down: bool = True) -> None:
        from ...canvas.picture import mirrored

        if not self._fixed("Mirror", "mirror does not work for data images"):
            self._replace(mirrored(self.rgba, bool(upside_down)))

    def _fixed(self, where: str, why: str) -> bool:
        """Whether there is nothing to turn, or numbers, whose rows are where they are."""
        if self._none(where, "Image not valid"):
            return True
        if self._values is not None:
            message("Warning", f"TASImage::{where}", why)
        return self._values is not None

    # -- its colours -------------------------------------------------------------

    def Merge(self, other: Any, way: str = "alphablend", x: int = 0, y: int = 0) -> None:
        """Another picture laid on this with its corner at ``(x, y)``, in one of the ways
        ``blend_scanlines`` has a name for; one that is not valid changes nothing seen."""
        from ...canvas.picture import laid_over, way_named

        if not other or self._none("Merge"):
            return
        named = way_named(str(way or "add")) or "alphablend"
        self._replace(laid_over(self.rgba, other.rgba, named, (int(x), int(y)), self._level()),
                      opacity=True)  # fmt: skip

    def HSV(self, hue: int = 0, radius: int = 360, turn: int = 0, saturation: int = 0,
            value: int = 0, x: int = 0, y: int = 0, width: int = 0,
            height: int = 0) -> None:  # fmt: skip
        """The colours within ``radius`` of ``hue`` turned, and made fuller and lighter: of the
        part asked for, which is all that is left."""
        from ...canvas.picture import BEST, recoloured

        left, top = (0, 0) if self._picture is None else (int(x), int(y))
        self._or_blank(int(width) or 20, int(height) or 20)
        if not (turn or saturation or value):
            message("Warning", "TASImage::HSV", "Failed to create rendered image")
            return
        wide, tall = int(width) or self.GetWidth(), int(height) or self.GetHeight()
        part = self.rgba[top : top + tall, left : left + wide]
        self._replace(recoloured(part, int(hue), int(radius), int(turn), int(saturation),
                                 int(value), BEST), opacity=True)  # fmt: skip

    def Gray(self, on: bool = True) -> None:
        """Its colours put away and its greys shown, or the colours brought back."""
        if self._is_grey == bool(on) or self._none("Gray") or (self._grey is None and not on):
            return
        other = _grey(self.rgba) if self._grey is None else self._grey
        self._grey, self._picture, self._argb = self.rgba, other, None
        self._is_grey = bool(on)

    def IsGray(self) -> bool:
        return self._is_grey

    def Vectorize(self, most: int = 256, dither: int = 4, threshold: int = 1) -> Any:
        """The picture made one of numbers: of ``most`` colours, each its number from 0 to 1
        and its stop in the palette. Its pixels stay as they were."""
        from ...canvas.picture import reduced

        self._or_blank(100, 100)
        few = reduced(self.rgba, int(most), min(int(dither), 7), int(threshold))
        colours = few.colours.astype(np.int64).reshape(-1, 3)
        places = _number(colours) if len(colours) else np.zeros(0)
        palette = TImagePalette(len(colours))
        palette.fPoints = places
        red, green, blue = (colours << 8).T
        palette.fColorRed, palette.fColorGreen, palette.fColorBlue = red, green, blue
        palette.fColorAlpha = np.full(len(colours), 0xFF00)
        shown = np.append(places, 0.0)[few.pixels][::-1].reshape(-1)
        self._palette, self._values = palette, shown
        self._range = float(shown.min()), float(shown.max())
        self.UnZoom()
        return shown

    # -- shapes shaded and laid on it --------------------------------------------

    def Gradient(self, angle: int = 0, colours: str = "#FFFFFF #000000", offsets: Any = None,
                 x: int = 0, y: int = 0, width: int = 0, height: int = 0) -> None:  # fmt: skip
        """Colours passing into one another across a rectangle, at an angle, laid on it. Where
        fewer than two can be read there is nothing to lay, though ROOT says it has used black."""
        from ...canvas.picture import laid_over

        if len(str(colours).split()) < 2:
            message("Warning", "TASImage::Gradient", "Failed to create gradient image")
            return
        stops = _stops(str(colours), str(offsets) if offsets else None)
        wide, tall = int(width) or self.GetWidth() or 20, int(height) or self.GetHeight() or 20
        made = _graded(stops, int(angle) % 360, wide, tall, self._level())
        if self._picture is None:
            self._picture, self._has_opacity = made, True
            return
        self._replace(laid_over(self.rgba, made, at=(int(x), int(y)), quality=self._level()),
                      opacity=True)  # fmt: skip

    _has_opacity: bool

    def Bevel(self, x: int = 0, y: int = 0, width: int = 0, height: int = 0,
              light: str = "#ffdddddd", dark: str = "#ff555555", thick: int = 1,
              pressed: bool = False) -> None:  # fmt: skip
        """A button's raised edge, or one pressed in, with its colours laid on the picture."""
        from ...canvas.picture import bevelled, laid_over

        left, top = (0, 0) if self._picture is None else (int(x), int(y))
        edge, fill = _edge(colour(light), colour(dark), int(thick), bool(pressed))
        self._or_blank(int(width) or 20, int(height) or 20, fill)
        wide, tall = int(width) or self.GetWidth(), int(height) or self.GetHeight()
        made = bevelled(fill, wide, tall, edge)
        self._replace(laid_over(self.rgba, made, at=(left, top), quality=self._level()),
                      opacity=True)  # fmt: skip


def _grey(rgba: Any) -> Any:
    """Each pixel's lightness for its colours, by the weights of a television's."""
    made = rgba.copy()
    made[..., :3] = (rgba[..., :3].astype(np.int64) @ [57, 181, 18] // 256)[..., None]
    return made


def _number(colours: Any) -> Any:
    """Where each colour is between 0 and 1: the first twelve of its channels' bits, taken in
    turn from the top, green's first."""
    found = np.zeros(len(colours), np.int64)
    for bit in range(7, 3, -1):
        for channel in (1, 2, 0):
            found = (found << 1) | ((colours[:, channel] >> bit) & 1)
    return found / 0x0FFF


def _stops(colours: str, offsets: str | None) -> list[tuple[float, Colour]]:
    """Each colour that can be read with its place: those given, or at even steps."""
    from ...canvas.picture import colour_named

    read: list[Colour] = []
    for word in re.finditer(r"\S+", colours):
        found = colour_named(word[0])
        if found is None:
            message("Warning", "TASImage::Gradient",
                    "Failed to parse color [%s] - defaulting to black",
                    colours[word.start() :])  # fmt: skip
        else:
            read.append(found)
    if offsets is None:
        return [(at / max(len(read) - 1, 1), shade) for at, shade in enumerate(read)]
    places = [float(word) for word in offsets.split()]
    return list(zip(places, read, strict=False))


def _graded(stops: list[tuple[float, Colour]], angle: int, wide: int, tall: int,
            level: int) -> Any:  # fmt: skip
    """A picture of colours passing into one another: nothing, where there is but one."""
    from ...canvas.picture import gradient

    if len(stops) < 2:
        return np.zeros((tall, wide, 4), np.uint8)
    way, backwards = _way(angle)
    if backwards:
        stops = [(1.0 - place, shade) for place, shade in stops[::-1]]
    return gradient(wide, tall, stops, way, level)


def _way(angle: int) -> tuple[str, bool]:
    """The way colours run at the eighth of a circle nearest an angle, and whether from the
    last to the first."""
    from ...canvas.picture import ACROSS, DOWN, FALLING, RISING

    eighth = int((angle + 22.5) // 45) % 8
    return (ACROSS, FALLING, DOWN, RISING)[eighth % 4], 3 <= eighth <= 6


def _edge(light: Colour, dark: Colour, thick: int, pressed: bool) -> tuple[Any, Colour]:
    """The edge of a button between two colours, and the colour it is filled with."""
    from ...canvas.picture import Bevel

    lit = tuple(min(max(level, 51) * 12 // 10, 255) for level in light)
    shaded = tuple(level >> 1 for level in dark)
    middle = tuple((one + other) * 8 // 10 & 0xFF for one, other in zip(light, dark, strict=True))
    fill = (*middle[:3], 255) if light[3] == dark[3] == 255 else middle
    sides = (dark, light, shaded, middle, lit) if pressed else (light, dark, lit, middle, shaded)
    return Bevel(*sides, thick, 2 + max(thick, 1)), fill  # type: ignore[arg-type,return-value]
