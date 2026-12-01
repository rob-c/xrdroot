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

from pyrandom.gauss import (  # re-exported as itself, from where it is defined
    K_AS as K_AS,
    K_B as K_B,
    K_BS as K_BS,
    K_C1 as K_C1,
    K_C2 as K_C2,
    K_C3 as K_C3,
    K_CS as K_CS,
    K_D1 as K_D1,
    K_D2 as K_D2,
    K_D3 as K_D3,
    K_HM as K_HM,
    K_HM1 as K_HM1,
    K_HP as K_HP,
    K_HP1 as K_HP1,
    K_HZM as K_HZM,
    K_HZMP as K_HZMP,
    K_PHLN as K_PHLN,
    K_S as K_S,
    K_T as K_T,
    K_X0 as K_X0,
    K_YM as K_YM,
    K_ZM as K_ZM,
    K_ZP as K_ZP,
    _central as _central,
    _centre as _centre,
    _centre_one as _centre_one,
    _outright as _outright,
    _tail_one as _tail_one,
    _tail_pairs as _tail_pairs,
    _tails as _tails,
    every_start as every_start,
    one as one,
    standard as standard,
)

__all__ = [
    "K_AS",
    "K_B",
    "K_BS",
    "K_C1",
    "K_C2",
    "K_C3",
    "K_CS",
    "K_D1",
    "K_D2",
    "K_D3",
    "K_HM",
    "K_HM1",
    "K_HP",
    "K_HP1",
    "K_HZM",
    "K_HZMP",
    "K_PHLN",
    "K_S",
    "K_T",
    "K_X0",
    "K_YM",
    "K_ZM",
    "K_ZP",
    "every_start",
    "one",
    "standard",
]
