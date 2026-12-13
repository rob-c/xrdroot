"""``TFeldmanCousins``, ``TRolke`` and ``TLimit``: ROOT's limits on a small signal.

The arithmetic is :mod:`xrdroot.confidence`'s. What is here is what makes the answers ROOT's
classes: settings kept between calls, limits put where references say, the lines each class
prints and the stream it prints them on, and the histograms ``TLimit`` reads its channels from.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import numpy as np

from .. import confidence
from ..cppstd.contraction import fmuladd
from ..cppstd.streams import cerr, cout, endl
from ..errors import UnsupportedFeatureError
from .core import tmaths
from .core.collections import TObjArray
from .core.hists import TH1D, TH1F
from .core.objects import TObject
from .core.randoms import TRandom, TRandom3
from .core.refs import load, store
from .vectors import TVectorD

__all__ = ["TConfidenceLevel", "TFeldmanCousins", "TLimit", "TLimitDataSource", "TRolke"]

#: The line ``TRolke`` puts above and below what it says at length.
STARS = "*******************************************"


def _say(stream: Any, *parts: Any) -> None:
    """``stream << parts... << endl``, each part as C++ would write it."""
    for part in parts:
        stream << part
    stream << endl


class TFeldmanCousins(TObject):
    """``TFeldmanCousins``: the unified interval for ``Nobserved`` over ``Nbackground``.

    ``CalculateUpperLimit`` finds both limits and answers the upper one, and
    ``GetLowerLimit`` the other. The option ``"q"`` starts the search for the upper limit at
    the signal the count suggests, which is right for any interval the method's paper has.
    """

    classname = "TFeldmanCousins"

    def __init__(self, newCL: float = 0.9, options: Any = "") -> None:
        super().__init__()
        self._level = float(newCL)
        self._quick = "q" in str(options).lower()
        self._upper = self._lower = self._observed = self._background = 0.0
        self._step, self._least = 0.005, 0.0
        self.SetMuMax()

    def CalculateUpperLimit(self, Nobserved: float, Nbackground: float) -> float:
        self._observed, self._background = float(Nobserved), float(Nbackground)
        jump = max(self._observed - self._background - self._least, 0.0) if self._quick else 0.0
        scan = confidence.FeldmanCousins(
            self._level, self._least, self._step, self._steps, self._outcomes
        )
        self._lower, self._upper = scan.interval(self._observed, self._background, jump)
        return self._upper

    def CalculateLowerLimit(self, Nobserved: float, Nbackground: float) -> float:
        self.CalculateUpperLimit(Nobserved, Nbackground)
        return self._lower

    def GetUpperLimit(self) -> float:
        return self._upper

    def GetLowerLimit(self) -> float:
        return self._lower

    def GetNobserved(self) -> float:
        return self._observed

    def GetNbackground(self) -> float:
        return self._background

    def GetCL(self) -> float:
        return self._level

    def GetMuMin(self) -> float:
        return self._least

    def GetMuMax(self) -> float:
        return self._greatest

    def GetMuStep(self) -> float:
        return self._step

    def GetNMax(self) -> float:
        """``GetNMax``: how many outcomes are ranked, which ROOT answers as a ``Double_t``."""
        return float(self._outcomes)

    def SetNobserved(self, NObs: float) -> None:
        self._observed = float(NObs)

    def SetNbackground(self, Nbg: float) -> None:
        self._background = float(Nbg)

    def SetCL(self, newCL: float) -> None:
        self._level = float(newCL)

    def SetMuMin(self, newMin: float = 0.0) -> None:
        """``SetMuMin``: the least signal tried. The number of steps stays what it was, so
        ``SetMuMax`` or ``SetMuStep`` is called after it, in ROOT as here."""
        self._least = float(newMin)

    def SetMuMax(self, newMax: float = 50.0) -> None:
        """``SetMuMax``: the greatest signal tried, and how many outcomes are ranked."""
        self._greatest = float(newMax)
        self._outcomes = int(self._greatest)
        self.SetMuStep(self._step)

    def SetMuStep(self, newMuStep: float = 0.005) -> None:
        if newMuStep == 0.0:
            _say(cout, "TFeldmanCousins::SetMuStep ERROR New step size is zero - ",
                 "unable to change value")  # fmt: skip
            return
        self._step = float(newMuStep)
        self._steps = int((self._greatest - self._least) / self._step)


def _shown(name: str, value: Any) -> tuple[str, Any]:
    """A line of ``TRolke::Print``, its name set against the others'."""
    return f"* {name:>13} = ", value


