"""A pad in a file: what ``TPad::Write`` and ``TCanvas::Write`` put there.

ROOT writes a pad as the members of its ``TPad`` - its place in the canvas, its range, how a
unit of it maps onto the canvas's pixels, its margins and its frame's look - and the list of
what it draws, each entry with the option it was drawn with; a canvas is that pad and then the
sizes of its window, in ``TCanvas::Streamer``'s own order. This builds those records from a
pad here, and :mod:`xrdroot.writer` lays them out by ROOT 6.40's own descriptions of the
classes, so the file is one ROOT reads back and draws.

What a pad draws is written as what it is: a histogram, graph or function as ROOT writes one,
a pave, line or text from its members, a pad as a pad, and parallel coordinates with the axes,
selections and entry list ROOT keeps - each written once and pointed back to after, as a
``TParallelCoordVar`` points at the ``TParallelCoord`` it belongs to. Something with no
description here to write it by is refused by name.

What painting would add - the frame, the title, the stats box - is not written, as ROOT does
not write it into a pad it has not painted; the colours ROOT saves beside a canvas whose
session made more than fifty of them are not written either.
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np

from ...buffer import Listed
from ...errors import UnsupportedFeatureError
from ...winfo import INFOS
from ...writer import BookedList, Record
from ..core.objects import attribute_home
from ..core.records import MEMBERS, recorded
from .drawn import HEAP, Drawn
from .pads import TPad
from .parallel import TParallelCoord, TParallelCoordRange, TParallelCoordSelect
from .parallelcandle import quartiles
from .paves import TPave
from .text import TGaxis

__all__ = ["canvas_members", "drawn_entry", "pad_members"]

#: ``TAttPad``'s place for the file name and the statistics, as ``ResetAttPad`` leaves them.
ATT_PAD = {"fXfile": 2.0, "fYfile": 2.0, "fAfile": 1.0, "fXstat": 0.99, "fYstat": 0.99,
           "fAstat": 2.0}  # fmt: skip
#: The members of a pad nothing here changes, as a new pad has them.
PAD_FIXED = {
    "fUniqueID": 0, "fAspectRatio": 0.0, "fPadPaint": 0, "fCrosshair": 0, "fCrosshairPos": 0,
    "fAbsCoord": False, "fEditable": True, "fFixedAspectRatio": False, "fNumPaletteColor": 0,
    "fNextPaletteColor": 0, "fTheta": 30.0, "fPhi": 30.0, "fModified": True,
}  # fmt: skip
#: ``TAttCanvas`` as every canvas starts it: the gaps between pads, where the title and the
#: date go.
CANVAS_ATTRIBUTES = {"fXBetween": 2.0, "fYBetween": 2.0, "fTitleFromTop": 1.2, "fXdate": 0.2,
                     "fYdate": 0.3, "fAdate": 1.0}  # fmt: skip
#: How long the real side of a canvas is, in centimetres: ``TCanvas``'s ``fXsizeReal``.
REAL_WIDTH = 20.0
#: What a drawing class keeps that its members here leave to ROOT's constructor: a pave not
#: yet painted, and a ``TLatex``'s limit on how far a font may grow and the size it began at.
DRAWN_DEFAULTS = {"fInit": 0, "fLimitFactorSize": 3, "fOriginSize": 0.04}
#: What a ``TGaxis`` with no label restyled and no time format set has besides.
PLAIN_AXIS = {"fNModLabs": 0, "fModLabs": None, "fTimeFormat": "", "fName": "", "fTitle": ""}

#: ``TParallelCoord``'s bits: axes upright, and entries painted, as ``Init`` sets them.
VERTICAL, PAINT_ENTRIES = 1 << 14, 1 << 16
#: ``TParallelCoordVar::kShowBarHisto``: the bar histogram beside each axis is drawn.
SHOW_BAR_HISTO = 1 << 16
#: How many entries one ``TEntryListBlock`` holds - 4000 words of sixteen bits each.
BLOCK_ENTRIES, BLOCK_WORDS = 64000, 4000
#: ``TParallelCoordRange::fSize``: how big its slider is drawn.
RANGE_SIZE = 0.01


def canvas_members(canvas: Any, writer: Any = None) -> dict[str, Any]:
    """A canvas's record: its pad, then its window - as ROOT writes a batch canvas, whose
    window has neither a place nor a size of its own."""
    held = canvas.members
    wide, high = float(held["fWindowWidth"]), float(held["fWindowHeight"])
    return {
        "TPad": pad_members(canvas, writer, {}),
        "fDISPLAY": "$DISPLAY", "fDoubleBuffer": 0, "fRetained": True,
        "fXsizeUser": 0.0, "fYsizeUser": 0.0, "fXsizeReal": REAL_WIDTH,
        "fYsizeReal": REAL_WIDTH * high / wide if wide else REAL_WIDTH,
        "fWindowTopX": 0, "fWindowTopY": 0, "fWindowWidth": 0, "fWindowHeight": 0,
        "fCw": int(held["fCw"]), "fCh": int(held["fCh"]), "fCatt": dict(CANVAS_ATTRIBUTES),
        "kMoveOpaque": True, "kResizeOpaque": True, "fHighLightColor": 5, "fBatch": True,
        "kShowEventStatus": False, "kAutoExec": True, "kMenuBar": True,
    }  # fmt: skip


def pad_members(pad: TPad, writer: Any, memo: dict[int, Record]) -> dict[str, Any]:
    """A pad's record: its members, where it is and how it maps onto pixels, and the list of
    what it draws - each with its option, each written once whatever points at it."""
    row = {**ATT_PAD, **PAD_FIXED, **pad.members}
    row.update(_placed(pad))
    row.update(
        fNumber=int(pad.number), fGridx=bool(row["fGridx"]), fGridy=bool(row["fGridy"]),
        fUxmin=pad.GetUxmin(), fUymin=pad.GetUymin(), fUxmax=pad.GetUxmax(),
        fUymax=pad.GetUymax(), fExecs=None if pad.mother is None else BookedList(),
    )  # fmt: skip
    drawn = [_entry(obj, writer, memo) for obj, _ in pad.primitives]
    row["fPrimitives"] = Listed(drawn, [option for _, option in pad.primitives])
    row["TVirtualPad"] = dict(row)  # its bases are bases of a base, which a flat row is not
    return row


def _placed(pad: TPad) -> dict[str, float]:
    """Where a pad is in its canvas, and how its units map onto the canvas's pixels -
    ``TPad::ResizePad``'s coefficients."""
    xlow, ylow, wide, high = pad._absolute()
    canvas = pad.GetCanvas()
    pixels_x, pixels_y = float(canvas.GetWw()), float(canvas.GetWh())
    m = pad.members
    found = {
        "fXUpNDC": m["fXlowNDC"] + m["fWNDC"], "fYUpNDC": m["fYlowNDC"] + m["fHNDC"],
        "fAbsXlowNDC": xlow, "fAbsYlowNDC": ylow, "fAbsWNDC": wide, "fAbsHNDC": high,
    }  # fmt: skip
    found.update(_mapping("X", "U", m["fX1"], m["fX2"], xlow * pixels_x, wide * pixels_x))
    found.update(_mapping("Y", "V", m["fY1"], m["fY2"], (1 - ylow) * pixels_y, -high * pixels_y))
    return found


