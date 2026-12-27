"""What is done with a histogram: arithmetic, rebinning, projecting, fitting, drawing from it.

Each is ROOT's method over xrdroot's: ``Add``, ``Scale``, ``Divide`` change
the histogram in place, ``Rebin(n)`` does too unless given a new name, and a
projection is a new histogram, kept in the current directory under ROOT's
name for it - ``h_px``, ``h_pfx`` - replacing without a word one of that
name, as ROOT reuses it. ``Fit`` hands back a ``TFitResultPtr``; the draws
of ``FillRandom`` and ``GetRandom`` are ``gRandom``'s.
"""

from __future__ import annotations

import itertools
import math
from copy import deepcopy
from typing import Any, cast

import numpy as np

from ...arithmetic import copied, put_statistics
from ...errors import UnsupportedFeatureError
from ...filling import add_to_cells
from ...moments import statistics
from ...stdio import unflushed_call
from .directories import current_directory
from .histgrowth import rebooked
from .messages import message
from .randoms import current_generator
from .refs import store
from .wrapping import unwrap, wrap

__all__: list[str] = []


def _emptied_profile(histogram: Any, cells: int) -> None:
    """A profile's own arrays of one number per bin, its weights and their squares, emptied
    to ``cells`` bins; nothing for any other histogram."""
    for name in ("fBinEntries", "fBinSumw2"):
        if len(histogram.members.get(name, ())):
            histogram.members[name] = np.zeros(cells)


def _kept(made: Any) -> Any:
    """A new histogram wrapped, and kept in the current directory as ROOT keeps it."""
    from .histcore import auto_registration_enabled

    wrapped = wrap(made)
    here = current_directory()
    old = here.FindObject(wrapped.GetName())
    if old is not None and old is not wrapped:
        here.Remove(old)
    if wrapped._add_directory[0] and auto_registration_enabled():
        here.Append(wrapped)
    return wrapped


def _inside(f1: Any, x: list[float]) -> bool:
    """``TF1::IsInside``: ``x`` within the function's range, in each of its dimensions."""
    ranges = [(f1.GetXmin(), f1.GetXmax())]
    if f1.GetNdim() > 1:
        ranges.append((f1.GetYmin(), f1.GetYmax()))
    if f1.GetNdim() > 2:
        ranges.append((f1.GetZmin(), f1.GetZmax()))
    return all(low <= value <= high for value, (low, high) in zip(x, ranges, strict=False))


def _evaluated(f1: Any, x: list[float], opt: str) -> float | None:
    """``f1`` at ``x`` for ``TH1::Eval`` - or a Poisson count of that mean, for ``"s"``; or
    ``None`` where ``"r"`` leaves out a point outside the function's range."""
    if "r" in opt and not _inside(f1, x):
        return None
    fu = float(f1.Eval(*x))
    return float(current_generator().poisson_d(fu)) if "s" in opt else fu


def _at_centres(f1: Any, points: Any) -> Any:
    """``f1`` at each of ``points``, and not a number where it adds nothing: out of its range,
    or rejected by its own code. A plain function of Python takes every coordinate at once."""
    if not hasattr(f1, "EvalPar"):
        return np.asarray(f1(*points.T), dtype=np.float64)
    inside = np.array([_inside(f1, row) for row in points.tolist()])
    return np.where(inside, _called(f1, points, inside), np.nan)


def _called(f1: Any, points: Any, inside: Any) -> Any:
    """A formula worked out at every one of ``points``; or a function's code called at those
    that are ``inside``, one after another, since it may reject one."""
    if f1._coded() is None:
        columns = points[:, 0] if f1.GetNdim() == 1 else points[:, : f1.GetNdim()]
        return np.asarray(unwrap(f1).evaluate(columns, None), dtype=np.float64)
    found = np.full(len(points), np.nan)
    for at in np.flatnonzero(inside):
        f1.RejectPoint(False)
        value = f1.EvalPar(points[at])
        found[at] = np.nan if f1.RejectedPoint() else value
    return found


def _means(f1: Any, axis: Any) -> Any:
    """The mean of ``f1`` over each bin, the flow bins included, and not a number where the
    bin's centre is out of its range."""
    found = np.full(axis.GetNbins() + 2, np.nan)
    for bin in range(len(found)):
        if _inside(f1, [axis.GetBinCenter(bin)]):
            low, high = axis.GetBinLowEdge(bin), axis.GetBinUpEdge(bin)
            found[bin] = f1.Integral(low, high, 0.0) / axis.GetBinWidth(bin)
    return found


def _within(r1: float, low: float, high: float) -> float:
    """How far into its bin a draw lands: ROOT adds nothing when it is at the bin's start."""
    return float((r1 - low) / (high - low)) if r1 > low else 0.0


def _histogram(obj: Any) -> bool:
    """Does ``obj`` stand for a histogram - rather than a function to add?"""
    from ...hist import Histogram

    return isinstance(unwrap(obj), Histogram)


def _observed(histogram: Any) -> tuple[list[float], list[float]]:
    """The centres and contents of the bins ``ROOT::Fit::FillData`` takes: those in the axis'
    range whose error is positive, an empty bin having seen nothing."""
    axis = histogram.GetXaxis()
    bins = [b for b in range(axis.GetFirst(), axis.GetLast() + 1) if histogram.GetBinError(b) > 0]
    contents = [float(histogram.GetBinContent(b)) for b in bins]
    return [float(axis.GetBinCenter(b)) for b in bins], contents


