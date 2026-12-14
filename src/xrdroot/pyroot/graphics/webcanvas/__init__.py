"""``TWebCanvas``: ROOT's web canvas, which is a browser - and the batch API that is not.

ROOT's ``TWebCanvas`` is a ``TCanvasImp``: the window a ``TCanvas`` gets when ROOT is told
to draw in a web browser, its pictures made by a JavaScript client that paints the canvas
ROOT streams to it and hands back a PNG. That client is a browser window, which this has
none of, so a ``TWebCanvas`` here is refused in a full sentence, and ``CreateWebCanvas`` gives
a canvas like any other, which only its window is refused of - what a script asks for
when it asks for the window is a picture, and :class:`TWebCanvas`'s statics are how ROOT
itself produces one without a screen.

* :meth:`TWebCanvas.ProduceImage` and :meth:`TWebCanvas.ProduceImages` write pictures with
  the renderer ``TCanvas::SaveAs`` uses, so a PNG produced is the PNG saved, byte for byte;
  a width and a height ask for those many pixels instead of the pad's own size. Several pads
  are a pad a page of one PDF, or a numbered file each - numbered where a ``%d`` in the name
  asks, as ROOT numbers them.
* ``BatchImageMode`` collects the pictures ``ProduceImage`` is asked for and produces them
  together as soon as the batch is full, or when a size no bigger than what it holds is set -
  ``BatchImageMode(0)``, which a macro ends with - each announced then, as ROOT announces the
  pictures a batch produced.
* :meth:`TWebCanvas.CreateCanvasJSON`, :meth:`TWebCanvas.CreatePadJSON` and
  :meth:`TWebCanvas.StoreCanvasJSON` write the canvas as ROOT's ``TBufferJSON`` writes it:
  a ``TCanvasWebSnapshot`` (a ``TPadWebSnapshot`` for a pad) round the pad's members in the
  order ROOT's ``TPad`` and ``TCanvas`` streamers write them, at each of ROOT's four compact
  levels, with the objects drawn listed in ``fPrimitives``: each the kind ROOT sends for a
  class its client can paint, named by its class, its name and its title, a pad a ``Divide``
  made nested as the ``TPadWebSnapshot`` it is. No painting commands go in it, because the
  picture here is the renderer's rather than a list of commands a browser replays.
* :meth:`TWebCanvas.AddCustomClass` and :meth:`TWebCanvas.SetCustomScripts` keep the
  JavaScript a browser would be given, :meth:`TWebCanvas.AddFont` loads a TrueType file the
  text of a canvas is then drawn from - ROOT's own numbering, and its errors for a file it
  cannot read - and :meth:`TWebCanvas.IsReadOnly` says whether a browser could change the
  canvas, which, with no browser, is a flag and nothing more.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ....canvas import fonts
from ....errors import UnsupportedFeatureError
from ...core.jsonbuffer import (
    LAYOUTS,
    _digit,
    _float_text,
    _Layout,  # how one compact level lays the JSON out, as ROOT does
    _quoted,
    _remainder,
)
from ...core.messages import message
from ...core.strings import TString
from ..output import produce, produce_pages
from .shipped import installed

__all__ = ["TWebCanvas", "BATCH", "CUSTOM_CLASSES", "CUSTOM_SCRIPTS", "QUEUED", "READ_ONLY",
           "flush_images"]  # fmt: skip

#: What asking for the browser window says. It names what is missing - a JavaScript client
#: to paint a canvas in - and everything a script can do instead of waiting for one.
REFUSED = (
    "TWebCanvas cannot open an interactive web window: a browser client is a JavaScript "
    "application that paints the canvas here in a window and saves what it paints, and this "
    "has no browser, so no window is created and nothing is interactive. Produce the pictures "
    "instead with TWebCanvas::ProduceImage, TWebCanvas::ProduceImages or TCanvas::SaveAs, "
    "which draw the canvas with the same renderer, and read the canvas itself as JSON with "
    "TWebCanvas::CreateCanvasJSON or TWebCanvas::StoreCanvasJSON."
)

#: How many pictures ``ProduceImage`` collects before it produces them together: zero, where
#: each is produced as it is asked for, until ``BatchImageMode`` says otherwise.
BATCH = 0
#: The pictures queued for the next flush: the pad, the file, its width and its height.
QUEUED: list[tuple[Any, str, int, int]] = []
#: The JavaScript a browser would load before it draws, and the classes it would be told of.
CUSTOM_SCRIPTS = ""
CUSTOM_CLASSES: list[str] = []
#: Whether a browser could change the canvas. ROOT's window starts read-only because the
#: browser drives it; nothing here is driven, so the flag starts false.
READ_ONLY = False
#: The id ``AddFont`` gave each font name, so a name loaded twice gets the one id, as ROOT's.
FONT_IDS: dict[str, int] = {}
#: The tens digit of the first id ``AddFont`` gives: ROOT's own TrueType ids end at 22x, so
#: the n-th font loaded is ``10 * (23 + n) + precision``, as the 6.40 oracle answers.
FIRST_FONT = 23
#: The extensions a browser can be given a font in, which is what ROOT's ``AddFont`` reads.
WEB_FONTS = (".ttf", ".woff2")
#: The ``printf`` qualifier ROOT's ``ProduceImages`` puts a pad's place at - ``pad_%d.png``,
#: and ``pad_%03d.png`` for one padded with noughts.
PLACE = re.compile(r"%(0?)(\d*)d")

#: The members ROOT's ``TPad`` and ``TCanvas`` streamers write, in the order they write them:
#: a canvas's are a pad's and then its own, which is what a canvas is. A member an object
#: here keeps that the table does not know is written after these, sorted, rather than lost.
MEMBERS = (
    "fUniqueID", "fBits", "fLineColor", "fLineStyle", "fLineWidth", "fFillColor", "fFillStyle",
    "fLeftMargin", "fRightMargin", "fBottomMargin", "fTopMargin", "fXfile", "fYfile", "fAfile",
    "fXstat", "fYstat", "fAstat", "fFrameFillColor", "fFrameLineColor", "fFrameFillStyle",
    "fFrameLineStyle", "fFrameLineWidth", "fFrameBorderSize", "fFrameBorderMode", "fX1", "fY1",
    "fX2", "fY2", "fXtoAbsPixelk", "fXtoPixelk", "fXtoPixel", "fYtoAbsPixelk", "fYtoPixelk",
    "fYtoPixel", "fUtoAbsPixelk", "fUtoPixelk", "fUtoPixel", "fVtoAbsPixelk", "fVtoPixelk",
    "fVtoPixel", "fAbsPixeltoXk", "fPixeltoXk", "fPixeltoX", "fAbsPixeltoYk", "fPixeltoYk",
    "fPixeltoY", "fXlowNDC", "fYlowNDC", "fXUpNDC", "fYUpNDC", "fWNDC", "fHNDC", "fAbsXlowNDC",
    "fAbsYlowNDC", "fAbsWNDC", "fAbsHNDC", "fUxmin", "fUymin", "fUxmax", "fUymax", "fTheta",
    "fPhi", "fAspectRatio", "fNumber", "fTickx", "fTicky", "fLogx", "fLogy", "fLogz",
    "fPadPaint", "fCrosshair", "fCrosshairPos", "fBorderSize", "fBorderMode", "fModified",
    "fGridx", "fGridy", "fAbsCoord", "fEditable", "fFixedAspectRatio", "fPrimitives", "fExecs",
    "fName", "fTitle", "fNumPaletteColor", "fNextPaletteColor", "fDISPLAY", "fDoubleBuffer",
    "fRetained", "fXsizeUser", "fYsizeUser", "fXsizeReal", "fYsizeReal", "fWindowTopX",
    "fWindowTopY", "fWindowWidth", "fWindowHeight", "fCw", "fCh", "fCatt", "kMoveOpaque",
    "kResizeOpaque", "fHighLightColor", "fBatch", "kShowEventStatus", "kAutoExec", "kMenuBar",
)  # fmt: skip
#: The members a pad's constructor sets that this keeps no copy of, as ROOT's JSON writes the
#: value its constructor gave a member the object never set.
DEFAULTS = {"fNumPaletteColor": 0, "fNextPaletteColor": 0}
#: The members that are containers a pad streams whole, and what the snapshot writes for
#: each: ROOT's own ``TPad`` streams the list its constructor made as the empty ``TList`` it
#: is - the objects drawn are the wrapper's own ``fPrimitives`` - and answers ``null`` for a
#: ``TExec`` list it never made.
LIST_FORMS: dict[str, Any] = {
    "fPrimitives": {"_typename": "TList", "name": "TList", "arr": [], "opt": []},
    "fExecs": None,
}


class TWebCanvas:
    """``TWebCanvas``: ROOT's web canvas, refused as a window, and its batch API.

    A script reaches the class for its statics - a picture of a canvas, its JSON, the batch
    its pictures are produced in - and a macro that makes one asks for the browser window,
    which is refused.
    """

    classname = "TWebCanvas"

    def __init__(self, canvas: Any = None, name: Any = "", *rest: Any) -> None:
        raise UnsupportedFeatureError(REFUSED)

    # -- the window, which is what a browser is -------------------------------------

    @staticmethod
    def CreateWebWindow() -> None:
        raise UnsupportedFeatureError(REFUSED)

    @staticmethod
    def ShowWebWindow(args: Any = "") -> None:
        raise UnsupportedFeatureError(REFUSED)

    @staticmethod
    def CreateWebCanvas(name: Any = "", title: Any = "", width: int = 1200,
                        height: int = 800) -> Any:  # fmt: skip
        """``CreateWebCanvas``: a canvas of that size, as ROOT's is until its window is asked
        for: drawn on, updated and saved as any other. Showing it is what needs a browser."""
        from ..canvas import TCanvas

        return TCanvas(str(name), str(title), int(width), int(height))

    @staticmethod
    def NewCanvas(canvas: Any = None, name: Any = "", x: int = 0, y: int = 0, width: int = 0,
                  height: int = 0) -> Any:  # fmt: skip
        raise UnsupportedFeatureError(REFUSED)

    # -- pictures ------------------------------------------------------------------

    @staticmethod
    def ProduceImage(pad: Any, filename: Any, width: int = 0, height: int = 0) -> bool:
        """``ProduceImage(pad, file[, width, height])``: the pad as a picture, as ``SaveAs``.

        A batch being collected takes the picture instead, and produces it with the others
        when the batch is full or flushed. A PDF is not collected - ROOT's own batch keeps
        the pictures a page is not - so it is written as it is asked for, and a pad that is
        not there, which ROOT answers ``false`` for, writes nothing.
        """
        if pad is None:
            return False
        name = str(filename)
        if BATCH > 0 and not name.lower().endswith(".pdf"):
            QUEUED.append((pad, name, int(width), int(height)))
            if len(QUEUED) >= BATCH:
                flush_images()
            return True
        produce(pad, name, int(width), int(height))
        return True

    @staticmethod
    def ProduceImages(pads: Any, filename: Any, width: int = 0, height: int = 0) -> bool:
        """``ProduceImages(pads, file[, width, height])``: every pad in the files ROOT writes.

        One pad is one picture. Several are the pages of one PDF, as ROOT hands the pads to
        its browser as one job; in a picture format each is written numbered by its place,
        which is the ``pad0.png``, ``pad1.png`` ROOT writes - or where a ``%d`` asks for it,
        as that says, zero-padded and all, which is a file a page of rather than one book.
        """
        chosen = list(pads)
        if not chosen:
            return False
        name = str(filename)
        if len(chosen) == 1:
            produce(chosen[0], name, int(width), int(height))
            _announce(name)
            return True
        if name.lower().endswith(".pdf") and not PLACE.search(name):
            produce_pages(chosen, name, int(width), int(height))
            _announce(name)
            return True
        for at, pad in enumerate(chosen):
            written = _numbered(name, at)
            produce(pad, written, int(width), int(height))
            _announce(written)
        return True

    @staticmethod
    def BatchImageMode(n: int | None = None) -> int:
        """``BatchImageMode(n)``: collect ``n`` pictures before producing them, 0 to flush.

        Setting a size produces what the batch holds as soon as it is full, which a smaller
        size - ``BatchImageMode(0)``, which a macro ends with - makes it at once: a batch
        left at the end of a session is not produced, as ROOT's is not. Called with no
        argument it changes nothing and answers the size in force, 0 where a picture is
        produced as it is asked for: ROOT's own answers nothing at all, and a script that
        has just set the size has no way to read back what it set.
        """
        global BATCH
        if n is None:
            return BATCH
        BATCH = int(n)
        if BATCH <= len(QUEUED):
            flush_images()
        return BATCH

    SetBatchImageMode = BatchImageMode

    # -- the canvas as JSON --------------------------------------------------------

    @staticmethod
    def CreatePadJSON(pad: Any, json_compression: int = 0, batchmode: bool = False) -> TString:
        """``CreatePadJSON(pad)``: the pad as ROOT's ``TPadWebSnapshot``, in JSON."""
        return TString(_text(_snapshot(pad), json_compression))

    @staticmethod
    def CreateCanvasJSON(canvas: Any, json_compression: int = 0,
                         batchmode: bool = False) -> TString:  # fmt: skip
        """``CreateCanvasJSON(canvas)``: the canvas as ROOT's ``TCanvasWebSnapshot``."""
        return TString(_text(_snapshot(canvas), json_compression))

    @staticmethod
    def StoreCanvasJSON(canvas: Any, filename: Any, option: Any = "") -> int:
        """``StoreCanvasJSON(canvas, file)``: that JSON written to a file, and its length."""
        text = str(TWebCanvas.CreateCanvasJSON(canvas))
        Path(str(filename)).write_text(text, encoding="utf-8")
        return len(text)

    @staticmethod
    def ProduceJSON(pad: Any, filename: Any, json_compression: int = 0) -> TString:
        """``ProduceJSON(pad, file)``: the pad's JSON written to a file, and given back."""
        text = TWebCanvas.CreatePadJSON(pad, json_compression)
        Path(str(filename)).write_text(str(text), encoding="utf-8")
        return text

    # -- what a browser would be told, and how it would be let in ------------------

    @staticmethod
    def SetCustomScripts(src: Any) -> None:
        """``SetCustomScripts(src)``: the JavaScript - or the ``modules:`` URL - to load."""
        global CUSTOM_SCRIPTS
        CUSTOM_SCRIPTS = str(src)

    @staticmethod
    def GetCustomScripts() -> str:
        """``GetCustomScripts``: what a browser would be told to load, as it was given."""
        return CUSTOM_SCRIPTS

    @staticmethod
    def IsCustomScripts() -> bool:
        """``IsCustomScripts``: whether a browser would be told to load any JavaScript."""
        return bool(CUSTOM_SCRIPTS)

    @staticmethod
    def AddCustomClass(clname: Any, with_derived: bool = False) -> None:
        """``AddCustomClass(name)``: a class the browser would paint itself, and its children."""
        entry = f"{clname}/derived" if with_derived else str(clname)
        if entry not in CUSTOM_CLASSES:
            CUSTOM_CLASSES.append(entry)

    @staticmethod
    def IsCustomClass(cl: Any) -> bool:
        """``IsCustomClass(cl)``: whether that class, or a base of it, is one the browser paints."""
        name = _named(cl)
        return bool(name) and any(
            entry == name or (entry.endswith("/derived") and _derived(name, entry[:-8]))
            for entry in CUSTOM_CLASSES
        )

    @staticmethod
    def AddFont(name: Any, ttffile: Any, precision: int = 2) -> int:
        """``AddFont(name, file[, precision])``: draw the font this gives an id from a TTF.

        The id is ROOT's - the tens digit is the next of its TrueType range, the units the
        precision asked for - and every ``fTextFont`` of it is drawn from the file, as ROOT
        draws one. A file that is not there, or is not a font a browser can be given, is
        ROOT's error on the standard error and ``-1``, and a name loaded before keeps the id
        it was given. A file of ROOT's own ``fonts`` directory is the same face installed here,
        where there is no ROOT to have it. A precision outside 1 to 9 is refused: ROOT answers
        it with the bare font index, which is no font id, and a canvas here would draw the
        wrong face.
        """
        known = FONT_IDS.get(str(name))
        if known is not None:
            return _font_id(known, int(precision))
        if not 1 <= int(precision) <= 9:
            raise UnsupportedFeatureError(
                f"TWebCanvas::AddFont cannot load {str(name)!r} at precision {int(precision)}: "
                "ROOT answers a precision of 0 with a bare font index rather than a font id, "
                "and the canvases here are drawn from font ids; load the font at a precision "
                "of 1 to 9, as TWebCanvas::AddFont(name, file) does with 2."
            )
        path = installed(Path(str(ttffile)).expanduser())
        if path.suffix.lower() not in WEB_FONTS:
            message("Error", "TWebCanvas::AddFont", "Unsupported font file extension %s",
                    path.suffix.lstrip(".").lower())  # fmt: skip
            return -1
        if not path.is_file() or path.stat().st_size == 0:
            message("Error", "TWebCanvas::AddFont", "Not possible to read font file %s", path)
            return -1
        index = FIRST_FONT + len(FONT_IDS)
        FONT_IDS[str(name)] = index
        fonts.add_ttf(_font_id(index, int(precision)), str(path))
        return _font_id(index, int(precision))

    @staticmethod
    def IsReadOnly() -> bool:
        """``IsReadOnly``: whether a browser could change the canvas, which none can here."""
        return READ_ONLY

    @staticmethod
    def SetReadOnly(readonly: bool = True) -> None:
        global READ_ONLY
        READ_ONLY = bool(readonly)


