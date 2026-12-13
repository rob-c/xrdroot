"""``TImage`` and ``TASImage``: a picture read, made from numbers, worked on, drawn and written.

ROOT's pictures are libAfterImage's, and so are these, through :mod:`pycanvas.picture`, which
does that library's arithmetic: what is done to a picture is in :mod:`.imageedit`, what is
drawn on one in :mod:`.imagedraw`, and here is what it is made of and how a pad shows it.

A picture made from numbers keeps them, the bottom row first, and is coloured by its palette,
which a pad draws beside it; anything that changes its pixels makes it a picture like another.
``GetArgbArray`` is the pixels themselves: what is written there is in the picture.
"""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np

from ...canvas.model import Primitive
from ...errors import UnsupportedFeatureError
from ...palette import colorize
from ..core.messages import message
from ..core.objects import TNamed
from ..core.paths import expanded
from . import imagefiles
from .imagedraw import ImageDrawing
from .imageedit import BLACK, ImageEditing
from .imagepalette import TImagePalette, default_palette, gWebImagePalette

__all__ = ["TASImage", "TAttImage", "TImage"]

#: The least side a picture opened in a canvas of its own gives the canvas, and what the
#: canvas's window has round the picture.
LEAST, BESIDE, ABOVE = 64, 4, 28


class TAttImage:
    """How a picture is drawn: its quality, whether in proportion, and its palette."""

    kImgDefault: ClassVar[int] = -1
    kImgPoor: ClassVar[int] = 0
    kImgFast: ClassVar[int] = 1
    kImgGood: ClassVar[int] = 2
    kImgBest: ClassVar[int] = 3

    def ResetAttImage(self, option: str = "") -> None:
        del option
        self._quality, self._compression, self._in_proportion = self.kImgPoor, 0, True
        self._palette = default_palette()

    def GetImageQuality(self) -> int:
        return self._quality

    def SetImageQuality(self, quality: int) -> None:
        self._quality = int(quality)

    def GetImageCompression(self) -> int:
        return self._compression

    def SetImageCompression(self, compression: int) -> None:
        self._compression = min(int(compression), 100)

    def GetConstRatio(self) -> bool:
        return self._in_proportion

    def SetConstRatio(self, in_proportion: bool = True) -> None:
        self._in_proportion = bool(in_proportion)

    def GetPalette(self) -> TImagePalette:
        return self._palette


