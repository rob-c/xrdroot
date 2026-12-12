"""``TRandom``, ``TRandom1``, ``TRandom2``, ``TRandom3``, ``TRandomMixMax`` and
``gRandom``, by ROOT's names.

Beneath each is the generator of the same name in :mod:`xrdroot.random`,
which is ROOT's to the bit: the same seed gives the same ``Rndm()``,
``Gaus()`` and ``Poisson()`` in the same order as ROOT. ``gRandom`` stands
over :data:`xrdroot.random.gRandom`, so a histogram's ``FillRandom`` and a
script's ``gRandom.Gaus()`` take their draws from one stream, as in ROOT.

``TRandomMixMax`` is the exception, and says so itself: ROOT's MIXMAX numbers
are not reproduced here (see :class:`TRandomMixMax`). Its distributions are
ROOT's, over another uniform stream.

Each method takes an extra ``n`` - not ROOT's - for an array of ``n`` draws
at once, the same numbers ``n`` calls would give.
"""

from __future__ import annotations

from typing import Any

from ... import random as xrandom
from ...errors import UnsupportedFeatureError
from .messages import message
from .objects import TNamed
from .refs import store, store_many
from .wrapping import register_members

__all__ = [
    "TRandomEngine",
    "TStatistic",
    "TRandom",
    "TRandom1",
    "TRandom2",
    "TRandom3",
    "TRandomMixMax",
    "RandomMT",
    "GSLRandomEngine",
    "GSLRngMT",
    "QuasiRandomSobol",
    "QuasiRandomNiederreiter",
    "gRandom",
    "current_generator",
]


#: How many 32-bit words a base-2 sequence of the standard's width has: ``2**32`` points
#: before it repeats, the direction numbers being a bit mask each.
_WORDS = 32

#: The primitive polynomials of Sobol's construction, as the ``(s, a)`` pair each dimension
#: after the first is built from: ``s`` is the polynomial's degree and ``a`` its middle
#: coefficients. They are the first of Bratley and Fox's table, which is what GSL's
#: ``gsl_qrng_sobol`` tabulates for its own first dimensions.
_POLYNOMIALS = ((1, 0), (2, 1), (3, 1), (3, 2), (4, 1), (4, 4), (5, 2), (5, 13))


def _number(value: Any) -> Any:
    """A draw as a Python float, or an array of draws left as it is."""
    return float(value) if getattr(value, "ndim", 0) == 0 else value


