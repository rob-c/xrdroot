"""``TH1``, ``TH2``, ``TH3`` and each of their storage kinds: ``C``, ``S``, ``I``, ``L``, ``F``
and ``D``.

Each is a :class:`xrdroot.Histogram` underneath, in ``._xrd``, with ROOT's
methods over it (see :mod:`.histcore`, :mod:`.histbins`, :mod:`.histstats`
and :mod:`.histops`); what is set here is what is written, and a histogram
read from a file comes back as the class it was written as.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any, ClassVar

import numpy as np

from ...colors import saved
from ...filling import count_flow
from ...graph import text_delimiter
from ...stdio import unflushed
from .._pythonization._uhi import UnifiedHistogram
from .histbins import Bins
from .histcore import Booked
from .histops import Operations
from .histstats import Stats
from .hooks import update_pad
from .messages import message
from .objects import TAtt3D, TAttFill, TAttLine, TAttMarker, TNamed, TObject
from .wrapping import adopt, register

__all__ = [
    "TH1", "TH2", "TH3",
    "TH1C", "TH1S", "TH1I", "TH1L", "TH1F", "TH1D", "TH1K",
    "TH2C", "TH2S", "TH2I", "TH2L", "TH2F", "TH2D",
    "TH3C", "TH3S", "TH3I", "TH3L", "TH3F", "TH3D",
]  # fmt: skip


class _EStatOverflows:
    """``TH1::EStatOverflows``: the per-histogram flag as the enum a macro names it through,
    ``TH1::EStatOverflows::kConsider`` being a value of ``0``, ``1`` or ``2``."""

    kIgnore, kConsider, kNeutral = 0, 1, 2


class TH1(
    UnifiedHistogram, Booked, Bins, Stats, Operations, TNamed, TAttLine, TAttFill, TAttMarker
):
    """``TH1``: a histogram of one axis - and the base of every other."""

    #: A histogram returned by value is one object per event.
    __rdf_object__ = True

    def Browse(self, b: Any = None) -> None:
        """``TH1::Browse``: drawn with the browser's draw option, and the pad updated."""
        self.Draw(b.GetDrawOption() if b is not None else "")
        update_pad()

    def FFT(self, h_output: Any = None, option: Any = "MAG") -> Any:
        """``TH1::FFT(h_output, option)``: compute the 1-D FFT of this histogram."""
        from .fft import fft_histogram

        return fft_histogram(self, h_output, option)

    @staticmethod
    def TransformHisto(fft: Any, h_output: Any = None, option: Any = "RE") -> Any:
        """``TH1::TransformHisto``: convert a ``TVirtualFFT`` into a ``TH1``."""
        from .fft import transform_histo

        return transform_histo(fft, h_output, option)

    def _one_content(self, bin: int) -> float:
        """One bin's content straight out of the storage: a fit walks every bin of a
        histogram on every turn of its minimiser, and the array of them is not remade."""
        if not 0 <= bin < len(self._xrd._bins):
            return 0.0
        return float(self._xrd.bin_content(bin))

    def _one_error(self, bin: int) -> float:
        """One bin's error straight from its squared weights, without the array of every
        bin's: a fit's objective asks for them a bin at a time, ten thousand times a call."""
        if not 0 <= bin < len(self._xrd._bins):
            return 0.0
        return float(self._xrd.bin_error(bin))

    CLASS_TITLE = "1-Dim histogram base class"
    kNoStats = 1 << 9
    kUserContour = 1 << 10
    kLogX = 1 << 15
    kIsZoomed = 1 << 16
    kNoTitle = 1 << 17
    kIsAverage = 1 << 18
    kIsNotW = 1 << 19
    kIsHighlight = 1 << 21
    #: ``TH1::kNstat``: how long an array ``GetStats`` fills must be, whatever the histogram -
    #: the eleven sums of a ``TH3`` and two to spare (``Double_t stats[TH1::kNstat]``).
    kNstat = 13
    #: ``TH1::EStatusBits``: take the axis of no range from ``TH1::AutoP2FindLimits``, whose
    #: ends are a power of two apart and whose bins a power of two, so that histograms that
    #: filled different entries still merge (:func:`.histops._merged`).
    kAutoBinPTwo = 1 << 20
    #: ``EStatusBits`` for ``SetCanExtend``: the axes that may grow.
    kNoAxis, kXaxis, kYaxis, kZaxis, kAllAxes = 0, 1, 2, 4, 7
    #: ``TH1::EStatOverflows``: whether the statistics count the under- and overflow bins.
    #: ``kIgnore`` and ``kConsider`` say so for this histogram; ``kNeutral`` asks the
    #: global ``TH1::StatOverflows``. The values are also the enumerators' own, since a macro
    #: writes ``TH1::EStatOverflows::kConsider``, which is the name set below.
    kIgnore, kConsider, kNeutral = 0, 1, 2
    #: ``TH1::EStatOverflows``, as the enum's own name: ``TH1::EStatOverflows::kNeutral``.
    EStatOverflows: Any

    def GetStatOverflows(self) -> int:
        """``GetStatOverflows``: this histogram's own flag, ``kNeutral`` until it is set."""
        return int(self._xrd.stat_overflows())

    def SetStatOverflows(self, value: Any = 0) -> None:
        """``SetStatOverflows(flag)``: say for this histogram what the global flag says for
        the rest - ``kIgnore``, ``kConsider`` or ``kNeutral`` for the global one."""
        self._xrd.set_stat_overflows(int(value))

    @staticmethod
    def SmoothArray(nn: Any, yy: Any, ntimes: Any = 1) -> None:
        """``TH1::SmoothArray(nn, yy[, ntimes])``: HBOOK's ``hsmoof`` - J. Friedman's 353QH
        twice, ``ntimes`` over - over the ``nn`` values of ``yy``, in place.

        ``yy`` is a C array a program hands over as a pointer, so it is written where it lies:
        an array of numbers in place, or a view a ``std::vector`` gave up. An array already
        smooth - a ramp, or one value repeated - comes back as it went in, which is what
        ROOT's own ``TH1.SmoothArrayCrossCheck`` case asserts.
        """
        from ...stats import smooth_array

        target = np.asarray(yy) if not isinstance(yy, np.ndarray) else yy
        values = smooth_array(target[: int(nn)], int(ntimes))
        target[: len(values)] = values

    @staticmethod
    def StatOverflows(value: Any = True) -> None:
        """``TH1::StatOverflows(on)``: the global flag - ``fgStatOverflows``, whether what fell
        off the axes counts in the moments - which a ``kNeutral`` histogram asks, and which
        asking with nothing means to turn on, as ROOT's default argument does."""
        count_flow(bool(value))

    @staticmethod
    def SetDefaultBufferSize(bufsize: Any = 1000) -> None:
        """``TH1::SetDefaultBufferSize(n)``: how many entries a histogram booked from now on
        keeps before it bins them, which is what a histogram of no range does."""
        from .histgrowth import set_default_buffer

        set_default_buffer(bufsize)

    @staticmethod
    def GetDefaultBufferSize() -> int:
        """``TH1::GetDefaultBufferSize``: that number of entries - a thousand unless set."""
        from ...extending import DEFAULT_BUFFER

        return int(DEFAULT_BUFFER[0])

    def SetBuffer(self, bufsize: Any = 0, option: str = "") -> None:
        """``SetBuffer(n)``: this histogram's own buffer, over the booked range too.

        The first ``n`` entries after it wait in the buffer and are binned when it
        fills - which is when ``GetBuffer`` starts answering nothing again - so a
        macro can watch how its histogram learnt its range.
        """
        from .histgrowth import set_buffer

        set_buffer(self, bufsize, option)

    def GetBuffer(self) -> Any:
        """``GetBuffer``: the entries waiting to be binned, or nothing without a buffer."""
        from .histgrowth import get_buffer

        return get_buffer(self)

    def GetBufferSize(self) -> int:
        """``GetBufferSize``: how many cells the buffer has - ``0`` once it is let go."""
        from .histgrowth import get_buffer_size

        return get_buffer_size(self)

    def GetBufferLength(self) -> int:
        """``GetBufferLength``: how many entries are waiting in it."""
        from .histgrowth import get_buffer_length

        return get_buffer_length(self)

    def BufferEmpty(self, action: Any = 0) -> int:
        """``BufferEmpty(action)``: bin what the buffer holds; ``action > 0`` lets it go."""
        from .histgrowth import buffer_empty

        return buffer_empty(self, action)

    def SetHighlight(self, set: bool = True) -> None:
        """``SetHighlight``: mark the histogram for highlighting its bin under the mouse - which,
        on a batch canvas with no mouse, never moves over it, so nothing is ever highlighted."""
        if self.GetDimension() > 2:
            message("Info", "SetHighlight", "Supported only 1-D or 2-D histograms")
            return
        self.SetBit(self.kIsHighlight, bool(set))

    def IsHighlight(self) -> bool:
        return self.TestBit(self.kIsHighlight)

    def __str__(self) -> str:
        """As PyROOT prints a histogram - cling's ``printValue`` of a ``TH1``."""
        return f"Name: {self.GetName()} Title: {self.GetTitle()} NbinsX: {self.GetNbinsX()}"

    #: ROOT's word for each storage kind in ``*fArray``'s ``Dump`` row.
    _STORAGE_WORDS: ClassVar[dict[str, str]] = {
        "C": "chars",
        "S": "shorts",
        "I": "ints",
        "L": "longs",
        "F": "floats",
        "D": "doubles",
    }

    def Dump(self) -> None:
        """``TH1::Dump``: the inherited members, then the bin-storage row ROOT prints.

        ROOT-5439 asks that ``*fArray                       ->0`` be present even for an
        empty default-constructed histogram, whose storage has not been allocated yet.
        """
        super().Dump()
        word = self._STORAGE_WORDS.get(self.ClassName()[3:], "floats")
        print(f"{'*fArray':<30}{'->0':<20}[fN] Array of fN {word}")

    def Print(self, option: str = "") -> None:
        """``Print``: ROOT's one-line summary; ``"all"``, ``"range"`` or ``"base"`` more.

        ROOT prints it all with ``printf`` and never flushes, so from a script
        into a pipe it comes after the script's own lines (:mod:`xrdroot.stdio`).
        """
        with unflushed():
            self._print(option)

    def SaveAs(self, filename: str = "", option: str = "") -> None:
        """``TH1::SaveAs``: the bins as text for a ``.csv``, ``.tsv`` or ``.txt`` name, the macro
        that remakes the histogram for a ``.C`` or ``.cc`` one, and a ROOT file otherwise.

        ROOT writes a line per **cell** of the text, so the underflow and overflow cells are
        lines of their own at the two ends: the cell's low and high edge, its content, and its
        error only when the histogram keeps squared weights to answer one with. The ``title``
        option puts a header line in front, written with the file's own delimiter and naming
        the y axis rather than "BinContent" where that axis has a title.
        """
        delimiter = text_delimiter(filename)
        if delimiter is None:
            super().SaveAs(filename, option)
            return
        lines = self._text_table(str(option).lower(), delimiter)
        Path(filename).write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        self.Info("SaveAs", "%s file: %s has been generated", str(filename)[-3:], filename)

    def SavePrimitive(self, out: list[str], option: str = "") -> None:
        """``TH1::SavePrimitive``: the statements a macro needs to remake this histogram.

        ROOT's own order, measured from what the 6.40 oracle writes for ROOT's `test_TH1_SaveAs`
        histogram: a blank line, the constructor, a ``SetBinContent`` per **non-empty** cell and
        a ``SetBinError`` per cell that has one, the entries, then the look - direction, fill,
        line, marker, the three axes' fonts and offsets - and a ``Draw``.
        """
        name = _save_name(self, str(option))
        out.append("   ")
        _constructor(self, name, out)
        errors = self.GetSumw2N() > 0
        for at in range(self.GetNcells()):
            if self.GetBinContent(at):
                out.append(f"   {name}->SetBinContent({at},{_number(self.GetBinContent(at))});")
        if errors:
            for at in range(self.GetNcells()):
                if self.GetBinError(at):
                    out.append(f"   {name}->SetBinError({at},{_number(self.GetBinError(at))});")
        _appearance(self, out, name)
        TObject.SavePrimitiveDraw(out, name, str(option))

    def _text_table(self, option: str, delimiter: str) -> list[str]:
        """Every line of the text file ROOT writes: the header when the option asks for one,
        then a line per cell."""
        errors = self.GetSumw2N() > 0
        head = []
        if "title" in option:
            named = self.GetYaxis().GetTitle() or "BinContent"
            head = [delimiter.join(["# BinLowEdge", "BinUpEdge", named, "ey"])]
        return head + [self._text_row(at, delimiter, errors) for at in range(self.GetNcells())]

    def _text_row(self, at: int, delimiter: str, errors: bool) -> str:
        """One cell's line, in the order ROOT writes it with C++'s own number spelling."""
        cells = [self.GetBinLowEdge(at), self.GetBinUpEdge(at), self.GetBinContent(at)]
        if errors:
            cells.append(self.GetBinError(at))
        return delimiter.join(f"{float(value):g}" for value in cells)

    def _print(self, option: str) -> None:
        entries = int(self.GetEntries())
        print(
            f"TH1.Print Name  = {self.GetName()}, Entries= {entries}, "
            f"Total sum= {self.GetSumOfWeights():g}"
        )
        chosen = str(option).lower()
        if "base" in chosen and "all" not in chosen and "range" not in chosen:
            self._print_base()
            return
        if "all" in chosen or "range" in chosen:
            self._print_bins("all" in chosen)

    def _print_base(self) -> None:
        print(f"          Title = {self.GetTitle()}")
        parts = []
        for letter, axis in zip("XYZ", self._axes(), strict=False):
            low = letter.lower()
            parts.append(
                f"Nbins{letter}= {axis.GetNbins()}, {low}min= {axis.GetXmin():g}, "
                f"{low}max={axis.GetXmax():g}"
            )
        print("          " + ", ".join(parts))

    def _print_bins(self, everything: bool) -> None:
        axes = self._axes()
        spans = [
            (0, axis.GetNbins() + 1) if everything else (axis.GetFirst(), axis.GetLast())
            for axis in axes
        ]
        keep_errors = self.GetSumw2N() > 0
        grids = np.meshgrid(*[np.arange(a, b + 1) for a, b in spans], indexing="ij")
        for parts in zip(*(grid.ravel(order="F") for grid in grids), strict=False):
            bin = self.GetBin(*parts)
            index = "".join(f"[{int(p)}]" for p in parts)
            where = ", ".join(
                f"{letter}={axis.GetBinCenter(int(p)):g}"
                for letter, axis, p in zip("xyz", axes, parts, strict=False)
            )
            line = f" fSumw{index}={self.GetBinContent(bin):g}, {where}"
            print(f"{line}, error={self.GetBinError(bin):g}" if keep_errors else line)

    def LabelsDeflate(self, ax: str = "X") -> None:
        """``LabelsDeflate(ax)``: cut an axis of labels down to the bins up to its last label."""
        from .deflate import deflated

        made = deflated(self, "XYZ".index(str(ax).upper()[:1] or "X"))
        if made is not None:
            self._replace(made)

    def LabelsOption(self, option: str = "h", ax: str = "X") -> None:
        """``LabelsOption(option, ax)``: how an axis' labels are drawn, and their order.

        ``h``, ``v``, ``u`` and ``d`` turn the labels; ``a`` sorts the bins by
        label, ``>`` and ``<`` by content, down and up, as ROOT's does.
        """
        text = str(option)
        axis = self._axes()["XYZ".index(str(ax).upper()[:1] or "X")]
        if axis.GetLabels() is None:
            message("Warning", f"{self.ClassName()}::LabelsOption",
                    "Axis %s has no labels!", axis.GetName())  # fmt: skip
            return
        axis.store_labels_option(text)
        order = next((key for key in "a><" if key in text), None)
        if order is not None and self.GetDimension() == 1:
            from .deflate import sorted_by_label

            sorted_by_label(self, order)

    def LabelsInflate(self, ax: str = "X") -> None:
        """``LabelsInflate(ax)``: double an axis' bins, each as wide, its contents kept."""
        from .deflate import inflated

        self._replace(inflated(self, "XYZ".index(str(ax).upper()[:1] or "X")))

    # -- Python's view of it; UHI's is :class:`UnifiedHistogram`'s -------------------------

    def __len__(self) -> int:
        return self.GetNcells()

    def __bool__(self) -> bool:
        return True


