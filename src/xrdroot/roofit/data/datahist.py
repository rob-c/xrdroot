"""``RooDataHist``: binned data - a weight per bin, kept as one event at each bin's centre.

``RooDataHist("dh", "dh", x, Import(h))`` takes a histogram's bins - the
variable's range widened to the nearest bin boundaries, as
``RooDataHist::adjustBinning`` widens it - and ``RooDataHist("dh", "dh",
x, data)`` bins a dataset in the variable's binning. Either way it is a
dataset of one event per bin, at the bin's centre, weighing the bin's
content, with the squared errors kept beside: so a likelihood, a plot or a
sum over it is the same code as for unbinned data, as it is in RooFit.
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ..binning import RooBinning, RooUniformBinning
from ..categories import RooAbsCategory, RooCategory
from ..cmdargs import RooCmdArg, _warned_slices, commands
from ..collections import as_list
from ..messages import ERROR, INFO, log
from ..printing import g
from .store import RooAbsData

__all__ = ["RooDataHist"]


def _same_axes(first: Any, histogram: Any) -> bool:
    """Whether two histograms' bin edges agree, axis for axis - ROOT's ``checkConsistentAxes``."""
    return all(
        np.array_equal(np.asarray(a.edges()), np.asarray(b.edges()))
        for a, b in zip(first.axes, histogram.axes, strict=True)
    )


def _explicit_map_form(args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[Any, ...] | None:
    """The explicit map constructor's parts - ``(vars, index, table, options)`` - or ``None``.

    ``RooDataHist(name, title, vars, cat, map)`` is the constructor without command
    arguments: the map of histograms by state, the index category just before it.
    A C++ ``std::map`` arrives as one of the cppstd map classes, a macro's brace
    initialiser as a plain dict.
    """
    given = _non_commands(args)
    hmap = _map_among(given)
    if hmap is None:
        return None
    return _map_import(hmap, given, kwargs)


def _non_commands(args: tuple[Any, ...]) -> list[Any]:
    """The constructor's arguments that are neither command arguments nor datasets."""
    return [one for one in args if not isinstance(one, (RooCmdArg, RooAbsData))]


def _map_among(given: list[Any]) -> Any:
    """The map of histograms by state among the plain arguments, if there is one."""
    from ...cppstd.containers import _Map, _MultiMap

    return next((one for one in given if isinstance(one, (dict, _Map, _MultiMap))), None)


def _map_import(hmap: Any, given: list[Any], kwargs: dict[str, Any]) -> tuple[Any, ...]:
    """``(vars, index, table, options)`` for an explicit map construction."""
    rest = [one for one in given if one is not hmap]
    table = dict(hmap.items()) if hasattr(hmap, "items") else dict(hmap)
    return as_list(rest[:-1]), rest[-1], table, commands([], kwargs)


def _from_numpy_vars(observables: Any, bins: Any, ranges: Any) -> list[Any]:
    """Clones of ``from_numpy``'s observables, each wearing the binning it was given.

    A bin count needs the variable's ``ranges`` pair; an array of edges becomes a
    ``RooBinning``; nothing leaves the variable's own binning.
    """
    made_vars = [var.clone(var.GetName()) for var in as_list(observables)]
    given = list(bins) if bins is not None else [None] * len(made_vars)
    windows = list(ranges) if ranges is not None else [None] * len(made_vars)
    for var, one, window in zip(made_vars, given, windows, strict=True):
        if one is None:
            continue
        if np.ndim(one) == 0:
            if window is None:
                raise ValueError(
                    "If a scalar number of bins is given, you must also provide an "
                    "explicit range.")
            var.setBinning(RooUniformBinning(float(window[0]), float(window[1]), int(one)))
        else:
            var.setBinning(_binning(np.asarray(one, dtype=np.float64)))
    return made_vars


def _from_numpy_errors(flat: Any, weights_squared_sum: Any, size: int) -> Any:
    """``from_numpy``'s bin errors - the square roots of the squared-weight sum.

    A histogram of non-integer weights must have it, with the sentences ROOT's own
    pythonisation refuses with.
    """
    if weights_squared_sum is None:
        if not np.allclose(flat, flat.round()):
            raise ValueError(
                "Your input histogram has non-integer weights! You must also provide "
                "weights_squared_sum to provide the complete information to "
                "RooDataHist.from_numpy().")
        return None
    if size != len(weights_squared_sum):
        raise ValueError(
            "Length of weights_squared_sum array doesn't match the size of the "
            "RooDataHist.")
    return np.sqrt(np.asarray(weights_squared_sum, dtype=np.float64))


