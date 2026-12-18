"""What ROOT adds to a pad when it paints it: the frame, the title, and stats boxes.

``THistPainter`` makes these from ``gStyle`` the first time a pad is
painted and keeps them, so a macro can ``Update`` and then find the stats
box to move it. :func:`decorate` does the same: the ``TFrame`` first, as
its pad's frame attributes say; after the histogram or graph whose frame
it is, a ``title`` pave where ``gStyle``'s title goes; after each
histogram shown with its statistics - and each fitted graph, with
``SetOptFit`` - a ``TPaveStats`` of the lines ``THistPainter::PaintStat``
writes, at ``gStyle``'s corner, as big as its lines need.
"""

from __future__ import annotations

import re
from typing import Any
from weakref import WeakSet

from ...canvas.frame import NO_TITLE
from ...canvas.model import lookup
from ...canvas.options import histogram_option
from ...graph import Graph
from ...hist import Histogram
from ..core.wrapping import unwrap, wrap
from .paletteaxis import TPaletteAxis
from .paves import TPaveStats, TPaveText
from .shapes import TWbox
from .style import gStyle

__all__ = ["TFrame", "decorate", "frame_of_pad"]

#: How much wider a stats box that describes a fit is, as ``PaintStat`` makes it.
FIT_WIDTH = 1.8
#: The words of a two-dimensional histogram's option that draw it in the palette's colours, and
#: those that put the palette beside it.
SHADED = frozenset({"COL", "COLZ", "CONT", "CONTZ", "LEGO", "SURF", "Z"})
SCALED = frozenset({"COLZ", "CONTZ", "Z"})
#: ``TH1::kUserContour``: the levels a histogram has are the user's.
USER_CONTOUR = 1 << 10
#: How wide ``PaintPalette`` makes a palette, and how far short of the pad's edge it stops one
#: that would leave it: fractions of the pad.
SCALE_WIDTH, SHORT = 0.05, 0.0005
#: What makes a title a formula for ``TLatex``, whose scripts are measured by their extents.
FORMULA = re.compile(r"[#^_{}@\\]")
#: How many pixels of leading ROOT's own bold face reaches above and below its glyphs that
#: the bold face installed here does not. ``PaintTitle`` measures a title with a bare
#: ``TLatex``, whose default font is 62 - bold Helvetica - and draws it in ``gStyle``'s
#: regular title font; where no TeX Gyre Heros is installed, the bold Arial that stands in
#: for it reports the plain title ``hpx.GetRMS():hprof.GetMean()`` two pixels shorter, and
#: the box's ``1.2`` turns the two into a title a tenth bigger - ROOT 6.40.04 draws it 264
#: pixels wide on a pad filling a 600x400 canvas, where Arial's ink alone gives 236.
TITLE_LEADING = 2


class TFrame(TWbox):
    """A pad's frame: the box its axes are drawn round, filled and outlined."""

    classname = "TFrame"

    def GetName(self) -> str:
        """Its class's name, as ROOT's answers: a pad finds its frame by ``"TFrame"``."""
        return self.classname


#: A frame's own members, and the pad's they are kept as.
FRAME_MEMBERS = {
    "fFillColor": "fFrameFillColor", "fFillStyle": "fFrameFillStyle",
    "fLineColor": "fFrameLineColor", "fLineWidth": "fFrameLineWidth",
    "fLineStyle": "fFrameLineStyle", "fBorderMode": "fFrameBorderMode",
    "fBorderSize": "fFrameBorderSize",
}  # fmt: skip


def frame_of_pad(pad: Any) -> TFrame:
    """The pad's ``TFrame``, made from its frame attributes the first time it is asked for."""
    if "TFrame" not in pad.made:
        frame = TFrame()
        for own, kept in FRAME_MEMBERS.items():
            frame.members[own] = pad.members[kept]
        pad.made["TFrame"] = frame
    found: TFrame = pad.made["TFrame"]
    return found


