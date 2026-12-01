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

from pyrandom.ranlux import (  # noqa: F401 - every name the engine module has
    A,
    B,
    BIT24,
    ECUYER_A,
    ECUYER_B,
    ECUYER_C,
    ECUYER_D,
    LEVELS,
    M,
    SEED_TABLE,
    UINT,
    Ranlux,
    _blocks,
    _digits,
    _ecuyer,
    _inverse,
    _member,
    _outputs,
    _table_digits,
    _table_seed,
    advance,
    expand,
    number,
    seed_digits,
    skip_for,
)

from .trandom import _RootSpellings

__all__ = ["TRandom1", "advance", "expand"]


class TRandom1(_RootSpellings, Ranlux):
    """ROOT's ``TRandom1``: Ranlux, at a luxury level the constructor takes.

        >>> from xrdroot.random import TRandom1
        >>> r = TRandom1(1, 0)                                       # doctest: +SKIP

    The second argument is ROOT's luxury level, which is how many draws are
    skipped after each block: 0 is none, 3 is ROOT's default.
    """