def _on_axes(name: str) -> Any:
    """``TH1::<name>(value, axis)``: the axes named - ``"X"``, ``"Y"``, ``"XYZ"`` - each given
    ``value`` by its own ``<name>``."""

    def set_on_axes(self: TH1, value: Any, axis: Any = "X") -> None:
        for letter in str(axis).upper():
            if letter in "XYZ":
                getattr(getattr(self, f"Get{letter}axis")(), name)(value)

    set_on_axes.__name__ = set_on_axes.__qualname__ = name
    set_on_axes.__doc__ = f"``{name}(value, axis)``: each axis named given it."
    return set_on_axes


#: ``TH1``'s setters of an axis attribute, by the axes ``axis`` names.
AXIS_SETTERS = ("SetAxisColor", "SetLabelColor", "SetLabelFont", "SetLabelOffset",
                "SetLabelSize", "SetNdivisions", "SetTickLength", "SetTitleFont",
                "SetTitleOffset", "SetTitleSize")  # fmt: skip

for _name in AXIS_SETTERS:
    setattr(TH1, _name, _on_axes(_name))


#: ``TH1::EStatOverflows``'s own name, ``TH1::EStatOverflows::kConsider`` being ``1``.
TH1.EStatOverflows = _EStatOverflows


class TH2(TH1):
    """``TH2``: a histogram of two axes."""

    CLASS_TITLE = "2-Dim histogram base class"
    DIM = 2

    def FillRandom(self, fname: Any, ntimes: int = 5000, rng: Any = None) -> None:
        """``TH2::FillRandom``: from a ``TF2`` bin by bin, as ROOT does, or from a histogram."""
        from .randoms import current_generator
        from .troot import gROOT
        from .wrapping import unwrap

        source = gROOT.GetFunction(fname) if isinstance(fname, str) else fname
        generator = unwrap(rng) if rng is not None else current_generator()
        if isinstance(source, TH1):
            if source.ComputeIntegral() == 0:
                return
            points = [source.GetRandom2(rng=generator) for _ in range(int(ntimes))]
            self._xrd.fill(
                *(np.array(column, dtype=np.float64) for column in zip(*points, strict=False))
            )
            return
        self._fill_from_function(source, int(ntimes), generator)

    def _fill_from_function(self, source: Any, ntimes: int, generator: Any) -> None:
        """Each entry at the centre of a bin chosen by the function's integral over it."""
        from .wrapping import unwrap

        function = unwrap(source)
        xaxis, yaxis = self.GetXaxis(), self.GetYaxis()
        nx = xaxis.GetNbins()
        edges = [np.array([axis.GetBinLowEdge(i) for i in range(1, axis.GetNbins() + 2)])
                 for axis in (xaxis, yaxis)]  # fmt: skip
        cells = _cell_integrals(function, edges[0], edges[1], 8)
        integral = np.concatenate([[0.0], np.cumsum(cells)])
        integral /= integral[-1]
        drawn = np.atleast_1d(generator.rndm(ntimes)) if ntimes else np.zeros(0)
        ibin = np.searchsorted(integral[:-1], drawn, side="right") - 1
        biny, binx = np.divmod(ibin, nx)
        xs, ys = ((low[:-1] + low[1:]) / 2 for low in edges)
        self._xrd.fill(xs[binx], ys[biny])


