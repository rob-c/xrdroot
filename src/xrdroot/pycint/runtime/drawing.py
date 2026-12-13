"""A loop that draws the same number over and over, keeping only the last, done all at once.

``for (i = 0; i < N; i++) x = r->Gaus(0, 1);`` is how a C++ program measures what a draw
costs, or throws away the start of a stream: ``testrandom.C`` does it two million times for
each of thirteen distributions and eleven generators. A generator's draws take ``n`` for the
stream's next ``n``, and so do a function's, so the loop is one draw of them all, of which the
last is kept - and the generator is left where the loop would have left it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...random import TRandom

__all__ = ["last_drawn"]

#: How many numbers are drawn at a time: the memory is a batch's, however many turns there are.
BATCH = 1 << 20


def last_drawn(draw: Callable[..., Any], turns: int, *args: Any) -> Any:
    """What the last of ``turns`` calls of ``draw`` answers, there being at least one."""
    many = _many(draw, args)
    if many is None:
        for _ in range(turns - 1):
            draw(*args)
        return draw(*args)
    while turns > BATCH:
        many(BATCH)
        turns -= BATCH
    return many(turns)[-1].item()


def _many(draw: Callable[..., Any], args: tuple[Any, ...]) -> Callable[[int], Any] | None:
    """What draws as many at once as it is asked for, if what ``draw`` is a method of can."""
    beneath: Any = getattr(getattr(draw, "__self__", None), "_xrd", None)
    if isinstance(beneath, TRandom):
        return lambda count: draw(*args, n=count)
    if not args and hasattr(beneath, "get_random"):
        from ...pyroot.core.randoms import current_generator

        return lambda count: beneath.get_random(count, rng=current_generator())
    return None
