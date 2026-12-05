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

from ...canvas.frame import NO_TITLE
from ...canvas.model import lookup
from ...canvas.statbox import fit_rows, shows_stats, stats_rows
from ...graph import Graph
from ...hist import Histogram
from .paves import TPaveStats, TPaveText
from .shapes import TWbox
from .style import gStyle

__all__ = ["TFrame", "decorate", "frame_of_pad"]

#: How much wider a stats box that describes a fit is, as ``PaintStat`` makes it.
FIT_WIDTH = 1.8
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
        made += [(primitive(one), "") for one in _stats(pad, obj, option)]
    return made


def _title(pad: Any, obj: Any) -> list[TPaveText]:
    """The ``title`` pave ``gStyle`` puts at the top of a pad, if it asks for one."""
    title = str(getattr(obj, "title", "") or "").split(";")[0]
    if not gStyle.GetOptTitle() or not title or int(lookup(obj, "fBits", 0) or 0) & NO_TITLE:
        pad.made.pop("title", None)
        return []
    height, width = _title_size(pad, title)
    x1, y1 = _aligned(gStyle.GetTitleX(), gStyle.GetTitleY(), width, height)
    pave = TPaveText(x1, y1, x1 + width, y1 + height, "blNDC")
    pave.members.update(
        fName="title", fBorderSize=gStyle.GetTitleBorderSize(),
        fFillColor=gStyle.GetTitleFillColor(), fFillStyle=gStyle.GetTitleStyle(),
        fTextFont=gStyle.GetTitleFont(""), fTextSize=0.0, fTextColor=gStyle.GetTitleTextColor(),
        fTextAlign=22,
    )  # fmt: skip
    pave.AddText(title)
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
    """The ``fOptStat`` and ``fOptFit`` a box says: its own, or ``gStyle``'s."""
    stat = int(pave.members["fOptStat"]) if pave is not None else -1
    fit = int(pave.members["fOptFit"]) if pave is not None else -1
    stat = gStyle.GetOptStat() if stat < 0 else stat
    fit = gStyle.GetOptFit() if fit < 0 else fit
    return (1111 if stat == 1 else stat), (111 if fit == 1 else fit)


def _stats(pad: Any, obj: Any, option: str) -> list[TPaveStats]:
    """The stats box of ``obj``, if it has one drawn with ``option``.

    The box is put in the histogram's list of functions, where ROOT's painter
    puts it and a macro finds it (``FindObject("stats")``). Once the stats
    are turned off it goes - unless renamed: ``SetStats(0)`` takes away the
    function called ``stats``, and one renamed, edited by hand, stays drawn
    as it is (hist060).
    """
    key = f"stats{id(obj)}"
    stat, fit = _options(pad.made.get(key))
    rows = _rows(obj, option, stat, fit)
    if not rows:
        kept = pad.made.get(key)
        if kept is not None and kept.GetName() != "stats":
            return [kept]
        pad.made.pop(key, None)
        return []
    fitted = bool(fit_rows(obj, fit))
    box = pad.made.get(key) or _new_box(len(rows), fitted)
    box.SetParent(obj)
    box.DeleteText()
    for name, value in rows:
        box.AddText(f"{name} = {value}" if value else name)
    pad.made[key] = box
    _listed(obj, box)
    return [box]


def _listed(obj: Any, box: Any) -> None:
    """``box`` in the list of functions of the histogram or graph that ``obj`` stands for."""
    from ..core.wrapping import wrap

    extras = getattr(wrap(obj), "__dict__", {}).setdefault("_extras", [])
    if not any(one is box for one in extras):
        extras.append(box)


def _rows(obj: Any, option: str, stat: int, fit: int) -> list[tuple[str, str]]:
    """The lines of a stats box: a histogram's statistics and fit, or a graph's fit."""
    if isinstance(obj, Histogram) and shows_stats(obj, option):
        return stats_rows(obj, stat) + fit_rows(obj, fit)
    if isinstance(obj, Graph) and "SAME" not in option.upper():
        return fit_rows(obj, fit)
    return []


def _new_box(lines: int, fitted: bool) -> TPaveStats:
    """A stats box at ``gStyle``'s corner, as tall as its lines and wider for a fit."""
    width = gStyle.GetStatW() * (FIT_WIDTH if fitted else 1.0)
    x2, y2 = gStyle.GetStatX(), gStyle.GetStatY()
    height = gStyle.GetStatFontSize() * lines
    if height <= 0 or gStyle.GetStatFont() % 10 == 3:
        height = 0.25 * lines * gStyle.GetStatH()
    box = TPaveStats(x2 - width, y2 - height, x2, y2, "brNDC")
    box.members.update(
        fBorderSize=gStyle.GetStatBorderSize(), fFillColor=gStyle.GetStatColor(),
        fFillStyle=gStyle.GetStatStyle(), fTextFont=gStyle.GetStatFont(),
        fTextSize=gStyle.GetStatFontSize(), fTextColor=gStyle.GetStatTextColor(),
    )  # fmt: skip
    return box