class TRolke(TObject):
    """``TRolke``: profile-likelihood limits with an uncertain background and efficiency.

    One of the seven ``Set...`` methods says what was measured and how; ``GetLimits`` gives
    the interval for it, and the others what to expect of the background alone.
    """

    classname = "TRolke"

    def __init__(self, CL: float = 0.9, option: str = "") -> None:
        super().__init__()
        self._level = float(CL)
        self._bounding = False
        self._lower = self._upper = 0.0
        self._setup = confidence.Setup()
        #: How often each deprecated method has warned, which it does twice.
        self._warned = {"SetSwitch": 0, "CalculateInterval": 0}

    # -- settings ---------------------------------------------------------------------

    def GetCL(self) -> float:
        return self._level

    def SetCL(self, CL: float) -> None:
        self._level = float(CL)

    def SetCLSigmas(self, CLsigmas: float) -> None:
        """``SetCLSigmas``: the level a Gaussian has within so many deviations."""
        self._level = math.erf(float(CLsigmas) / math.sqrt(2.0))

    def GetBounding(self) -> bool:
        return self._bounding

    def SetBounding(self, bnd: bool) -> None:
        self._bounding = bool(bnd)

    def SetSwitch(self, bnd: bool) -> None:
        self._deprecated("SetSwitch", " - Use 'SetBounding' instead ")
        self.SetBounding(bnd)

    def _deprecated(self, name: str, instead: str) -> None:
        if self._warned[name] < 2:
            self._warned[name] += 1
            _say(cerr, STARS)
            _say(cerr, f"TRolke - Warning: '{name}' is deprecated and may be removed from "
                 "future releases:")  # fmt: skip
            _say(cerr, instead)
            _say(cerr, STARS)

    # -- models -----------------------------------------------------------------------

    def SetPoissonBkgBinomEff(self, x: int, y: int, z: int, tau: float, m: int) -> None:
        """Model 1: a sideband of ``y``, and ``z`` of ``m`` simulated events passing."""
        self._set(1, x=x, y=y, z=z, tau=tau, m=m)

    def SetPoissonBkgGaussEff(self, x: int, y: int, em: float, tau: float, sde: float) -> None:
        """Model 2: a sideband of ``y``, and an efficiency of ``em`` give or take ``sde``."""
        self._set(2, x=x, y=y, em=em, tau=tau, sde=sde)

    def SetGaussBkgGaussEff(self, x: int, bm: float, em: float, sde: float, sdb: float) -> None:
        """Model 3: a background of ``bm`` give or take ``sdb``, and an efficiency likewise."""
        self._set(3, x=x, bm=bm, em=em, sde=sde, sdb=sdb)

    def SetPoissonBkgKnownEff(self, x: int, y: int, tau: float, e: float) -> None:
        """Model 4: a sideband of ``y``, and an efficiency known to be ``e``."""
        self._set(4, x=x, y=y, tau=tau, e=e)

    def SetGaussBkgKnownEff(self, x: int, bm: float, sdb: float, e: float) -> None:
        """Model 5: a background of ``bm`` give or take ``sdb``, and an efficiency of ``e``."""
        self._set(5, x=x, bm=bm, sdb=sdb, e=e)

    def SetKnownBkgBinomEff(self, x: int, z: int, m: int, b: float) -> None:
        """Model 6: a background known to be ``b``, and ``z`` of ``m`` events passing."""
        self._set(6, x=x, z=z, m=m, b=b)

    def SetKnownBkgGaussEff(self, x: int, em: float, sde: float, b: float) -> None:
        """Model 7: a background known to be ``b``, and an efficiency of ``em``."""
        self._set(7, x=x, em=em, sde=sde, b=b)

    def _set(self, model: int, **measured: Any) -> None:
        whole = {"x", "y", "z", "m"}
        given: dict[str, Any] = {name: int(value) if name in whole else float(value)
                 for name, value in measured.items()}  # fmt: skip
        self._setup = confidence.Setup(model=int(model), **given)

    # -- limits -----------------------------------------------------------------------

    def GetLimits(self, low: Any, high: Any) -> bool:
        """``GetLimits(low, high)``: the interval, by reference, and whether there is one."""
        model = self._setup.model
        if model not in confidence.MODELS:
            _say(cerr, "TRolke - Error: Model id ", model)
            if model < 1:
                _say(cerr, "TRolke - Please specify a model with e.g. 'SetGaussBkgGaussEff' "
                     "(read the docs in Rolke.cxx )")  # fmt: skip
            return False
        if not self._found(low, high, self._setup.x):
            _say(cerr, "TRolke - Warning: no limits found")
            return False
        return True

    def GetUpperLimit(self) -> float:
        self.GetLimits(None, None)
        return self._upper

    def GetLowerLimit(self) -> float:
        self.GetLimits(None, None)
        return self._lower

    def _expected_background(self) -> float:
        """The background the model expects, and zero of no model."""
        if self._setup.model not in confidence.MODELS:
            _say(cerr, "TRolke::GetBackground(): Model NR: ", self._setup.model, " unknown")
            return 0.0
        return self._setup.background

    def GetSensitivity(self, low: Any, high: Any, pPrecision: float = 0.00001) -> bool:
        """``GetSensitivity(low, high)``: the limits averaged over what the background gives.

        ROOT adds the average to what the two held, so they are set to zero first by whoever
        wants the average alone.
        """
        background = self._expected_background()
        lower, upper, total, x = float(load(low)), float(load(high)), 0.0, 0
        while True:
            self._interval(x)
            weight = tmaths.PoissonI(x, background)
            lower = fmuladd(self._lower, weight, lower)
            upper = fmuladd(self._upper, weight, upper)
            total += weight
            enough = total > (1 - pPrecision) or weight < 1e-12
            if x > background + 1 and enough:
                break
            x += 1
        return _given(low, high, lower / total, upper / total)

    def GetLimitsQuantile(self, low: Any, high: Any, out_x: Any, integral: float = 0.5) -> bool:
        """``GetLimitsQuantile``: the limits at a quantile of what the background gives."""
        background = self._expected_background()
        x, total = 0, tmaths.PoissonI(0, background)
        while total < integral:
            x += 1
            total += tmaths.PoissonI(x, background)
        store(out_x, x)
        return self._found(low, high, x)

    def GetLimitsML(self, low: Any, high: Any, out_x: Any) -> bool:
        """``GetLimitsML``: the limits at the likeliest count of the background alone."""
        background = self._expected_background()
        x, most = 0, 1000 + int(background)
        while x <= most and not _falls(x, background):
            x += 1
        if x >= most:
            _say(cout, "internal error finding maximum of distribution")
            return False
        store(out_x, x)
        return self._found(low, high, x)

    def GetCriticalNumber(self, ncrit: Any, maxtry: int = -1) -> bool:
        """``GetCriticalNumber(ncrit)``: the least count whose lower limit is above zero."""
        most = int(maxtry) if maxtry >= 1 else 1000 + int(self._expected_background())
        for x in range(most):
            self._interval(x)
            if self._lower > 0:
                store(ncrit, x)
                return True
        _say(
            cerr,
            "TRolke GetCriticalNumber : Error: problem finding rolke inverse. Specify a "
            "larger maxtry value. maxtry was: ",
            most,
            ". highest x considered was j ",
            most,
        )
        store(ncrit, -1)
        return False

    def CalculateInterval(
        self, x: int, y: int, z: int, bm: float, em: float, e: float, mid: int, sde: float,
        sdb: float, tau: float, b: float, m: int,
    ) -> float:  # fmt: skip
        """``CalculateInterval``: the upper limit of a model given by every parameter at once."""
        self._deprecated("CalculateInterval", " - Use e.g. 'SetGaussBkgGaussEff' and 'GetLimits' "
                         "instead (read the docs in Rolke.cxx )")  # fmt: skip
        self._set(mid, x=x, y=y, z=z, bm=bm, em=em, e=e, sde=sde, sdb=sdb, tau=tau, b=b, m=m)
        self._interval(self._setup.x)
        return self._upper

    def _interval(self, x: int) -> None:
        """The limits of the model with ``x`` observed."""
        setup = replace(self._setup, x=x)
        found = confidence.Rolke(self._level, self._bounding).limits(setup)
        self._lower, self._upper = found

    def _found(self, low: Any, high: Any, x: int) -> bool:
        self._interval(x)
        return _given(low, high, self._lower, self._upper)

    def Print(self, option: str = "") -> None:
        """``Print``: the model and the last limits, as ROOT lists them."""
        setup = self._setup
        _say(cout, STARS)
        _say(cout, "* TRolke::Print() - dump of internals:                ")
        _say(cout, "*")
        _say(cout, "* model id, mid = ", setup.model)
        _say(cout, "*")
        for name in ("x", "bm", "em", "sde", "sdb", "y", "tau", "e", "b", "m", "z"):
            _say(cout, *_shown(name, getattr(setup, name)))
        _say(cout, "*")
        _say(cout, *_shown("CL", self._level))
        _say(cout, *_shown("Bounding", int(self._bounding)))
        _say(cout, "*")
        _say(cout, "* calculated on demand only:")
        _say(cout, *_shown("fUpperLimit", self._upper))
        _say(cout, *_shown("fLowerLimit", self._lower))
        _say(cout, STARS)


