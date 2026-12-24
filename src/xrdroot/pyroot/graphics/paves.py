"""Paves: ``TPave``, ``TPaveText``, ``TPaveLabel`` and ``TPaveStats``.

A pave is a box with a border and a shadow. Its corners are in the pad's
axes' units unless its option says ``NDC`` - ``"brNDC"`` - when they are
fractions of the pad; either way ROOT keeps both, ``fX1`` and ``fX1NDC``,
and so does this. A ``TPaveText`` stacks lines in it, each a ``TLatex``
whose size, font, colour and alignment are left at zero to take the
pave's.
"""

from __future__ import annotations

from typing import Any, ClassVar

from ...stdio import unflushed_call
from ..core.objects import Indent
from .drawn import Drawn
from .shapes import TLine
from .text import TLatex

__all__ = ["TDiamond", "TPave", "TPaveLabel", "TPaveStats", "TPaveText", "TPavesText"]

#: A pave's corners, in the axes' units and in the pad's fractions.
PAVE_FIELDS = {
    **dict.fromkeys(("X1", "Y1", "X2", "Y2"), float),
    **{f"{name}NDC": float for name in ("X1", "Y1", "X2", "Y2")},
    "BorderSize": int, "ShadowColor": int, "CornerRadius": float, "Name": str,
}  # fmt: skip


class TPave(Drawn):
    """A box with a border and a shadow on the sides its option names."""

    classname = "TPave"
    groups: ClassVar[tuple[str, ...]] = ("line", "fill")
    fields: ClassVar[dict[str, type]] = PAVE_FIELDS
    #: A pave holds its own name, so one made without corners says it has none: ROOT's
    #: ``TPave()`` answers ``""`` while ``TPave(x1, y1, x2, y2)`` names itself ``TPave``.
    keeps_name = True

    def __init__(
        self, x1: float = 0.0, y1: float = 0.0, x2: float = 0.0, y2: float = 0.0,
        bordersize: int = 4, option: str = "br",
    ) -> None:  # fmt: skip
        option = "brNDC" if option.upper() == "NDC" else str(option)
        (x1, x2), (y1, y2) = sorted((x1, x2)), sorted((y1, y2))  # TBox's: the corners in order
        super().__init__(
            fX1=float(x1), fY1=float(y1), fX2=float(x2), fY2=float(y2),
            fBorderSize=int(bordersize), fOption=option, fCornerRadius=0.0,
        )  # fmt: skip
        # ``SetName(ClassName())`` in ``TPave``'s constructor names every pave for the class
        # being built then - ``TPave`` - until it is named otherwise.
        self.members["fName"] = "TPave"
        self.members["fShadowColor"] = self.members["fLineColor"]
        ndc = "NDC" in option.upper()
        for name in ("X1", "Y1", "X2", "Y2"):
            self.members[f"f{name}NDC"] = self.members[f"f{name}"] if ndc else 0.0

    def SetOption(self, option: str = "br") -> None:
        self.members["fOption"] = str(option)

    @unflushed_call
    def ls(self, option: str = "") -> None:
        """``TPave::ls``: its class, its name and its corners in the axes' units."""
        del option
        corners = " ".join(f"{name}={self.members[f'f{name}']:f}" for name in ("Y1", "X2", "Y2"))
        print(f"{Indent.text()}OBJ: {self.ClassName()}\t{self.GetName()}  \t"
              f"X1= {self.members['fX1']:f} {corners}")  # fmt: skip

    def IsInside(self, x: float, y: float) -> bool:
        """``TBox::IsInside``, which a pave is: within its corners."""
        from .shapes import in_box

        return in_box(self.members, x, y)

    def DrawPave(self, x1: float, y1: float, x2: float, y2: float, bordersize: int = 4,
                 option: str = "br") -> Any:  # fmt: skip
        """``DrawPave``: a new pave drawn at those corners, with that border and option - in
        the default line and fill, as ROOT 6.40 draws it."""
        made = TPave(x1, y1, x2, y2, bordersize, option)
        made.Draw()
        return made

    def GetOption(self) -> str:
        return str(self.members["fOption"])

    def is_ndc(self) -> bool:
        """Whether its corners are fractions of the pad."""
        return "NDC" in self.GetOption().upper()

    def SetX1NDC(self, x1: float) -> None:
        self._corner("X1", x1)

    def SetY1NDC(self, y1: float) -> None:
        self._corner("Y1", y1)

    def SetX2NDC(self, x2: float) -> None:
        self._corner("X2", x2)

    def SetY2NDC(self, y2: float) -> None:
        self._corner("Y2", y2)

    def _corner(self, name: str, value: float) -> None:
        """A corner moved in the pad's fractions, which a pave placed so keeps as its place."""
        self.members[f"f{name}NDC"] = float(value)
        if self.is_ndc():
            self.members[f"f{name}"] = float(value)


    def note_painted(self, reach: tuple[float, float, float, float]) -> None:
        """Note the pad's range - its ends in its own units - as it paints this pave, which is
        when ROOT works out the corners a pave placed in fractions has in those units."""
        self.__dict__["_painted_in"] = reach

    def placed_as_made(self) -> None:
        """One read from a file that was written before it was painted: ROOT leaves the corners
        in fractions at nought until then, and takes them from the ones it was made with."""
        if self.is_ndc() and not self.members.get("fInit"):
            for name in ("X1", "Y1", "X2", "Y2"):
                self.members[f"f{name}NDC"] = self.members[f"f{name}"]

    def written_members(self) -> dict[str, float]:
        """What painting left in the members a file keeps: ``ConvertNDCtoPad``'s corners, for
        a pave placed in fractions that has been painted - and nothing for any other."""
        reach = self.__dict__.get("_painted_in")
        if reach is None or not self.is_ndc():
            return {}
        x1, y1, x2, y2 = reach
        made = {f"fX{n}": x1 + self.members[f"fX{n}NDC"] * (x2 - x1) for n in (1, 2)}
        made.update({f"fY{n}": y1 + self.members[f"fY{n}NDC"] * (y2 - y1) for n in (1, 2)})
        return {**made, "fInit": 1}


