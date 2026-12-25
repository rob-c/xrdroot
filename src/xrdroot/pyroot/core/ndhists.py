"""``THnBase``, ``THn`` and ``THnIter``: histograms of any number of axes, by ROOT's names.

Each is an :class:`xrdroot.ndhist.NDHistogram` underneath, in ``._xrd``, which keeps the bins
and the running sums; this is ROOT's interface over it - a bin found from values or from
coordinates, a projection onto one, two or three axes coming back as the ``TH1D``, ``TH2D``
or ``TH3D`` ROOT makes, and ``Write`` putting it in a file as ROOT does. The sparse kind,
which keeps only the bins filled, is :mod:`.sparse`; the dense ``THnT<T>`` is here.
"""

from __future__ import annotations

import copy
import math
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...ndhist import DENSE, DenseHistogram, Projected, booked_axis
from . import ndarithmetic
from .axes import TAxis
from .messages import Error, Warning
from .objects import TNamed, TObject
from .wrapping import adopt, register

__all__ = [
    "THnBase", "THn", "THnC", "THnS", "THnI", "THnL", "THnL64", "THnF", "THnD", "THnT", "THnIter",
]  # fmt: skip


def _numbers(value: Any) -> list[Any]:
    """A C array or a sequence handed over, as a list of Python numbers."""
    return list(np.asarray(value).ravel().tolist())


def _whole(value: Any) -> bool:
    """Is this an array of whole numbers - bin coordinates, ``Int_t*`` - rather than values?"""
    return np.asarray(value).dtype.kind in "iub"


def _axes_rows(dim: int, nbins: Any, low: Any, high: Any, edges: Any) -> list[dict[str, Any]]:
    """The axes a ``THnBase`` constructor makes: one per dimension, ``axis0`` and on."""
    counts = [int(n) for n in _numbers(nbins)][:dim]
    if edges is not None:
        return [booked_axis(d, counts[d], 0.0, 1.0, _numbers(edges[d])) for d in range(dim)]
    lows = _numbers(low) if low is not None else [0.0] * dim
    highs = _numbers(high) if high is not None else [1.0] * dim
    return [booked_axis(d, counts[d], lows[d], highs[d]) for d in range(dim)]


def _axes_given(value: Any) -> list[TAxis] | None:
    """The axes of ``THnBase(name, title, std::vector<TAxis>)``, or ``None`` for a count."""
    try:
        found = list(value)
    except TypeError:
        return None
    return found if found and all(isinstance(axis, TAxis) for axis in found) else None


def _nested(value: Any) -> bool:
    """Is this the edges of every axis - a ``std::vector<std::vector<double>>``?"""
    return not np.isscalar(value) and len(value) > 0 and not np.isscalar(value[0])


def split_title(title: str) -> tuple[str, list[str]]:
    """``SetTitleImpl``'s split: the title, then each axis's - ``#;`` standing for a ``;``,
    and an empty one between two ``;`` passed over, as ``TString::Tokenize`` passes it."""
    pieces = str(title).replace("#;", "#semicolon").split(";")
    return pieces[0].replace("#semicolon", ";"), [piece for piece in pieces[1:] if piece]


#: Each storage letter ROOT writes into a class name, by the array class it stands for.
STORAGE = {
    "C": "TArrayC", "S": "TArrayS", "I": "TArrayI", "L": "TArrayL64", "F": "TArrayF",
    "D": "TArrayD",
}  # fmt: skip


def _letter_of(source: Any) -> str | None:
    """The storage letter of the histogram made from this one - ``F`` for a ``TH2F`` or a
    ``THnF`` - or ``None`` where ROOT knows no such type.

    ROOT reads the letter out of the class name of a ``TH1``, which is ``TH2F``. A
    ``THnBase`` of ours names itself after the template it is an instance of - ``THnT<float>``
    where ROOT's own answer is ``THnF`` - so its letter is the one its array class has.
    """
    if isinstance(source, THnBase):
        return {held: letter for letter, held in STORAGE.items()}.get(source._held)
    called = str(source.ClassName())
    if len(called) != 4 or called[:3] not in ("TH1", "TH2", "TH3") or called[3] not in STORAGE:
        return None
    return called[3]