def decorate(pad: Any, drawn: list[tuple[Any, str]], found: Any) -> list[tuple[Any, str]]:
    """``drawn`` with the frame, title and stats boxes painting the pad adds, in their places
    - in a pad with nothing to frame (every histogram drawn ``same``), the stats boxes alone,
    as ``sames`` asks for them all the same."""
    from .snapshot import primitive

    made: list[tuple[Any, str]] = [] if found is None else [(primitive(frame_of_pad(pad)), "")]
    for obj, option in drawn:
        made.append((obj, option))
        if found is not None and obj is found[0]:
            made += [(primitive(one), "") for one in _title(pad, obj)]
        made += [(primitive(one), "") for one in _scale(pad, obj, option)]
        made += [(primitive(one), "") for one in _stats(pad, obj, option)]
    return made


def _scale(pad: Any, obj: Any, option: str) -> list[TPaletteAxis]:
    """The ``palette`` of a two-dimensional histogram drawn in colours with ``Z``, if it is.

    ``PaintPalette`` makes one the first time, beside the frame as it is then, and keeps it
    first among the histogram's functions: a macro's own put there before is drawn instead,
    and one moved stays where it was moved. The histogram is given ``gStyle``'s number of
    levels as it is painted too, unless it was given its own; and without a ``Z`` a palette
    it was drawn with before goes.
    """
    if not isinstance(obj, Histogram) or len(obj.axes) != 2:
        return []
    words, hist = histogram_option(option), wrap(obj)
    if words & SHADED and not hist.TestBit(USER_CONTOUR):
        hist.SetContour(hist.GetContour() or gStyle.GetNumberContours())
    palette = _held_scale(pad, hist, bool(words & SHADED and words & SCALED))
    return [palette] if isinstance(palette, TPaletteAxis) else []


def _held_scale(pad: Any, hist: Any, wanted: bool) -> Any:
    """The histogram's own ``palette``, made if it has none, in its place on the pad - or taken
    from it, unless it is ``wanted``."""
    held = hist.GetListOfFunctions()
    palette = held.FindObject("palette")
    if not wanted:
        if palette is not None:
            held.Remove(palette)
        return None
    if palette is None:
        palette = _new_scale(pad, hist)
        held.AddFirst(palette)
    _place(pad, palette)
    return palette


def _new_scale(pad: Any, hist: Any) -> TPaletteAxis:
    """A palette where ``PaintPalette`` puts one: from a tenth of a twentieth of the pad right
    of the frame to a twentieth, and as tall as it."""
    from .snapshot import frame_of

    _x1, y1, x2, y2 = frame_of(pad)
    width = (x2 - _x1) / _inside(pad)[2]  # the pad's, in the frame's units
    share = float(pad.members["fRightMargin"])
    end = x2 + SCALE_WIDTH * width if share >= SCALE_WIDTH else x2 + (share - SHORT) * width
    return TPaletteAxis(x2 + 0.1 * SCALE_WIDTH * width, y1, end, y2, hist)


def _inside(pad: Any) -> tuple[float, float, float, float]:
    """The frame in the pad's fractions: its left and bottom, its width and its height."""
    left, right, bottom, top = (
        float(pad.members[f"f{side}Margin"]) for side in ("Left", "Right", "Bottom", "Top")
    )
    return left, bottom, 1 - left - right, 1 - bottom - top


def _place(pad: Any, palette: Any) -> None:
    """``TPave::ConvertNDCtoPad``: where a pave placed in the axes' units is in fractions of
    the pad, worked out the first time it is painted and kept from then on."""
    from .snapshot import frame_of

    if palette.members.get("fInit", 1):
        return
    palette.members["fInit"] = 1
    x1, y1, x2, y2 = frame_of(pad)
    left, bottom, wide, high = _inside(pad)
    for end in "12":
        x, y = palette.members[f"fX{end}"], palette.members[f"fY{end}"]
        palette.members[f"fX{end}NDC"] = left + (x - x1) / (x2 - x1) * wide
        palette.members[f"fY{end}NDC"] = bottom + (y - y1) / (y2 - y1) * high


#: The macros' own ``title`` paves a pad has painted, by then placed in fractions of it.
PLACED: WeakSet[TPaveText] = WeakSet()


