"""What ``TMultiDimFit`` prints: ``Print``'s seven parts and the table of functions it keeps.

ROOT writes them to ``std::cout`` and changes its precision on the way, which nothing sets
back: the statistics leave it at four digits, for the parts after them and for the rest of the
programme. So the numbers here are written with the precision ``cout`` has at the time.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import numpy as np
from pyfit.multidim.terms import control

from ...cppstd.streams import cout

__all__ = ["report", "table_heading", "table_line"]

#: The polynomials by their kind: what ``Print`` calls them, and their letter in a formula.
_KINDS = (("Monomials", "y"), ("Chebyshev polynomials", "C"), ("Legendre polynomials", "L"))
#: Why the search for functions ended, by :data:`pyfit.multidim.search.MAX_STUDY` and on.
_REASONS = (
    "max allowed studies reached",
    "all candidates considered several times",
    "wanted relative error obtained",
    "max number of terms reached",
)


def _number(value: float, width: int = 0, precision: int = 0) -> str:
    """A number as ``cout`` would write it; a ``precision`` given is left behind, as there."""
    if precision:
        cout.precision(precision)
    return f"{float(value):{width}.{cout.precision()}g}"


def table_heading() -> str:
    """The line over the functions kept, where the class is verbose."""
    return "Coeff   SumSqRes    Contrib   Angle      QM   Func     Value        W^2  Powers\n"


def table_line(fit: Any, kept: Any) -> str:
    """One function just kept: what it took, what it left, and which it is."""
    powers = fit.powers[kept.index]
    columns = [
        f"{len(fit.search.kept):5d}",
        _number(kept.left, 10, 4),
        _number(kept.taken, 10, 4),
        _number(kept.angle, 7, 3),
        _number(control(powers, fit.most), 7, 3),
        f"{kept.index:5d}",
        _number(kept.coefficient, 10, 4),
        _number(kept.norm, 10, 4),
    ]
    return " ".join(columns) + " " + "".join(f" {power - 1}" for power in powers) + "\n"


def _lines(rows: list[tuple[str, Any]], width: int) -> str:
    """Lines of a name and a number, the numbers in one column."""
    return "".join(
        f" {name:{width}}{value if isinstance(value, (int, str)) else _number(value)}\n"
        for name, value in rows
    )


def _parameters(fit: Any, _: Any) -> Iterator[str]:
    limits = fit.limits
    yield "User parameters:\n----------------\n"
    yield _lines([
        ("Variables:", fit.dimensions), ("Data points:", len(fit.points)),
        ("Max Terms:", limits.terms), ("Power Limit Parameter:", fit.power_limit),
        ("Max functions:", fit.count), ("Max functions to study:", limits.study),
        ("Max angle (optional):", limits.max_angle), ("Min angle:", limits.min_angle),
        ("Relative Error accepted:", limits.relative_error),
        ("Maximum Powers:", "".join(f" {power - 1}" for power in fit.most)),
    ], 30)  # fmt: skip
    yield f"\n Parameterisation will be done using {_KINDS[fit.kind][0]}\n\n"


def _statistics(fit: Any, _: Any) -> Iterator[str]:
    mean = fit.mean if fit.search is not None else 0.0
    yield "Sample statistics:\n------------------\n                 D"
    yield "".join(f" {at + 1:10d}" for at in range(fit.dimensions)) + "\n"
    for name, quantity, each in (
        (" Max:   ", fit.largest - mean, fit.high),
        (" Min:   ", fit.smallest - mean, fit.low),
        (" Mean:  ", fit.mean, fit.means),
    ):
        yield name + _number(quantity, 10, 7)
        yield "".join(f" {_number(value, 10, 4)}" for value in each) + "\n"
    yield f" Function Sum Squares:         {_number(fit.squares)}\n\n"


def _ratio(value: float, by: float) -> float:
    """``value / by`` as C++ divides, where ``by`` may be nought."""
    with np.errstate(all="ignore"):
        return float(np.float64(value) / by)


def _reduced(fit: Any) -> float:
    return _ratio(fit.chi2, len(fit.points) - len(fit.coefficients))


def _results(fit: Any, _: Any) -> Iterator[str]:
    found = fit.search is not None
    yield "Results of Parameterisation:\n----------------------------\n"
    yield _lines([
        ("Total reduction of square residuals", fit.taken),
        ("Relative precision obtained:", fit.precision),
        ("Error obtained:", fit.error_squares),
        ("Multiple correlation coefficient:", _ratio(fit.taken, fit.total) if found else 0),
        ("Reduced Chi square over sample:", _reduced(fit)),
        ("Maximum residual value:", fit.furthest(1)[0]),
        ("Minimum residual value:", fit.furthest(-1)[0]),
        ("Estimated root mean square:", fit.spread),
        ("Maximum powers used:", "".join(f"{power} " for power in fit.reached)),
    ], 39)  # fmt: skip
    yield " Function codes of candidate functions.\n"
    yield "  1: considered,  2: too little contribution,  3: accepted."
    for at, code in enumerate(fit.search.codes if found else []):
        yield ("" if at % 10 else " " if at % 60 else "\n ") + str(code)
    reason = _REASONS[fit.search.reason] if found else "some unknown reason"
    yield f"\n Loop over candidates stopped because {reason}\n\n"


def _fitted(fit: Any, tested: tuple[float, float, float]) -> Iterator[str]:
    error, precision, coefficient = tested
    yield "Results of Fit:\n---------------\n"
    yield _lines([
        ("Test sample size:", len(fit.tests)),
        ("Multiple correlation coefficient:", coefficient),
        ("Relative precision obtained:", precision),
        ("Error obtained:", error),
        ("Reduced Chi square over sample:", _reduced(fit)),
    ], 39)  # fmt: skip
    yield "\n"
    yield "fitter"


def _coefficients(fit: Any, _: Any) -> Iterator[str]:
    yield "Coefficients:\n-------------\n   #         Value        Error   Powers\n"
    yield " ---------------------------------------\n"
    found = zip(fit.coefficients, fit.errors, fit.chosen, strict=True)
    for at, (value, error, powers) in enumerate(found):
        yield f" {at:3d}  {_number(value, 12)}  {_number(error, 12)}  "
        yield "".join(f" {power - 1:3d}" for power in powers) + "\n"
    yield "\n"


def _correlations(_: Any, __: Any) -> Iterator[str]:
    yield "correlation"


def _factor(kind: int, at: int, power: int) -> str:
    """One variable's part of a term: nothing for no power, and the variable for the first."""
    if power < 2:
        return f" * y_{at}" if power else ""
    return f" * y_{at}^{power}" if kind == 0 else f" * {_KINDS[kind][1]}_{power}(y_{at})"


