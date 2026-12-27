"""``TProfile``, ``TProfile2D``, ``TProfile3D``: the mean of a value in each bin.

A profile is a histogram whose bin content is a mean, so ``GetBinContent``
is ``sum(w*y) / sum(w)`` and ``GetBinError`` the error of that mean - or,
after ``SetErrorOption("s")``, the spread - as :class:`xrdroot.Profile`
computes them. The constructors are ROOT's: the axes, then optionally the
range of values averaged, then the error option.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import partial
from typing import Any

import numpy as np

from ...booking import ERROR_OPTIONS
from ...cppstd.contraction import fmuladd
from ...errors import UnsupportedFeatureError
from ...filling import flow_counted, one_bin, one_values
from ...profile import ERROR_MODES, Profile
from .histcore import axis_specs
from .histops import _histogram
from .hists import TH1, TH2, TH3, _appearance, _cpp_text, _number, _save_name, _written
from .objects import TObject
from .wrapping import adopt, register, unwrap, wrap

__all__ = ["TProfile", "TProfile2D", "TProfile3D"]

#: What ``TProfile::Add`` says of a function, which only a histogram adds.
NO_FUNCTION = "Function not implemented for TProfile"


def _value_range(rest: tuple[Any, ...]) -> tuple[Any, str]:
    """The value range and error option after the axes: ``(ylow, yup[, opt])`` or ``(opt)``."""
    numbers = [value for value in rest if not isinstance(value, str)]
    option = next((value for value in rest if isinstance(value, str)), "")
    found = (float(numbers[0]), float(numbers[1])) if len(numbers) >= 2 else None
    return found, option


def _fill_target(profile: Any) -> tuple[Any, ...]:
    """What a loop of fills adds to, read out of the profile's members once.

    A profile filled an entry at a time - ROOT's own way, and every tutorial's - is
    filled a million times over, and finding each of these in the members for every
    entry costs about twice what the entry's arithmetic does. The layout is ``axes,
    widths, nbins, members, core, home, key, cells, squares, weights, the squared
    weights as the members keep them, the squared weights as a fill uses them, the
    moments, the value range's two member names, and the identities
    :func:`_still_ours` compares``. Nothing here is a copy: every array is the member
    itself, so a fill through the target is a fill of the profile.
    """
    letter = profile._value_letter()
    homes = profile._moment_homes()
    named = (f"fTsumw{letter}", f"fTsumw{letter}2")
    terms = profile._moment_terms() + tuple((homes[name], name) for name in named)
    kept = profile.members.get("fBinSumw2")
    return (profile.axes, profile._widths, tuple(axis.nbins for axis in profile.axes),
            profile.members, profile._core, profile._home, profile._key,
            profile._cells(), profile._value_squares(), profile._bin_weights(), kept,
            profile._bin_sumw2(), terms, f"f{letter.upper()}min", f"f{letter.upper()}max",
            (id(profile.axes), id(profile._home.get(profile._key)),
             id(profile._core.get("fSumw2")), id(profile.members.get("fBinEntries")),
             id(kept)))  # fmt: skip


def _still_ours(target: tuple[Any, ...], profile: Any) -> bool:
    """Does the profile still keep the very arrays and moments this target was read from?

    A fill written into an array the profile has let go of is a fill lost, so a profile
    that replaced one - reading replaced the bins of a file written in another byte
    order, and ``Sumw2`` and the first weight that is not one start or stop keeping the
    squared weights - is met by a target made afresh. The identities are in one tuple,
    compared in one go, which costs a fraction of the fill it guards.
    """
    home, key = target[5], target[6]
    members, core = target[3], target[4]
    now = (id(profile.axes), id(home.get(key)), id(core.get("fSumw2")),
           id(members.get("fBinEntries")), id(members.get("fBinSumw2")))  # fmt: skip
    return bool(now == target[15])


def _fast_fill(profile: Any, target: tuple[Any, ...], coordinates: Sequence[float],
               value: float, weight: float) -> int:  # fmt: skip
    """``TProfile::Fill`` of one entry, added where :func:`~.filling.fill_profile_one` adds it.

    The same sums in the same order - the bin's value, its square, its squared weights,
    its weights, then the moments, only what fell inside every axis unless all is counted -
    so a profile filled through here holds the doubles one filled through the engine holds.
    """
    found, cell = _fast_place(target, coordinates)
    members, core, nbins = target[3], target[4], target[2]
    cells, squares, weights, sq2, terms = target[7], target[8], target[9], target[11], target[12]
    low, high = float(members.get(target[13], 0.0)), float(members.get(target[14], 0.0))
    if not (low == high or low <= value <= high):
        return cell  # outside the range of values averaged: counted nowhere, as ROOT does
    counts = weight * value
    core["fEntries"] = float(core["fEntries"]) + 1
    cells[cell] += cells.dtype.type(counts)  # a float bin adds in its own precision
    squares[cell] = fmuladd(counts, value, float(squares[cell]))  # ``+= u*y*y``, fused
    _fast_squares(profile, sq2, cell, weight)
    weights[cell] += weight
    if all(1 <= found[at] <= nbins[at] for at in range(len(nbins))) or flow_counted(profile):
        _fast_moments(terms, weight, coordinates, value)
    return cell


def _fast_place(target: tuple[Any, ...], coordinates: Sequence[float]) -> tuple[list[int], int]:
    """Which bin of each axis the entry falls in, and ROOT's global bin number of them."""
    axes, widths = target[0], target[1]
    found = [one_bin(axis, x) for axis, x in zip(axes, coordinates, strict=False)]
    cell = found[-1]
    for at in range(len(found) - 2, -1, -1):
        cell = cell * widths[at] + found[at]
    return found, cell


