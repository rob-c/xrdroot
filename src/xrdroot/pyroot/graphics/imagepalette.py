"""``TImagePalette``: what turns a picture's numbers into colours, and ROOT's ready-made ones.

A palette is a list of stops, each a place from 0 to 1 and a 16-bit colour; a number between
two stops has a colour between theirs. ``gHistImagePalette`` is the 50 colours histograms had
before ``gStyle`` had palettes, and ``gWebImagePalette`` the 216 a screen of 256 could show
without dithering, whose nearest colour to another is looked up and not searched for.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...palette import CHANNEL_ORDER
from ..core.objects import TObject
from .colors import color_object

__all__ = ["TImagePalette", "gHistImagePalette", "gWebImagePalette"]

#: What a 16-bit level of an opaque colour is, as ROOT's own palettes have it.
OPAQUE = 0xFF00
#: The 50 colours ``TStyle::SetPalette(0)`` sets, by ROOT's numbers for them.
OLD_COLOURS = (19, 18, 17, 16, 15, 14, 13, 12, 11, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 8,
               31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 9, 41, 42, 43, 44, 45, 47, 48, 49, 46, 50,
               2, 7, 6, 5, 4, 3, 112, 1)  # fmt: skip
#: The colours of ``TStyle::SetPalette(1)``, after the white its palette starts with.
RAINBOW = range(52, 101)
#: ``gHistImagePalette``'s red, green and blue: those colours as they once were.
HISTOGRAM = (
    (242, 229, 204, 178, 153, 127, 102, 76, 192, 204, 204, 193, 186, 178, 183, 173, 155, 135, 175,
     132, 89, 137, 130, 173, 122, 117, 104, 109, 124, 127, 170, 89, 211, 221, 188, 198, 191, 170,
     165, 147, 206, 211, 255, 0, 255, 255, 0, 0, 53, 0),
    (242, 229, 204, 178, 153, 127, 102, 76, 182, 198, 198, 191, 181, 165, 163, 153, 142, 102, 206,
     193, 211, 168, 158, 188, 142, 137, 130, 122, 153, 127, 165, 84, 206, 186, 158, 153, 130, 142,
     119, 104, 94, 89, 0, 255, 0, 255, 0, 255, 53, 0),
    (242, 229, 204, 178, 153, 127, 102, 76, 172, 170, 170, 168, 163, 150, 155, 140, 130, 86, 198,
     163, 84, 160, 140, 198, 153, 145, 150, 132, 209, 155, 191, 216, 135, 135, 130, 124, 119, 147,
     122, 112, 96, 84, 0, 255, 255, 0, 255, 0, 53, 0),
)  # fmt: skip
#: The levels of the web's palette, six to a channel.
WEB = np.arange(0, 256, 51)
#: The deep sea palette's places, and its red, green and blue.
DEEP_SEA = ((0.00, 0.34, 0.61, 0.84, 1.00), (0.00, 0.09, 0.18, 0.09, 0.00),
            (0.01, 0.02, 0.39, 0.68, 0.97), (0.17, 0.39, 0.62, 0.79, 0.97))  # fmt: skip
#: The palette of a picture given none: ``TAttImage``'s red, green and blue.
DEFAULT = (
    (0, 0, 0x7000, 0, 0, 0, 0xFFFF, 0xFFFF, 0x7000, 0x8000, 0xFFFF, 0xFFFF),
    (0, 0, 0, 0, 0xFFFF, 0xFFFF, 0xFFFF, 0, 0, 0x8000, 0xFFFF, 0xFFFF),
    (0, 0, 0x7000, 0xFFFF, 0xFFFF, 0, 0, 0, 0, 0xA000, 0xFFFF, 0xFFFF),
)


def _unset(count: int) -> dict[str, Any]:
    """The members of a palette of ``count`` stops, every one nought."""
    return {"fPoints": np.zeros(count), **{name: np.zeros(count, np.int64)
                                           for name in CHANNEL_ORDER}}  # fmt: skip


def _numbered(count: int, numbers: Any) -> dict[str, Any]:
    """The members of ``TImagePalette(count, numbers)``: the colours of those numbers, or with
    no ``numbers`` the palette ``count`` stands for."""
    if count <= 0:
        return _even([_levels(number) for number in OLD_COLOURS])
    if numbers is not None and not isinstance(numbers, int):  # a null pointer is nought
        return _even([_levels(int(number)) for number in list(numbers)[:count]])
    if count == 1:
        return _even([(0xFF00, 0xFF00, 0xFF00, 0), *(_levels(number) for number in RAINBOW)])
    return _unset(0) if count <= 50 else _deep_sea()


def _deep_sea() -> dict[str, Any]:
    places, *channels = np.array(DEEP_SEA, np.float32).astype(np.float64)
    levels = [(channel * 255).astype(np.int64) << 8 for channel in channels]
    return dict(zip(("fPoints", *CHANNEL_ORDER), (places, *levels, np.full(5, OPAQUE)),
                    strict=True))  # fmt: skip


def _levels(number: int) -> tuple[int, int, int, int]:
    """A numbered colour's levels, or those of one unseen where there is none of that number."""
    colour = color_object(number)
    if colour is None:
        return 0, 0, 0, 0
    red, green, blue = (int(level * 255) << 8 for level in
                        (colour.GetRed(), colour.GetGreen(), colour.GetBlue()))  # fmt: skip
    return red, green, blue, OPAQUE


