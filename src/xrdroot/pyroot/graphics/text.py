"""Text, in ROOT's ``#`` mathematics or as it is, and axes drawn anywhere.

``TLatex`` and ``TText`` are a string at ``(x, y)`` - in the pad's axes'
units, or its fractions once ``SetNDC`` - and ``DrawLatex``/``DrawText``
draw a copy at a new place with a new string. ``TMathText`` takes real
LaTeX, which is drawn by matplotlib's mathtext as it is. ``TGaxis`` is a
graduated line of its own scale.
"""

from __future__ import annotations

from typing import Any, ClassVar

from .drawn import NDC_BIT, Drawn

__all__ = ["TPaletteAxis", "TGaxis", "TLatex", "TMathText", "TAnnotation", "TText"]


class TText(Drawn):
    """A string at ``(x, y)``, drawn as it is."""

    classname = "TText"
    groups: ClassVar[tuple[str, ...]] = ("text",)
    fields: ClassVar[dict[str, type]] = {"X": float, "Y": float}

    def __init__(self, x: float = 0.0, y: float = 0.0, text: str = "") -> None:
        super().__init__(fX=float(x), fY=float(y), fTitle=str(text))

    def SetText(self, x: float, y: float, text: str) -> None:
        self.members.update(fX=float(x), fY=float(y), fTitle=str(text))

    def Copy(self, other: Any) -> None:
        """``TText::Copy(other)``: copy text, position, and attributes into ``other``."""
        other.members.update(dict(self.members))

    def _draw_at(self, x: float, y: float, text: str, ndc: bool) -> Any:
        made = self.Clone()
        made.SetText(x, y, text)
        made.SetBit(NDC_BIT, ndc)
        made.Draw()
        return made

    def _draw_text(self, x: float, y: float, text: str, ndc: bool) -> Any:
        """``TText::DrawText``: a new ``TText`` - never a formula - in this one's text
        attributes."""
        made = TText(x, y, text)
        own = {name: value for name, value in self.members.items() if name.startswith("fText")}
        made.members.update(own)
        made.SetBit(NDC_BIT, ndc)
        made.Draw()
        return made

    def DrawText(self, x: float, y: float, text: str) -> Any:
        return self._draw_text(x, y, text, False)

    def DrawTextNDC(self, x: float, y: float, text: str) -> Any:
        return self._draw_text(x, y, text, True)

    def _paint_at(self, x: float, y: float, text: str, ndc: bool, **text_members: Any) -> None:
        """``PaintText``: ``text`` painted at ``(x, y)`` in this one's attributes - into what
        a ``TExec`` running is painting, or else onto the current pad."""
        from .texec import painted

        made = self.Clone()
        made.SetText(x, y, text)
        made.SetBit(NDC_BIT, ndc)
        made.members.update(text_members)
        if not painted(made):
            made.Draw()

    def PaintText(self, x: float, y: float, text: str) -> None:
        self._paint_at(x, y, str(text), False)

    def PaintTextNDC(self, u: float, v: float, text: str) -> None:
        self._paint_at(u, v, str(text), True)


class TLatex(TText):
    """A string at ``(x, y)``, with ROOT's ``#`` mathematics drawn."""

    classname = "TLatex"
    groups: ClassVar[tuple[str, ...]] = ("text", "line")
    defaults: ClassVar[dict[str, Any]] = {"fLineWidth": 2}

    def DrawLatex(self, x: float, y: float, text: str) -> Any:
        return self._draw_at(x, y, text, False)

    def DrawLatexNDC(self, x: float, y: float, text: str) -> Any:
        return self._draw_at(x, y, text, True)

    def PaintLatex(self, x: float, y: float, angle: float, size: float, text: str) -> None:
        """``PaintLatex``: ``text`` painted at ``(x, y)``, turned by ``angle``, at ``size``."""
        self._paint_at(x, y, str(text), False, fTextAngle=float(angle), fTextSize=float(size))


class TMathText(TText):
    """A string at ``(x, y)`` in LaTeX's own mathematics, ``\\alpha`` and all."""

    classname = "TMathText"

    def DrawMathText(self, x: float, y: float, text: str) -> Any:
        return self._draw_at(x, y, text, False)


