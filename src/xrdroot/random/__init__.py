"""ROOT's random numbers, under ROOT's names, over the :mod:`pyrandom` engine.

A ROOT macro that generates anything - a toy study, a smearing, a histogram
filled from ``gRandom`` - can only be checked against its output with the
generator it was written for. The generators and distributions are ROOT's in
the strongest sense: the same seed gives the same values in the same order, and
every distribution follows ROOT's own algorithm with ROOT's constants, so it
takes the same draws.

None of that is here. The engine is :mod:`pyrandom`, which has no ``T`` in a
name, imports nothing of this package, and owns its own errors; what is here is
ROOT's API over it - ``TRandom``, its three generators, ``gRandom``, and the
``Rndm``/``Rannor``/``PoissonD`` spellings of the draws.

    >>> from xrdroot.random import TRandom3, gRandom
    >>> r = TRandom3(4357)
    >>> r.rndm(5)                   # five gRandom->Rndm()        # doctest: +SKIP
    >>> r.gaus(10, 2, n=1_000_000)  # a million gRandom->Gaus(10, 2)  # doctest: +SKIP

Everything is an array at a time: ``n`` numbers are ``n`` ROOT calls, made with
NumPy, and the rejection algorithms' draws are followed through exactly as
ROOT's loops take them (see :mod:`pyrandom.chain`).
"""

from __future__ import annotations

from . import chain, gauss, histogram, landau, libm, poisson
from .mersenne import TRandom3
from .ranlux import TRandom1
from .tausworthe import TRandom2
from .trandom import TRandom

__all__ = [
    "TRandom",
    "TRandom1",
    "TRandom2",
    "TRandom3",
    "chain",
    "gauss",
    "gRandom",
    "histogram",
    "landau",
    "libm",
    "poisson",
]

#: ROOT's global generator: a ``TRandom3`` at its default seed of 4357, as
#: ``TRandom3.cxx`` makes it when ROOT starts.
gRandom = TRandom3()