def _retitled(pave: TPaveText, title: str, width: float) -> None:
    """A macro's own ``title`` pave given the title that is painted, in its first line and as
    wide as that needs - or, the first time, as wide as it was made, since ROOT works out where
    a pave is only as it paints it. One with no line stays empty: a pad drawn without a title."""
    line = pave.GetLine(0)
    if line is not None and line.GetTitle() != title:
        line.SetTitle(title)
        if pave in PLACED:
            pave.SetX2NDC(pave.GetX1NDC() + width)
    PLACED.add(pave)


def _own_title(pad: Any) -> TPaveText | None:
    """The ``title`` pave a macro drew in the pad itself, if there is one."""
    return next((one for one, _ in pad.primitives
                 if isinstance(one, TPaveText) and one.GetName() == "title"), None)  # fmt: skip


def _untitled(pad: Any, obj: Any) -> None:
    """A pad painted with no title: what it had is gone, and a macro's own pave as well - but
    not where it is the histogram that is told to have none."""
    pad.made.pop("title", None)
    if not int(lookup(obj, "fBits", 0) or 0) & NO_TITLE:
        own = _own_title(pad)
        pad.primitives[:] = [pair for pair in pad.primitives if own is None or pair[0] is not own]


def _title(pad: Any, obj: Any) -> list[TPaveText]:
    """The ``title`` pave ``gStyle`` puts at the top of a pad, if it asks for one and the
    macro drew none of its own."""
    title = str(getattr(obj, "title", "") or "").split(";")[0]
    if not gStyle.GetOptTitle() or not title or int(lookup(obj, "fBits", 0) or 0) & NO_TITLE:
        _untitled(pad, obj)
        return []
    height, width = _title_size(pad, title)
    own = _own_title(pad)
    if own is not None:
        _retitled(own, title, width)
        return []
    x1, y1 = _aligned(gStyle.GetTitleX(), gStyle.GetTitleY(), width, height)
    pave = TPaveText(x1, y1, x1 + width, y1 + height, "blNDC")
    pave.members.update(
        fName="title", fBorderSize=gStyle.GetTitleBorderSize(),
        fFillColor=gStyle.GetTitleFillColor(), fFillStyle=gStyle.GetTitleStyle(),
        fTextFont=gStyle.GetTitleFont(""), fTextSize=0.0, fTextColor=gStyle.GetTitleTextColor(),
        fTextAlign=22,
    )  # fmt: skip
    pave.AddText(title)
    if "title" not in pad.made:
        pad.titled = len(pad.primitives)
    pad.made["title"] = pave
    return [pave]


def _title_size(pad: Any, title: str) -> tuple[float, float]:
    """``THistPainter::PaintTitle``'s box: ``gStyle``'s, or as tall and wide as the title in
    ``gStyle``'s text font.

    The height is ``TLatex::GetYsize``'s, the font's ascent and descent rather than the
    ink, which is why a title is a size bigger than its glyphs alone would make it.
    """
    from ...canvas.latex import formula_form

    height = gStyle.GetTitleH()
    if height <= 0:
        size = gStyle.GetTitleFontSize()
        if gStyle.GetTitleFont("") % 10 == 3:
            size /= max(_pad_pixels(pad))
        height = 1.1 * size
    height = height if height > 0 else 0.05
    width = gStyle.GetTitleW()
    if width > 0:
        return height, width
    wide, high = _pad_pixels(pad)
    whole = (round(wide), round(high))
    form = formula_form(title, height, int(gStyle.GetTextFont()), whole, min(wide, high))
    height = max(height, 1.2 * (form.height + _leading(pad, title, form, wide)) / high)
    return height, min(0.7, 0.02 + form.width / wide)


