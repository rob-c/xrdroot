"""``TCanvas``: the pad a window would be, in batch mode always, and its size in pixels.

A canvas is made at a window size - 700 by 500 unless told, as ``gStyle``
says - and, as ROOT does in batch mode, its drawing area is that window
less its decoration: four pixels narrower and 28 shorter, so a canvas of
700 by 500 saves as a picture of 696 by 472. A negative width asks for the
drawing area itself to be that size. Nothing is shown; a canvas is drawn
when it is saved.
"""

from __future__ import annotations

from typing import Any

from .pads import CANVASES, TPad, set_current
from .signals import CanvasSignals
from .style import gStyle

__all__ = ["DECORATION", "TCanvas", "default_canvas"]

#: What a window's frame takes from the drawing area of a canvas: across, and down.
DECORATION = (4, 28)


def _size(args: tuple[Any, ...]) -> tuple[int, int, int, int, bool]:
    """Where and how big - ``(form)``, ``(w, h)`` or ``(x, y, w, h)`` - and if it is decorated."""
    numbers = [int(a) for a in args if isinstance(a, (int, float)) and not isinstance(a, bool)]
    if len(numbers) >= 4:
        x, y, w, h = numbers[:4]
    elif len(numbers) >= 2:
        x, y, (w, h) = gStyle.GetCanvasDefX(), gStyle.GetCanvasDefY(), numbers[:2]
    else:
        form = numbers[0] if numbers else 1
        x = y = 10 * form
        w, h = (gStyle.GetCanvasDefW(), gStyle.GetCanvasDefH()) if form <= 1 else (500, 500)
    return x, y, abs(w), abs(h), w > 0


def _given_name(name: str | bool | None) -> str:
    """The name a canvas is made with: the one given, ``new TCanvas()``'s name from gROOT, and
    for ROOT's build flag - ``new TCanvas(kFALSE)`` - no name at all, a canvas there to be
    streamed into, or the default one when the flag is true."""
    if isinstance(name, bool):
        return default_name() if name else ""
    return default_name() if name is None else str(name)