def _cell_integrals(function: Any, xedges: Any, yedges: Any, order: int) -> Any:
    """Each cell's integral of ``function`` - y slowest, as ROOT runs over them - by an
    ``order``-point Gauss-Legendre rule each way, every point in one call: a formula is
    evaluated over the whole array at once."""
    nodes, weights = np.polynomial.legendre.leggauss(order)
    (xlow, xhigh), (ylow, yhigh) = ((edges[:-1], edges[1:]) for edges in (xedges, yedges))
    xs = 0.5 * (xhigh - xlow)[:, None] * nodes + 0.5 * (xhigh + xlow)[:, None]
    ys = 0.5 * (yhigh - ylow)[:, None] * nodes + 0.5 * (yhigh + ylow)[:, None]
    shape = (len(ys), len(xs), order, order)
    grid_x = np.broadcast_to(xs[None, :, :, None], shape)
    grid_y = np.broadcast_to(ys[:, None, None, :], shape)
    values = np.asarray(function(grid_x.ravel(), grid_y.ravel()), dtype=np.float64).reshape(shape)
    summed = (values * np.multiply.outer(weights, weights)).sum(axis=(2, 3))
    return (summed * 0.25 * np.multiply.outer(yhigh - ylow, xhigh - xlow)).ravel()


def _th3_weights(hist: Any, source: Any) -> tuple[np.ndarray[Any, Any], Any, Any, Any]:
    """Evaluate a 3-D function or histogram across ``hist``'s bin centres."""
    xs = hist._xrd.axes[0].centers()
    ys = hist._xrd.axes[1].centers()
    zs = hist._xrd.axes[2].centers()
    gx, gy, gz = np.meshgrid(xs, ys, zs, indexing="ij")
    if isinstance(source, TH1):
        weights = np.asarray(source._xrd.values(), dtype=np.float64).ravel()
    else:
        weights = np.asarray(source.Eval(gx.ravel(), gy.ravel(), gz.ravel()), dtype=np.float64)
    return np.maximum(weights.ravel(), 0.0), gx.ravel(), gy.ravel(), gz.ravel()


