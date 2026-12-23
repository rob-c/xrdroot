"""A counted loop writing one tree a turn at a time, written as a fill of every turn at once.

``for (Long64_t ev = 0; ev < n; ev++) { tree->Fill(); <the same updates each turn> }``
is what every micro benchmark that writes a file of counters is: ten million turns of
seven branches, and the values of a turn are arithmetic on the turn rather than anything
read off an address. A turn of Python cannot be made cheap enough for ten million of them
- the cap on a test is 300 s and a fill alone is minutes - so the loop is recognised
(:func:`.fill_loops.tree_write_counted`), each branch's values are worked out as one array
- the same values, in the same order, to the last bit - and the tree is filled from them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ...pyroot.trees.tree import TTree

__all__ = ["TreeWritePlan", "fill_tree_counted", "masked_and", "masked_not", "masked_or"]

#: The turns one chunk of a fused fill works out at a time: the memory a fill takes, not its
#: order, since a chunk starts from the value the turn before it ended at.
BULK_CHUNK = 1 << 22


def masked_and(left: Any, right: Any) -> Any:
    """``a && b`` of every turn at once: the turns both hold at."""
    return np.logical_and(left, right)


def masked_or(left: Any, right: Any) -> Any:
    """``a || b`` of every turn at once: the turns either holds at."""
    return np.logical_or(left, right)


def masked_not(value: Any) -> Any:
    """``!a`` of every turn at once."""
    return np.logical_not(value)


@dataclass(eq=False)
class TreeWritePlan:
    """What a fill loop does every turn beyond the fill: a branch's reset, and its step.

    ``reset`` is the condition the branch is put back to ``reset_to`` at - a condition on the
    turn alone, as ``ev % 100000 == 0`` is - and ``step`` is ``'add'`` (``x++``, by
    ``step_by``) or ``'not'`` (``x = !x``) or nothing at all.
    """

    cell: Any
    reset: Any = None
    reset_to: Any = None
    step: str | None = None
    step_by: Any = None


def _prepare_counted_fill(
    tree: Any, count: int, turns: Any, plan: tuple[tuple[Any, ...], ...]
) -> tuple[tuple[TreeWritePlan, ...], list[Any], np.ndarray[Any, Any]] | None:
    """Validate a counted fill request and resolve its rules, branch slots and counter."""
    if type(count) is not int or count < 1 or not plan:
        return None
    rules = tuple(TreeWritePlan(*one) for one in plan)
    slots = _filled_slots(tree)
    if slots is None:
        return None
    named = _named(slots, rules)
    if named is None:
        return None
    counter = _counter(turns, count)
    return None if counter is None else (rules, named, counter)


def fill_tree_counted(
    tree: Any, count: int, turns: Any, plan: tuple[tuple[Any, ...], ...]
) -> tuple[Any, ...] | None:
    """``for (i…) { tree->Fill(); <the updates of a turn> }`` as one fill of every turn.

    Each branch's values over the turns are worked out from the branch's own start, in
    chunks, and handed to the tree as one array - :meth:`xrdroot.pyroot.trees.TTree._fill_bulk`
    keeps them without a call a turn. The answer is what each cell holds once the loop is
    done, one per cell in the plan, and ``None``, before anything is written, when the loop
    must run as written: a tree that is not ROOT's own, a fill that cannot be handed over
    as arrays, or a cell that is not a branch of it.
    """
    prepared = _prepare_counted_fill(tree, count, turns, plan)
    if prepared is None:
        return None
    rules, named, counter = prepared
    last = [rule.cell.value for rule in rules]
    for start in range(0, count, BULK_CHUNK):
        columns = _chunk(counter[start : start + BULK_CHUNK], rules, named, last)
        if columns is None or tree._fill_bulk(columns) is None:
            return None
    return tuple(last)


def _filled_slots(tree: Any) -> dict[int, Any] | None:
    """The holder each branch of a tree being filled reads, and the branch's name.

    Only a tree whose every leaf is one number, read out of a holder rather than through a
    call, can be filled from arrays: anything else is a value only its address knows.
    """
    if type(tree) is not TTree:
        return None
    store = tree._store
    if store is None:
        return None
    plain = store._plain if store._plain is not None else store._plain_slots()
    if plain is None or not store._held:
        return None
    holders = zip(store.slots.values(), plain, strict=False)
    return {id(holder): slot for slot, (_, holder) in holders}


def _named(slots: dict[int, Any], plan: tuple[TreeWritePlan, ...]) -> list[Any] | None:
    """The branch each cell of a plan is, when every one is a branch of its own."""
    found = [slots.get(id(rule.cell)) for rule in plan]
    if any(slot is None for slot in found) or len({id(slot) for slot in found}) != len(found):
        return None
    return found


def _counter(turns: Any, count: int) -> np.ndarray[Any, Any] | None:
    """``0, 1, 2 …`` to the last turn, as a condition on the turn is asked of every turn."""
    if type(turns) is not range or len(turns) != count:
        return None
    return np.arange(turns.start, turns.stop, turns.step, dtype=np.int64)


def _chunk(
    counter: np.ndarray[Any, Any],
    plan: tuple[TreeWritePlan, ...],
    named: list[Any],
    last: list[Any],
) -> dict[str, Any] | None:
    """One chunk of every branch's values, from the value the turn before it left, and the
    value the chunk's last turn leaves - kept in ``last``."""
    columns: dict[str, Any] = {}
    for index, rule in enumerate(plan):
        column, last[index] = _column(rule, counter, last[index], named[index].dtype)
        if column is None:
            return None
        columns[named[index].name] = column
    return columns


