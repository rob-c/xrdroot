"""``TRandom3``: the Mersenne Twister, as ROOT runs it, and ROOT's ``gRandom``.

ROOT's ``TRandom3`` is MT19937 exactly as Matsumoto and Nishimura published it,
seeded ROOT's way and drawn again when a word comes out zero, so that a value is
never 0 and never 1. The generator itself is :class:`pyrandom.MersenneTwister`,
NumPy's compiled twist underneath; what is here is ROOT's name for it and the
spellings of the draws.
"""

from __future__ import annotations

from pyrandom.base import (  # as itself, from where pyrandom defines them
    UINT as UINT,
)
from pyrandom.base import (
    _member as _member,
)
from pyrandom.base import (
    nonzero as nonzero,
)
from pyrandom.mersenne import (
    SCALE as SCALE,
)
from pyrandom.mersenne import (  # re-exported as itself, from where it is defined
    MersenneTwister as MersenneTwister,
)
from pyrandom.mersenne import (
    N as N,
)
from pyrandom.mersenne import (
    init_genrand as init_genrand,
)

from .trandom import _RootSpellings

__all__ = ["MersenneTwister", "N", "SCALE", "TRandom3", "UINT", "init_genrand", "nonzero"]


class TRandom3(_RootSpellings, MersenneTwister):
    """ROOT's ``TRandom3``: the Mersenne Twister, 2**19937 - 1 draws before it repeats.

    It is ROOT's recommended generator and the one ``gRandom`` is, at ROOT's
    default seed of 4357. ``get_seed`` answers what ROOT's does, which is the
    next word of state rather than the seed: 4357 only until the first draw.
    """