def _booked_along(kind: Any, name: str, source: Any, chunk: int | None) -> Any:
    """The new histogram's axes: a ``THnBase``'s copied as they are, a ``TH1``'s an even grid
    of their ends - which is what ROOT does, so a ``TH1`` of uneven bins loses them here too."""
    if isinstance(source, THnBase):
        axes = [source.GetAxis(d) for d in range(source.GetNdimensions())]
        return kind(name, "", axes, *(() if chunk is None else (chunk,)))
    axes = [source.GetXaxis(), source.GetYaxis(), source.GetZaxis()][: source.GetDimension()]
    ends = [[getattr(axis, side)() for axis in axes] for side in ("GetNbins", "GetXmin", "GetXmax")]
    made = kind(name, "", len(axes), *ends, *(() if chunk is None else (chunk,)))
    for at, axis in enumerate(axes):
        made.GetAxis(at).SetTitle(axis.GetTitle())
    return made


def _created_from(
    name: Any, title: Any, source: Any, sparse: bool, chunk: int | None = None
) -> Any:
    """ROOT's ``THnBase::CreateHnAny``, which ``THn::CreateHn`` and ``THnSparse::CreateSparse``
    are the two public halves of: a histogram of ``source``'s axes, holding its bins.

    The title is kept as it was given, `;`s and all: ROOT's ``Init`` sets the whole string and
    leaves the axes' titles to the axes it copies, where ``SetTitle`` would split it.
    """
    if source is None:
        Error("THnBase::CreateHnAny", "Input parameter `h` is null, no histogram was provided "
                                     "upon creation")  # fmt: skip
        return None
    if not isinstance(source, THnBase) and source.GetDimension() > 3:
        Error("THnBase::CreateHnAny", "Can only handle 1..3 dimensional histograms!")
        return None
    letter = _letter_of(source)
    if letter is None:
        # ROOT says this from `THnSparse` whichever of the two asked, and misnames nothing else.
        Warning("THnSparse::CreateHnAny", "Unknown Type of Histogram")
        return None
    from .sparse import SPARSE_CLASSES

    kind = (SPARSE_CLASSES if sparse else DENSE_CLASSES)[STORAGE[letter]]
    made = _booked_along(kind, str(name), source, None if chunk is None else int(chunk))
    made._xrd.named["fTitle"] = made._title = str(title)
    made.Add(source)
    return made