class TPaveText(TPave):
    """A pave of lines of text, stacked from the top."""

    classname = "TPaveText"
    groups: ClassVar[tuple[str, ...]] = ("line", "fill", "text")
    defaults: ClassVar[dict[str, Any]] = {"fTextAlign": 22, "fTextSize": 0.0, "fMargin": 0.05}

    def __init__(
        self, x1: float = 0.0, y1: float = 0.0, x2: float = 0.0, y2: float = 0.0,
        option: str = "br",
    ) -> None:  # fmt: skip
        super().__init__(x1, y1, x2, y2, 4, option)
        self.members["fLines"] = []
        self.members["fLabel"] = ""

    def AddText(self, *args: Any) -> TLatex:
        """A line of text, or ``(x, y, text)`` a line placed within the pave's own fractions."""
        x, y, text = (0.0, 0.0, args[0]) if len(args) == 1 else args
        line = TLatex(x, y, str(text))
        line.members.update(fTextAlign=0, fTextColor=0, fTextFont=0, fTextSize=0.0)
        self.members["fLines"].append(line)
        return line

    def ReadFile(self, filename: str, option: str = "", nlines: int = 50,
                 fromline: int = 0) -> None:
        """Read ROOT's annotated text files, retaining existing lines with ``+``."""
        from .pavefile import read_file

        read_file(self, filename, option, nlines, fromline)

    def AddLine(self, x1: float = 0.0, y1: float = 0.0, x2: float = 0.0, y2: float = 0.0) -> TLine:
        line = TLine(x1, y1, x2, y2)
        self.members["fLines"].append(line)
        return line

    def GetListOfLines(self) -> Any:
        """``GetListOfLines``: the pave's own lines, as a ``TList`` - a line taken out of it,
        or added to it, is out of or in the pave (hist060)."""
        from ..core.collections import TList

        listed = TList()
        listed._items = self.members["fLines"]
        return listed

    def GetSize(self) -> int:
        return len(self.members["fLines"])

    def GetLine(self, number: int) -> Any:
        lines = self.members["fLines"]
        return lines[number] if 0 <= number < len(lines) else None

    def GetLineWith(self, text: str) -> Any:
        return next((one for one in self.members["fLines"] if text in one.GetTitle()), None)

    def DeleteText(self) -> None:
        self.members["fLines"] = []

    def Clear(self, option: str = "") -> None:
        del option
        self.DeleteText()

    def SetLabel(self, label: str) -> None:
        self.members["fLabel"] = str(label)

    def SetMargin(self, margin: float = 0.05) -> None:
        self.members["fMargin"] = float(margin)

    def SetAllWith(self, text: str, option: str, value: float) -> None:
        """Every line holding ``text`` given a size (``"size"``) or a colour (``"color"``)."""
        member = {"size": "fTextSize", "color": "fTextColor", "font": "fTextFont"}
        for line in self.members["fLines"]:
            if text in line.GetTitle() and option.lower() in member:
                line.members[member[option.lower()]] = value


