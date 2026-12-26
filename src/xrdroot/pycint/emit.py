"""ROOT's own patterns, written the ROOT dialect's way: the emitter hooks of :data:`.dialect.ROOT`.

Each is a small function the translator calls with itself - the emitter -
where the dialect says a construct of ROOT's is not what plain C++ would
make of it: ``TString::Format`` and ``s.Form(...)`` build a ``TString``, a
counted loop filling histograms from ``gRandom`` draws every turn at once,
and a loop over ``ROOT::TSeq`` reading an ntuple into one histogram fills it
in a batch when it can, as does a ``while`` over a reader's entries filling one
histogram with one of its values, or histograms with what each element of one of its
arrays is asked. A loop that draws numbers until it likes one looks for that one.
"""

from __future__ import annotations

from typing import Any

from ..pycxx.base import Out, P
from ..pycxx.ctype import CType
from ..pycxx.nodes import (
    Binary,
    Block,
    Call,
    DoWhile,
    Expr,
    For,
    Member,
    Name,
    RangeFor,
    Unary,
    VarDecl,
    While,
)
from .fill_loops import (
    LastDraw,
    NtupleWrite,
    TreeRule,
    TreeWrite,
    VectorDraw,
    last_draw,
    ntuple_write_fill,
    tree_write_counted,
    vector_fill,
)
from .gathering import gathered_fills
from .rejection import JOINED, Rejection, drawn_as, rejection
from .tree_loops import (
    ArrayFill,
    NtupleFill,
    RangeSum,
    array_fill,
    ntuple_fill,
    range_sum,
    reader_fill,
)

__all__ = ["formatted", "class_version", "undeclared_address", "changing", "counted_loop",
            "range_loop", "while_loop", "do_loop", "text_from_pointer", "value_printed",
            "kinematic", "KINEMATIC_CALLS", "LINES", "SEQUENCES", "CLASS_VERSION"]

#: The function ``RootClassVersion`` is written as: not one a program calls, so that the
#: class it names keeps the version as a class of the translation rather than as a call.
CLASS_VERSION = "R__ROOT_CLASS_VERSION"

#: What a line run by itself is translated as: ``ProcessLine``'s, and the prompt's.
LINES = frozenset({"<ProcessLine>", "ROOT_prompt"})

#: ``ROOT::TSeq``'s names, whose ``for`` walks integers as ``range`` does.
SEQUENCES = frozenset({"TSeq", "TSeqI", "TSeqU", "TSeqL", "TSeqUL"})


#: ROOT's ``VecOps`` kinematics, whose scalar ``float`` arguments must stay single at runtime.
KINEMATIC_CALLS = frozenset({
    "DeltaPhi", "DeltaR2", "DeltaR", "InvariantMass", "InvariantMasses",
    "InvariantMasses_PxPyPzM",
})


def _is_scalar_float(kind: Any) -> bool:
    """Whether a C++ type is the scalar ``float`` whose precision a fold must keep."""
    return kind is not None and kind.scalar and kind.name == "float"


def _kinematic_argument(emitter: Any, arg: Expr, kind: Any) -> str:
    """One argument written with the ``float32`` marker when its C++ type is a float."""
    value = str(emitter.value(arg))
    if _is_scalar_float(kind):
        return f"float32({value})"
    return value


def _kinematic_target(emitter: Any, func: Name) -> str:
    """What a kinematics call calls: the object's inherited member first, else the library."""
    inherited = emitter.inherited_call(func)
    if inherited is not None:
        return str(inherited)
    return str(emitter.library(func)[0])


def kinematic(emitter: Any, func: Name, node: Call) -> Out | None:
    """A ``VecOps`` kinematics call with a ``float`` argument, written with that type kept.

    A template's ``Common_t`` is deduced from the C++ type of its arguments: two floats fold
    against a float pi and return a float, but Python's floats are all doubles, so
    :func:`~xrdroot.pycint.runtime.float32` marks the scalar arguments whose static type is
    single before the runtime function sees them.
    """
    if len(func.parts) != 1 or func.targs:
        return None
    kinds = [emitter.typeof(arg) for arg in node.args]
    if not any(_is_scalar_float(kind) for kind in kinds):
        return None
    args = [
        _kinematic_argument(emitter, arg, kind)
        for arg, kind in zip(node.args, kinds, strict=True)
    ]
    target = _kinematic_target(emitter, func)
    return f"{target}({', '.join(args)})", P.POSTFIX