class THnBase(TNamed):
    """``THnBase``: what a histogram of many axes answers, whichever way it keeps its bins."""

    CLASS_TITLE = "Common base for n-dimensional histogram"
    #: The engine class a constructor makes, and the array class its contents are kept in.
    _engine: Any = DenseHistogram
    _held = "TArrayD"

    def __init__(self, name: Any = "", title: Any = "", dim: Any = 0, *spec: Any) -> None:
        super().__init__(str(name), "")
        axes = _axes_given(dim)
        if axes is not None:
            rows, rest = [copy.deepcopy(axis._row) for axis in axes], list(spec)
        else:
            rows, rest = self._rows_of(int(dim), list(spec))
        self._xrd = self._book(rows, rest)
        self._axes: dict[int, TAxis] = {}
        self._set_title(str(title), override=axes is None)

    @staticmethod
    def _rows_of(dim: int, spec: list[Any]) -> tuple[list[dict[str, Any]], list[Any]]:
        """The axes the constructor's numbers make, and what is left of them: ``nbins``,
        then either ``xmin`` and ``xmax`` or the bin edges of each axis."""
        nbins = spec[0] if spec else [1] * dim
        given = spec[1:]
        if given and _nested(given[0]):
            return _axes_rows(dim, nbins, None, None, given[0]), given[1:]
        low = given[0] if given else None
        high = given[1] if len(given) > 1 else None
        return _axes_rows(dim, nbins, low, high, None), given[2:]

    def _book(self, rows: list[dict[str, Any]], rest: list[Any]) -> Any:
        named = {"fName": self._name, "fTitle": ""}
        return self._engine.booked(self._held, named, rows)

    def _adopted(self, xrd: Any) -> None:
        TNamed.__init__(self, xrd.name, xrd.title)
        self._xrd, self._axes = xrd, {}

    def ClassName(self) -> str:
        """The class ROOT writes it as - ``THnSparseT<TArrayD>``, ``THnT<float>`` - which is
        what its typedef is a name for."""
        return str(self._xrd.classname)

    # -- names --------------------------------------------------------------------------

    def GetName(self) -> str:
        return str(self._xrd.name)

    def SetName(self, name: Any) -> None:
        super().SetName(name)
        self._xrd.named["fName"] = str(name)

    def GetTitle(self) -> str:
        return str(self._xrd.title)

    def SetTitle(self, title: Any = "") -> None:
        """``SetTitle("title;x;y")``: the title, and each axis's after a ``;`` - which a
        title given here sets over the axes' own, as ROOT's ``SetTitle`` does."""
        self._set_title(str(title), override=True)

    def _set_title(self, title: str, override: bool) -> None:
        own, axes = split_title(title)
        self._xrd.named["fTitle"] = own
        self._title = own
        for d, text in enumerate(axes):
            if d == self.GetNdimensions():
                Error(
                    "THnBase::SetTitle",
                    "Trying to assign a title to axis %d for a %d-dimensional histogram.",
                    d + 1, self.GetNdimensions(),
                )
                break
            if override or not self.GetAxis(d).GetTitle():
                self.GetAxis(d).SetTitle(text)

    # -- the axes -------------------------------------------------------------------------

    def GetNdimensions(self) -> int:
        return int(self._xrd.dimensions)

    def GetAxis(self, dim: int) -> TAxis:
        """``GetAxis(d)``: the axis itself, so a range set on it is the histogram's."""
        found = self._axes.get(int(dim))
        if found is None:
            found = self._axes[int(dim)] = TAxis._of(self._xrd.rows[int(dim)], None)
        return found

    def GetListOfAxes(self) -> Any:
        from .collections import TObjArray

        made = TObjArray()
        for d in range(self.GetNdimensions()):
            made.Add(self.GetAxis(d))
        return made

    def SetBinEdges(self, idim: int, bins: Any) -> None:
        axis = self.GetAxis(idim)
        axis.Set(axis.GetNbins(), _numbers(bins)[: axis.GetNbins() + 1])

    def IsInRange(self, coord: Any) -> bool:
        """Are these coordinates inside every range set on an axis?"""
        return bool(self._xrd.in_range(np.asarray([_numbers(coord)], dtype=np.int64))[0])

    def GetBinCenter(self, idx: Any) -> list[float]:
        """``GetBinCenter(idx)``: each axis's centre of the bin at these coordinates."""
        return [self.GetAxis(d).GetBinCenter(int(c)) for d, c in enumerate(_numbers(idx))]

    # -- the sums -------------------------------------------------------------------------

    def GetEntries(self) -> float:
        return float(self._xrd.entries)

    def SetEntries(self, entries: float) -> None:
        self._xrd.entries = float(entries)

    def GetWeightSum(self) -> float:
        return float(self._xrd.tsumw)

    GetSumw = GetWeightSum

    def GetSumw2(self) -> float:
        return float(self._xrd.tsumw2)

    def GetSumwx(self, dim: int) -> float:
        return float(self._xrd.tsumwx[int(dim)])

    def GetSumwx2(self, dim: int) -> float:
        return float(self._xrd.tsumwx2[int(dim)])

    def GetCalculateErrors(self) -> bool:
        return bool(self._xrd.errors)

    def CalculateErrors(self, calc: bool = True) -> None:
        """``CalculateErrors``: keep the squared weights from now on - or stop."""
        if calc:
            self.Sumw2()
        else:
            self._xrd.tsumw2 = -1.0

    def Sumw2(self) -> None:
        self._xrd.enable_errors()

    # -- filling and the bins -----------------------------------------------------------

    def Fill(self, *args: Any) -> int:
        """``Fill(x[, w])`` with an array of values - or ``Fill(x0, x1, ...[, w])``, one value
        an axis, the last a weight when there is one more than the axes."""
        if np.ndim(args[0]) or isinstance(args[0], (list, tuple)):
            weight = float(args[1]) if len(args) > 1 else 1.0
            return int(self._xrd.fill(_numbers(args[0]), weight))
        dim = self.GetNdimensions()
        if len(args) == dim:
            return int(self._xrd.fill([float(a) for a in args]))
        if len(args) == dim + 1:
            return int(self._xrd.fill([float(a) for a in args[:dim]], float(args[dim])))
        Error(f"{self.ClassName()}::Fill",
              "Wrong number of arguments for number of histogram axes.")  # fmt: skip
        return -1

    def GetBin(self, idx: Any, allocate: bool = True) -> int:
        """``GetBin(coordinates)`` or ``GetBin(values)``: the number of the bin, made if it is
        new and ``allocate`` says so - which only a sparse histogram has to do."""
        values = _numbers(idx)
        found = values if _whole(idx) else self._xrd.locate(values)
        return int(self._xrd.bin(found, allocate=bool(allocate)))

    def _number(self, bin: Any, allocate: bool) -> int:
        """A bin given by its number, or by its coordinates."""
        if np.ndim(bin) or isinstance(bin, (list, tuple)):
            return int(self._xrd.bin(_numbers(bin), allocate=allocate))
        return int(bin)

    def GetBinContent(self, bin: Any, idx: Any = None) -> float:
        """``GetBinContent(bin[, coord])``: a bin's content by its number - writing its
        coordinates into ``coord`` - or ``GetBinContent(coord)`` by its coordinates."""
        number = self._number(bin, allocate=False)
        if idx is not None:
            found = self._coordinates_of(number)
            for d, value in enumerate(found):
                idx[d] = value
        return float(self._xrd.content(number))

    def _coordinates_of(self, bin: int) -> tuple[int, ...]:
        found = self._xrd.coordinates_of(bin) if bin >= 0 else None
        return found if found is not None else (-1,) * self.GetNdimensions()

    def SetBinContent(self, bin: Any, value: float) -> None:
        self._xrd.set_content(self._number(bin, allocate=True), float(value))

    def AddBinContent(self, bin: Any, value: float = 1.0) -> None:
        self._xrd.add_content(self._number(bin, allocate=True), float(value))

    def GetBinError2(self, bin: int) -> float:
        return float(self._xrd.error2(int(bin)))

    def GetBinError(self, bin: Any) -> float:
        return math.sqrt(self._xrd.error2(self._number(bin, allocate=False)))

    def SetBinError2(self, bin: int, e2: float) -> None:
        self._xrd.set_error2(int(bin), float(e2))

    def SetBinError(self, bin: Any, error: float) -> None:
        self._xrd.set_error2(self._number(bin, allocate=True), float(error) ** 2)

    def AddBinError2(self, bin: int, e2: float) -> None:
        self._xrd.add_error2(int(bin), float(e2))

    def GetNbins(self) -> int:
        return int(self._xrd.count())

    def Integral(self, respectAxisRange: bool = True) -> float:
        return float(self._xrd.integral(bool(respectAxisRange)))

    # -- what is made from it -----------------------------------------------------------

    def Projection(self, *args: Any) -> Any:
        """``Projection(x)``, ``Projection(y, x)`` or ``Projection(x, y, z)``, with an option
        last: a ``TH1D``, ``TH2D`` or ``TH3D`` of the bins in range summed onto those axes.

        Two axes are given ``y`` first, as ROOT's overload takes them; a count and an array of
        axes is :meth:`ProjectionND`'s, which keeps the kind of histogram this is.
        """
        given = list(args)
        option = str(given.pop()) if given and isinstance(given[-1], str) else ""
        if len(given) == 2 and np.ndim(given[1]):
            return self.ProjectionND(given[0], given[1], option)
        dims = [int(d) for d in given]
        if len(dims) == 2:
            dims = [dims[1], dims[0]]
        upper = option.upper()
        found = self._xrd.project(
            dims, errors="E" in upper, keep="O" in upper, ignore="A" in upper
        )
        name, title = self._xrd.projection_name(dims)
        errors = "E" in upper or self.GetCalculateErrors()
        kept = bool(set("OA") & set(upper))
        return _histogram(name, title, found, self.GetEntries(), errors, keep=kept)

    def ProjectionND(self, ndim: int, dim: Any, option: str = "") -> Any:
        """``ProjectionND(n, dims)``: a histogram of this kind over ``n`` of the axes, the
        bins in range added into it."""
        from .wrapping import wrap

        dims = [int(d) for d in _numbers(dim)[: int(ndim)]]
        upper = str(option).upper()
        made = self._xrd.project_nd(
            dims, errors="E" in upper, keep="O" in upper, ignore="A" in upper
        )
        return wrap(made)

    def Scale(self, c: float) -> None:
        """``Scale(c)``: every bin's content and error scaled, the entries kept."""
        entries = self.GetEntries()
        errors = self.GetCalculateErrors()
        for bin in range(self.GetNbins()):
            self._xrd.set_content(bin, c * self._xrd.content(bin))
            if errors:
                self._xrd.set_error2(bin, c * c * self._xrd.error2(bin))
        self.SetEntries(entries)

    def Add(self, h: Any, c: float = 1.0) -> None:
        """``Add(h, c)``: ``h`` scaled by ``c`` added bin by bin - their axes the same - and
        its sums with it. A ``TH1``'s bins are set rather than added, as ROOT's are."""
        if not isinstance(h, THnBase):
            ndarithmetic.add_histogram(self, h, float(c))
        elif self._consistent(h, "Add"):
            ndarithmetic.add(self, h, float(c))

    def RebinnedAdd(self, h: Any, c: float = 1.0) -> None:
        """``RebinnedAdd(h, c)``: ``h`` of other bins added, each where its centre falls."""
        if self._as_many_axes(h, "RebinnedAdd"):
            ndarithmetic.add(self, h, float(c), rebinned=True)

    def Merge(self, others: Any) -> int:
        """``Merge(list)``: each of the list's histograms added; the entries, then."""
        return ndarithmetic.merge(self, others)

    def Multiply(self, h: Any, c: float = 1.0) -> None:
        """``Multiply(h)``, bin by bin - or ``Multiply(f, c)`` by a function and a number."""
        if not isinstance(h, THnBase):
            ndarithmetic.multiply_function(self, h, float(c))
        elif self._consistent(h, "Multiply"):
            ndarithmetic.multiply(self, h)

    def Divide(
        self, h1: Any, h2: Any = None, c1: float = 1.0, c2: float = 1.0, option: str = ""
    ) -> None:
        """``Divide(h)``: this over ``h`` - or ``Divide(h1, h2, c1, c2, option)``: this made of
        ``c1 h1 / c2 h2``, whose errors are binomial for an option of ``B``."""
        if not self._consistent(h1, "Divide"):
            return
        if h2 is None:
            ndarithmetic.divide(self, h1)
        elif self._consistent(h2, "Divide"):
            if c2:
                ndarithmetic.divided(self, h1, h2, (float(c1), float(c2)), str(option))
            else:
                Error(f"{self.ClassName()}::Divide",
                      "Coefficient of dividing histogram cannot be zero")  # fmt: skip

    def _consistent(self, h: Any, tag: str) -> bool:
        """``CheckConsistency``: as many axes, each of as many bins - else ROOT's warning."""
        if not self._as_many_axes(h, tag):
            return False
        where = f"{self.ClassName()}::{tag}"
        for d in range(self.GetNdimensions()):
            if self.GetAxis(d).GetNbins() != h.GetAxis(d).GetNbins():
                Warning(where, "Different number of bins on axis %i, cannot carry out operation "
                               "on the histograms", d)  # fmt: skip
                return False
        return True

    def _as_many_axes(self, h: Any, tag: str) -> bool:
        if self.GetNdimensions() == h.GetNdimensions():
            return True
        Warning(f"{self.ClassName()}::{tag}", "Different number of dimensions, cannot carry out "
                                              "operation on the histograms")  # fmt: skip
        return False

    def Reset(self, option: str = "") -> None:
        self._xrd.reset()

    def Print(self, option: str = "") -> None:
        """``Print``: the class, name, title and how full it is - with ``a`` each axis, with
        ``s`` the sums, and with ``m`` the memory a sparse one takes."""
        upper = str(option).upper()
        print(f'{self.ClassName()} (*{hex(id(self))}): "{self.GetName()}" "{self.GetTitle()}"')
        print(f"  {self.GetNdimensions()} dimensions, {_g(self.GetEntries())} entries in "
              f"{self.GetNbins()} filled bins")  # fmt: skip
        if "A" in upper:
            self._print_axes()
        if "S" in upper:
            self._print_sums()
        if "M" in upper:
            self._print_memory()

    def PrintEntries(self, start: int = 0, howmany: int = -1, options: str = "") -> None:
        """``PrintEntries(from, howmany, options)``: a line for each bin - with ``x`` walking
        the axes' bins in the order a raster of them is numbered rather than the order they
        were filled, and with ``0`` leaving out every bin that holds nothing, which in a
        sparse histogram of many axes is the whole reason to ask.
        """
        text = str(options).lower()
        wanted = self.GetNbins() if int(howmany) == -1 else int(howmany)
        if "x" in text:
            self._print_along_axes(max(int(start), 0), wanted, text)
        else:
            self._print_by_number(max(int(start), 0), wanted, text)

    def _print_by_number(self, start: int, wanted: int, text: str) -> None:
        """ROOT's walk by bin number, a bin left out being one more asked for - so ``0``
        counts the lines printed rather than the bins looked at.

        The walk stops at this histogram's last bin. ROOT's own loop does not, and once the
        bins it is looking at are all empty - which ``0`` on a sparse histogram reaches as
        soon as one of its bins has been emptied - its count of bins still to look at grows
        as fast as its bin number does.
        """
        last, number = start + wanted, start
        coordinates = [0] * self.GetNdimensions()
        count = self.GetNbins()
        while number < last and number < count:
            value = self.GetBinContent(number, coordinates)
            if not self._print_bin(value, _joined(coordinates), text, number):
                last += 1
            number += 1

    def _print_along_axes(self, start: int, wanted: int, text: str) -> None:
        """ROOT's walk along the axes: the coordinates count up like a number's digits, under-
        and overflow bins included, and the walk is over once the first axis carries out."""
        counts = [self.GetAxis(d).GetNbins() for d in range(self.GetNdimensions())]
        where = [0] * len(counts)
        remaining = start
        for d in reversed(range(len(counts))):
            where[d] = remaining % counts[d]
            remaining //= counts[d]
        last, seen = wanted, 0
        while seen < last:
            number = self.GetBin(where)
            printed = self._print_bin(self.GetBinContent(number), _joined(where), text, number)
            if not printed or "0" not in text:
                last += 1
            where[-1] += 1
            for d in reversed(range(len(counts))):
                if where[d] < counts[d] + 2:
                    continue
                where[d] = 0
                if d > 0:
                    where[d - 1] += 1
                else:
                    last = -1
            seen += 1

    def _print_bin(self, value: float, label: str, text: str, number: int) -> bool:
        """One bin's line, or none at all when ``0`` asks for the empty ones to be left out."""
        errors = self.GetCalculateErrors()
        error = self.GetBinError(number) if errors else 0.0
        if value == 0.0 and error == 0.0 and "0" in text:
            return False
        bar = f" (+/- {_g(error)})" if errors else ""
        print(f"Bin at ({label}) = {_g(value)}{bar}")
        return True

    def _print_axes(self) -> None:
        for d in range(self.GetNdimensions()):
            axis = self.GetAxis(d)
            print(f'    axis {d} "{axis.GetTitle()}": {axis.GetNbins()} bins '
                  f"({_g(axis.GetXmin())}..{_g(axis.GetXmax())}), variable bin sizes")  # fmt: skip

    def _print_sums(self) -> None:
        errors = self.GetCalculateErrors()
        print(f"  {'with' if errors else 'without'} error calculation")
        if not errors:
            return
        print(f"    Sum(w)={_g(self.GetSumw())}, Sum(w^2)={_g(self.GetSumw2())}")
        for d in range(self.GetNdimensions()):
            print(f"    axis {d}: Sum(w*x)={_g(self.GetSumwx(d))}, "
                  f"Sum(w*x^2)={_g(self.GetSumwx2(d))}")  # fmt: skip

    def _print_memory(self) -> None:
        """What only a sparse histogram has to say: its chunks and its memory."""


