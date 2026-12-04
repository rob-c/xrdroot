"""The registry of a program's tests, and ``RUN_ALL_TESTS()``: GoogleTest's runner and its output.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime.gtest import runner as _engine
from pycxx.runtime.gtest.runner import (
    AFTER_TEST as AFTER_TEST,
)
from pycxx.runtime.gtest.runner import (
    LABELS as LABELS,
)
from pycxx.runtime.gtest.runner import (
    PARAMETER as PARAMETER,
)
from pycxx.runtime.gtest.runner import (
    REGISTRY as REGISTRY,
)
from pycxx.runtime.gtest.runner import (
    STATE as STATE,
)
from pycxx.runtime.gtest.runner import (
    AddGlobalTestEnvironment as AddGlobalTestEnvironment,
)
from pycxx.runtime.gtest.runner import (
    Case as Case,
)
from pycxx.runtime.gtest.runner import (
    Environment as Environment,
)
from pycxx.runtime.gtest.runner import (
    InitGoogleTest as InitGoogleTest,
)
from pycxx.runtime.gtest.runner import (
    Instantiate as Instantiate,
)
from pycxx.runtime.gtest.runner import (
    Instantiation as Instantiation,
)
from pycxx.runtime.gtest.runner import (
    Register as Register,
)
from pycxx.runtime.gtest.runner import (
    RegisterPattern as RegisterPattern,
)
from pycxx.runtime.gtest.runner import (
    RegisterTyped as RegisterTyped,
)
from pycxx.runtime.gtest.runner import (
    RegisterTypedSuite as RegisterTypedSuite,
)
from pycxx.runtime.gtest.runner import (
    Registry as Registry,
)
from pycxx.runtime.gtest.runner import (
    Result as Result,
)
from pycxx.runtime.gtest.runner import (
    RunAllTests as RunAllTests,
)
from pycxx.runtime.gtest.runner import (
    Test as Test,
)
from pycxx.runtime.gtest.runner import (
    TestParamInfo as TestParamInfo,
)
from pycxx.runtime.gtest.runner import (
    _case as _case,
)
from pycxx.runtime.gtest.runner import (
    _count as _count,
)
from pycxx.runtime.gtest.runner import (
    _disabled as _disabled,
)
from pycxx.runtime.gtest.runner import (
    _environed as _environed,
)
from pycxx.runtime.gtest.runner import (
    _expanded as _expanded,
)
from pycxx.runtime.gtest.runner import (
    _flag as _flag,
)
from pycxx.runtime.gtest.runner import (
    _footer as _footer,
)
from pycxx.runtime.gtest.runner import (
    _guarded as _guarded,
)
from pycxx.runtime.gtest.runner import (
    _header as _header,
)
from pycxx.runtime.gtest.runner import (
    _in_order as _in_order,
)
from pycxx.runtime.gtest.runner import (
    _InOrder as _InOrder,
)
from pycxx.runtime.gtest.runner import (
    _instances as _instances,
)
from pycxx.runtime.gtest.runner import (
    _list as _list,
)
from pycxx.runtime.gtest.runner import (
    _listed as _listed,
)
from pycxx.runtime.gtest.runner import (
    _matches as _matches,
)
from pycxx.runtime.gtest.runner import (
    _milliseconds as _milliseconds,
)
from pycxx.runtime.gtest.runner import (
    _one as _one,
)
from pycxx.runtime.gtest.runner import (
    _phases as _phases,
)
from pycxx.runtime.gtest.runner import (
    _ran as _ran,
)
from pycxx.runtime.gtest.runner import (
    _say as _say,
)
from pycxx.runtime.gtest.runner import (
    _selected as _selected,
)
from pycxx.runtime.gtest.runner import (
    _status as _status,
)
from pycxx.runtime.gtest.runner import (
    _suite as _suite,
)
from pycxx.runtime.gtest.runner import (
    _suite_hook as _suite_hook,
)
from pycxx.runtime.gtest.runner import (
    _suites as _suites,
)
from pycxx.runtime.gtest.runner import (
    contextmanager as contextmanager,
)
from pycxx.runtime.gtest.runner import (
    dataclass as dataclass,
)
from pycxx.runtime.gtest.runner import (
    field as field,
)
from pycxx.runtime.gtest.runner import (
    fields as fields,
)
from pycxx.runtime.gtest.runner import (
    flush as flush,
)
from pycxx.runtime.gtest.runner import (
    fnmatchcase as fnmatchcase,
)
from pycxx.runtime.gtest.runner import (
    internal as internal,
)
from pycxx.runtime.gtest.runner import (
    registered as registered,
)
from pycxx.runtime.gtest.runner import (
    report as report,
)
from pycxx.runtime.gtest.runner import (
    reset as reset,
)
from pycxx.runtime.gtest.runner import (
    run_all as run_all,
)
from pycxx.runtime.gtest.runner import (
    show as show,
)

__all__ = [
    "AFTER_TEST",
    "AddGlobalTestEnvironment",
    "Case",
    "Environment",
    "InitGoogleTest",
    "Instantiate",
    "Instantiation",
    "LABELS",
    "PARAMETER",
    "REGISTRY",
    "Register",
    "RegisterPattern",
    "RegisterTyped",
    "RegisterTypedSuite",
    "Registry",
    "Result",
    "RunAllTests",
    "STATE",
    "Test",
    "TestParamInfo",
    "contextmanager",
    "dataclass",
    "field",
    "fields",
    "flush",
    "fnmatchcase",
    "internal",
    "registered",
    "report",
    "reset",
    "run_all",
    "show",
]

import sys as _sys

_sys.modules[__name__] = _engine