class TASImage(ImageEditing, ImageDrawing, TAttImage, TNamed):
    """``TASImage()``, ``(file)``, ``(width, height)`` or ``(name, values, width, ...)``."""

    kXpm, kPng, kJpeg, kBmp, kGif, kTiff, kUnknown, kAnimGif = 0, 3, 4, 8, 11, 12, 17, 18

    def __init__(self, *args: Any) -> None:
        super().__init__("", "")
        self._picture: Any = None
        self._argb: Any = None
        self._values: Any = None
        self._has_opacity = self._editable = self._palette_shown = False
        self._as_it_is = True
        self._zoom = (0, 0, 0, 0)
        self._range = (0.0, 0.0)
        self._grey: Any = None
        self._is_grey = False
        self.ResetAttImage()
        if args and isinstance(args[0], (int, np.integer)):
            self._or_blank(int(args[0]) or 20, int(args[1]) or 20, BLACK)
        elif args and isinstance(args[0], TASImage):
            self._copied(args[0])
        elif len(args) > 2:
            self.SetImage(*args[1:])
            self.SetName(str(args[0]))
        elif args:
            self.SetName(str(args[0]))
            self.ReadImage(args[0])

    def _copied(self, other: TASImage) -> None:
        """What another has in it, its numbers too, zoomed as it is: not how it is drawn."""
        if not other.IsValid():
            return
        self._replace(other.rgba.copy(), opacity=other._has_opacity)
        self._zoom, self._values = other._zoom, other._values
        self._editable, self._is_grey = other._editable, other._is_grey

    def ClassName(self) -> str:
        return "TASImage"

    # -- its pixels --------------------------------------------------------------

    @property
    def rgba(self) -> Any:
        """The pixels from the top row down, each red, green, blue and opacity."""
        if self._argb is not None:
            height, width = self._picture.shape[:2]
            parts = self._argb.astype("<u4").view(np.uint8).reshape(height, width, 4)
            return parts[..., [2, 1, 0, 3]]
        return np.zeros((0, 0, 4), np.uint8) if self._picture is None else self._picture

    def _replace(self, rgba: Any, opacity: bool | None = None) -> None:
        """Another picture in this one's place, seen whole; ``opacity`` says whether that has
        an opacity of its own to be written with."""
        self._picture, self._argb, self._values = rgba, None, None
        self._has_opacity = self._has_opacity if opacity is None else opacity
        self._as_it_is = False
        self.UnZoom()

    def _touch(self, rgba: Any) -> None:
        """The same picture with other pixels, which are still where ``GetArgbArray`` said."""
        self._values = None
        if self._argb is None:
            self._picture = rgba
        else:
            self._argb[:] = _packed(rgba)

    def _none(self, where: str, why: str = "Image not initiated") -> bool:
        """Whether there is no picture, which ROOT says in words that differ from place to
        place."""
        if self._picture is None:
            message("Warning", f"TASImage::{where}", why)
        return self._picture is None

    def GetArgbArray(self) -> Any:
        """Each pixel as a whole number, opacity first: to be read, and written in place."""
        if self._none("GetArgbArray", "no image"):
            return None
        if self._argb is None:
            self._argb = _packed(self._picture)
        return self._argb

    def GetRgbaArray(self) -> Any:
        """A copy of each pixel as a whole number, opacity last."""
        if self._none("GetRgbaArray", "no image"):
            return None
        argb = _packed(self.rgba)
        return (argb << np.uint32(8)) | (argb >> np.uint32(24))

    def GetVecArray(self) -> Any:
        """The numbers it was made from, or ``None``."""
        return None if self._none("GetVecArray", "Bad Image") else self._values

    def GetArray(self, w: int = 0, h: int = 0, palette: Any = gWebImagePalette) -> Any:
        """The numbers it was made from, or one for each pixel: its nearest colour's place in
        the palette, or without one the colour itself as a share of white."""
        from ..vectors import TArrayD

        if self._none("GetArray", "Bad Image"):
            return None
        if self._values is not None:
            return TArrayD(self._values)
        width, height = int(w) or self.GetWidth(), int(h) or self.GetHeight()
        if (width, height) != (self.GetWidth(), self.GetHeight()):
            self.Scale(width, height)
        colours = self.rgba[::-1, :, :3].reshape(-1, 3).astype(np.int64)
        if not isinstance(palette, TImagePalette):
            return TArrayD(colours @ [1 << 16, 1 << 8, 1] / 0xFFFFFF)
        places = np.asarray(palette.fPoints, np.float64)
        return TArrayD(places[palette.nearest(colours)])

    def GetWidth(self) -> int:
        return int(self.rgba.shape[1])

    def GetHeight(self) -> int:
        return int(self.rgba.shape[0])

    def IsValid(self) -> bool:
        return self._picture is not None

    # -- what it is made from ----------------------------------------------------

    def SetImage(self, values: Any, width: int, *rest: Any) -> None:
        """``SetImage(values, width, palette)`` or ``(values, width, height, palette)``: a pixel
        from each number, the bottom row first."""
        wide, (tall, palette) = int(width), _shape(rest)
        flat = np.asarray(values, dtype=np.float64).reshape(-1)
        tall = len(flat) // wide if tall is None else tall
        self._set_palette(palette)
        self._colour(flat[: wide * tall].copy(), wide)
        self._zoom, self._palette_shown = (0, 0, wide, tall), True

    def _colour(self, values: Any, width: int) -> None:
        grid = values.reshape(-1, width)[::-1]
        self._replace(colorize(grid, self._palette._dict()), opacity=True)
        self._values, self._range = values, (float(values.min()), float(values.max()))

    def _set_palette(self, palette: Any) -> None:
        given = isinstance(palette, TImagePalette)
        self._palette = TImagePalette(palette) if given else default_palette()

    def SetPalette(self, palette: Any) -> None:
        """Another palette, which a picture made from numbers is coloured by at once."""
        self._set_palette(palette)
        if not self._none("SetPalette", "Image not valid") and self._values is not None:
            zoom = self._zoom
            self._colour(self._values, self.GetWidth())
            self._zoom = zoom

    def SetPaletteEnabled(self, on: bool = True) -> None:
        """Whether a pad draws the palette beside the picture, if it was made from numbers."""
        from .pads import current

        if self._picture is None:
            return
        if on and self._values is None:
            self.Vectorize()
        self._palette_shown = bool(on)
        pad = current()
        if on and pad is not None:
            _fit(pad)

    def IsPaletteEnabled(self) -> bool:
        return self._palette_shown

    def StartPaletteEditor(self) -> None:
        """Nothing but ROOT's complaints: the editor is a window, and there is no window."""
        if not self._none("StartPaletteEditor", "Image not valid") and self._values is None:
            message("Warning", "TASImage::StartPaletteEditor",
                    "palette can be modified only for data images")  # fmt: skip

    def ReadImage(self, name: Any, kind: int = 17) -> None:
        """The picture in a file, or none, and nothing said, if that cannot be read."""
        del kind
        path = expanded(name)
        rgba = imagefiles.read_file(path)
        if rgba is None:
            return
        self._replace(rgba, opacity=bool((rgba[..., 3] != 255).any()))
        self._editable = False
        self.SetName(path.rsplit("/", 1)[-1] + ".")

    def WriteImage(self, name: Any, kind: int = 17) -> None:
        """The picture written to a file, as its name's ending says: PNG, JPEG, GIF, XPM, BMP,
        TIFF, or one more frame of an animated GIF."""
        path = str(name or "")
        if self._picture is None:
            message("Error", "TASImage::WriteImage", "no image in memory. Draw something first")
        elif not path:
            message("Error", "TASImage::WriteImage", "no file name specified")
        else:
            wanted = imagefiles.kind_of(path, int(kind))
            if wanted is not None:
                imagefiles.write_file(path, self._written(), wanted, self._quality)

    def _written(self) -> Any:
        """The pixels as a file holds them: opaque, where the picture has no opacity but what
        was drawn on it left behind."""
        rgba = self.rgba.copy()
        if not self._has_opacity:
            rgba[..., 3] = 255
        return rgba

    def FromPad(self, pad: Any, x: int = 0, y: int = 0, w: int = 0, h: int = 0) -> None:
        """A picture of a pad as it is now, and named after it. The part of it asked for is
        ROOT's on a screen; in batch it paints the whole pad, as here."""
        del x, y, w, h
        if not pad:
            message("Error", "TASImage::FromPad", "pad cannot be 0")
            return
        from .output import pixels

        self.SetName(pad.GetName())
        self._replace(pixels(pad), opacity=False)

    # -- in a pad ----------------------------------------------------------------

    @property
    def _xrd(self) -> Any:
        """What a pad paints of this picture."""
        shown = self._values is not None and self._palette_shown
        members = {
            "fName": self.GetName(), "rgba": self.rgba, "fImageQuality": max(self._quality, 0),
            "fConstRatio": self._in_proportion, "as_it_is": self._as_it_is, "zoom": self._zoom,
            "palette": self._palette._dict() if shown else None,
            "fMinValue": self._range[0], "fMaxValue": self._range[1],
        }  # fmt: skip
        return Primitive("TASImage", members)

    def Draw(self, option: str = "") -> None:
        """In the current pad, whose units become the picture's, 0 to 1 each way; with ``N``,
        in a canvas of its own size. ``X`` fills the pad, ``T10,20,#rrggbb``
        tiles it, and ``Z`` draws the palette beside it, of a picture's own colours if need be."""
        from ..core import hooks

        if self._picture is None:
            message("Error", "TASImage::Draw", "no image set")
            return
        words = str(option).lower()
        pad = self._own_pad("n" in words)
        if "z" in words and not set("tx") & set(words):
            self.SetPaletteEnabled()
        if "x" in words:
            self._in_proportion = False
        else:
            _fit(pad)
        _clear_frame(pad)
        hooks.draw_hook(self, str(option))

    def _own_pad(self, wanted: bool) -> Any:
        """The current pad, or a canvas of the picture's size if one is ``wanted`` or there is
        no pad to draw in."""
        from .canvas import TCanvas
        from .pads import current

        pad = current()
        if pad is not None and pad.IsEditable() and not wanted:
            return pad
        width, height = self.GetWidth(), self.GetHeight()
        name = self.GetName().replace(".", "")
        # a narrow picture's canvas is given ROOT's "minus" width: one with no menu bar
        wide = width if width > LEAST else -LEAST
        return TCanvas(name, f"{name} ({width} x {height})", wide + BESIDE,
                       max(height, LEAST) + ABOVE)  # fmt: skip

    def SetEditable(self, on: bool = True) -> None:
        self._editable = bool(on)

    def IsEditable(self) -> bool:
        return self._editable

    def Clone(self, name: str = "") -> Any:
        """Another like it, zoomed as it is - but drawn as a new picture is, and without the
        numbers it was made from, of which ROOT copies only the colours."""
        if self._none("Clone"):
            return None
        made = TASImage()
        made.SetName(str(name))
        made._replace(self.rgba.copy(), opacity=self._has_opacity)
        made._zoom, made._as_it_is, made._range = self._zoom, self._as_it_is, self._range
        return made

    def ls(self, option: str = "") -> None:
        from ..core.objects import Indent

        del option
        print(f'{Indent.text()}TImage: "{self.GetName()}"')

    def GetPixmap(self) -> int:
        """``GetPixmap``: the picture as the window system has it, which is 0 where there is
        none: ROOT's answer in batch mode. ROOT stops altogether at a picture of nothing."""
        if not self.IsValid():
            raise ValueError("there is no picture to make a pixmap of: read one, or set one")
        return 0

    def GetMask(self) -> int:
        """``GetMask``: where it is not transparent, as the window system has it: 0 likewise."""
        if not self.IsValid():
            message("Warning", "TASImage::GetMask", "No image")
        return 0

    def __getattr__(self, name: str) -> Any:
        if name in LEFT_OUT:
            raise UnsupportedFeatureError(f"TASImage::{name} is not supported yet; a picture can "
                                          "be read, made from numbers or a pad, resized, cut, "
                                          "turned, merged, drawn on and written.")  # fmt: skip
        raise AttributeError(name)