class TGaxis(Drawn):
    """An axis from ``(xmin, ymin)`` to ``(xmax, ymax)``, graduated ``wmin`` to ``wmax``.

    A function's name in place of ``wmin`` and ``wmax`` graduates it over
    that function's range, if it is one this session has made.
    """

    classname = "TGaxis"
    groups: ClassVar[tuple[str, ...]] = ("line", "text")
    fields: ClassVar[dict[str, type]] = {
        "Wmin": float, "Wmax": float, "LabelSize": float, "LabelFont": int,
        "LabelColor": int, "LabelOffset": float, "TitleSize": float, "TitleOffset": float,
        "TickSize": float, "Ndiv": int, "Chopt": str, "MaxDigits": int, "GridLength": float,
        "X1": float, "Y1": float, "X2": float, "Y2": float, "TimeFormat": str,
    }  # fmt: skip

    def __init__(
        self, xmin: float = 0.0, ymin: float = 0.0, xmax: float = 1.0, ymax: float = 0.0,
        *scale: Any,
    ) -> None:  # fmt: skip
        by_function = bool(scale) and isinstance(scale[0], str)
        rest = list(scale[1:] if by_function else scale[2:])
        ndiv, chopt, gridlength = (rest + [510, "", 0.0][len(rest) :])[:3]
        super().__init__(
            fX1=float(xmin), fY1=float(ymin), fX2=float(xmax), fY2=float(ymax),
            fNdiv=int(ndiv), fChopt=str(chopt), fGridLength=float(gridlength),
            fLabelSize=0.04, fLabelFont=62, fLabelColor=1, fLabelOffset=0.005,
            fTitleSize=0.04, fTitleOffset=1.0, fTickSize=0.03, fMaxDigits=5,
            fFunctionName="", fWmin=0.0, fWmax=1.0,
        )  # fmt: skip
        if by_function:
            self._graduate_by(scale[0])
        elif scale:
            self.members.update(fWmin=float(scale[0]), fWmax=float(scale[1]))

    def _graduate_by(self, name: str) -> None:
        """The scale of the function named ``name``: its range."""
        from .pads import find_anywhere

        function = find_anywhere(name)
        low, high = getattr(getattr(function, "_xrd", function), "range", (0.0, 1.0))[:2]
        self.members.update(fFunctionName=name, fWmin=float(low), fWmax=float(high))

    def SetNdivisions(self, ndiv: int, optim: bool = True) -> None:
        del optim
        self.members["fNdiv"] = int(ndiv)

    def SetOption(self, chopt: str = "") -> None:
        self.members["fChopt"] = str(chopt)

    def ChangeLabel(
        self, labNum: int = 0, labAngle: float = -1.0, labSize: float = -1.0, labAlign: int = -1,
        labColor: int = -1, labFont: int = -1, labText: str = "",
    ) -> None:  # fmt: skip
        """``ChangeLabel``: one label restyled - a size of zero erases it - or, for ``0``, none.

        A second change of the same label replaces the first, as ROOT keeps one per number.
        """
        kept = [c for c in self.members.get("_changed_labels", []) if c[0] != int(labNum)]
        if int(labNum):
            kept.append((int(labNum), float(labAngle), float(labSize), int(labAlign),
                         int(labColor), int(labFont), str(labText)))  # fmt: skip
        self.members["_changed_labels"] = kept if int(labNum) else []

    def ChangeLabelByValue(
        self, labValue: float, labAngle: float = -1.0, labSize: float = -1.0, labAlign: int = -1,
        labColor: int = -1, labFont: int = -1, labText: str = "",
    ) -> None:  # fmt: skip
        """``ChangeLabelByValue``: the label of that value restyled, among the changes by
        number in the order made - numbered ``0``, the value after."""
        self.members.setdefault("_changed_labels", []).append(
            (0, float(labAngle), float(labSize), int(labAlign), int(labColor), int(labFont),
             str(labText), float(labValue)))  # fmt: skip

    def SetTitleFont(self, font: int) -> None:
        """``SetTitleFont``: the axis's text font - which ROOT's title is drawn in."""
        self.SetTextFont(font)

    def SetTitleColor(self, color: int) -> None:
        """``SetTitleColor``: the axis's text colour - which ROOT's title is drawn in."""
        self.SetTextColor(color)

    def SetTimeOffset(self, toffset: float, option: str = "local") -> None:
        """``SetTimeOffset``: the time a label of zero stands for, kept after ``%F`` in the
        format, as ``TAxis::SetTimeOffset`` keeps it."""
        held = str(self.members.get("fTimeFormat", "") or "")
        self.members["fTimeFormat"] = f"{held.split('%F')[0]}%F{toffset}"

    def CenterTitle(self, center: bool = True) -> None:
        chopt = str(self.members["fChopt"]).replace("C", "")
        self.members["fChopt"] = chopt + ("C" if center else "")

    def DrawAxis(
        self, xmin: float, ymin: float, xmax: float, ymax: float,
        wmin: float, wmax: float, ndiv: int = 510, chopt: str = "", gridlength: float = 0.0,
    ) -> Any:  # fmt: skip
        made = self.Clone()
        made.members.update(
            fX1=xmin, fY1=ymin, fX2=xmax, fY2=ymax, fWmin=wmin, fWmax=wmax,
            fNdiv=ndiv, fChopt=chopt, fGridLength=gridlength,
        )  # fmt: skip
        made.Draw()
        return made