def flush_images() -> None:
    """Produce the pictures a batch collected, in the order they were asked for, and say so."""
    while QUEUED:
        pad, name, width, height = QUEUED.pop(0)
        produce(pad, name, width, height)
        _announce(name)


def _announce(name: str) -> None:
    """ROOT's line for a picture a batch produced: its name and the bytes written."""
    size = Path(name).stat().st_size
    message("Info", "ProduceImages", "Image file %s size %d bytes has been created", name, size)


def _font_id(index: int, precision: int) -> int:
    """ROOT's font id for font ``index`` at ``precision``: the tens digits are the font's."""
    return index * 10 + precision


def _numbered(name: str, at: int) -> str:
    """``name`` with ``at`` where ROOT puts a pad's place: its ``%d``, else before its suffix."""
    if PLACE.search(name):
        return PLACE.sub(lambda found: format(at, found.group(0)[1:-1]), name)
    path = Path(name)
    return str(path.with_name(f"{path.stem}{at}{path.suffix}"))


def _derived(name: str, base: str) -> bool:
    """Whether ``name`` is a class of its own under ``base`` - not ``base``, whatever it holds."""
    return len(name) > len(base) and name.startswith(base)


def _named(cl: Any) -> str:
    """The name of ``cl``, a class or a ``TClass``, or the empty string for one without one."""
    if isinstance(cl, str):
        return cl
    getter = getattr(cl, "GetName", None)
    return str(getter()) if callable(getter) else ""


