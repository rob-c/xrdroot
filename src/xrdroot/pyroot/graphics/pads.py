"""``TPad``: a rectangle of a canvas, what is drawn in it, and ``gPad``.

A pad is kept as a saved one is read: its members by ROOT's names - where
it sits (``fXlowNDC``...), its margins, ``fLogy``, ``fGridx``, its fill -
and its primitives, each with the option it was drawn with. Drawing one
hands it to :mod:`xrdroot.canvas` as a pad ROOT had written, so a live
pad and a saved one are drawn by the same code.

``gPad`` is whichever pad is current: the canvas made last, or the pad
``cd`` went to.
"""

from __future__ import annotations

from typing import Any, ClassVar

from .drawn import Drawn
from .padpixels import PadPixels
from .signals import Signals
from .style import gStyle

__all__ = ["CANVASES", "TPad", "current", "find_anywhere", "gPad", "set_current"]

#: ``TObject::kMustCleanup``: the bit ``TPad::Add`` sets on what it is given.
MUST_CLEANUP = 1 << 3
#: The canvases made and not closed, oldest first: ``gROOT->GetListOfCanvases()``.
CANVASES: list[Any] = []
_CURRENT: list[Any] = [None]


def current() -> Any:
    """The current pad, or ``None`` before any canvas is made."""
    return _CURRENT[0]


def set_current(pad: Any) -> None:
    _CURRENT[0] = pad


def _members(name: str, title: str, place: tuple[float, float, float, float]) -> dict[str, Any]:
    """A pad's members, as ``gStyle`` makes a new one."""
    xlow, ylow, xup, yup = place
    return {
        "fName": name, "fTitle": title, "fBits": 0x03000000,
        "fXlowNDC": xlow, "fYlowNDC": ylow, "fWNDC": xup - xlow, "fHNDC": yup - ylow,
        "fLeftMargin": gStyle.GetPadLeftMargin(), "fRightMargin": gStyle.GetPadRightMargin(),
        "fBottomMargin": gStyle.GetPadBottomMargin(), "fTopMargin": gStyle.GetPadTopMargin(),
        "fX1": 0.0, "fY1": 0.0, "fX2": 1.0, "fY2": 1.0,
        "fLogx": gStyle.GetOptLogx(), "fLogy": gStyle.GetOptLogy(), "fLogz": gStyle.GetOptLogz(),
        "fGridx": gStyle.GetPadGridX(), "fGridy": gStyle.GetPadGridY(),
        "fTickx": gStyle.GetPadTickX(), "fTicky": gStyle.GetPadTickY(),
        "fFillColor": gStyle.GetPadColor(), "fFillStyle": 1001,
        "fLineColor": 1, "fLineStyle": 1, "fLineWidth": 1,
        "fBorderMode": gStyle.GetPadBorderMode(), "fBorderSize": gStyle.GetPadBorderSize(),
        "fFrameFillColor": gStyle.GetFrameFillColor(),
        "fFrameFillStyle": gStyle.GetFrameFillStyle(),
        "fFrameLineColor": gStyle.GetFrameLineColor(),
        "fFrameLineWidth": gStyle.GetFrameLineWidth(),
        "fFrameLineStyle": gStyle.GetFrameLineStyle(),
        "fFrameBorderMode": gStyle.GetFrameBorderMode(),
        "fFrameBorderSize": gStyle.GetFrameBorderSize(),
        "fTheta": 30.0, "fPhi": 30.0,
    }  # fmt: skip