def _mapping(axis: str, ndc: str, low: float, high: float, start: float, span: float
             ) -> dict[str, float]:  # fmt: skip
    """One axis's coefficients: from its units and from the pad's fractions to pixels, and
    back - ``ResizePad``'s, the down axis's pixels counted from the top."""
    extent = high - low
    shift = -span if axis == "Y" else 0.0
    return {
        f"f{axis}toAbsPixelk": start - span * low / extent,
        f"f{axis}toPixelk": shift - span * low / extent,
        f"f{axis}toPixel": span / extent,
        f"fAbsPixelto{axis}k": low - start * extent / span,
        f"fPixelto{axis}k": low,
        f"fPixelto{axis}": extent / span,
        f"f{ndc}toAbsPixelk": start,
        f"f{ndc}toPixelk": -span if axis == "Y" else 0.0,
        f"f{ndc}toPixel": span,
    }


def _entry(obj: Any, writer: Any, memo: dict[int, Record]) -> Any:
    """One thing a pad draws, as the writer is handed it."""
    if isinstance(obj, TPad):
        return Record("TPad", pad_members(obj, writer, memo), obj.GetTitle())
    if isinstance(obj, TParallelCoord):
        return _parallel(obj, memo)
    if isinstance(obj, Drawn):
        return _drawn(obj)
    return recorded(obj, writer)


def drawn_entry(obj: Any) -> Any:
    """One thing drawn, as the writer is handed it to put inside some other object - a frame
    of RooFit's, say - than a pad."""
    return _entry(obj, None, {})


def listed_record(held: Any, writer: Any) -> Record:
    """A list of drawn objects written apart from a pad - a step of a ``TGraphTime`` - as a
    ``TList`` of what each is, with the option it is drawn with."""
    memo: dict[int, Record] = {}
    items = list(held)
    entries = [_entry(obj, writer, memo) for obj in items]
    return Record("TList", Listed(entries, [held.option_of(obj) for obj in items]))


