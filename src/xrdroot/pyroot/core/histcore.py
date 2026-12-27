"""What every ``TH1`` is before it holds anything: made, named, kept in a directory.

ROOT's constructors take a name, a title, then per axis either a count and
two ends or a count and an array of edges; that is read here into the axes
:meth:`xrdroot.Histogram.book` takes. A histogram made while
``TH1::AddDirectoryStatus()`` is on goes into the current directory -
replacing, with ROOT's warning, one of its name - and ``SetDirectory`` moves
it or, given ``nullptr``, takes it out.
"""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np

from .directories import current_directory
from .objects import Indent, renamed

__all__: list[str] = []

#: The bits of ``fBits`` a wrapper may change: the upper byte is ROOT's own.
BIT_MASK = 0x00FFFFFF
#: ``TH1::kNoStats``: draw no statistics box.
NO_STATS = 1 << 9
#: ``TH1::kIsZoomed``, ``kNoTitle``, ``kIsAverage``: bits a script sets and drawing reads.
NO_TITLE = 1 << 17


def axis_specs(args: tuple[Any, ...], dimensions: int) -> tuple[list[Any], tuple[Any, ...]]:
    """Each axis ROOT's constructor arguments describe, and the arguments left over.

    A count followed by an array is variable binning, the first ``n + 1``
    edges of the array; a count followed by two numbers is even binning.
    """
    specs: list[Any] = []
    at = 0
    for _ in range(dimensions):
        count = int(args[at])
        if np.ndim(args[at + 1]) > 0:
            specs.append(list(np.asarray(args[at + 1], dtype=np.float64)[: count + 1]))
            at += 2
        else:
            specs.append((count, float(args[at + 1]), float(args[at + 2])))
            at += 3
    return specs, args[at:]


#: ``ROOT::Experimental::ObjectAutoRegistrationEnabled``: whether a new histogram joins
#: the current directory. ROOT 6.40 keeps its ROOT 6 behaviour on by default.
_auto_registration: list[bool] = [True]


def auto_registration_enabled() -> bool:
    """Whether ROOT's experimental automatic registration into the current directory is on."""
    return _auto_registration[0]


def set_auto_registration(enabled: bool) -> None:
    """Turn ROOT's automatic registration of newly booked objects on or off."""
    _auto_registration[0] = bool(enabled)


#: ROOT's constructor arguments by the names PyROOT lets a script give them.
KEYWORDS = ("name", "title", "nbinsx", "xlow", "xup", "nbinsy", "ylow", "yup",
            "nbinsz", "zlow", "zup")  # fmt: skip
#: The names that stand for an axis's low and high edge together, as an array of edges.
EDGES = {"xbins": ("xlow", "xup"), "ybins": ("ylow", "yup"), "zbins": ("zlow", "zup")}