def _cumulated(
    target: Any, source: Any, widths: list[int], cut: tuple[slice, ...], forward: bool
) -> None:
    """``source``'s running sum over the block ``cut`` - every axis at once - into ``target``."""
    shape = tuple(reversed(widths))
    block = np.asarray(source, dtype=np.float64).reshape(shape)[tuple(reversed(cut))]
    for axis in range(block.ndim):
        block = (
            np.flip(np.cumsum(np.flip(block, axis), axis), axis)
            if not forward
            else np.cumsum(block, axis)
        )
    view = np.asarray(target).reshape(shape)
    view[tuple(reversed(cut))] = block


def _projection_option(option: str) -> tuple[str, str, dict[str, Any]]:
    """``Project3D``'s option split as ROOT splits it: ``_`` and what comes before its last
    ``_``; after it the option lowered and less its first ``e``, ``nuf``, ``nof`` and first
    ``o``, taken out in that order, which is how the projection's name ends; and what those
    four ask for - the errors kept, the underflow or the overflow left out of what is summed,
    the kept axes whole whatever range is set on them."""
    cut = option.rfind("_")
    extra, opt = ("_" + option[:cut], option[cut + 1:]) if cut > 0 else ("", option)
    opt = opt.lower()
    said = {}
    for word in ("e", "nuf", "nof", "o"):
        said[word] = word in opt
        opt = opt.replace(word, "", 1)
    asked = {"errors": said["e"], "flow": (not said["nuf"], not said["nof"]), "original": said["o"]}
    return extra, opt, asked


def _projection_words(option: Any) -> dict[str, Any]:
    """What ``ProjectionX``'s option asks of the projection: ``e`` that the errors are kept,
    ``o`` that the kept axis stays whole whatever range is set on it. The name of a cut,
    between brackets, is not read for either."""
    opt = str(option)
    cut = opt[opt.find("["): opt.find("]") + 1] if "[" in opt else ""
    opt = opt.replace(cut, "", 1).lower()
    return {"errors": "e" in opt, "original": "o" in opt}


