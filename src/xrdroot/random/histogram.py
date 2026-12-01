"""Sampling from a histogram's bins: :mod:`pyrandom.histogram`.

``TH1::GetRandom`` picks a bin in proportion to its contents - or to its contents
times its width, for a histogram of a density - and a number inside it. The
arithmetic that does it over every bin at once is the engine's.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses, so a caller that reached
into ``M`` or ``_each`` when the implementation lived in this package still does.
"""

from __future__ import annotations

from pyrandom.histogram import (  # re-exported as itself, from where it is defined
    bins as bins,
)
from pyrandom.histogram import (
    cumulative as cumulative,
)
from pyrandom.histogram import (
    inverse as inverse,
)

__all__ = [
    "bins",
    "cumulative",
    "inverse",
]
