"""The fills of a loop, kept until the loop is done and added to the histogram as arrays.

``with gathered(h) as h_fills:`` is what the translator writes about a loop in which nothing
looks at ``h`` but to fill it (:mod:`xrdroot.pycint.gathering`). A ``Fill`` of arrays adds
each of their entries in turn, in the order and to the last bit that a ``Fill`` of each would.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np

__all__ = ["gathered"]

#: The histograms a ``Fill`` of arrays is known to be that for: not a profile or a ``TH2Poly``,
#: which a pointer to a ``TH1`` or ``TH2`` may as well point to.
PLAIN = re.compile(r"TH[123][CSILFD]")
#: How many fills are kept at once: a loop of fifty million holds no more than this.
STEP = 65_536
#: What every value of a column must be for it to be an array of doubles.
NUMBERS = (int, float, np.integer, np.floating, np.bool_)


class gathered:
    """Stands for a histogram while a loop runs."""

    def __init__(self, histogram: Any) -> None:
        self._histogram = histogram
        self._kept: list[tuple[Any, ...]] = []

    def __enter__(self) -> Any:
        """What the loop fills: this, or the histogram itself where that is not a plain one -
        none at all, or one of a class whose ``Fill`` is its own."""
        kind = type(self._histogram)
        plain = kind.__module__.startswith("xrdroot.") and PLAIN.fullmatch(kind.__name__)
        return self if plain else self._histogram

    def __exit__(self, *error: object) -> None:
        self._filled()

    def Fill(self, *values: Any) -> None:
        self._kept.append(values)
        if len(self._kept) == STEP:
            self._filled()

    def _filled(self) -> None:
        """Every fill kept, done: at once if they are of numbers, else each as it was asked."""
        kept, self._kept = self._kept, []
        columns = list(zip(*kept, strict=True))
        if all(issubclass(kind, NUMBERS) for column in columns for kind in set(map(type, column))):
            if kept:
                self._histogram.Fill(*(np.array(column, dtype=np.float64) for column in columns))
            return
        for values in kept:
            self._histogram.Fill(*values)