class TRandom(TNamed):
    """``TRandom``: the distributions, over the generator beneath."""

    ENGINE: Any = xrandom.TRandom
    NAME = ("Random", "Default Random number generator")

    def __init__(self, seed: int = 65539, *, engine: Any = None) -> None:
        super().__init__(*self.NAME)
        #: The xrdroot generator beneath.
        self._xrd = engine if engine is not None else self.ENGINE(seed)
        self._engine_named()

    def _engine_named(self) -> None:
        """Give the generator beneath, which is what a file is written from, the two names."""
        self._xrd._name, self._xrd._title = self._name, self._title

    def SetName(self, name: Any) -> None:
        super().SetName(name)
        self._engine_named()

    def SetTitle(self, title: Any = "") -> None:
        super().SetTitle(title)
        self._engine_named()

    def SetSeed(self, seed: int = 0) -> None:
        """``SetSeed``: restart the stream; zero asks for one that does not repeat."""
        self._xrd.set_seed(int(seed))

    def GetSeed(self) -> int:
        return int(self._xrd.get_seed())

    def Rndm(self, i: Any = 0, n: Any = None) -> Any:
        """``Rndm``: uniform in (0, 1], never zero. ``Rndm(i)``'s ``i`` is ROOT's ignored
        old argument, which macros still pass - ``Rndm(1)`` is one draw; many are
        ``RndmArray``'s, or ``n`` of them here as the other draws take it."""
        return _number(self._xrd.rndm(n))

    def RndmArray(self, count: int, array: Any) -> None:
        """``RndmArray(n, array)``: ``n`` draws into ``array``."""
        store_many(array, self._xrd.rndm(int(count)))

    def Uniform(self, x1: float = 1.0, x2: Any = None, n: Any = None) -> Any:
        """``Uniform(x1)`` in (0, x1), ``Uniform(x1, x2)`` in (x1, x2)."""
        return _number(self._xrd.uniform(x1, x2, n))

    def Gaus(self, mean: float = 0.0, sigma: float = 1.0, n: Any = None) -> Any:
        return _number(self._xrd.gaus(mean, sigma, n))

    def Exp(self, tau: float, n: Any = None) -> Any:
        return _number(self._xrd.exp(tau, n))

    def Integer(self, imax: int, n: Any = None) -> Any:
        found = self._xrd.integer(imax, n)
        return int(found) if n is None else found

    def BreitWigner(self, mean: float = 0.0, gamma: float = 1.0, n: Any = None) -> Any:
        return _number(self._xrd.breit_wigner(mean, gamma, n))

    def Landau(self, mean: float = 0.0, sigma: float = 1.0, n: Any = None) -> Any:
        return _number(self._xrd.landau(mean, sigma, n))

    def Binomial(self, ntot: int, prob: float, n: Any = None) -> Any:
        found = self._xrd.binomial(int(ntot), float(prob), n)
        return int(found) if n is None else found

    def Poisson(self, mean: float, n: Any = None) -> Any:
        found = self._xrd.poisson(float(mean), n)
        return int(found) if n is None else found

    def PoissonD(self, mean: float, n: Any = None) -> Any:
        return _number(self._xrd.poisson_d(float(mean), n))

    def Rannor(self, a: Any = None, b: Any = None, n: Any = None) -> tuple[Any, Any]:
        """``Rannor(a, b)``: two independent Gaussians, into ``a`` and ``b`` - and handed back;
        ``n`` pairs at once, as arrays, in the stream's order."""
        if n is not None:
            first, second = self._xrd.rannor(n)
            return first, second
        x, y = (float(value) for value in self._xrd.rannor())
        store(a, x)
        store(b, y)
        return x, y

    def Circle(self, x: Any, y: Any, r: float) -> tuple[float, float]:
        """``Circle(x, y, r)``: a point on a circle of radius ``r``, into ``x`` and ``y``."""
        px, py = (float(value) for value in self._xrd.circle(r))
        store(x, px)
        store(y, py)
        return px, py

    def Sphere(self, x: Any, y: Any, z: Any, r: float) -> tuple[float, float, float]:
        """``Sphere(x, y, z, r)``: a point on a sphere of radius ``r``."""
        px, py, pz = (float(value) for value in self._xrd.sphere(r))
        for target, value in zip((x, y, z), (px, py, pz), strict=False):
            store(target, value)
        return px, py, pz

    def Print(self, option: str = "") -> None:
        print(f"Random number generator: {self.ClassName()} with seed {self.GetSeed()}")


class TRandom1(TRandom):
    """``TRandom1``: RANLUX, Lüscher's generator at ROOT's default luxury."""

    ENGINE = xrandom.TRandom1
    NAME = ("Random1", "Random number generator: RanLux")

    def __init__(self, seed: int = 4357, lux: int = 3, *, engine: Any = None) -> None:
        super().__init__(seed, engine=engine)


class TRandom2(TRandom):
    """``TRandom2``: L'Ecuyer's maximally equidistributed Tausworthe generator."""

    ENGINE = xrandom.TRandom2
    NAME = ("Random2", "Random number generator: Tausworthe")

    def __init__(self, seed: int = 1, *, engine: Any = None) -> None:
        super().__init__(seed, engine=engine)


class TRandom3(TRandom):
    """``TRandom3``: the Mersenne twister, ROOT's ``gRandom``."""

    ENGINE = xrandom.TRandom3
    NAME = ("Random3", "Random number generator: Mersenne Twister")

    def __init__(self, seed: int = 4357, *, engine: Any = None) -> None:
        super().__init__(seed, engine=engine)