#: The pad's members a macro sets and gets by name: ``SetLeftMargin`` is ``fLeftMargin``.
PAD_FIELDS = {
    "LeftMargin": float, "RightMargin": float, "BottomMargin": float, "TopMargin": float,
    "Logx": int, "Logy": int, "Logz": int, "Gridx": int, "Gridy": int,
    "Tickx": int, "Ticky": int, "BorderMode": int, "BorderSize": int,
    "FrameFillColor": int, "FrameFillStyle": int, "FrameLineColor": int,
    "FrameLineWidth": int, "FrameLineStyle": int, "FrameBorderMode": int,
    "FrameBorderSize": int, "Theta": float, "Phi": float,
    "XlowNDC": float, "YlowNDC": float, "WNDC": float, "HNDC": float,
    "X1": float, "Y1": float, "X2": float, "Y2": float,
}  # fmt: skip
#: The setters ROOT gives a default argument of one: ``SetLogy()`` is ``SetLogy(1)``.
SWITCHES = ("Logx", "Logy", "Logz", "Gridx", "Gridy", "Tickx", "Ticky")


class TPad(PadPixels, Signals, Drawn):
    """A pad: a rectangle of its canvas, with margins round a frame, and what it draws."""

    classname = "TPad"
    groups: ClassVar[tuple[str, ...]] = ("line", "fill")
    fields: ClassVar[dict[str, type]] = PAD_FIELDS

    def __init__(
        self, name: str = "", title: str = "", xlow: float = 0.0, ylow: float = 0.0,
        xup: float = 1.0, yup: float = 1.0, color: int = -1, bordersize: int = -1,
        bordermode: int = -2,
    ) -> None:  # fmt: skip
        super().__init__()
        self.members.update(_members(str(name), str(title), (xlow, ylow, xup, yup)))
        for member, value, unset in (
            ("fFillColor", color, -1), ("fBorderSize", bordersize, -1),
            ("fBorderMode", bordermode, -2),
        ):  # fmt: skip
            if value != unset:
                self.members[member] = int(value)
        #: What the pad draws, in order, each with the option it was drawn with.
        self.primitives: list[tuple[Any, str]] = []
        #: The pad this one is drawn in, and its number there.
        self.mother: TPad | None = None
        self.number = 0
        #: The stats boxes and title made when it was last drawn, by what each is of.
        self.made: dict[str, Any] = {}
        #: How many things the pad drew when its title was made, which is where ROOT's list has
        #: the title from then on: after those, and before whatever is drawn next.
        self.titled = 0
        #: Whether it was last drawn with axes, and so has their range, whatever ``Range`` said
        #: before.
        self.painted = False

    def __getattr__(self, name: str) -> Any:
        if name.startswith("Set") and name[3:] in SWITCHES:
            member = f"f{name[3:]}"
            return lambda value=1: self.members.__setitem__(member, int(value))
        return super().__getattr__(name)

    # -- where it is, and whose ---------------------------------------------------

    def cd(self, subpadnumber: int = 0) -> TPad:
        """Make this pad current, or the ``n``-th pad ``Divide`` made in it."""
        if subpadnumber:
            found = self.GetPad(subpadnumber)
            if found is None:
                return self  # ROOT leaves gPad where it was for a pad that is not there
            set_current(found)
            return found
        set_current(self)
        return self

    def GetPad(self, subpadnumber: int) -> TPad | None:
        return next((pad for pad in self.pads() if pad.number == subpadnumber), None)

    def pads(self) -> list[TPad]:
        return [obj for obj, _ in self.primitives if isinstance(obj, TPad)]

    def GetMother(self) -> TPad:
        return self.mother or self

    def GetCanvas(self) -> Any:
        pad = self
        while pad.mother is not None:
            pad = pad.mother
        return pad

    def GetNumber(self) -> int:
        return self.number

    def _absolute(self) -> tuple[float, float, float, float]:
        """``fAbsXlowNDC``, ``fAbsYlowNDC``, ``fAbsWNDC``, ``fAbsHNDC``: where the pad sits in
        its canvas, each mother's place and size taken in turn - the canvas all of itself."""
        if self.mother is None:
            return 0.0, 0.0, 1.0, 1.0
        x, y, w, h = self.mother._absolute()
        get = self.members.get
        return (x + float(get("fXlowNDC", 0.0)) * w, y + float(get("fYlowNDC", 0.0)) * h,
                float(get("fWNDC", 1.0)) * w, float(get("fHNDC", 1.0)) * h)  # fmt: skip

    def GetPadPar(self, xlow: Any, ylow: Any, xup: Any, yup: Any) -> None:
        """``GetPadPar(xlow, ylow, xup, yup)``: the pad's corners in its mother's NDC."""
        from ..core.refs import store

        get = self.members.get
        x, y = float(get("fXlowNDC", 0.0)), float(get("fYlowNDC", 0.0))
        store(xlow, x)
        store(ylow, y)
        store(xup, x + float(get("fWNDC", 1.0)))
        store(yup, y + float(get("fHNDC", 1.0)))

    def GetAbsXlowNDC(self) -> float:
        return self._absolute()[0]

    def GetAbsYlowNDC(self) -> float:
        return self._absolute()[1]

    def GetAbsWNDC(self) -> float:
        return self._absolute()[2]

    def GetAbsHNDC(self) -> float:
        return self._absolute()[3]

    def SetPad(self, xlow: float, ylow: float, xup: float, yup: float) -> None:
        self.members.update(fXlowNDC=xlow, fYlowNDC=ylow, fWNDC=xup - xlow, fHNDC=yup - ylow)

    def SetMargin(self, left: float, right: float, bottom: float, top: float) -> None:
        self.members.update(fLeftMargin=left, fRightMargin=right)
        self.members.update(fBottomMargin=bottom, fTopMargin=top)

    def SetGrid(self, valuex: int = 1, valuey: int = 1) -> None:
        self.members.update(fGridx=int(valuex), fGridy=int(valuey))

    def SetHighLightColor(self, color: int = 2) -> None:
        """``SetHighLightColor(color)``: store the pad's highlight colour index."""
        self.members["fHighLightColor"] = int(color)

    def GetHighLightColor(self) -> int:
        """``GetHighLightColor()``: the pad's highlight colour index."""
        return int(self.members.get("fHighLightColor", 2))

    def SetTicks(self, valuex: int = 1, valuey: int = 1) -> None:
        self.members.update(fTickx=int(valuex), fTicky=int(valuey))

    def Range(self, x1: float, y1: float, x2: float, y2: float) -> None:
        """The pad's own coordinates, for what is drawn in them with no frame."""
        ends = float(x1), float(y1), float(x2), float(y2)
        self.members.update(zip(("fX1", "fY1", "fX2", "fY2"), ends, strict=True))
        self.members.update(zip(("fUxmin", "fUymin", "fUxmax", "fUymax"), ends, strict=True))
        self.painted = False
        self.RangeChanged()

    def SetEditable(self, mode: bool = True) -> None:
        self.members["fEditable"] = bool(mode)

    def IsEditable(self) -> bool:
        return bool(self.members.get("fEditable", True))

    def SetFixedAspectRatio(self, fixed: bool = True) -> None:
        self.members["fFixedAspectRatio"] = bool(fixed)

    # -- what it holds -------------------------------------------------------------

    def Divide(
        self, nx: int = 1, ny: int = 1, xmargin: float = 0.01, ymargin: float = 0.01,
        color: int = 0,
    ) -> None:  # fmt: skip
        """``nx`` by ``ny`` pads in this one, numbered from the top left, row by row."""
        before = current()
        self.Clear()
        set_current(before)
        dx, dy = 1.0 / max(int(nx), 1), 1.0 / max(int(ny), 1)
        for row in range(int(ny)):
            for column in range(int(nx)):
                x1, y2 = column * dx + xmargin, 1.0 - row * dy - ymargin
                x2, y1 = x1 + dx - 2 * xmargin, max(y2 - dy + 2 * ymargin, 0.0)
                number = row * int(nx) + column + 1
                name = f"{self.GetName()}_{number}"
                pad = TPad(name, name, x1, y1, x2, y2, color or self.members["fFillColor"])
                self._adopt(pad, number)

    def DivideRatios(self, nrows: int, ncolumns: int, widthRatios: Any = (),
                     heightRatios: Any = (), canvasTopMargin: float = 0.0,
                     canvasLeftMargin: float = 0.0) -> None:  # fmt: skip
        """``DivideRatios``: ``nrows`` pads across and ``ncolumns`` down, each column as wide and
        each row as high as its ratio of the pad says - evenly, given none - numbered from the
        top left, row by row, after the margins left at the top and the left."""
        before = current()
        self.Clear()
        set_current(before)
        widths = [float(v) for v in widthRatios][: int(nrows)] or [1.0 / int(nrows)] * int(nrows)
        heights = ([float(v) for v in heightRatios][: int(ncolumns)]
                   or [1.0 / int(ncolumns)] * int(ncolumns))  # fmt: skip
        number, y = 1, 1.0 - float(canvasTopMargin)
        for high in heights:
            x = float(canvasLeftMargin)
            for wide in widths:
                name = f"{self.GetName()}_{number}"
                self._adopt(TPad(name, name, x, y - high, x + wide, y), number)
                number, x = number + 1, x + wide
            y -= high

    def _adopt(self, pad: TPad, number: int = 0) -> None:
        pad.mother, pad.number = self, number
        self.primitives.append((pad, ""))

    def Draw(self, option: str = "") -> None:
        """Draw this pad in the current one; a canvas is drawn already."""
        parent = current()
        if parent is None or self.mother is not None or parent.GetCanvas() is self.GetCanvas():
            return  # drawn already: in its own canvas, or it is the canvas the current pad is in
        parent._adopt(self)

    def Clear(self, option: str = "") -> None:
        """Take everything out of the pad, pads and all, and make it current."""
        del option
        self.primitives = []
        self.made = {}
        self.members.pop("fView", None)
        set_current(self)

    def AddExec(self, name: str, command: str) -> None:
        """``AddExec``: a ``TExec`` ROOT runs at each mouse event in the pad - which, with no
        mouse here, as in batch, is kept and never run."""
        from .texec import TExec

        self.__dict__.setdefault("_execs", []).append(TExec(name, command))

    def GetListOfExecs(self) -> list[Any]:
        return list(self.__dict__.get("_execs", []))

    def DeleteExec(self, name: str) -> None:
        self._execs = [one for one in self.GetListOfExecs() if one.GetName() != name]

    def GetView(self) -> Any:
        """The pad's 3-D view (``TView::CreateView``, or drawing a geometry, made it), or None."""
        return self.members.get("fView")

    def SetView(self, view: Any = None) -> None:
        self.members["fView"] = view

    def add(self, obj: Any, option: str) -> None:
        """Put ``obj`` in this pad, drawn with ``option`` - marked, as ROOT marks whatever a
        pad holds, to be taken out of it should it be deleted."""
        if isinstance(obj, Drawn):
            obj.SetBit(MUST_CLEANUP)
        self.primitives.append((obj, str(option)))

    def Add(self, obj: Any, option: str = "", modified: bool = True) -> None:
        """``TPad::Add``: ``obj`` put in this pad, drawn with ``option`` - as ``Draw`` puts it
        in the current pad, but in this one, which is neither cleared nor made current."""
        if obj is None:
            return
        if isinstance(obj, TPad):
            if obj.mother is None:
                self._adopt(obj)
        else:
            self.add(obj, option)
        if modified:
            self.Modified()

    def Write(self, name: Any = None, option: int = 0, bufsize: int = 0) -> int:
        """``Write``: this pad - a canvas with its window - into the current directory, under
        ``name`` or its own, as :mod:`.padfile` records it."""
        from ..core.directories import current_directory

        return int(current_directory().WriteTObject(self, name, option))

    def GetListOfPrimitives(self) -> Any:
        """The pad's primitives as a ``TList``, each linked with the option it is drawn with."""
        from ..core.collections import TList

        listed = TList()
        for obj, option in self.listed():
            listed.link(obj, option)
        return listed

    def listed(self) -> list[tuple[Any, str]]:
        """What ROOT's list of the pad's primitives holds, each with its option: what it draws
        and, once the pad is painted, the frame before it all and the title where it was made.

        A pad read from a file has those among its primitives already, and one that shows a
        box in three dimensions has no frame. A stats box is not here: it is one of its
        histogram's functions, where :meth:`GetPrimitive` finds it as ROOT's does.
        """
        from ...canvas.legoplot import three_d_kind

        listed = list(self.primitives)
        title, frame = self.made.get("title"), self.made.get("TFrame")
        if title is not None and all(_name_of(obj) != "title" for obj, _ in listed):
            listed.insert(self.titled, (title, title.GetOption()))
        framed = any(isinstance(obj, type(frame)) or three_d_kind(str(option))
                     for obj, option in listed)  # fmt: skip
        return listed if frame is None or framed else [(frame, ""), *listed]

    def FindObject(self, name: Any) -> Any:
        """The object of that name - or that object - in this pad or any pad in it."""
        for obj in self._findable():
            if obj is name or _name_of(obj) == name:
                return obj
            if isinstance(obj, TPad):
                found = obj.FindObject(name)
                if found is not None:
                    return found
        return None

    def GetPrimitive(self, name: str) -> Any:
        return next((obj for obj in self._findable() if _name_of(obj) == name), None)

    def _findable(self) -> list[Any]:
        """What is looked for by name: the primitives, then the stats boxes they were given."""
        listed = [obj for obj, _ in self.listed()]
        return listed + [obj for obj in self.made.values() if obj not in listed]

    def Modified(self, flag: bool = True) -> None:
        newly = bool(flag) and not self.IsModified()
        self.members["fModified"] = bool(flag)
        if newly:
            self.Emit("Modified()")

    def SetSelected(self, pad: Any = None) -> None:
        """``SetSelected``: which pad ROOT's pad editor has selected. There is no editor here, so
        the call a saved canvas' macro ends with runs and nothing changes."""

    def IsOnHeap(self) -> bool:
        """Whether the pad was made with ``new``: ``StartTest`` deletes the old canvas if so."""
        from .drawn import ON_HEAP

        return bool(int(self.members["fBits"]) & ON_HEAP)

    def IsModified(self) -> bool:
        return bool(self.members.get("fModified", False))

    def Update(self) -> None:
        """Work out what drawing the pad makes - its frame, stats boxes and titles - now."""
        from .snapshot import prepare

        prepare(self)
        self.Modified(False)
        viewer = getattr(self, "_viewer3d", None)
        if viewer is not None:
            viewer.PadPaint(self)

    def GetViewer3D(self, type: str = "") -> Any:
        """``GetViewer3D(type)``: ``"ogl"`` the OpenGL viewer of this pad - opened the first
        time - and ``"pad"`` (or nothing) the pad's own drawing of its 3-D objects."""
        from .glviewer import viewer_for_pad

        return viewer_for_pad(self, type)

    def Paint(self, option: str = "") -> None:
        """The pad worked out, and its picture taken by each ``TImageDump`` that is open."""
        from .imagedump import taken

        self.Update()
        taken(self)

    def RedrawAxis(self, option: str = "") -> None:
        """Nothing: the axes are drawn over everything in the pad anyway."""

    def Flush(self) -> None:
        """Nothing: nothing is shown until the pad is saved."""

    def Close(self, option: str = "") -> None:
        if current() is not None and current().GetCanvas() is self.GetCanvas():
            set_current(None)
        self.Closed()

    # -- its frame -------------------------------------------------------------------

    def _frame(self) -> tuple[float, float, float, float]:
        from .snapshot import frame_of

        return frame_of(self)

    def GetUxmin(self) -> float:
        return self._frame()[0]

    def GetUymin(self) -> float:
        return self._frame()[1]

    def GetUxmax(self) -> float:
        return self._frame()[2]

    def GetUymax(self) -> float:
        return self._frame()[3]

    def SetUxmin(self, uxmin: float) -> None:
        """``TPad::SetUxmin``: the low end of the user range, as the next paint draws it."""
        self.members["fUxmin"] = float(uxmin)

    def SetUymin(self, uymin: float) -> None:
        """``TPad::SetUymin``: the low end of the user range, as the next paint draws it."""
        self.members["fUymin"] = float(uymin)

    def SetUxmax(self, uxmax: float) -> None:
        """``TPad::SetUxmax``: the high end of the user range, as the next paint draws it."""
        self.members["fUxmax"] = float(uxmax)

    def SetUymax(self, uymax: float) -> None:
        """``TPad::SetUymax``: the high end of the user range, as the next paint draws it."""
        self.members["fUymax"] = float(uymax)

    def GetFrame(self) -> Any:
        from .snapshot import frame_box

        return frame_box(self)

    def DrawFrame(self, xmin: float, ymin: float, xmax: float, ymax: float, title: str = "") -> Any:
        """An empty histogram framing ``xmin`` to ``xmax`` and ``ymin`` to ``ymax``, drawn."""
        from .frames import frame_histogram

        self.cd()
        made = frame_histogram(xmin, ymin, xmax, ymax, title)
        made.Draw(" ")
        return made

    def BuildLegend(
        self, x1: float = 0.3, y1: float = 0.21, x2: float = 0.3, y2: float = 0.21,
        title: str = "", option: str = "",
    ) -> Any:  # fmt: skip
        """A legend of everything the pad draws that has a title, drawn in it."""
        from .legend import TLegend

        corners = (0.5, 0.67, 0.88, 0.88) if (x1, x2) == (x2, x1) else (x1, y1, x2, y2)
        legend = TLegend(*corners, title)
        for obj, drawn in self.primitives:
            if hasattr(obj, "_xrd") and not isinstance(obj, TPad):
                legend.AddEntry(obj, "", option or _entry_option(drawn))
        self.cd()
        legend.Draw()
        return legend

    # -- pictures -------------------------------------------------------------------

    def SaveAs(self, filename: str = "", option: str = "") -> None:
        from .output import save

        save(self, filename or f"{self.GetName()}.png", option)

    def Print(self, filename: str = "", option: str = "") -> None:
        from .output import save

        save(self, filename or f"{self.GetName()}.ps", option)

    def ls(self, option: str = "") -> None:
        print(f"{self.classname} {self.GetName()}: {self.GetTitle()}")
        for obj, drawn in self.primitives:
            print(f"  {type(obj).__name__} {_name_of(obj)!r} {drawn!r}")

    def __repr__(self) -> str:
        return f"<{self.classname} {self.GetName()!r} of {len(self.primitives)} primitives>"


