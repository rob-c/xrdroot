"""``TEfficiency``: what passed out of what was tried, bin by bin, with ROOT's intervals.

Beneath is :class:`xrdroot.Efficiency` and its two histograms; the
intervals are its, which are ROOT's formulas - Clopper-Pearson by default,
``SetStatisticOption`` for another - and bins are ROOT's global bins.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...efficiency import (
    BIN_PRIOR,
    METHODS,
    POSTERIOR_MODE,
    SHORTEST_INTERVAL,
    USE_WEIGHTS,
    Efficiency,
    agresti_coull,
    beta_central_interval,
    clopper_pearson,
    feldman_cousins,
    normal_interval,
    shortest_interval,
    wilson_interval,
)
from .divide import mid_p
from .histcore import axis_specs
from .messages import message
from .objects import TAttFill, TAttLine, TAttMarker, TNamed, renamed
from .wrapping import adopt, register, remember, unwrap, wrap

__all__ = ["TEfficiency"]

#: ``EStatOption``, and the method each is in xrdroot's words.
OPTIONS = {"kFCP": 0, "kFNormal": 1, "kFWilson": 2, "kFAC": 3, "kFFC": 4, "kBJeffrey": 5,
           "kBUniform": 6, "kBBayesian": 7, "kMidP": 8}  # fmt: skip


def _pair_ends(level: float, a: float, b: float) -> tuple[float, float]:
    """One bin's shortest interval, or the whole unit interval where a shape is not positive.

    A prior with a shape of zero or less describes no Beta law to minimise over, so the bin's
    interval is not narrowed at all rather than being answered with a minimiser's wanderings.
    """
    if a <= 0 or b <= 0:
        return 0.0, 1.0
    return shortest_interval(level, a, b)


class TEfficiency(TNamed, TAttLine, TAttFill, TAttMarker):
    """``TEfficiency``: an efficiency and its uncertainty in each bin."""

    CLASS_TITLE = "calculating efficiencies"
    kFCP, kFNormal, kFWilson, kFAC, kFFC, kBJeffrey, kBUniform, kBBayesian, kMidP = range(9)

    def __init__(self, *args: Any) -> None:
        TNamed.__init__(self)
        if args and hasattr(args[0], "_xrd"):
            self._xrd = Efficiency.from_histograms(unwrap(args[0]), unwrap(args[1]))
        elif len(args) > 2:
            dimensions = sum(1 for _ in _counted(args[2:]))
            specs, _rest = axis_specs(args[2:], dimensions)
            self._xrd = Efficiency.book(str(args[0]), *specs, title=str(args[1]))
        else:
            self._xrd = Efficiency.book("eff", (1, 0.0, 1.0))
        remember(self._xrd, self)

    def _adopted(self, xrd: Any) -> None:
        TNamed.__init__(self)
        self._xrd = xrd

    def _attribute_holder(self) -> dict[str, Any]:
        members: dict[str, Any] = self._xrd.members
        return members

    def GetName(self) -> str:
        return str(self._xrd.members["TNamed"]["fName"])

    def SetName(self, name: Any) -> None:
        renamed(self)
        self._xrd.members["TNamed"]["fName"] = str(name)

    def GetTitle(self) -> str:
        return str(self._xrd.members["TNamed"]["fTitle"])

    def GetDirectory(self) -> Any:
        return getattr(self, "_directory", None)

    def SetDirectory(self, directory: Any) -> None:
        current = getattr(self, "_directory", None)
        if current is not None and hasattr(current, "Remove"):
            current.Remove(self)
        if directory is not None and directory != 0 and bool(directory):
            real = directory.__real__() if hasattr(directory, "__real__") else directory
            if hasattr(real, "Append"):
                real.Append(self, True)
            self._directory: Any = real
            self.__python_owns__ = False
        else:
            self._directory = None
            self.__python_owns__ = True

    def SetTitle(self, title: Any = "") -> None:
        """``SetTitle("title;x;y")``: its title, and its histograms' axes' titles."""
        parts = str(title).split(";")
        self._xrd.members["TNamed"]["fTitle"] = parts[0]
        for histogram in (self._xrd.passed, self._xrd.total):
            for letter, label in zip("XYZ", parts[1:], strict=False):
                histogram._core[f"f{letter}axis"]["TNamed"]["fTitle"] = label

    # -- filling ---------------------------------------------------------------------------

    def Fill(self, bPassed: Any, x: float, y: Any = None, z: Any = None) -> None:
        coordinates = [value for value in (x, y, z) if value is not None][: self.GetDimension()]
        self._xrd.fill(bool(bPassed), *coordinates)

    def FillWeighted(
        self, bPassed: Any, weight: float, x: float, y: Any = None, z: Any = None
    ) -> None:
        coordinates = [value for value in (x, y, z) if value is not None][: self.GetDimension()]
        self._xrd.fill(bool(bPassed), *coordinates, weight=float(weight))

    def GetDimension(self) -> int:
        return len(self._xrd.axes)

    def GetGlobalBin(self, binx: int, biny: int = 0, binz: int = 0) -> int:
        return int(self.GetTotalHistogram().GetBin(binx, biny, binz))

    def FindFixBin(self, x: float, y: float = 0.0, z: float = 0.0) -> int:
        return int(self.GetTotalHistogram().FindBin(x, y, z))

    def GetPassedHistogram(self) -> Any:
        return wrap(self._xrd.passed)

    def GetTotalHistogram(self) -> Any:
        return wrap(self._xrd.total)

    def GetCopyPassedHisto(self) -> Any:
        return wrap(self._xrd.passed.copy())

    def GetCopyTotalHisto(self) -> Any:
        return wrap(self._xrd.total.copy())

    # -- the answers ---------------------------------------------------------------------------

    def _flat(self, values: Any) -> np.ndarray[Any, Any]:
        return np.asarray(values).ravel(order="F")

    def GetEfficiency(self, bin: int) -> float:
        if self._left_out() is not None:
            return float(self._flat(self._counted_values())[int(bin)])
        return float(self._flat(self._xrd.values(flow=True))[int(bin)])

    def _left_out(self) -> Any:
        """The formula of an interval the engine leaves to its caller, or ``None`` for one it
        works out itself: Feldman-Cousins' Neyman construction and the mid-P interval are
        ROOT's own, which belong above the engine rather than inside it."""
        method = METHODS[self.GetStatisticOption()]
        if method == "feldman-cousins":
            return feldman_cousins
        if method == "mid-p":
            return mid_p
        return None

    def _counted_values(self) -> np.ndarray[Any, Any]:
        """Every bin's efficiency from its counts, which for the methods ``_left_out`` names - no
        Bayesian one among them - is ROOT's ``passed / total``, zero where nothing was tried."""
        passed, total = self._xrd._counts(True)
        return np.divide(passed, total, out=np.zeros_like(passed), where=total != 0)

    def _counted_ends(self, bound: Any) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """Both ends of every bin's interval by ``bound``, from that bin's counted trials."""
        passed, total = self._xrd._counts(True)
        level = self.GetConfidenceLevel()
        pairs = [
            (bound(float(t), float(p), level, False), bound(float(t), float(p), level, True))
            for p, t in zip(passed.ravel(), total.ravel(), strict=False)
        ]
        low = np.array([pair[0] for pair in pairs], dtype=np.float64).reshape(passed.shape)
        high = np.array([pair[1] for pair in pairs], dtype=np.float64).reshape(passed.shape)
        return low, high

    def _shortest_ends(self) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """Both ends of every bin's shortest interval, built on the Beta shapes a Bayesian
        interval of that bin is made from - the prior's two shapes added to its counts."""
        passed, total = self._xrd._counts(True)
        alpha, beta = self._xrd._priors(self._xrd._chosen(None), passed.shape, True)
        shapes = zip((passed + alpha).ravel(), (total - passed + beta).ravel(), strict=False)
        pairs = [_pair_ends(self.GetConfidenceLevel(), float(a), float(b)) for a, b in shapes]
        low = np.array([pair[0] for pair in pairs], dtype=np.float64).reshape(passed.shape)
        high = np.array([pair[1] for pair in pairs], dtype=np.float64).reshape(passed.shape)
        return low, high

    def _errors(self) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """Both error bars of every bin: the engine's, or where the interval is one the engine
        leaves to its caller - the shortest Bayesian one, Feldman-Cousins or mid-P - that
        formula's ends measured from the efficiency."""
        bound = self._left_out()
        if bound is not None:
            values = self._counted_values()
            low, high = self._counted_ends(bound)
            return values - low, high - values
        if self.UsesShortestInterval():
            values = self._xrd.values(flow=True)
            low, high = self._shortest_ends()
            return values - low, high - values
        return self._xrd.errors(flow=True)

    def GetEfficiencyErrorLow(self, bin: int) -> float:
        return float(self._flat(self._errors()[0])[int(bin)])

    def GetEfficiencyErrorUp(self, bin: int) -> float:
        return float(self._flat(self._errors()[1])[int(bin)])

    def SetStatisticOption(self, option: int) -> None:
        self._xrd.members["fStatisticOption"] = int(option)

    def GetStatisticOption(self) -> int:
        return int(self._xrd.members.get("fStatisticOption", 0))

    def SetConfidenceLevel(self, level: float) -> None:
        self._xrd.members["fConfLevel"] = float(level)

    def GetConfidenceLevel(self) -> float:
        return float(self._xrd.level)

    def SetBetaAlpha(self, alpha: float) -> None:
        self._xrd.members["fBeta_alpha"] = float(alpha)

    def SetBetaBeta(self, beta: float) -> None:
        self._xrd.members["fBeta_beta"] = float(beta)

    def GetBetaAlpha(self, bin: int = -1) -> float:
        """``GetBetaAlpha``: one bin's own prior, or with no bin the one every bin starts with."""
        pairs = self._bin_priors()
        if 0 <= int(bin) < len(pairs):
            return float(pairs[int(bin)][0])
        return float(self._xrd.members.get("fBeta_alpha", 1.0))

    def GetBetaBeta(self, bin: int = -1) -> float:
        """``GetBetaBeta``, the second shape of the same prior."""
        pairs = self._bin_priors()
        if 0 <= int(bin) < len(pairs):
            return float(pairs[int(bin)][1])
        return float(self._xrd.members.get("fBeta_beta", 1.0))

    def _bin_priors(self) -> list[Any]:
        """``fBeta_bin_params``: the priors given bin by bin, which there are none of until
        :meth:`SetBetaBinParameters` is called."""
        return list(self._xrd.members.get("fBeta_bin_params", ()))

    def SetBetaBinParameters(self, bin: int, alpha: float, beta: float) -> None:
        """``SetBetaBinParameters``: a Beta prior of its own for one bin - every bin before it
        that has none takes this one, as ROOT's resize does - and the bit that says the priors
        are per bin rather than the one ``SetBetaAlpha``/``SetBetaBeta`` set."""
        pairs = self._bin_priors()
        while len(pairs) <= int(bin):
            pairs.append([float(alpha), float(beta)])
        pairs[int(bin)] = [float(alpha), float(beta)]
        self._xrd.members["fBeta_bin_params"] = pairs
        self._set_bits(BIN_PRIOR, True)

    def SetPosteriorMode(self, on: bool = True) -> None:
        """``SetPosteriorMode``: quote the mode of the posterior rather than its mean, which is
        how ROOT's ``kPosteriorMode`` bit reads, and the shortest interval with it."""
        self._set_bits(POSTERIOR_MODE | SHORTEST_INTERVAL, on)

    def SetPosteriorAverage(self, on: bool = True) -> None:
        """``SetPosteriorAverage``: quote the mean of the posterior, the default, and with
        ``on`` false the mode."""
        self._set_bits(POSTERIOR_MODE, not on)

    def SetShortestInterval(self, on: bool = True) -> None:
        """``SetShortestInterval``: the narrowest interval holding the level rather than the one
        with equal tails, which is how a posterior quoted by its mode is given one."""
        self._set_bits(SHORTEST_INTERVAL, on)

    def SetCentralInterval(self, on: bool = True) -> None:
        """``SetCentralInterval``: the interval with equal tails, which is ROOT's default."""
        self._set_bits(SHORTEST_INTERVAL, not on)

    def SetUseWeightedEvents(self, on: bool = True) -> None:
        """``SetUseWeightedEvents``: read the two histograms as weighted, whose intervals ROOT
        works out by a normal approximation over the weighted sums that this reader does not
        reproduce - the bit is kept, so a saved object reads back as it was written, and asking
        for an interval refuses."""
        self._set_bits(USE_WEIGHTS, on)

    def SetWeight(self, weight: float) -> None:
        """``SetWeight``: the weight every event of the efficiency is counted with."""
        self._xrd.members["fWeight"] = float(weight)

    def GetWeight(self) -> float:
        return float(self._xrd.members.get("fWeight", 1.0))

    def _engine_bits(self) -> int:
        """The bits the object was saved with, which are the engine's own word and the one
        every interval reads its settings from."""
        named = self._xrd.members.get("TNamed", {})
        return int(named.get("fBits", 0))

    def _set_bits(self, bits: int, on: bool) -> None:
        """Turn the settings ``bits`` on or off where the intervals read them, and in this
        object's own word, so that ``TestBit`` answers what was set."""
        named = self._xrd.members.setdefault("TNamed", {})
        held = self._engine_bits()
        named["fBits"] = held | bits if on else held & ~bits
        self.SetBit(bits, on)

    def UsesBayesianStat(self) -> bool:
        return METHODS[self.GetStatisticOption()] in ("jeffreys", "uniform", "bayesian")

    def UsesPosteriorMode(self) -> bool:
        """``UsesPosteriorMode``: whether the mode of the posterior is quoted, which only a
        Bayesian method has a posterior to quote one of."""
        return bool(self._engine_bits() & POSTERIOR_MODE) and self.UsesBayesianStat()

    def UsesShortestInterval(self) -> bool:
        return bool(self._engine_bits() & SHORTEST_INTERVAL) and self.UsesBayesianStat()

    def UsesPosteriorAverage(self) -> bool:
        return not self.UsesPosteriorMode()

    def UsesCentralInterval(self) -> bool:
        return not self.UsesShortestInterval()

    def UsesWeights(self) -> bool:
        """``UsesWeights``: whether the histograms are read as weighted, which
        ``FillWeighted`` sets as it fills."""
        return bool(self._engine_bits() & USE_WEIGHTS)

    def CreateGraph(self, option: str = "") -> Any:
        """``CreateGraph``: a ``TGraphAsymmErrors`` of the bins anything was tried in."""
        from ...graph import Graph

        return wrap(Graph.from_histogram(self._xrd))

    def CreateHistogram(self, option: str = "") -> Any:
        """``CreateHistogram``: a histogram of the efficiencies, the same binning as the counts."""
        made = self._xrd.total.copy(f"{self.GetName()}")
        made.reset()
        cells = made._cells()
        cells[:] = self._flat(self._xrd.values(flow=True))
        made._core["fEntries"], made._core["fTsumw"] = float(np.count_nonzero(cells)), 0.0
        return wrap(made)

    def Add(self, other: Any) -> None:
        """``Add``: another efficiency's counts added to these, bin by bin."""
        given = unwrap(other)
        self._xrd.passed.add(given.passed)
        self._xrd.total.add(given.total)

    def __iadd__(self, other: Any) -> TEfficiency:
        self.Add(other)
        return self

    @staticmethod
    def CheckConsistency(passed: Any, total: Any, option: str = "") -> bool:
        try:
            Efficiency.from_histograms(unwrap(passed), unwrap(total))
        except (ValueError, TypeError):
            return False
        return True

    @staticmethod
    def AgrestiCoull(total: float, passed: float, level: float, bUpper: Any) -> float:
        """``TEfficiency::AgrestiCoull``: the Wald interval with two phantom passes and
        failures added, whose coverage is far closer to the level asked for than the plain
        one's at small counts."""
        return agresti_coull(total, passed, level, bool(bUpper))

    @staticmethod
    def BetaCentralInterval(level: float, alpha: float, beta: float, bUpper: Any) -> float:
        """``TEfficiency::BetaCentralInterval``: one end of the equal-tailed interval of the
        Beta posterior the two shapes describe. An invalid shape is reported and answered with
        the whole interval, as ROOT does, rather than raising where its C++ could not."""
        try:
            return beta_central_interval(level, alpha, beta, bool(bUpper))
        except ValueError:
            message(
                "Error",
                "TEfficiency::BayesianCentral",
                "Invalid input parameters - return %d",
                1 if bUpper else 0,
            )
            return 1.0 if bUpper else 0.0

    @staticmethod
    def ClopperPearson(total: float, passed: float, level: float, bUpper: Any) -> float:
        """``TEfficiency::ClopperPearson``: the exact interval, which every other method in
        this class is an approximation to."""
        return clopper_pearson(total, passed, level, bool(bUpper))

    @staticmethod
    def FeldmanCousins(total: float, passed: float, level: float, bUpper: Any) -> float:
        """``TEfficiency::FeldmanCousins``: one end of the interval a Neyman construction
        ordered by likelihood ratio gives, which is never empty at a zero count."""
        return feldman_cousins(total, passed, level, bool(bUpper))

    @staticmethod
    def Normal(total: float, passed: float, level: float, bUpper: Any) -> float:
        """``TEfficiency::Normal``: the textbook normal approximation, clamped to ``[0, 1]``
        where it would leave them."""
        return normal_interval(total, passed, level, bool(bUpper))

    @staticmethod
    def Wilson(total: float, passed: float, level: float, bUpper: Any) -> float:
        """``TEfficiency::Wilson``: the score interval, which unlike the normal one stays
        inside ``[0, 1]`` at a zero or a full count."""
        return wilson_interval(total, passed, level, bool(bUpper))


def _counted(args: tuple[Any, ...]) -> Any:
    """Each axis ROOT's constructor arguments give, to count them."""
    at = 0
    while (
        at < len(args)
        and isinstance(args[at], (int, np.integer))
        and not isinstance(args[at], bool)
    ):
        at += 2 if np.ndim(args[at + 1]) > 0 else 3
        yield at


register("TEfficiency", factory=lambda xrd: adopt(TEfficiency, xrd))
