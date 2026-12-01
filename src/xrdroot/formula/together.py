"""Several expressions in one loop: :mod:`pyformula.together`.

Two expressions drawn and cut against each other share one implicit loop, so a
value per element in one is paired with the same element's value in the other, and a
value per entry is repeated along the loop.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.together import (  # noqa: F401 - every name the engine module has
    Evaluator,
    Formula,
    Layout,
    Specs,
    _numbers,
    _package,
    bind,
    evaluate_together,
    lift,
)
from pyformula.together import __all__ as _names

__all__ = list(_names)
