"""``TRandom``: ROOT's base generator, and ROOT's names for the draws.

The algorithms are :mod:`pyrandom`'s - the linear congruence ROOT's base class
uses, ROOT's distributions, and the draws held ahead so a rejection algorithm
takes exactly the numbers ROOT's loop would have taken. What is here is ROOT's
face on them: the class names, ``Rndm`` for ``random``, ``Rannor`` for the
Box-Muller pair, ``PoissonD`` for the unrounded Poisson, and a seed that is
ROOT's ``ULong_t``.

This class is also a generator in its own right, as ROOT's is: a period of
2**31 that ROOT itself says not to use for anything statistical. A macro that
used it deserves the same numbers, so it is here.
"""

from __future__ import annotations

from typing import Any, Protocol

from pyrandom.base import (  # noqa: F401 - every name the engine module has
    BATCH,
    HALF_PI,
    LCG_A,
    LCG_BLOCK,
    LCG_C,
    LCG_SCALE,
    ONE_BY_ONE,
    RANNOR_TWO_PI,
    SPARE,
    TWO_PI,
    UINT,
    ULONG,
    CountTooLarge,
    Cursor,
    Random,
    Sampler,
    _broadcast,
    _count,
    _float,
    _how_many,
    _lcg_steps,
    _like,
    _member,
    _poisson_mean,
    _scalar,
    _shaped,
    _sphere_pairs,
    nonzero,
    seed_value,
    uuid_bytes,
)

__all__ = ["Sampler", "TRandom", "nonzero", "seed_value", "uuid_bytes"]


class _Engine(Protocol):
    """What a generator ROOT's spellings are put over has to answer."""

    def random(self, n: int | None = None) -> Any: ...

    def normal_pair(self, n: int | None = None) -> tuple[Any, Any]: ...

    def poisson(self, mean: Any, n: int | None = None) -> Any: ...

    def poisson_float(self, mean: Any, n: int | None = None) -> Any: ...


class _RootSpellings:
    """ROOT's names for the draws, for whichever engine a class mixes this into.

    ROOT spells three of the draws its own way, and a macro calls them by those
    names, so each is here as the engine's method under the name ROOT gave it.
    """

    def rndm(self: _Engine, n: int | None = None) -> Any:
        """``Rndm()``: a number in ]0, 1[, the next in the stream; ``RndmArray`` with ``n``."""
        return self.random(n)

    def rannor(self: _Engine, n: int | None = None) -> tuple[Any, Any]:
        """``Rannor(a, b)``: two independent standard normal numbers, by Box-Muller."""
        return self.normal_pair(n)

    def poisson(self: _Engine, mean: Any, n: int | None = None) -> Any:
        """``Poisson(mean)``: a count; a mean whose count will not fit 64 bits wants ``PoissonD``."""
        try:
            return super().poisson(mean, n)  # type: ignore[misc]
        except CountTooLarge as why:
            hint = "Use poisson_d, ROOT's PoissonD, for a mean that large."
            raise ValueError(f"{why} {hint}") from None

    def poisson_d(self: _Engine, mean: Any, n: int | None = None) -> Any:
        """``PoissonD(mean)``: a Poisson count as a double, unrounded above 1e9."""
        return self.poisson_float(mean, n)


class TRandom(_RootSpellings, Random):
    """ROOT's ``TRandom``: its base generator, and every distribution over its draws.

        >>> from xrdroot.random import TRandom
        >>> r = TRandom(65539)
        >>> r.rndm(3)                                                # doctest: +SKIP

    Anything statistical wants :class:`~.mersenne.TRandom3` instead; this is
    here for the streams that already used it.
    """
