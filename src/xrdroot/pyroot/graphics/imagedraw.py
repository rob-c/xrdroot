"""What is drawn on a ``TASImage``: lines, boxes and text, pixel by pixel.

ROOT draws on the pixels ``GetArgbArray`` gives, so a picture drawn on is the same picture and
the array still its own. A colour that is not opaque is laid over what is there.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ..core.messages import message
from .imageedit import BLACK, Colour, colour

__all__ = ["ImageDrawing"]

#: The face there is for each of ROOT's own font files, as ``fTextFont`` numbers them.
FACES = {
    "arial": 42, "arialbd": 62, "ariali": 52, "arialbi": 72, "times": 132, "timesbd": 22,
    "timesi": 12, "timesbi": 32, "cour": 82, "courbd": 102, "couri": 92, "courbi": 112,
    "freesans": 42, "freesansbold": 62, "freesansoblique": 52, "freesansboldoblique": 72,
    "freeserif": 132, "freeserifbold": 22, "freeserifitalic": 12, "freeserifbolditalic": 32,
    "freemono": 82, "freemonobold": 102, "freemonooblique": 92, "freemonoboldoblique": 112,
    "symbol": 122,
}  # fmt: skip


class ImageDrawing:
    """The operations that draw on the picture ``TASImage`` has."""

    _picture: Any
    rgba: Any
    _none: Any
    _touch: Any
    _or_blank: Any
    UnZoom: Any
    kPlain, kEmbossed, kSunken, kShadeAbove, kShadeBelow = range(5)
    kEmbossedThick, kSunkenThick, kOutlineAbove, kOutlineBelow, kOutlineFull = range(5, 10)

    def BeginPaint(self, fast: bool = True) -> None:
        """Nothing: the pixels can be drawn on at any time."""

    def EndPaint(self) -> None:
        self._none("EndPaint", "no image")

    def PutPixel(self, x: int, y: int, text: str = "#000000") -> None:
        if not self._none("PutPixel", "no image"):
            self._fill(colour(text), int(x), int(y), 1, 1)

    def _fill(self, shade: Colour, x: int, y: int, width: int, height: int) -> None:
        from ...canvas.picture import fill_rectangle

        rgba = self.rgba.copy()
        fill_rectangle(rgba, shade, x, y, width, height, over=True)
        self._touch(rgba)

    def FillRectangle(self, text: Any = None, x: int = 0, y: int = 0, width: int = 0,
                      height: int = 0) -> None:  # fmt: skip
        """A rectangle filled, a side of no length being one pixel; where there is no picture,
        one of that size and colour is made, 20 pixels a side not given."""
        none = self._picture is None
        size = int(width), int(height)
        if none:
            self._or_blank(size[0] or 20, size[1] or 20, BLACK)
        left, top = (0, 0) if none else (int(x), int(y))
        self._fill(colour(text), left, top, size[0] or 1, size[1] or 1)
        self.UnZoom()

    def DrawLine(self, x1: int, y1: int, x2: int, y2: int, text: str = "#000000",
                 thick: int = 1) -> None:  # fmt: skip
        from ...canvas.picture import draw_line

        if self._none("DrawLineInternal", "no image") or (x1, y1) == (x2, y2):
            return
        rgba = self.rgba.copy()
        draw_line(rgba, (int(x1), int(y1)), (int(x2), int(y2)), colour(text), int(thick))
        self._touch(rgba)

    def DrawRectangle(self, x: int, y: int, w: int, h: int, text: str = "#000000",
                      thick: int = 1) -> None:  # fmt: skip
        """A rectangle's four sides; where there is no picture, one filled with the colour."""
        if self._picture is None:
            self.FillRectangle(text, 0, 0, int(w) or 20, int(h) or 20)
            return
        right, bottom = int(x) + int(w), int(y) + int(h)
        left, top = int(x), int(y)
        self.DrawLine(left, top, right, top, text, thick)
        self.DrawLine(right, top, right, bottom, text, thick)
        self.DrawLine(left, bottom, right, bottom, text, thick)
        self.DrawLine(left, top, left, bottom, text, thick)
        self.UnZoom()

    def DrawBox(self, x1: int, y1: int, x2: int, y2: int, text: str = "#000000",
                thick: int = 1, mode: int = 0) -> None:  # fmt: skip
        """A box between two corners: its sides, or filled where ``mode`` is 1."""
        x, y = min(int(x1), int(x2)), min(int(y1), int(y2))
        w, h = abs(int(x2) - int(x1)), abs(int(y2) - int(y1))
        if self._picture is None:
            self.FillRectangle(text, 0, 0, x + (w or 20), y + (h or 20))
        elif not (w and h):
            self.DrawLine(int(x1), int(y1), int(x2), int(y2), text, 1)
        elif int(mode):
            self.FillRectangle(text, x, y, w, h)
        else:
            self.DrawRectangle(x, y, w, h, text, thick)

    def DrawCircle(self, x: int, y: int, r: int, text: str = "#000000",
                   thick: int = 1) -> None:  # fmt: skip
        """A circle centred at ``(x, y)``: filled for a negative ``thick``, an outline of that
        thickness otherwise, its colour laid over what is there."""
        if self._none("DrawCircle", "no image"):
            return
        from ...canvas.picture import fill_rectangle

        rgba = self.rgba.copy()
        shade = colour(text, BLACK)
        cx, cy, radius = int(x), int(y), abs(int(r))
        tall, wide = rgba.shape[:2]
        ys, xs = np.mgrid[0:tall, 0:wide]
        distance = (xs - cx) ** 2 + (ys - cy) ** 2
        if int(thick) < 0:
            inside = distance <= radius * radius
        else:
            half = max(int(thick), 1) / 2
            inside = (distance <= (radius + half) ** 2) & (distance > max(radius - half, 0) ** 2)
        for row in np.nonzero(inside.any(axis=1))[0]:
            runs = np.diff(np.concatenate(([0], inside[row].astype(np.int8), [0])))
            starts, stops = np.nonzero(runs == 1)[0], np.nonzero(runs == -1)[0]
            for start, stop in zip(starts, stops, strict=True):
                fill_rectangle(rgba, shade, int(start), int(row), int(stop - start), 1, over=True)
        self._touch(rgba)

    def DrawText(self, *args: Any) -> None:
        """``DrawText(x, y, text, size, colour, font, type, file, angle)``: text from a font's
        file, its top left corner at ``(x, y)``. ROOT draws a TrueType font's flat and in its
        one colour, whatever the ``type`` and the ``file`` of a texture."""
        from ...canvas.fonts import measure_em
        from ...canvas.picture import draw_text

        defaults: tuple[Any, ...] = (0, 0, "", 12, None, "fixed", 0, None, 0.0)
        x, y, text, size, shade, font, _, _, angle = args + defaults[len(args) :]
        if hasattr(x, "GetTitle") or angle:
            raise UnsupportedFeatureError("TASImage::DrawText is supported for a string written "
                                          "level, not for a TText or at an angle.")  # fmt: skip
        if self._none("DrawText", "no image"):
            return
        path = _font(str(font))
        if path is None:
            message("Warning", "TASImage::DrawText", "cannot find a font %s", str(font))
            return
        rgba = self.rgba.copy()
        ink = colour(shade, BLACK)
        draw_text(rgba, str(text), path, measure_em(float(size)), (int(x), int(y)), ink, _seen())
        self._touch(np.asarray(rgba))


def _font(name: str) -> str | None:
    """The file a font's name is: itself, if it is there; ROOT's own, where ROOT is; or the
    face there is here in place of ROOT's."""
    import os

    from ...canvas.fonts import face

    places = [name]
    if "ROOTSYS" in os.environ:
        places.append(os.path.join(os.environ["ROOTSYS"], "fonts", name))
    found = next((place for place in places if os.path.isfile(place)), None)
    if found is not None:
        return found
    number = FACES.get(os.path.splitext(os.path.basename(name))[0].lower())
    return None if number is None else face(number)


def _seen() -> tuple[int, int, int, int] | None:
    """The pixels of the current pad, which text is cut off outside of as if it were in it."""
    from .pads import current

    pad = current()
    if pad is None:
        return None
    return (int(pad.XtoAbsPixel(pad.GetX1())), int(pad.YtoAbsPixel(pad.GetY2())),
            int(pad.XtoAbsPixel(pad.GetX2())), int(pad.YtoAbsPixel(pad.GetY1())))  # fmt: skip