def _drawn(obj: Drawn) -> Record:
    """A drawing class's record, from its members - its lines of text too, for a pave - and
    what its constructor would have set that is no member here."""
    members = {**DRAWN_DEFAULTS, **obj.members}
    if isinstance(obj, TPave):
        members.update(obj.written_members())
    if isinstance(obj, TGaxis) and not members.get("_changed_labels"):
        members = {**PLAIN_AXIS, **members}
    lines = members.get("fLines")
    if lines is not None:
        members["fLines"] = BookedList(_drawn(line) for line in lines)
        members["fLongest"] = max((len(line.GetTitle()) for line in lines), default=0)
    _complete(obj.classname, members)
    return Record(obj.classname, members, obj.GetTitle())


def _complete(classname: str, members: dict[str, Any]) -> None:
    """Refuse a drawing class the writer has no description of, or whose members leave one
    of the description's out - which would be a record ROOT could not read."""
    if classname not in INFOS:
        raise UnsupportedFeatureError(
            f"a pad holding a {classname} is not written: there is no description of that "
            f"class to write it by; take it out of the pad, or save the pad as a picture"
        )
    for element in INFOS[classname][2]:
        if element[0] == "TStreamerBase":
            _complete(element[1], members.get(element[1]) or members)
        elif element[1] not in members:
            raise UnsupportedFeatureError(
                f"a pad holding a {classname} is not written: its {element[1]} is not kept "
                f"here; take it out of the pad, or save the pad as a picture"
            )


# -- parallel coordinates ----------------------------------------------------------------


def _parallel(obj: TParallelCoord, memo: dict[int, Record]) -> Record:
    """A ``TParallelCoord``: its entries, the axes of its variables - each pointing back at
    it - and its selections, with the list of the tree entries it draws."""
    found = memo.get(id(obj))
    if found is not None:
        return found
    made = memo[id(obj)] = Record("TParallelCoord", {}, obj.GetTitle())
    tree = obj.GetTree()
    held = tree.GetCurrentFile() if tree is not None else None
    entries = _entry_list(obj.entries(), tree, held)
    made.members.update(
        TNamed={"fName": obj.GetName(), "fTitle": obj.GetTitle(),
                "fBits": HEAP | obj._bitword() | VERTICAL
                | (0 if obj.candles() else PAINT_ENTRIES)},
        fNvar=obj.GetNvar(), fCurrentFirst=obj.GetCurrentFirst(), fCurrentN=obj.GetCurrentN(),
        fNentries=obj.GetNentries(), fDotsSpacing=obj.GetDotsSpacing(),
        fLineColor=_attribute(obj, "TAttLine", "fLineColor"),
        fLineWidth=_attribute(obj, "TAttLine", "fLineWidth"), fWeightCut=0,
        fCurrentEntries=entries, fInitEntries=entries,
        fTreeName=tree.GetName() if tree is not None else "",
        fTreeFileName=held.GetName() if held is not None else "",
        fVarList=Record("TList", [_variable(var, made, memo) for var in obj.GetVarList()]),
        fSelectList=Record("TList", [_selection(one, memo) for one in obj.GetSelectList()]),
    )  # fmt: skip
    return made


def _attribute(obj: Any, group: str, member: str) -> Any:
    return attribute_home(obj, group)[member]


def _attributes(obj: Any, group: str, members: tuple[str, ...]) -> dict[str, Any]:
    """One ``TAtt`` base of a pyroot object, as the members a record keeps under its name."""
    home = attribute_home(obj, group)
    return {member: home[member] for member in members}


#: The members of the two attribute bases parallel coordinates are drawn with.
LINE = ("fLineColor", "fLineStyle", "fLineWidth")
FILL = ("fFillColor", "fFillStyle")


def _variable(var: Any, owner: Record, memo: dict[int, Record]) -> Record:
    """A ``TParallelCoordVar``: its axis, its values' extremes, mean and quartiles, its
    ranges, and a pointer back to the parallel coordinates it is one axis of."""
    made = memo[id(var)] = Record("TParallelCoordVar", {}, var.GetTitle())
    low, middle, high = quartiles(var).tolist()
    made.members.update(
        TNamed={"fName": var.GetName(), "fTitle": var.GetTitle(),
                "fBits": HEAP | var._bitword() | SHOW_BAR_HISTO},
        TAttLine=_attributes(var, "TAttLine", LINE), TAttFill=_attributes(var, "TAttFill", FILL),
        fNbins=var.GetHistBinning(), fHistoLW=var.GetHistLineWidth(), fId=var._id,
        fNentries=var.GetNentries(), fX1=var._x1, fX2=var._x2, fY1=var._y1, fY2=var._y2,
        fMinInit=var.GetMinInit(), fMaxInit=var.GetMaxInit(), fMean=var.GetMean(),
        fMinCurrent=var.GetCurrentMin(), fMaxCurrent=var.GetCurrentMax(),
        fQua1=low, fMed=middle, fQua3=high,
        fHistoHeight=var.GetHistogramHeight(),
        fRanges=BookedList(_range(one, memo) for one in var.GetRanges()), fParallel=owner,
    )  # fmt: skip
    return made


