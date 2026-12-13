"""What ``Gaus`` and ``Exp`` would make of every draw of a run, worked out before they ask.

A generator's draws are made a run at a time. A program that takes normal numbers one by one
makes each from the draws it finds itself at, by ROOT's loop written out; but what it makes
depends on nothing except where in the run it starts, so the whole run can be answered at
once - :func:`.gauss.every_start` does just that - and each number after that is a look in a
table: the number, and where the next one starts.

The same tables answer a *rejection loop*, which draws until it likes what it drew::

    do { x = r->Exp(tau) + r->Gaus(0, sigma); } while (x <= 0 || x >= 1);

What each try would be is known for every place a try could start, so the tries are a walk
from one start to the next until one is kept (:meth:`Ahead.search`). ROOT's unfolding
tutorials make 200 million such tries to simulate two million events.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from ..cppstd.contraction import fmuladd
from . import gauss, libm

__all__ = ["STEPS", "Ahead", "Step"]

#: One draw of a try: the name of ``TRandom``'s method, and what it is given.
Step = tuple[str, tuple[float, ...]]
#: The methods whose numbers can be told ahead.
STEPS = frozenset(("Rndm", "Uniform", "Exp", "Gaus"))
#: How many places a search looks at first, how much further each time, and at most.
WIDTH, WIDER, WIDEST = 64, 4, 4096


class Ahead:
    """A run of draws, and the number each of them begins."""

    __slots__ = ("_after", "_links", "_logs", "_normals", "_run", "_size", "_values")

    def __init__(self, run: Any) -> None:
        self._size = len(run)
        #: The draws with two more that are no number, for a try that runs past the end.
        self._run = np.concatenate([run, [np.nan, np.nan]])
        self._logs: Any = None
        values, links = gauss.every_start(run)
        self._normals = np.concatenate([values, [np.nan, np.nan]])
        self._links = np.concatenate([links, [self._size + 1] * 2])
        self._values, self._after = self._normals.tolist(), self._links.tolist()

    def normal(self, at: int) -> tuple[float, int] | None:
        """``Gaus(0, 1)`` from the draw ``at``, and where what follows it starts - or ``None``
        if its draws go on past the run's end."""
        after = self._after[at]
        return None if after > self._size else (self._values[at], after)

    def search(
        self,
        at: int,
        steps: Sequence[Step],
        make: Callable[..., Any],
        again: Callable[[Any], Any],
    ) -> tuple[float | None, int]:
        """The first try kept of those that start at ``at``, and where what follows it starts.

        A try is ``make`` of a number from each of the ``steps``, and it is made ``again``
        while that says so; both are given, and answer, arrays. ``None`` if the run ends
        first, and then where the try that ran past its end had started.
        """
        width = WIDTH
        while at < self._size:
            found, at, over = self._window(at, min(width, self._size - at), steps, make, again)
            if over:
                return found, at
            width = min(width * WIDER, WIDEST)
        return None, at

    def _window(
        self, at: int, width: int, steps: Sequence[Step], make: Any, again: Any
    ) -> tuple[float | None, int, bool]:
        """:meth:`search` among the tries that start at one of ``width`` places, and whether
        that ended it."""
        places = np.arange(at, at + width)
        numbers = []
        for name, given in steps:
            number, places = self._drawn(name, given, places)
            numbers.append(number)
        made = make(*numbers)
        more, ends = np.asarray(again(made)).tolist(), places.tolist()
        here = at
        while here < at + width:
            after = ends[here - at]
            if after > self._size:
                return None, here, True
            if not more[here - at]:
                return float(made[here - at]), after, True
            here = after
        return None, here, False

    def _drawn(self, name: str, given: tuple[float, ...], places: Any) -> tuple[Any, Any]:
        """The number each of the ``places`` begins, and where what follows it starts."""
        if name == "Gaus":
            mean, sigma = (*given, 0.0, 1.0)[:2] if not given else (*given, 1.0)[:2]
            return fmuladd(float(sigma), self._normals[places], float(mean)), self._links[places]
        after = np.minimum(places + 1, self._size + 1)
        if name == "Exp":
            return -float(given[0]) * self._logarithms()[places], after
        draws = self._run[places]
        if len(given) < 2:
            return (float(given[0]) * draws if given else draws), after
        low, high = float(given[0]), float(given[1])
        return fmuladd(high - low, draws, low), after

    def _logarithms(self) -> Any:
        """The logarithm of every draw, which ``Exp`` is a multiple of."""
        if self._logs is None:
            self._logs = libm.log(self._run)
        return self._logs