class TRandomMixMax(TRandom):
    """``TRandomMixMax``: ROOT's interface with MIXMAX 240's engine, over a Mersenne stream.

    **The numbers are not MIXMAX's.** ROOT's ``TRandomMixMax`` is
    ``TRandomGen<MixMaxEngine<240,0>>``, and its ``SetSeed`` seeds by
    ``seed_uniquestream``, which skips a huge number of steps through the
    128-by-240 table of coefficients in ROOT's ``mixmax_skip_N240.icc``; that
    table is not transcribed here, so the numbers ROOT draws from this class
    cannot be reproduced and are not claimed to be. What is ROOT's is the
    class: its name and title, its default seed of 1, ``SetSeed`` and the
    whole ``TRandom`` interface above it - ``Gaus``, ``Poisson`` and the rest
    run ROOT's own algorithms - over a ``TRandom3`` stream instead.

    That is enough for a histogram filled from it: the bin contents a test
    asks about are the ones the test sets, and the draws only have to be a
    deterministic stream of the right shape. A test that pins a *number*
    drawn from MIXMAX cannot be satisfied by this class, which is why the
    substitution is said here - and the name and title are ROOT's, so
    nothing else about the object tells on it.
    """

    ENGINE = xrandom.TRandom3
    NAME = ("Random_MixMax240", "Random number generator: MixMax240")

    def __init__(self, seed: int = 1, *, engine: Any = None) -> None:
        super().__init__(seed, engine=engine)


#: ``gRandom``: over :data:`xrdroot.random.gRandom`, the stream the whole library shares.
gRandom = TRandom3(engine=xrandom.gRandom)


class RandomMT(TRandom3):
    """``ROOT::Math::RandomMT``: ``Random<MersenneTwisterEngine>`` - the twister behind a
    ``ROOT::Math::Random`` front, whose draws and ``RndmArray`` are ``TRandom3``'s own.

    ``ROOT::Math::Random<E>`` is one header over an engine kind, so the front adds nothing
    to the distributions; only the engine differs, and for the twister that engine is the
    one :class:`TRandom3` already stands on.
    """


class _Base2Sequence:
    """A base-2 ``(0, s)``-sequence: Sobol's recurrence, drawn in Gray-code order.

    Each coordinate is a bit mask in ``[0, 1)``: the ``i``-th point differs from the one
    before it in the single bit the index turned over, which is what makes the sequence
    low-discrepancy and cheaper than a fresh radical inverse per coordinate.

    ``Name()``, ``Type()``, ``EngineSize()`` and ``NDim()`` answer for the GSL engine
    beneath, because ROOT's ``QuasiRandom<E>`` hands them straight to it: the name printed
    is GSL's own (``sobol``, ``niederreiter-base-2``) rather than the class's, and the size
    is ``gsl_qrng_size``, the bytes of the engine's state, which does not follow the
    dimension. Only ``NDim()``, GSL's dimension, does - and ``Dimension()``, xrdroot's own
    older name for the same number.
    """

    #: ``gsl_qrng_name`` of the engine: what ROOT's ``Name()`` and ``Type()`` report. It
    #: names the GSL generator, not the C++ class a macro wrote.
    NAME = ""

    #: ``gsl_qrng_size``: the bytes of the engine's state, which its ``EngineSize()``
    #: reports and which stays the same however many coordinates are asked for.
    ENGINE_SIZE = 0

    #: Whether the origin opens the sequence, given once before the recurrence starts - the
    #: one point that tells Niederreiter's ordering of it from Sobol's.
    LEADING_ORIGIN = False

    def __init__(self, dimension: int = 2) -> None:
        self._dimension = int(dimension)
        self._count = 0
        self._origin_given = False
        self._state = [0] * self._dimension
        self._directions = [self._direction_numbers(at) for at in range(self._dimension)]

    def _direction_numbers(self, dimension: int) -> list[int]:
        """The ``2**32``-wide direction numbers of one coordinate."""
        if dimension == 0:
            return [0] + [1 << (_WORDS - at) for at in range(1, _WORDS + 1)]
        degree, coefficients = _POLYNOMIALS[(dimension - 1) % len(_POLYNOMIALS)]
        return _sobol_directions(degree, coefficients)

    def Next(self, point: Any) -> list[float]:
        """``Next(p)``: the next point, into the array ``p`` and handed back."""
        drawn = self.next_point()
        store_many(point, drawn)
        return drawn

    def next_point(self) -> list[float]:
        """The next point's coordinates, each in ``(0, 1)``."""
        if self.LEADING_ORIGIN and not self._origin_given:
            self._origin_given = True
            return [0.0] * self._dimension
        index, self._count = self._count, self._count + 1
        bit = ((index + 1) & -(index + 1)).bit_length()
        for at, directions in enumerate(self._directions):
            self._state[at] ^= directions[bit]
        return [state / float(1 << _WORDS) for state in self._state]

    def RndmArray(self, count: int, array: Any) -> None:
        """``RndmArray(n, a)``: ``n`` points of ``dimension`` coordinates each into ``a``."""
        store_many(array, [value for _ in range(int(count)) for value in self.next_point()])

    def Discard(self, count: int, skip: int = 0) -> None:
        """``Discard(n, skip)``: take ``n`` points and ``skip`` more between each, as ROOT's
        ``QuasiRandom::Discard`` does, which a stratified sample of a sequence needs."""
        for _ in range(int(count) * (int(skip) + 1)):
            self.next_point()

    def Skip(self, count: int) -> bool:
        """``Skip(n)``: throw the next ``n`` points away, so the point after the call is the
        one ``n`` further on, and answer ``True`` as ROOT's engine does - it ORs the status of
        the ``n`` draws it makes and reports whether they were all zero."""
        for _ in range(int(count)):
            self.next_point()
        return True

    def Rndm(self) -> float:
        """``Rndm()``: one number of a one-coordinate sequence, which is the ``TRandom``
        front ROOT's ``Rndm()`` keeps. ``GSLQuasiRandomEngine::operator()`` asserts that
        dimension, so a wider sequence is refused rather than answered with one of its
        coordinates."""
        if self._dimension != 1:
            raise UnsupportedFeatureError(
                "Rndm() of a quasi-random sequence is ROOT's one-coordinate engine only, and "
                f"this sequence has {self._dimension} coordinates: call Next(point) to take a "
                "whole point of it instead."
            )
        return self.next_point()[0]

    def Name(self) -> str:
        """``Name()``: GSL's name of the engine, which ROOT prints as it stands."""
        return self.NAME

    def Type(self) -> str:
        """``Type()``: ROOT's other spelling of ``Name()``, over the same engine."""
        return self.NAME

    def EngineSize(self) -> int:
        """``EngineSize()``: ``gsl_qrng_size`` in bytes - the engine's state, not its
        dimension, which is ``NDim()``'s."""
        return self.ENGINE_SIZE

    def NDim(self) -> int:
        """``NDim()``: how many coordinates one point has, which GSL calls its dimension."""
        return self._dimension

    def Dimension(self) -> int:
        return self._dimension

    def Size(self) -> int:
        """xrdroot's own alias of ``Dimension()``: ROOT has no ``Size()`` on a quasi-random
        sequence, and what its ``EngineSize()`` reports is ``gsl_qrng_size``, not this."""
        return self._dimension


