"""Only a plain ntuple read followed by one histogram fill can become a batch - or a reader's
one value filled into one histogram, entry after entry, or histograms filled from what each
element of a reader's array is asked."""
from __future__ import annotations

from dataclasses import dataclass

from ..pycxx.nodes import (
    Assign,
    Binary,
    Block,
    Call,
    Expr,
    ExprStmt,
    Index,
    Literal,
    Member,
    Name,
    RangeFor,
    Stmt,
    Unary,
    While,
)

#: The arithmetic an element's fill may do with what the element is asked: C's and NumPy's alike.
ARITHMETIC = frozenset("+-*/")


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
    statements = _statements(loop.body)
    fill = _method(statements[0], 'Fill') if reader is not None and len(statements) == 1 else None
    if fill is None or len(fill.args) != 1:
        return None
    value = _dereferenced(fill.args[0])
    if value is None:
        return None
    assert reader is not None and isinstance(fill.func, Member) and isinstance(fill.func.obj, Name)
    return ReaderFill(reader, fill.func.obj, value)


@dataclass
class ArrayFill:
    """``while (reader.Next()) for (auto &&x : array) { h->Fill(x.Pt(), ...); ... }``: still
    checked by the runtime before batching."""

    reader: Name
    loop: RangeFor
    #: Each fill's histogram, and what it is filled with.
    fills: list[tuple[Name, list[Expr]]]


def array_fill(loop: While) -> ArrayFill | None:
    """The reader, the loop over an array and its fills, of a ``while (reader.Next())`` that is
    nothing but a range ``for`` over a reader's array whose body is nothing but ``h->Fill``\\ s
    of what each element is asked - else ``None``, and the loop is written as it is."""
    reader = _advanced(loop.cond)
    inner = None if reader is None else _array_loop(loop.body)
    if inner is None:
        return None
    fills = [_element_fill(statement, inner.decl.name) for statement in _statements(inner.body)]
    if not fills or None in fills:
        return None
    assert reader is not None
    return ArrayFill(reader, inner, [fill for fill in fills if fill is not None])


def _array_loop(body: Stmt) -> RangeFor | None:
    """The loop that is all of a body: a range ``for`` over a name, of one element."""
    statements = _statements(body)
    inner = statements[0] if len(statements) == 1 else None
    if not isinstance(inner, RangeFor) or not isinstance(inner.iterable, Name):
        return None
    return inner if inner.decl.binding is None else None


def _statements(body: Stmt) -> list[Stmt]:
    return body.body if isinstance(body, Block) else [body]


def _element_fill(statement: Stmt, element: str) -> tuple[Name, list[Expr]] | None:
    """``h->Fill(...)`` of a histogram that is not the element, with what the element is
    asked: the histogram, and its arguments."""
    fill = _method(statement, 'Fill')
    if fill is None or not 1 <= len(fill.args) <= 3:
        return None
    assert isinstance(fill.func, Member) and isinstance(fill.func.obj, Name)
    if fill.func.obj.parts == [element]:
        return None
    asked = all(_of_element(argument, element) for argument in fill.args)
    return (fill.func.obj, fill.args) if asked else None


def _of_element(expression: Expr, element: str) -> bool:
    """A number, ``x.Pt()`` of the element, or arithmetic of those."""
    if isinstance(expression, Literal):
        return expression.kind in ('int', 'float')
    if isinstance(expression, Binary):
        return (expression.op in ARITHMETIC and _of_element(expression.left, element)
                and _of_element(expression.right, element))
    if isinstance(expression, Unary):
        return expression.op in ('-', '+') and _of_element(expression.operand, element)
    return _asked(expression, element)


def _asked(expression: Expr, element: str) -> bool:
    """``x.Pt()``: the element asked something, with nothing given."""
    if not isinstance(expression, Call) or expression.args:
        return False
    method = expression.func
    if not isinstance(method, Member) or method.targs is not None:
        return False
    return isinstance(method.obj, Name) and method.obj.parts == [element]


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


@dataclass
class RangeSum:
    """``for (i : reader.GetEntryRange()) total += view(i);`` - a whole column added up."""

    view: Name
    total: Name


def range_sum(loop: RangeFor) -> RangeSum | None:
    """The view and the running total of a loop that is nothing but one entry range's values
    added, in their order, to one number - else ``None``, and the loop is written as it is.

    ``for (auto i : reader->GetEntryRange()) chksum += rdEnergy(i);`` reads a quarter of a
    billion entries, which no turn of Python a value can do inside a test's 300 s; the
    column's own numbers are added the same order, one at a time, from an array.
    """
    if loop.decl.binding is not None or not _entry_range(loop.iterable):
        return None
    statements = _statements(loop.body)
    added = _summed(statements[0]) if len(statements) == 1 else None
    if added is None:
        return None
    total, view, counter = added
    return RangeSum(view, total) if counter.parts == [loop.decl.name] else None


def _entry_range(iterable: Expr) -> bool:
    """``reader->GetEntryRange()``: every entry of a reader, in order."""
    if not isinstance(iterable, Call) or iterable.args or not isinstance(iterable.func, Member):
        return False
    return iterable.func.name == 'GetEntryRange' and isinstance(iterable.func.obj, Name)


def _view_call(value: Expr) -> tuple[Name, Name] | None:
    """``view(i)``: the view name and the single index name it is called with."""
    if not isinstance(value, Call) or len(value.args) != 1:
        return None
    asked, index = value.func, value.args[0]
    if not isinstance(asked, Name) or asked.targs is not None or not isinstance(index, Name):
        return None
    return asked, index


def _summed(stmt: Stmt) -> tuple[Name, Name, Name] | None:
    """``total += view(i)``: the running total, the view and the index it is asked at."""
    if not isinstance(stmt, ExprStmt) or not isinstance(stmt.expr, Assign):
        return None
    added = stmt.expr
    if added.op != '+=' or not isinstance(added.target, Name):
        return None
    called = _view_call(added.value)
    return None if called is None else (added.target, called[0], called[1])