def _projected_axis(
    histogram: Any, axis: str, name: Any, ranges: dict[str, Any], option: Any
) -> Any:
    """One axis of a ``TH3`` kept and the other two summed over the bins asked for.

    This is ROOT's ``TH3::DoProject1D``, which sets each first and last bin as a range on a
    copy of the axis summed: two that ``SetRange`` takes as no range - the last before the
    first, as by default - are every bin of that axis and its flow, whatever range the
    histogram's own axis has. The kept axis keeps to its range. The histogram is named
    ``<name>_p<axis>`` when no name is given and titled ``<title> ( Projection X )``.
    """
    from .axes import range_set
    from .histops import _kept, _projection_words

    called = f"{histogram.GetName()}{name}" if name == f"_p{axis}" else str(name)
    bounds = {}
    for letter, given in ranges.items():
        nbins = histogram._xrd.axes["xyz".index(letter)].nbins
        bounds[letter] = range_set(nbins, *given) or (0, nbins + 1)
    engine = histogram._xrd.projection(axis, called, bounds, **_projection_words(option))
    made = _kept(engine)
    made.SetTitle(f"{histogram.GetTitle()} ( Projection {axis.upper()} )")
    return made


class TH3(TH1, TAtt3D):
    """``TH3``: a histogram of three axes."""

    CLASS_TITLE = "3-Dim histogram base class"
    DIM = 3

    def Browse(self, b: Any = None) -> None:
        """``TH3::Browse``: default empty browser draw options to ``BOX`` so 3-D histograms draw."""
        option = b.GetDrawOption() if b is not None else ""
        self.Draw(option or "BOX")
        update_pad()

    def ProjectionX(  # type: ignore[override]  # two axes' bins, where a TH2's takes one's
        self, name: str = "_px", iymin: int = 0, iymax: int = -1, izmin: int = 0,
        izmax: int = -1, option: str = "",
    ) -> Any:  # fmt: skip
        """``TH3::ProjectionX``: y and z summed over the bins given - all, flow too, if none."""
        summed = {"y": (iymin, iymax), "z": (izmin, izmax)}
        return _projected_axis(self, "x", name, summed, option)

    def ProjectionY(  # type: ignore[override]  # two axes' bins, where a TH2's takes one's
        self, name: str = "_py", ixmin: int = 0, ixmax: int = -1, izmin: int = 0,
        izmax: int = -1, option: str = "",
    ) -> Any:  # fmt: skip
        """``TH3::ProjectionY``: x and z summed over the bins given."""
        summed = {"x": (ixmin, ixmax), "z": (izmin, izmax)}
        return _projected_axis(self, "y", name, summed, option)

    def ProjectionZ(
        self, name: str = "_pz", ixmin: int = 0, ixmax: int = -1, iymin: int = 0,
        iymax: int = -1, option: str = "",
    ) -> Any:  # fmt: skip
        """``TH3::ProjectionZ``: x and y summed over the bins given."""
        summed = {"x": (ixmin, ixmax), "y": (iymin, iymax)}
        return _projected_axis(self, "z", name, summed, option)

    def FillRandom(self, fname: Any, ntimes: int = 5000, rng: Any = None) -> None:
        """``TH3::FillRandom``: sample ``ntimes`` entries from a ``TF3`` or 3-D histogram."""
        from .randoms import current_generator
        from .troot import gROOT
        from .wrapping import unwrap

        source = gROOT.GetFunction(fname) if isinstance(fname, str) else fname
        generator = unwrap(rng) if rng is not None else current_generator()
        if source is None or int(ntimes) <= 0:
            return
        weights, gx, gy, gz = _th3_weights(self, source)
        cdf = np.cumsum(weights)
        if cdf.size == 0 or cdf[-1] <= 0.0:
            return
        draws = np.asarray(generator.rndm(int(ntimes)), dtype=np.float64) * cdf[-1]
        picked = np.minimum(np.searchsorted(cdf, draws, side="right"), cdf.size - 1)
        self._xrd.fill(gx[picked], gy[picked], gz[picked])