class Operations:
    """Arithmetic, reshaping, fitting and random numbers for a ``TH1``."""

    _xrd: Any
    _core: Any
    _replace: Any
    _axes: Any
    _widths: Any
    GetName: Any
    GetTitle: Any
    SetName: Any
    GetDimension: Any
    GetMaximum: Any
    GetSumOfWeights: Any
    Integral: Any

    # -- copies ---------------------------------------------------------------------------

    def Clone(self, newname: str = "") -> Any:
        """``Clone``: the same histogram, sharing nothing, kept in the current directory.

        It is kept beside the original of the same name, not in its place, and
        without a word: ``TH1::Copy`` appends it as ``TDirectory::Append`` does
        unless told to replace, and ``FindObject`` still finds the first.
        """
        from .histcore import auto_registration_enabled

        made = wrap(self._xrd.copy(str(newname) if newname else None))
        if made._add_directory[0] and auto_registration_enabled():
            current_directory().Append(made, False)
        return made

    def __deepcopy__(self, memo: dict[int, Any]) -> Any:
        """The copy ``copy.deepcopy`` or a ``std::vector<TH1F>`` makes: all that is the
        histogram's own, and not the directory it is in - a file, open, cannot be copied."""
        made = type(self).__new__(type(self))
        memo[id(self)] = made
        for name, value in self.__dict__.items():
            made.__dict__[name] = None if name == "_directory" else deepcopy(value, memo)
        return made

    def Copy(self, obj: Any) -> None:
        obj._replace(self._xrd.copy())

    def DrawCopy(self, option: str = "", name_postfix: str = "_copy") -> Any:
        """``DrawCopy``: draw a copy, named with ``_copy`` after, kept in no directory."""
        made = wrap(self._xrd.copy(f"{self.GetName()}{name_postfix}"))
        made.Draw(option)
        return made

    def DrawNormalized(self, option: str = "", norm: float = 1.0) -> Any:
        """``DrawNormalized``: draw a copy scaled so its bins add to ``norm``."""
        made = wrap(self._xrd.copy())
        total = self._xrd.sum()
        if total:
            made.Scale(norm / total)
        made.Draw(option)
        return made

    # -- arithmetic ---------------------------------------------------------------------

    def Add(self, h1: Any, *rest: Any) -> bool:
        """``Add(h1, c1)``, ``Add(h1, h2, c1, c2)``: ``c1*h1 + c2*h2``; ``Add(f1, c1)``: f1."""
        if rest and _histogram(rest[0]):
            numbers = [float(value) for value in rest[1:3]] + [1.0, 1.0]
            self._xrd.become_sum(unwrap(h1), unwrap(rest[0]), *numbers[:2])
            return True
        factor = float(rest[0]) if rest else 1.0
        if not _histogram(h1):
            return self._add_function(h1, factor, *rest[1:2])
        self._xrd.add(unwrap(h1), factor)
        return True

    def _add_function(self, f1: Any, c1: float, option: str = "") -> bool:
        """``Add(TF1, c1[, "I"])``: each bin gains ``c1`` times the function at its centre, or
        with ``"I"`` its mean over the bin of a one-dimensional histogram; a bin whose centre
        is outside the function's range gains nothing, and nor does one the function rejects.
        The running sums are emptied, so the statistics are the bins' from here on."""
        owner: Any = self  # a histogram, whose bins these are
        axes = [owner.GetXaxis(), owner.GetYaxis(), owner.GetZaxis()][: owner.GetDimension()]
        owner.PutStats([0.0] * 11)
        owner.SetMinimum()
        owner.SetMaximum()
        if "i" in str(option).lower() and len(axes) == 1:
            added = _means(f1, axes[0])
        else:
            centres = [axis.root_centers() for axis in self._xrd.axes]
            grid = np.meshgrid(*reversed(centres), indexing="ij")  # x fastest, as bins go
            added = _at_centres(f1, np.stack([each.ravel() for each in reversed(grid)], axis=1))
        reached = ~np.isnan(added)
        add_to_cells(self._xrd._cells(), np.where(reached, c1 * added, 0.0))
        return True

    def Eval(self, f1: Any, option: str = "") -> None:
        """``TH1::Eval``: each bin ``f1`` at its centre - added to what it holds with ``"a"``,
        else in place of it; a Poisson count of that mean with ``"s"``, as ``gRandom``'s
        ``PoissonD`` draws one bin by bin; bins ``f1`` does not reach left alone with ``"r"``.
        The squared weights, if kept, gain each one's magnitude; the entries are not counted."""
        if f1 is None:
            return
        opt = str(option).lower()
        owner: Any = self  # a histogram, whose bins these are
        if "a" not in opt:
            owner.Reset()
        squares = self._xrd._ensure_sumw2() if owner.GetSumw2N() else None
        axes = [owner.GetXaxis(), owner.GetYaxis(), owner.GetZaxis()]
        counts = [range(1, axis.GetNbins() + 1) for axis in reversed(axes)]
        for binz, biny, binx in itertools.product(*counts):  # x fastest, as ROOT's loops go
            x = [axis.GetBinCenter(n) for axis, n in zip(axes, (binx, biny, binz), strict=True)]
            fu = _evaluated(f1, x, opt)
            if fu is None:
                continue
            bin = owner.GetBin(binx, biny, binz)
            owner._add_to_bin(bin, fu)
            if squares is not None:
                squares[bin] += abs(fu)

    def Merge(self, li: Any, option: str = "") -> int:
        """``TH1::Merge``: every histogram of ``li`` added into this one - bins, squared
        weights, running sums and entries, as ``TH1Merger`` adds those binned alike - and the
        entries this then holds. Histograms binned otherwise are refused, by the merge, but
        for those autobinned by powers of two, whose ranges differ by design and which
        therefore merge onto an axis made of them all (:func:`_merged`)."""
        given = list(li)
        autobinned = self.TestBit(self.kAutoBinPTwo)  # type: ignore[attr-defined]
        if autobinned:
            made = _merged(self, given)
            if made is not None:
                self._replace(made)
            return int(self._xrd.entries)
        others = [unwrap(one) for one in given]
        replaced: Any = self  # a histogram, whose xrdroot one the merged one stands in for
        replaced._replace(type(self._xrd).merge([self._xrd, *others]))
        return int(self._xrd.entries)

    def Scale(self, c1: float = 1.0, option: str = "") -> None:
        """``Scale(c1[, "width"])``: in place; ``"width"`` divides by each bin's width too."""
        self._xrd.scale(float(c1), "width" in str(option).lower())

    def Normalize(self, option: Any = "") -> None:
        """``Normalize``: this histogram scaled so that what ``option`` names is one.

        No option - or ``"integral"`` - makes the integral over the bins' *widths* one, which
        for bins of unit total width is the sum of the contents; ``"max"`` the largest bin and
        ``"sum"`` the sum of the weights. ``GetEntries`` is untouched either way, as ROOT
        leaves it: normalising rescales what the bins hold, not how many entries went in.
        """
        how = str(option or "").strip().lower()
        if how == "max":
            largest = float(self.GetMaximum())
        elif how == "sum":
            largest = float(self.GetSumOfWeights())
        else:
            largest = float(self.Integral("width"))
        self.Scale(1.0 / largest if largest else 1.0)

    def Multiply(
        self, h1: Any, h2: Any = None, c1: float = 1.0, c2: float = 1.0, option: str = ""
    ) -> bool:
        if h2 is None:
            self._xrd.multiply(unwrap(h1))
            return True
        self._xrd.become_product(unwrap(h1), unwrap(h2), float(c1), float(c2))
        return True

    def Divide(
        self, h1: Any, h2: Any = None, c1: float = 1.0, c2: float = 1.0, option: str = ""
    ) -> bool:
        """``Divide(h1)``, or ``Divide(h1, h2, c1, c2, "B")``: this becomes ``c1*h1 / c2*h2``."""
        if h2 is None:
            self._xrd.divide(unwrap(h1))
            return True
        binomial = "B" in str(option).upper()
        self._xrd.become_ratio(unwrap(h1), unwrap(h2), float(c1), float(c2), binomial)
        return True

    def __add__(self, other: Any) -> Any:
        return wrap(self._xrd + unwrap(other))

    def __sub__(self, other: Any) -> Any:
        return wrap(self._xrd - unwrap(other))

    def __mul__(self, other: Any) -> Any:
        return wrap(self._xrd * unwrap(other))

    __rmul__ = __mul__

    def __truediv__(self, other: Any) -> Any:
        return wrap(self._xrd / unwrap(other))

    def __iadd__(self, other: Any) -> Any:
        self._xrd += unwrap(other)
        return self

    def __isub__(self, other: Any) -> Any:
        self._xrd -= unwrap(other)
        return self

    def __imul__(self, other: Any) -> Any:
        self._xrd *= unwrap(other)
        return self

    def __itruediv__(self, other: Any) -> Any:
        self._xrd /= unwrap(other)
        return self

    # -- reshaping ----------------------------------------------------------------------------

    def Rebin(self, ngroup: int = 2, newname: str = "", xbins: Any = None) -> Any:
        """``Rebin(n)``: in place; ``Rebin(n, "name")``: a new one; ``xbins``: onto those edges."""
        group: Any = (
            list(np.asarray(xbins, dtype=np.float64)[: int(ngroup) + 1])
            if xbins is not None
            else int(ngroup)
        )
        made = self._xrd.rebin(group, name=str(newname) if newname else None)
        if newname:
            return _kept(made)
        self._replace(made)
        return self

    def _rebin_along(self, along: int, ngroup: int, newname: str) -> Any:
        """One axis' bins merged and the others' left: ``TH2``'s and ``TH3``'s ``RebinX`` on."""
        if self.GetDimension() == 1:
            return self.Rebin(ngroup, newname)  # a profile's too
        groups = [1] * self.GetDimension()
        groups[along] = int(ngroup)
        made = self._xrd.rebin(*groups, name=str(newname) if newname else None)
        if newname:
            return _kept(made)
        self._replace(made)
        return self

    def RebinX(self, ngroup: int = 2, newname: str = "") -> Any:
        return self._rebin_along(0, ngroup, newname)

    def RebinY(self, ngroup: int = 2, newname: str = "") -> Any:
        return self._rebin_along(1, ngroup, newname)

    def RebinZ(self, ngroup: int = 2, newname: str = "") -> Any:
        return self._rebin_along(2, ngroup, newname)

    def Rebin2D(self, nxgroup: int = 2, nygroup: int = 2, newname: str = "") -> Any:
        made = self._xrd.rebin(int(nxgroup), int(nygroup), name=str(newname) if newname else None)
        if newname:
            return _kept(made)
        self._replace(made)
        return self

    def Rebin3D(
        self, nxgroup: int = 2, nygroup: int = 2, nzgroup: int = 2, newname: str = ""
    ) -> Any:
        groups = (int(nxgroup), int(nygroup), int(nzgroup))
        made = self._xrd.rebin(*groups, name=str(newname) if newname else None)
        if newname:
            return _kept(made)
        self._replace(made)
        return self

    def SetBins(self, *args: Any) -> None:
        """``SetBins(nx, xlow, xup[, ny, ylow, yup[, nz, zlow, zup]])``, any axis a count and
        an array of its edges instead: the axes made anew and every bin emptied, as ROOT's."""
        from ...booking import binning
        from ...reshaping import _rebuilt
        from .histcore import axis_specs

        specs, _rest = axis_specs(args, self.GetDimension())
        binnings = [binning(spec) for spec in specs]
        cells = math.prod(b.nbins + 2 for b in binnings)
        _emptied_profile(self._xrd, max(cells, len(self._xrd._bins)))  # emptied all the same
        made = _rebuilt(self._xrd, binnings, None)
        _emptied_profile(made, cells)
        self._replace(made)

    def ProjectionX(
        self, name: str = "_px", firstybin: int = 0, lastybin: int = -1, option: str = ""
    ) -> Any:
        """``ProjectionX``: y summed over bins ``firstybin`` to ``lastybin`` - by default the
        range set on the y axis, and with none all of it, flow too. A range set on the x axis
        is kept to, and the new axis is those bins alone unless the option has ``o``."""
        called = f"{self.GetName()}{name}" if name == "_px" else str(name)
        summed = {"y": (int(firstybin), int(lastybin))}
        return _kept(self._xrd.projection("x", called, summed, **_projection_words(option)))

    def ProjectionY(
        self, name: str = "_py", firstxbin: int = 0, lastxbin: int = -1, option: str = ""
    ) -> Any:
        called = f"{self.GetName()}{name}" if name == "_py" else str(name)
        summed = {"x": (int(firstxbin), int(lastxbin))}
        return _kept(self._xrd.projection("y", called, summed, **_projection_words(option)))

    def FitSlicesX(
        self,
        f1: Any = None,
        firstybin: int = 0,
        lastybin: int = -1,
        cut: int = 0,
        option: str = "QNR",
        arr: Any = None,
    ) -> None:
        """``TH2::FitSlicesX``: ``f1`` fitted to the x projection of each y bin, the fitted
        parameters booked as ``<name>_<i>`` (see :mod:`.fitslices`)."""
        from .fitslices import fit_slices

        fit_slices(self, True, f1, firstybin, lastybin, cut, option, arr)

    def FitSlicesY(
        self,
        f1: Any = None,
        firstxbin: int = 0,
        lastxbin: int = -1,
        cut: int = 0,
        option: str = "QNR",
        arr: Any = None,
    ) -> None:
        """``TH2::FitSlicesY``: ``f1`` fitted to the y projection of each x bin."""
        from .fitslices import fit_slices

        fit_slices(self, False, f1, firstxbin, lastxbin, cut, option, arr)

    def Project3D(self, option: str = "x") -> Any:
        """``Project3D("xy")``: the axes named kept - in ROOT's order, the first letter along y.

        Anything before the option's last ``_`` goes into the projection's name
        (``"Projection_xy"`` makes ``h3_Projection_xy``), and the rest, less ROOT's
        option words, is the name's end. The projection is of the bins selected, as ROOT
        says: an axis with a range set on it (``SetRange``) is summed over that range, or
        kept over it.
        """
        extra, opt, asked = _projection_option(str(option))
        axes = "".join(letter for letter in opt if letter in "xyz")
        ordered = axes[::-1] if len(axes) == 2 else axes
        called = f"{self.GetName()}{extra}_{opt}"
        made = _kept(self._xrd.projection(ordered, called, None, **asked))
        made.SetTitle(f"{self.GetTitle()} {axes} projection")
        return made

    def Project3DProfile(self, option: str = "xy") -> Any:
        """``Project3DProfile("xy")``: a ``TProfile2D`` of the third axis' mean per bin.

        ROOT's ``TH3::Project3DProfile`` sums, for each bin of the two axes named, the weights
        and their product with the third axis' bin centre, and answers the profile whose bin is
        that mean - the axes kept, their ranges and their bin labels, as a projection's are.
        """
        from ...reshaping import projection_profile

        axes = "".join(letter for letter in str(option).lower() if letter in "xyz")
        return _kept(projection_profile(self._xrd, axes, f"{self.GetName()}_p{axes}"))

    def ProfileX(
        self, name: str = "_pfx", firstybin: int = 1, lastybin: int = -1, option: str = ""
    ) -> Any:
        called = f"{self.GetName()}{name}" if name == "_pfx" else str(name)
        return _kept(self._xrd.profile_x(called, (int(firstybin), int(lastybin))))

    def ProfileY(
        self, name: str = "_pfy", firstxbin: int = 1, lastxbin: int = -1, option: str = ""
    ) -> Any:
        called = f"{self.GetName()}{name}" if name == "_pfy" else str(name)
        return _kept(self._xrd.profile_y(called, (int(firstxbin), int(lastxbin))))

    def GetCumulative(self, forward: bool = True, suffix: str = "_cumulative") -> Any:
        """``GetCumulative``: each bin in the range drawn, the sum of those before it - or after."""
        made = self._xrd.copy(f"{self.GetName()}{suffix}")
        made.reset()
        cut = tuple(slice(axis.GetFirst(), axis.GetLast() + 1) for axis in self._axes())
        _cumulated(made._cells(), self._xrd._bins, self._widths(), cut, forward)
        squares = self._xrd._sumw2()
        if squares is not None:
            _cumulated(made._ensure_sumw2(), squares, self._widths(), cut, forward)
        made._core["fEntries"] = float(np.prod([s.stop - s.start for s in cut]))
        made._core["fTsumw"] = 0.0
        return _kept(made)

    def Smooth(self, ntimes: int = 1, option: str = "") -> None:
        self._xrd.smooth(int(ntimes))

    def GetQuantiles(self, nprobSum: int, q: Any, probSum: Any = None) -> int:
        """``GetQuantiles(n, q, probSum)``: the quantiles at ``probSum``, into ``q``."""
        probabilities = (
            None if probSum is None else np.asarray(probSum, dtype=np.float64)[:nprobSum]
        )
        found = self._xrd.quantiles(probabilities)
        for at, value in enumerate(found[:nprobSum]):
            q[at] = float(value)
        return int(min(len(found), nprobSum))

    # -- comparing -----------------------------------------------------------------------

    @unflushed_call
    def KolmogorovTest(self, h2: Any, option: str = "") -> float:
        return float(self._xrd.kolmogorov_test(unwrap(h2), str(option), rng=current_generator()))

    @unflushed_call
    def AndersonDarlingTest(self, h2: Any, option: Any = "") -> float:
        """``AndersonDarlingTest(h2, option)``: whether both came of one distribution, binned.

        Each bin that has an error counts as its content's worth of observations at its centre.
        The probability is answered, or with ``T`` the statistic, and ``D`` prints the two; a
        reference in the option's place is ROOT's other overload, and is given the statistic.
        """
        from ...numerics import goodness

        histogram = cast("Any", self)
        if histogram.GetDimension() != 1 or h2.GetDimension() != 1:
            where = f"{histogram.ClassName()}::AndersonDarlingTest"
            message("Error", where, "Histograms must be 1-D")
            return -1.0
        statistic = float(goodness.anderson_darling_binned(_observed(histogram), _observed(h2)))
        chance = float(goodness.anderson_darling_two_p(statistic))
        if not isinstance(option, str):
            store(option, statistic)
            return chance
        asked = option.upper()
        if "D" in asked:
            print(f" AndersonDarlingTest Prob     = {chance:g}, AD TestStatistic  = {statistic:g}")
        return statistic if "T" in asked else chance

    def Chisquare(self, func: Any, option: str = "") -> float:
        """``Chisquare(func)``: Neyman's chi-square between the bins and ``func`` at their
        centres, over the in-range bins whose error is positive.

        ROOT's default is Neyman's - the observed error, ``GetBinError`` of the bin, in the
        denominator - which is what ``ROOT::Fit::Chisquare`` computes for a ``TF1``; a bin
        holding nothing has no error to divide by and is left out, so the value is ROOT's
        over the bins that hold something. The other weightings ROOT offers (``P`` Pearson,
        ``L`` the likelihood ratio, ``I`` the integral over a bin) are not computed here.
        """
        if str(option).upper():
            raise UnsupportedFeatureError(
                f"TH1::Chisquare with the option {option!r} is not implemented: only ROOT's "
                "default Neyman chi-square is. Call Chisquare(func) without an option, or "
                "Chi2Test(other, \"UU\") to compare two histograms"
            )
        histogram = cast("Any", self)  # ROOT's own getters, which keep ROOT's answer for a bin
        bins = range(1, histogram.GetNbinsX() + 1)
        contents = np.asarray([histogram.GetBinContent(at) for at in bins], dtype=np.float64)
        errors = np.asarray([histogram.GetBinError(at) for at in bins], dtype=np.float64)
        axis = histogram.GetXaxis()
        centres = np.asarray([axis.GetBinCenter(at) for at in bins], dtype=np.float64)
        expected = np.asarray(
            func.Eval(centres) if hasattr(func, "Eval") else func(centres), dtype=np.float64
        )
        kept = errors > 0.0
        return float(np.sum(((contents[kept] - expected[kept]) / errors[kept]) ** 2))

    @unflushed_call
    def Chi2Test(self, h2: Any, option: str = "UU", res: Any = None) -> float:
        """``Chi2Test``: the p-value - or with ``CHI2`` the chi-square - residuals into ``res``."""
        if res is not None:
            full = self._xrd.chi2_test_full(unwrap(h2), str(option))
            for at, value in enumerate(np.asarray(full.residuals).ravel()):
                res[at] = float(value)
        return float(self._xrd.chi2_test(unwrap(h2), str(option)))

    # -- fitting ------------------------------------------------------------------------------

    def Fit(
        self, f1: Any, option: str = "", goption: str = "", xxmin: float = 0.0, xxmax: float = 0.0
    ) -> Any:
        """``Fit(f, option, goption, xmin, xmax)``: a ``TFitResultPtr``, and ``f`` fitted.

        The histogram is drawn with its fit, unless ``option`` says not to with ``0`` or
        keeps no function to draw, with ``N``, or the histogram has three dimensions.
        """
        from .fits import NO_DATA, fit
        from .hooks import draw_fitted

        result = fit(self, f1, option, goption, (xxmin, xxmax))
        drawn = self.GetDimension() < 3 and not {"N", "0"} & set(str(option).upper())
        if drawn and int(result) != NO_DATA:
            draw_fitted(self, str(goption))
        return result

    def GetFunction(self, name: Any) -> Any:
        """``GetFunction``: a function hung on the histogram - a fit - by name, or ``None``."""
        found = [item for item in self._xrd.functions if getattr(item, "name", None) == str(name)]
        return wrap(found[0]) if found else None

    def GetListOfFunctions(self) -> Any:
        """``GetListOfFunctions``: the fits and whatever else is hung on the histogram."""
        from .collections import FunctionList

        return FunctionList(self._xrd.functions, self.__dict__.setdefault("_extras", []))

    # -- random numbers ------------------------------------------------------------------

    def FillRandom(self, fname: Any, ntimes: int = 5000, rng: Any = None) -> None:
        """``FillRandom``: ``ntimes`` draws from a function - by name or itself - or a histogram."""
        source = unwrap(fname)
        if isinstance(fname, str):
            from .troot import gROOT

            named = gROOT.GetListOfFunctions().FindObject(fname)
            source = unwrap(named) if named is not None else fname
        generator = unwrap(rng) if rng is not None else current_generator()
        self._xrd.fill_random(source, int(ntimes), rng=generator)

    def ComputeIntegral(self, onlyPositive: bool = False) -> float:
        """``ComputeIntegral``: the running sum of the in-range bins, normalised to one.

        ROOT keeps ``nbins + 2`` numbers in ``fIntegral``, ``nbins`` the
        in-range bins taken x fastest: zero, a running sum per bin, and the
        histogram's entry count once more at the end. ``GetIntegral`` hands
        them out, which is what the frequentist upper-limit tutorials read
        back with ``SetContent``, and what ``GetRandom`` draws through.

        With ``onlyPositive`` a bin below zero is ROOT's error and a NaN
        returned; a histogram with nothing in range is ROOT's error and 0.
        ROOT recomputes only when the entry count moved, which is why
        ``GetIntegral()`` on an empty histogram prints its error once.
        """
        values = np.asarray(self._xrd.values(), dtype=np.float64).ravel(order="F")
        running = np.concatenate([[0.0], np.cumsum(values)])
        total = float(running[-1])
        self._entries = float(self.GetEntries())  # type: ignore[attr-defined]
        if onlyPositive and bool((values < 0.0).any()):
            message("Error", "TH1::ComputeIntegral", "Bin content is negative - return a NaN value")
            self._integral = np.concatenate([running, [float("nan")]])
            return float("nan")
        if total == 0.0:
            message("Error", "TH1::ComputeIntegral",
                    "Integral = 0, no hits in histogram bins (excluding over/underflow).")
            self._integral = np.concatenate([running, [self._entries]])
            return 0.0
        self._integral = np.concatenate([running / total, [self._entries]])
        return 1.0

    def GetIntegral(self) -> np.ndarray[Any, Any]:
        """``GetIntegral``: ``fIntegral`` - the running sums, then the entry count."""
        self._cached_integral()
        return self._integral

    def _cached_integral(self) -> float:
        """What :meth:`ComputeIntegral` returns, as ROOT asks for it: made again only when
        the histogram's entry count moved since last time."""
        cached = getattr(self, "_integral", None)
        if cached is None or not (cached[-1] == float(self.GetEntries())):  # type: ignore[attr-defined]
            return self.ComputeIntegral()
        return float(cached[-2])

    def _integral_for_drawing(self) -> float:
        """The integral a draw is made from: ROOT's cached one, or a fresh check for bins
        below zero - which is why a draw from an empty histogram says so once."""
        return float(self._integral[-2]) if self._cache_is_current() else self.ComputeIntegral(True)

    def _cache_is_current(self) -> bool:
        cached = getattr(self, "_integral", None)
        return cached is not None and cached[-1] == float(self.GetEntries())  # type: ignore[attr-defined]

    def GetRandom(self, rng: Any = None) -> float:
        """``GetRandom``: a number drawn from the histogram, as ROOT draws it from its bins."""
        integral = self._integral_for_drawing()
        if integral == 0:
            return 0.0
        if math.isnan(integral):
            return float("nan")  # ROOT's GetRandom hands out a NaN for negative bins
        generator = unwrap(rng) if rng is not None else current_generator()
        r1 = float(generator.rndm())
        return self._position(0, r1)

    def _position(self, at: int, r1: float) -> float:
        """Where in its bin a draw of ``r1`` lands, by the running sum, along axis ``at``."""
        integral = self._integral
        nbins = len(integral) - 2  # fIntegral is the running sums, then the entry count
        ibin = int(np.searchsorted(integral[:nbins], r1, side="right")) - 1
        axis = self.GetXaxis()  # type: ignore[attr-defined]
        step = _within(r1, integral[ibin], integral[ibin + 1])
        return float(axis.GetBinLowEdge(ibin + 1) + axis.GetBinWidth(ibin + 1) * step)

    def GetRandom2(self, x: Any = None, y: Any = None, rng: Any = None) -> tuple[float, float]:
        """``GetRandom2(x, y)``: a point drawn from a two-dimensional histogram."""
        integral = self._integral_for_drawing()
        if integral == 0:
            store(x, 0.0)
            store(y, 0.0)
            return 0.0, 0.0
        if math.isnan(integral):
            store(x, float("nan"))
            store(y, float("nan"))
            return float("nan"), float("nan")
        generator = unwrap(rng) if rng is not None else current_generator()
        r1 = float(generator.rndm())
        integral, nx = self._integral, self._xrd.axes[0].nbins
        ibin = int(np.searchsorted(integral[: len(integral) - 2], r1, side="right")) - 1
        biny, binx = divmod(ibin, nx)
        xaxis, yaxis = self.GetXaxis(), self.GetYaxis()  # type: ignore[attr-defined]
        px = float(xaxis.GetBinLowEdge(binx + 1))
        px += xaxis.GetBinWidth(binx + 1) * _within(r1, integral[ibin], integral[ibin + 1])
        py = float(yaxis.GetBinLowEdge(biny + 1)) + yaxis.GetBinWidth(biny + 1) * float(
            generator.rndm()
        )
        store(x, px)
        store(y, py)
        return px, py


