"""``TUnuran``: random numbers of a distribution, by one of UNU.RAN's methods."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from typing import Any

from ...errors import UnsupportedFeatureError
from ...unuran import SetupError
from ..core.messages import message
from ..core.randoms import gRandom
from ..core.refs import store_many
from . import methods, strings
from .distributions import (
    TUnuranBaseDist,
    TUnuranContDist,
    TUnuranDiscrDist,
    TUnuranEmpDist,
    TUnuranMultiContDist,
)
from .information import information

__all__ = ["TUnuran"]

#: The generators' numbers, which their names end in: UNU.RAN counts them in a program.
COUNT = itertools.count(1)

#: ``unur_distr_get_type``'s numbers: one variable, a sample of one, several, a sample of them,
#: and integers.
CONT, CEMP, CVEC, CVEMP, DISCR = 0x010, 0x011, 0x110, 0x111, 0x020

#: What makes a generator of each kind of distribution given by a function, and by which method
#: where none is named.
KINDS: list[tuple[type, Any, int, str]] = [
    (TUnuranContDist, methods.continuous, CONT, "auto"),
    (TUnuranMultiContDist, methods.multivariate, CVEC, "vnrou"),
    (TUnuranDiscrDist, methods.discrete, DISCR, "auto"),
]


class TUnuran:
    """``TUnuran``: ``Init`` with a distribution and a method, then ``Sample``,
    ``SampleDiscr`` or ``SampleMulti`` a number at a time.

    A distribution the method cannot do is said so on ``stderr`` and ``Init`` gives false, as in
    ROOT; one of UNU.RAN's methods that xrdroot lacks is refused instead.
    """

    def __init__(self, r: Any = None, log: int = 0) -> None:
        self._random, self._log = gRandom if r is None or r == 0 else r, int(log)
        self._engine: Callable[[], Any] | None = None
        self._method, self._id, self._type, self._dim = "", "", -1, 0
        self._dist: Any = None

    def Init(self, distribution: Any, method: Any = None) -> bool:
        """``Init(distribution, method)``: a distribution object, or both as strings."""
        if not isinstance(distribution, TUnuranBaseDist):
            return self._standard(str(distribution), str(method or "auto"))
        make, kind, name = self._chosen(distribution, method)
        self._method = name
        return self._made(distribution.Clone(), lambda: strings.method(name), make, kind,
                          getattr(distribution, "NDim", lambda: 1)())  # fmt: skip

    def _chosen(self, distribution: Any, method: Any) -> tuple[Any, int, str]:
        """What makes a generator of such a distribution, its kind, and its method's name."""
        for cls, make, kind, name in KINDS:
            if isinstance(distribution, cls):
                return make, kind, str(method or name)
        if not isinstance(distribution, TUnuranEmpDist):
            raise UnsupportedFeatureError(
                "TUnuran makes numbers of UNU.RAN's own kinds of distribution, and a class that "
                "only derives from TUnuranBaseDist is none of them; use TUnuranContDist, "
                "TUnuranMultiContDist, TUnuranDiscrDist or TUnuranEmpDist."
            )
        if distribution.IsBinned():  # whatever is asked for, there being only one way
            return methods.empirical, CEMP, "hist"
        if distribution.NDim() > 1:
            return methods.empirical, CVEMP, "vempk"
        return methods.empirical, CEMP, str(method or "empk")

    def _standard(self, distribution: str, method: str) -> bool:
        """``Init("normal(0,1)", "method=tdr")``: UNU.RAN's strings. ``MethodName`` is that of a
        distribution object only, and empty after this."""
        self._method = ""
        try:
            found = strings.described(distribution)
        except SetupError as wrong:
            return self._failed("Cannot create generator object", wrong)
        return self._made(found, lambda: strings.method(method), methods.standard,
                          DISCR if found.discrete else CONT, 1)  # fmt: skip

    def _made(
        self, dist: Any, method: Callable[[], strings.Method], make: Any, kind: int, dim: int
    ) -> bool:
        """Set the generator up, or say why not and keep the one there was, if any."""
        try:
            chosen = method()
            engine = make(dist, chosen, self._random.Rndm)
        except SetupError as wrong:
            return self._failed("initializing Unuran: condition for method violated", wrong)
        self._engine, self._dist, self._type, self._dim = engine, dist, kind, dim
        name = {"auto": "tdr" if kind == CONT else "dgt"}.get(chosen.name, chosen.name)
        if name == "dgt" and isinstance(dist, TUnuranDiscrDist) and not dist.ProbVec():
            name = "dari" if chosen.name == "auto" else name
        self._id = f"{name.upper()}.{next(COUNT):03d}"
        return True

    def _failed(self, what: str, wrong: SetupError) -> bool:
        message("Error", "Init", "%s: %s", what, str(wrong))
        return False

    def InitPoisson(self, mu: float, method: Any = "dstd") -> bool:
        """``InitPoisson(mu)``: Poisson numbers of one mean, by ``SampleDiscr``."""
        return self._predefined(f"poisson({float(mu)!r})", str(method))

    def InitBinomial(self, ntot: int, prob: float, method: Any = "dstd") -> bool:
        """``InitBinomial(ntot, prob)``: how many of ``ntot`` happen, each as probable."""
        return self._predefined(f"binomial({int(ntot)},{float(prob)!r})", str(method))

    def _predefined(self, distribution: str, method: str) -> bool:
        made = self._standard(distribution, method)
        self._method = method
        return made

    def ReInitDiscrDist(self, npar: int, params: Any) -> bool:
        """``ReInitDiscrDist(n, p)``: the same Poisson or binomial with other parameters."""
        if not isinstance(self._dist, strings.Described) or not self._dist.discrete:
            return False
        given = ",".join(repr(float(params[i])) for i in range(int(npar)))
        return self._predefined(f"{self._dist.name}({given})", self._method or "dstd")

    def Sample(self) -> float:
        """``Sample()``: a number of a distribution of one variable."""
        return float(self._drawn())

    def SampleDiscr(self) -> int:
        """``SampleDiscr()``: an integer."""
        return int(self._drawn())

    def SampleMulti(self, x: Any) -> bool:
        """``SampleMulti(x)``: a point, into an array of as many as there are variables."""
        if self._engine is None:
            return False
        point = self._drawn()
        store_many(x, point if isinstance(point, list) else [point])
        return True

    def _drawn(self) -> Any:
        if self._engine is None:
            raise UnsupportedFeatureError(
                "TUnuran has no generator to sample, as no Init has succeeded; ROOT reads through "
                "a null pointer here. Call Init, and look at what it returns."
            )
        return self._engine()

    def SetRandom(self, r: Any) -> None:
        """``SetRandom(r)``: where the next ``Init``'s generator gets its uniform numbers."""
        self._random = r

    def GetRandom(self) -> Any:
        return self._random

    def SetSeed(self, seed: int) -> None:
        self._random.SetSeed(int(seed))

    def SetLogLevel(self, iflag: int = 1) -> bool:
        """``SetLogLevel(level)``: kept; there is no log of the set-up beside its errors."""
        self._log = int(iflag)
        return True

    def SetLogStream(self) -> bool:
        return False

    def MethodName(self) -> str:
        """``MethodName()``: the method as it was asked for, its settings too."""
        return self._method

    def GetGenId(self) -> str:
        """``GetGenId()``: the method's name and the generator's number, ``TDR.002``."""
        return self._id

    def GetDimension(self) -> int:
        return self._dim

    def GetDistType(self) -> int:
        return self._type

    def IsDistCont(self) -> bool:
        return self._type == CONT

    def IsDistMultiCont(self) -> bool:
        return self._type == CVEC

    def IsDistDiscrete(self) -> bool:
        return self._type == DISCR

    def IsDistEmpirical(self) -> bool:
        return self._type in (CEMP, CVEMP)

    def GetInfo(self, extended: bool = False) -> str:
        """``GetInfo()``: the generator described, under UNU.RAN's headings. ``extended`` asks
        UNU.RAN for hints on the method's settings as well, which are its own and not given."""
        return "" if self._engine is None else information(self._id, self._dist, self._engine)
