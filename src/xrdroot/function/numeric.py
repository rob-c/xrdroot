"""Compatibility alias to standalone ``pyfit.function.numeric``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.numeric import (
    adaptively as adaptively,
)
from pyfit.function.numeric import (
    arithmetic_quiet as arithmetic_quiet,
)
from pyfit.function.numeric import (
    derivative as derivative,
)
from pyfit.function.numeric import (
    integrate as integrate,
)
from pyfit.function.numeric import (
    integrate_box as integrate_box,
)
from pyfit.function.numeric import (
    integrate_by as integrate_by,
)
from pyfit.function.numeric import (
    minimise as minimise,
)
from pyfit.function.numeric import (
    quiet_arithmetic as quiet_arithmetic,
)
from pyfit.function.numeric import (
    richardson as richardson,
)
from pyfit.function.numeric import (
    richardson2 as richardson2,
)
from pyfit.function.numeric import (
    richardson3 as richardson3,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = [
    "adaptively",
    "arithmetic_quiet",
    "derivative",
    "integrate",
    "integrate_box",
    "integrate_by",
    "minimise",
    "quiet_arithmetic",
    "richardson",
    "richardson2",
    "richardson3",
]

_sys.modules[__name__] = _importlib.import_module("pyfit.function.numeric")