# ``TH1Merger``'s power-of-two branch: histograms autobinned that way added into one.
#
# Histograms booked with ``SetBit(TH1::kAutoBinPTwo)`` and filled with different entries
# end up with different ranges - each took the range of its own buffer - but their ends
# are powers of two apart and their bins a power of two, so a bin of one is a whole
# number of bins of another and the two can be added. ``TH1Merger`` builds one axis out
# of all of them, ``AutoP2BuildAxes`` - the ends the two ranges have in common, the width
# the larger bin's, both ends then rounded to a whole number of bins - and every
# histogram's cells are added into it at the bin of their *centres*, as ROOT does it, so
# a bin wider than one of the axis lands in exactly one of its bins.
#
# ``TH1Merger::AutoP2Merge`` takes the first histogram's running sums twice: it takes
# them into the merged sums, then adds a clone of that histogram to the list it walks
# and takes them again. A merged histogram's ``GetMean`` is ROOT's answer only if that
# is repeated here, which is what ``_totals`` does.

#: How far a ratio is from a whole number and still counts as one - ROOT's comparison
#: against ``std::numeric_limits<Double_t>::epsilon``.
_EPSILON = float(np.finfo(np.float64).eps)


class _Axes:
    """One histogram's axis as the merger reads it: its bins, its ends, and whether
    nothing fell off either end of it - which is what lets a range be stretched."""

    __slots__ = ("free", "high", "low", "nbins")

    def __init__(self, histogram: Any) -> None:
        axis = histogram.axes[0]
        cells = histogram._bins
        self.nbins = int(axis.nbins)
        self.low, self.high = float(axis.low), float(axis.high)
        #: ROOT asks whether *nothing at all* is in the flow bins, with ``> 0``: a negative
        #: content there leaves the range free to stretch, as ROOT's ``canextend`` does.
        self.free = not (cells[0] > 0 or cells[-1] > 0)

    @property
    def width(self) -> float:
        """How wide one of its bins is."""
        return (self.high - self.low) / self.nbins