def formatted(emitter: Any, func: Name, node: Call) -> Out | None:
    """``TString::Format(fmt, ...)``: the ``TString`` of the C formatting."""
    if func.parts != ["TString", "Format"]:
        return None
    return f"ROOT.TString(cformat({emitter.arguments(node)}))", P.POSTFIX


def value_printed(emitter: Any, func: Member, node: Call) -> Out | None:
    """``gInterpreter->ToString(typeName, obj)``: ROOT's value printer of the object given.

    cling prints a value, which is no question for an interpreter object to answer, so the
    call is the runtime's - and the runtime reads nothing the program has not read, which is
    what ROOT-11006 was (a reader array printed before the reader was at an entry).
    """
    if getattr(func.obj, "parts", None) != ["gInterpreter"]:
        return None
    return f"print_value({emitter.arguments(node)})", P.POSTFIX


def text_from_pointer(emitter: Any, func: Name, node: Call) -> Out | None:
    """``std::string_view(p, n)`` and ``std::string(p, n)``: the ``n`` characters at ``p``.

    A page of bytes is read back as text this way - ``std::string_view(buffer.get(),
    sealedSize)``, which is how a sealed page is compared with what it was sealed from -
    and the global string constructor is Python's ``str``, whose second argument is an
    encoding: ``str(p, n)`` reads ``n`` as one and refuses. The characters at a pointer
    are the runtime's ``text_of``, and the other two-argument form C++ has -
    ``std::string(count, character)`` - is not this one: there the first argument is the
    count and the second a character, so the hook leaves it to the translator.
    """
    if len(node.args) != 2:
        return None
    where = emitter.typeof(node.args[0])
    if where is not None and not (where.pointer or where.dims):
        return None  # the characters come from a number, which is the (count, char) form
    given = emitter.value(node.args[0])
    count = emitter.value(node.args[1])
    return f"text_of({given}, {count})", P.POSTFIX


def class_version(emitter: Any, func: Name, node: Call) -> Out | None:
    """``RootClassVersion(Class, version)``: the version the class's dictionary records.

    ROOT's ``RootClassVersion`` macro - ``#ifndef __CLING__`` around it, since only the
    compiled library and not rootcling's dictionary is meant to run it - sets the version
    of the dictionary rootcling generated for the class, ``GenerateInitInstance((Class*)0)
    ->SetVersion(version)``, which is what lets a class written without a ``ClassDef`` be
    written with a version of its own rather than as a foreign class. A class declared here
    carries that version in the ``Class_Version`` its ``ClassDef`` would have defined, which
    is what both a file's streamer information and the objects written by it are described
    from, so the version is given to the class as it is made.
    """
    assert len(node.args) == 2  # ROOT's macro passes the class and the version, nothing else
    declared, version = (emitter.value(arg) for arg in node.args)
    return (f'setattr({declared}, "Class_Version", staticmethod(lambda: {version}))',
            P.POSTFIX)  # fmt: skip


def undeclared_address(emitter: Any, operand: Name) -> str | None:
    """``&n`` in a line ``ProcessLine`` is given, or one typed at the prompt: the address of the
    variable an earlier line or macro declared by that name, where there is one when it runs."""
    if emitter.file not in LINES or len(operand.parts) != 1:
        return None
    return f"variable_address({operand.last!r}, {emitter.value(operand)})"


def changing(emitter: Any, owner: CType, target: str, name: str, args: list[str]) -> str | None:
    """``s.Form(fmt, ...)`` of a ``TString``: ``s`` made anew from the formatting."""
    if owner.name == "TString" and not owner.pointer and name == "Form":
        return f"{target} = ROOT.TString(cformat({', '.join(args)}))"
    return None


