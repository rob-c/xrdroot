"""ROOT's Landau draw: :mod:`pyrandom.landau`, CERNLIB's quantile table read off ROOT's.

ROOT inverts a tabulated cumulative distribution with a rational approximation
inside each interval, which is why a Landau number is cheaper than a rejection
and why the numbers are reproducible to the bit.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses, so a caller that reached
into ``M`` or ``_each`` when the implementation lived in this package still does.
"""

from __future__ import annotations

from pyrandom.landau import (  # re-exported as itself, from where it is defined
    TABLE as TABLE,
    _line as _line,
    _lower as _lower,
    _parabola as _parabola,
    _upper as _upper,
    quantile as quantile,
    quantile_one as quantile_one,
)

__all__ = [
    "TABLE",
    "quantile",
    "quantile_one",
]