def _merged(histogram: Any, others: list[Any]) -> Any | None:
    """The xrdroot histogram the power-of-two histograms merge into, ``histogram`` first.

    ``histogram`` is the one ``Merge`` was called on and ``others`` the list it was
    given, as ROOT's merger walks them. ``None`` is ROOT's answer of ``kFALSE`` for a
    merge of empty histograms, whose axes say nothing about the one to make.
    """
    if histogram.DIM != 1:
        raise ValueError(
            f"{histogram.GetName()!r} is autobinned by powers of two and has {histogram.DIM} "
            f"axes, and only one-dimensional histograms of that binning are merged here - "
            f"merge them a projection at a time instead"
        )
    hists = [histogram, *others]
    for one in hists:  # ROOT empties a buffer of entries into its bins before merging
        _ = one._xrd
    seed = _seed(hists)
    if seed is None:
        return None
    count, low, high = _union([_Axes(one._xrd) for one in hists], seed)
    made = rebooked(copied(histogram._xrd), count, low, high)
    _added(made, [one._xrd for one in hists])
    put_statistics(made, _totals(hists))
    made._core["fEntries"] = float(sum(one._xrd.entries for one in hists))
    return made


def _seed(hists: list[Any]) -> int | None:
    """Which histogram's axis the union starts from: ROOT's first one that is not empty."""
    found = [at for at, one in enumerate(hists) if not one.IsEmpty()]
    return found[0] if found else None