#: What ``TASImage`` does in ROOT and not here, each refused by its name.
LEFT_OUT = frozenset({
    "Append", "Blur", "CopyArea", "CropPolygon", "CropSpans", "DrawCellArray", "DrawCircle",
    "DrawCubeBezier", "DrawDashLine", "DrawEllips", "DrawEllips2", "DrawFillArea",
    "DrawPolyLine", "DrawSegments", "DrawStraightEllips", "FillPolygon", "FillSpans",
    "FloodFill", "FromGLBuffer", "FromWindow", "GetImageBuffer", "GetPixels",
    "GetScanline", "PaintImage", "PolyPoint", "SetImageBuffer", "SetJpegDpi", "Slice",
})  # fmt: skip


class TImage(TASImage):
    """``TImage``: what ROOT makes a ``TASImage`` of, by ``Create`` and ``Open``."""

    @staticmethod
    def Create() -> TASImage:
        return TASImage()

    @staticmethod
    def Open(name: Any, *data: Any) -> TASImage:
        """The picture in a file - never null, if not always valid - or, named, the picture of
        ``values, width, ...`` as :meth:`TASImage.SetImage` takes them."""
        made = TASImage()
        if len(data) > 1:
            made.SetImage(*data)
            made.SetName(str(name))
        else:
            made.ReadImage(name)
        return made


