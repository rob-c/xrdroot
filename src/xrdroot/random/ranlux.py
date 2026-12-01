"""``TRandom1``: ROOT's Ranlux, the luxury-level subtract-with-carry generator.

The generator is :class:`pyrandom.Ranlux`, which is ROOT's RANLUX24 and its
higher luxury levels with ROOT's table of seeds and its skipping; what is here
is ROOT's name for it and the spellings of the draws.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses, so a caller that
reached into ``M`` or ``_table_seed`` when the implementation lived in this
package still does.
"""

from __future__ import annotations

from pyrandom.base import (  # as itself, from where pyrandom defines them
    UINT as UINT,
)
from pyrandom.base import (
    _member as _member,
)
from pyrandom.ranlux import (
    BIT24 as BIT24,
)
from pyrandom.ranlux import (
    ECUYER_A as ECUYER_A,
)
from pyrandom.ranlux import (
    ECUYER_B as ECUYER_B,
)
from pyrandom.ranlux import (
    ECUYER_C as ECUYER_C,
)
from pyrandom.ranlux import (
    ECUYER_D as ECUYER_D,
)
from pyrandom.ranlux import (
    LEVELS as LEVELS,
)
from pyrandom.ranlux import (
    SEED_TABLE as SEED_TABLE,
)
from pyrandom.ranlux import (  # re-exported as itself, from where it is defined
    A as A,
)
from pyrandom.ranlux import (
    B as B,
)
from pyrandom.ranlux import (
    M as M,
)
from pyrandom.ranlux import (
    Ranlux as Ranlux,
)
from pyrandom.ranlux import (
    _blocks as _blocks,
)
from pyrandom.ranlux import (
    _digits as _digits,
)
from pyrandom.ranlux import (
    _ecuyer as _ecuyer,
)
from pyrandom.ranlux import (
    _inverse as _inverse,
)
from pyrandom.ranlux import (
    _outputs as _outputs,
)
from pyrandom.ranlux import (
    _table_digits as _table_digits,
)
from pyrandom.ranlux import (
    _table_seed as _table_seed,
)
from pyrandom.ranlux import (
    advance as advance,
)
from pyrandom.ranlux import (
    expand as expand,
)
from pyrandom.ranlux import (
    number as number,
)
from pyrandom.ranlux import (
    seed_digits as seed_digits,
)
from pyrandom.ranlux import (
    skip_for as skip_for,
)

from .trandom import _RootSpellings

__all__ = [
    "A",
    "B",
    "BIT24",
    "ECUYER_A",
    "ECUYER_B",
    "ECUYER_C",
    "ECUYER_D",
    "LEVELS",
    "M",
    "Ranlux",
    "SEED_TABLE",
    "TRandom1",
    "UINT",
    "advance",
    "expand",
    "number",
    "seed_digits",
    "skip_for",
]


class TRandom1(_RootSpellings, Ranlux):
    """ROOT's ``TRandom1``: Ranlux, at a luxury level the constructor takes.

        >>> from xrdroot.random import TRandom1
        >>> r = TRandom1(1, 0)                                       # doctest: +SKIP

    The second argument is ROOT's luxury level, which is how many draws are
    skipped after each block: 0 is none, 3 is ROOT's default.
    """
