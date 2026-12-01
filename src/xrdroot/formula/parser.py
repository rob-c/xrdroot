"""From the text of an expression to its tree: :mod:`pyformula.parser`.

C++'s expression grammar, precedence and all, with this dialect's additions: ``[]``
to loop over every element of a dimension, ``@`` in front of a collection whose own
``size()`` is wanted, names ending in ``$``, and ``^`` read as a power. Names are
resolved here, so a name nothing has is refused at compile time.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.parser import (  # noqa: F401 - every name the engine module has
    Alt,
    BINARY,
    Binary,
    CALLS,
    CASTS,
    CONSTANTS,
    Call,
    Cast,
    FUNCTIONS,
    FormulaError,
    Function,
    METHODS,
    Names,
    Node,
    Number,
    PRIMARY,
    Parser,
    REDUCERS,
    Reduce,
    Ref,
    SPECIALS,
    STRING_FUNCTIONS,
    Size,
    Special,
    Ternary,
    Text,
    Token,
    Unary,
    _is_cast,
    _is_function,
    _is_member,
    _is_reducer,
    _literal_number,
    _literal_string,
    _number,
    _registered,
    _string,
    parse,
    tokenize,
)
from pyformula.parser import __all__ as _names

__all__ = list(_names)