def _leading(pad: Any, title: str, form: Any, wide: float) -> float:
    """The pixels of a title's box that our bold face leaves out, where ROOT counts them.

    ROOT measures with a bare ``TLatex`` - bold font 62 - and the workbench substitutes
    Arial Bold for ROOT's TeX Gyre Heros Bold. The two agree for a formula, whose scripts
    reach above and below any plain line, and for a title whose box ``PaintTitle`` clamps
    to ``0.7`` of the pad, which ROOT then measures and draws at a size of its own; they
    differ by two pixels for a plain title that fits its box, which ROOT draws 264 pixels
    wide on a pad filling a 600x400 canvas where Arial's ink gives 236. A divided pad's
    title is ``0.85 * 1.1 * 0.05`` of its height and needs none of it either.
    """
    if not _fills_canvas(pad) or FORMULA.search(title):
        return 0.0
    if 0.02 + form.width / wide >= 0.7:
        return 0.0
    return float(TITLE_LEADING)


def _fills_canvas(pad: Any) -> bool:
    """Whether the pad is the canvas' own, rather than one divided out of it."""
    return all(
        float(pad.members[member]) == edge
        for member, edge in (("fXlowNDC", 0.0), ("fYlowNDC", 0.0), ("fWNDC", 1.0), ("fHNDC", 1.0))
    )


def _pad_pixels(pad: Any) -> tuple[float, float]:
    """How wide and tall a pad is in its canvas's pixels."""
    canvas = pad.GetCanvas()
    wide = float(canvas.members.get("fCw", 700)) * _fraction(pad, "fWNDC")
    high = float(canvas.members.get("fCh", 500)) * _fraction(pad, "fHNDC")
    return wide, high


def _fraction(pad: Any, member: str) -> float:
    """How much of its canvas a pad is, across or down, however deep it is."""
    share = 1.0
    while pad.mother is not None:
        share *= float(pad.members[member])
        pad = pad.mother
    return share


