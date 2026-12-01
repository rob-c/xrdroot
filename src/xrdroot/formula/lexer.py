"""The words of an expression: :mod:`pyformula.lexer`.

Numbers, names, strings and C++'s operators, cut the way a C++ compiler cuts them,
with the names this dialect allows: a dot or ``::`` inside one, and ``$`` at the end.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.lexer import (  # noqa: F401 - every name the engine module has
    FormulaError,
    PATTERN,
    Token,
    _words,
    tokenize,
)
from pyformula.lexer import __all__ as _names

__all__ = list(_names)