def _given(low: Any, high: Any, lower: float, upper: float) -> bool:
    """An interval put where two references say, and whether it has any length."""
    for target, value in ((low, lower), (high, upper)):
        if target is not None:
            store(target, value)
    return lower < upper


def _falls(x: int, background: float) -> bool:
    """Whether a Poisson of mean ``background`` is past its greatest at ``x``."""
    return tmaths.PoissonI(x + 1, background) < tmaths.PoissonI(x, background)


class TLimitDataSource(TObject):
    """``TLimitDataSource``: the channels of a search - signal, background and data each.

    A channel may come with its relative systematic errors on signal and background, one for
    each of the sources named: sources of one name in two channels move together.
    """

    classname = "TLimitDataSource"

    def __init__(self, *channel: Any) -> None:
        super().__init__()
        names = ("signal", "background", "candidates", "on_signal", "on_background", "ids")
        self._held = {name: TObjArray() for name in names}
        if channel:
            self.AddChannel(*channel)

    def AddChannel(
        self, s: Any, b: Any, d: Any, es: Any = None, eb: Any = None, names: Any = None
    ) -> None:
        """``AddChannel(s, b, d[, es, eb, names])``: without errors, one source of none."""
        errors = [TVectorD(1) if one is None else one for one in (es, eb)]
        given = (s, b, d, *errors, TObjArray() if names is None else names)
        for held, one in zip(self._held.values(), given, strict=True):
            held.AddLast(one)

    def GetSignal(self) -> Any:
        return self._held["signal"]

    def GetBackground(self) -> Any:
        return self._held["background"]

    def GetCandidates(self) -> Any:
        return self._held["candidates"]

    def GetErrorOnSignal(self) -> Any:
        return self._held["on_signal"]

    def GetErrorOnBackground(self) -> Any:
        return self._held["on_background"]

    def GetErrorNames(self) -> Any:
        return self._held["ids"]

    def SetOwner(self, swtch: bool = True) -> None:
        """``SetOwner``: who deletes the histograms, which Python's collector decides here."""
        for held in self._held.values():
            held.SetOwner(swtch)

    def channels(self) -> list[confidence.Channel]:
        """The channels as the engine reads them."""
        return [_channel(*one) for one in zip(*self._held.values(), strict=True)]


