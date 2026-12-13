"""Compatibility alias to standalone ``pyfit.function.vavilov``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.vavilov import (
    KAPPA as KAPPA,
)
from pyfit.function.vavilov import (
    noncentral_chisquared_pdf as noncentral_chisquared_pdf,
)
from pyfit.function.vavilov import (
    vavilov_cdf as vavilov_cdf,
)
from pyfit.function.vavilov import (
    vavilov_pdf as vavilov_pdf,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['KAPPA', 'noncentral_chisquared_pdf', 'vavilov_cdf', 'vavilov_pdf']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.vavilov")