def _slice_table(options: Any) -> Any:
    """The state-to-histogram table of an ``Index`` construction: a map, or the slices."""
    histogram = options.get("Import")
    if isinstance(histogram, dict):
        return histogram
    if options.every("Import")[1:]:
        from .slices import _slices

        return _slices(options)
    return None


def _validated_set(
    name: Any, chosen: list[Any], index: Any, hmap: dict[str, Any]
) -> tuple[dict[str, Any], Any]:
    """The histograms of a state-map import, checked as ROOT checks one.

    A map of ``RooDataHist`` per state is refused with what to do instead; a state
    the index category lacks, a histogram whose axes differ from the first, and a
    histogram of the wrong dimension are refused with ROOT's own sentences.
    """
    from ...cppstd.objects import CppInvalidArgument

    if any(isinstance(one, RooAbsData) for one in hmap.values()):
        raise UnsupportedFeatureError(
            "RooDataHist's import of a map of RooDataHists by index-category state is "
            "not here yet; import one histogram per state, or add each state's data "
            "histogram with add() into a slice built per state."
        )
    _checked_labels(name, index, hmap, CppInvalidArgument)
    return _checked_histograms(name, chosen, hmap, CppInvalidArgument)


def _checked_labels(name: Any, index: Any, hmap: dict[str, Any], error: Any) -> None:
    """Refuse a state the index category lacks, with ROOT's sentence for it."""
    for label in hmap:
        if not index.hasLabel(label):
            said = (
                f'RooDataHist::RooDataHist("{name}") you are providing import data for '
                f'the category state "{label}", but the index category '
                f'"{index.GetName()}" has no such state!'
            )
            log(None, ERROR, "InputArguments", said)
            raise error(said)


def _checked_histograms(
    name: Any, chosen: list[Any], hmap: dict[str, Any], error: Any
) -> tuple[dict[str, Any], Any]:
    """The state's histograms, with consistent axes and the right dimension - ROOT's checks."""
    histograms = {label: _histogram_of(one) for label, one in sorted(hmap.items())}
    first = next(iter(histograms.values()))
    for histogram in histograms.values():
        if _same_axes(first, histogram):
            continue
        log(None, ERROR, "InputArguments", f"Axes of histogram {histogram.name} are not "
            f"consistent with first processed histogram {first.name}")
        raise error("Axes of inputs for RooDataHist are inconsistent")
    if len(chosen) != len(first.axes):
        log(None, ERROR, "InputArguments", f"RooDataHist::importTH1Set({name}): dimension "
            "of input histogram must match number of continuous variables")
        raise error(
            "Inputs histograms for RooDataHist are not compatible with dimensions of "
            "variables.")
    return histograms, first


def _histogram_of(obj: Any) -> Any:
    """The :class:`xrdroot.Histogram` a pyroot ``TH1`` - or anything with ``_xrd`` - stands for."""
    return getattr(obj, "_xrd", obj)


def _sorted_arguments(args: tuple[Any, ...]) -> tuple[list[Any], list[Any], list[Any]]:
    """The arguments sorted: the others, the datasets, and the commands."""
    found: tuple[list[Any], list[Any], list[Any]] = ([], [], [])
    for one in args:
        found[1 if isinstance(one, RooAbsData) else 2 if isinstance(one, RooCmdArg) else 0].append(
            one)  # fmt: skip
    return found


