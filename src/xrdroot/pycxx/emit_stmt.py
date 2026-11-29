"""C++ statements as Python statements, one C++ line's worth at a time.

Blocks become indentation, ``if``/``while`` stay themselves, a counted
``for`` whose bound cannot change becomes ``for i in range(...)`` and any
other ``for`` a ``while`` with its step written at the end and before each
``continue``. A ``do``-``while`` is a ``while True`` that tests at the
bottom, a ``switch`` an ``if``/``elif`` chain - or, when a case falls into
the next, a one-pass loop that keeps falling. Each line written remembers
the C++ line it came from.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar

from .base import P
from .ctype import CType
from .dialect import active
from .emit_calls import CallEmitter
from .emit_expr import ARITHMETIC_WRAPS, OVERFLOWING
from .errors import Refusal, Where
from .infer import arithmetic_result
from .loops import (
    assigned_names,
    bound_of,
    cases,
    ends_in_jump,
    is_literal_step,
    jumps,
    stable,
    without_break,
)
from .nodes import (
    Assign,
    Binary,
    Block,
    Break,
    Call,
    Case,
    ClassDecl,
    Comma,
    Continue,
    DeclStmt,
    Delete,
    DoWhile,
    Empty,
    EnumDecl,
    Expr,
    ExprStmt,
    For,
    Goto,
    If,
    Index,
    InitList,
    Label,
    Literal,
    Member,
    Name,
    RangeFor,
    Return,
    Stmt,
    Switch,
    Throw,
    Try,
    Typedef,
    Unary,
    VarDecl,
    While,
)

__all__ = ["StmtEmitter", "Loop", "STOPS"]

#: What a map's range-for visits: a ``pair<const K, V>``, whose fields are the entry's key
#: and value - ``kv.first`` and ``kv.second``, which the map's own arguments give the types of.
_MAP_TEMPLATES = frozenset({
    "map", "multimap", "unordered_map", "unordered_multimap",
    "set", "multiset", "unordered_set", "unordered_multiset",
})  # fmt: skip


def _map_entry(ctype: CType | None) -> CType | None:
    """The ``pair`` a range-for over a map visits, or ``None`` when ``ctype`` is no map."""
    if ctype is None or ctype.pointer or ctype.dims:
        return None
    if ctype.name.split("::")[-1] not in _MAP_TEMPLATES or len(ctype.args) < 1:
        return None
    key = ctype.args[0]
    value = ctype.args[1] if len(ctype.args) > 1 else key
    assert isinstance(key, CType) and isinstance(value, CType), "a map's arguments are types"
    return CType("pair", args=[key, value])

#: The types a compound assignment must convert back into: rounded, wrapped or narrowed.
NARROW = frozenset(
    {
        "float",
        "short",
        "char",
        "signed char",
        "unsigned char",
        "unsigned short",
        "unsigned int",
        "unsigned long",
        "unsigned long long",
        "bool",
    }
)

#: The compound assignments a character written through a ``char*`` may be changed with.
CHAR_OPERATORS = frozenset({"+=", "-=", "&=", "|=", "^="})

#: For ``i op bound`` stepping up (``True``) or down: what ``range``'s stop adds to the bound.
STOPS = {
    ("<", True): "",
    (">", False): "",
    ("!=", True): "",
    ("!=", False): "",
    ("<=", True): " + 1",
    (">=", False): " - 1",
}


@dataclass
class Loop:
    """A loop or switch being written: what ``continue`` must do first, and what ``break`` means."""

    kind: str
    step: list[Expr] = field(default_factory=list)


def _moved_pointer(target: CType | None) -> bool:
    """Is ``p += n`` of this type a pointer moved along an array - which Python's ``+=`` on
    the array would instead add to each element of?"""
    return target is not None and target.is_pointer and not target.is_object_pointer


class StmtEmitter(CallEmitter):
    """The emitter's layer for statements."""

    loops: list[Loop]

    def local_variable(self, decl: VarDecl) -> None:
        raise NotImplementedError

    def local_class(self, decl: ClassDecl) -> None:
        raise NotImplementedError

    def local_enum(self, decl: EnumDecl) -> None:
        raise NotImplementedError

    def returns(self) -> Any:
        """The C++ type the function being written returns, or ``None``."""
        raise NotImplementedError

    def return_local(self, node: Return) -> bool:
        raise NotImplementedError

    def statement(self, node: Stmt) -> None:
        self._STATEMENTS[type(node)](self, node)

    def body(self, node: Stmt) -> None:
        """A statement as the indented body of the line just written."""
        with self.out.indented(), self.scoped():
            self.statement(node)

    def _block_statement(self, node: Block) -> None:
        with self.scoped():
            self.statements(node.body)

    def statements(self, body: list[Stmt]) -> None:
        """Statements in a row; after a local whose destructor does something, the rest in a
        ``try`` whose ``finally`` runs it - where C++ runs it, as the scope ends, whatever way.
        """
        for index, stmt in enumerate(body):
            declares = isinstance(stmt, DeclStmt) or (isinstance(stmt, ClassDecl) and bool(
                stmt.declarators))  # ``struct Raii {...} guard("x");``
            outer, self.destructed = self.destructed, [] if declares else None
            try:
                self.statement(stmt)
                ending = self.destructed
            finally:
                self.destructed = outer
            if ending:
                self._destroyed_after(body[index + 1 :], ending, stmt)
                return

    def _destroyed_after(self, rest: list[Stmt], ending: list[str], stmt: Stmt) -> None:
        self.out.line("try:", stmt.where)
        with self.out.indented():
            self.statements(rest)
        self.out.line("finally:", stmt.where)
        with self.out.indented():
            for name in reversed(ending):
                self.out.line(f"{name}._destruct()", stmt.where)

    #: The locals just declared whose destructors must run as their scope ends, or ``None``
    #: where no scope of statements is being written for them to end with.
    destructed: list[str] | None = None

    def _declarations(self, node: DeclStmt) -> None:
        for decl in node.decls:
            self.local_variable(decl)

    def _nothing(self, node: Stmt) -> None:
        pass

    def _class_statement(self, node: ClassDecl) -> None:
        self.local_class(node)

    def _enum_statement(self, node: EnumDecl) -> None:
        self.local_enum(node)

    # -- expression statements -------------------------------------------------

    def _expression(self, node: ExprStmt) -> None:
        self.expression_statement(node.expr)

    def expression_statement(self, expr: Expr) -> None:
        """``expr;``, with assignments, ``++`` and ``delete`` written as the statements they are."""
        special = self._EXPRESSIONS.get(type(expr))
        if special is not None and special(self, expr):
            return
        self.out.line(self.value(expr), expr.where)

    def _assign_statement(self, expr: Assign) -> bool:
        target = expr.target
        stored = self.stored_through(expr, result=False)
        if stored is not None:
            self.out.line(stored, expr.where)
            return True
        if self._character(target):
            self._character_store(expr)
            return True
        if self._through_char_pointer(target):
            self._put_char(expr)
            return True
        return self._plain_assignment(expr)

    def _plain_assignment(self, expr: Assign) -> bool:
        target = expr.target
        refusal = self._unassignable(target)
        if refusal is not None:
            raise self.refuse(refusal, expr)
        lhs = self._stored_into(target)
        if isinstance(target, Name):
            self.assigned(self.symbol(target))
        if lhs.startswith("getattr(") and lhs.endswith(")"):
            # ``pass = 0`` of a name that is a Python keyword, which only ``setattr`` can write.
            self.out.line(f"setattr({lhs[8:-1]}, {self.assigned_value(expr)})", expr.where)
            return True
        self.out.line(self._assignment(expr, lhs), expr.where)
        return True

    def _stored_into(self, target: Expr) -> str:
        """What an assignment stores into: ``*p`` of a ``char *`` as its first element, which
        reading it as a character of a string would not let be stored into."""
        if isinstance(target, Unary) and target.op == "*" and self._walks(target.operand):
            return f"{self.at(target.operand, P.POSTFIX)}[0]"
        value = self.value(target)
        inherited = _INHERITED_READ.fullmatch(value) if isinstance(target, Name) else None
        if inherited is None:
            return value
        # ``gDirectory = f`` inside a method of a class derived from a library's class: the
        # object has no member of that name - an ``fXxx`` would have been read from it - so
        # C++ finds the library's own global, which the host keeps. ``inherited(...)`` reads
        # it, but a call has no attribute to store in: the host is what is written.
        return self.attribute(inherited.group(2), inherited.group(1))

    def _assignment(self, expr: Assign, lhs: str) -> str:
        """The Python of ``lhs op= v``: a C string moved along by ``s += n``, Python's own
        ``op=`` where no C conversion is to be made, else the value stored anew."""
        if expr.op == "+=" and self._walks(expr.target):
            return f"{lhs} = {lhs}[{self.value(expr.value)}:]"
        if expr.op != "=" and self._in_place(expr):
            wrap = self._compound_wrap(expr)
            if wrap is not None:  # ``p *= 2`` of an int is ``p = i32(p * 2)``
                return f"{lhs} = {wrap}({lhs} {expr.op[:-1]} {self._operand(expr)})"
            return f"{lhs} {expr.op} {self._operand(expr)}"
        return f"{lhs} = {self.assigned_value(expr)}"

    def _compound_wrap(self, expr: Assign) -> str | None:
        """The conversion ``x op= v`` needs to stay in C++'s width - ``p *= 2`` of an ``int``.

        A compound assignment is the operation and the store, so an ``int`` that overflows
        must come back round here just as it does in ``p = p * 2``.
        """
        if expr.op[:-1] not in OVERFLOWING:
            return None
        found = arithmetic_result(self.typeof(expr.target), self.typeof(expr.value))
        return None if found is None else ARITHMETIC_WRAPS.get(found.name)

    def _operand(self, expr: Assign) -> str:
        """What ``x op= v`` applies: ``v``, or - appended to a string - the character a
        ``char`` is, which Python's ``str`` would not add as a number."""
        value = self.value(expr.value)
        if expr.op != "+=":
            return value
        target, added = self.typeof(expr.target), self.typeof(expr.value)
        if target is None or added is None or not _texts(target):
            return value
        chars = added.name in ("char", "signed char", "unsigned char")
        return f"cstr({value})" if chars and added.scalar else value

    def _character(self, target: Expr) -> bool:
        """Is ``target`` a character of a string that is a variable of its own - a char array
        or a ``std::string`` - which a new string can be stored in?"""
        if not isinstance(target, Index) or not isinstance(target.obj, (Name, Member, Index)):
            return False
        owner = self.typeof(target.obj)
        if owner is None or not owner.is_string or (owner.pointer and not owner.dims):
            return False
        symbol = self.symbol(target.obj) if isinstance(target.obj, Name) else None
        return symbol is None or symbol.kind != "param" or symbol.cell

    def _character_store(self, expr: Assign) -> None:
        """``s[i] = c``: ``s`` given the string with that character changed."""
        assert isinstance(expr.target, Index)
        obj = expr.target.obj
        owner = self.typeof(obj)
        terminated = owner is not None and bool(owner.dims)
        if isinstance(obj, Name):
            self.assigned(self.symbol(obj))
        text, index = self.value(obj), self.value(expr.target.index)
        char = self.assigned_value(expr)
        self.out.line(f"{text} = with_char({text}, {index}, {char}, {terminated})", expr.where)

    def _through_char_pointer(self, target: Expr) -> bool:
        """Is ``target`` a character written through a ``char*`` - into memory from
        ``new char[n]``, which every pointer into it shares?"""
        if not isinstance(target, Index):
            return False
        owner = self.typeof(target.obj)
        return owner is not None and owner.is_string and bool(owner.pointer) and not owner.dims

    def _put_char(self, expr: Assign) -> None:
        """``p[i] = c``: written into the buffer ``p`` points into, in place."""
        assert isinstance(expr.target, Index)
        buffer, index = self.value(expr.target.obj), self.value(expr.target.index)
        value = self.assigned_value(expr)
        if expr.op in CHAR_OPERATORS:  # ``p[i] += 1``: the byte there, changed
            value = f"char_at({buffer}, {index}) {expr.op[0]} ({self.value(expr.value)})"
        elif expr.op != "=":
            raise self.refuse(f"changing a character through a char* with {expr.op}", expr)
        self.out.line(f"put_char({buffer}, {index}, {value})", expr.where)

    def _unassignable(self, target: Expr) -> str | None:
        """Why assigning to ``target`` has no Python that does the same, if it has none."""
        if isinstance(target, Unary):
            return self._through_pointer(target)
        if isinstance(target, Index):
            owner = self.typeof(target.obj)
            if owner is not None and owner.is_string and not owner.dims:
                return "changing one character of a string in place"
        if not isinstance(target, (Name, Index, Member)):
            return "assigning to something that is not a variable"
        return None

    def _through_pointer(self, target: Unary) -> str | None:
        if target.op != "*":
            return "assigning to something that is not a variable"
        found = self.typeof(target.operand)
        if found is not None and found.is_class and not found.is_pointer:
            return "assigning through an object that is a value, not a place"
        return None

    def _in_place(self, expr: Assign) -> bool:
        """Can ``x op= v`` be written as Python's own ``op=`` - no C conversion to make?"""
        target = self.typeof(expr.target)
        if expr.op in ("/=", "%=", ">>=", "<<="):
            return False
        if _moved_pointer(target):
            return False
        if target is None or not target.scalar:
            return True
        if target.name in NARROW:
            return False
        value = self.typeof(expr.value)
        return not target.integral or (value is not None and value.integral)

    def _increment_statement(self, expr: Unary) -> bool:
        if expr.op not in ("++", "--"):
            return False
        own = self.own_operator(expr.operand, "operator" + expr.op, int(expr.postfix))
        if own is not None:
            self.out.line(own, expr.where)
            return True
        if isinstance(expr.operand, Unary) and expr.operand.op in ("++", "--"):
            return self._stepped_statement(expr)
        op = "+=" if expr.op == "++" else "-="
        one = Literal(expr.where, "int", 1, "int")
        return self._assign_statement(Assign(expr.where, op, expr.operand, one))

    def _stepped_statement(self, expr: Unary) -> bool:
        """``(++c)--;``: both steps are taken on ``c``, and the value is thrown away - the one
        step ``++i++`` leaves, the copy it was taken on being a copy (:meth:`._stepped`)."""
        assert isinstance(expr.operand, Unary)
        inner = expr.operand
        if inner.postfix:
            if inner.op != expr.op:
                raise self.refuse(f"{expr.op} of what {inner.op} left, which steps each way", expr)
            return self._increment_statement(inner)
        for step in (inner, Unary(expr.where, expr.op, inner.operand)):
            self._increment_statement(step)
        return True

    def _delete_statement(self, expr: Delete) -> bool:
        found = self.typeof(expr.operand)
        if expr.array or (found is not None and found.element().scalar):
            # The memory is Python's to free; a pointer that is not a variable is let go of.
            held = isinstance(expr.operand, (Name, Member, Index))
            line = f"{self.value(expr.operand)} = None" if held else self.value(expr.operand)
            self.out.line(line, expr.where)
            return True
        self.out.line(f"delete({self.value(expr.operand)})", expr.where)
        return True

    def _comma_statement(self, expr: Comma) -> bool:
        for item in expr.items:
            self.expression_statement(item)
        return True

    def _throw_statement(self, expr: Throw) -> bool:
        if expr.operand is None:
            self.out.line("raise", expr.where)
            return True
        value = self.value(expr.operand)
        if not _an_exception(self.typeof(expr.operand), self.program, value):
            value = f"CppException({value})"
        self.out.line(f"raise {value}", expr.where)
        return True

    def _read_statement(self, expr: Binary) -> bool:
        if expr.op != ">>" or not self._streams(expr):
            return False
        targets: list[Expr] = []
        root: Expr = expr
        while isinstance(root, Binary) and root.op == ">>":
            targets.insert(0, root.right)
            root = root.left
        stream = self.value(root)
        for target in targets:
            read = self.read_expression(stream, target)
            if self._held_through(target):
                self.out.line(self.store_expression(target, read)[0], expr.where)
            else:
                self.out.line(f"{self.value(target)} = {read}", expr.where)
        return True

    def _call_statement(self, expr: Call) -> bool:
        return self.call_statement(expr)

    _EXPRESSIONS: ClassVar[dict[type, Callable[[StmtEmitter, Any], bool]]] = {
        Assign: _assign_statement,
        Unary: _increment_statement,
        Delete: _delete_statement,
        Comma: _comma_statement,
        Throw: _throw_statement,
        Binary: _read_statement,
        Call: _call_statement,
    }

    # -- branches ----------------------------------------------------------------

    def _if(self, node: If) -> None:
        chosen = self.constant_value(node.cond) if node.constexpr else None
        if chosen is not None:
            # ``if constexpr``: the other branch is not compiled, and need not make sense here.
            branch = node.then if chosen else node.orelse
            with self.scoped():
                if node.init is not None:
                    self.statement(node.init)
                if branch is not None:
                    self.statement(branch)
            return
        with self.scoped():
            if node.init is not None:
                self.statement(node.init)
            test = self.test(node.cond)
            self.out.line(f"if {test}:", node.where)
            self.body(node.then)
            self._orelse(node.orelse)

    def _orelse(self, orelse: Stmt | None) -> None:
        while (
            isinstance(orelse, If) and orelse.init is None and not isinstance(orelse.cond, VarDecl)
        ):
            mark = self.out.mark()
            test = self.condition(orelse.cond)
            if self.out.mark() != mark:
                self.out.truncate(mark)
                break
            self.out.line(f"elif {test}:", orelse.where)
            self.body(orelse.then)
            orelse = orelse.orelse
        if orelse is not None:
            self.out.line("else:", orelse.where)
            self.body(orelse)

    def test(self, cond: Expr | VarDecl) -> str:
        """What ``if (...)`` tests; a declaration in the condition is declared first."""
        if isinstance(cond, VarDecl):
            self.local_variable(cond)
            return self.condition(Name(cond.where, [cond.name]))
        return self.condition(cond)

    # -- loops ---------------------------------------------------------------------

    def loop_body(self, body: Stmt, loop: Loop) -> None:
        """A loop's body, indented, with ``break`` and ``continue`` meaning this loop."""
        with self.out.indented():
            self.loop_statements(body, loop)

    def loop_statements(self, body: Stmt, loop: Loop) -> None:
        """A loop's body at the indentation already open."""
        self.loops.append(loop)
        try:
            with self.scoped():
                self.statement(body)
        finally:
            self.loops.pop()

    def _while(self, node: While) -> None:
        if isinstance(node.cond, VarDecl):
            self.out.line("while True:", node.where)
            with self.out.indented(), self.scoped():
                test = self.test(node.cond)
                self.out.line(f"if not ({test}):", node.where)
                with self.out.indented():
                    self.out.line("break", node.where)
                self.loop_statements(node.body, Loop("loop"))
            return
        self.out.line(f"while {self.condition(node.cond)}:", node.where)
        self.loop_body(node.body, Loop("loop"))

    def _do(self, node: DoWhile) -> None:
        if jumps(node.body, Continue):
            first = self.fresh("first")
            self.out.line(f"{first} = True", node.where)
            test = self._truth_at(node.cond, P.OR + 1)
            self.out.line(f"while {first} or {test}:", node.where)
            with self.out.indented():
                self.out.line(f"{first} = False", node.where)
                self.loop_statements(node.body, Loop("loop"))
            return
        self.out.line("while True:", node.where)
        with self.out.indented():
            self.loop_statements(node.body, Loop("loop"))
            self.out.line(f"if not ({self.condition(node.cond)}):", node.cond.where)
            with self.out.indented():
                self.out.line("break", node.cond.where)

    def _for(self, node: For) -> None:
        with self.scoped():
            if self.counted(node):
                return
            if node.init is not None:
                self.statement(node.init)
            test = "True" if node.cond is None else self.condition(node.cond)
            self.out.line(f"while {test}:", node.where)
            steps = _items(node.step)
            with self.out.indented():
                self.loop_statements(node.body, Loop("loop", steps))
                for step in steps:
                    self.expression_statement(step)

    def counted(self, node: For) -> bool:
        """``for (int i = a; i < b; ++i)`` as ``for i in range(a, b)``, when that is the same."""
        found = _counter(node)
        if found is None:
            return False
        decl, op, bound, step = found
        if not self._countable(decl, bound, node):
            return False
        start = self.store(decl.ctype, decl.init) if decl.init is not None else "0"
        stop = self._stop(op, bound, step)
        if stop is None:
            return False
        stride = "" if step == 1 else f", {step}"
        written = active().counted_loop
        if written is not None and written(self, node, decl, f"range({start}, {stop}{stride})"):
            return True
        symbol = self.declare(decl.name, "local", decl.ctype)
        self.out.line(f"for {symbol.py} in range({start}, {stop}{stride}):", node.where)
        self.loop_body(node.body, Loop("loop"))
        return True

    def _countable(self, decl: VarDecl, bound: Expr, node: For) -> bool:
        if not decl.ctype.integral or decl.name in self.cell_names():
            return False
        if decl.name in assigned_names(node.body):
            return False
        found = self.typeof(bound)
        if found is not None and not found.integral:
            return False
        return stable(bound, node.body)

    def _stop(self, op: str, bound: Expr, step: int) -> str | None:
        """Where ``range`` stops for ``i op bound`` stepping by ``step``, if it can say."""
        if op == "!=" and abs(step) != 1:
            return None
        offset = STOPS.get((op, step > 0))
        if offset is None:
            return None
        return f"{self.at(bound, P.ADD)}{offset}" if offset else self.value(bound)

    def cell_names(self) -> set[str]:
        raise NotImplementedError

    def _break(self, node: Break) -> None:
        self.out.line("break", node.where)

    def _continue(self, node: Continue) -> None:
        loop = next(loop for loop in reversed(self.loops) if loop.kind != "switch")
        if loop.kind == "falling":
            raise self.refuse("a continue inside a switch whose cases fall through", node)
        for step in loop.step:
            self.expression_statement(step)
        self.out.line("continue", node.where)

    def _label(self, node: Label) -> None:
        """``again:`` - the loop it heads is written already, so only what it labels is."""
        self.statement(node.body)

    def _goto(self, node: Goto) -> None:
        """``goto again;``, which the label it names made a ``continue`` of its loop."""
        if not node.lowered:
            raise self.refuse("a goto forward to a label, or across a loop's edge", node)
        self.out.line("continue", node.where)

    def _return(self, node: Return) -> None:
        if self.return_local(node):
            return
        if node.value is None:
            self.out.line("return", node.where)
            return
        returns = self.returns()
        if returns is None or returns.is_void:
            self.out.line(f"return {self.value(node.value)}", node.where)
            return
        kind = returns if returns.reference else returns.value()
        self.out.line(f"return {self.store(kind, node.value)}", node.where)

    # -- switch ----------------------------------------------------------------------

    def _switch(self, node: Switch) -> None:
        groups = cases(node.body.body)
        if node.body.body and not isinstance(node.body.body[0], Case):
            raise self.refuse("a statement in a switch before its first case", node)
        subject = self._subject(node)
        falls = any(not ends_in_jump(stmts) for _, stmts in groups[:-1])
        breaks = any(jumps(Block(node.where, without_break(s)), Break) for _, s in groups)
        if falls or breaks:
            self._falling_switch(node, subject, groups)
        else:
            self._chained_switch(subject, groups)

    def _subject(self, node: Switch) -> str:
        value = self.value(node.cond)
        if isinstance(node.cond, Name) and self.symbol(node.cond) is not None:
            return value
        subject = self.fresh("switch")
        self.out.line(f"{subject} = {value}", node.where)
        return subject

    def _labels(self, subject: str, labels: list[Case], others: list[Expr]) -> str:
        values = [self.value(case.value) for case in labels if case.value is not None]
        if any(case.value is None for case in labels):
            rest = [self.value(value) for value in others]
            return f"{subject} not in ({', '.join(rest)},)" if rest else "True"
        if len(values) == 1:
            return f"{subject} == {values[0]}"
        return f"{subject} in ({', '.join(values)})"

    def _chained_switch(self, subject: str, groups: list[tuple[list[Case], list[Stmt]]]) -> None:
        ordered = sorted(groups, key=lambda group: _is_default(group[0]))
        self.loops.append(Loop("switch"))
        try:
            for index, (labels, stmts) in enumerate(ordered):
                self.out.line(self._branch(index, subject, labels), labels[0].where)
                self._statements(without_break(stmts))
        finally:
            self.loops.pop()

    def _branch(self, index: int, subject: str, labels: list[Case]) -> str:
        """The ``if``/``elif``/``else`` line of one group of a switch's cases."""
        if _is_default(labels):
            return "else:" if index else "if True:"
        word = "elif" if index else "if"
        return f"{word} {self._labels(subject, labels, [])}:"

    def _statements(self, body: list[Stmt], fall: tuple[str, Where] | None = None) -> None:
        """Statements indented in a scope of their own; with ``fall``, first set that flag."""
        with self.out.indented(), self.scoped():
            if fall is not None:
                self.out.line(f"{fall[0]} = True", fall[1])
            self.statements(body)

    def _falling_switch(
        self, node: Switch, subject: str, groups: list[tuple[list[Case], list[Stmt]]]
    ) -> None:
        fall = self.fresh("fall")
        every = [case.value for labels, _ in groups for case in labels if case.value is not None]
        self.out.line(f"{fall} = False", node.where)
        self.out.line("while True:", node.where)
        self.loops.append(Loop("falling"))
        try:
            with self.out.indented():
                for labels, stmts in groups:
                    test = self._labels(subject, labels, every)
                    self.out.line(f"if {fall} or {test}:", labels[0].where)
                    self._statements(stmts, (fall, labels[0].where))
                self.out.line("break", node.where)
        finally:
            self.loops.pop()

    def _case(self, node: Case) -> None:
        raise self.refuse("a case label outside the top of a switch body", node)

    # -- the rest ---------------------------------------------------------------------

    def _try(self, node: Try) -> None:
        handlers = node.handlers
        if len(handlers) > 1 and handlers[-1].decl is not None:
            raise self.refuse("a try with several catch clauses for different types", node)
        self.out.line("try:", node.where)
        self.body(node.body)
        handler = handlers[0]
        with self.scoped():
            decl = handler.decl
            if decl is None or not decl.name:
                self.out.line("except Exception:", handler.where)
                self.body(handler.body)
                return
            symbol = self.declare(decl.name, "local", decl.ctype)
            if _thrown_value(decl.ctype, self.program):
                # The clause names a value's own type - a struct the program throws, an ``int``
                # - so the name is what was thrown; a standard exception binds itself, which is
                # what answers ``what()``.
                raw = self.fresh("caught")
                self.out.line(f"except Exception as {raw}:", handler.where)
                with self.out.indented():
                    self.out.line(f"{symbol.py} = caught_value({raw})", handler.where)
                self.body(handler.body)
            else:
                self.out.line(f"except Exception as {symbol.py}:", handler.where)
                self.body(handler.body)

    def _range_for(self, node: RangeFor) -> None:
        written = active().range_loop
        if written is not None and written(self, node):
            return
        self.range_loop(node)

    def range_loop(self, node: RangeFor, sequence: str | None = None) -> None:
        """``for (x : c)`` as ``for x in c`` - or over ``sequence``, the Python of a sequence
        a dialect's loop already evaluated."""
        with self.scoped():
            iterable, element = (self._iterable(node.iterable) if sequence is None
                                 else (f"iterate({sequence})", None))
            decl = node.decl
            iterable = self._entries_of(node, iterable, decl)
            if decl.binding is not None and decl.ctype.reference and element is not None:
                self._bound_entries(node, iterable, element)
            elif decl.binding is not None:
                names = [self.declare(name, "local").py for name in decl.binding]
                self.out.line(f"for {', '.join(names)} in {iterable}:", node.where)
            elif self._writes_elements(decl, node):
                self._indexed_for(node, iterable, element)
                return
            else:
                ctype = element if decl.ctype.is_auto else decl.ctype
                symbol = self.declare(decl.name, "local", ctype)
                self.out.line(f"for {symbol.py} in {iterable}:", node.where)
            self.loop_body(node.body, Loop("loop"))

    def _entries_of(self, node: RangeFor, iterable: str, decl: VarDecl) -> str:
        """``for (auto &p : m)`` visits the map's own entries, so a write through ``p.second``
        changes the map - which iterating copies, as ``for (auto p : m)`` does, would not."""
        bound = _map_entry(self.typeof(node.iterable)) is not None
        return f"entries({iterable})" if decl.ctype.reference and bound else iterable

    def _bound_entries(self, node: RangeFor, iterable: str, element: CType) -> None:
        """``for (auto &[k, v] : m)``: the map's own entries, each bound name an alias of one
        member of the entry - so ``v = 2`` changes the map, as a reference binding does."""
        entry = self.fresh("entry")
        self.out.line(f"for {entry} in {iterable}:", node.where)
        base = Name(node.where, [entry])
        self.declare(entry, "local", element)
        for position, name in enumerate(node.decl.binding or []):
            held = ("first", "second")[position]  # a pair's members, in the order they bind
            self.declare(name, "local", alias=Member(node.where, base, held, False))

    def _iterable(self, node: Expr) -> tuple[str, Any]:
        found = self.typeof(node)
        text = self.value(node)
        if isinstance(node, InitList):
            return text, None
        if found is not None and (found.is_array or found.is_pointer):
            return text, found.element()
        if found is not None and self._library_container(found):
            first = found.args[0]
            return text, first if isinstance(first, CType) else None
        pair = _map_entry(found)
        if pair is not None:
            return text, pair
        return f"iterate({text})", None

    def _library_container(self, found: CType) -> bool:
        """A ``std::vector<T>`` and its like, which Python iterates - not a map, whose entries
        are pairs, nor a class template of the macro's own, walked by its ``begin()``."""
        own = found.name in self.program.classes
        return bool(found.args) and "map" not in found.name and not own

    def _writes_elements(self, decl: VarDecl, node: RangeFor) -> bool:
        if not decl.ctype.reference or decl.ctype.const:
            return False
        return decl.name in assigned_names(node.body)

    def _indexed_for(self, node: RangeFor, iterable: str, element: Any) -> None:
        index = self.fresh("i")
        container = self.fresh("items")
        self.out.line(f"{container} = {iterable}", node.where)
        self.out.line(f"for {index} in range(len({container})):", node.where)
        alias = Index(node.where, Name(node.where, [container]), Name(node.where, [index]))
        self.declare(
            container,
            "local",
            CType("auto", dims=[None]) if element is None else CType(element.name, dims=[None]),
        )
        self.declare(index, "local", CType("int"))
        self.declare(node.decl.name, "local", element, alias=alias)
        self.loop_body(node.body, Loop("loop"))
        self._write_back_string(node, container)

    def _write_back_string(self, node: RangeFor, container: str) -> None:
        """``for (char &c : s) c = ...``: the text the loop left goes back into ``s``.

        A Python ``str`` cannot be written where it lies, so the loop walks the characters'
        numbers and the variable keeps the text they spell once it ends. A range-for over a
        temporary writes into the temporary, which nothing reads afterwards, so only a name
        is written back.
        """
        found = self.typeof(node.iterable)
        if not isinstance(node.iterable, Name) or found is None:
            return
        if not (found.is_string and not found.dims):
            return
        self.out.line(f"{self.value(node.iterable)} = text_from_codes({container})", node.where)

    # -- calls that are assignments ------------------------------------------------

    def call_statement(self, expr: Call) -> bool:
        """``sprintf(buf, ...)``, ``std::swap(a, b)``, ``s.append(t)``: calls that assign."""
        func = expr.func
        if isinstance(func, Name):
            writer = self._WRITERS.get(func.last)
            if writer is not None and (len(func.parts) == 1 or func.parts[0] == "std"):
                writer(self, expr)
                return True
            return False
        if isinstance(func, Member):
            return self._member_statement(func, expr)
        return False

    def _buffer(self, expr: Call, count: int) -> tuple[str, bool]:
        """The buffer a C string function writes into, and whether the caller passed it -
        when no variable here can be given the text in place of a buffer."""
        if len(expr.args) < count:
            raise self.refuse("a C string function with too few arguments", expr)
        target = expr.args[0]
        passed = False
        if isinstance(target, Name):
            symbol = self.symbol(target)
            passed = symbol is not None and symbol.kind == "param" and not symbol.cell
            if symbol is not None and not passed:
                self.assigned(symbol)
        if isinstance(target, Index) and not isinstance(target.index, (Name, Literal)):
            # ``strcpy(arr[num++], ...)``: the element worked out once, read and written
            at = self.fresh("at")
            self.out.line(f"{at} = {self.value(target.index)}", expr.where)
            return f"{self.at(target.obj, P.POSTFIX)}[{at}]", passed
        return self.value(target), passed

    def _written(self, expr: Call, count: int, text: str | Callable[[str], str]) -> None:
        """``buffer`` given ``text`` - or what ``text`` makes of the buffer: into memory from
        ``new char[n]`` in place, else as the new string of its variable
        (:func:`~xrdroot.cppstd.buffers.text_into`)."""
        buffer, passed = self._buffer(expr, count)
        text = text(buffer) if callable(text) else text
        if passed:
            self.out.line(f"text_into({buffer}, {text}, True)", expr.where)
        else:
            self.out.line(f"{buffer} = text_into({buffer}, {text})", expr.where)

    def _sprintf(self, expr: Call) -> None:
        args = ", ".join(self.value(arg) for arg in expr.args[1:])
        self._written(expr, 2, f"cformat({args})")

    def _snprintf(self, expr: Call) -> None:
        size = self.at(expr.args[1], P.ADD) if len(expr.args) > 1 else ""
        args = ", ".join(self.value(arg) for arg in expr.args[2:])
        self._written(expr, 3, f"cformat({args})[: {size} - 1]")

    def _strftime(self, expr: Call) -> None:
        """``strftime(buf, size, fmt, tt)``: the time formatted into ``buf``, which is a
        ``char[]`` the call returns its text for rather than writing through."""
        size = self.at(expr.args[1], P.ADD) if len(expr.args) > 1 else ""
        args = ", ".join(self.value(arg) for arg in expr.args[2:4])
        self._written(expr, 4, f"formatted_time({args})[: {size} - 1]")

    def _strcpy(self, expr: Call) -> None:
        """``strcpy`` and ``strncpy``: the source's text over the buffer's, and for the counted
        form the rest of the array left as it was, which is what C leaves behind."""
        source = f"cstr({self.value(expr.args[1])})" if len(expr.args) > 1 else ""
        if len(expr.args) > 2:
            count = self.value(expr.args[2])
            self._written(expr, 2, lambda buffer: f"written_text({buffer}, {source}, {count})")
            return
        self._written(expr, 2, source)

    def _strcat(self, expr: Call) -> None:
        text = f"cstr({self.value(expr.args[1])})" if len(expr.args) > 1 else ""
        if len(expr.args) > 2:
            text += f"[: {self.value(expr.args[2])}]"
        self._written(expr, 2, lambda buffer: f"cstr({buffer}) + {text}")

    def _swap(self, expr: Call) -> None:
        if len(expr.args) != 2:
            raise self.refuse("std::swap of other than two things", expr)
        for arg in expr.args:
            if isinstance(arg, Name) and self.symbol(arg) is not None:
                self.assigned(self.symbol(arg))
        a, b = (self.value(arg) for arg in expr.args)
        self.out.line(f"{a}, {b} = {b}, {a}", expr.where)

    def _getline(self, expr: Call) -> None:
        if len(expr.args) < 2:
            raise self.refuse("std::getline without a string to read into", expr)
        target = expr.args[1]
        if isinstance(target, Name) and self.symbol(target) is not None:
            self.assigned(self.symbol(target))
        delimiter = "".join(self.value(arg) for arg in expr.args[2:3])
        line = f"{self.value(target)} = {self.value(expr.args[0])}.getline({delimiter})"
        self.out.line(line, expr.where)

    def _transform(self, expr: Call) -> None:
        """``std::transform``'s one-range form writes ``out``; the two-range form does too, and
        its value - the same place - is what the statement writes."""
        if len(expr.args) == 5:
            self.out.line(self.value(expr), expr.where)
            return
        if len(expr.args) != 4:
            raise self.refuse("std::transform of two ranges into a third", expr)
        self._copied_range(expr, self.value(expr.args[3]))

    def _copy(self, expr: Call) -> None:
        if len(expr.args) != 3:
            raise self.refuse("std::copy without a range and a place to copy it to", expr)
        self._copied_range(expr, "None")

    def _copied_range(self, expr: Call, op: str) -> None:
        """``std::transform`` or ``std::copy`` of ``[first, last)`` into ``out``, stored anew."""
        first, last, out = expr.args[:3]
        source, start, stop = self.iterator_range(first, last, expr)
        target, at = self.destination(out, expr)
        call = f"transformed({source}, {start}, {stop}, {target}, {at}, {op})"
        root = out
        while isinstance(root, Binary):
            root = root.left
        if isinstance(root, Call) and self._container_end(root) is not None:
            assert isinstance(root.func, Member)
            root = root.func.obj
        if not isinstance(root, (Name, Member, Index)):
            # Written in place: a string made anew has nowhere to be stored.
            self.out.line(call, expr.where)
            return
        if isinstance(root, Name):
            self.assigned(self.symbol(root))
        self.out.line(f"{target} = {call}", expr.where)

    _WRITERS: ClassVar[dict[str, Callable[[StmtEmitter, Call], None]]] = {
        "transform": _transform,
        "copy": _copy,
        "getline": _getline,
        "sprintf": _sprintf,
        "strftime": _strftime,
        "snprintf": _snprintf,
        "strcpy": _strcpy,
        "strncpy": _strcpy,
        "strcat": _strcat,
        "strncat": _strcat,
        "swap": _swap,
    }

    def _member_statement(self, func: Member, expr: Call) -> bool:
        owner = self.typeof(func.obj)
        if owner is None:
            return False
        target = self.value(func.obj)
        args = [self.value(arg) for arg in expr.args]
        dialect = active().member_statement
        line = dialect(self, owner, target, func.name, args) if dialect is not None else None
        if line is None:
            def refuse(why: str) -> Refusal:
                return self.refuse(why, expr)

            line = _changing_statement(owner, target, func.name, args, refuse)
        if line is None:
            return False
        if isinstance(func.obj, Name):
            self.assigned(self.symbol(func.obj))
        self.out.line(line, expr.where)
        return True

    _STATEMENTS: ClassVar[dict[type, Callable[[StmtEmitter, Any], None]]] = {
        Block: _block_statement,
        ExprStmt: _expression,
        DeclStmt: _declarations,
        Empty: _nothing,
        Typedef: _nothing,
        ClassDecl: _class_statement,
        EnumDecl: _enum_statement,
        If: _if,
        While: _while,
        DoWhile: _do,
        For: _for,
        RangeFor: _range_for,
        Switch: _switch,
        Case: _case,
        Break: _break,
        Continue: _continue,
        Return: _return,
        Try: _try,
        Label: _label,
        Goto: _goto,
    }