def counted_loop(emitter: Any, node: For, decl: VarDecl, turns: str) -> bool:
    """A counted loop filling histograms from a random draw, keeping the last of its draws,
    writing one ntuple or tree at once, or gathering its fills until the loop ends."""
    last = last_draw(node.body, decl.name, emitter.typeof)
    if last is not None:
        _last_drawn(emitter, node, last, turns)
        return True
    draw = vector_fill(node.body, decl.name, emitter.typeof)
    if draw is not None:
        _all_at_once(emitter, node, draw, turns)
        return True
    write = ntuple_write_fill(node.body)
    if write is not None:
        _ntuple_write(emitter, node, decl, turns, write)
        return True
    counted = tree_write_counted(node.body, decl.name, emitter.typeof)
    if counted is not None:
        _tree_write(emitter, node, decl, turns, counted)
        return True
    fills = gathered_fills(node.body, decl, emitter.program, emitter.typeof)
    if not fills:
        return False
    _gathered(emitter, node, decl, turns, fills)
    return True


def _gathered(emitter: Any, node: For, decl: VarDecl, turns: str, fills: list[Member]) -> None:
    """A loop as it is written, but for its fills of one histogram: they are kept by something
    that stands for it in the loop, and added to it once the loop is done."""
    held = fills[0].obj
    assert isinstance(held, Name)
    with emitter.scoped():
        symbol = emitter.declare(f"{held.last}_fills", "local", emitter.typeof(held))
        emitter.out.line(f"with gathered({emitter.value(held)}) as {symbol.py}:", node.where)
        kept = [fill.obj for fill in fills]
        for fill in fills:
            fill.obj = Name(held.where, [f"{held.last}_fills"])
        try:
            with emitter.out.indented():
                emitter.turn_by_turn(node, decl, turns)
        finally:
            for fill, obj in zip(fills, kept, strict=True):
                fill.obj = obj


def _last_drawn(emitter: Any, node: For, last: LastDraw, turns: str) -> None:
    """``x`` as the last of the loop's draws leaves it, if there is a turn at all."""
    count = emitter.fresh("count")
    emitter.out.line(f"{count} = len({turns})", node.where)
    emitter.out.line(f"if {count}:", node.where)
    given = "".join(f", {emitter.value(arg)}" for arg in last.args)
    drawn = f"last_drawn({emitter.value(last.draw)}, {count}{given})"
    stored = f"f32({drawn})" if last.single else drawn
    with emitter.out.indented():
        emitter.out.line(f"{emitter.value(last.target)} = {stored}", last.target.where)


def range_loop(emitter: Any, node: RangeFor) -> bool:
    """A loop over ``ROOT::TSeq``: filling histograms from draws all at once, or an ntuple's
    column into a histogram in a batch - else not written here."""
    turns = _sequence(node.iterable, emitter.value)
    draw = None if turns is None else vector_fill(node.body, node.decl.name, emitter.typeof)
    if draw is not None and node.decl.binding is None:
        assert turns is not None
        _all_at_once(emitter, node, draw, turns)
        return True
    fill = None if turns is None else ntuple_fill(node.body, node.decl.name)
    if fill is not None and node.decl.binding is None:
        _ntuple_fill(emitter, node, fill)
        return True
    summed = range_sum(node)
    if summed is not None:
        _range_sum(emitter, node, summed)
        return True
    return False


def while_loop(emitter: Any, node: While) -> bool:
    """``while (reader.Next()) h->Fill(*value);``, or a loop over a reader's array in it
    filling histograms from what each element is asked: the runtime fills them from the
    branches in a batch when the objects it gets are those, and the loop runs as written
    when they are not - else not written here."""
    fill = reader_fill(node)
    if fill is not None:
        names = (fill.reader, fill.histogram, fill.value)
        emitter.out.line(f"if not fill_reader_histogram({', '.join(map(emitter.value, names))}):",
                         node.where)
    else:
        batch = array_fill(node)
        if batch is None:
            return False
        _array_fill(emitter, node, batch)
    with emitter.out.indented():
        emitter.while_loop(node)
    return True


def do_loop(emitter: Any, node: DoWhile) -> bool:
    """``do { x = r->Exp(2) + r->Gaus(); } while (x > 1);``: the tries of a rejection loop, the
    first to be kept looked for by the runtime among all there could be - else not written
    here."""
    found = rejection(node, emitter.typeof)
    if found is None:
        return False
    with emitter.scoped():
        for stmt in found.first:
            emitter.statement(stmt)
        _redrawn(emitter, found)
    return True