def positional(args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[Any, ...]:
    """ROOT's arguments given by name - ``nbinsx=100, xlow=0, xup=1`` - put in their places."""
    if not kwargs:
        return args
    named = dict(zip(KEYWORDS, args, strict=False))
    named.update(kwargs)
    order = list(KEYWORDS)
    for edges, (low, high) in EDGES.items():
        if edges in named:
            order[order.index(low)] = edges
            order.remove(high)
    unknown = sorted(set(named) - set(order))
    if unknown:
        raise TypeError(f"ROOT's histogram constructors take no argument {unknown[0]!r}")
    return tuple(named[key] for key in order if key in named) + args[len(KEYWORDS) :]


#: ``TH1::UseCurrentStyle``: the attributes a histogram made in a session takes
#: from ``gStyle``, by the base that keeps each, against the style's field.
STYLED = {
    "TAttLine": {
        "fLineColor": "HistLineColor",
        "fLineStyle": "HistLineStyle",
        "fLineWidth": "HistLineWidth",
    },
    "TAttFill": {"fFillColor": "HistFillColor", "fFillStyle": "HistFillStyle"},
    "TAttMarker": {
        "fMarkerColor": "MarkerColor",
        "fMarkerStyle": "MarkerStyle",
        "fMarkerSize": "MarkerSize",
    },
}


#: Who warns of an axis of no bins - ``TH1``'s constructor for the x axis, the class's own for
#: the others - and what the count is called there.
_UNCOUNTED = (("TH1::TH1", "nbins"), ("TH2::TH2", "nbinsy"), ("TH3::TH3", "nbinsz"))


def _counted(specs: list[Any], dim: int) -> list[Any]:
    """Each evenly binned axis asked for no bins - or fewer - given one, with ROOT's warning."""
    from .messages import message

    found = list(specs)
    for at, spec in enumerate(specs[:dim]):
        if isinstance(spec, tuple) and isinstance(spec[0], (int, np.integer)) and spec[0] <= 0:
            where, count = _UNCOUNTED[at]
            message("Warning", where, f"{count} is <=0 - set to {count} = 1")
            found[at] = (1, *spec[1:])
    return found


def _in_style(made: Any) -> Any:
    """A histogram as ``TH1::Build`` leaves it: drawn in ``gStyle``'s histogram attributes, its
    axes in ``gStyle``'s - ``TAxis::ResetAttAxis`` of each."""
    from ..graphics.style import gStyle

    for base, fields in STYLED.items():
        made._core[base].update({member: gStyle.values[field] for member, field in fields.items()})
    for letter in "XYZ":  # a TH1 has all three, its y and z unbinned
        own = gStyle.axes[letter]
        made._core[f"f{letter}axis"]["TAttAxis"].update({f"f{field}": own[field] for field in own})
    return made


class Booked:
    """The construction, naming and keeping of a histogram, whatever its kind."""

    #: The storage letter and the number of axes, which each concrete class sets.
    KIND = "D"
    DIM = 1
    #: ``TH1::AddDirectory``'s switch, and ``TH1::SetDefaultSumw2``'s.
    _add_directory: ClassVar[list[bool]] = [True]
    _default_sumw2: ClassVar[list[bool]] = [False]
    _xrd: Any

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        from .objects import TObject

        if len(args) == 1 and isinstance(args[0], dict) and "uhi_schema" in args[0]:
            from .._pythonization._uhi.serialization import _TH1_Constructor

            _TH1_Constructor(self, args[0])  # UHI's dictionary of a histogram
            return
        TObject.__init__(self)  # type: ignore[arg-type]
        args = positional(args, kwargs)
        self._directory: Any = None
        self._axis_cache: dict[str, Any] = {}
        if args and isinstance(args[0], Booked):
            self._xrd = args[0]._xrd.copy()
        else:
            self._xrd = self._booked(args)
        from .wrapping import remember

        remember(self._xrd, self)
        if self._default_sumw2[0]:
            self._xrd.sumw2()
        if args:
            self._kept()

    def _kept(self) -> None:
        """Keep the histogram in the directory that is current, if there is one: a macro's
        ``TDirectory::TContext(nullptr)`` books its histograms in memory only."""
        here = current_directory()
        if self._add_directory[0] and auto_registration_enabled() and here is not None:
            here.Append(self, True)

    def _booked(self, args: tuple[Any, ...]) -> Any:
        """The xrdroot histogram ROOT's constructor arguments describe."""
        from ...hist import Histogram

        if not args:
            return _in_style(Histogram.book("", *[(1, 0.0, 1.0)] * self.DIM, kind=self.KIND))
        specs, _rest = axis_specs(args[2:], self.DIM)
        specs = self._unranged(_counted(specs, self.DIM))
        made = Histogram.book(str(args[0]), *specs, title=str(args[1]), kind=self.KIND)
        for letter, label in zip("XYZ", str(args[1]).split(";")[1:], strict=False):
            made._core[f"f{letter}axis"]["TNamed"]["fTitle"] = label
        return _in_style(made)

    def _unranged(self, specs: list[Any]) -> list[Any]:
        """The axes booked with no range - an upper edge at or below the lower one - as the
        ``0`` to ``nbins`` ROOT gives such an axis once a label is filled into it; noted, so
        that a number filled into one, whose range ROOT would work out from its buffer of
        the first entries, is refused."""
        auto = {
            at for at, spec in enumerate(specs) if isinstance(spec, tuple) and spec[1] >= spec[2]
        }
        if auto:
            self.__dict__["_auto_axes"] = auto
            if auto == {0} and self.DIM == 1:  # buffered, as ROOT's own axis of no range is
                from ...extending import DEFAULT_BUFFER
                from .histgrowth import growing

                growing(self, DEFAULT_BUFFER[0], unranged=True)
        return [
            (spec[0], 0.0, float(spec[0])) if at in auto else spec for at, spec in enumerate(specs)
        ]

    def _adopted(self, xrd: Any) -> None:
        """Stand for ``xrd``, one read from a file or made by xrdroot, in no directory."""
        from .objects import TObject

        TObject.__init__(self)  # type: ignore[arg-type]
        self._xrd = xrd
        self._directory = None
        self._axis_cache = {}
        if getattr(xrd, "functions", None):
            from ..graphics.padfile import restore_stats

            restore_stats(self, xrd.functions)

    def _replace(self, xrd: Any) -> None:
        """Stand for a new xrdroot histogram from now on - what an in-place ``Rebin`` makes."""
        from .wrapping import remember

        self._xrd = xrd
        self._axis_cache = {}
        remember(xrd, self)

    @classmethod
    def AddDirectory(cls, add: bool = True) -> None:
        Booked._add_directory[0] = bool(add)

    @classmethod
    def AddDirectoryStatus(cls) -> bool:
        return Booked._add_directory[0]

    @classmethod
    def SetDefaultSumw2(cls, sumw2: bool = True) -> None:
        Booked._default_sumw2[0] = bool(sumw2)

    @classmethod
    def GetDefaultSumw2(cls) -> bool:
        return Booked._default_sumw2[0]

    # -- ROOT's class and bits -------------------------------------------------------

    def ClassName(self) -> str:
        return str(self._xrd.classname)

    def _core(self) -> dict[str, Any]:
        core: dict[str, Any] = self._xrd._core
        return core

    def _attribute_holder(self) -> dict[str, Any]:
        return self._core()

    def _bitword(self) -> int:
        return int(self._core()["TNamed"].get("fBits", 0) or 0) & BIT_MASK

    def _store_bits(self, bits: int) -> None:
        named = self._core()["TNamed"]
        named["fBits"] = (int(named.get("fBits", 0) or 0) & ~BIT_MASK) | (int(bits) & BIT_MASK)

    # -- naming ------------------------------------------------------------------------

    def GetName(self) -> str:
        return str(self._core()["TNamed"]["fName"])

    def SetName(self, name: Any) -> None:
        renamed(self)
        self._core()["TNamed"]["fName"] = str(name)

    def GetTitle(self) -> str:
        return str(self._core()["TNamed"]["fTitle"])

    def SetTitle(self, title: Any = "") -> None:
        """``SetTitle("title;x;y")``: the histogram's title, then its axes' titles."""
        parts = str(title).split(";")
        self._core()["TNamed"]["fTitle"] = parts[0]
        for letter, label in zip("xyz", parts[1:], strict=False):
            self._core()[f"f{letter.upper()}axis"]["TNamed"]["fTitle"] = label

    def SetXTitle(self, title: Any) -> None:
        self.GetXaxis().SetTitle(title)

    def SetYTitle(self, title: Any) -> None:
        self.GetYaxis().SetTitle(title)

    def SetZTitle(self, title: Any) -> None:
        self.GetZaxis().SetTitle(title)

    def SetNameTitle(self, name: Any, title: Any) -> None:
        self.SetName(name)
        self.SetTitle(title)

    def GetDimension(self) -> int:
        return len(self._xrd.axes)

    # -- where it is kept ----------------------------------------------------------------

    def SetDirectory(self, directory: Any = None) -> None:
        """``SetDirectory``: kept in ``directory`` from now on - or, given ``nullptr``, nowhere."""
        if self._directory is not None:
            self._directory.Remove(self)
        if directory is not None and directory != 0 and bool(directory):
            real = directory.__real__() if hasattr(directory, "__real__") else directory
            real.Append(self, True)
            self._directory = real
            self.__python_owns__ = False
        else:
            self._directory = None
            self.__python_owns__ = True

    def GetDirectory(self) -> Any:
        return self._directory

    def _destruct(self) -> None:
        """``delete h``: out of the directory that keeps it, as ``TH1::~TH1`` takes it - so
        that a histogram booked under its name afterwards replaces nothing, and is booked
        without ROOT's warning of a leak."""
        self.SetDirectory(None)

    # -- the axes ---------------------------------------------------------------------------

    def _axis(self, letter: str) -> Any:
        from .axes import TAxis

        if letter not in self._axis_cache:
            self._axis_cache[letter] = TAxis._of(self._core()[f"f{letter}axis"], self)
        return self._axis_cache[letter]

    def GetXaxis(self) -> Any:
        return self._axis("X")

    def GetYaxis(self) -> Any:
        return self._axis("Y")

    def GetZaxis(self) -> Any:
        return self._axis("Z")

    def SetAxisRange(self, xmin: float, xmax: float, axis: str = "X") -> None:
        """``SetAxisRange``: the bins from ``xmin``'s to ``xmax``'s on ``axis`` - or, for an axis
        past the histogram's own, the drawn minimum and maximum of its contents."""
        choice = "XYZ".find(str(axis)[:1].upper()) + 1 if str(axis) else 0
        if choice == 0:
            return
        if choice > self.GetDimension():
            self.SetMinimum(xmin)  # type: ignore[attr-defined]
            self.SetMaximum(xmax)  # type: ignore[attr-defined]
            return
        found = self._axis("XYZ"[choice - 1])
        found.SetRange(found.FindFixBin(xmin), found.FindFixBin(xmax))

    def _content_axis(self) -> str:
        """The axis a histogram's contents are drawn along, whose range is its extremes."""
        return {1: "yaxis", 2: "zaxis"}.get(self.GetDimension(), "")

    def GetNbinsX(self) -> int:
        return int(self.GetXaxis().GetNbins())

    def GetNbinsY(self) -> int:
        return int(self.GetYaxis().GetNbins())

    def GetNbinsZ(self) -> int:
        return int(self.GetZaxis().GetNbins())

    def GetNcells(self) -> int:
        return int(self._core()["fNcells"])

    def SetStats(self, stats: bool = True) -> None:
        """``SetStats(false)``: draw no statistics box - ``kNoStats``, as ROOT keeps it - and
        take the one there is, by its name, out of the list of functions."""
        self.SetBit(NO_STATS, not stats)  # type: ignore[attr-defined]
        if not stats:
            extras = self.__dict__.setdefault("_extras", [])
            extras[:] = [one for one in extras if one.GetName() != "stats"]

    def GetStats(self, stats: Any = None) -> Any:
        """``GetStats(stats)``: the running sums, into ``stats`` - as many as it holds, where its
        length is known; with nothing given, a list."""
        found = [float(value) for value in self._xrd_statistics()]
        if stats is not None:
            room = len(stats) if hasattr(stats, "__len__") else len(found)
            for at, value in enumerate(found[:room]):
                stats[at] = value
        return found

    def PutStats(self, stats: Any) -> None:
        """``PutStats(stats)``: the running sums, ``fTsumw`` first, set from ``stats``."""
        histogram = self._xrd
        homes = histogram._moment_homes()
        for name, value in zip(histogram._moment_names(), stats, strict=False):
            homes[name][name] = float(value)

    def _xrd_statistics(self) -> list[float]:
        from ...moments import statistics

        return statistics(self._xrd)

    def SetCanExtend(self, bits: int) -> int:
        """``SetCanExtend``: which axes may grow for a label or a value past them; noted."""
        axes = self._axes()  # type: ignore[attr-defined]
        before = sum(1 << at for at, axis in enumerate(axes) if axis.CanExtend())
        for at, axis in enumerate(axes):
            axis.SetCanExtend(bool(int(bits) & (1 << at)))
        if int(bits) & 1:  # a fill past the x axis grows it from now on
            from .histgrowth import growing

            growing(self, 0)
        return before

    def CanExtendAllAxes(self) -> bool:
        return all(axis.CanExtend() for axis in self._axes())  # type: ignore[attr-defined]

    def SetBarWidth(self, width: float = 0.5) -> None:
        """``SetBarWidth``: a bar's width for ``Draw("bar")``, as a fraction of the bin."""
        self._core()["fBarWidth"] = int(1000 * float(width))

    def GetBarWidth(self) -> float:
        return float(self._core().get("fBarWidth", 1000)) / 1000.0

    def SetBarOffset(self, offset: float = 0.25) -> None:
        self._core()["fBarOffset"] = int(1000 * float(offset))

    def GetBarOffset(self) -> float:
        return float(self._core().get("fBarOffset", 0)) / 1000.0

    def SetOption(self, option: Any = " ") -> None:
        self._core()["fOption"] = str(option)

    def GetOption(self) -> str:
        return str(self._core().get("fOption", ""))

    def ls(self, option: str = "") -> None:
        """``TH1::ls``: the ``OBJ:`` line and the histogram's address, as ``TNamed`` prints it."""
        line = f"{Indent.text()}OBJ: {self.ClassName()}\t{self.GetName()}\t{self.GetTitle()} : 0"
        print(line if "noaddr" in str(option) else f"{line} at: {hex(id(self))}")
