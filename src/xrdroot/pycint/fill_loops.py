"""A loop filling histograms from ROOT's random draws, which can be written all at once.

``for (int i = 0; i < n; ++i) h->Fill(gRandom->Gaus());`` draws ``n`` numbers,
one at a time, and fills each in turn. ``TRandom``'s draws take ``n`` for an
array of the stream's next ``n``, and a histogram's ``Fill`` of arrays fills
each in turn to the last bit - so the loop is the same as one draw of ``n``
and one ``Fill`` of them, without a turn of Python for each. This finds the
loops that are; :mod:`xrdroot.pycint.emit` writes them. So is a loop that does nothing
with its draws, and leaves the last of them behind (:func:`last_draw`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..pycxx.loops import descendants
from ..pycxx.nodes import (
    Assign,
    Binary,
    Block,
    Call,
    DeclStmt,
    Expr,
    ExprStmt,
    Literal,
    Member,
    Name,
    Stmt,
    Unary,
)

__all__ = ["LastDraw", "Plan", "Typeof", "VectorDraw", "last_draw", "vector_fill"]

#: ``TRandom``'s draws that take ``n`` for an array of them, the stream's next ``n`` in order.
DRAWS = frozenset(
    "Rndm Uniform Gaus Exp Landau Integer Poisson PoissonD BreitWigner Binomial".split()
)
#: The generators, and the global one, whose draws those are.
RANDOMS = frozenset(
    """TRandom TRandom1 TRandom2 TRandom3 TRandomMixMax TRandomMixMax17 TRandomMixMax256
    TRandomRanlux48 TRandomRanluxpp""".split()
)
#: What else a macro draws numbers from, one a call with nothing given: what its methods are.
SOURCES = {"TF1": ("GetRandom",), "TUnuran": ("Sample", "SampleDiscr")}
#: The draws that are whole numbers.
INTEGRAL_DRAWS = frozenset(("Integer", "Poisson", "Binomial"))
#: The histograms - and ntuples - whose ``Fill`` of arrays is ``Fill`` of each in turn, to the
#: last bit.
HISTOGRAMS = ("TH1", "TH2", "TH3", "TNtuple")
#: What arithmetic on an array of draws stays plain Python arithmetic on.
ARITHMETIC = frozenset("+-*/")

Typeof = Callable[[Any], Any]


@dataclass(eq=False)
class VectorDraw:
    """A fill loop's draw: the call, and the two variables ``Rannor`` draws into, if it is
    that - which keep the last turn's pair once the loop is done, as they would."""

    call: Call
    cells: tuple[str, ...]


def vector_fill(body: Stmt, counter: str, typeof: Typeof) -> VectorDraw | None:
    """The one random draw a loop body fills histograms from, when the body is nothing but
    that: floating temporaries declared from the draw and arithmetic on it, and a ``Fill``
    of each of one or more histograms with them, every other value the same on every
    turn - or ``Rannor(a, b)`` first, and the temporaries and the fills from ``a`` and
    ``b``. ``n`` draws at once and one ``Fill`` of the arrays per histogram are then the
    loop to the last bit, and the loop is written that way; any other body is ``None``,
    and written as the loop.
    """
    stmts = body.body if isinstance(body, Block) else [body]
    plan = Plan(counter, typeof)
    pair = plan.rannor(stmts[0]) if stmts else None
    if pair is not None:
        return _paired(plan, pair, stmts[1:])
    found = plan.scanned(stmts) and len(plan.draws) == 1
    return VectorDraw(plan.draws[0], ()) if found else None


def _paired(plan: Plan, pair: Call, rest: list[Stmt]) -> VectorDraw | None:
    """A body that ``Rannor`` begins: with fills from its pair after it, or nothing more."""
    if rest and (not plan.scanned(rest) or plan.draws):
        return None
    return VectorDraw(pair, _cells_of(pair))


@dataclass(eq=False)
class LastDraw:
    """``x = r->Gaus(0, 1);``: the variable, the method that draws, and what it is given, and
    whether the variable is single precision, which the last draw is rounded to."""

    target: Name
    single: bool
    draw: Member
    args: list[Expr]


def last_draw(body: Stmt, counter: str, typeof: Typeof) -> LastDraw | None:
    """The draw a loop body is, when it is nothing but ``x = r->Gaus(0, 1);`` and what it is
    given is the same on every turn - ``Rndm``'s argument, which it ignores, aside."""
    kept = _kept(body)
    if kept is None:
        return None
    target, func, args = kept
    held = typeof(target)
    if held is None or held.name not in ("double", "float") or not held.scalar:
        return None
    if not Plan(counter, typeof).repeats(func, args, target.last):
        return None
    return LastDraw(target, held.name == "float", func, args)