def _snapshot(pad: Any, option: str = "") -> dict[str, Any]:
    """The ``TPadWebSnapshot`` - ``TCanvasWebSnapshot`` for a canvas - ROOT wraps a pad in."""
    canvas = str(getattr(pad, "classname", "")) == "TCanvas"
    snapshot: dict[str, Any] = {
        "_typename": "TCanvasWebSnapshot" if canvas else "TPadWebSnapshot",
        "fUniqueID": 0,
        "fBits": 0,
        "fObjectID": "",
        "fOption": str(option),
        "fKind": 3,
        "fSnapshot": _pad(pad),
        "fActive": False,
        "fReadOnly": READ_ONLY,
        "fWithoutPrimitives": False,
        "fHasExecs": False,
    }
    drawn = getattr(pad, "primitives", [])
    snapshot["fPrimitives"] = [_object(obj, option) for obj, option in drawn]
    if canvas:
        snapshot.update(fScripts=CUSTOM_SCRIPTS, fHighlightConnect=False, fFixedSize=False)
    return snapshot


def _pad(pad: Any) -> dict[str, Any]:
    """The pad itself: its members in ROOT's streamer order, then the object it streams whole."""
    kept = dict(getattr(pad, "members", {}))
    written: dict[str, Any] = {"_typename": str(getattr(pad, "classname", "TPad"))}
    for member in MEMBERS:
        if member in LIST_FORMS:
            written[member] = LIST_FORMS[member]
        elif member in kept:
            written[member] = kept[member]
        elif member in DEFAULTS:
            written[member] = DEFAULTS[member]
    for member in sorted(kept.keys() - set(MEMBERS)):
        written[member] = kept[member]
    return written


