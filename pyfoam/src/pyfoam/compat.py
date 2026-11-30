"""``TFoam`` and ``TFoamIntegrand``: ROOT's own names over the PyFoam engine.

Code written against ROOT — a translated macro, a port of a tutorial, a
notebook that used to import ROOT — should run here unchanged: the setters
ROOT's constructors and tutorials call are here with ROOT's defaults
(``nCells`` 1000, ``nSampl`` 200, ``nBin`` 8, ``EvPerBin`` 25, ``OptDrive``
2, ``OptRej`` 1, ``MaxWtRej`` 1.1, ``Chat`` 1), and the foam is over the
unit hypercube, as ROOT's is.

ROOT's ``TFoam`` samples the unit hypercube and the integrand maps it to
whatever space it likes; that is kept. ROOT's constructor takes the foam's
*name* (``new TFoam("FoamX")``), not a density; that is kept too.

What is not kept is ROOT's per-event ``TObjArray`` bookkeeping and the
weight-histogram monitor (``TFoamMaxwt``): PyFoam's engine holds the same
answers without them, and the methods ROOT only uses to feed that
machinery — ``GetHistEdg``, ``GetHistWt`` — are not here. In their place is
one extension, ``MakeEvents(n)``: a whole batch of events at once, the
vectorised way, with the same distribution ``MakeEvent`` gives.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .engine import Foam

__all__ = ["TFoam", "TFoamIntegrand"]


class TFoamIntegrand:
    """``TFoamIntegrand``: the n-dimensional positive function FOAM samples.

    ROOT's is an abstract base with one virtual, ``Density(ndim, x)``; a
    tutorial derives its own. Here an integrand is any object answering
    ``Density``, and this class is the base a Python one can inherit to be
    sure of the shape. A subclass may also answer ``DensityBatch(points)``
    with the points as one ``(n, ndim)`` array and ``n`` values back — the
    vectorised form the engine evaluates a whole exploration in — and when
    it does, ``Initialize`` uses it.
    """

    classname = "TFoamIntegrand"

    def Density(self, ndim: int, x: Any) -> float:
        raise NotImplementedError("a TFoamIntegrand must answer Density(ndim, x)")

    def DensityBatch(self, points: Any) -> Any:
        """The vectorised spelling; the default loops ``Density`` over the points."""
        return np.array([float(self.Density(points.shape[1], point)) for point in points])


class _RandomAdapter:
    """Any random generator ROOT or PyFoam spells, answering ``rndm(n)``."""

    __slots__ = ("_rndm",)

    def __init__(self, source: Any) -> None:
        self._rndm = source

    def rndm(self, n: int | None = None) -> Any:
        if n is None:
            return float(self._rndm(1)[0])
        return self._rndm(n)


def _as_random(rng: Any) -> Any:
    """``rng`` as PyFoam's engine reads it: ``rndm(n)`` giving ``n`` numbers in ]0, 1[."""
    if hasattr(rng, "rndm"):
        return rng
    if hasattr(rng, "RndmArray"):

        def rndm_array(n: int, _rng: Any = rng) -> Any:
            return np.asarray(_rng.RndmArray(int(n)), dtype=np.float64)

        return _RandomAdapter(rndm_array)
    if hasattr(rng, "Rndm"):

        def rndm_one(n: int, _rng: Any = rng) -> Any:
            return np.array([_rng.Rndm() for _ in range(int(n))], dtype=np.float64)

        return _RandomAdapter(rndm_one)
    raise ValueError(
        f"{rng!r} is not a random generator PyFoam can draw from; give it Rndm() and "
        "RndmArray(n) as ROOT's TRandom has, or rndm(n) as PyFoam's TRandom3 has."
    )