#: The standard's exception classes, whose objects the runtime throws as themselves.
STD_EXCEPTIONS = frozenset(
    {"exception", "runtime_error", "logic_error", "invalid_argument", "domain_error",
     "length_error", "out_of_range", "range_error", "overflow_error", "underflow_error",
     "bad_alloc", "bad_cast", "bad_typeid", "system_error", "future_error"}
)  # fmt: skip


def _an_exception(ctype: CType | None, program: Any, value: str) -> bool:
    """Is what a ``throw`` hands over already an exception - one of the standard's, which the
    runtime raises as itself - rather than a value for ``CppException`` to carry?"""
    if ctype is not None and ctype.name.split("::")[-1] in STD_EXCEPTIONS:
        return True
    return value.split("(")[0] in STD_EXCEPTIONS or value.split("(")[0].startswith("Cpp")


def _thrown_value(ctype: CType, program: Any) -> bool:
    """Does a ``catch`` clause of this type bind the value thrown rather than the exception
    object - a class or enum the program declares, or a number? A clause that names no type -
    ``catch (...)`` - binds the exception object itself, and is written before this is asked."""
    name = ctype.name.split("::")[-1]
    return ctype.scalar or name in program.classes or name in program.enums


#: How a library's global reads inside a method of a class derived from one of the library's
#: classes - ``inherited(self, 'gDirectory', ROOT)``: the object's member of that name, else
#: the host's, the second answer being the one an assignment to a global has to store in.
_INHERITED_READ = re.compile(r"inherited\(self, '([^']+)', (.+)\)$")