def _kept(body: Stmt) -> tuple[Name, Member, list[Expr]] | None:
    """``x``, ``r->Gaus`` and what it is given, of a body that is ``x = r->Gaus(0, 1);``."""
    found = _alone(body)
    if not isinstance(found, Assign) or found.op != "=" or not isinstance(found.value, Call):
        return None
    target, func = found.target, found.value.func
    if not isinstance(target, Name) or not isinstance(func, Member):
        return None
    return target, func, [] if func.name == "Rndm" else found.value.args


def _alone(body: Stmt) -> Expr | None:
    """The expression a body is, when it is nothing but one."""
    stmts = body.body if isinstance(body, Block) else [body]
    only = stmts[0] if len(stmts) == 1 else None
    return only.expr if isinstance(only, ExprStmt) else None


def _fill_of(stmt: Stmt, typeof: Typeof) -> Call | None:
    """The ``Fill`` a statement is, if it is one."""
    if not isinstance(stmt, ExprStmt) or not isinstance(stmt.expr, Call):
        return None
    return stmt.expr if _is_fill(stmt.expr, typeof) else None


def _cells_of(call: Call) -> tuple[str, ...]:
    """The names ``Rannor(a, b)`` draws into."""
    return tuple(arg.last for arg in call.args if isinstance(arg, Name))


def _is_fill(expr: Call, typeof: Typeof) -> bool:
    """``h->Fill(...)`` of a histogram the macro declared as one."""
    if not isinstance(expr.func, Member):
        return False
    if expr.func.name != "Fill" or not isinstance(expr.func.obj, Name) or not expr.args:
        return False
    owner = typeof(expr.func.obj)
    return owner is not None and not owner.dims and owner.name.startswith(HISTOGRAMS)


def _temporary(stmt: Stmt) -> Any:
    """``double x = ...;`` - one floating value, declared with what it starts as."""
    if not isinstance(stmt, DeclStmt) or len(stmt.decls) != 1:
        return None
    decl = stmt.decls[0]
    ctype = decl.ctype
    if decl.style != "=" or decl.init is None or decl.static or decl.binding is not None:
        return None
    return decl if ctype is not None and ctype.scalar and ctype.floating else None


def _promoted(left: str | None, right: str | None) -> str | None:
    """What C computes an operation on the two kinds in: floating if either is."""
    if "float" in (left, right):
        return "float"
    return None if None in (left, right) else "int"


