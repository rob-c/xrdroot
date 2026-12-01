"""From the text of an expression to its tree: :mod:`pyformula.parser`.

C++'s expression grammar, precedence and all, with this dialect's additions: ``[]``
to loop over every element of a dimension, ``@`` in front of a collection whose own
``size()`` is wanted, names ending in ``$``, and ``^`` read as a power. Names are
resolved here, so a name nothing has is refused at compile time.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.errors import (  # re-exported as itself, from where it is defined
    FormulaError as FormulaError,
)
from pyformula.evaluate import (  # re-exported as itself, from where it is defined
    REDUCERS as REDUCERS,
    SPECIALS as SPECIALS,
)
from pyformula.functions import (  # re-exported as itself, from where it is defined
    CASTS as CASTS,
    FUNCTIONS as FUNCTIONS,
    Function as Function,
    STRING_FUNCTIONS as STRING_FUNCTIONS,
)
from pyformula.lexer import (  # re-exported as itself, from where it is defined
    Token as Token,
    tokenize as tokenize,
)
from pyformula.names import (  # re-exported as itself, from where it is defined
    Names as Names,
)
from pyformula.nodes import (  # re-exported as itself, from where it is defined
    Alt as Alt,
    Binary as Binary,
    Call as Call,
    Cast as Cast,
    Node as Node,
    Number as Number,
    Reduce as Reduce,
    Ref as Ref,
    Size as Size,
    Special as Special,
    Ternary as Ternary,
    Text as Text,
    Unary as Unary,
)
from pyformula.ops import (  # re-exported as itself, from where it is defined
    BINARY as BINARY,
)
from pyformula.parser import (  # re-exported as itself, from where it is defined
    CALLS as CALLS,
    CONSTANTS as CONSTANTS,
    METHODS as METHODS,
    PRIMARY as PRIMARY,
    Parser as Parser,
    _is_cast as _is_cast,
    _is_function as _is_function,
    _is_member as _is_member,
    _is_reducer as _is_reducer,
    _literal_number as _literal_number,
    _literal_string as _literal_string,
    _number as _number,
    _registered as _registered,
    _string as _string,
    parse as parse,
)

__all__ = [
    "Alt",
    "BINARY",
    "Binary",
    "CALLS",
    "CASTS",
    "CONSTANTS",
    "Call",
    "Cast",
    "FUNCTIONS",
    "FormulaError",
    "Function",
    "METHODS",
    "Names",
    "Node",
    "Number",
    "PRIMARY",
    "Parser",
    "REDUCERS",
    "Reduce",
    "Ref",
    "SPECIALS",
    "STRING_FUNCTIONS",
    "Size",
    "Special",
    "Ternary",
    "Text",
    "Token",
    "Unary",
    "parse",
    "tokenize",
]