def _aligned(x: float, y: float, width: float, height: float) -> tuple[float, float]:
    """The bottom left corner of a box ``TitleAlign`` puts at ``(x, y)``."""
    align = int(gStyle.GetTitleAlign())
    across = {1: 0.0, 2: 0.5, 3: 1.0}.get(align // 10, 0.0)
    down = {1: 0.0, 2: 0.5, 3: 1.0}.get(align % 10, 1.0)
    return x - across * width, y - down * height


def _options(pave: Any) -> tuple[int, int]:
    """The ``fOptStat`` and ``fOptFit`` a box says: its own, or ``gStyle``'s - but a box goes,
    whatever it says, once ``gStyle`` asks for nothing."""
    stat, fit = int(gStyle.GetOptStat()), int(gStyle.GetOptFit())
    if pave is not None and (stat or not isinstance(unwrap(pave.GetParent()), Histogram)):
        own, told = int(pave.members["fOptStat"]), int(pave.members["fOptFit"])
        stat, fit = own if own >= 0 else stat, told if told >= 0 else fit
    return (1111 if stat == 1 else stat), (111 if fit == 1 else fit)


def _stats(pad: Any, obj: Any, option: str) -> list[TPaveStats]:
    """The stats box of ``obj``, if it has one drawn with ``option``.

    The box is the first one in the histogram's list of functions, where ROOT's
    painter looks for it, puts it and a macro finds it (``FindObject("stats")``):
    the one taken out of the list is made again, as ``gStyle`` then says. One a
    histogram has but is not to write - drawn ``SAME``, or renamed and edited by
    hand before ``SetStats(0)`` (hist060) - stays drawn as it is.
    """
    made, owner = f"stats{id(obj)}", wrap(obj)  # kept by its box, until this has another
    pad.made.pop(made, None)
    extras = getattr(owner, "__dict__", {}).setdefault("_extras", [])
    kept = next((one for one in extras if isinstance(one, TPaveStats)), None)
    if not _written(obj, option):
        return [one for one in (kept,) if one is not None]
    box = _filled_box(obj, kept)
    if box is None:
        extras[:] = [one for one in extras if one is not kept]
        return []
    if kept is None:
        extras.append(box)
    pad.made[made] = box
    return [box]


def _filled_box(obj: Any, kept: TPaveStats | None) -> TPaveStats | None:
    """The box ``kept``, or a new one, with its lines written again: none, without a line."""
    stat, fit = _options(kept)
    lines = _lines(obj, (stat, fit), kept)
    if not lines:
        return None
    box = kept or _new_box(obj, stat, fit)
    box.SetParent(wrap(obj))  # which keeps it, and its functions, as long as the pad has the box
    box.DeleteText()
    for line in lines:
        box.AddText(line)
    return box


def _written(obj: Any, option: str) -> bool:
    """Whether drawing ``obj`` with ``option`` writes its stats box."""
    from ...canvas.statbox import shows_stats

    if isinstance(obj, Histogram):
        return shows_stats(obj, option)
    return isinstance(obj, Graph) and "SAME" not in option.upper()


def _lines(obj: Any, asked: tuple[int, int], box: Any) -> list[str]:
    """The lines of a stats box: a histogram's statistics and fit, or a graph's fit, in the
    formats the box has, or ``gStyle``'s."""
    from ...canvas.statbox import fit_lines, stats_lines

    stat, fit = asked
    of_stat, of_fit = str(gStyle.GetStatFormat()), str(gStyle.GetFitFormat())
    if box is not None:
        of_stat, of_fit = str(box.members["fStatFormat"]), str(box.members["fFitFormat"])
    told = fit_lines(obj, fit, of_fit)
    if isinstance(obj, Histogram):
        return stats_lines(obj, stat, _measure(wrap(obj)), of_stat) + told
    return told


#: The method that answers each statistic, along the axis it is asked for of.
MEASURES = {
    "mean": "GetMean", "std": "GetStdDev", "skewness": "GetSkewness", "kurtosis": "GetKurtosis",
}  # fmt: skip


def _measure(hist: Any) -> Any:
    """What a histogram says of itself through ROOT's methods, which count the bins in its
    axes' ranges once one is set."""

    def measure(what: str, axis: int) -> float:
        if what in ("integral", "width"):
            return float(hist.Integral(*(("width",) if what == "width" else ())))
        name, _, error = what.partition("_")
        return float(getattr(hist, MEASURES[name])(axis + (11 if error else 1)))

    return measure


def _height(obj: Any, stat: int, fit: int) -> float:
    """How tall a new box is: as many lines of ``gStyle``'s size as its options ask for - or a
    quarter of its height of a box each, in a graph's or where the size is in pixels - and that
    height more for the fit of a histogram of more than one axis."""
    from ...canvas.statbox import fit_lines, line_count

    axes = len(getattr(obj, "axes", ()))
    lines, whole = line_count(obj, stat, fit), float(gStyle.GetStatH())
    height = float(gStyle.GetStatFontSize()) * lines if axes else 0.0
    if height <= 0 or gStyle.GetStatFont() % 10 == 3:
        height = 0.25 * lines * whole
    return height + (whole if axes > 1 and fit_lines(obj, fit) else 0.0)


def _new_box(obj: Any, stat: int, fit: int) -> TPaveStats:
    """A stats box at ``gStyle``'s corner, as tall as its lines and wider for a fit."""
    from ...canvas.statbox import fit_lines

    if not isinstance(obj, Histogram):
        stat = 0  # a graph has no statistics: its box is as tall as its fit
    x2, y2 = gStyle.GetStatX(), gStyle.GetStatY()
    width = gStyle.GetStatW() * (FIT_WIDTH if fit_lines(obj, fit) else 1.0)
    height = _height(obj, stat, fit)
    box = TPaveStats(x2 - width, y2 - height, x2, y2, "brNDC")
    box.members.update(
        fBorderSize=gStyle.GetStatBorderSize(), fFillColor=gStyle.GetStatColor(),
        fFillStyle=gStyle.GetStatStyle(), fTextFont=gStyle.GetStatFont(),
        fTextColor=gStyle.GetStatTextColor(), fOptStat=stat, fOptFit=fit,
        fStatFormat=gStyle.GetStatFormat(), fFitFormat=gStyle.GetFitFormat(),
        fTextSize=gStyle.GetStatFontSize() if gStyle.GetStatFont() % 10 > 2 else 0.0,
    )  # fmt: skip
    return box
