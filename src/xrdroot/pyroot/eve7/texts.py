"""``REveText``: a line of letters on the screen or in the world, in a frame.

A page draws the letters from a picture of the whole font, which ROOT's server renders with
OpenGL the first time the font is asked for - and stops the program there where it has no
OpenGL to do it with, as in batch mode. What is told of a text is only the font's name, so
xrdroot, which opens no page, tells it and makes no picture.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, ClassVar

from ...eve.algebra import single
from .base import accessors
from .element import live_manager
from .solids import REveShape
from .vectors import REveVector, triple

__all__ = ["REveText"]


@accessors(stamped=True, Text=str, Font=str, FontSize=single, FontHinting=single,
           ExtraBorder=single, Mode=int, TextColor=int)  # fmt: skip
class REveText(REveShape):
    """``REveText``: a text at a place on the screen, whose sides are 0 and 1 (mode 1), or
    where its matrix puts it in the world (mode 0)."""

    #: Where the fonts' pictures are looked for.
    sSdfFontDir: ClassVar[str] = "sdf-fonts/"

    def __init__(self, name: Any = "REveText", title: Any = "") -> None:
        super().__init__(name, title)
        self.fText, self.fFont = "<no-text>", "LiberationSans-Regular"
        self.fPosition = REveVector(0, 0, 0)
        self.fFontSize, self.fFontHinting = 80.0, 1.0
        self.fExtraBorder, self.fLineWidth = single(0.2), single(0.05)
        self.fMode, self.fTextColor = 1, 616
        self.fPickable = True

    def SetPosition(self, place: Any) -> None:
        self.fPosition = REveVector(*triple(place))

    def SetPosX(self, x: Any) -> None:
        self.fPosition.fX = single(x)
        self.StampObjProps()

    def SetPosY(self, y: Any) -> None:
        self.fPosition.fY = single(y)
        self.StampObjProps()

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        for name in ("fMode", "fFontSize", "fFont", "fFontHinting", "fExtraBorder", "fText",
                     "fTextColor"):  # fmt: skip
            core[name] = getattr(self, name)
        core.update(zip(("fPosX", "fPosY", "fPosZ"), triple(self.fPosition), strict=True))
        return size

    def BuildRenderData(self) -> None:
        """``BuildRenderData``: one corner at nothing, which is what ROOT sends; where the text
        is, is in what is told of it and in its matrix."""
        buffers = self._drawn_by("makeZText")
        if self.fMainTrans is not None:
            buffers.place(self.RefMainTrans().Array())
        buffers.add_vertices((0.0, 0.0, 0.0))

    # -- the fonts' pictures

    @staticmethod
    def SetSdfFontDir(directory: Any, require_write_access: Any = True) -> bool:
        """``SetSdfFontDir``: look for the fonts' pictures there; the directory is made where
        they are to be written to it."""
        if live_manager() is None:
            print("Error in <REveText::SetSdfFontDir>: REveManager needs to be initialized before "
                  "font setup can begin.", file=sys.stderr)  # fmt: skip
            return False
        if require_write_access:
            os.makedirs(str(directory), exist_ok=True)
        REveText.sSdfFontDir = str(directory)
        return True

    @staticmethod
    def AssertSdfFont(font: Any, source: Any) -> bool:
        """``AssertSdfFont``: is there a picture of the font? ROOT makes one of the TrueType
        file ``source`` where there is none; here there is only what ROOT has made before."""
        del source
        if (Path(REveText.sSdfFontDir) / f"{font}.js.gz").exists():
            return True
        print(f"Info in <REveText::AssertSdfFont>: no picture of the letters of '{font}' is made: "
              "a page in a browser draws texts from one, and xrdroot opens none",
              file=sys.stderr)  # fmt: skip
        return False
