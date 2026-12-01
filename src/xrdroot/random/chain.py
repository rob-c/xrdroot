"""Following a rejection algorithm's draws: :mod:`pyrandom.chain`.

An algorithm that takes a varying number of draws per number - ROOT's Gaussian, its
Poisson rejection, its sphere - has to consume exactly the draws its loop would
have. The engine makes the draws ahead and this works out which of them each number
took, so that whatever is asked for next gets ROOT's next draw.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses, so a caller that reached
into ``M`` or ``_each`` when the implementation lived in this package still does.
"""

from __future__ import annotations

from pyrandom.chain import (  # re-exported as itself, from where it is defined
    first_from as first_from,
)
from pyrandom.chain import (
    follow as follow,
)

__all__ = [
    "first_from",
    "follow",
]