def _channel(s: Any, b: Any, d: Any, es: Any, eb: Any, names: Any) -> confidence.Channel:
    return confidence.Channel(
        signal=_contents(s),
        background=_contents(b),
        data=_contents(d),
        signal_errors=_errors(s),
        background_errors=_errors(b),
        signal_systematics=[float(es[at]) for at in range(es.GetNrows())],
        background_systematics=[float(eb[at]) for at in range(eb.GetNrows())],
        sources=[str(name.GetName()) for name in names],
        signal_precision=s.GetArray().dtype,
        background_precision=b.GetArray().dtype,
    )


def _contents(histogram: Any) -> Any:
    """Every bin's content, the two flow bins at the ends."""
    return np.array(histogram.GetArray(), dtype=np.float64)


def _errors(histogram: Any) -> Any:
    """Every bin's error, as the histogram answers for it."""
    return np.array([histogram.GetBinError(at) for at in range(histogram.GetNbinsX() + 2)])


class TConfidenceLevel(TObject):
    """``TConfidenceLevel``: what ``TLimit``'s pseudo-experiments say of the data."""

    classname = "TConfidenceLevel"

    def __init__(self, mc: int = 0, onesided: bool = True) -> None:
        super().__init__()
        self._count = int(mc)
        self._discovery = (
            confidence.DISCOVERY_ONE_SIDED if onesided else confidence.DISCOVERY_TWO_SIDED
        )
        self._tsd = self._stot = self._btot = 0.0
        self._dtot = 0
        self._made: dict[str, Any] = {
            name: np.zeros(self._count) for name in ("TSB", "LRB", "TSS", "LRS")
        }
        self._read: confidence.ConfidenceLevel | None = None

    # -- what TLimit puts in ----------------------------------------------------------

    def SetTSD(self, value: float) -> None:
        self._tsd, self._read = float(value), None

    def SetTSB(self, values: Any) -> None:
        self._keep("TSB", values)

    def SetTSS(self, values: Any) -> None:
        self._keep("TSS", values)

    def SetLRS(self, values: Any) -> None:
        self._keep("LRS", values)

    def SetLRB(self, values: Any) -> None:
        self._keep("LRB", values)

    def _keep(self, name: str, values: Any) -> None:
        """``fNMC`` of the values, which is how many a C array is read for."""
        self._made[name] = np.array([float(values[at]) for at in range(self._count)])
        self._read = None

    def SetBtot(self, value: float) -> None:
        self._btot = float(value)

    def SetStot(self, value: float) -> None:
        self._stot = float(value)

    def SetDtot(self, value: int) -> None:
        self._dtot = int(value)

    def GetBtot(self) -> float:
        return self._btot

    def GetStot(self) -> float:
        return self._stot

    def GetDtot(self) -> int:
        return self._dtot

    def _levels(self) -> confidence.ConfidenceLevel:
        """The experiments sorted, once, when the first level is asked for."""
        if self._read is None:
            made = self._made
            self._read = confidence.ConfidenceLevel(
                self._tsd, (made["TSB"], made["LRB"]), (made["TSS"], made["LRS"]), self._discovery
            )
        return self._read

    # -- what is read out -------------------------------------------------------------

    def GetStatistic(self) -> float:
        """``GetStatistic``: ``-2 ln Q`` of the data."""
        return -2 * (self._tsd - self._stot)

    def GetExpectedStatistic_b(self, sigma: int = 0) -> float:
        return self._expected_statistic(self._levels().background, sigma)

    def GetExpectedStatistic_sb(self, sigma: int = 0) -> float:
        return self._expected_statistic(self._levels().signal, sigma)

    def _expected_statistic(self, sample: Any, sigma: int) -> float:
        return -2 * (sample.at(-int(sigma)) - self._stot) if abs(sigma) <= 2 else 0.0

    def CLb(self, use_sMC: bool = False) -> float:
        return self._levels().clb(bool(use_sMC))

    def CLsb(self, use_sMC: bool = False) -> float:
        return self._levels().clsb(bool(use_sMC))

    def CLs(self, use_sMC: bool = False) -> float:
        """``CLs``: CLsb over CLb, and zero with a warning where CLb is."""
        clb = self.CLb()
        if clb == 0:
            _say(cout, "Warning: clb = 0 !")
            return 0.0
        return self.CLsb(use_sMC) / clb

    def GetExpectedCLb_sb(self, sigma: int = 0) -> float:
        return self._levels().expected_clb_of_signal(int(sigma)) if abs(sigma) <= 2 else 0.0

    def GetExpectedCLb_b(self, sigma: int = 0) -> float:
        return self._levels().expected_clb(int(sigma)) if abs(sigma) <= 2 else 0.0

    def GetExpectedCLsb_b(self, sigma: int = 0) -> float:
        return self._levels().expected_clsb(int(sigma)) if abs(sigma) <= 2 else 0.0

    def GetExpectedCLs_b(self, sigma: int = 0) -> float:
        """``GetExpectedCLs_b``: not a number, as in ROOT, where there is no such ``sigma``."""
        clb = self.GetExpectedCLb_b(sigma)
        return self.GetExpectedCLsb_b(sigma) / clb if clb else math.nan

    def GetAverageCLs(self) -> float:
        return self._levels().average_cls()

    def GetAverageCLsb(self) -> float:
        return self._levels().average_clsb()

    def Get3sProbability(self) -> float:
        return self._levels().discovery_probability(self._discovery[0])

    def Get5sProbability(self) -> float:
        return self._levels().discovery_probability(self._discovery[1])

    def Draw(self, option: str = "") -> None:
        """``Draw``: ``-2 ln Q`` of the experiments without the signal, and dashed with it.

        The range is the one ROOT's automatic binning gives a histogram filled with the two
        in turn, so it comes from the first of them.
        """
        background, signal = (-2 * (self._made[name] - self._stot) for name in ("TSB", "TSS"))
        both = TH1F("TConfidenceLevel_Draw", "", 50, 0, 0)
        both.FillN(2 * self._count, np.column_stack([background, signal]).ravel(), None)
        axis = both.GetXaxis()
        low, high = axis.GetXmin(), axis.GetXmax()
        both.SetDirectory(None)
        drawn = [TH1F(name, "-2lnQ", 50, low, high) for name in ("b_hist", "sb_hist")]
        for histogram, values in zip(drawn, (background, signal), strict=True):
            histogram.FillN(self._count, values, None)
        drawn[0].Draw()
        drawn[1].Draw("Same")
        drawn[1].SetLineStyle(3)


