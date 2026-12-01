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

from pyrandom.poisson import (  # re-exported as itself, from where it is defined
    LGAMMA as LGAMMA,
)
from pyrandom.poisson import (
    _lgammas as _lgammas,
)
from pyrandom.poisson import (
    _one_by_one as _one_by_one,
)
from pyrandom.poisson import (
    _proposed as _proposed,
)
from pyrandom.poisson import (
    _verified as _verified,
)
from pyrandom.poisson import (
    c_lgamma as c_lgamma,
)
from pyrandom.poisson import (
    product as product,
)
from pyrandom.poisson import (
    product_one as product_one,
)
from pyrandom.poisson import (
    rejection as rejection,
)
from pyrandom.poisson import (
    rejection_one as rejection_one,
)

__all__ = [
    "LGAMMA",
    "c_lgamma",
    "product",
    "product_one",
    "rejection",
    "rejection_one",
]
