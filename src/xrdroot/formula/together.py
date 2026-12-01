"""Several expressions in one loop: :mod:`pyformula.together`.

Two expressions drawn and cut against each other share one implicit loop, so a
value per element in one is paired with the same element's value in the other, and a
value per entry is repeated along the loop.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.binding import (  # re-exported as itself, from where it is defined
    Specs as Specs,
    bind as bind,
)
from pyformula.columns import (  # re-exported as itself, from where it is defined
    Layout as Layout,
)
from pyformula.evaluate import (  # re-exported as itself, from where it is defined
    Evaluator as Evaluator,
    lift as lift,
)
from pyformula.formula import (  # re-exported as itself, from where it is defined
    Formula as Formula,
    _numbers as _numbers,
    _package as _package,
)
from pyformula.together import (  # re-exported as itself, from where it is defined
    evaluate_together as evaluate_together,
)

__all__ = [
    "Evaluator",
    "Formula",
    "Layout",
    "Specs",
    "bind",
    "evaluate_together",
    "lift",
]