def _g(value: float) -> str:
    """A number as ``printf``'s ``%g`` writes it."""
    return f"{value:g}"


def _joined(coordinates: list[int]) -> str:
    """One bin's coordinates as ROOT writes them into its line: comma-separated, no spaces."""
    return ",".join(str(int(one)) for one in coordinates)


def _histogram(
    name: str, title: str, found: Projected, entries: float, errors: bool, keep: bool
) -> Any:
    """The ``TH1D``, ``TH2D`` or ``TH3D`` ``CreateHist`` makes, filled from a projection."""
    from . import hists

    kind = {1: hists.TH1D, 2: hists.TH2D, 3: hists.TH3D}[len(found.axes)]
    spec: list[Any] = []
    for nbins, low, high, edges, _title in found.axes:
        spec += [nbins, edges] if len(edges) else [nbins, low, high]
    made = kind(name, title, *spec)
    axes = (made.GetXaxis(), made.GetYaxis(), made.GetZaxis())
    for axis, (*_, axis_title) in zip(axes, found.axes, strict=False):
        axis.SetTitle(axis_title)
        if keep:
            axis.SetRange(0, 0)
    made.GetArray()[:] = found.values
    if found.squares is not None:
        made.Sumw2()
        made.GetSumw2()[:] = found.squares
    _entries(made, entries, found.skipped, errors)
    return made


