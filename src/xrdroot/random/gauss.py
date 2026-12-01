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
)
from pyrandom.gauss import (
    K_B as K_B,
)
from pyrandom.gauss import (
    K_BS as K_BS,
)
from pyrandom.gauss import (
    K_C1 as K_C1,
)
from pyrandom.gauss import (
    K_C2 as K_C2,
)
from pyrandom.gauss import (
    K_C3 as K_C3,
)
from pyrandom.gauss import (
    K_CS as K_CS,
)
from pyrandom.gauss import (
    K_D1 as K_D1,
)
from pyrandom.gauss import (
    K_D2 as K_D2,
)
from pyrandom.gauss import (
    K_D3 as K_D3,
)
from pyrandom.gauss import (
    K_HM as K_HM,
)
from pyrandom.gauss import (
    K_HM1 as K_HM1,
)
from pyrandom.gauss import (
    K_HP as K_HP,
)
from pyrandom.gauss import (
    K_HP1 as K_HP1,
)
from pyrandom.gauss import (
    K_HZM as K_HZM,
)
from pyrandom.gauss import (
    K_HZMP as K_HZMP,
)
from pyrandom.gauss import (
    K_PHLN as K_PHLN,
)
from pyrandom.gauss import (
    K_S as K_S,
)
from pyrandom.gauss import (
    K_T as K_T,
)
from pyrandom.gauss import (
    K_X0 as K_X0,
)
from pyrandom.gauss import (
    K_YM as K_YM,
)
from pyrandom.gauss import (
    K_ZM as K_ZM,
)
from pyrandom.gauss import (
    K_ZP as K_ZP,
)
from pyrandom.gauss import (
    _central as _central,
)
from pyrandom.gauss import (
    _centre as _centre,
)
from pyrandom.gauss import (
    _centre_one as _centre_one,
)
from pyrandom.gauss import (
    _outright as _outright,
)
from pyrandom.gauss import (
    _tail_one as _tail_one,
)
from pyrandom.gauss import (
    _tail_pairs as _tail_pairs,
)
from pyrandom.gauss import (
    _tails as _tails,
)
from pyrandom.gauss import (
    every_start as every_start,
)
from pyrandom.gauss import (
    one as one,
)
from pyrandom.gauss import (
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
