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
)
from pyformula.evaluate import (
    SPECIALS as SPECIALS,
)
from pyformula.functions import (  # re-exported as itself, from where it is defined
    CASTS as CASTS,
)
from pyformula.functions import (
    FUNCTIONS as FUNCTIONS,
)
from pyformula.functions import (
    STRING_FUNCTIONS as STRING_FUNCTIONS,
)
from pyformula.functions import (
    Function as Function,
)
from pyformula.lexer import (  # re-exported as itself, from where it is defined
    Token as Token,
)
from pyformula.lexer import (
    tokenize as tokenize,
)
from pyformula.names import (  # re-exported as itself, from where it is defined
    Names as Names,
)
from pyformula.nodes import (  # re-exported as itself, from where it is defined
    Alt as Alt,
)
from pyformula.nodes import (
    Binary as Binary,
)
from pyformula.nodes import (
    Call as Call,
)
from pyformula.nodes import (
    Cast as Cast,
)
from pyformula.nodes import (
    Node as Node,
)
from pyformula.nodes import (
    Number as Number,
)
from pyformula.nodes import (
    Reduce as Reduce,
)
from pyformula.nodes import (
    Ref as Ref,
)
from pyformula.nodes import (
    Size as Size,
)
from pyformula.nodes import (
    Special as Special,
)
from pyformula.nodes import (
    Ternary as Ternary,
)
from pyformula.nodes import (
    Text as Text,
)
from pyformula.nodes import (
    Unary as Unary,
)
from pyformula.ops import (  # re-exported as itself, from where it is defined
    BINARY as BINARY,
)
from pyformula.parser import (  # re-exported as itself, from where it is defined
    CALLS as CALLS,
)
from pyformula.parser import (
    CONSTANTS as CONSTANTS,
)
from pyformula.parser import (
    METHODS as METHODS,
)
from pyformula.parser import (
    PRIMARY as PRIMARY,
)
from pyformula.parser import (
    Parser as Parser,
)
from pyformula.parser import (
    _is_cast as _is_cast,
)
from pyformula.parser import (
    _is_function as _is_function,
)
from pyformula.parser import (
    _is_member as _is_member,
)
from pyformula.parser import (
    _is_reducer as _is_reducer,
)
from pyformula.parser import (
    _literal_number as _literal_number,
)
from pyformula.parser import (
    _literal_string as _literal_string,
)
from pyformula.parser import (
    _number as _number,
)
from pyformula.parser import (
    _registered as _registered,
)
from pyformula.parser import (
    _string as _string,
)
from pyformula.parser import (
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