def _redrawn(emitter: Any, loop: Rejection) -> None:
    """``x = redrawn(r, steps, make, again)``: what a try draws, what it makes of that, and
    whether it is to be made again."""
    steps, target = "", emitter.value(loop.target)
    for draw, func in loop.draws:
        given = "".join(f"{emitter.value(arg)}, " for arg in draw.args)
        steps += f"({func.name!r}, ({given})), "
    generator = emitter.value(loop.draws[0][1].obj)
    double = CType("double")
    with emitter.scoped():
        drawn = [emitter.declare(f"drawn{at}", "local", double) for at in range(len(loop.draws))]
        names = {id(draw): name.name for (draw, _), name in zip(loop.draws, drawn, strict=True)}
        make = emitter.value(drawn_as(loop.value, names))
    with emitter.scoped():
        made = emitter.declare(loop.target.last, "local", double)
        again = _again(emitter, loop.cond)
    taken = ", ".join(name.py for name in drawn)
    emitter.out.line(f"{target} = redrawn({generator}, ({steps}), lambda {taken}: {make}, "
                     f"lambda {made.py}: {again})", loop.target.where)  # fmt: skip


def _again(emitter: Any, cond: Expr) -> str:
    """A condition of numbers, or of arrays of them: ``|`` and ``&`` join either's answers."""
    assert isinstance(cond, Binary)  # :func:`.rejection.rejection` found nothing else in it
    if cond.op in JOINED:
        return f" {JOINED[cond.op]} ".join(
            _again(emitter, side) for side in (cond.left, cond.right)
        ).join("()")
    return f"({emitter.value(cond.left)} {cond.op} {emitter.value(cond.right)})"


def _array_fill(emitter: Any, node: While, batch: ArrayFill) -> None:
    """The test of the batch: the reader, its array, the histograms, and a function of the
    element giving each fill's arguments - which the runtime calls once, with every element
    of every entry at once, and the loop as written calls with none of them."""
    histograms = "".join(f"{emitter.value(histogram)}, " for histogram, _ in batch.fills)
    with emitter.scoped():
        element = emitter.declare(batch.loop.decl.name, "local",
                                  emitter.element_type(batch.loop)).py
        asked = "".join(f"({''.join(f'{emitter.value(arg)}, ' for arg in arguments)}), "
                        for _, arguments in batch.fills)
    arguments = f"{emitter.value(batch.reader)}, {emitter.value(batch.loop.iterable)}"
    emitter.out.line(f"if not fill_reader_array_histograms({arguments}, ({histograms}), "
                     f"lambda {element}: ({asked})):", node.where)


def _all_at_once(emitter: Any, node: For | RangeFor, draw: VectorDraw, turns: str) -> None:
    """A loop filling histograms from a random draw, as the draws of every turn at once
    and one ``Fill`` of them per histogram (see :func:`.fill_loops.vector_fill`): the same
    bins and moments to the last bit, without a turn of Python for each."""
    count = emitter.fresh("count")
    emitter.out.line(f"{count} = len({turns})", node.where)
    stmts = node.body.body if isinstance(node.body, Block) else [node.body]
    emitter.vector_draw, emitter.vector_count = draw.call, count
    try:
        with emitter.scoped():
            arrays = _pair_drawn(emitter, draw, count) if draw.cells else []
            for stmt in stmts[1:] if draw.cells else stmts:
                emitter.statement(stmt)
            _pair_kept(emitter, draw.cells, arrays, count, node)
    finally:
        emitter.vector_draw = emitter.vector_count = None
        emitter.vector_names = {}


def _pair_drawn(emitter: Any, draw: VectorDraw, count: str) -> list[str]:
    """``Rannor(a, b)`` of every turn at once: arrays standing for ``a`` and ``b`` in
    the fills, rounded as a ``Float_t`` would have been."""
    arrays = [emitter.fresh(name) for name in draw.cells]
    emitter.vector_names = dict(zip(draw.cells, arrays, strict=True))
    where = draw.call.where
    emitter.out.line(f"{', '.join(arrays)} = {emitter.value(draw.call.func)}(n={count})", where)
    for name, array in emitter.vector_names.items():
        symbol = emitter.lookup(name)
        if symbol is not None and symbol.ctype is not None and symbol.ctype.name == "float":
            emitter.out.line(f"{array} = f32({array})", where)
    return arrays