def _kind(base: type, letter: str, title: str) -> type:
    """The class of one storage kind: ``TH1F`` is a ``TH1`` keeping floats."""
    name = f"{base.__name__}{letter}"
    return type(name, (base,), {"KIND": letter, "CLASS_TITLE": title, "__doc__": f"``{name}``."})


_TITLES = {"C": "one byte per channel", "S": "one short per channel", "I": "one int per channel",
           "L": "one 64 bit integer per channel", "F": "one float per channel",
           "D": "one double per channel"}  # fmt: skip

TH1C: Any = _kind(TH1, "C", f"1-Dim histograms ({_TITLES['C']})")
TH1S: Any = _kind(TH1, "S", f"1-Dim histograms ({_TITLES['S']})")
TH1I: Any = _kind(TH1, "I", f"1-Dim histograms ({_TITLES['I']})")
TH1L: Any = _kind(TH1, "L", f"1-Dim histograms ({_TITLES['L']})")
TH1F: Any = _kind(TH1, "F", f"1-Dim histograms ({_TITLES['F']})")
TH1D: Any = _kind(TH1, "D", f"1-Dim histograms ({_TITLES['D']})")
TH1K: Any = TH1D
TH2C: Any = _kind(TH2, "C", f"2-Dim histograms ({_TITLES['C']})")
TH2S: Any = _kind(TH2, "S", f"2-Dim histograms ({_TITLES['S']})")
TH2I: Any = _kind(TH2, "I", f"2-Dim histograms ({_TITLES['I']})")
TH2L: Any = _kind(TH2, "L", f"2-Dim histograms ({_TITLES['L']})")
TH2F: Any = _kind(TH2, "F", f"2-Dim histograms ({_TITLES['F']})")
TH2D: Any = _kind(TH2, "D", f"2-Dim histograms ({_TITLES['D']})")
TH3C: Any = _kind(TH3, "C", f"3-Dim histograms ({_TITLES['C']})")
TH3S: Any = _kind(TH3, "S", f"3-Dim histograms ({_TITLES['S']})")
TH3I: Any = _kind(TH3, "I", f"3-Dim histograms ({_TITLES['I']})")
TH3L: Any = _kind(TH3, "L", f"3-Dim histograms ({_TITLES['L']})")
TH3F: Any = _kind(TH3, "F", f"3-Dim histograms ({_TITLES['F']})")
TH3D: Any = _kind(TH3, "D", f"3-Dim histograms ({_TITLES['D']})")

