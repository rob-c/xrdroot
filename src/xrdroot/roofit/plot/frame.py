"""``RooPlot``: a frame of one variable, and the data and curves drawn on it.

``x.frame()`` is an empty ``TH1D`` of the variable's range - its bins the
variable's, its title ``A RooPlot of "x"`` - that only draws its axes, and a
list of what was plotted on it, each with its draw option. Each addition
raises the frame's maximum to what it holds plus 5%, and the first data
added fixes how many events, in bins how wide, curves are scaled to.

Drawing a frame draws the histogram with ``FUNC`` - its axes and nothing
else - then each item, then the axes again, exactly as ``RooPlot::Draw``;
what "draw" means is the graphics layer's, installed with :func:`set_drawer`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...cppstd.objects import CppRuntimeError
from ...hist import Histogram
from ..cmdargs import commands
from ..messages import ERROR, INFO, log
from ..printing import RooPrintable, address, g

__all__ = ["AXIS", "Axis", "Legend", "RooPlot", "make_frame", "set_axis",
           "set_drawer", "set_legend"]

#: ``TH1::kNoStats`` and ``TH1::kNoTitle``' neighbour: a frame never has a stats box.
NO_STATS = 1 << 9
#: What drawing an object does: the graphics layer's hook, remembering by default.
DRAWN: list[tuple[Any, str]] = []
_DRAWER: list[Callable[[Any, str], Any]] = [lambda obj, option: DRAWN.append((obj, option))]


def set_drawer(fn: Callable[[Any, str], Any]) -> None:
    """Make ``fn(obj, option)`` what drawing a frame's parts does."""
    _DRAWER[0] = fn


