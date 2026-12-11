"""Compatibility alias to standalone ``pyfit.fit.pureminuit``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.pureminuit import (
    Merror as Merror,
)
from pyfit.fit.pureminuit import (
    Minuit as Minuit,
)
from pyfit.fit.pureminuit import (
    MnPrint as MnPrint,
)
from pyfit.fit.pureminuit import (
    UnsupportedFeatureError as UnsupportedFeatureError,
)
from pyfit.fit.pureminuit import (
    __version__ as __version__,
)
from pyfit.fit.pureminuit import (
    minimize_compat as minimize_compat,
)
from pyfit.fit.pureminuit import (
    normalize as normalize,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = [
    "Merror",
    "Minuit",
    "MnPrint",
    "UnsupportedFeatureError",
    "__version__",
    "minimize_compat",
    "normalize",
]

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.pureminuit")
