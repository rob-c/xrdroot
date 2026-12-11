"""Compatibility alias to standalone ``pyfit.function.members``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.members import (
    BITS as BITS,
)
from pyfit.function.members import (
    CLASSES as CLASSES,
)
from pyfit.function.members import (
    LINEAR as LINEAR,
)
from pyfit.function.members import (
    NOT_GLOBAL as NOT_GLOBAL,
)
from pyfit.function.members import (
    UNSET as UNSET,
)
from pyfit.function.members import (
    first_of as first_of,
)
from pyfit.function.members import (
    formula_members as formula_members,
)
from pyfit.function.members import (
    function_members as function_members,
)
from pyfit.function.members import (
    parameters_members as parameters_members,
)
from pyfit.function.members import (
    ranges_of as ranges_of,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = [
    "BITS",
    "CLASSES",
    "LINEAR",
    "NOT_GLOBAL",
    "first_of",
    "formula_members",
    "function_members",
    "parameters_members",
    "ranges_of",
]

_sys.modules[__name__] = _importlib.import_module("pyfit.function.members")
