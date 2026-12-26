"""``ROOT::Math``'s RANLUX++ engines: ``RanluxppEngine`` and its compatibility classes.

Each class is a :class:`TRandomEngine`; the arithmetic is in
:class:`xrdroot.random.Ranluxpp`, with ROOT's defaults and names on top.
"""

from __future__ import annotations

from ... import random as xrandom
from .randoms import TRandomEngine

__all__ = [
    "RanluxppCompatEngineGslRanlxd1",
    "RanluxppCompatEngineGslRanlxd2",
    "RanluxppCompatEngineGslRanlxs0",
    "RanluxppCompatEngineGslRanlxs1",
    "RanluxppCompatEngineGslRanlxs2",
    "RanluxppCompatEngineJamesP3",
    "RanluxppCompatEngineJamesP4",
    "RanluxppCompatEngineLuescherRanlxd1",
    "RanluxppCompatEngineLuescherRanlxd2",
    "RanluxppCompatEngineLuescherRanlxs0",
    "RanluxppCompatEngineLuescherRanlxs1",
    "RanluxppCompatEngineLuescherRanlxs2",
    "RanluxppCompatEngineStdRanlux24",
    "RanluxppCompatEngineStdRanlux48",
    "RanluxppEngine2048",
    "RanluxppEngine24",
]


class _RanluxppEngine(TRandomEngine):
    """One ROOT RANLUX++ engine class; subclasses fix its template arguments."""

    #: Bits a draw carries: 24 for the ranlxs variants, 48 for ranlxd and RANLUX++.
    WIDTH = 48
    #: The exponent of ``A`` in the block multiplier.
    LUXURY = 2048
    #: The standard engines' extra ``u``; zero means the whole 576-bit block.
    PARALLEL = 0
    #: Which seeding routine the engine uses.
    SEEDER = "sibidanov"
    #: Whether GSL's or Lüscher's 48-bit variant complements the seeded bits.
    RANLXD = False
    #: The seed the default constructor uses.
    DEFAULT_SEED = 314159265
    #: What ROOT's static ``Name()`` answers.
    NAME = "RANLUX++"

    def __init__(self, seed: int | None = None) -> None:
        self._xrd = xrandom.Ranluxpp(
            self.DEFAULT_SEED if seed is None else seed,
            width=self.WIDTH,
            luxury=self.LUXURY,
            parallel=self.PARALLEL,
            seeder=self.SEEDER,
            ranlxd=self.RANLXD,
        )

    def Rndm(self) -> float:
        """``Rndm()``: the next draw, over ``2 ** WIDTH``."""
        return float(self._xrd.random())

    def __call__(self) -> float:
        """C++'s non-virtual ``operator()``: the same draw as ``Rndm()``."""
        return self.Rndm()

    def IntRndm(self) -> int:
        """``IntRndm()``: the next ``WIDTH`` bits as an integer."""
        return int(self._xrd.random() * (1 << self.WIDTH))

    def SetSeed(self, seed: int) -> None:
        """``SetSeed(seed)``: restart the stream from ``seed``."""
        self._xrd.set_seed(int(seed))

    def Skip(self, n: int) -> None:
        """``Skip(n)``: advance past ``n`` draws without making them."""
        self._xrd.skip(int(n))

    @classmethod
    def Name(cls) -> str:
        """ROOT's static ``Name()``."""
        return cls.NAME


class RanluxppEngine24(_RanluxppEngine):
    """``RanluxppEngine<24>``: RANLUX++ at the standard's 24-digit luxury block."""

    LUXURY = 24
    ClassName = "RanluxppEngine24"


class RanluxppEngine2048(_RanluxppEngine):
    """``RanluxppEngine<2048>``: ROOT's default RANLUX++."""

    ClassName = "RanluxppEngine2048"


class RanluxppCompatEngineJamesP3(_RanluxppEngine):
    """``RanluxppCompatEngineJames<223>``: James's RANLUX at luxury level 3."""

    WIDTH = 24
    LUXURY = 223
    SEEDER = "james"
    NAME = "RanluxppCompatJames"
    ClassName = "RanluxppCompatEngineJamesP3"


class RanluxppCompatEngineJamesP4(_RanluxppEngine):
    """``RanluxppCompatEngineJames<389>``: James's RANLUX at luxury level 4."""

    WIDTH = 24
    LUXURY = 389
    SEEDER = "james"
    NAME = "RanluxppCompatJames"
    ClassName = "RanluxppCompatEngineJamesP4"


class RanluxppCompatEngineGslRanlxs0(_RanluxppEngine):
    """``RanluxppCompatEngineGslRanlxs<218>``: GSL's ranlxs0."""

    WIDTH = 24
    LUXURY = 218
    SEEDER = "gsl"
    DEFAULT_SEED = 1
    NAME = "RanluxppCompatGslRanlxs"
    ClassName = "RanluxppCompatEngineGslRanlxs0"