def _texts(ctype: CType) -> bool:
    """Is ``ctype`` a string a character is appended to: a ``std::string``, a character array,
    or one of the dialect's string classes?"""
    held = not ctype.pointer or bool(ctype.dims)  # a pointer's ``+=`` moves it instead
    return held and (ctype.is_string or ctype.name in active().string_classes)


def _is_default(labels: list[Case]) -> bool:
    return any(case.value is None for case in labels)


#: How a changed member refuses the shapes the kit does not write: the reason, and the refusal.
Refuser = Callable[[str], Refusal]


def _changing_statement(
    owner: CType, target: str, name: str, args: list[str], refuse: Refuser
) -> str | None:
    """A member call that changes a smart pointer or a string, as an assignment."""
    if owner.is_smart and name == "reset":
        # ``p.reset()`` gives up the share it held - which a ``shared_ptr`` counts - and
        # leaves the pointer empty, as ``p = nullptr`` would; ``p.reset(q)`` takes ``q``.
        return f"{target} = {args[0] if args else f'release_shared({target})'}"
    if owner.is_string and not owner.dims:
        return _string_statement(target, name, args, refuse)
    return None


def _string_statement(target: str, name: str, args: list[str], refuse: Refuser) -> str | None:
    """A ``std::string`` member that changes the string, as the assignment it is in Python."""
    writer = _STRING_STATEMENTS.get(name)
    changed = None if writer is None else writer(target, args, refuse)
    return None if changed is None else f"{target} = {changed}"


