"""ROOT's Poisson draw: :mod:`pyrandom.poisson`, and the three roads ROOT takes to a count.

A mean below 25 counts draws until their product falls below ``exp(-mean)``, a
larger one rejects a modified Poisson proposal, and past 1e9 ROOT rounds a
Gaussian instead. Each takes its draws in ROOT's order, so a toy study's counts
are ROOT's counts.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses, so a caller that reached
into ``M`` or ``_each`` when the implementation lived in this package still does.
"""

from __future__ import annotations

from pyrandom.poisson import (  # noqa: F401 - every name the engine module has
    LGAMMA,
    _lgammas,
    _one_by_one,
    _proposed,
    _verified,
    c_lgamma,
    product,
    product_one,
    rejection,
    rejection_one,
)
from pyrandom.poisson import __all__ as _names

__all__ = list(_names)