class TLimit:
    """``TLimit``: CLs by pseudo-experiments, from a data source, histograms or numbers."""

    classname = "TLimit"

    @staticmethod
    def ComputeLimit(*args: Any) -> TConfidenceLevel:
        """``ComputeLimit(source[, nmc, stat, generator])``, with a source or with what one is
        made of: the signal, background and data as histograms or as numbers, and after them
        the errors on the first two and their sources' names, or not."""
        source, rest = _source(args)
        return _computed(source, *rest)


def _source(args: tuple[Any, ...]) -> tuple[TLimitDataSource, tuple[Any, ...]]:
    """The data source a call's arguments start with, or make, and the arguments after it."""
    if isinstance(args[0], TLimitDataSource):
        return args[0], args[1:]
    size = 6 if len(args) > 3 and not isinstance(args[3], (int, float)) else 3
    given = args[:3]
    if isinstance(args[0], (int, float)):
        given = tuple(map(_single, ("__sh", "__bh", "__dh"), given))
    return TLimitDataSource(*given, *args[3:size]), args[size:]


def _single(name: str, content: float) -> Any:
    """A number as the histogram of one bin ROOT fills with it."""
    made = TH1D(name, name, 1, 0, 2)
    made.SetDirectory(None)
    made.Fill(1, float(content))
    return made