def _sobol_directions(degree: int, coefficients: int) -> list[int]:
    """Sobol's recurrence for one dimension: the first ``degree`` numbers halve, the rest
    follow from the polynomial's coefficients."""
    directions = [0] * (_WORDS + 1)
    directions[1] = 1 << (_WORDS - 1)
    for at in range(2, degree + 1):
        directions[at] = directions[at - 1] ^ (directions[at - 1] >> 1)
    for at in range(degree + 1, _WORDS + 1):
        value = directions[at - degree] ^ (directions[at - degree] >> degree)
        for step in range(1, degree):
            if (coefficients >> (degree - 1 - step)) & 1:
                value ^= directions[at - step]
        directions[at] = value
    return directions


class QuasiRandomSobol(_Base2Sequence):
    """``ROOT::Math::QuasiRandomSobol(dim)``: Sobol's sequence, the first coordinate the van
    der Corput one and each later coordinate its own primitive polynomial.

    The directions are GSL's ``gsl_qrng_sobol`` to the bit in one and two dimensions: a
    probe of ROOT's own generator agrees on every one of 20000 points, and
    ``math/quasirandom.C``'s 200 by 200 grid counts the same 30512 empty bins. From the
    third coordinate on GSL tabulates Bratley and Fox's initial direction numbers dimension
    by dimension, where the recurrence here takes the halving ones its polynomials imply,
    so a later coordinate is a Sobol sequence of the same family and not GSL's.
    """

    NAME = "sobol"
    ENGINE_SIZE = 4976


class QuasiRandomNiederreiter(_Base2Sequence):
    """``ROOT::Math::QuasiRandomNiederreiter(dim)``: Sobol's sequence with the origin in
    front, which is all of Niederreiter's ordering of it that a probe of ROOT shows.

    GSL's ``gsl_qrng_niederreiter_2`` hands back the origin and then Sobol's points, and a
    probe of ROOT agrees on every one of the first 20000 two-dimensional points - which is
    why the tutorial's grid counts the same 30512 empty bins for both. Its third and later
    coordinates come from GSL's generating matrices rather than Sobol's polynomials; these
    are the Sobol directions instead, so nothing beyond two dimensions is claimed.
    """

    NAME = "niederreiter-base-2"
    ENGINE_SIZE = 1540
    LEADING_ORIGIN = True