def _appended(target: str, args: list[str], refuse: Refuser) -> str:
    """``s.append(t)``, ``s.push_back(c)`` and ``s += t``: the text kept and ``t`` after it."""
    return f"{target} + cstr({args[0]})"


def _cleared(target: str, args: list[str], refuse: Refuser) -> str:
    """``s.clear()``: no characters left."""
    return "''"


def _popped(target: str, args: list[str], refuse: Refuser) -> str:
    """``s.pop_back()``: the last character dropped."""
    return f"{target}[:-1]"


def _assigned(target: str, args: list[str], refuse: Refuser) -> str:
    """``s.assign(t)``, or ``s.assign(n, c)``: the whole string made that text."""
    if len(args) == 2:
        return f"cstr({args[1]}) * {args[0]}"
    if len(args) != 1:
        raise refuse(f"std::string::assign() with {len(args)} arguments")
    return f"cstr({args[0]})"


def _resized(target: str, args: list[str], refuse: Refuser) -> str:
    """``s.resize(n[, c])``: the text cut short or filled out to ``n`` characters."""
    return f"resize({', '.join([target, *args])})"


def _erased(target: str, args: list[str], refuse: Refuser) -> str:
    """``s.erase()``, ``s.erase(at)`` and ``s.erase(at, count)`` as the text left."""
    if not args:
        return _cleared(target, args, refuse)
    at, rest = _twice(args[0])
    if len(args) == 1:
        return f"{target}[:{at}]"
    if len(args) == 2:
        return f"{target}[:{at}] + {target}[{rest}+{args[1]}:]"
    raise refuse("std::string::erase() over a range of iterators")


