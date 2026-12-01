"""The C library's transcendental functions on arrays: :mod:`pyrandom.libm`.

``exp``, ``log``, ``sin``, ``pow`` and the rest, each tried once at import against the
C library's on a few thousand arguments and used as NumPy's ufunc only where it
agrees on every one. Where it does not - NumPy has AVX-512 implementations of its
own that differ in the last place - the C library is called element by element,
because a number that is ROOT's only most of the time is not ROOT's.

Every name the engine module has is here, the private helpers included
(``_each``, ``_each_pair``, ``_ieee``, ``_mapped``, ``_PROBES``,
``_c_lgamma``): the split moved the code and not the addresses, and the
callers in :mod:`xrdroot.roofit` build their own vectorised wrappers out of
those helpers.
"""

from __future__ import annotations

from pyrandom.libm import *  # noqa: F403 - the engine's own names, as they were here

from pyrandom.libm import (  # noqa: F401 - the helpers callers here reach for by name
    _c_lgamma,
    _each,
    _each_pair,
    _ieee,
    _lgamma,
    _mapped,
    _PROBES,
    choose,
    choose_pow,
)
from pyrandom.libm import __all__ as _names

__all__ = list(_names)