def _object(obj: Any, option: str) -> dict[str, Any]:
    """One object the pad draws, as the ``TWebSnapshot`` ROOT wraps it in.

    A pad that a ``Divide`` put on the canvas is a ``TPadWebSnapshot`` of its own, with what
    it draws inside it; anything else is ``kObject`` - the kind ROOT sends a client that knows
    how to paint the class - named by its class, its name and its title. There are no painting
    commands to send: this draws the picture with the renderer, and a browser would not.
    """
    if getattr(obj, "members", None) is not None:
        return _snapshot(obj, str(option))
    return {
        "_typename": "TWebSnapshot",
        "fUniqueID": 0,
        "fBits": 0,
        "fObjectID": "",
        "fOption": str(option),
        "fKind": 1,
        "fSnapshot": {
            "_typename": str(getattr(obj, "classname", "") or type(obj).__name__),
            "fUniqueID": 0,
            "fBits": 0,
            "fName": _named(obj),
            "fTitle": _titled(obj),
        },
    }


def _titled(obj: Any) -> str:
    """The title ``obj`` gives, or the empty string for one that has none."""
    getter = getattr(obj, "GetTitle", None)
    return str(getter()) if callable(getter) else ""


def _text(value: Any, compact: int) -> str:
    """``value`` as JSON at ROOT's compact level ``compact``: the layout its units digit asks."""
    level = _remainder(_digit(int(compact), 1), 5)
    return _written(value, LAYOUTS[max(0, min(level, 3))], 0)


def _written(value: Any, layout: _Layout, depth: int) -> str:
    """``value`` at one level of the layout - an object, an array, or one number or string."""
    if isinstance(value, dict):
        return _braced(value, layout, depth)
    if isinstance(value, (list, tuple)):
        return "[" + layout.item_comma.join(_written(item, layout, depth) for item in value) + "]"
    return _scalar(value)


def _braced(members: dict[str, Any], layout: _Layout, depth: int) -> str:
    """One JSON object: its members in the order given, laid out as the level asks."""
    if not members:
        return "{}"
    lead = " " * (layout.indent * (depth + 1)) if layout.newline else ""
    body = (layout.member_comma + lead).join(
        f"{_quoted(name)}{layout.colon}{_written(value, layout, depth + 1)}"
        for name, value in members.items()
    )
    if not layout.newline:
        return "{" + body + "}"
    return "{\n" + lead + body + "\n" + " " * (layout.indent * depth) + "}"


def _scalar(value: Any) -> str:
    """One value as ROOT writes it: a null, a bool, a number through its own spelling, a string."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return _float_text(value, "Float64", False)
    return _quoted(value)
