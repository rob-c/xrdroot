"""The gmock matchers tests hand ``EXPECT_THAT``: ``HasSubstr`` above all.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime.gtest import matchers as _engine
from pycxx.runtime.gtest.matchers import (
    AllOf as AllOf,
)
from pycxx.runtime.gtest.matchers import (
    AnyOf as AnyOf,
)
from pycxx.runtime.gtest.matchers import (
    ContainsRegex as ContainsRegex,
)
from pycxx.runtime.gtest.matchers import (
    EndsWith as EndsWith,
)
from pycxx.runtime.gtest.matchers import (
    Eq as Eq,
)
from pycxx.runtime.gtest.matchers import (
    Ge as Ge,
)
from pycxx.runtime.gtest.matchers import (
    Gt as Gt,
)
from pycxx.runtime.gtest.matchers import (
    HasSubstr as HasSubstr,
)
from pycxx.runtime.gtest.matchers import (
    IsEmpty as IsEmpty,
)
from pycxx.runtime.gtest.matchers import (
    Le as Le,
)
from pycxx.runtime.gtest.matchers import (
    Lt as Lt,
)
from pycxx.runtime.gtest.matchers import (
    MakeMatcher as MakeMatcher,
)
from pycxx.runtime.gtest.matchers import (
    Matcher as Matcher,
)
from pycxx.runtime.gtest.matchers import (
    MatchesRegex as MatchesRegex,
)
from pycxx.runtime.gtest.matchers import (
    Ne as Ne,
)
from pycxx.runtime.gtest.matchers import (
    Not as Not,
)
from pycxx.runtime.gtest.matchers import (
    StartsWith as StartsWith,
)
from pycxx.runtime.gtest.matchers import (
    StrEq as StrEq,
)
from pycxx.runtime.gtest.matchers import (
    StrNe as StrNe,
)
from pycxx.runtime.gtest.matchers import (
    _explained as _explained,
)
from pycxx.runtime.gtest.matchers import (
    _relation as _relation,
)
from pycxx.runtime.gtest.matchers import (
    _text as _text,
)
from pycxx.runtime.gtest.matchers import (
    _words as _words,
)
from pycxx.runtime.gtest.matchers import (
    equal as equal,
)
from pycxx.runtime.gtest.matchers import (
    ostringstream as ostringstream,
)
from pycxx.runtime.gtest.matchers import (
    show as show,
)

__all__ = [
    "AllOf",
    "AnyOf",
    "ContainsRegex",
    "EndsWith",
    "Eq",
    "Ge",
    "Gt",
    "HasSubstr",
    "IsEmpty",
    "Le",
    "Lt",
    "MakeMatcher",
    "Matcher",
    "MatchesRegex",
    "Ne",
    "Not",
    "StartsWith",
    "StrEq",
    "StrNe",
    "equal",
    "ostringstream",
    "show",
]

import sys as _sys

_sys.modules[__name__] = _engine