class Plan:
    """What a fill loop's expressions may hold, and the draw and the temporaries met."""

    def __init__(self, counter: str, typeof: Typeof) -> None:
        self.counter, self.typeof = counter, typeof
        self.draws: list[Call] = []
        #: The temporaries declared so far - floating, every one - and those holding arrays.
        self.temps: set[str] = set()
        self.vectors: set[str] = set()

    def temporary(self, stmt: Stmt) -> bool:
        """Is ``stmt`` a floating temporary declared from plain values? Then it is kept, as
        holding an array when the draw is among them."""
        decl = _temporary(stmt)
        if decl is None or not self.plain(decl.init):
            return False
        self.temps.add(decl.name)
        if self.vectored(decl.init):
            self.vectors.add(decl.name)
        return True

    def rannor(self, stmt: Stmt) -> Call | None:
        """``r.Rannor(a, b);`` into two floating variables of the macro's, the draw a body
        may begin with: ``a`` and ``b`` hold arrays from then on."""
        if not isinstance(stmt, ExprStmt) or not isinstance(stmt.expr, Call):
            return None
        call = stmt.expr
        func = call.func
        if not isinstance(func, Member) or func.name != "Rannor" or not self._generator(func):
            return None
        names = _cells_of(call)
        if not self._pair(names, call.args):
            return None
        self.temps.update(names)
        self.vectors.update(names)
        return call

    def _pair(self, names: tuple[str, ...], args: list[Expr]) -> bool:
        """Two different floating variables of the macro's, neither the counter."""
        if len(names) != 2 or len(args) != 2 or len(set(names)) != 2 or self.counter in names:
            return False
        return all(self.kind(arg) == "float" for arg in args)

    def scanned(self, stmts: list[Stmt]) -> bool:
        """Are ``stmts`` fills and temporaries, each fill of plain values with the draw among
        them and of a histogram of its own, and at least one of them a fill?"""
        fills: list[Call] = []
        for stmt in stmts:
            fill = _fill_of(stmt, self.typeof)
            if fill is not None:
                fills.append(fill)
            elif not self.temporary(stmt):
                return False
        return bool(fills) and self.distinct(fills) and all(map(self.fills, fills))

    @staticmethod
    def distinct(fills: list[Call]) -> bool:
        """Does each ``Fill`` fill a histogram of its own? Twice into one, the entries would
        be summed in another order than the loop's."""
        receivers = [fill.func.obj.last for fill in fills if isinstance(fill.func, Member)
                     and isinstance(fill.func.obj, Name)]  # fmt: skip
        return len(set(receivers)) == len(fills)

    def fills(self, fill: Call) -> bool:
        """Is the ``Fill`` of plain values, one of them from the draw?"""
        if not all(self.plain(arg) for arg in fill.args):
            return False
        return any(self.vectored(arg) for arg in fill.args)

    def plain(self, expr: Expr) -> bool:
        """Numbers, names but the counter's, arithmetic, and the one draw of a generator."""
        if isinstance(expr, Literal):
            return expr.kind in ("int", "float", "char")
        if isinstance(expr, Name):
            found = self.typeof(expr)
            return expr.last != self.counter and (found is None or found.scalar)
        if isinstance(expr, Unary):
            return expr.op in ("-", "+") and self.plain(expr.operand)
        if isinstance(expr, Binary):
            return self._arithmetic(expr)
        return isinstance(expr, Call) and self._draw(expr)

    def _arithmetic(self, expr: Binary) -> bool:
        """``+ - * /`` of plain values; with an array among them, floating in C - so that
        NumPy's arithmetic is C's - and a division the emitter can see is floating, so that
        it writes ``/`` rather than the helper that tells integers apart at run time."""
        if expr.op not in ARITHMETIC or not self.plain(expr.left) or not self.plain(expr.right):
            return False
        if not self.vectored(expr):
            return True
        if self.kind(expr) != "float":
            return False
        return expr.op != "/" or self.seen_floating(expr.left) or self.seen_floating(expr.right)

    def kind(self, expr: Expr) -> str | None:
        """``float`` or ``int``, as C computes ``expr``, a temporary's being its declaration's
        and a draw's its distribution's; ``None`` for a name whose type is not known."""
        if isinstance(expr, Literal):
            return "float" if expr.kind == "float" else "int"
        if isinstance(expr, Name):
            return self._kind_of_name(expr)
        if isinstance(expr, Unary):
            return self.kind(expr.operand)
        if isinstance(expr, Binary):
            return _promoted(self.kind(expr.left), self.kind(expr.right))
        assert isinstance(expr, Call) and isinstance(expr.func, Member)
        return "int" if expr.func.name in INTEGRAL_DRAWS else "float"

    def _kind_of_name(self, expr: Name) -> str | None:
        if expr.last in self.temps:
            return "float"
        found = self.typeof(expr)
        return None if found is None else ("float" if found.floating else "int")

    def seen_floating(self, expr: Expr) -> bool:
        """Will the emitter, writing ``expr`` after the temporaries are declared, know it is
        floating? A draw it does not know the type of; the rest it does."""
        if isinstance(expr, Literal):
            return expr.kind == "float"
        if isinstance(expr, Name):
            return expr.last in self.temps or self.kind(expr) == "float"
        if isinstance(expr, Unary):
            return self.seen_floating(expr.operand)
        if isinstance(expr, Binary):
            return self.seen_floating(expr.left) or self.seen_floating(expr.right)
        return False

    def _draw(self, expr: Call) -> bool:
        """``r.Gaus(...)``, ``gRandom->Rndm()``: a draw from a generator, of fixed arguments."""
        func = expr.func
        if not isinstance(func, Member) or func.name not in DRAWS or not self._generator(func):
            return False
        if not all(self.plain(arg) and not self.vectored(arg) for arg in expr.args):
            return False
        self.draws.append(expr)
        return True

    def repeats(self, func: Member, args: list[Expr], target: str) -> bool:
        """Is ``func`` a draw, given no draw and not ``target``, which the last turn changed?"""
        owner = self.typeof(func.obj) if isinstance(func.obj, Name) else None
        if owner is not None and func.name in SOURCES.get(owner.name, ()):
            return not args and not owner.dims
        if func.name not in DRAWS or not self._generator(func):
            return False
        self.vectors.add(target)
        return all(self.plain(arg) and not self.vectored(arg) for arg in args)

    def _generator(self, func: Member) -> bool:
        """Is the method's object a ``TRandom`` the macro declared, or ``gRandom``?"""
        if not isinstance(func.obj, Name):
            return False
        owner = self.typeof(func.obj)
        if owner is None:
            return func.obj.last == "gRandom"
        return owner.name in RANDOMS and not owner.dims

    def vectored(self, expr: Expr) -> bool:
        """Does ``expr`` take the draw's value - an array, once the loop is written as one?"""
        for node in (expr, *descendants(expr)):
            if isinstance(node, Call) or (isinstance(node, Name) and node.last in self.vectors):
                return True
        return False