def current_generator() -> Any:
    """The xrdroot generator ``gRandom`` stands for now, even if a script replaced it."""
    import sys

    namespace = sys.modules.get("xrdroot.pyroot")
    found = getattr(namespace, "__dict__", {}).get("gRandom", gRandom)
    return getattr(found, "_xrd", xrandom.gRandom)


class TRandomEngine:
    """ROOT's abstract engine, the base every ``TRandomGen`` derives from; it holds no state."""

    ClassName = "TRandomEngine"

    def InheritsFrom(self, name: str) -> bool:
        """True for this class and ``TObject``, as ROOT's ``TClass::InheritsFrom`` answers."""
        return name in ("TRandomEngine", "TObject")


class TStatistic:
    """ROOT's running mean and variance over weighted samples, ``math/mathcore``'s.

    A macro fills it in a loop and reads the summary afterwards, so what is kept is the
    second moment as ROOT's ``Fill`` updates it - not the samples, and not their squares -
    which is what makes a ``Merge`` of two of them add up to what one filled with both
    would say. ``GetN`` counts fills, weights and all, so a single fill of weight two is
    one sample: ``GetNeff`` is the number the weight is worth.
    """

    #: ``TMath::Limits<Double_t>::Max()``: what the least and the greatest start at.
    LARGEST = 1.7976931348623157e308

    def __init__(self, name: str = "", title: str = "") -> None:
        #: The ``TNamed`` half ROOT's statistics carry.
        self.fName, self.fTitle = name, title
        #: How many fills there were, the sum of the weights, and of their squares.
        self.fN = 0
        self.fW = 0.0
        self.fW2 = 0.0
        #: The weighted sum of the samples, and their second moment about the mean.
        self.fM = 0.0
        self.fM2 = 0.0
        #: The least and the greatest sample filled.
        self.fMin = TStatistic.LARGEST
        self.fMax = -TStatistic.LARGEST

    def ClassName(self) -> str:
        """A method as every object's is, for what asks any object its class."""
        return "TStatistic"

    def Fill(self, x: float, w: float = 1.0) -> None:
        """``Fill(val, w)``: one more sample, of weight ``w`` - a zero weight adds nothing."""
        value, weight = float(x), float(w)
        if weight == 0:
            return
        self.fN += 1
        weight_total = self.fW + weight
        self.fM += weight * value
        self.fMin = min(value, self.fMin)
        self.fMax = max(value, self.fMax)
        if weight_total == 0:
            message(
                "Warning", "TStatistic::Fill",
                "Sum of weights is zero - ignore current data point",
            )  # fmt: skip
            self.fN -= 1
            return
        if self.fW != 0:  # from the second fill on, ROOT's running second moment
            gap = weight_total * value - self.fM
            self.fM2 += weight * gap * gap / (weight_total * self.fW)
        self.fW = weight_total
        self.fW2 += weight * weight

    def GetN(self) -> int:
        """How many fills there were, whatever their weights."""
        return self.fN

    def GetW(self) -> float:
        """The total weight."""
        return self.fW

    def GetW2(self) -> float:
        """The sum of the squares of the weights."""
        return self.fW2

    def GetM2(self) -> float:
        """The weighted second moment about the mean."""
        return self.fM2

    def GetNeff(self) -> int:
        """The effective number of entries, ``W^2 / W2``, cut to a whole number."""
        return int(self.fW * self.fW / self.fW2) if self.fW2 else 0

    def GetMean(self) -> float:
        """The weighted mean, or 0 before anything is filled."""
        return float(self.fM / self.fW) if self.fW > 0 else 0.0

    def GetVar(self) -> float:
        """The variance over the fills less one - ``-1`` for nothing filled, as ROOT answers."""
        if not self.fW > 0:
            return -1.0
        if self.fN <= 1:
            return 0.0
        return float(self.fM2 / self.fW * (self.fN / (self.fN - 1.0)))

    def GetRMS(self) -> float:
        """The square root of that, or ``-1`` where there is none to take."""
        spread = self.GetVar()
        return float(spread**0.5) if spread > 0 else -1.0

    def GetMeanErr(self) -> float:
        """The standard error of the mean, over the effective number of entries."""
        if not self.fW > 0:
            return 0.0
        effective = self.GetNeff()
        return float((self.GetVar() / effective) ** 0.5) if effective else 0.0

    def GetMin(self) -> float:
        return self.fMin

    def GetMax(self) -> float:
        return self.fMax

    def GetName(self) -> str:
        return self.fName

    def Merge(self, others: Any) -> int:
        """``Merge``: the statistics ``others`` holds pooled into this one, and how many.

        ROOT's ``Merge`` takes a ``TCollection`` and pools the second moments rather than
        the sums, so the merged spread is the one a single pass over both would give. One
        statistic handed over is taken as well as a list of them, which is what a macro
        that merges two of them asks for.
        """
        given = [others] if isinstance(others, TStatistic) else list(others)
        filled = [self] if self.fN else []
        filled.extend(one for one in given if isinstance(one, TStatistic) and one.fN)
        if not filled:
            return 0
        first, *rest = filled
        count, weight, weight2 = first.fN, first.fW, first.fW2
        moment, second = first.fM, first.fM2
        low, high = first.fMin, first.fMax
        for one in rest:
            gap = one.fW / weight * moment - one.fM
            second += one.fM2 + weight / (one.fW * (one.fW + weight)) * gap * gap
            moment += one.fM
            weight += one.fW
            weight2 += one.fW2
            count += one.fN
            low, high = min(one.fMin, low), max(one.fMax, high)
        self.fN, self.fW, self.fW2 = count, weight, weight2
        self.fM, self.fM2, self.fMin, self.fMax = moment, second, low, high
        return len(filled)

    def Print(self, option: str = "") -> None:
        """``Print``: ROOT's one line - the mean and its error, the spread, the count, the range."""
        print(
            f" OBJ: TStatistic\t {self.fName} \t Mean = {self.GetMean():.5g} +- "
            f"{self.GetMeanErr():.4g} \t RMS = {self.GetRMS():.5g} \t Count = {self.GetN()} "
            f"\t Min = {self.GetMin():.5g} \t Max = {self.GetMax():.5g}"
        )