class RanluxppCompatEngineGslRanlxs1(_RanluxppEngine):
    """``RanluxppCompatEngineGslRanlxs<404>``: GSL's ranlxs1."""

    WIDTH = 24
    LUXURY = 404
    SEEDER = "gsl"
    DEFAULT_SEED = 1
    NAME = "RanluxppCompatGslRanlxs"
    ClassName = "RanluxppCompatEngineGslRanlxs1"


class RanluxppCompatEngineGslRanlxs2(_RanluxppEngine):
    """``RanluxppCompatEngineGslRanlxs<794>``: GSL's ranlxs2."""

    WIDTH = 24
    LUXURY = 794
    SEEDER = "gsl"
    DEFAULT_SEED = 1
    NAME = "RanluxppCompatGslRanlxs"
    ClassName = "RanluxppCompatEngineGslRanlxs2"


class RanluxppCompatEngineGslRanlxd1(_RanluxppEngine):
    """``RanluxppCompatEngineGslRanlxd<404>``: GSL's ranlxd1."""

    LUXURY = 404
    SEEDER = "gsl"
    RANLXD = True
    DEFAULT_SEED = 1
    NAME = "RanluxppCompatGslRanlxd"
    ClassName = "RanluxppCompatEngineGslRanlxd1"


class RanluxppCompatEngineGslRanlxd2(_RanluxppEngine):
    """``RanluxppCompatEngineGslRanlxd<794>``: GSL's ranlxd2."""

    LUXURY = 794
    SEEDER = "gsl"
    RANLXD = True
    DEFAULT_SEED = 1
    NAME = "RanluxppCompatGslRanlxd"
    ClassName = "RanluxppCompatEngineGslRanlxd2"


class RanluxppCompatEngineLuescherRanlxs0(_RanluxppEngine):
    """``RanluxppCompatEngineLuescherRanlxs<218>``: Lüscher's ranlxs0."""

    WIDTH = 24
    LUXURY = 218
    SEEDER = "luescher"
    NAME = "RanluxppCompatLuescherRanlxs"
    ClassName = "RanluxppCompatEngineLuescherRanlxs0"


class RanluxppCompatEngineLuescherRanlxs1(_RanluxppEngine):
    """``RanluxppCompatEngineLuescherRanlxs<404>``: Lüscher's ranlxs1."""

    WIDTH = 24
    LUXURY = 404
    SEEDER = "luescher"
    NAME = "RanluxppCompatLuescherRanlxs"
    ClassName = "RanluxppCompatEngineLuescherRanlxs1"


class RanluxppCompatEngineLuescherRanlxs2(_RanluxppEngine):
    """``RanluxppCompatEngineLuescherRanlxs<794>``: Lüscher's ranlxs2."""

    WIDTH = 24
    LUXURY = 794
    SEEDER = "luescher"
    NAME = "RanluxppCompatLuescherRanlxs"
    ClassName = "RanluxppCompatEngineLuescherRanlxs2"


class RanluxppCompatEngineLuescherRanlxd1(_RanluxppEngine):
    """``RanluxppCompatEngineLuescherRanlxd<404>``: Lüscher's ranlxd1."""

    LUXURY = 404
    SEEDER = "luescher"
    RANLXD = True
    NAME = "RanluxppCompatLuescherRanlxd"
    ClassName = "RanluxppCompatEngineLuescherRanlxd1"


class RanluxppCompatEngineLuescherRanlxd2(_RanluxppEngine):
    """``RanluxppCompatEngineLuescherRanlxd<794>``: Lüscher's ranlxd2."""

    LUXURY = 794
    SEEDER = "luescher"
    RANLXD = True
    NAME = "RanluxppCompatLuescherRanlxd"
    ClassName = "RanluxppCompatEngineLuescherRanlxd2"


class RanluxppCompatEngineStdRanlux24(_RanluxppEngine):
    """``RanluxppCompatEngineStdRanlux24``: the C++ standard's ``ranlux24``."""

    WIDTH = 24
    LUXURY = 223
    PARALLEL = 23
    SEEDER = "std"
    DEFAULT_SEED = 19780503
    NAME = "RanluxppCompatStdRanlux24"
    ClassName = "RanluxppCompatEngineStdRanlux24"


class RanluxppCompatEngineStdRanlux48(_RanluxppEngine):
    """``RanluxppCompatEngineStdRanlux48``: the C++ standard's ``ranlux48``."""

    LUXURY = 778
    PARALLEL = 11
    SEEDER = "std"
    DEFAULT_SEED = 19780503
    NAME = "RanluxppCompatStdRanlux48"
    ClassName = "RanluxppCompatEngineStdRanlux48"