def _arguments(args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[list[Any], list[Any], Any]:
    """The variables, the datasets to fill from, and the options, of a constructor's arguments."""
    variables, sources, given = _sorted_arguments(args)
    hists = [a for a in variables[1:] if hasattr(a, "_xrd")]  # (name, title, vars, TH1*)
    options = commands([*given, RooCmdArg("Import", hists[0])] if hists else given, kwargs)
    return (as_list(variables[0]) if variables else []), sources, options


class RooDataHist(RooAbsData):
    """Binned data over one or more variables."""

    def __init__(self, name: Any = "", title: Any = "", *args: Any, **kwargs: Any) -> None:
        explicit = _explicit_map_form(args, kwargs)
        if explicit is not None:
            # the explicit constructor: ``RooDataHist(name, title, vars, cat, map)`` -
            # the map of histograms by state, the index category before it
            chosen, index, table, options = explicit
            self._import_set(name, title, chosen, index, table, options)
            return
        self._init_commands(name, title, args, kwargs)

    def _init_commands(
        self, name: Any, title: Any, args: tuple[Any, ...], kwargs: dict[str, Any]
    ) -> None:
        """The command-argument constructors: a plain histogram, a dataset - or, with an
        ``Index`` category, one histogram per state of it."""
        chosen, sources, options = _arguments(args, kwargs)
        index = options.get("Index")
        table = None if index is None else _slice_table(options)
        if table is not None:
            _warned_slices("RooDataHist::ctor", name, options)
            self._import_set(name, title, chosen, index, table, options)
            return
        self._init_plain(name, title, chosen, options, sources)

    def _init_plain(
        self, name: Any, title: Any, chosen: list[Any], options: Any, sources: list[Any]
    ) -> None:
        """A plain construction: a histogram's bins, a dataset's events, or nothing."""
        histogram = options.get("Import")
        super().__init__(name, title, chosen)
        self._weights = np.zeros(0)
        self._sumw2 = np.zeros(0)
        if histogram is not None and not isinstance(histogram, RooAbsData):
            self._import(chosen, _histogram_of(histogram), bool(options.get("Import", 1, False)))
            return
        self._empty()
        source = sources[0] if sources else histogram
        if source is not None:
            self.add_data(source)

    def _import_set(
        self, name: Any, title: Any, chosen: list[Any], index: Any, hmap: dict[str, Any],
        options: Any,
    ) -> None:  # fmt: skip
        """``importTH1Set``: one histogram per state of the index category, in one grid.

        The category is one more dimension of the histogram, its states the bins of
        it, in the order of their indices; each state's ``TH1`` fills its slice of
        the grid, and a state without one is left empty. The first histogram in the
        map's order fixes the binning of every continuous variable, and a later one
        whose axes differ is refused, as ROOT refuses one - with ROOT's sentences.
        """
        histograms, first = _validated_set(name, chosen, index, hmap)
        super().__init__(name, title, [index, *chosen])
        self._weights = np.zeros(0)
        self._sumw2 = np.zeros(0)
        offsets = [
            self._adjust(var, axis)
            for var, axis in zip(self._vars[1:], first.axes, strict=True)
        ]
        self._empty()
        self._weights = self._weights.reshape(self._grid_shape())
        self._sumw2 = self._sumw2.reshape(self._grid_shape())
        real = tuple(self._bins()[1:])
        pick = tuple(slice(o, o + n) for o, n in zip(offsets, real, strict=True))
        for label, histogram in histograms.items():
            place = self._states_order().index(index.lookupIndex(label))
            window = (slice(place, place + 1),) + (slice(None),) * len(chosen)
            self._weights[window] = np.asarray(
                histogram.values(), dtype=np.float64)[pick][None, ...]
            self._sumw2[window] = np.asarray(
                histogram.errors(), dtype=np.float64)[pick][None, ...] ** 2
        self._weights = self._weights.reshape(-1)
        self._sumw2 = self._sumw2.reshape(-1)

    def _states_order(self) -> list[int]:
        """The index category's states, in the order of their indices - its bin order."""
        return sorted(self._vars[0].states().values())

    def _bins(self) -> list[int]:
        """One bin count per variable: a real variable's bins, a category's states."""
        return [
            len(one.states()) if isinstance(one, RooAbsCategory) else one.getBinning().numBins()
            for one in self._vars
        ]

    def _grid_shape(self) -> tuple[int, ...]:
        """The grid's shape: one dimension per variable, the last varying fastest."""
        return tuple(self._bins())

    # -- bins ---------------------------------------------------------------------

    def _grid_weights(self) -> np.ndarray[Any, Any]:
        """The bins' weights: a binned dataset always has them."""
        assert self._weights is not None
        return self._weights

    def _edges(self) -> list[np.ndarray[Any, Any]]:
        """One variable's bin edges each: a real variable's boundaries, a category's indices.

        A category's bins are its states, in the order of their indices - which
        ``searchsorted`` over the indices turns into the state's bin, so a
        category column, holding a state's index, finds its bin as a value does.
        """
        return [
            np.array(sorted(one.states().values()), dtype=np.float64)
            if isinstance(one, RooAbsCategory)
            else one.getBinning().array()
            for one in self._vars
        ]

    def _empty(self) -> None:
        """A bin for every combination of the variables' bins, each weighing nothing."""
        centres = [
            e if isinstance(one, RooAbsCategory) else 0.5 * (e[1:] + e[:-1])
            for one, e in zip(self._vars, self._edges(), strict=True)
        ]
        grid = list(itertools.product(*centres)) or [()]
        for index, one in enumerate(self._vars):
            self._columns[one.GetName()] = np.array(
                [point[index] for point in grid], dtype=np.float64
            )
        self._weights = np.zeros(len(grid))
        self._sumw2 = np.zeros(len(grid))
        for one, centre in zip(
            self._vars, grid[-1], strict=False
        ):  # RooFit's variables end at the last bin
            if isinstance(one, RooCategory):
                one.setIndex(int(centre))
            elif not isinstance(one, RooAbsCategory):
                one.setVal(float(centre))

    def _bin_of(self, columns: dict[str, Any]) -> np.ndarray[Any, Any]:
        """The flat bin number of each event, or -1 for one outside every range."""
        flat = np.zeros(len(next(iter(columns.values()))), dtype=np.int64)
        valid = np.ones(len(flat), dtype=bool)
        for one, edges in zip(self._vars, self._edges(), strict=False):
            values = np.asarray(columns[one.GetName()], dtype=np.float64)
            if isinstance(one, RooAbsCategory):
                # a category's bins are its states: a state's index is its bin, and
                # a value that is none of them is outside every bin
                found = np.clip(np.searchsorted(edges, values, side="left"), 0, len(edges) - 1)
                valid &= edges[found] == values
                flat = flat * len(edges) + found
                continue
            found = np.searchsorted(edges, values, side="right") - 1
            found = np.where(values == edges[-1], len(edges) - 2, found)
            valid &= (found >= 0) & (found < len(edges) - 1)
            flat = flat * (len(edges) - 1) + np.clip(found, 0, len(edges) - 2)
        return np.where(valid, flat, -1)

    def add_data(self, data: RooAbsData) -> None:
        """Fill in a dataset's events, each weighing its weight."""
        columns = {one.GetName(): data.column(one.GetName()) for one in self._vars}
        self.add_arrays(columns, data.weights() if data.isWeighted() else None)

    def add_arrays(self, columns: dict[str, Any], weights: Any = None, sumw2: Any = None) -> None:
        """Fill in events given a column at a time, each weighing ``weights`` or one.

        An event outside every variable's range is dropped, as ``RooDataHist::add``
        drops one no bin holds. ``sumw2``, when given, is what each bin's squared
        error accumulates - ``reduceEng`` hands the bins it re-adds their own -
        and otherwise a bin's is the square of its weight, as a plain add's is.
        """
        bins = self._bin_of(columns)
        keep = bins >= 0
        each = np.ones(len(bins)) if weights is None else np.asarray(weights, dtype=np.float64)
        size = len(self._grid_weights())
        self._weights = self._grid_weights() + np.bincount(bins[keep], each[keep], size)
        squares = np.square(each) if sumw2 is None else np.asarray(sumw2, dtype=np.float64)
        self._sumw2 = self._sumw2 + np.bincount(bins[keep], squares[keep], size)

    def _import(self, chosen: list[Any], histogram: Any, density: bool) -> None:
        """``importTH1``: the histogram's bins inside the variables' ranges, the ranges widened to
        them."""
        offsets = [self._adjust(var, histogram.axes[i]) for i, var in enumerate(chosen)]
        self._empty()
        values, errors = histogram.values(), histogram.errors()
        window = tuple(
            slice(o, o + one.getBins()) for o, one in zip(offsets, self._vars, strict=False)
        )
        self._weights = np.asarray(values[window], dtype=np.float64).reshape(-1).copy()
        self._sumw2 = np.asarray(errors[window], dtype=np.float64).reshape(-1) ** 2
        if density:
            volume = self.binVolumes()
            self._weights, self._sumw2 = self._weights * volume, self._sumw2 * volume

    def _adjust(self, var: Any, axis: Any) -> int:
        """``_adjustBinning``: the variable's range moved out to the axis's bin edges; its first
        bin."""
        edges = np.asarray(axis.edges(), dtype=np.float64)
        low, high = var.getMin(), var.getMax()
        tolerance = 1e-6 * (edges[-1] - edges[0]) / (len(edges) - 1)
        first = max(int(np.searchsorted(edges, low + tolerance, side="right")) - 1, 0)
        last = min(int(np.searchsorted(edges, high - tolerance, side="right")) - 1, len(edges) - 2)
        uniform = np.allclose(np.diff(edges), edges[1] - edges[0])
        made: Any = (
            RooUniformBinning(edges[first], edges[last + 1], last - first + 1)
            if uniform
            else _binning(edges[first : last + 2])
        )
        if uniform:
            var.setRange(float(edges[first]), float(edges[last + 1]))
        else:
            var.setBinning(made)
        if abs(edges[first] - low) > tolerance or abs(edges[last + 1] - high) > tolerance:
            log(
                self,
                INFO,
                "DataHandling",
                f"RooDataHist::adjustBinning({self._name}): fit range of "
                f"variable {var.GetName()} expanded to nearest bin boundaries: "
                f"[{g(low)},{g(high)}] --> "
                f"[{g(edges[first])},{g(edges[last + 1])}]",
            )
        self._vars.find(var.GetName()).setBinning(made)
        return first

    # -- what it holds ------------------------------------------------------------

    def to_numpy(self) -> tuple[Any, list[Any]]:
        """PyROOT's ``to_numpy``: the bins' weights and their edges, as ``numpy.histogramdd``.

        The weights are a multidimensional array, one dimension per variable in the
        order they were given; the edges are one array per variable - a variable's
        own binning's boundaries, as ROOT's pythonisation reads them.
        """
        shape = tuple(self._bins())
        counts = np.asarray(self._weights).reshape(shape)
        edges = [np.asarray(e, dtype=np.float64) for e in self._edges()]
        return counts, edges

    @classmethod
    def from_numpy(
        cls, counts: Any, observables: Any, bins: Any = None, ranges: Any = None,
        weights_squared_sum: Any = None, name: Any = None, title: Any = None,
    ) -> RooDataHist:  # fmt: skip
        """PyROOT's ``from_numpy``: a histogram of ``counts``, in the binnings it names.

        The argument structure is ``numpy.histogramdd``'s: ``counts`` one dimension
        per variable; ``bins`` per variable an array of edges, or a bin count that
        needs the variable's ``ranges`` pair, or nothing for the variable's own
        binning; ``weights_squared_sum`` the squared weights of the samples that
        filled it, which a histogram of non-integer weights must have - with the
        sentences ROOT's own pythonisation refuses with.
        """
        made_vars = _from_numpy_vars(observables, bins, ranges)
        made = cls("" if name is None else name, "" if title is None else title, made_vars)
        flat = np.asarray(counts, dtype=np.float64).reshape(-1)
        if len(made) != len(flat):
            raise ValueError(
                "Length of hist_weights array doesn't match the size of the RooDataHist.")
        errors = _from_numpy_errors(flat, weights_squared_sum, len(made))
        for i, weight in enumerate(flat):
            made.set(i, float(weight), float(errors[i]) if errors is not None else -1)
        return made

    def reduce(self, *args: Any, **kwargs: Any) -> RooDataHist:
        """``RooAbsData::reduce``, as ``reduceEng`` makes it for binned data: re-gridded.

        A fresh histogram over the variables the subset keeps (this one's, in this
        one's order), every kept bin added into it - so a dropped dimension's bins
        add together, and the kept bins keep their squared errors - as
        ``RooDataHist::reduceEng`` re-adds them one at a time.
        """
        from .reducing import _chosen, _kept, _options

        options = _options(args, kwargs)
        keep = _kept(self, options)
        names = {one.GetName() for one in _chosen(self, options)}
        made = RooDataHist(
            self._name, self._title,
            [one for one in self._vars if one.GetName() in names])
        assert self._sumw2 is not None and self._weights is not None
        squares: Any = self._sumw2[keep]
        weights: Any = self._weights[keep]
        columns = {one.GetName(): self.column(one.GetName())[keep] for one in made._vars}
        made.add_arrays(columns, weights, squares)
        if "Name" in options:
            made.SetName(str(options.get("Name")))
        return made

    def binVolumes(self) -> np.ndarray[Any, Any]:
        widths = [
            np.ones(len(one.states())) if isinstance(one, RooAbsCategory) else np.diff(e)
            for one, e in zip(self._vars, self._edges(), strict=True)
        ]
        grid = list(itertools.product(*widths)) or [()]
        return np.array([float(np.prod(point)) for point in grid])

    def _bin_at(self, coords: Any) -> int:
        """The bin holding the point ``coords`` - a set of the variables - or -1 if none does."""
        given = {one.GetName(): one for one in as_list(coords)}
        point = {one.GetName(): [given[one.GetName()].getVal()] for one in self._vars}
        return int(self._bin_of(point)[0])

    def weight(self, *args: Any) -> float:
        if args:
            found = self._bin_at(args[0])
            return float(self._grid_weights()[found]) if found >= 0 else 0.0
        return super().weight()

    def get(self, index: Any = None) -> Any:
        """``get(i)``: the bin ``i``'s centre loaded into the variables - or, of a set of them,
        the bin holding that point (``get(RooArgSet(x, y))``), as ``weight()`` then reads it."""
        if index is None or isinstance(index, (int, np.integer)):
            return super().get(index)
        found = self._bin_at(index)
        return super().get(found) if found >= 0 else None

    def set(self, target: Any, weight: float, error: float = -1.0) -> None:
        """``set(bin, weight, error)`` or ``set(point, weight[, error])``: a bin's weight. ROOT
        keeps squared weights only once one comes with an error: until then a bin's is its
        weight, and after it an error's square."""
        found = int(target) if isinstance(target, (int, np.integer)) else self._bin_at(target)
        squares = np.array(self.weights_squared(), dtype=np.float64)
        tracking = bool(error > 0.0 or not np.array_equal(squares, self._grid_weights()))
        self._weights = self._grid_weights().copy()
        self._weights[found] = float(weight)
        self._sumw2 = squares if tracking else self._weights.copy()
        if tracking:
            self._sumw2[found] = float(error) * float(error)

    def numEntries(self) -> int:
        return len(self._weights) if self._weights is not None else 0

    def isWeighted(self) -> bool:
        return True

    def isNonPoissonWeighted(self) -> bool:
        w = self.weights()
        return bool(np.any((w != np.floor(w)) | (w < 0)))

    def default_binning(self, var: Any) -> Any:
        """``plotOnImpl``: a frame shows binned data in the data's own bins."""
        found = self._vars.find(var.GetName())
        return None if found is None else found.getBinning()

    def binnedClone(self, name: Any = None, title: Any = None) -> RooDataHist:
        return self

    def sum(self, correctForBinSize: bool = False, inverseCorr: bool = False) -> float:
        if not correctForBinSize:
            return float(np.sum(self._weights))
        volume = self.binVolumes()
        return float(np.sum(self._weights / volume if inverseCorr else self._weights * volume))

    def printValue(self) -> str:
        return f"{self.numEntries()} bins ({g(self.sumEntries())} weights)"

    def printArgs(self) -> str:
        return "[" + ",".join(one.GetName() for one in self._vars) + "]"

    def printMultiline(self, contents: int, verbose: bool, indent: str) -> str:
        """The store's lines, then the binned dataset's own: its bins, their weight, its
        variables - listed straight after ``Observables:``, as RooFit leaves them."""
        from ..printing import kExtras, kName, kTitle, kValue, kVerbose

        text = super().printMultiline(contents, verbose, indent)
        text += f"{indent}Binned Dataset {self._name} ({self._title})\n"
        text += f"{indent}  Contains {self.numEntries()} bins with a total weight of "
        text += f"{g(self.sumEntries())}\n"
        if not verbose:
            return text + f"{indent}  Observables {self._vars.printValue()}\n"
        listed = self._vars.printStream(kName | kValue | kExtras | kTitle, kVerbose, indent + "  ")
        return text + f"{indent}  Observables: " + listed


def _binning(edges: np.ndarray[Any, Any]) -> RooBinning:
    made = RooBinning(float(edges[0]), float(edges[-1]))
    for edge in edges:
        made.addBoundary(float(edge))
    return made
