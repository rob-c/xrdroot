"""The assertions: ``EXPECT_EQ`` and the rest, as the checks ``gtest/gtest.h``'s macros call.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime.gtest import checks as _engine
from pycxx.runtime.gtest.checks import (
    COMPARISONS as COMPARISONS,
)
from pycxx.runtime.gtest.checks import (
    AnyThrow as AnyThrow,
)
from pycxx.runtime.gtest.checks import (
    Compare as Compare,
)
from pycxx.runtime.gtest.checks import (
    Death as Death,
)
from pycxx.runtime.gtest.checks import (
    Fail as Fail,
)
from pycxx.runtime.gtest.checks import (
    IsFalse as IsFalse,
)
from pycxx.runtime.gtest.checks import (
    IsTrue as IsTrue,
)
from pycxx.runtime.gtest.checks import (
    Near as Near,
)
from pycxx.runtime.gtest.checks import (
    NoThrow as NoThrow,
)
from pycxx.runtime.gtest.checks import (
    Skip as Skip,
)
from pycxx.runtime.gtest.checks import (
    That as That,
)
from pycxx.runtime.gtest.checks import (
    Throws as Throws,
)
from pycxx.runtime.gtest.checks import (
    _caseless as _caseless,
)
from pycxx.runtime.gtest.checks import (
    _equal as _equal,
)
from pycxx.runtime.gtest.checks import (
    _equality as _equality,
)
from pycxx.runtime.gtest.checks import (
    _precise as _precise,
)
from pycxx.runtime.gtest.checks import (
    _relation as _relation,
)
from pycxx.runtime.gtest.checks import (
    _strcaseeq as _strcaseeq,
)
from pycxx.runtime.gtest.checks import (
    _streq as _streq,
)
from pycxx.runtime.gtest.checks import (
    _strings as _strings,
)
from pycxx.runtime.gtest.checks import (
    _strings_relation as _strings_relation,
)
from pycxx.runtime.gtest.checks import (
    _thrown as _thrown,
)
from pycxx.runtime.gtest.checks import (
    _truth as _truth,
)
from pycxx.runtime.gtest.checks import (
    almost_equal as almost_equal,
)
from pycxx.runtime.gtest.checks import (
    caught as caught,
)
from pycxx.runtime.gtest.checks import (
    cxx as cxx,
)
from pycxx.runtime.gtest.checks import (
    equal as equal,
)
from pycxx.runtime.gtest.checks import (
    flush as flush,
)
from pycxx.runtime.gtest.checks import (
    internal as internal,
)
from pycxx.runtime.gtest.checks import (
    report as report,
)
from pycxx.runtime.gtest.checks import (
    show as show,
)
from pycxx.runtime.gtest.checks import (
    skip as skip,
)
from pycxx.runtime.gtest.checks import (
    text_of as text_of,
)

__all__ = [
    "AnyThrow",
    "COMPARISONS",
    "Compare",
    "Death",
    "Fail",
    "IsFalse",
    "IsTrue",
    "Near",
    "NoThrow",
    "Skip",
    "That",
    "Throws",
    "almost_equal",
    "caught",
    "cxx",
    "equal",
    "flush",
    "internal",
    "report",
    "show",
    "skip",
    "text_of",
]

import sys as _sys

_sys.modules[__name__] = _engine