class Legend:
    """A stand-in legend: the corners and every entry, when the kit has not installed
    :class:`xrdroot.pyroot.graphics.TLegend` as what a legend is."""

    def __init__(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self.corners = (float(x1), float(y1), float(x2), float(y2))
        self.attributes: dict[str, Any] = {"BorderSize": 1, "FillStyle": 1001}
        self.entries: list[Any] = []

    def __getattr__(self, name: str) -> Any:
        if name.startswith("Set"):
            return lambda value: self.__dict__["attributes"].__setitem__(name[3:], value)
        raise AttributeError(name)

    def AddEntry(self, obj: Any, label: str = "", option: str = "lpf") -> Any:
        """Remember one entry: the object, labelled by its title when it was not told."""
        title = str(label or getattr(obj, "GetTitle", lambda: "")())
        self.entries.append((obj, title, str(option)))

    def Draw(self, *_args: Any) -> None:
        """A stand-in draws nothing; what the kit installs draws itself."""


#: What makes a legend: the pyroot layer's ``TLegend``, or the stand-in above.
LEGEND: list[Callable[..., Any]] = [Legend]


def set_legend(fn: Callable[..., Any]) -> None:
    """Make ``fn(x1, y1, x2, y2)`` what ``BuildLegend`` builds its legend with."""
    LEGEND[0] = fn


class Axis:
    """An axis of the frame, over its members: the little of ``TAxis`` a macro sets on one."""

    def __init__(self, row: dict[str, Any], owner: Any = None) -> None:
        self._row = row

    def SetTitle(self, title: str = "") -> None:
        self._row["TNamed"]["fTitle"] = str(title)

    def GetTitle(self) -> str:
        return str(self._row["TNamed"]["fTitle"])

    def __getattr__(self, name: str) -> Any:
        member = "f" + name[3:]
        attributes = self.__dict__["_row"]["TAttAxis"]
        if name.startswith("Set") and member in attributes:
            return lambda value, *rest: attributes.__setitem__(
                member, type(attributes[member])(value)
            )
        if name.startswith("Get") and member in attributes:
            return lambda: attributes[member]
        raise AttributeError(f"a RooPlot's axis has no {name} here")


#: What stands for an axis of a frame: the pyroot layer puts its ``TAxis`` here.
AXIS: list[Callable[[dict[str, Any], Any], Any]] = [Axis]


def set_axis(fn: Callable[[dict[str, Any], Any], Any]) -> None:
    AXIS[0] = fn


def _finite_limits(var: Any) -> None:
    """``validateFiniteLimits``: a two-variable frame refuses a variable with no limits.

    ROOT's own sentence, its error topic, and its ``std::runtime_error`` - which
    our translated macros catch as ``CppRuntimeError``.
    """
    if var.hasMin() and var.hasMax():
        return
    said = (
        "RooPlot::RooPlot: cannot create plot for variable without finite limits: "
        f"{var.GetName()}"
    )
    log(None, ERROR, "InputArguments", said)
    raise CppRuntimeError(said)


class RooPlot(RooPrintable):
    """A frame: its axes' histogram, and what was plotted on it.

    ROOT's five constructor shapes are here: ``RooPlot()`` empty,
    ``RooPlot(xmin, xmax[, nBins])`` plain, ``RooPlot(var, xmin, xmax, nBins)``
    over a variable, ``RooPlot(var1, var2)`` over both variables' ranges and
    ``RooPlot(var1, var2, xmin, xmax, ymin, ymax)`` over both with a rectangle
    - as in RooPlot.cxx, the two-variable forms are the plain frame over
    ``var1``'s range with ``var2``'s up the side, titled ``A RooPlot``.
    """

    def __init__(self, *args: Any) -> None:
        if len(args) == 6:
            self._init_two(args[0], args[1], (args[2], args[3]), (args[4], args[5]))
            return
        if len(args) == 2:
            first, second = args
            if isinstance(first, (int, float)) and isinstance(second, (int, float)):
                self._init_plain(first, second)
                return
            _finite_limits(first)
            _finite_limits(second)
            self._init_two(
                first, second, (first.getMin(), first.getMax()),
                (second.getMin(), second.getMax()))
            return
        if len(args) == 3:
            self._init_plain(*args)
            return
        if not args:
            self._init_plain(0.0, 1.0, 100)
            return
        var, low, high, bins = args
        self.var = var
        self.hist = Histogram.book(
            f"frame_{var.GetName()}_{address(self)[2:]}", (int(bins), float(low), float(high))
        )
        th1 = self.hist.members["TH1"]
        th1["fBits"] = NO_STATS
        th1["fXaxis"]["TNamed"]["fTitle"] = var.getTitle(True)
        self.SetTitle(f'A RooPlot of "{var.getTitle()}"')
        self._finish(float(low), float(high), int(bins))

    def _init_plain(self, xmin: float, xmax: float, bins: int = 100) -> None:
        """``RooPlot(xmin, xmax[, nBins])``: the frame without a plot variable, ``A RooPlot``."""
        self.var = None
        self.hist = Histogram.book(
            f"frame_{address(self)[2:]}", (int(bins), float(xmin), float(xmax))
        )
        self.hist.members["TH1"]["fBits"] = NO_STATS
        self.SetTitle("A RooPlot")
        self._finish(float(xmin), float(xmax), int(bins))

    def _init_two(
        self, var1: Any, var2: Any, x: tuple[float, float], y: tuple[float, float]
    ) -> None:
        """``RooPlot(var1, var2[, xmin, xmax, ymin, ymax])``: ``var1`` across, ``var2`` up."""
        self._init_plain(x[0], x[1])
        self.SetMinimum(float(y[0]))
        self.SetMaximum(float(y[1]))
        self.SetXTitle(var1.getTitle(True))
        self.SetYTitle(var2.getTitle(True))

    def _finish(self, low: float, high: float, bins: int) -> None:
        """``initialize()``: the shared tail of ROOT's every constructor."""
        self.items: list[tuple[Any, str, bool]] = []
        self.norm_bin_width = (high - low) / bins
        self.norm_events = 0.0
        self.norm_obj: Any = None
        self.norm_vars: list[Any] | None = None
        self.pad_factor = 0.05
        self._name = self.hist.name

    # -- TObject and TH1 ----------------------------------------------------------

    def GetName(self) -> str:
        return self._name

    def SetName(self, name: str) -> None:
        self._name = str(name)

    def Clone(self, name: Any = None) -> RooPlot:
        """A frame of copies of what this one holds - its histogram and each thing drawn on it."""
        import copy

        made = copy.copy(self)
        made.hist = copy.deepcopy(self.hist)
        made.items = [(copy.deepcopy(obj), option, hidden) for obj, option, hidden in self.items]
        made._name = self._name if name is None else str(name)
        return made

    def GetTitle(self) -> str:
        return str(self.hist.members["TH1"]["TNamed"]["fTitle"])

    def SetTitle(self, title: str) -> None:
        self.hist.members["TH1"]["TNamed"]["fTitle"] = str(title)

    def ClassName(self) -> str:
        return "RooPlot"

    def GetMaximum(self) -> float:
        found = float(self.hist.members["TH1"]["fMaximum"])
        return found if found != -1111.0 else float(max(self.hist.values().max(), 0.0))

    def GetMinimum(self) -> float:
        found = float(self.hist.members["TH1"]["fMinimum"])
        return found if found != -1111.0 else float(min(self.hist.values().min(), 0.0))

    def SetMaximum(self, value: float = -1111.0) -> None:
        self.hist.members["TH1"]["fMaximum"] = float(value)

    def SetMinimum(self, value: float = -1111.0) -> None:
        self.hist.members["TH1"]["fMinimum"] = float(value)

    def GetNbinsX(self) -> int:
        return int(self.hist.members["TH1"]["fXaxis"]["fNbins"])

    def GetXmin(self) -> float:
        return float(self.hist.members["TH1"]["fXaxis"]["fXmin"])

    def GetXmax(self) -> float:
        return float(self.hist.members["TH1"]["fXaxis"]["fXmax"])

    def axis(self, which: str) -> dict[str, Any]:
        """The members of the ``"x"`` or ``"y"`` axis, which the pyroot layer's ``TAxis`` edits."""
        return self.hist.members["TH1"][f"f{which.upper()}axis"]  # type: ignore[no-any-return]

    def GetXaxis(self) -> Any:
        return AXIS[0](self.axis("x"), self.hist)

    def GetYaxis(self) -> Any:
        return AXIS[0](self.axis("y"), self.hist)

    def SetXTitle(self, title: str) -> None:
        self.axis("x")["TNamed"]["fTitle"] = str(title)

    def SetYTitle(self, title: str) -> None:
        self.axis("y")["TNamed"]["fTitle"] = str(title)

    def getPlotVar(self) -> Any:
        return self.var

    def Write(self, name: str = "", option: int = 0, bufsize: int = 0) -> int:
        """``Write``: into whatever directory is current, as a workspace is.

        A plot is written by the ROOT layer, which owns the directories; this asks it for
        the current one rather than importing the layer above.
        """
        from ... import plugins

        current = plugins.lookup("roofit.current_directory")
        write = getattr(current(), "WriteTObject", None) if current is not None else None
        return int(write(self, name or self.GetName())) if write is not None else 0

    def getFitRangeNEvt(self, low: Any = None, high: Any = None) -> Any:
        if low is None or self.norm_obj is None:
            return self.norm_events
        return (
            self.norm_events
            * self.norm_obj.events_between(low, high)
            / self.norm_obj.fit_range_events()
        )

    def getFitRangeBinW(self) -> float:
        return self.norm_bin_width

    def getPadFactor(self) -> float:
        return self.pad_factor

    def setPadFactor(self, factor: float) -> None:
        self.pad_factor = float(factor)

    # -- adding -------------------------------------------------------------------

    def update_y_axis(self, ymin: float, ymax: float, label: str) -> None:
        """``updateYAxis``: room above for what was added, and its label if the axis has none."""
        if self.GetMinimum() == 0 and ymin > 0:
            ymin = 0.0
        pad = self.pad_factor * (ymax - ymin)
        ymax += pad
        if ymin < 0:
            ymin -= pad
        if self.GetMaximum() < ymax:
            self.SetMaximum(ymax)
            self.hist.members["TArrayD"][1] = ymax  # RooFit's SetBinContent(1, ymax), for unzooming
        if self.GetMinimum() > ymin:
            self.SetMinimum(ymin)
        if not self.axis("y")["TNamed"]["fTitle"]:
            self.axis("y")["TNamed"]["fTitle"] = label

    def add_plotable(
        self, item: Any, option: str, invisible: bool = False, refresh: bool = True
    ) -> None:
        """``addPlotable``: a data histogram or a curve, and what it does to the frame."""
        ys, lows, highs = item.y, *_bars(item)
        self.update_y_axis(float((ys - lows).min()), float((ys + highs).max()), item.y_label)
        if hasattr(item, "fit_range_events"):
            self._normalise_to(item, refresh)
        self.items.append((item, option, invisible))

    def addPlotable(
        self, item: Any, option: str = "", invisible: bool = False, refreshNorm: bool = False
    ) -> None:
        """``addPlotable(hist, "P")``: a residual or pull histogram, say, put on the frame."""
        self.add_plotable(item, option, invisible, refreshNorm)

    def _normalise_to(self, item: Any, refresh: bool) -> None:
        """``updateFitRangeNorm``: the first data - or new data, if asked - set the curves'
        scale."""
        events = item.fit_range_events()
        if self.norm_events != 0:
            if not refresh:
                return
            factor = self.norm_bin_width / item.fit_range_bin_width()
            if abs(events / factor - self.norm_events) > 1e-6:
                log(
                    self,
                    INFO,
                    "Plotting",
                    f"RooPlot::updateFitRangeNorm: New event count of "
                    f"{g(events / factor)} will supersede previous event count of "
                    f"{g(self.norm_events)} for normalization of PDF projections",
                )
            self.norm_events = events / factor
        else:
            self.norm_events = events
            if item.fit_range_bin_width():
                self.norm_bin_width = item.fit_range_bin_width()
        self.norm_obj = item

    def addObject(self, obj: Any, option: str = "", invisible: bool = False) -> None:
        self.items.append((obj, option, bool(invisible)))

    def addTH1(self, hist: Any, option: str = "", invisible: bool = False) -> None:
        """A histogram drawn over the frame - ``SAME``, unless said - the y axis made room for."""
        option = str(option or "").upper()
        if "SAME" not in option:
            option += "SAME"
        if hasattr(type(hist), "GetMinimum"):  # a histogram: room made for it on the y axis
            title = hist.GetYaxis().GetTitle() if hasattr(hist, "GetYaxis") else ""
            self.update_y_axis(float(hist.GetMinimum()), float(hist.GetMaximum()), title)
        self.items.append((hist, option, bool(invisible)))

    def update_norm_vars(self, variables: Any) -> None:
        if self.norm_vars is None:
            self.norm_vars = list(variables)

    def chiSquare(self, *args: Any) -> float:
        """``chiSquare(nFitParam=0)`` or ``chiSquare(curvename, histname, nFitParam=0)``: the
        last - or the named - curve against the last - or the named - data, per degree of
        freedom."""
        from .residuals import chi_square

        if args and isinstance(args[0], (int, float)):
            return chi_square(self, None, None, int(args[0]))
        names = [*args[:2], None, None][:2]
        return chi_square(self, names[0], names[1], int(args[2]) if len(args) > 2 else 0)

    def residHist(
        self, histname: Any = None, curvename: Any = None, normalize: bool = False,
        useAverage: bool = True,
    ) -> Any:  # fmt: skip
        """The data less the curve, point by point: ``RooPlot::residHist``."""
        from .residuals import residuals

        return residuals(self, histname, curvename, normalize, useAverage)

    def pullHist(self, histname: Any = None, curvename: Any = None, useAverage: bool = True) -> Any:
        """The data less the curve in units of the data's errors: ``RooPlot::pullHist``."""
        return self.residHist(histname, curvename, True, useAverage)

    def findObject(self, name: Any = None, kind: Any = None) -> Any:
        """The item called ``name`` - or the last item, for none - optionally of a kind."""
        found = [obj for obj, _, _ in self.items if _matches(obj, name, kind)]
        return found[-1] if found else None

    def getObject(self, index: int) -> Any:
        return self.items[index][0]

    def numItems(self) -> int:
        return len(self.items)

    def nameOf(self, index: int) -> str:
        return str(self.items[index][0].GetName())

    def getDrawOptions(self, name: str) -> str:
        return next((option for obj, option, _ in self.items if obj.GetName() == name), "")

    def setDrawOptions(self, name: str, options: str) -> bool:
        for index, (obj, _, invisible) in enumerate(self.items):
            if obj.GetName() == name:
                self.items[index] = (obj, str(options), invisible)
                return True
        return False

    def setInvisible(self, name: str, flag: bool = True) -> None:
        for index, (obj, option, _) in enumerate(self.items):
            if obj.GetName() == name:
                self.items[index] = (obj, option, bool(flag))

    def remove(self, name: Any = None, deleteToo: bool = True) -> None:
        target = self.findObject(name)
        self.items = [item for item in self.items if item[0] is not target]

    # -- drawing ------------------------------------------------------------------

    def BuildLegend(self) -> Any:
        """``BuildLegend``: a legend of everything drawn on the frame, unfilled and
        borderless - the corners ROOT's own tutorials leave it at, and one entry
        per item, labelled by the item's title."""
        legend = LEGEND[0](0.5, 0.7, 0.9, 0.9)
        legend.SetBorderSize(0)
        legend.SetFillStyle(0)
        for obj, _option, _invisible in self.items:
            legend.AddEntry(obj)
        return legend

    def Draw(self, option: str = "") -> None:
        """``RooPlot::Draw``: the axes, every visible item, the axes again."""
        same = "same" in str(option).lower()
        _DRAWER[0](self.hist, "FUNCSAME" if same else "FUNC")
        for obj, opt, invisible in self.items:
            if not invisible:
                _DRAWER[0](obj, opt or ("LP" if hasattr(obj, "x") else ""))
        _DRAWER[0](self.hist, "AXISSAME")

    def printName(self) -> str:
        return self._name

    def printTitle(self) -> str:
        return self.GetTitle()

    def printClassName(self) -> str:
        return "RooPlot"

    def printValue(self) -> str:
        return "(" + ",".join(obj.GetName() for obj, _, _ in self.items) + ")"


def _bars(item: Any) -> tuple[Any, Any]:
    errors = getattr(item, "errors", None)
    if errors is None:
        return 0.0 * item.y, 0.0 * item.y
    return errors()  # type: ignore[no-any-return]


def _matches(obj: Any, name: Any, kind: Any) -> bool:
    if name and obj.GetName() != str(name):
        return False
    return kind is None or obj.ClassName() == getattr(kind, "__name__", str(kind))


def _extent(var: Any, numbers: list[Any]) -> tuple[Any, Any, int]:
    """``frame(nbins)``, ``frame(low, high[, nbins])``: the range and bins, else the variable's."""
    if len(numbers) == 1:
        return var.getMin(), var.getMax(), int(numbers[0])
    if len(numbers) >= 2:
        bins = int(numbers[2]) if len(numbers) > 2 else var.getBins()
        return float(numbers[0]), float(numbers[1]), bins
    return var.getMin(), var.getMax(), var.getBins()


def make_frame(var: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> RooPlot:
    """``var.frame(...)``: ``frame(nbins)``, ``frame(low, high, nbins)``, or options."""
    numbers = [a for a in args if isinstance(a, (int, float))]
    options = commands([a for a in args if not isinstance(a, (int, float))], kwargs)
    low, high, bins = _extent(var, numbers)
    if "Range" in options:
        rng = options.args("Range")
        low, high = (var.getMin(rng[0]), var.getMax(rng[0])) if isinstance(rng[0], str) else rng[:2]
    bins = int(options.get("Bins", 0, bins))
    frame = RooPlot(var, float(low), float(high), bins)
    if "Title" in options:
        frame.SetTitle(str(options.get("Title")))
    if "Name" in options:
        frame.SetName(str(options.get("Name")))
    return frame
