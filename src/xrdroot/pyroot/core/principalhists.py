"""The histograms ``TPrincipal::MakeHistograms`` fills: the data, its components, what is missed.

ROOT fills them a row at a time and a component fewer at a time. A ``TH1F`` adds in floats, so
the order of the fills is part of the numbers, and the arrays filled here are in that order.
"""

from __future__ import annotations

from collections.abc import Iterator
from math import sqrt
from typing import Any

import numpy as np

from .hists import TH1F, TH2F

__all__ = ["histograms"]


def _titled(histogram: Any, x: str, y: str = "") -> Any:
    histogram.SetXTitle(x)
    if y:
        histogram.SetYTitle(y)
    return histogram


def _eigenvalues(name: str, found: Any) -> Any:
    """``_e``: the eigenvalues, one to a bin."""
    size = found.variables
    title = "Eigenvalues of Covariance matrix"
    histogram = _titled(TH1F(f"{name}_e", title, size, 0, size), "Eigenvalue")
    for at, value in enumerate(found.values.tolist()):
        histogram.Fill(at, value)
    return histogram


def _residuals(name: str, missed: Any) -> Any:
    """``_s``: the squares of what is missed with so many components, a row's on average."""
    rows, size = len(missed), missed.shape[-1]
    histogram = _titled(
        TH1F(f"{name}_s", "E_{N}", size - 1, 1, size), "N", "#sum_{i=1}^{M} (x_{i} - x'_{N,i})^{2}"
    )
    kept = np.broadcast_to(np.arange(size, 0, -1.0)[:, None], missed.shape)
    histogram.FillN(missed.size, kept.ravel(), (missed * missed).ravel())
    histogram.Scale(1.0 / rows)
    return histogram


def _pattern(name: str, at: int, found: Any, rows: Any) -> Any:
    """``_x``: a variable as it came, four sigmas either side of its mean."""
    centre, spread = float(found.means[at]), 4 * float(found.sigmas[at])
    histogram = TH1F(
        f"{name}_x{at:03d}", f"Pattern space, variable {at}", _bins(len(rows)),
        centre - spread, centre + spread,
    )  # fmt: skip
    histogram.FillN(len(rows), rows[:, at], np.ones(len(rows)))
    return _titled(histogram, f"x_{{{at}}}")


def _distance(name: str, at: int, found: Any, missed: Any) -> Any:
    """``_d``: how many sigmas of a variable are missed, against the components kept."""
    size = found.variables
    histogram = TH2F(
        f"{name}_d{at:03d}", f"Distance from pattern to feature space, variable {at}",
        _bins(len(missed)), 0, 20, size - 1, 1, size,
    )  # fmt: skip
    away = np.abs(missed[..., at]) / (found.sigmas[at] if found.normalised else 1.0)
    kept = np.broadcast_to(np.arange(size, 0, -1.0), away.shape)
    histogram.FillN(away.size, away.ravel(), kept.ravel(), np.ones(away.size))
    return _titled(histogram, f"|x_{{{at}}} - x'_{{{at},N}}|/#sigma_{{{at}}}", "N")


def _feature(name: str, at: int, found: Any, components: Any) -> Any:
    """``_p``: a component, to ten times the spread its eigenvalue gives it."""
    reach = 10 * sqrt(abs(float(found.values[at]) * found.trace))
    histogram = TH1F(f"{name}_p{at:03d}", f"Feature space, variable {at}", 100, -reach, reach)
    histogram.FillN(len(components), components[:, at], np.ones(len(components)))
    return _titled(histogram, f"p_{{{at}}}")


def _bins(rows: int) -> int:
    """A bin for every hundred rows, and one for fewer."""
    return max(rows // 100, 1) if rows else 0


def _missed(found: Any, rows: Any, components: Any) -> Any:
    """What is missed of each row with all its components, one fewer, and so on down to one."""
    kept = range(found.variables, 0, -1)
    return np.stack([rows - found.restored(components, count) for count in kept], axis=1)


def histograms(name: str, wanted: str, found: Any, rows: Any, there: set[str]) -> Iterator[Any]:
    """The histograms ``wanted``, by option letter, that are not ``there``, as ROOT lists them."""
    first = {"E": "_e", "S": "_s", "X": "_x000", "D": "_d000", "P": "_p000"}
    made = {letter for letter in wanted if name + first[letter] not in there}
    components = found.components(rows)
    missed = _missed(found, rows, components) if made & {"S", "D"} else None
    if "E" in made:
        yield _eigenvalues(name, found)
    if "S" in made:
        yield _residuals(name, missed)
    each = {"X": (_pattern, rows), "D": (_distance, missed), "P": (_feature, components)}
    for at in range(found.variables):
        yield from (fill(name, at, found, of) for letter, (fill, of) in each.items()
                    if letter in made)  # fmt: skip
