"""A loop that draws until it likes what it drew, which can be searched for instead.

``do { double tau = a + b; x = r->Exp(tau) + r->Gaus(0, s); } while (x <= 0 || x >= 1);``
is how a simulation keeps a smeared quantity in its range. Where the range is narrow, or the
event one the smearing seldom leaves in it, the loop turns hundreds of times an event. What
each turn would draw is known from where in the generator's stream it starts, so the first
to be kept can be looked for among them all (:mod:`xrdroot.random.ahead`). This finds the
loops that are such; :mod:`xrdroot.pycint.emit` writes them.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..pycxx.nodes import (
    Assign,
    Binary,
    Block,
    Call,
    DoWhile,
    Expr,
    ExprStmt,
    Member,
    Name,
    Node,
    Stmt,
    Unary,
)
from ..pycxx.program import walk
from .fill_loops import Plan, Typeof

__all__ = ["Rejection", "drawn_as", "rejection"]

#: The draws whose numbers are known ahead, as :data:`xrdroot.random.ahead.STEPS` has them.
KNOWN = frozenset(("Rndm", "Uniform", "Exp", "Gaus"))
#: What a loop may ask of the number it made, and how the answers may be joined.
ASKED, JOINED = frozenset(("<", "<=", ">", ">=")), {"||": "|", "&&": "&"}


@dataclass(eq=False)
class Rejection:
    """The loop: what it works out first, the same on every turn, the variable it fills, what
    from, the draws in that in order, each with the method it is of, and what makes it turn
    again."""

    first: list[Stmt]
    target: Name
    value: Expr
    draws: list[tuple[Call, Member]]
    cond: Expr


def rejection(node: DoWhile, typeof: Typeof) -> Rejection | None:
    """The rejection loop ``node`` is, if it is nothing but that."""
    first, last = _parts(node.body)
    if last is None or not isinstance(last.target, Name):
        return None
    target, plan = last.target, Plan("", typeof)
    if not _double(typeof, target) or not _fixed(first, plan) or not plan.plain(last.value):
        return None
    draws = _of_one_generator(plan.draws)
    if not draws or not _of_what_was_made(node.cond, target, plan, (*first, last.value)):
        return None
    return Rejection(first, target, last.value, draws, node.cond)


def _of_what_was_made(cond: Expr, target: Name, plan: Plan, made: tuple[Node, ...]) -> bool:
    """Is the loop turned by what it ``made`` this time, and that made of nothing before it?"""
    if any(_names(node, target.last) for node in made):
        return False
    return _names(cond, target.last) and _asked(cond, plan)


def _double(typeof: Typeof, target: Name) -> bool:
    """Is ``target`` a ``double``, which keeps what it is given as it is?"""
    held = typeof(target)
    return held is not None and held.name == "double" and held.scalar


def _fixed(first: list[Stmt], plan: Plan) -> bool:
    """Does a body first work out only what is the same on every turn?"""
    return all(plan.temporary(stmt) for stmt in first) and not plan.draws


def _parts(body: Stmt) -> tuple[list[Stmt], Assign | None]:
    """What a body declares first, and the assignment it ends with, if it is those."""
    stmts = body.body if isinstance(body, Block) else [body]
    last = stmts[-1] if stmts else None
    found = last.expr if isinstance(last, ExprStmt) else None
    if not isinstance(found, Assign) or found.op != "=":
        return [], None
    return stmts[:-1], found


def _of_one_generator(draws: list[Call]) -> list[tuple[Call, Member]]:
    """The draws, each with its method, if all are of one generator and known ahead."""
    found = [(draw, draw.func) for draw in draws if isinstance(draw.func, Member)]
    names = {func.obj.last for _, func in found if isinstance(func.obj, Name)}
    return found if len(names) == 1 and all(func.name in KNOWN for _, func in found) else []


def _names(node: Node, name: str) -> bool:
    """Is ``name`` read anywhere in ``node``?"""
    return any(isinstance(one, Name) and one.last == name for one in walk(node))


def _asked(cond: Expr, plan: Plan) -> bool:
    """Is ``cond`` comparisons, joined by ``||`` and ``&&``, of what stays the same and the
    number made? Arrays of numbers are then compared as each would be."""
    if not isinstance(cond, Binary):
        return False
    if cond.op in JOINED:
        return _asked(cond.left, plan) and _asked(cond.right, plan)
    if cond.op not in ASKED:
        return False
    before = len(plan.draws)
    return plan.plain(cond.left) and plan.plain(cond.right) and len(plan.draws) == before


def drawn_as(value: Expr, names: dict[int, str]) -> Expr:
    """``value`` with each draw in it as the name ``names`` has for it, by its ``id``."""
    if isinstance(value, Call):
        return Name(value.where, [names[id(value)]])
    if isinstance(value, Binary):
        return replace(value, left=drawn_as(value.left, names), right=drawn_as(value.right, names))
    if isinstance(value, Unary):
        return replace(value, operand=drawn_as(value.operand, names))
    return value
