"""Whether calling a function does anything but answer, read from its code.

A ``TF1`` made from code is evaluated on many points with one call where it
can be (:func:`~xrdroot.pyroot.core.funcs.adapted`), and each value is what
a point at a time would have given. But a function may also *do* something
each time: count its calls, as ``mathmoreIntegration.C``'s does to compare
integrators, remember its last point, print, or draw a random number. ROOT
calls it once for every point, and one call for all of them would count one,
remember an array and print once, without a word. Such code is told by what
it stores and what it names, and is called as ROOT calls it.

A function wrongly thought to have an effect is only slower, so what cannot
be told is taken as one where telling is cheap, and no further.
"""

from __future__ import annotations

import dis
from collections.abc import Callable, Iterator, MutableMapping, MutableSequence
from functools import partial
from types import CodeType, FunctionType
from typing import Any

import numpy as np

__all__ = ["has_effects"]

#: The instructions that store outside the function running them.
OUTSIDE = frozenset({"STORE_GLOBAL", "DELETE_GLOBAL", "STORE_ATTR", "DELETE_ATTR"})

#: What is printed with, and what moves on each time a number is drawn from it.
TELLING = frozenset({"cout", "cerr", "clog", "print", "printf", "fprintf", "puts", "putchar",
                     "Printf", "gRandom", "rand"})  # fmt: skip

#: What a global may be for an element of it to be stored to.
CONTAINERS = (MutableSequence, MutableMapping, np.ndarray)


def _function(fn: Any) -> FunctionType | None:
    """The Python function a callable comes down to: itself, the one a partial call holds, a
    bound method's, an object's ``operator()``; ``None`` for one that is not Python's, as a
    NumPy ufunc is not."""
    while isinstance(fn, partial):
        fn = fn.func
    if not isinstance(fn, FunctionType):
        fn = getattr(fn, "__func__", type(fn).__call__)
    return fn if isinstance(fn, FunctionType) else None


def _codes(code: CodeType) -> Iterator[CodeType]:
    """``code``, and that of every function written inside it."""
    yield code
    for constant in code.co_consts:
        if isinstance(constant, CodeType):
            yield from _codes(constant)


def _reached(fn: FunctionType, code: CodeType) -> list[Any]:
    """The globals ``code`` names, and what ``fn`` closes over: what it may call or store to."""
    found = [fn.__globals__[name] for name in code.co_names if name in fn.__globals__]
    for cell in fn.__closure__ or ():
        try:
            found.append(cell.cell_contents)
        except ValueError:  # a name of the function around it not yet given a value
            continue
    return found


def _stores(code: CodeType, reached: list[Any]) -> bool:
    """Whether ``code`` stores to a global, an attribute, a variable of the function around it,
    or - where it stores to an element of anything - names a container that is not its own."""
    for step in dis.get_instructions(code):
        if step.opname in OUTSIDE:
            return True
        if step.opname == "STORE_DEREF" and step.argval in code.co_freevars:
            return True
        if step.opname == "STORE_SUBSCR" and any(isinstance(one, CONTAINERS) for one in reached):
            return True
    return False


def has_effects(fn: Callable[..., Any]) -> bool:
    """Whether a call of ``fn``, or of a function it calls by name, does more than answer."""
    waiting, seen = [_function(fn)], set()
    while waiting:
        one = waiting.pop()
        if one is None or one in seen:
            continue
        seen.add(one)
        for code in _codes(one.__code__):
            reached = _reached(one, code)
            if TELLING.intersection(code.co_names) or _stores(code, reached):
                return True
            waiting += [other for other in reached if isinstance(other, FunctionType)]
    return False