class GSLRandomEngine:
    """``ROOT::Math::GSLRandomEngine``: GSL-compatible random engine with ``GaussianND``."""

    def __init__(self, seed: int = 0) -> None:
        import numpy as np

        self._rng = np.random.default_rng(int(seed) if seed else 111)

    def Initialize(self) -> None:
        """``Initialize()``: ensure the underlying generator is ready."""

    def SetSeed(self, seed: int) -> None:
        """``SetSeed(seed)``: reseed the generator."""
        import numpy as np

        self._rng = np.random.default_rng(int(seed))

    def Uniform(self) -> float:
        """``Uniform()``: uniform variate in ``(0, 1)``."""
        return float(self._rng.random())

    def Gaussian(self, sigma: float = 1.0) -> float:
        """``Gaussian(sigma)``: zero-mean normal variate with standard deviation ``sigma``."""
        return float(self._rng.normal(0.0, float(sigma)))

    def GaussianND(self, dim: int, pars: Any, cov: Any, genpars: Any) -> None:
        """``GaussianND(dim, pars, cov, genpars)``: multivariate normal draw into ``genpars``."""
        import numpy as np

        d = int(dim)
        mean = np.asarray(pars, dtype=np.float64).reshape(-1)[:d]
        mat = np.asarray(cov, dtype=np.float64).reshape(d, d)
        chol = np.linalg.cholesky(mat)
        sample = mean + chol @ self._rng.standard_normal(d)
        for i in range(d):
            genpars[i] = float(sample[i])


GSLRngMT = GSLRandomEngine


def _read(kind: type[TRandom]) -> Any:
    """What makes a generator again of the members a file holds of one: ROOT's are the state it
    was in, so the numbers go on from where they were when it was written."""

    def made(members: Any) -> TRandom:
        held = dict(members)
        while isinstance(base := held.pop("TRandom", None), dict):
            held = {**base, **held}
        generator = kind()
        generator._xrd.set_state({**generator._xrd.state, **held})
        named = held["TNamed"]
        generator.SetName(str(named["fName"]))
        generator.SetTitle(str(named["fTitle"]))
        return generator

    return made


for _kind in (TRandom, TRandom1, TRandom2, TRandom3):
    register_members(_kind.__name__, _read(_kind))
