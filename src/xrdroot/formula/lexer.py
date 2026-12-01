"""The words of an expression: :mod:`pyformula.lexer`.

Numbers, names, strings and C++'s operators, cut the way a C++ compiler cuts them,
with the names this dialect allows: a dot or ``::`` inside one, and ``$`` at the end.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.errors import (  # re-exported as itself, from where it is defined
    FormulaError as FormulaError,
)
from pyformula.lexer import (  # re-exported as itself, from where it is defined
    PATTERN as PATTERN,
)
from pyformula.lexer import (
    Token as Token,
)
from pyformula.lexer import (
    _words as _words,
)
from pyformula.lexer import (
    tokenize as tokenize,
)

__all__ = [
    "FormulaError",
    "PATTERN",
    "Token",
    "tokenize",
]