def _entry_option(option: str) -> str:
    """What ``BuildLegend`` shows of something drawn with ``option``."""
    upper = option.upper()
    return "lp" if "P" in upper and "HIST" not in upper else "lf" if "HIST" in upper else "l"


def _name_of(obj: Any) -> str:
    getter = getattr(obj, "GetName", None)
    if callable(getter):
        return str(getter())
    return str(getattr(getattr(obj, "_xrd", obj), "name", "") or "")


def find_anywhere(name: str) -> Any:
    """The object called ``name`` in the current pad, or in any canvas, or ``None``."""
    pads = ([current()] if current() is not None else []) + list(CANVASES)
    return next((found for pad in pads if (found := pad.FindObject(name)) is not None), None)


class _Current:
    """``gPad``: whichever pad is current, whenever it is asked; false when there is none."""

    def __getattr__(self, name: str) -> Any:
        pad = current()
        if pad is None:
            raise AttributeError(f"gPad is null - no canvas has been made - so it has no {name}")
        return getattr(pad, name)

    def __bool__(self) -> bool:
        return current() is not None

    def __eq__(self, other: object) -> bool:
        return current() is other or (other is None and current() is None)

    def __hash__(self) -> int:
        return id(self)

    def __repr__(self) -> str:
        return repr(current())


gPad: Any = _Current()