def _computed(
    source: TLimitDataSource, nmc: int = 50000, stat: bool = False, generator: Any = None
) -> TConfidenceLevel:
    """``TLimit::ComputeLimit``: the data's statistic and ``nmc`` experiments' beside it."""
    count, channels = int(nmc), source.channels()
    _warn_of_empty(channels)
    made = TConfidenceLevel(count)
    made.SetBtot(sum(one.Integral() for one in source.GetBackground()))
    made.SetStot(sum(one.Integral() for one in source.GetSignal()))
    made.SetDtot(sum(int(one.Integral()) for one in source.GetCandidates()))
    made.SetTSD(confidence.observed_statistic(channels))
    (tsb, lrb), (tss, lrs) = confidence.pseudo_experiments(
        channels, count, _engine(generator), bool(stat)
    )
    made._made = {"TSB": tsb, "LRB": lrb, "TSS": tss, "LRS": lrs}
    return made


def _engine(generator: Any) -> Any:
    """The engine beneath a generator: a ``TRandom3`` of its own where none was given."""
    if generator is None:
        return TRandom3()._xrd
    if type(generator).Rndm is not TRandom.Rndm:
        raise UnsupportedFeatureError(
            f"TLimit takes its draws in blocks from one of ROOT's own generators, and "
            f"{type(generator).__name__} draws with a Rndm of its own; pass a TRandom, "
            f"TRandom1, TRandom2 or TRandom3 instead."
        )
    return generator._xrd


def _warn_of_empty(channels: list[confidence.Channel]) -> None:
    """Say which bins have a signal and no background, whose ``s/b`` there is none of."""
    for number, channel in enumerate(channels):
        for at in np.flatnonzero((channel.background == 0) & (channel.signal > 0)).tolist():
            _say(cout, "WARNING: Ignoring bin ", at, " of channel ", number, " which has s=",
                 float(channel.signal[at]), " but b=", 0.0)  # fmt: skip
            _say(cout, "         Maybe the MC statistic has to be improved...")