class TPaveLabel(TPave):
    """A pave of one label, in the middle of it."""

    classname = "TPaveLabel"
    groups: ClassVar[tuple[str, ...]] = ("line", "fill", "text")
    defaults: ClassVar[dict[str, Any]] = {"fTextAlign": 22, "fTextSize": 0.99}

    def __init__(
        self, x1: float = 0.0, y1: float = 0.0, x2: float = 0.0, y2: float = 0.0,
        label: str = "", option: str = "br",
    ) -> None:  # fmt: skip
        super().__init__(x1, y1, x2, y2, 3, option)
        self.members["fLabel"] = str(label)

    def SetLabel(self, label: str) -> None:
        self.members["fLabel"] = str(label)

    def GetLabel(self) -> str:
        return str(self.members["fLabel"])

    def DrawPaveLabel(
        self, x1: float, y1: float, x2: float, y2: float, label: str, option: str = ""
    ) -> Any:
        made = TPaveLabel(x1, y1, x2, y2, label, option or self.GetOption())
        for name, value in self.members.items():
            if name.startswith(("fText", "fFill", "fLine", "fBorder")):
                made.members[name] = value
        made.Draw()
        return made


class TPaveStats(TPaveText):
    """A histogram's stats box: what ``fOptStat`` and ``fOptFit`` ask to be said of it."""

    classname = "TPaveStats"
    fields: ClassVar[dict[str, type]] = {
        **PAVE_FIELDS, "OptStat": int, "OptFit": int, "StatFormat": str, "FitFormat": str,
    }  # fmt: skip

    def __init__(
        self, x1: float = 0.0, y1: float = 0.0, x2: float = 0.0, y2: float = 0.0,
        option: str = "brNDC",
    ) -> None:  # fmt: skip
        super().__init__(x1, y1, x2, y2, option)
        self.members.update(fName="stats", fOptStat=-1, fOptFit=-1)
        self.members.update(fStatFormat="6.4g", fFitFormat="5.4g", fTextAlign=12)
        #: What it describes.
        self.parent: Any = None

    def SetOptStat(self, stat: int = 1) -> None:
        self.members["fOptStat"] = int(stat)

    def SetOptFit(self, fit: int = 1) -> None:
        self.members["fOptFit"] = int(fit)

    def SetParent(self, parent: Any) -> None:
        self.parent = parent

    def GetParent(self) -> Any:
        return self.parent


class TPavesText(TPaveText):
    """``TPavesText(x1, y1, x2, y2, npaves, option)``: a pave of text on a stack of paves."""

    classname = "TPavesText"

    def __init__(self, x1: float = 0.0, y1: float = 0.0, x2: float = 0.0, y2: float = 0.0,
                 npaves: int = 5, option: str = "br") -> None:  # fmt: skip
        super().__init__(x1, y1, x2, y2, option)
        self.members["fNpaves"] = int(npaves)
        self.members["fBorderSize"] = 1

    def GetNpaves(self) -> int:
        return int(self.members["fNpaves"])

    def SetNpaves(self, npaves: int = 5) -> None:
        self.members["fNpaves"] = int(npaves)


class TDiamond(TPaveText):
    """``TDiamond(x1, y1, x2, y2)``: a pave of text drawn as a diamond in its box."""

    classname = "TDiamond"

    def __init__(self, x1: float = 0.0, y1: float = 0.0, x2: float = 0.0, y2: float = 0.0) -> None:
        super().__init__(x1, y1, x2, y2)

    def IsInside(self, x: float, y: float) -> bool:
        """``TDiamond::IsInside``: within the diamond, not merely its box."""
        m = self.members
        half_x, half_y = 0.5 * (m["fX2"] - m["fX1"]), 0.5 * (m["fY2"] - m["fY1"])
        across = abs(x - m["fX1"] - half_x) / half_x if half_x else 0.0
        up = abs(y - m["fY1"] - half_y) / half_y if half_y else 0.0
        return bool(across + up <= 1.0)
