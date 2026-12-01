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

from pyrandom.tausworthe import (  # noqa: F401 - every name the engine module has
    FLOORS,
    REGISTERS,
    SCALE,
    UINT,
    Tausworthe,
    _apply,
    _floored,
    _member,
    jump,
    nonzero,
    step,
    uuid_bytes,
)

from .trandom import _RootSpellings

__all__ = ["TRandom2", "jump", "step"]


class TRandom2(_RootSpellings, Tausworthe):
    """ROOT's ``TRandom2``: fast, three words of state, a period of about 10**26."""
