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
WIDTH, WIDER, WIDEST = 128, 4, 4096


class _Tries:
    """The tries of one kind that start at each draw of a run: what each step is made from -
    a draw, its logarithm or a normal number - and where what follows the try starts."""

    __slots__ = ("after", "sources")

    def __init__(self, sources: list[Any], after: list[int]) -> None:
        self.sources, self.after = sources, after


class Ahead:
    """A run of draws, and the number each of them begins."""

    __slots__ = ("_after", "_links", "_normals", "_run", "_size", "_tries", "_values")

    def __init__(self, run: Any) -> None:
        self._size = len(run)
        #: The draws with two more that are no number, for a try that runs past the end.
        self._run = np.concatenate([run, [np.nan, np.nan]])
        values, links = gauss.every_start(run)
        self._normals = np.concatenate([values, [np.nan, np.nan]])
        self._links = np.concatenate([links, [self._size + 1] * 2])
        self._values, self._after = self._normals.tolist(), self._links.tolist()
        #: The tries asked for so far, by the methods they call.
        self._tries: dict[tuple[str, ...], _Tries] = {}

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
        tries, width = self._of_kind(tuple(name for name, _ in steps)), WIDTH
        while at < self._size:
            stop = min(at + width, self._size)
            made = make(*[
                _number(name, given, source[at:stop])
                for (name, given), source in zip(steps, tries.sources, strict=True)
            ])  # fmt: skip
            kept, here = self._walk(at, stop, again(made).tobytes(), tries.after)
            if kept:
                return float(made[here - at]), tries.after[here]
            if tries.after[min(here, self._size)] > self._size:
                return None, here
            at, width = here, min(width * WIDER, WIDEST)
        return None, at

    def _walk(self, at: int, stop: int, more: bytes, after: list[int]) -> tuple[bool, int]:
        """The place before ``stop`` of the first try kept, or the first place from which the
        walk goes no further: one past ``stop``, or where a try runs past the run's end."""
        here, size = at, self._size
        while here < stop and after[here] <= size:
            if not more[here - at]:
                return True, here
            here = after[here]
        return False, here

    def _of_kind(self, names: tuple[str, ...]) -> _Tries:
        """The tries that call the methods ``names``, worked out for every start at once."""
        found = self._tries.get(names)
        if found is None:
            found = self._tries[names] = self._laid_out(names)
        return found

    def _laid_out(self, names: tuple[str, ...]) -> _Tries:
        places, sources = np.arange(self._size + 1), []
        for name in names:
            if name == "Gaus":
                sources.append(self._normals[places])
                places = self._links[places]
            else:
                draws = self._run[places]
                sources.append(libm.log(draws) if name == "Exp" else draws)
                places = np.minimum(places + 1, self._size + 1)
        return _Tries(sources, places.tolist())


def _number(name: str, given: tuple[float, ...], source: Any) -> Any:
    """What ``TRandom``'s method ``name``, ``given`` that, makes of each of the ``source``."""
    if name == "Gaus":
        mean, sigma = (*given, *(0.0, 1.0)[len(given) :])
        return fmuladd(float(sigma), source, float(mean))
    if name == "Exp":
        return -float(given[0]) * source
    if len(given) < 2:
        return float(given[0]) * source if given and name == "Uniform" else source
    low, high = float(given[0]), float(given[1])
    return fmuladd(high - low, source, low)
