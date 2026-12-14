"""A loop that fills a histogram from draws, through functions of the macro's own.

``for (int i = 0; i < n; i++) { double x = smeared(shape); h->Fill(x); }`` cannot be drawn
all at once as :mod:`.fill_loops`' loops are: how many numbers a turn takes is for
``smeared`` to say. But its fills can wait. If nothing in a turn looks at the histogram,
they may as well be kept, and added at the end as one ``Fill`` of arrays - the same bins and
moments to the last bit, at a fraction of the cost of each ``Fill`` alone.

Nothing looks at it where a turn does nothing but arithmetic on numbers, draws from a
generator, and calls to the mathematics library and to functions that do only such things
themselves. That is what is looked for here; any other loop is written as it is.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from ..pycxx.ctype import CType
from ..pycxx.loops import descendants
from ..pycxx.nodes import (
    Assign,
    Binary,
    Block,
    Break,
    Call,
    Cast,
    Comma,
    Continue,
    DeclStmt,
    DoWhile,
    Empty,
    Expr,
    ExprStmt,
    For,
    Function,
    If,
    Index,
    InitList,
    Literal,
    Member,
    Name,
    Node,
    Return,
    Stmt,
    Ternary,
    Unary,
    VarDecl,
    While,
)
from ..pycxx.program import children
from .fill_loops import DRAWS, RANDOMS, Typeof

__all__ = ["gathered_fills"]

#: What a quiet turn is made of, besides names, calls and what a ``Member`` draws.
QUIET = (Assign, Binary, Block, Break, Comma, Continue, DeclStmt, DoWhile, Empty, ExprStmt, For,
         If, Index, InitList, Literal, Return, Ternary, Unary, While)  # fmt: skip
#: ``TRandom``'s methods that only draw: those of one number, and those that fill in several.
METHODS = DRAWS | {"Rannor", "Circle", "Sphere"}
#: ``<cmath>``'s functions, and ``<algorithm>``'s two, which know nothing of histograms.
MATHS = frozenset(
    """abs acos asin atan atan2 cbrt ceil cos cosh erf erfc exp expm1 fabs floor fmod hypot log
    log10 log1p max min pow round sin sinh sqrt tan tanh trunc""".split()
)
#: The histograms whose fills are kept.
HISTOGRAMS = ("TH1", "TH2", "TH3")


def gathered_fills(body: Stmt, counter: VarDecl, program: Any, typeof: Typeof) -> list[Member]:
    """The ``h->Fill`` of every statement of a loop's ``body`` that fills ``h``, when its fills
    can wait until the loop is done; nothing at all when they cannot."""
    fills = list(_fills(body, typeof))
    held = {_held(fill) for fill in fills}
    if len(held) != 1 or len({len(fill.args) for fill in fills}) != 1:
        return []
    funcs = [fill.func for fill in fills if isinstance(fill.func, Member)]
    turn = _Quiet(program, typeof, {counter.name: counter.ctype}, funcs)
    return funcs if turn.quiet(body) else []


def _fills(body: Stmt, typeof: Typeof) -> Iterator[Call]:
    """Each ``h->Fill(...);`` a turn may come to, but for those of a loop within it - which
    may be written better by itself."""
    if isinstance(body, Block):
        for stmt in body.body:
            yield from _fills(stmt, typeof)
    elif isinstance(body, If):
        for branch in (body.then, body.orelse):
            if branch is not None:
                yield from _fills(branch, typeof)
    elif isinstance(body, ExprStmt) and isinstance(body.expr, Call):
        if _held(body.expr) is not None and _histogram(body.expr, typeof):
            yield body.expr


def _held(call: Call) -> str | None:
    """``h``, of ``h->Fill(...)``."""
    func = call.func
    if not isinstance(func, Member) or func.name != "Fill" or not call.args:
        return None
    return func.obj.last if isinstance(func.obj, Name) and len(func.obj.parts) == 1 else None


def _histogram(call: Call, typeof: Typeof) -> bool:
    assert isinstance(call.func, Member)
    owner = typeof(call.func.obj)
    return owner is not None and not owner.dims and owner.name.startswith(HISTOGRAMS)


class _Quiet:
    """Whether code does nothing but arithmetic and draws, in the names one function has."""

    def __init__(
        self, program: Any, typeof: Typeof, own: dict[str, CType], fills: Iterable[Member] = (),
        asked: set[str] | None = None,
    ) -> None:  # fmt: skip
        self.program, self.typeof = program, typeof
        #: The names declared in the code itself, which nothing outside it can stand for.
        self.own = own
        self.fills = list(map(id, fills))
        #: The program's functions asked about so far: one that calls itself is asked once.
        self.asked: set[str] = set() if asked is None else asked

    def quiet(self, node: Node) -> bool:
        """Is everything ``node`` does arithmetic, a draw, or a fill that may wait?"""
        self.own.update({decl.name: decl.ctype for decl in (node, *descendants(node))
                         if isinstance(decl, VarDecl)})  # fmt: skip
        return self._node(node)

    def _node(self, node: Node) -> bool:
        if isinstance(node, Name):
            return self._number(node)
        if isinstance(node, Call):
            return self._called(node)
        if isinstance(node, VarDecl):
            plain = node.ctype.is_auto or node.ctype.arithmetic
            return plain and not node.binding and self._parts(node)
        if isinstance(node, Cast):
            return node.ctype.arithmetic and self._node(node.operand)
        return isinstance(node, QUIET) and self._parts(node)

    def _parts(self, node: Node) -> bool:
        """The same of each thing directly in ``node``."""
        return all(map(self._node, children(node)))

    def _number(self, node: Name) -> bool:
        """A number, or an array of them. A pointer from outside the code is neither: it may
        point into the histogram. What the code declares is looked at where it does."""
        found = self.typeof(node)
        if found is None:
            return len(node.parts) == 1 and node.last in self.own
        return not found.pointer and found.arithmetic

    def _called(self, node: Call) -> bool:
        func = node.func
        if isinstance(func, Member):
            return (id(func) in self.fills or self._draw(func)) and self._numbers(node.args)
        return isinstance(func, Name) and not func.targs and self._named(func, node.args)

    def _named(self, func: Name, args: list[Expr]) -> bool:
        """A call by name: of the program's own function, which may be handed a generator, or
        of the mathematics library's."""
        if func.last in self.program.functions and len(func.parts) == 1:
            given = [arg for arg in args if not self._generator(arg)]
            return self._numbers(given) and self._function(func.last)
        return _mathematics(func) and self._numbers(args)

    def _numbers(self, args: list[Expr]) -> bool:
        return all(map(self._node, args))

    def _draw(self, func: Member) -> bool:
        """``r->Gaus`` of a generator, by whichever name the code has for it."""
        return func.name in METHODS and self._generator(func.obj)

    def _generator(self, node: Expr) -> bool:
        """``r``, ``&r`` or ``gRandom``: a generator, by its name."""
        if isinstance(node, Unary) and node.op == "&":
            node = node.operand
        if not isinstance(node, Name):
            return False
        owner = self.own.get(node.last) or self.typeof(node)
        if owner is None:
            return node.last == "gRandom"
        return owner.name in RANDOMS and not owner.dims

    def _function(self, name: str) -> bool:
        """Are the program's functions called ``name`` quiet, every one?"""
        if name in self.asked:
            return True
        self.asked.add(name)
        bodies = [(one, one.body) for one in self.program.functions[name] if one.body is not None]
        return bool(bodies) and all(self._quiet_body(*one) for one in bodies)

    def _quiet_body(self, function: Function, body: Block) -> bool:
        params = {param.name: param.ctype for param in function.params if param.name}
        if function.template or not all(map(_passed, params.values())):
            return False
        return _Quiet(self.program, self._global, params, (), self.asked).quiet(body)

    def _global(self, node: Any) -> CType | None:
        """The type of one of the program's globals, which is what a function's body means by
        a name it does not declare."""
        found = self.program.globals.get(node.last) if len(node.parts) == 1 else None
        return None if found is None else found.ctype


def _mathematics(func: Name) -> bool:
    """``TMath::Abs``, ``std::sqrt`` or ``sqrt``."""
    if func.parts[0] == "TMath":
        return True
    return func.last in MATHS and func.parts[0] in ("std", func.last)


def _passed(ctype: CType) -> bool:
    """What a quiet function may be given: numbers, and a generator."""
    return ctype.arithmetic or ctype.name in RANDOMS