for _cls in (TH1C, TH1S, TH1I, TH1L, TH1F, TH1D, TH2C, TH2S, TH2I, TH2L, TH2F, TH2D,
             TH3C, TH3S, TH3I, TH3L, TH3F, TH3D):  # fmt: skip
    register(_cls.__name__, factory=partial(adopt, _cls))


# -- the macro a histogram is saved as -----------------------------------------------------------

#: How many histograms this process has written into a macro. ROOT names each variable after the
#: histogram and that count, so two histograms of one name do not collide: ``h__1``, ``h__2``.
SAVED = [0]

def _identifier(name: str) -> str:
    """``MapCppName``: the name as a C++ identifier a compiler takes.

    ROOT spells a character C++ will not take as the letters of its name - ``<`` is ``lE``,
    ``(`` is ``pL``, a space is ``sP`` - which is ``ROOT::TMetaUtils::GetCppName``'s encoding,
    and the identifiers ROOT's own `testMapCppName` file is written with are that encoding of
    the histogram's name character for character.
    """
    from .metautils import _cpp_name

    return _cpp_name(str(name)) or "unnamed"


def _save_name(histogram: Any, option: str, testfdir: bool = False) -> str:
    """``TH1::ProvideSaveName``: the variable a macro gives this histogram - its own name and a
    count, unless the name is one ROOT leaves alone or the option asks for a ``colz`` draw.

    ``testfdir`` is what ``TProfile`` and ``TH2Poly`` pass: with it the count is added only to a
    histogram that is in no directory, since one in a directory is that directory's name.
    """
    held = str(histogram.GetName())
    plain = (
        "Graph" not in held
        and "_stack_" not in held
        and "colz" not in str(option).lower()
        and (not testfdir or histogram.GetDirectory() is None)
    )
    if plain:
        SAVED[0] += 1
        held += f"__{SAVED[0]}"
    return _identifier(held or "unnamed")


