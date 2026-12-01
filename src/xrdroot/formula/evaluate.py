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
)
from pyformula.binding import (
    column as column,
)
from pyformula.binding import (
    explicit as explicit,
)
from pyformula.binding import (
    levels as levels,
)
from pyformula.binding import (
    varies as varies,
)
from pyformula.columns import (  # re-exported as itself, from where it is defined
    Layout as Layout,
)
from pyformula.evaluate import (
    REDUCERS as REDUCERS,
)
from pyformula.evaluate import (
    SPECIALS as SPECIALS,
)
from pyformula.evaluate import (
    VALUES as VALUES,
)
from pyformula.evaluate import (  # re-exported as itself, from where it is defined
    Evaluator as Evaluator,
)
from pyformula.evaluate import (
    Member as Member,
)
from pyformula.evaluate import (
    Numbers as Numbers,
)
from pyformula.evaluate import (
    Value as Value,
)
from pyformula.evaluate import (
    _count as _count,
)
from pyformula.evaluate import (
    _counted as _counted,
)
from pyformula.evaluate import (
    _entries as _entries,
)
from pyformula.evaluate import (
    _entry as _entry,
)
from pyformula.evaluate import (
    _extreme as _extreme,
)
from pyformula.evaluate import (
    _iteration as _iteration,
)
from pyformula.evaluate import (
    _length as _length,
)
from pyformula.evaluate import (
    _local_entry as _local_entry,
)
from pyformula.evaluate import (
    _runs as _runs,
)
from pyformula.evaluate import (
    _sum as _sum,
)
from pyformula.evaluate import (
    lift as lift,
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
from pyformula.loops import (  # re-exported as itself, from where it is defined
    Cursor as Cursor,
)
from pyformula.loops import (
    Scope as Scope,
)
from pyformula.loops import (
    Space as Space,
)
from pyformula.loops import (
    both as both,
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
from pyformula.nodes import (
    children as children,
)
from pyformula.ops import (  # re-exported as itself, from where it is defined
    as_index as as_index,
)
from pyformula.ops import (
    binary as binary,
)
from pyformula.ops import (
    cast as cast,
)
from pyformula.ops import (
    is_text as is_text,
)
from pyformula.ops import (
    real as real,
)
from pyformula.ops import (
    truth as truth,
)
from pyformula.ops import (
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