def _formula(fit: Any, _: Any) -> Iterator[str]:
    yield "Parameterization:\n-----------------\n  Normalised variables: \n"
    for at, (low, high) in enumerate(zip(fit.low, fit.high, strict=True)):
        top = _number(high)
        yield f"\ty_{at}\t= 1 + 2 * (x_{at} - {top}) / ({top} - {_number(low)})\n"
    yield "\n  f(" + ", ".join(f"y_{at}" for at in range(fit.dimensions)) + ") = "
    for at, (value, powers) in enumerate(zip(fit.coefficients, fit.chosen, strict=True)):
        sign = ("\n\t- " if value < 0 else "\n\t+ ") if at else ""
        yield sign + _number(abs(value) if at else value)
        yield "".join(_factor(fit.kind, j, int(power) - 1) for j, power in enumerate(powers))
    yield "\n"


#: ``Print``'s options, in the order the parts are printed.
_PARTS: dict[str, Callable[[Any, Any], Iterator[str]]] = {
    "p": _parameters, "s": _statistics, "r": _results, "f": _fitted, "c": _coefficients,
    "k": _correlations, "m": _formula,
}  # fmt: skip


def report(fit: Any, letters: str, tested: tuple[float, float, float]) -> Iterator[str]:
    """The parts asked for, in pieces to be written as they come; ``"fitter"`` and
    ``"correlation"`` stand for what another class prints."""
    for letter, part in _PARTS.items():
        if letter in letters:
            yield from part(fit, tested)