def _column(
    rule: TreeWritePlan, counter: np.ndarray[Any, Any], start: Any, dtype: np.dtype[Any]
) -> Any:
    """The values this branch fills over ``counter`` and the value it holds after them."""
    if rule.step == "not":
        return _toggled(counter, start, dtype)
    delta = np.zeros(len(counter), dtype=dtype)
    if rule.step == "add":
        delta += rule.step_by
    resets = None if rule.reset is None else rule.reset(counter)
    return _stepped(delta, start, resets, rule.reset_to, dtype)


def _toggled(
    counter: np.ndarray[Any, Any], start: Any, dtype: np.dtype[Any]
) -> tuple[np.ndarray[Any, Any], Any]:
    """``x = !x`` every turn: the value a turn fills is the start with the parity of the
    turns before it, which is one exclusive-or accumulated in the turns' order."""
    flips = np.ones(len(counter) + 1, dtype=bool)
    flips[0] = bool(start)
    values = np.bitwise_xor.accumulate(flips)
    return values[: len(counter)], values[-1]


def _stepped(
    delta: np.ndarray[Any, Any],
    start: Any,
    resets: Any,
    reset_to: Any,
    dtype: np.dtype[Any],
) -> tuple[np.ndarray[Any, Any], Any]:
    """The values a branch fills as ``x += delta[i]`` a turn, put back to ``reset_to`` at the
    turns ``resets`` holds at - from ``start``.

    Each run of turns between two resets is added up in the turns' own order
    (``np.add.accumulate``, one add at a time, in the branch's type), so the value the
    branch holds at every turn is the value the loop's turns would have left it.
    """
    count = len(delta)
    filled = np.empty(count + 1, dtype=dtype)
    value = _cast(start, dtype)
    filled[0] = value
    done = 0
    places = np.flatnonzero(resets) if resets is not None else np.empty(0, dtype=np.intp)
    for position in places.tolist():
        value = _accumulated(filled, delta, done, position, value)
        value = _reset_to(_cast(reset_to, dtype), delta[position])
        filled[position + 1] = value
        done = position + 1
    value = _accumulated(filled, delta, done, count, value)
    return filled[:count], value


def _accumulated(
    filled: np.ndarray[Any, Any],
    delta: np.ndarray[Any, Any],
    start: int,
    end: int,
    value: Any,
) -> Any:
    """Turn ``start`` to ``end`` added to ``value`` in order, into ``filled``; the value
    the turn before ``end`` leaves."""
    if end <= start:
        return value
    started = np.empty(end - start + 1, dtype=filled.dtype)
    started[0] = value
    started[1:] = delta[start:end]
    done = np.add.accumulate(started, dtype=filled.dtype)
    filled[start + 1 : end + 1] = done[1:]
    return done[-1]


def _reset_to(value: Any, delta: Any) -> Any:
    """``value`` with one turn's step added to it, the way the accumulates above add."""
    started = np.empty(2, dtype=value.dtype)
    started[0] = value
    started[1] = delta
    return np.add.accumulate(started, dtype=started.dtype)[-1]


def _cast(value: Any, dtype: np.dtype[Any]) -> Any:
    """``value`` as the branch's type holds it, which is what C's assignment does."""
    return np.asarray(value).astype(dtype)[()]
