"""The facts about loops and switches the statement emitter decides its Python by.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.loops import (
    LOOPS as LOOPS,
)
from pycxx.loops import (
    READ_ONLY as READ_ONLY,
)
from pycxx.loops import (
    Assign as Assign,
)
from pycxx.loops import (
    Binary as Binary,
)
from pycxx.loops import (
    Block as Block,
)
from pycxx.loops import (
    Break as Break,
)
from pycxx.loops import (
    Call as Call,
)
from pycxx.loops import (
    Case as Case,
)
from pycxx.loops import (
    Continue as Continue,
)
from pycxx.loops import (
    DoWhile as DoWhile,
)
from pycxx.loops import (
    Expr as Expr,
)
from pycxx.loops import (
    ExprStmt as ExprStmt,
)
from pycxx.loops import (
    For as For,
)
from pycxx.loops import (
    Lambda as Lambda,
)
from pycxx.loops import (
    Literal as Literal,
)
from pycxx.loops import (
    Member as Member,
)
from pycxx.loops import (
    Name as Name,
)
from pycxx.loops import (
    Node as Node,
)
from pycxx.loops import (
    RangeFor as RangeFor,
)
from pycxx.loops import (
    Return as Return,
)
from pycxx.loops import (
    Stmt as Stmt,
)
from pycxx.loops import (
    Switch as Switch,
)
from pycxx.loops import (
    Throw as Throw,
)
from pycxx.loops import (
    Unary as Unary,
)
from pycxx.loops import (
    While as While,
)
from pycxx.loops import (
    _changed_receivers as _changed_receivers,
)
from pycxx.loops import (
    _is as _is,
)
from pycxx.loops import (
    _literal_step as _literal_step,
)
from pycxx.loops import (
    _read_only as _read_only,
)
from pycxx.loops import (
    _stable_call as _stable_call,
)
from pycxx.loops import (
    active as active,
)
from pycxx.loops import (
    assigned_names as assigned_names,
)
from pycxx.loops import (
    bound_of as bound_of,
)
from pycxx.loops import (
    cases as cases,
)
from pycxx.loops import (
    children as children,
)
from pycxx.loops import (
    descendants as descendants,
)
from pycxx.loops import (
    ends_in_jump as ends_in_jump,
)
from pycxx.loops import (
    is_literal_step as is_literal_step,
)
from pycxx.loops import (
    jumps as jumps,
)
from pycxx.loops import (
    stable as stable,
)
from pycxx.loops import (
    without_break as without_break,
)

from pycxx import loops as _engine

__all__ = [
    "Assign",
    "Binary",
    "Block",
    "Break",
    "Call",
    "Case",
    "Continue",
    "DoWhile",
    "Expr",
    "ExprStmt",
    "For",
    "LOOPS",
    "Lambda",
    "Literal",
    "Member",
    "Name",
    "Node",
    "READ_ONLY",
    "RangeFor",
    "Return",
    "Stmt",
    "Switch",
    "Throw",
    "Unary",
    "While",
    "active",
    "assigned_names",
    "bound_of",
    "cases",
    "children",
    "descendants",
    "ends_in_jump",
    "is_literal_step",
    "jumps",
    "stable",
    "without_break",
]

import sys as _sys

_sys.modules[__name__] = _engine