def _pair_kept(
    emitter: Any, cells: tuple[str, ...], arrays: list[str], count: str, node: For | RangeFor
) -> None:
    """After the loop, ``a`` and ``b`` hold the last turn's draw - unless there was none."""
    if not cells:
        return
    emitter.out.line(f"if {count}:", node.where)
    with emitter.out.indented():
        for name, array in zip(cells, arrays, strict=True):
            symbol = emitter.lookup(name)
            assert symbol is not None  # the analysis found its type, so it is declared
            emitter.out.line(f"{emitter.use(symbol)[0]} = {array}[-1]", node.where)


def _ntuple_fill(emitter: Any, node: RangeFor, fill: NtupleFill) -> None:
    """A loop reading one ntuple column into one histogram: the runtime fills it in a batch
    when the objects it gets are those, and the loop runs as written when they are not."""
    sequence = emitter.fresh("entries")
    emitter.out.line(f"{sequence} = {emitter.value(node.iterable)}", node.where)
    arguments = (emitter.value(fill.tree), emitter.value(fill.histogram), sequence,
                 str(fill.column))  # fmt: skip
    emitter.out.line(f"if not fill_ntuple_histogram({', '.join(arguments)}):", node.where)
    with emitter.out.indented():
        emitter.range_loop(node, sequence)


def _sequence(node: Expr, value: Any) -> str | None:
    """``range(...)`` for a ``for`` over ``ROOT::TSeqI(n)`` - or ``(begin, end[, step])`` -
    which a fill loop's every turn at once is written over; ``None`` for any other range."""
    if not isinstance(node, Call) or not isinstance(node.func, Name):
        return None
    if node.func.last not in SEQUENCES or not 1 <= len(node.args) <= 3:
        return None
    return f"range({', '.join(value(arg) for arg in node.args)})"


def _ntuple_write(emitter: Any, node: For, decl: VarDecl, turns: str,
                  write: NtupleWrite) -> None:
    """A loop writing one ntuple from a random draw as the draw of every turn at once and
    one array written (see :func:`.fill_loops.ntuple_write_fill`): the same values in the
    same order, and the running totals added up the same order, to the last bit.

    The loop as written follows behind the test, and runs when the objects it names are
    not the ones the bulk write knows - the loop is the definition, the array the shortcut.
    """
    count, result = emitter.fresh("count"), emitter.fresh("bulk")
    emitter.out.line(f"{count} = len({turns})", node.where)
    cells = "".join(f"{_holding(emitter)(cell)}, " for cell in write.cells)
    sums = "".join(f"{_assigned(emitter)(total)}, " for total in write.sums)
    arguments = (f"{emitter.value(write.writer)}, {count}, {emitter.value(write.random)}, "
                 f"{write.draw!r}, ({cells}), ({sums})")  # fmt: skip
    emitter.out.line(f"{result} = fill_ntuple_bulk({arguments})", node.where)
    emitter.out.line(f"if {result} is None:", node.where)
    with emitter.out.indented():
        #: pycxx's own writing of the loop, which is what the test falls back to.
        emitter.turn_by_turn(node, decl, turns)
    emitter.out.line("else:", node.where)
    with emitter.out.indented():
        for index, cell in enumerate(write.cells):
            emitter.out.line(f"{_assigned(emitter)(cell)} = {result}[0][{index}]", node.where)
        for index, total in enumerate(write.sums):
            emitter.out.line(f"{_assigned(emitter)(total)} = {result}[1][{index}]", node.where)


def _tree_write(emitter: Any, node: For, decl: VarDecl, turns: str,
                write: TreeWrite) -> None:  # fmt: skip
    """A loop writing one tree a turn at a time as the fill of every turn at once (see
    :func:`.fill_loops.tree_write_counted`): every branch's values over the turns with one
    call, and the tree filled from them without a turn of Python for each.

    The loop as written follows behind the test, and runs when the tree or one of its
    branches is not one a fill of arrays can write - the loop is the definition, the array
    the shortcut. What the counter holds once the loop is done is what the loop as written
    would have left there: the last turn it took.
    """
    count, result = emitter.fresh("count"), emitter.fresh("bulk")
    emitter.out.line(f"{count} = len({turns})", node.where)
    plans = "".join(f"{_plan(emitter, rule, decl.name)}, " for rule in write.rules)
    arguments = f"{emitter.value(write.tree)}, {count}, {turns}, ({plans})"
    emitter.out.line(f"{result} = fill_tree_counted({arguments})", node.where)
    emitter.out.line(f"if {result} is None:", node.where)
    with emitter.out.indented():
        #: pycxx's own writing of the loop, which is what the loop falls back to.
        emitter.turn_by_turn(node, decl, turns)
    emitter.out.line("else:", node.where)
    with emitter.out.indented():
        for index, rule in enumerate(write.rules):
            emitter.out.line(f"{_assigned(emitter)(rule.cell)} = {result}[{index}]", node.where)
        emitter.out.line(f"if {count}: {_counter_name(emitter, decl)} = {turns}[{count} - 1]",
                         node.where)


