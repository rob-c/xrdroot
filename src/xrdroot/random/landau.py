"""ROOT's Landau draw: :mod:`pyrandom.landau`, CERNLIB's quantile table read off ROOT's.

ROOT inverts a tabulated cumulative distribution with a rational approximation
inside each interval, which is why a Landau number is cheaper than a rejection
and why the numbers are reproducible to the bit.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses, so a caller that reached
into ``M`` or ``_each`` when the implementation lived in this package still does.
"""

from __future__ import annotations

from pyrandom.landau import (  # noqa: F401 - every name the engine module has
    TABLE,
    _line,
    _lower,
    _parabola,
    _upper,
    quantile,
    quantile_one,
)
from pyrandom.landau import __all__ as _names

__all__ = list(_names)
