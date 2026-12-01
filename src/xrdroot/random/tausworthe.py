"""``TRandom2``: L'Ecuyer's maximally equidistributed combined Tausworthe generator.

Three 32-bit shift registers XORed into one word, a period of about 10**26 and
three words of state. The generator is :class:`pyrandom.Tausworthe`; what is
here is ROOT's name for it and the spellings of the draws.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses, so a caller that
reached into ``FLOORS`` or ``_apply`` when the implementation lived in this
package still does.
"""

from __future__ import annotations

from pyrandom.base import (  # as itself, from where pyrandom defines them
    UINT as UINT,
)
from pyrandom.base import (
    _member as _member,
)
from pyrandom.base import (
    nonzero as nonzero,
)
from pyrandom.base import (
    uuid_bytes as uuid_bytes,
)
from pyrandom.tausworthe import (  # re-exported as itself, from where it is defined
    FLOORS as FLOORS,
)
from pyrandom.tausworthe import (
    REGISTERS as REGISTERS,
)
from pyrandom.tausworthe import (
    SCALE as SCALE,
)
from pyrandom.tausworthe import (
    Tausworthe as Tausworthe,
)
from pyrandom.tausworthe import (
    _apply as _apply,
)
from pyrandom.tausworthe import (
    _floored as _floored,
)
from pyrandom.tausworthe import (
    jump as jump,
)
from pyrandom.tausworthe import (
    step as step,
)

from .trandom import _RootSpellings

__all__ = [
    "FLOORS",
    "REGISTERS",
    "SCALE",
    "TRandom2",
    "Tausworthe",
    "UINT",
    "jump",
    "nonzero",
    "step",
    "uuid_bytes",
]


class TRandom2(_RootSpellings, Tausworthe):
    """ROOT's ``TRandom2``: fast, three words of state, a period of about 10**26."""