def _entries(made: Any, entries: float, skipped: bool, errors: bool) -> None:
    """The entries ROOT gives a projection: the source's - or, when a range left some bin
    out, the effective entries of what was kept, rounded to a count without errors."""
    if not skipped:
        made.SetEntries(entries)
        return
    made.ResetStats()
    effective = made.GetEffectiveEntries()
    made.SetEntries(effective if errors else math.floor(effective + 0.5))


class THn(THnBase):
    """``THn``: every bin of the grid kept, the flow bins too."""

    CLASS_TITLE = "Base class for multi-dimensional histogram"

    @staticmethod
    def CreateHn(name: Any, title: Any, source: Any) -> Any:
        """``THn::CreateHn(name, title, h)``: this histogram made from a ``TH1``, a ``TH2``, a
        ``TH3``, a ``THn`` or a ``THnSparse``, with the axes and the bins of the one given."""
        return _created_from(name, title, source, sparse=False)


def _dense(letter: str, held: str) -> Any:
    made = type(f"THn{letter}", (THn,), {"_held": held, "__module__": __name__})
    made.__doc__ = f"``THn{letter}``: ``THnT`` keeping its cells as ``{held}`` does."
    return made


THnC = _dense("C", "TArrayC")
THnS = _dense("S", "TArrayS")
THnI = _dense("I", "TArrayI")
THnL = _dense("L", "TArrayL64")
THnL64 = THnL
THnF = _dense("F", "TArrayF")
THnD = _dense("D", "TArrayD")