def _selection(selection: TParallelCoordSelect, memo: dict[int, Record]) -> Record:
    """A ``TParallelCoordSelect``: the list of its ranges, its colour and its title."""
    found = memo.get(id(selection))
    if found is not None:
        return found
    made = memo[id(selection)] = Record("TParallelCoordSelect", {}, selection.GetTitle())
    made.members.update(
        TList=Listed([]), TAttLine=_attributes(selection, "TAttLine", LINE),
        fTitle=selection.GetTitle(),
    )  # fmt: skip
    made.members["TList"].extend(_range(one, memo) for one in selection)
    return made


def _range(range: TParallelCoordRange, memo: dict[int, Record]) -> Record:
    """A ``TParallelCoordRange``: its two ends, and the axis and selection it belongs to."""
    found = memo.get(id(range))
    if found is not None:
        return found
    made = memo[id(range)] = Record("TParallelCoordRange", {}, range.GetTitle())
    made.members.update(
        TNamed={"fName": range.GetName(), "fTitle": range.GetTitle(),
                "fBits": HEAP | range._bitword()},
        TAttLine=_attributes(range, "TAttLine", LINE), fMin=range.GetMin(),
        fMax=range.GetMax(), fSize=RANGE_SIZE, fVar=memo.get(id(range.GetVar())),
        fSelect=_selection(range.GetSelection(), memo),
    )  # fmt: skip
    return made


def _entry_list(entries: Any, tree: Any, held: Any) -> Record:
    """The ``TEntryList`` of the tree entries drawn: a ``TEntryListBlock`` of each 64000,
    every one but the last turned into a list of its entries when it holds few, as
    ``TEntryList::Enter`` leaves them."""
    numbers = np.asarray(entries, dtype=np.int64)
    count = int(numbers.max()) // BLOCK_ENTRIES + 1 if len(numbers) else 0
    blocks = [
        _block(numbers[(numbers >= at * BLOCK_ENTRIES) & (numbers < (at + 1) * BLOCK_ENTRIES)]
               - at * BLOCK_ENTRIES, last=at == count - 1)
        for at in range(count)
    ]  # fmt: skip
    path = os.path.abspath(held.GetName()) if held is not None else ""
    return Record("TEntryList", {
        "TNamed": {"fName": "enlist", "fTitle": "", "fBits": HEAP | 8}, "fLists": None,
        "fNBlocks": count, "fBlocks": Record("TObjArray", blocks), "fN": len(numbers),
        "fEntriesToProcess": 0, "fTreeName": tree.GetName() if tree is not None else "",
        "fFileName": path, "fReapply": False,
    })  # fmt: skip


def _block(entries: np.ndarray[Any, Any], last: bool) -> Record:
    """One ``TEntryListBlock``: a bit an entry, or - a block left behind holding fewer than
    4000 - the entries themselves, as ``OptimizeStorage`` turns it."""
    if not last and len(entries) < BLOCK_WORDS:
        indices, kind = entries.astype(np.uint16), 1
    else:
        words = np.zeros(BLOCK_WORDS, dtype=np.uint16)
        np.bitwise_or.at(words, entries >> 4, (1 << (entries & 15)).astype(np.uint16))
        indices, kind = words, 0
    return Record("TEntryListBlock", {
        "TObject": {}, "fNPassed": len(entries), "fN": len(indices), "fIndices": indices,
        "fType": kind, "fPassing": True,
    })  # fmt: skip


def _pad_alone(obj: Any, writer: Any) -> dict[str, Any]:
    """A pad written by itself, as ``TPad::Write`` writes one."""
    return pad_members(obj, writer, {})


def _canvas_alone(obj: Any, writer: Any) -> dict[str, Any]:
    """A canvas, as ``TCanvas::Write`` writes one."""
    return canvas_members(obj, writer)


MEMBERS["TCanvas"] = _canvas_alone
MEMBERS["TPad"] = _pad_alone
