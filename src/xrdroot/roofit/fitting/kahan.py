"""``ROOT::Math::KahanSum``: the compensated sum RooFit adds a likelihood's terms with.

Minuit differentiates the likelihood numerically, so the last bits of its
value move where Minuit goes - and a correctly rounded sum is not the same
number as RooFit's compensated one. This is RooFit's, step for step: one
running sum, one carry, each term added as ``KahanSum::Add`` adds it, the
value the running sum alone (``Sum()``).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import numpy as np

__all__ = ["COMPILED_ABOVE", "Kahan"]

#: Terms above which the compiled loop is used: below it, a Python loop is cheaper than
#: numba's one-time compile, and a binned likelihood's hundred terms never reach it.
COMPILED_ABOVE = 4096

#: The compiled recurrence once built: a kernel, ``False`` when it cannot be, ``None`` untried.
_compiled: Any = None


def _kernel(total: float, carry: float, values: Any) -> tuple[float, float]:
    """The recurrence alone, written to be compiled by numba and called by nothing else."""
    for x in values:
        y = x - carry
        t = total + y
        carry = (t - total) - y
        total = t
    return total, carry


def _compiled_run(total: float, carry: float, values: Any) -> tuple[float, float] | None:
    """The recurrence through numba, or ``None`` when numba cannot compile or run it.

    The kernel runs the identical steps on the identical order, so its answer is the loop's
    to the last bit; only the interpreter is left out. numba is an optional extra, so a kit
    without it falls back to the loop rather than failing a fit.
    """
    global _compiled
    if _compiled is None:
        try:
            from numba import njit

            _compiled = njit(cache=True)(_kernel)
        except Exception:
            _compiled = False
    if _compiled is False:
        return None
    try:
        return tuple(_compiled(total, carry, values))
    except Exception:
        _compiled = False
        return None


class Kahan:
    """A running compensated sum."""

    __slots__ = ("total", "carry")

    def __init__(self, total: float = 0.0, carry: float = 0.0) -> None:
        self.total = total
        self.carry = carry

    def add(self, x: float) -> None:
        y = x - self.carry
        t = self.total + y
        self.carry = (t - self.total) - y
        self.total = t

    def extend(self, values: Iterable[float]) -> Kahan:
        """Add every value in turn, exactly as ``KahanSum::Add`` adds each one.

        A large array goes through the compiled recurrence, which is the same steps without
        the interpreter; anything smaller, and any kit whose numba is missing, loops here -
        over a list, since Python boxes an array's elements far more slowly than a list's.
        """
        if isinstance(values, np.ndarray) and values.size > COMPILED_ABOVE:
            found = _compiled_run(self.total, self.carry, values)
            if found is not None:
                self.total, self.carry = found
                return self
            values = values.tolist()
        total, carry = self.total, self.carry
        for x in values:
            y = x - carry
            t = total + y
            carry = (t - total) - y
            total = t
        self.total, self.carry = total, carry
        return self