def _number(value: Any) -> str:
    """A value as a macro writes it: C++'s ``setprecision(digits10 + 1)`` in its default float
    format - sixteen significant digits and no trailing zeros, so 5.2 is ``5.2``."""
    return f"{float(value):.16g}"


def _cpp_text(text: Any) -> str:
    """``TString::ReplaceSpecialCppChars``: the escapes a C++ string literal needs."""
    return str(text).replace("\\", "\\\\").replace('"', '\\"')


def _constructor(histogram: Any, name: str, out: list[str]) -> None:
    """The line that makes the histogram, appended: its name and title as C++ strings, and the
    binning of each axis it has - a bin count and two limits per axis.

    ``SavePrimitiveConstructor`` writes it because a macro spells a class out once: the second
    ``TH1F`` of a canvas is ``h2 = new TH1F(...)`` with no type in front of it.
    """
    args = [f'"{_cpp_text(histogram.GetName())}"', f'"{_cpp_text(histogram.GetTitle())}"']
    axes = (histogram.GetXaxis(), histogram.GetYaxis(), histogram.GetZaxis())
    for axis in axes[: histogram.GetDimension()]:
        args.append(str(axis.GetNbins()))
        args += [_number(axis.GetXmin()), _number(axis.GetXmax())]
    TObject.SavePrimitiveConstructor(out, histogram.ClassName(), name, ", ".join(args))


