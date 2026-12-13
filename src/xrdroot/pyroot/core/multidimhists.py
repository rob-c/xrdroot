"""The histograms of ``TMultiDimFit``: of its variables and quantity, and of what it misses.

``MakeHistograms`` books them, in ROOT's names and with ROOT's limits, and they are filled when
the parameterisation is found. A histogram there already stays the one it was.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import numpy as np

from .hists import TH1D, TH2D

__all__ = ["book", "fill"]


def _of_variables(wanted: set[str], fit: Any, bins: list[int]) -> Iterator[tuple[str, Any]]:
    """The histograms there is one of for each variable: names, and what each is made with."""
    reach = (fit.smallest - fit.mean, fit.largest - fit.mean)
    for at in range(fit.dimensions):
        if "x" in wanted:
            edges = (bins[0], float(fit.low[at]), float(fit.high[at]))
            yield "x", (TH1D, f"x_{at}_orig", f"Original variable # {at}", *edges)
        if "n" in wanted:
            yield "n", (TH1D, f"x_{at}_norm", f"Normalized variable # {at}", bins[0], -1, 1)
        if "r1" in wanted:
            title = f"Computed residual versus x_{at}"
            yield "r1", (TH2D, f"res_x_{at}", title, bins[0], -1, 1, bins[1], *reach)


def _of_quantity(fit: Any, bins: list[int]) -> Iterator[tuple[str, Any]]:
    """The histograms there is one of."""
    reach = (fit.smallest - fit.mean, fit.largest - fit.mean)
    across = (bins[0], *reach)
    yield "d", (TH1D, "d_orig", "Original Quantity", bins[0], fit.smallest, fit.largest)
    yield "s", (TH1D, "d_shifted", "Shifted Quantity", *across)
    title = "Computed residuals vs Quantity"
    yield "r2", (TH2D, "res_d", title, *across, bins[1], *reach)
    yield "r3", (TH1D, "res_train", "Computed residuals over training sample", *across)
    yield "r4", (TH1D, "res_test", "Distribution of residuals from test", *across)


#: The options, in the order ROOT books what they ask for.
_ORDER = ("x", "d", "n", "s", "r1", "r2", "r3", "r4")


def book(histograms: Any, option: str, fit: Any, bins: list[int]) -> set[str]:
    """What the ``option`` asks for made and listed, and which that is; ``a`` is everything."""
    wanted = {part for part in _ORDER if part in option or "a" in option}
    made = [*_of_variables(wanted, fit, bins), *_of_quantity(fit, bins)]
    for part in _ORDER:
        for owner, (kind, name, *rest) in made:
            if owner == part and part in wanted and not histograms.FindObject(name):
                histograms.Add(kind(name, *rest))
    return wanted


def fill(histograms: Any, booked: set[str], fit: Any) -> None:
    """Those ``booked`` filled from a parameterisation just found; the one of the test rows is
    for the fit to fill."""
    missed, weights = fit.residuals, np.ones(len(fit.points))
    columns: dict[str, dict[str, tuple[Any, ...]]] = {
        "d": {"d_orig": (fit.points.quantity,)},
        "s": {"d_shifted": (fit.quantity,)},
        "r2": {"res_d": (fit.quantity, missed)},
        "r3": {"res_train": (missed,)},
        "x": {f"x_{at}_orig": (column,) for at, column in enumerate(fit.points.x.T)},
        "n": {f"x_{at}_norm": (column,) for at, column in enumerate(fit.x.T)},
        "r1": {f"res_x_{at}": (column, missed) for at, column in enumerate(fit.x.T)},
    }
    for part in booked & set(columns):
        for name, values in columns[part].items():
            histograms.FindObject(name).FillN(len(weights), *map(np.array, values), weights)
