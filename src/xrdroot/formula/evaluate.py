"""One pass over the loop: :mod:`pyformula.evaluate`.

The tree walked with a scope per level of the implicit loop, giving a value and a
mask per entry or per element, and the special names - ``Entry$``,
``Iteration$``, ``Entries$``, ``LocalEntry$`` - answered from the numbers the
caller supplies.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.binding import (  # re-exported as itself, from where it is defined
    Specs as Specs,
    column as column,
    explicit as explicit,
    levels as levels,
    varies as varies,
)
from pyformula.columns import (  # re-exported as itself, from where it is defined
    Layout as Layout,
)
from pyformula.evaluate import (  # re-exported as itself, from where it is defined
    Evaluator as Evaluator,
    Member as Member,
    Numbers as Numbers,
    REDUCERS as REDUCERS,
    SPECIALS as SPECIALS,
    VALUES as VALUES,
    Value as Value,
    _count as _count,
    _counted as _counted,
    _entries as _entries,
    _entry as _entry,
    _extreme as _extreme,
    _iteration as _iteration,
    _length as _length,
    _local_entry as _local_entry,
    _runs as _runs,
    _sum as _sum,
    lift as lift,
)
from pyformula.functions import (  # re-exported as itself, from where it is defined
    CASTS as CASTS,
    FUNCTIONS as FUNCTIONS,
    STRING_FUNCTIONS as STRING_FUNCTIONS,
)
from pyformula.loops import (  # re-exported as itself, from where it is defined
    Cursor as Cursor,
    Scope as Scope,
    Space as Space,
    both as both,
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
    children as children,
)
from pyformula.ops import (  # re-exported as itself, from where it is defined
    as_index as as_index,
    binary as binary,
    cast as cast,
    is_text as is_text,
    real as real,
    truth as truth,
    unary as unary,
)

__all__ = [
    "Alt",
    "Binary",
    "CASTS",
    "Call",
    "Cast",
    "Cursor",
    "Evaluator",
    "FUNCTIONS",
    "Layout",
    "Member",
    "Node",
    "Number",
    "Numbers",
    "REDUCERS",
    "Reduce",
    "Ref",
    "SPECIALS",
    "STRING_FUNCTIONS",
    "Scope",
    "Size",
    "Space",
    "Special",
    "Specs",
    "Ternary",
    "Text",
    "Unary",
    "VALUES",
    "Value",
    "as_index",
    "binary",
    "both",
    "cast",
    "children",
    "column",
    "explicit",
    "is_text",
    "levels",
    "lift",
    "real",
    "truth",
    "unary",
    "varies",
]