def _inserted(target: str, args: list[str], refuse: Refuser) -> str:
    """``s.insert(at, t)``: the text ``t`` spliced in at ``at``."""
    if len(args) != 2:
        raise refuse("std::string::insert() over a range of iterators")
    at, rest = _twice(args[0])
    return f"{target}[:{at}] + cstr({args[1]}) + {target}[{rest}:]"


def _replaced(target: str, args: list[str], refuse: Refuser) -> str:
    """``s.replace(at, count, t)``: ``count`` characters from ``at`` given up for ``t``."""
    if len(args) != 3:
        raise refuse("std::string::replace() over a range of iterators")
    at, rest = _twice(args[0])
    return f"{target}[:{at}] + cstr({args[2]}) + {target}[{rest}+{args[1]}:]"


#: The ``std::string`` members that change the string, each as what the string becomes.
_STRING_STATEMENTS: dict[str, Callable[[str, list[str], Refuser], str | None]] = {
    "append": _appended,
    "operator+=": _appended,
    "push_back": _appended,
    "clear": _cleared,
    "pop_back": _popped,
    "assign": _assigned,
    "resize": _resized,
    "erase": _erased,
    "insert": _inserted,
    "replace": _replaced,
}

#: Those the standard returns ``*this`` from - so one asked for its *value* answers the changed
#: string, where ``clear()`` and its like answer nothing at all.
STRING_RETURNS_SELF = frozenset({"append", "assign", "insert", "erase", "replace"})


def _twice(text: str) -> tuple[str, str]:
    """An expression written into two places: worked out once, through a name of its own."""
    if text.isidentifier() or text.isdigit():
        return text, text
    return f"(_at := {text})", "_at"


def _items(step: Expr | None) -> list[Expr]:
    if step is None:
        return []
    if isinstance(step, Comma):
        return list(step.items)
    return [step]


def _counter(node: For) -> tuple[VarDecl, str, Expr, int] | None:
    """The loop variable, comparison, bound and step of a counted ``for``, if it is one."""
    init = node.init
    if not isinstance(init, DeclStmt) or len(init.decls) != 1 or node.cond is None:
        return None
    decl = init.decls[0]
    bound = bound_of(node.cond, decl.name)
    step = is_literal_step(node.step, decl.name) if node.step is not None else None
    if bound is None or step is None or decl.style not in ("=", None):
        return None
    return decl, bound[0], bound[1], step

