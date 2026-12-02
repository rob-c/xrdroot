"""Only a plain ntuple read followed by one histogram fill can become a batch - or a reader's
one value filled into one histogram, entry after entry."""
from __future__ import annotations

from dataclasses import dataclass

from ..pycxx.nodes import (
    Block,
    Call,
    Expr,
    ExprStmt,
    Index,
    Literal,
    Member,
    Name,
    Stmt,
    Unary,
    While,
)


@dataclass
class NtupleFill:
    """A candidate whose concrete objects are still checked before batching."""

    tree: Name
    histogram: Name
    column: int


@dataclass
class ReaderFill:
    """``while (reader.Next()) h->Fill(*value);``: still checked by the runtime before batching."""

    reader: Name
    histogram: Name
    value: Name


def reader_fill(loop: While) -> ReaderFill | None:
    """The reader, histogram and value of a loop that is nothing but ``h->Fill(*value)``
    while ``reader.Next()`` - else ``None``, and the loop is written as it is."""
    reader = _advanced(loop.cond)
    statements = loop.body.body if isinstance(loop.body, Block) else [loop.body]
    fill = _method(statements[0], 'Fill') if reader is not None and len(statements) == 1 else None
    if fill is None or len(fill.args) != 1:
        return None
    value = _dereferenced(fill.args[0])
    if value is None:
        return None
    assert reader is not None and isinstance(fill.func, Member) and isinstance(fill.func.obj, Name)
    return ReaderFill(reader, fill.func.obj, value)


def _advanced(condition: object) -> Name | None:
    """``reader.Next()``: the reader it moves on."""
    if not isinstance(condition, Call) or condition.args or not isinstance(condition.func, Member):
        return None
    moved = condition.func
    return moved.obj if moved.name == 'Next' and isinstance(moved.obj, Name) else None


def _dereferenced(expression: Expr) -> Name | None:
    """``*value``: the reader's value read."""
    if not isinstance(expression, Unary) or expression.op != '*' or expression.postfix:
        return None
    return expression.operand if isinstance(expression.operand, Name) else None


def _method(statement: Stmt, name: str) -> Call | None:
    if not isinstance(statement, ExprStmt) or not isinstance(statement.expr, Call):
        return None
    call = statement.expr
    if not isinstance(call.func, Member) or call.func.name != name:
        return None
    return call if isinstance(call.func.obj, Name) else None


def ntuple_fill(body: Stmt, counter: str) -> NtupleFill | None:
    statements = body.body if isinstance(body, Block) else [body]
    if len(statements) != 2:
        return None
    pair = _calls(statements)
    if pair is None:
        return None
    return _plan(*pair, counter)


def _plan(read: Call, fill: Call, counter: str) -> NtupleFill | None:
    index = read.args[0]
    if not isinstance(index, Name) or index.parts != [counter]:
        return None
    assert isinstance(read.func, Member) and isinstance(read.func.obj, Name)
    assert isinstance(fill.func, Member) and isinstance(fill.func.obj, Name)
    column = _column(fill.args[0], read.func.obj)
    return None if column is None else NtupleFill(read.func.obj, fill.func.obj, column)


def _column(expression: object, tree: Name) -> int | None:
    if not isinstance(expression, Index) or not isinstance(expression.index, Literal):
        return None
    column = expression.index
    if column.kind != 'int' or column.value < 0:
        return None
    call = expression.obj
    method = _getter(call)
    if method is None or not isinstance(method.obj, Name):
        return None
    return int(column.value) if method.obj.parts == tree.parts else None


def _calls(statements: list[Stmt]) -> tuple[Call, Call] | None:
    read, fill = _method(statements[0], 'GetEntry'), _method(statements[1], 'Fill')
    if read is None or fill is None:
        return None
    return (read, fill) if len(read.args) == len(fill.args) == 1 else None


def _getter(call: object) -> Member | None:
    if not isinstance(call, Call) or call.args or not isinstance(call.func, Member):
        return None
    return call.func if call.func.name == 'GetArgs' else None
