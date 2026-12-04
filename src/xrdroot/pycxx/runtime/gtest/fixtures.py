"""``::testing::Test`` and what a fixture or a parameterised test is built from.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime.gtest import fixtures as _engine
from pycxx.runtime.gtest.fixtures import (
    PARAMETER as PARAMETER,
)
from pycxx.runtime.gtest.fixtures import (
    STATE as STATE,
)
from pycxx.runtime.gtest.fixtures import (
    Bool as Bool,
)
from pycxx.runtime.gtest.fixtures import (
    Combine as Combine,
)
from pycxx.runtime.gtest.fixtures import (
    Environment as Environment,
)
from pycxx.runtime.gtest.fixtures import (
    Parameter as Parameter,
)
from pycxx.runtime.gtest.fixtures import (
    PrintToStringParamName as PrintToStringParamName,
)
from pycxx.runtime.gtest.fixtures import (
    Range as Range,
)
from pycxx.runtime.gtest.fixtures import (
    StaticAssertTypeEq as StaticAssertTypeEq,
)
from pycxx.runtime.gtest.fixtures import (
    Test as Test,
)
from pycxx.runtime.gtest.fixtures import (
    TestInfo as TestInfo,
)
from pycxx.runtime.gtest.fixtures import (
    TestParamInfo as TestParamInfo,
)
from pycxx.runtime.gtest.fixtures import (
    TestWithParam as TestWithParam,
)
from pycxx.runtime.gtest.fixtures import (
    UnitTest as UnitTest,
)
from pycxx.runtime.gtest.fixtures import (
    Values as Values,
)
from pycxx.runtime.gtest.fixtures import (
    ValuesIn as ValuesIn,
)
from pycxx.runtime.gtest.fixtures import (
    WithParamInterface as WithParamInterface,
)
from pycxx.runtime.gtest.fixtures import (
    _failures as _failures,
)
from pycxx.runtime.gtest.fixtures import (
    _TypeEquality as _TypeEquality,
)
from pycxx.runtime.gtest.fixtures import (
    dataclass as dataclass,
)
from pycxx.runtime.gtest.fixtures import (
    show as show,
)

__all__ = [
    "Bool",
    "Combine",
    "Environment",
    "PARAMETER",
    "Parameter",
    "PrintToStringParamName",
    "Range",
    "STATE",
    "StaticAssertTypeEq",
    "Test",
    "TestInfo",
    "TestParamInfo",
    "TestWithParam",
    "UnitTest",
    "Values",
    "ValuesIn",
    "WithParamInterface",
    "dataclass",
    "show",
]

import sys as _sys

_sys.modules[__name__] = _engine