def _union(axes: list[_Axes], seed: int) -> tuple[int, float, float]:
    """``AutoP2BuildAxes`` over every histogram's axis: the merged bins and ends.

    ROOT starts from the first histogram that is not empty, and each axis widens the
    one before it - in the order ``Merge`` was given them - so the order decides the
    result.
    """
    first = axes[seed]
    count, low, high, free = first.nbins, first.low, first.high, first.free
    for axis in axes:
        if axis is not first:
            count, low, high, free = _widened(count, low, high, free, axis)
    return count, low, high


def _widened(count: int, low: float, high: float, free: bool,
             axis: _Axes) -> tuple[int, float, float, bool]:  # fmt: skip
    """``AutoP2BuildAxes`` for one more axis: the two ranges in the wider of their bins.

    Two power-of-two axes merge only when their bin edges are on one grid - the wider
    bin's - which is what lets ``TH1Merger`` add a bin of one into exactly one bin of
    the other. ROOT asks it of ``TH1::RecomputeAxisLimits`` first, and refuses the
    histograms whose edges are a fraction of a bin apart.
    """
    theirs = (high - low) / count
    width = max(theirs, axis.width)
    if not min(theirs, axis.width) > 0:
        raise ValueError(
            f"a power-of-two axis of {count} bins from {low:g} to {high:g} or one of "
            f"{axis.nbins} from {axis.low:g} to {axis.high:g} has bins of no width, so the "
            f"histograms cannot be merged"
        )
    _whole(width / min(theirs, axis.width), "bin widths are not in integer ratio")
    _whole((low - axis.low) / width, "the bin edges of the two axes do not meet")
    low, high, free = _crossed(low, high, free, axis)
    # Both ends being on the wider bin's grid, the range between them is a whole number
    # of those bins: this is ROOT's ``Int_t`` of the count, which cannot cut a bin off.
    return int((high - low) / width), low, high, free