class TAnnotation(TLatex):
    """ROOT's ``TAnnotation``: a ``TLatex`` that also carries the z of the point it names.

    Its header (``TAnnotation.h``) shows why the shape matters: it derives from ``TLatex``, not
    ``TText``, its constructor takes ``(x, y, z, text)``, and its one extra member is ``fZ``.
    There is no margin - an earlier guess at ``SetMargin`` is not ROOT's API.
    """

    classname = "TAnnotation"
    groups: ClassVar[tuple[str, ...]] = ("text",)
    fields: ClassVar[dict[str, type]] = {"X": float, "Y": float, "Z": float}

    def __init__(self, x: float = 0.0, y: float = 0.0, z: float = 0.0, text: str = "") -> None:
        super().__init__(x, y, text)
        self.members["fZ"] = float(z)

    def SetZ(self, z: float) -> None:
        self.members["fZ"] = float(z)

    def GetZ(self) -> float:
        return float(self.members["fZ"])

    def DrawAnnotation(self, x: float, y: float, z: float, text: str) -> Any:
        """``TAnnotation::DrawAnnotation``: a new annotation at a new point, drawn."""
        made = TAnnotation(x, y, z, text)
        own = {name: value for name, value in self.members.items() if name.startswith("fText")}
        made.members.update(own)
        made.Draw()
        return made


class TPaletteAxis(TGaxis):
    """``TPaletteAxis``: the colour bar beside a ``COLZ`` histogram.

    ROOT's own colour bar is an axis graduated over the histogram's z range, drawn where the
    macro puts it - ``new TPaletteAxis(4.05, -15, 4.5, 15, h)`` in ``hist022_TH2_palette`` - so
    it is a ``TGaxis`` that knows the histogram it graduates and re-graduates when handed
    another one.
    """

    classname = "TPaletteAxis"
    CLASS_TITLE = "palette axis"

    def __init__(self, x1: Any = 0.0, y1: Any = 0.0, x2: Any = 0.0, y2: Any = 0.0,
                 hist: Any = None, *rest: Any) -> None:  # fmt: skip
        self._hist = hist
        low, high = _z_range(hist)
        super().__init__(float(x1), float(y1), float(x2), float(y2), low, high, *rest)
        self.members.update(fHmin=low, fHmax=high)

    def GetHistogram(self) -> Any:
        """The histogram the bar graduates over."""
        return self._hist

    def SetHistogram(self, hist: Any) -> None:
        """Graduate the bar over another histogram, which is what ``SetHistogram`` means."""
        self._hist = hist
        low, high = _z_range(hist)
        self.members.update(fHmin=low, fHmax=high, fWmin=low, fWmax=high)

    def GetHmin(self) -> float:
        return float(self.members["fHmin"])

    def GetHmax(self) -> float:
        return float(self.members["fHmax"])


def _z_range(hist: Any) -> tuple[float, float]:
    """The z range a colour bar graduates over: the histogram's minimum and maximum."""
    if hist is None:
        return 0.0, 1.0
    low = float(hist.GetMinimum())
    high = float(hist.GetMaximum())
    return (low, high) if high > low else (low, low + 1.0)