def _fast_squares(profile: Any, sq2: Any, cell: int, weight: float) -> None:
    """The sum of squared weights one bin takes, which a weight other than one starts."""
    if sq2 is None and weight != 1.0:
        sq2 = profile._ensure_sumw2()  # the first weight that is not one starts them
    if sq2 is not None:
        sq2[cell] = fmuladd(weight, weight, float(sq2[cell]))


def _fast_moments(terms: Sequence[tuple[dict[str, Any], str]], weight: float,
                  coordinates: Sequence[float], value: float) -> None:  # fmt: skip
    """:func:`~.filling.one_terms` added to the moments each belongs to, in its order.

    ``w*x`` is formed before it meets the second ``x``, as ``one_terms`` forms it, and
    each product is added as ROOT's compiled ``+=`` adds it - fused where the machine
    fuses - so each sum takes the double ROOT's own loop takes.
    """
    values = [*one_values(weight, coordinates), (weight, value), (weight * value, value)]
    for (home, name), (head, last) in zip(terms, values, strict=True):
        home[name] = home[name] + head if last is None else fmuladd(head, last, home[name])


def _not_added(h1: Any, h2: Any) -> str:
    """What ``TProfile::Add`` says of operands it will not add, or nothing for profiles."""
    from ...profile import Profile

    given = [h1] if h2 is None else [h1, h2]
    if all(isinstance(unwrap(one), Profile) for one in given):
        return ""
    plain = h2 is not None or _histogram(h1)
    return "Attempt to add a non-profile object" if plain else NO_FUNCTION


def _cells(array: Any) -> np.ndarray[Any, Any]:
    """A per-cell array as ROOT numbers the cells: one axis after another, first axis fastest,
    the under- and overflow bins with them."""
    return np.asarray(array, dtype=np.float64).ravel(order="F")


def _per_bin(top: Any, bottom: Any) -> np.ndarray[Any, Any]:
    """``top/bottom`` cell by cell, and zero in a cell whose divisor is zero - an empty bin,
    whose error ROOT gives as zero rather than as a warning."""
    divisor = np.asarray(bottom, dtype=np.float64)
    return np.divide(np.broadcast_to(top, divisor.shape), divisor,
                     out=np.zeros_like(divisor), where=divisor != 0)  # fmt: skip


