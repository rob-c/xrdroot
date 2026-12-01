"""ROOT's Gaussian draw, which is :mod:`pyrandom.gauss`.

ROOT's ``Gaus`` is an acceptance-complement algorithm: most numbers take two
draws, the tails take more, and the draws are taken in exactly the order ROOT's
loop takes them. The implementation, with ROOT's constants, is the engine's;
this module is where the rest of this package expects to find it.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses, so a caller that reached
into ``M`` or ``_each`` when the implementation lived in this package still does.
"""

from __future__ import annotations

from pyrandom.gauss import (  # noqa: F401 - every name the engine module has
    K_AS,
    K_B,
    K_BS,
    K_C1,
    K_C2,
    K_C3,
    K_CS,
    K_D1,
    K_D2,
    K_D3,
    K_HM,
    K_HM1,
    K_HP,
    K_HP1,
    K_HZM,
    K_HZMP,
    K_PHLN,
    K_S,
    K_T,
    K_X0,
    K_YM,
    K_ZM,
    K_ZP,
    _central,
    _centre,
    _centre_one,
    _outright,
    _tail_one,
    _tail_pairs,
    _tails,
    every_start,
    one,
    standard,
)
from pyrandom.gauss import __all__ as _names

__all__ = list(_names)