def _counter_name(emitter: Any, decl: VarDecl) -> str:
    """The name a counted loop's counter is written with: its cell, when it has one."""
    symbol = emitter.lookup(decl.name)
    return decl.name if symbol is None else emitter.use(symbol)[0]


def _plan(emitter: Any, rule: TreeRule, counter: str) -> str:
    """One branch of a fused fill: what the loop does to it every turn, as the five things
    :class:`xrdroot.pycint.runtime.treefill.TreeWritePlan` is made of."""
    reset = rule.reset
    condition = "None" if reset is None else f"lambda {counter}: {_mask(emitter, reset, counter)}"
    put = "None" if rule.reset_to is None else emitter.value(rule.reset_to)
    step = "None" if rule.step is None else repr(rule.step)
    by = "None" if rule.step_by is None else emitter.value(rule.step_by)
    return f"({_holding(emitter)(rule.cell)}, {condition}, {put}, {step}, {by})"


#: The C++ connectives, as the runtime's elementwise ones: ``a && b`` is NumPy's ``and``.
MASK_CALLS = {"&&": "masked_and", "||": "masked_or"}


def _mask(emitter: Any, expr: Expr, counter: str) -> str:
    """A loop's condition on the turn, written as the mask of the turns it holds at.

    Every operation is written in brackets, since the precedence C gives it is not the one
    the expression it is written inside has - and every name in it is the counter, which is
    the one array the mask is asked of.
    """
    if isinstance(expr, Unary):
        operand = _mask(emitter, expr.operand, counter)
        return f"masked_not({operand})" if expr.op == "!" else f"({expr.op}{operand})"
    if isinstance(expr, Binary):
        left, right = _mask(emitter, expr.left, counter), _mask(emitter, expr.right, counter)
        called = MASK_CALLS.get(expr.op)
        return f"{called}({left}, {right})" if called else f"({left} {expr.op} {right})"
    if isinstance(expr, Name) and expr.last == counter and len(expr.parts) == 1:
        return counter
    return str(emitter.value(expr))


def _range_sum(emitter: Any, node: RangeFor, summed: RangeSum) -> None:
    """A loop adding one field's every entry up as the column's own array added in the same
    order (see :func:`.tree_loops.range_sum`) - the loop as written behind the test, for
    when the view or the range is not the one a whole column can be read from."""
    entries, result = emitter.fresh("entries"), emitter.fresh("total")
    emitter.out.line(f"{entries} = {emitter.value(node.iterable)}", node.where)
    arguments = f"{emitter.value(summed.view)}, {entries}, {_assigned(emitter)(summed.total)}"
    emitter.out.line(f"{result} = sum_view_entries({arguments})", node.where)
    emitter.out.line(f"if {result} is None:", node.where)
    with emitter.out.indented():
        emitter.range_loop(node, entries)
    emitter.out.line("else:", node.where)
    with emitter.out.indented():
        emitter.out.line(f"{_assigned(emitter)(summed.total)} = {result}", node.where)


def _holding(emitter: Any) -> Any:
    """What a name holds, as the object the runtime asks about - a field's pointer, not
    the value at it, which is what reading the name in an expression gives."""

    def name_of(cell: Name) -> str:
        symbol = emitter.lookup(cell.last)
        return cell.last if symbol is None else symbol.py

    return name_of


def _assigned(emitter: Any) -> Any:
    """What a statement assigning a name writes: its cell's ``.value``, or the name itself."""

    def target_of(name: Name) -> str:
        symbol = emitter.lookup(name.last)
        return name.last if symbol is None else emitter.use(symbol)[0]

    return target_of