class TFoam:
    """``TFoam``: an adaptive sampler over the unit hypercube, drawn from the integrand's density.

    ROOT's shape is kept — ``SetkDim``, ``SetnCells``, ``SetRho``,
    ``SetPseRan``, ``SetChat``, ``Initialize``, then ``MakeEvent``/
    ``GetMCvect``/``GetMCwt`` — with ROOT's defaults, and the foam is
    exactly ROOT's to the last bit when the generator is ROOT's
    ``TRandom3`` in the same state. The settings ROOT's tutorials reach for
    — ``SetnSampl``, ``SetnBin``, ``SetEvPerBin``, ``SetOptDrive``,
    ``SetOptRej``, ``SetMaxWtRej`` — are here too.

    Two PyFoam extensions sit alongside: ``SetWorkers(n)``/``SetExecutor``
    build the foam on several cores, and ``MakeEvents(n)`` makes events a
    batch at a time. Both change the stream of draws, never the
    distribution; leave them unset for ROOT's own stream.
    """

    classname = "TFoam"

    def __init__(self, integrand: Any = None) -> None:
        #: ROOT's constructor takes the foam's *name* (``new TFoam("FoamX")``), not a density
        self._name = str(integrand) if isinstance(integrand, str) else ""
        self._integrand = None if isinstance(integrand, str) else integrand
        self._dim = 1
        self._cells = 1000
        self._n_sampl = 200
        self._n_bin = 8
        self._ev_per_bin = 25
        self._opt_drive = 2
        self._opt_rej = 1
        self._max_wt_rej = 1.1
        self._chat = 1
        self._rng: Any = None
        self._workers = 0
        self._executor = "threads"
        self._width = 0
        self._foam: Foam | None = None

    # -- ROOT's object protocol ---------------------------------------------------------

    def ClassName(self) -> str:
        """``TObject::ClassName``."""
        return self.classname

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._name

    def SetName(self, name: Any) -> None:
        self._name = str(name)

    def GetVersion(self) -> str:
        """ROOT's FOAM prints its version; this answers the one it behaves as."""
        return "1.02M (PyFoam)"

    # -- the settings -------------------------------------------------------------------

    def SetkDim(self, dim: int) -> None:
        """How many dimensions are sampled — ROOT's one mandatory setting."""
        self._dim = int(dim)

    def SetnCells(self, cells: int) -> None:
        self._cells = int(cells)

    def SetnSampl(self, sampl: int) -> None:
        """How many samples each cell is explored with."""
        self._n_sampl = int(sampl)

    def SetnBin(self, bins: int) -> None:
        """The cut histograms' bins per edge."""
        self._n_bin = int(bins)

    def SetEvPerBin(self, events: int) -> None:
        """How many effective events a bin is allowed before exploration stops early."""
        self._ev_per_bin = int(events)

    def SetOptDrive(self, option: int) -> None:
        """Which driving weight: 1 to reduce the variance, 2 the maximum weight."""
        self._opt_drive = int(option)

    def SetOptRej(self, option: int) -> None:
        """Rejection mode: 1 samples by rejection and is the default, 0 weights events."""
        self._opt_rej = int(option)

    def SetMaxWtRej(self, weight: float) -> None:
        self._max_wt_rej = float(weight)

    def SetChat(self, chat: int) -> None:
        """ROOT's verbosity switch: 0 quiet, 1 the banners, 2 the banners and the cells."""
        self._chat = int(chat)

    def SetRho(self, rho: Any) -> None:
        """The integrand — ``TFoamIntegrand`` answers ``Density(ndim, x)``.

        ``foam_demo.C`` passes a ``TFoamIntegrand*`` here, so an object is
        the integrand. ROOT's older tutorials pass a plain function through
        ``SetRho(void*)``; a callable is taken for that.
        """
        self._integrand = rho

    def SetPseRan(self, random: Any) -> None:
        """The generator events are drawn from: ROOT's ``TRandom``, or PyFoam's ``TRandom3``."""
        self._rng = random

    # -- PyFoam's extensions -------------------------------------------------------------

    def SetWorkers(self, workers: int) -> None:
        """How many cells a build round cuts at once; 0 for ROOT's serial, one-at-a-time build."""
        self._workers = int(workers)

    def SetExecutor(self, executor: str) -> None:
        """What a parallel build explores on: ``"threads"`` or ``"processes"``."""
        self._executor = str(executor)

    def SetWidth(self, width: int) -> None:
        """How many cells one parallel round cuts at once; 0 for one round per worker."""
        self._width = int(width)

    # -- the foam -----------------------------------------------------------------------

    def Initialize(self, random: Any = None, integrand: Any = None) -> None:
        """``Initialize``: build the foam, as ROOT's does, from what was set.

        A generator and an integrand handed here override ``SetPseRan`` and
        ``SetRho``, as ROOT's own signature allows. Without a generator
        ROOT's prints an error and builds nothing; this refuses instead.
        """
        if random is not None:
            self._rng = random
        if integrand is not None:
            self._integrand = integrand
        if self._rng is None:
            raise ValueError(
                "TFoam::Initialize needs a random generator to draw from; pass one to "
                "SetPseRan, as in SetPseRan(TRandom3())."
            )
        if self._integrand is None:
            raise ValueError(
                "TFoam::Initialize needs a TFoamIntegrand to sample; pass one to SetRho."
            )
        if hasattr(self._integrand, "DensityBatch"):
            density: Any = _BatchedWrap(self._integrand)
        elif hasattr(self._integrand, "Density") or callable(self._integrand):
            density = _DensityWrap(self._integrand)
        else:
            raise ValueError(
                f"{self._integrand!r} is not a density PyFoam can evaluate; it must answer "
                "Density(ndim, x) as ROOT's TFoamIntegrand does, DensityBatch(points) as a "
                "vectorised one does, or be callable on one point."
            )
        self._foam = Foam(
            density,
            self._dim,
            _as_random(self._rng),
            n_cells=self._cells,
            n_sampl=self._n_sampl,
            n_bin=self._n_bin,
            ev_per_bin=self._ev_per_bin,
            opt_drive=self._opt_drive,
            opt_rej=self._opt_rej,
            max_wt_rej=self._max_wt_rej,
            chat_level=self._chat,
            workers=self._workers,
            executor=self._executor,
            width=self._width,
        )
        self._foam.initialize()

    def MakeEvent(self) -> None:
        """``MakeEvent``: the next event, read back with ``GetMCvect`` and ``GetMCwt``."""
        self._foam_or_refusal().make_event()

    def MakeEvents(self, count: int) -> tuple[Any, Any]:
        """The next ``count`` events and weights, a batch at once.

        The distribution is ``MakeEvent``'s; only the order of the draws in
        the generator's stream differs, so a stream that must stay ROOT's
        should keep to ``MakeEvent``.
        """
        return self._foam_or_refusal().make_events(int(count))

    def GetMCvect(self, into: Any = None) -> Any:
        """ROOT fills a C array of ``kDim`` doubles; the vector is returned as well."""
        vector = self._foam_or_refusal().mc_vect
        if into is not None:
            for index, value in enumerate(vector):
                into[index] = float(value)
        return vector

    def GetX(self, into: Any = None) -> Any:
        """``GetX`` is ``GetMCvect`` under the name the header's older tutorials use."""
        return self.GetMCvect(into)

    def GetMCwt(self) -> float:
        """The weight of the event ``MakeEvent`` last made."""
        return float(self._foam_or_refusal().mc_wt)

    def GetPrimary(self) -> float:
        """``GetPrimary``: the primary total integral."""
        return self._foam_or_refusal().get_primary()

    def GetIntegMC(self) -> tuple[float, float]:
        """``GetIntegMC``: the Monte-Carlo integral of the events made, and its error."""
        return self._foam_or_refusal().get_integ_mc()

    def Finalize(self) -> tuple[float, float]:
        """``Finalize``: the Monte-Carlo integral and its error, as ``GetIntegMC`` gives them."""
        return self.GetIntegMC()

    def GetWtParams(self) -> tuple[float, float, float, float]:
        """The event count, the mean weight, the largest weight and their spread."""
        return self._foam_or_refusal().get_wt_params()

    def GetnCalls(self) -> int:
        """How many times the density has been evaluated."""
        return int(self._foam_or_refusal().n_calls)

    def GetNCells(self) -> int:
        """How many cells the foam was asked for, as ROOT's getter reports."""
        return self._cells

    def _foam_or_refusal(self) -> Foam:
        if self._foam is None:
            raise ValueError(
                "TFoam has no foam yet; call Initialize() before asking it for events."
            )
        return self._foam


class _BatchedWrap:
    """An integrand that answers ``DensityBatch`` as the density the engine wants."""

    __slots__ = ("_integrand",)

    def __init__(self, integrand: Any) -> None:
        self._integrand = integrand

    def __call__(self, points: Any) -> Any:
        return np.asarray(self._integrand.DensityBatch(points), dtype=np.float64)


class _DensityWrap:
    """A point-by-point ``TFoamIntegrand`` as the vectorised density the engine wants.

    Each call is one Python loop over the points, which is what ROOT's own
    per-point virtual call costs; the batching around it is still the
    engine's, so an exploration or a batch of events is one call here rather
    than thousands. An integrand that can evaluate its own points at once
    should answer ``DensityBatch`` and will be used directly instead.
    """

    __slots__ = ("_density",)

    def __init__(self, integrand: Any) -> None:
        self._density = getattr(integrand, "Density", integrand)

    def __call__(self, points: Any) -> Any:
        density = self._density
        ndim = int(points.shape[1])
        return np.array([float(density(ndim, point)) for point in points])