#: Each of them by the number ``THnT`` is written with, however a program spells its type.
BY_NUMBER = {
    "char": "C", "Char_t": "C", "short": "S", "Short_t": "S", "int": "I", "Int_t": "I",
    "long": "L", "Long_t": "L", "long long": "L", "Long64_t": "L", "float": "F", "Float_t": "F",
    "double": "D", "Double_t": "D",
}  # fmt: skip


class THnT(THn):
    """``THnT<float>``: the class ROOT calls ``THnF``, by the template it is an instance of."""

    def __class_getitem__(cls, number: Any) -> type[THn]:
        named = number if isinstance(number, str) else getattr(number, "__name__", str(number))
        letter = BY_NUMBER.get(named)
        if letter is None:
            raise UnsupportedFeatureError(
                f"THnT<{named}> is not supported: ROOT builds THnT for char, short, int, long, "
                "float and double; use one of those"
            )
        found: type[THn] = {"C": THnC, "S": THnS, "I": THnI, "L": THnL, "F": THnF, "D": THnD}[
            letter
        ]
        return found

#: Each dense class by the array class it keeps its cells in.
DENSE_CLASSES = {kind._held: kind for kind in (THnC, THnS, THnI, THnL, THnF, THnD)}


def _adopted(xrd: DenseHistogram) -> Any:
    return adopt(DENSE_CLASSES[xrd.held], xrd)