def _whole(ratio: float, complaint: str) -> None:
    """Refuse a ratio that is not a whole number, as ROOT's ``modf`` test refuses it."""
    if abs(math.modf(ratio)[0]) > _EPSILON:
        raise ValueError(f"the histograms cannot be merged: {complaint}")


def _crossed(low: float, high: float, free: bool, axis: _Axes) -> tuple[float, float, bool]:
    """The range the two axes' taken together: what both cover, or - not meeting - both.

    A range may stretch to take in one that does not meet it only while nothing fell
    beyond either end; ROOT's third answer is whether that is still true.
    """
    if high < axis.low or axis.high < low:
        if not (free and axis.free):
            raise ValueError(
                f"a power-of-two axis from {low:g} to {high:g} and one from {axis.low:g} to "
                f"{axis.high:g} do not meet, and entries fell beyond the ends of one of them, "
                f"so the histograms cannot be merged"
            )
        return min(low, axis.low), max(high, axis.high), True
    return max(low, axis.low), min(high, axis.high), free or axis.free


def _added(made: Any, hists: list[Any]) -> None:
    """Every histogram's cells added into ``made``, each at the bin of its centre."""
    squares = made._sumw2()
    for histogram in hists:
        cells = histogram._bins.astype(np.float64)
        targets = made.axes[0].find_bin(histogram.axes[0].root_centers())
        np.add.at(made._cells(), targets, cells)
        spread = histogram._sumw2()
        if squares is not None:
            np.add.at(squares, targets, np.abs(cells) if spread is None else spread)


def _totals(hists: list[Any]) -> list[float]:
    """The merged running sums, as ``AutoP2Merge`` makes them: the first histogram's twice.

    ROOT takes the first histogram's sums, then adds a clone of it to the list it walks
    and takes them again, so a merged power-of-two histogram's mean and spread are
    ROOT's only when that is repeated - the bins themselves are counted once.
    """
    totals = statistics(hists[0]._xrd)
    for one in [*(one._xrd for one in hists[1:]), hists[0]._xrd]:
        if one.entries:
            totals = [a + b for a, b in zip(totals, statistics(one), strict=False)]
    return totals