def _weighted_test_histogram(wrapped: Any) -> Any:
    """A plain weighted histogram of a profile's means and squared errors for ``Chi2Test``.

    ROOT's ``TProfile::Chi2Test`` hands its bins to ``TH1::Chi2Test``, which reads
    a profile's mean through ``GetBinContent`` and ``GetBinErrorSqUnchecked`` as
    the square of ``GetBinError``. The standalone engine's chi-square test
    compares counts and refuses a profile, so the same numbers are passed on as
    a weighted histogram: the means as contents and their squared errors as
    variances, flow bins included.
    """
    from ...hist import Histogram

    profile = wrapped._xrd
    values = profile.values(flow=True)
    errors = wrapped._errors().reshape(values.shape, order="F")
    return Histogram.new(
        profile.name,
        [axis.edges() for axis in profile.axes],
        values,
        variances=errors * errors,
    )


class _Profiled:
    """What the three profiles share over their histogram's methods."""

    _xrd: Any
    DIM: int
    Error: Any
    ResetStats: Any

    #: ``TProfile::fgApproximate``, and one of these per profile class - see
    #: :meth:`Approximate`, which sets the one of the class it was called on.
    fgApproximate: bool = False

    def SavePrimitive(self, out: list[str], option: str = "") -> None:
        """``SavePrimitive``: a two- or three-dimensional profile's own text is ROOT's
        ``TProfile2D::SavePrimitive`` and ``TProfile3D::SavePrimitive``, which write the bin
        entries of two and three axes; that is not written here yet, so it is refused by name."""
        raise UnsupportedFeatureError(
            f"A {self.ClassName()} is not yet written as the C macro a '.C' name asks for: "
            "ROOT's TProfile2D::SavePrimitive and TProfile3D::SavePrimitive write the bin "
            "entries of two and three axes, which this kit does not write yet. Save the "
            "profile as a picture (.png, .pdf, .ps, .svg) instead."
        )

    def _booked(self, args: tuple[Any, ...]) -> Any:
        """The profile ROOT's constructor arguments describe, drawn in ``gStyle``'s attributes.

        A ``TProfile`` is a ``TH1`` and is built by ``TH1::Build`` as one is, so its
        line colour is ``gStyle``'s ``HistLineColor`` - 602 - and not the ``1`` a
        ``TAttLine`` starts with. That colour is in the bytes a file keeps.
        """
        from ...profile import Profile
        from .histcore import _in_style

        if not args:
            return _in_style(Profile.book("", *[(1, 0.0, 1.0)] * self.DIM))
        specs, rest = axis_specs(args[2:], self.DIM)
        values, option = _value_range(rest)
        made = Profile.book(str(args[0]), *specs, title=str(args[1]),
                            error_option=option.lower(), value_range=values)  # fmt: skip
        return _in_style(made)

    def ClassName(self) -> str:
        return str(self._xrd.classname)

    def Add(self, h1: Any, *rest: Any) -> bool:
        """``TProfile::Add(p1, c1)`` and ``Add(p1, p2, c1, c2)``: profiles only, as ROOT's.

        A function, or anything that is not a profile, is ROOT's error and ``kFALSE``.
        The two-profile form makes its running sums again from the bins when either
        coefficient is below zero, which ``TProfile::Add`` does after the sums are added.
        """
        pair = bool(rest) and _histogram(rest[0])
        refused = _not_added(h1, rest[0] if pair else None)
        if refused:
            self.Error("Add", refused)
            return False
        done = bool(TH1.Add(self, h1, *rest))  # type: ignore[arg-type]  # a profile is a TH1
        if pair and min(float(c) for c in (*rest[1:3], 1.0)) < 0:
            self.ResetStats()
        return done

    def Fill(self, *args: Any) -> int:
        """``Fill(x[, y[, z]], value[, w])``: a value averaged in the bin of the coordinates."""
        count = self.DIM + 1
        given = [float(value) for value in args[:count]]
        weight = float(args[count]) if len(args) > count else 1.0
        target = self.__dict__.get("_fill_target")
        if target is None or not _still_ours(target, self._xrd):
            target = self.__dict__["_fill_target"] = _fill_target(self._xrd)
        return _fast_fill(self._xrd, target, given[:-1], given[-1], weight)

    def FillN(self, ntimes: int, x: Any, y: Any, w: Any = None, stride: int = 1) -> None:
        count = int(ntimes)
        weights = None if w is None else np.asarray(w, dtype=np.float64)[:count]
        xs = np.asarray(x, dtype=np.float64)[:count]
        self._xrd.fill(xs, np.asarray(y, dtype=np.float64)[:count], weight=weights)

    def _contents(self) -> np.ndarray[Any, Any]:
        return np.asarray(self._xrd.values(flow=True)).ravel(order="F")

    def _one_content(self, bin: int) -> float:
        """A profile's bin is a mean, which is an array of its own: one bin's content comes
        out of it as it always did."""
        cells = self._contents()
        return float(cells[bin]) if 0 <= bin < len(cells) else 0.0

    def _one_error(self, bin: int) -> float:
        """A profile's error is its spread, which is an array of its own: one bin's comes
        out of it as it always did."""
        errors = self._errors()
        return float(errors[bin]) if 0 <= bin < len(errors) else 0.0

    def _errors(self) -> np.ndarray[Any, Any]:
        """The error of every bin, approximating it where :meth:`Approximate` asked for that.

        A bin whose values are all the same has no spread of its own to give an error from, so
        a fit drops it. ROOT's answer, and the reason this flag exists, is to take the spread
        of the whole profile instead - twice over, as ``TProfileHelper::GetBinError`` writes it.
        """
        plain = np.asarray(self._xrd.errors(flow=True)).ravel(order="F")
        return self._approximated(plain) if self.fgApproximate else plain

    def _approximated(self, plain: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        """``plain`` with ROOT's approximation put in the bins it applies to.

        Only where the bin holds something, only for the mean's error and the spread - the two
        modes whose error comes from the spread at all - and only where the bin's own spread is
        no use: ``test`` below a ten-thousandth of the bin's own sums, or none at all.
        """
        if str(self._xrd.error_mode) in ("g", "i"):
            return plain
        entries = _cells(self._xrd.bin_entries(flow=True))
        sums = _cells(self._xrd.sums(flow=True))
        squares = np.asarray(self._xrd._value_squares()).ravel()
        counts = _cells(self._xrd.counts(flow=True))
        spread2 = np.abs(_per_bin(squares, entries) - _per_bin(sums, entries) ** 2)
        small = (squares != 0) & (counts < 5)
        test = np.where(small, _per_bin(spread2 * entries, squares), 1.0)
        replace = ((test < 1e-4) | (spread2 <= 0)) & (entries != 0)
        if not np.any(replace):
            return plain
        whole = np.full_like(plain, self._whole_spread())
        if str(self._xrd.error_mode) == "s":
            return np.where(replace, whole, plain)
        return np.where(replace, _per_bin(whole, np.sqrt(np.maximum(counts, 0.0))), plain)

    def _whole_spread(self) -> float:
        """Twice the spread of every value in the profile, which is what ROOT substitutes.

        The factor of two is ROOT's own, kept here as it stands: its comment asks why.
        """
        entries = float(np.sum(_cells(self._xrd.bin_entries(flow=True))))
        sums = float(np.sum(_cells(self._xrd.sums(flow=True))))
        squares = float(np.sum(np.asarray(self._xrd._value_squares()).ravel()))
        return 2.0 * float(np.sqrt(abs(squares / entries - (sums / entries) ** 2)))

    @classmethod
    def Approximate(cls, approx: bool = True) -> None:
        """``TProfile::Approximate``: whether ``GetBinError`` fills in a bin with no spread.

        ROOT keeps one flag per profile class, so this sets the caller's class and leaves the
        other two alone; each starts off, as ROOT's do.
        """
        cls.fgApproximate = bool(approx)

    def GetBinEntries(self, bin: int) -> float:
        return float(np.asarray(self._xrd.members["fBinEntries"])[int(bin)])

    def GetBinEffectiveEntries(self, bin: int) -> float:
        return float(np.asarray(self._xrd.counts(flow=True)).ravel(order="F")[int(bin)])

    def GetSumOfWeights(self) -> float:
        """``GetSumOfWeights``: of a profile, the sum of its bins' means, as ROOT adds them up."""
        return float(np.sum(self._xrd.values()))

    def SetErrorOption(self, option: str = "") -> None:
        """``SetErrorOption``: ``""`` the mean's error, ``"s"`` the spread, ``"i"``, ``"g"``."""
        chosen = str(option).lower()
        self._xrd.members["fErrorMode"] = ERROR_OPTIONS[chosen]
        self._xrd.error_mode = ERROR_MODES[ERROR_OPTIONS[chosen]]

    def GetErrorOption(self) -> str:
        return str(self._xrd.error_mode)

    def Chi2Test(self, h2: Any, option: str = "WW", res: Any = None) -> float:
        """``TProfile::Chi2Test``: means weighed by the error on each mean.

        Another profile of the same kind is tested as two weighted histograms
        with the option forced to ``WW``; either profile in any other error
        mode is ROOT's error and zero. A plain histogram is allowed when the
        option contains ``WW``, as ROOT allows it, and with fewer options ROOT
        refuses with its own error.
        """
        other = unwrap(h2)
        opt = str(option).upper()
        if isinstance(other, Profile) and other.classname == self._xrd.classname:
            if self._xrd.error_mode != "" or other.error_mode != "":
                self.Error("Chi2Test", "Chi2 tests need TProfiles in 'error of mean' mode.")
                return 0.0
            opt = (opt + "WW").replace("UU", "WW").replace("UW", "WW")
        elif "WW" not in opt:
            self.Error(
                "Chi2Test",
                "TProfiles need to be tested with the 'W' option. Either use option 'WW' "
                "or use histogram.Chi2Test(<profile>, 'UW')",
            )
            return 0.0
        first = _weighted_test_histogram(self)
        second = _weighted_test_histogram(wrap(other)) if isinstance(other, Profile) else other
        if res is not None:
            full = first.chi2_test_full(second, opt)
            for at, value in enumerate(np.asarray(full.residuals).ravel()):
                res[at] = float(value)
        return float(first.chi2_test(second, opt))

    def ProjectionX(self, name: str = "_px", option: str = "e") -> Any:
        """``ProjectionX``: a ``TH1D`` of the means - with ``"b"``, the entries - as ROOT's."""
        from ...hist import Histogram

        axis = self._xrd.axes[0]
        called = f"{self.GetName()}{name}" if name == "_px" else str(name)  # type: ignore[attr-defined]
        chosen = str(option).lower()
        values = self._xrd.bin_entries() if "b" in chosen else self._xrd.values()
        errors = None if "b" in chosen else self._xrd.errors()
        made = Histogram.new(called, axis.edges(), values, title=self.GetTitle(), errors=errors)  # type: ignore[attr-defined]
        made.members["TH1"]["fEntries"] = float(self.GetEntries())  # type: ignore[attr-defined]
        return wrap(made)

    def ProjectionXY(self, name: Any = "_pxy", option: Any = "") -> Any:
        """``ProjectionXY``: a ``TH2D`` whose bin is the profile's mean there.

        ROOT copies both axes whole - their binning, their ranges and their bin labels - and
        puts the profile's own content, or with ``"b"`` its entries, in the same bin.
        """
        from ...hist import Histogram

        called = f"{self.GetName()}{name}" if str(name) == "_pxy" else str(name)  # type: ignore[attr-defined]
        chosen = str(option).lower()
        axes = [axis.edges() for axis in self._xrd.axes]
        values = self._xrd.bin_entries() if "b" in chosen else self._xrd.values()
        errors = None if "b" in chosen else self._xrd.errors()
        made = Histogram.new(called, axes, values, title=self.GetTitle(), errors=errors)  # type: ignore[attr-defined]
        core = made.members["TH2"]["TH1"]
        for letter, axis in zip("XY", self._xrd.axes, strict=False):
            if axis.labels:
                core[f"f{letter}axis"]["_labels"] = {str(b): v for b, v in axis.labels.items()}
        core["fEntries"] = float(self.GetEntries())  # type: ignore[attr-defined]
        return wrap(made)

    def GetYmin(self) -> float:
        return float(self._xrd.members.get("fYmin", 0.0))

    def GetYmax(self) -> float:
        return float(self._xrd.members.get("fYmax", 0.0))


class TProfile(_Profiled, TH1):  # type: ignore[misc]  # ProjectionX takes a profile's arguments
    """``TProfile``: the mean of y in bins of x."""

    CLASS_TITLE = "Profile histogram class"
    DIM = 1
    KIND = "D"

    def SavePrimitive(self, out: list[str], option: str = "") -> None:
        """``TProfile::SavePrimitive``: the statements a macro needs to remake this profile.

        ROOT's own order: a blank line, the constructor - which takes the error option the
        profile computes its errors with, after the binning - then a ``SetBinEntries`` per cell
        before its ``SetBinContent``, since a mean is nothing without the count behind it, then
        the errors, the look and a ``Draw``.
        """
        name = _save_name(self, str(option), testfdir=True)
        out.append("   ")
        axis = self.GetXaxis()
        args = [
            f'"{_cpp_text(self.GetName())}"', f'"{_cpp_text(self.GetTitle())}"',
            str(axis.GetNbins()), _number(axis.GetXmin()), _number(axis.GetXmax()),
            f'"{_cpp_text(self.GetErrorOption())}"',
        ]  # fmt: skip
        TObject.SavePrimitiveConstructor(out, self.ClassName(), name, ", ".join(args))
        cells = range(self.GetNcells())
        _written(out, name, "SetBinEntries", [self.GetBinEntries(at) for at in cells])
        _written(out, name, "SetBinContent", [self.GetBinContent(at) for at in cells])
        #: ROOT asks whether squared weights are kept before writing them; a profile keeps them
        #: from the first fill and from its constructor, so there is nothing to ask here.
        _written(out, name, "SetBinError", [self.GetBinError(at) for at in cells])
        _appearance(self, out, name)
        TObject.SavePrimitiveDraw(out, name, str(option))


class TProfile2D(_Profiled, TH2):  # type: ignore[misc]  # ProjectionX takes a profile's arguments
    """``TProfile2D``: the mean of z in bins of x and y."""

    CLASS_TITLE = "Profile2D histogram class"
    DIM = 2
    KIND = "D"

    def GetNumberOfBins(self) -> float:
        """``GetNumberOfBins``: how many cells ``fBinEntries`` holds, the ends with them.

        A ``TProfile2D`` answers this one as ``fBinEntries.GetSize()`` - a ``Double_t``,
        ``(nx + 2) * (ny + 2)`` - and not as the ``GetNbinsX`` a ``TH2`` answers, so a
        loop over the bins it counts runs over the flow bins as well.
        """
        return float(np.asarray(self._xrd.members["fBinEntries"]).size)

    def GetZmin(self) -> float:
        """``GetZmin``: the least z that is averaged - with ``GetZmax`` the range the
        constructor was given, two equal numbers when it was given none."""
        return float(self._xrd.members.get("fZmin", 0.0))

    def GetZmax(self) -> float:
        return float(self._xrd.members.get("fZmax", 0.0))


class TProfile3D(_Profiled, TH3):  # type: ignore[misc]  # ProjectionX takes a profile's arguments
    """``TProfile3D``: the mean of t in bins of x, y and z."""

    CLASS_TITLE = "Profile3D histogram class"
    DIM = 3
    KIND = "D"

    def GetTmin(self) -> float:
        """``GetTmin``: the least t that is averaged, as ``GetZmin`` is a ``TProfile2D``'s."""
        return float(self._xrd.members.get("fTmin", 0.0))

    def GetTmax(self) -> float:
        return float(self._xrd.members.get("fTmax", 0.0))


for _cls in (TProfile, TProfile2D, TProfile3D):
    register(_cls.__name__, factory=partial(adopt, _cls))