def read(image: Any) -> TASImage:
    """The ``TASImage`` a file's picture is: its pixels, or its numbers and their palette."""
    made = TASImage()
    if image.values is None:
        made._replace(image.array, opacity=bool((image.array[..., 3] != 255).any()))
    else:
        palette = TImagePalette()
        palette._set(**image.palette)
        made.SetImage(image.values[::-1], image.width, palette)
    made.SetName(image.name)
    made._as_it_is = False
    return made


def _packed(rgba: Any) -> Any:
    """Pixels as whole numbers, a byte each of opacity, red, green and blue."""
    parts = np.ascontiguousarray(rgba[..., [2, 1, 0, 3]])
    return parts.view("<u4").reshape(-1).astype(np.uint32)


def _shape(rest: tuple[Any, ...]) -> tuple[int | None, Any]:
    """The height, if there is one, and the palette of what follows a width."""
    if rest and isinstance(rest[0], (int, float, np.number)):
        return int(rest[0]), rest[1] if len(rest) > 1 else None
    return None, rest[0] if rest else None


def _fit(pad: Any) -> None:
    """The pad's units made the picture's: 0 to 1 across its frame, and up it."""
    left, right = float(pad.GetLeftMargin()), float(pad.GetRightMargin())
    bottom, top = float(pad.GetBottomMargin()), float(pad.GetTopMargin())
    wide, tall = 1.0 - left - right, 1.0 - top - bottom
    pad.Range(-left / wide, -bottom / tall, 1 + right / wide, 1 + top / tall)
    pad.RangeAxis(0, 0, 1, 1)


def _clear_frame(pad: Any) -> None:
    """The pad's frame, drawn in the pad's own colour and so not seen."""
    frame = pad.GetFrame()
    frame.SetBorderMode(0)
    frame.SetFillColor(pad.GetFillColor())
    frame.SetLineColor(pad.GetFillColor())
    frame.Draw()
