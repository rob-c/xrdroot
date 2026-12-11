"""ROOT's ``TF1``, ``TF2``, ``TF3`` and ``TFormula`` backed by standalone ``pyfit.function``."""

from __future__ import annotations

from typing import Any

from pyfit import errors as _pyfit_errors
from pyfit.function import FUNCTIONS, Function
from pyfit.function import library as _pyfit_library
from pyfit.function import sampling as _pyfit_sampling

from .. import display as _display  # noqa: F401 - installs display.plot / display.html hooks
from .. import random as _random
from ..errors import FormatError, UnsupportedFeatureError
from ..formula.errors import FormulaError
from ..formula.functions import CASTS
from ..formula.functions import FUNCTIONS as _TREE_FUNCTIONS


def _get_random() -> Any:
    return _random.gRandom


_pyfit_errors.use_error_types(FormatError, UnsupportedFeatureError, FormulaError)
_pyfit_sampling.use_default_rng(_get_random)
_pyfit_library.register_extra(_TREE_FUNCTIONS, CASTS)

__all__ = ["Function", "FUNCTIONS"]