def _even(levels: list[tuple[int, int, int, int]]) -> dict[str, Any]:
    """The members of a palette of these colours at even steps from nought."""
    channels = np.array(levels, np.int64).reshape(-1, 4).T
    return {"fPoints": np.arange(len(levels)) / max(len(levels), 1),
            **dict(zip(CHANNEL_ORDER, channels, strict=True))}  # fmt: skip


class TImagePalette(TObject):
    """``TImagePalette(n)`` has ``n`` stops yet to be set; ``(n, colours)`` the colours of those
    numbers, and without any ROOT's old ones (``n`` 0), its rainbow (1) or the deep sea."""

    def __init__(self, *args: Any) -> None:
        super().__init__()
        if len(args) == 2:
            made = _numbered(int(args[0]), args[1])
        elif args and isinstance(args[0], TImagePalette):
            made = {name: np.array(level) for name, level in args[0]._dict().items()}
        else:
            made = _unset(int(args[0]) if args else 0)
        self._set(**made)

    def _set(self, fPoints: Any, fColorRed: Any, fColorGreen: Any, fColorBlue: Any,
             fColorAlpha: Any) -> None:  # fmt: skip
        self.fPoints, self.fNumPoints = fPoints, len(fPoints)
        self.fColorRed, self.fColorGreen = fColorRed, fColorGreen
        self.fColorBlue, self.fColorAlpha = fColorBlue, fColorAlpha

    def _dict(self) -> dict[str, Any]:
        palette = {name: np.asarray(getattr(self, name), np.int64) for name in CHANNEL_ORDER}
        return {"fPoints": np.asarray(self.fPoints, np.float64), **palette}

    def FindColor(self, r: int, g: int, b: int) -> int:
        """The stop nearest to a colour, by the sum of how far apart their channels are."""
        return int(self.nearest(np.array([[int(r), int(g), int(b)]]))[0])

    def nearest(self, colours: Any) -> Any:
        """:meth:`FindColor` of each row of ``colours``."""
        kept = self._dict()
        stops = np.stack([(kept[name] & 0xFF00) >> 8 for name in CHANNEL_ORDER[:3]], axis=-1)
        apart = sum(np.abs(colours[:, at, None] - stops[None, :, at]) for at in range(3))
        return np.argmin(apart, axis=1)

    def GetRootColors(self) -> list[int]:
        """The numbers of ROOT's colours nearest to the stops, as ``gStyle`` takes a palette."""
        from .colors import TColor

        kept = self._dict()
        return [TColor.GetColor(*(int(kept[name][at]) >> 8 for name in CHANNEL_ORDER[:3]))
                for at in range(self.fNumPoints)]  # fmt: skip


class _Web(TImagePalette):
    """The 6 by 6 by 6 colours of the web, each colour's nearest the one no channel of which
    is over its own."""

    def nearest(self, colours: Any) -> Any:
        steps = np.searchsorted(WEB, colours, side="right") - 1
        return steps @ [36, 6, 1]


def _made(cls: type[TImagePalette], points: Any, channels: Any, alpha: int) -> TImagePalette:
    palette = cls(len(points))
    red, green, blue = (np.array(channel, np.int64) for channel in channels)
    palette._set(np.array(points, np.float64), red, green, blue, np.full(len(points), alpha))
    return palette


def default_palette() -> TImagePalette:
    """The palette of a picture given none: black to white through the rainbow."""
    places = [0.0, *(np.arange(10) / 9), 1.0]
    return _made(TImagePalette, places, DEFAULT, 0xFFFF)


gHistImagePalette = _made(TImagePalette, np.arange(50) / 50, np.array(HISTOGRAM) << 8, OPAQUE)
gWebImagePalette = _made(_Web, [0.0, *(np.arange(214) / 213), 1.0],
                         np.stack(np.meshgrid(WEB, WEB, WEB, indexing="ij")).reshape(3, -1) << 8,
                         0xFFFF)  # fmt: skip
