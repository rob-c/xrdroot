"""Random numbers, bit for bit those of CERN-ROOT's ``TRandom`` family, without ROOT.

Reproducibility in physics is a stream of numbers, not a distribution: a toy
study, a smearing or a bootstrap is quoted with the generator and seed that
made it, and rerunning it elsewhere has to give the same events. The
algorithms here are ROOT's - MT19937 with ROOT's seeding, Ranlux24 and 48,
L'Ecuyer's combined Tausworthe, ROOT's acceptance-complement Gaussian, its
Landau quantile table, its three Poisson roads - and the constants are ROOT's,
so the numbers are ROOT's in the strongest sense available: the same seed gives
the same events, in the same order, in pure NumPy.

The API is not ROOT's. A generator is a class named for its algorithm, its
distributions are lower-case methods, and the draw is ``random()``:

    >>> import pyrandom
    >>> r = pyrandom.MersenneTwister(4357)   # MT19937 at ROOT's default seed
    >>> r.random(3)                          # three uniforms in ]0, 1[  # doctest: +SKIP
    >>> r.gaus(10.0, 2.0, n=1000)            # a million of them is a million here  # doctest: +SKIP

Everything is an array at a time: ``n`` numbers are ``n`` one-at-a-time draws,
made by NumPy, and the rejection algorithms follow the draws their
one-at-a-time counterparts would take, exactly (see :mod:`pyrandom.chain`).

Also here, because every distribution needs it: :mod:`pyrandom.libm`, the C
library's ``exp``, ``log``, ``sin`` and the rest on arrays, used as NumPy's own
ufunc only where it is provably the same function to the last bit.
"""

from __future__ import annotations

from . import chain, gauss, histogram, landau, libm, poisson
from .base import Random, Sampler, nonzero, seed_value, uuid_bytes
from .mersenne import MersenneTwister, init_genrand
from .ranlux import Ranlux
from .tausworthe import Tausworthe

__all__ = [
    "MersenneTwister",
    "Random",
    "Ranlux",
    "Sampler",
    "Tausworthe",
    "chain",
    "gauss",
    "histogram",
    "init_genrand",
    "landau",
    "libm",
    "nonzero",
    "poisson",
    "seed_value",
    "uuid_bytes",
]