class TCanvas(CanvasSignals, TPad):
    """A canvas: the top pad of a picture, which is saved at its size in pixels.

    >>> c = TCanvas("c", "c", 800, 600)
    >>> c.GetWw(), c.GetWh()
    (796, 572)
    """

    classname = "TCanvas"

    def __init__(self, name: str | bool | None = None, title: str = "", *size: Any) -> None:
        name = _given_name(name)
        if not isinstance(title, str):
            title, size = name, (title, *size)
        super().__init__(name, str(title) or name, 0.0, 0.0, 1.0, 1.0)
        x, y, w, h, decorated = _size(size)
        across, down = DECORATION if decorated else (0, 0)
        self.members.update(
            fFillColor=gStyle.GetCanvasColor(), fBorderMode=gStyle.GetCanvasBorderMode(),
            fBorderSize=gStyle.GetCanvasBorderSize(), fWindowTopX=x, fWindowTopY=y,
            fWindowWidth=w, fWindowHeight=h, fCw=max(w - across, 1), fCh=max(h - down, 1),
        )  # fmt: skip
        for old in [c for c in CANVASES if c.GetName() == self.GetName()]:
            CANVASES.remove(old)  # ROOT deletes a canvas of the same name
        CANVASES.append(self)
        self.__python_owns__ = False
        set_current(self)

    def Draw(self, option: str = "") -> None:
        """``Draw``: a canvas read from a file is listed among the canvases, and current, from
        here on; one made here is already."""
        if self in CANVASES:
            super().Draw(option)
            return
        CANVASES.append(self)
        set_current(self)

    def ToggleEventStatus(self) -> None:
        """``ToggleEventStatus``: the window's status bar, which a canvas with no window lacks."""

    ToggleToolBar = ToggleEditor = ToggleToolTips = ToggleEventStatus

    def Streamer(self, buffer: Any) -> None:
        """``TCanvas::Streamer``: this canvas into a ``TBuffer``, as ROOT's streamer writes one.

        ROOT writes the pad, then the window's sizes and flags, and a canvas that reads them
        back holds those primitives again. This kit's buffer writes a canvas the way a
        ``.root`` file holds one - the pad with the things drawn in it, each with its option -
        so ``c1->Streamer(m)`` puts the canvas in a message whole, and a canvas reading a
        buffer that carries one takes the primitives it carries. A buffer carrying no canvas
        leaves the canvas reading it as it was, rather than given primitives that are not its
        own.
        """
        if not buffer.IsReading():
            buffer.WriteObject(self)
            return
        held = buffer.ReadObjectAny()
        if isinstance(held, TCanvas):
            self.primitives = list(held.primitives)

    @staticmethod
    def SaveAll(pads: Any = None, filename: Any = "allcanvases.pdf", option: Any = "") -> bool:
        """``TCanvas::SaveAll``: the pads - every canvas, when none are given - to one file a
        page each (PDF, PostScript), to one ROOT file, or each to its own picture, numbered
        by the name's ``%d`` - put before the extension when the name has none."""
        chosen = list(pads) if pads else list(CANVASES)
        name = str(filename)
        if not chosen:
            return False
        kind = name.rpartition(".")[2].lower()
        if kind == "root":
            _all_written(chosen, name)
        elif kind in ("pdf", "ps"):
            _all_pages(chosen, name, str(option))
        else:
            pattern = name if "%" in name else "%d.".join(name.rsplit(".", 1))
            for at, pad in enumerate(chosen):
                pad.SaveAs(pattern % at, str(option))
        return True

    def HighlightConnect(self, slot: Any) -> None:
        """``HighlightConnect(slot)``: the function ROOT calls as the mouse moves over a
        highlighted histogram or graph. A batch canvas has no mouse, so - as in ROOT's batch -
        it is kept and never called."""
        self.__dict__["_highlight_slot"] = str(slot)

    def UseGL(self) -> bool:
        """``UseGL``: false - pads here are drawn without OpenGL, as ROOT's are in batch."""
        return False

    def IsWeb(self) -> bool:
        """``IsWeb``: false - no canvas here is shown in a browser."""
        return False

    def GetWw(self) -> int:
        return int(self.members["fCw"])

    def GetWh(self) -> int:
        return int(self.members["fCh"])

    def GetWindowWidth(self) -> int:
        return int(self.members["fWindowWidth"])

    def GetWindowHeight(self) -> int:
        return int(self.members["fWindowHeight"])

    def GetWindowTopX(self) -> int:
        return int(self.members["fWindowTopX"])

    def GetWindowTopY(self) -> int:
        return int(self.members["fWindowTopY"])

    def SetCanvasSize(self, ww: int, wh: int) -> bool:
        """The drawing area's own size, in pixels."""
        self.members.update(fCw=int(ww), fCh=int(wh))
        return True

    def SetWindowSize(self, ww: int, wh: int) -> None:
        """The window's size, and so the drawing area's, less the decoration."""
        self.members.update(fWindowWidth=int(ww), fWindowHeight=int(wh))
        self.members.update(fCw=int(ww) - DECORATION[0], fCh=int(wh) - DECORATION[1])

    def SetWindowPosition(self, x: int, y: int) -> None:
        self.members.update(fWindowTopX=int(x), fWindowTopY=int(y))

    def Close(self, option: str = "") -> None:
        super().Close(option)
        if self in CANVASES:
            CANVASES.remove(self)

    def _destruct(self) -> None:
        """``~TCanvas``: closed, if it had not been - and said to be closed even so."""
        self.Close()

    def Clear(self, option: str = "") -> None:
        super().Clear(option)
        self.Cleared(self)

    def IsBatch(self) -> bool:
        return True

    def SetBatch(self, batch: bool = True) -> None:
        """Nothing: every canvas here is a batch canvas."""

    def Show(self) -> None:
        """Nothing: a batch canvas has no window to show."""

    def Iconify(self) -> None:
        """Nothing: a batch canvas has no window to shrink."""

    def SetRealAspectRatio(self, axis: int = 1) -> bool:
        return True

    def SetGrayscale(self, set: bool = True) -> None:
        """``SetGrayscale``: draw every colour as its grey - ``TColor::GetGrayscale``'s
        weighting of red, green and blue - from now on, or no longer."""
        from ...canvas.model import GRAYSCALE

        self.SetBit(GRAYSCALE, bool(set))

    def IsGrayscale(self) -> bool:
        from ...canvas.model import GRAYSCALE

        return self.TestBit(GRAYSCALE)

    def __repr__(self) -> str:
        return f"<TCanvas {self.GetName()!r} {self.GetWw()}x{self.GetWh()}>"


def default_name() -> str:
    """The name a default canvas gets: ``gROOT->GetDefCanvasName()`` - ``c1``, or
    ``Canvas_1`` once a browser is open - or that name with ``_n2`` and on after it
    when a canvas has it already."""
    from ..core.troot import gROOT

    names = {c.GetName() for c in CANVASES}
    base = gROOT.GetDefCanvasName()
    name, number = base, 1
    while name in names:
        number += 1
        name = f"{base}_n{number}"
    return name


def default_canvas() -> TCanvas:
    """``gROOT->MakeDefCanvas()``: ``c1``, or ``c1_n2`` and on when there is one already.

    ROOT says so on standard error, with two spaces after the colon, and a
    macro's output that is compared with ROOT's reference has the line in it.
    """
    name = default_name()
    made = TCanvas(name, name, gStyle.GetCanvasDefX(), gStyle.GetCanvasDefY(),
                   gStyle.GetCanvasDefW(), gStyle.GetCanvasDefH())  # fmt: skip
    from ..core.messages import message

    message("Info", "TCanvas::MakeDefCanvas", " created default TCanvas with name %s", name)
    return made


def _all_written(pads: list[Any], filename: str) -> None:
    """The pads to one ROOT file, made afresh, each under its own name - and ROOT's word that
    the file is there."""
    from ..core.files import TFile
    from ..core.messages import message

    made = TFile(filename, "RECREATE")
    for pad in pads:
        pad.Write()
    made.Close()
    message("Info", "TCanvas::SaveAll", "ROOT file %s has been created", filename)


def _all_pages(pads: list[Any], filename: str, option: str) -> None:
    """The pads a page each of one document: opened with the first, closed with the last."""
    if len(pads) == 1:
        pads[0].Print(filename, option)
        return
    for at, pad in enumerate(pads):
        bracket = "(" if at == 0 else ")" if at == len(pads) - 1 else ""
        pad.Print(filename + bracket, option)