register(list(DENSE), factory=_adopted)


class THnIter(TObject):
    """``THnIter``: the bins of a histogram one after another - those in range only, when
    asked to respect the ranges set on its axes."""

    def __init__(self, hist: THnBase, respectAxisRange: bool = False) -> None:
        super().__init__()
        engine = hist._xrd
        coordinates, _, _ = engine.filled()
        inside = np.ones(len(coordinates), dtype=bool)
        if respectAxisRange:
            inside = engine.in_range(coordinates)
        self._bins = [int(bin) for bin in np.nonzero(inside)[0]]
        outside = np.nonzero(~inside)[0]
        #: The first bin a range leaves out, which ``HaveSkippedBin`` says was passed.
        self._first_out = int(outside[0]) if len(outside) else None
        self._coordinates = coordinates
        self._respect = bool(respectAxisRange)
        self._at = -1

    def Next(self, coord: Any = None) -> int:
        """``Next([coord])``: the next bin's number - its coordinates into ``coord`` - or
        ``-1`` when there are none left."""
        self._at += 1
        if self._at >= len(self._bins):
            return -1
        bin = self._bins[self._at]
        if coord is not None:
            for d, value in enumerate(self._coordinates[bin].tolist()):
                coord[d] = value
        return bin

    def GetCoord(self, dim: int) -> int:
        return int(self._coordinates[self._bins[self._at]][int(dim)])

    def HaveSkippedBin(self) -> bool:
        """Has the walk so far passed a bin a range leaves out?"""
        if self._first_out is None:
            return False
        return self._at >= len(self._bins) or self._bins[self._at] > self._first_out

    def RespectsAxisRange(self) -> bool:
        return self._respect
