"""The implicit loop, worked out for every entry at once: :mod:`pyformula.loops`.

The loop's rule, from the language's own documentation, is that every dimension of every
branch loops unless an index is written for it, that dimensions are matched left to
right across branches, and that the loop runs to the shortest of them.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.columns import (  # re-exported as itself, from where it is defined
    Layout as Layout,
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
    Node as Node,
)

__all__ = [
    "Cursor",
    "Layout",
    "Node",
    "Scope",
    "Space",
    "both",
]