def _att_numbers(out: list[str], name: str, histogram: Any) -> None:
    """``TAttFill``/``TAttLine``/``TAttMarker``'s own save rules, whose defaults are ROOT's -1 for
    a fill and 1 for a colour, a style or a width - so a member ROOT never changed is left out."""
    for setter, value, default, colour in (
        ("SetFillColor", histogram.GetFillColor(), -1, True),
        ("SetFillStyle", histogram.GetFillStyle(), -1, False),
        ("SetLineColor", histogram.GetLineColor(), 1, True),
        ("SetLineStyle", histogram.GetLineStyle(), 1, False),
        ("SetLineWidth", histogram.GetLineWidth(), 1, False),
        ("SetMarkerColor", histogram.GetMarkerColor(), 1, True),
        ("SetMarkerStyle", histogram.GetMarkerStyle(), 1, False),
        ("SetMarkerSize", histogram.GetMarkerSize(), 1, False),
    ):
        if float(value) != float(default):
            written = saved(value) if colour else _number(value)
            out.append(f"   {name}->{setter}({written});")


def _axis_number(
    out: list[str], prefix: str, setter: str, value: Any, default: float, tolerance: float, *,
    colour: bool = False,
) -> None:
    """One axis setting, written only when it differs from ROOT's own default for an axis - by
    ``tolerance`` for a float, exactly for a font or a count."""
    changed = abs(float(value) - default) > tolerance if tolerance else float(value) != default
    if changed:
        written = saved(value) if colour else _number(value)
        out.append(f"{prefix}{setter}({written});")


def _axis_attributes(out: list[str], prefix: str, axis: Any) -> None:
    """``TAxis::SaveAttributes`` over ``TAttAxis::SaveAttributes``: the title the axis was given,
    then every look that differs from ROOT's own default for an axis."""
    if axis.GetTitle():
        out.append(f'{prefix}SetTitle("{_cpp_text(axis.GetTitle())}");')
    _axis_number(out, prefix, "SetNdivisions", axis.GetNdivisions(), 510, 0.0)
    _axis_number(out, prefix, "SetAxisColor", axis.GetAxisColor(), 1, 0.0, colour=True)
    _axis_number(out, prefix, "SetLabelColor", axis.GetLabelColor(), 1, 0.0, colour=True)
    _axis_number(out, prefix, "SetLabelFont", axis.GetLabelFont(), 62, 0.0)
    _axis_number(out, prefix, "SetLabelOffset", axis.GetLabelOffset(), 0.005, 0.0001)
    _axis_number(out, prefix, "SetLabelSize", axis.GetLabelSize(), 0.035, 0.001)
    _axis_number(out, prefix, "SetTitleSize", axis.GetTitleSize(), 0.035, 0.001)
    _axis_number(out, prefix, "SetTickLength", axis.GetTickLength(), 0.03, 0.001)
    _axis_number(out, prefix, "SetTitleOffset", axis.GetTitleOffset(), 0.0, 0.001)
    _axis_number(out, prefix, "SetTitleColor", axis.GetTitleColor(), 1, 0.0, colour=True)
    _axis_number(out, prefix, "SetTitleFont", axis.GetTitleFont(), 62, 0.0)


def _written(out: list[str], name: str, setter: str, values: list[float], first: int = 0) -> None:
    """A ``Set`` per bin that is not zero, as ROOT's macro writes one - its own ``bin,value`` and
    no blanks. A cell of nothing is the cell the constructor already made.

    ``first`` is the number ``values`` starts at: a histogram's cells count from the underflow
    bin 0, and a ``TH2Poly``'s bins count from 1, so the number written is not the position.
    """
    for at, value in enumerate(values, start=first):
        if value:
            out.append(f"   {name}->{setter}({at},{_number(value)});")


def _appearance(histogram: Any, out: list[str], name: str) -> None:
    """Everything after the cells: the entries, the directory, the statistics box, the option,
    the fill/line/marker look and the three axes - in ROOT's own order."""
    if histogram.GetEntries():
        out.append(f"   {name}->SetEntries({_number(histogram.GetEntries())});")
    if histogram.GetDirectory() is None:
        out.append(f"   {name}->SetDirectory(nullptr);")
    if histogram.TestBit(histogram.kNoStats):
        out.append(f"   {name}->SetStats(0);")
    if str(histogram.GetOption()):
        out.append(f'   {name}->SetOption("{_cpp_text(histogram.GetOption())}");')
    _att_numbers(out, name, histogram)
    for spelling, axis in (
        ("X", histogram.GetXaxis()), ("Y", histogram.GetYaxis()), ("Z", histogram.GetZaxis()),
    ):
        _axis_attributes(out, f"   {name}->Get{spelling}axis()->", axis)
