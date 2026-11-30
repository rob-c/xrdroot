"""``ROOT::Fit::FitResult`` and ``ROOT::Math::Minuit2Minimizer``: the two names tutorials use.

A tutorial asks the fitter for its ``ROOT::Fit::FitResult`` and reads it by ROOT's
own member names - ``Parameters()``, ``Errors(i)``, ``Chi2()``, ``Ndf()``,
``CovarianceMatrix()``, ``ParName(i)`` - so the engine's result is wrapped here
under those names rather than renamed. ``ROOT.Fit.MinimizerOptions`` is the same
class ``ROOT.Math.MinimizerOptions`` is, because ROOT's is one class in one
namespace and scripts reach it through whichever name their macro spelled.

``Minuit2Minimizer`` is the concrete ``ROOT::Math::Minimizer`` ROOT's
``Factory::CreateMinimizer("Minuit2")`` hands back; here it is the same
pure-Python Minuit2 the fits use, with ROOT's ``MinimizerType``/``Algorithm``
answered from what it was built with.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .mathstools import Minimizer

__all__ = [
    "EMinimizerType",
    "FitResult",
    "Minuit2Minimizer",
    "kCombined",
    "kFumili",
    "kFumili2",
    "kMigrad",
    "kMigradBFGS",
    "kScan",
    "kSimplex",
]


class FitResult:
    """``ROOT::Fit::FitResult``: what a fit found, read by ROOT's member names.

    Construct it with no argument and it reads as ROOT's invalid result - zero
    parameters, ``IsValid()`` false - which is what a fit that never ran leaves.
    """

    def __init__(self, found: Any = None) -> None:
        self._found = found

    def Parameters(self) -> list[float]:
        """``Parameters()``: every parameter's value at the minimum."""
        return [] if self._found is None else [float(value) for value in self._found.parameters]

    def Errors(self, index: int | None = None) -> Any:
        """``Errors(i)``: one parameter's error, or all of them when no index is given."""
        errors = [] if self._found is None else [float(error) for error in self._found.errors]
        return errors if index is None else errors[index]

    def Chi2(self) -> float:
        """``Chi2()``: the chi-square, which for a likelihood fit is twice the NLL."""
        if self._found is None:
            return 0.0
        return float(self._found.chi2 if self._found.chi2 is not None else self._found.fcn)

    def Ndf(self) -> int:
        """``Ndf()``: the number of degrees of freedom."""
        return 0 if self._found is None else int(self._found.ndf)

    def MinFcnValue(self) -> float:
        """``MinFcnValue()``: the function's value at the minimum, before any doubling."""
        return 0.0 if self._found is None else float(self._found.fcn)

    def CovarianceMatrix(self, row: int | None = None, column: int | None = None) -> Any:
        """``CovarianceMatrix()``, or one of its elements when two indices are given."""
        covariance = (
            np.zeros((0, 0)) if self._found is None
            else np.asarray(self._found.covariance, dtype=np.float64)
        )  # fmt: skip
        if row is None:
            return covariance
        row_values = [float(value) for value in covariance[row]]
        return row_values if column is None else row_values[column]

    def Correlation(self, row: int, column: int) -> float:
        """``Correlation(i, j)``: the covariance scaled by the two errors."""
        covariance = self.CovarianceMatrix()
        errors = self.Errors()
        if not len(errors):
            return 0.0
        return float(covariance[row][column] / (errors[row] * errors[column]))

    def ParName(self, index: int) -> str:
        """``ParName(i)``: a parameter's name."""
        return "" if self._found is None else str(self._found.parameter_names[index])

    def GetParameterName(self, index: int) -> str:
        """``GetParameterName(i)``: the same under ROOT's other spelling."""
        return self.ParName(index)

    def Status(self) -> int:
        """``Status()``: Minuit2's status code, 0 for a good minimum."""
        return 0 if self._found is None else int(self._found.status)

    def IsValid(self) -> bool:
        """``IsValid()``: whether Minuit believes the minimum."""
        return bool(self._found is not None and self._found.valid)

    def Edm(self) -> float:
        """``Edm()``: the estimated distance to the minimum."""
        return 0.0 if self._found is None else float(self._found.edm)

    def NCalls(self) -> int:
        """``NCalls()``: how many times the function was evaluated."""
        return 0 if self._found is None else int(self._found.nfev)

    def Print(self) -> str:
        """``Print()``: ROOT's summary, one line per parameter, and the chi-square."""
        lines = [f"Minimizer is Minuit2 / {'' if self._found is None else self._found.minimizer}"]
        lines += [
            f"  {self.ParName(index):12s} {value:12.6g}  {self.Errors(index):12.6g}"
            for index, value in enumerate(self.Parameters())
        ]
        lines.append(f"Chi2 = {self.Chi2():.6g}  Ndf = {self.Ndf()}")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.Print()


class Minuit2Minimizer(Minimizer):
    """``ROOT::Math::Minuit2Minimizer``: Minuit2 behind ROOT's ``Minimizer`` interface.

    Built either way ROOT builds one: ``Minuit2Minimizer("Fumili")`` by name, or
    ``Minuit2Minimizer(ROOT.Math.kFumili)`` by ``EMinimizerType``. The algorithm decides how
    the minimisation is run; here every one of them runs the pure-Python Minuit2, and the
    name is what ``Algorithm()`` reports, which is what a tutorial prints.
    """

    def __init__(self, kind: Any = "Migrad", algorithm: Any = "") -> None:
        super().__init__("Minuit2", algorithm or _algorithm_name(kind))

    def MinimizerType(self) -> str:
        """``MinimizerType()``: ``"Minuit2"``, the name ``Factory`` created it under."""
        return "Minuit2"

    def Algorithm(self) -> str:
        """``Algorithm()``: the algorithm it was built with, ``Migrad`` by default."""
        return self._algorithm

    def SetMinimizationType(self, kind: Any) -> None:
        """``SetMinimizationType(type)``: the same choice, made after construction."""
        self._algorithm = _algorithm_name(kind)


def _algorithm_name(kind: Any) -> str:
    """The algorithm's ROOT name, from either its spelling or its ``EMinimizerType`` value."""
    if isinstance(kind, int) and kind in _ALGORITHMS:
        return _ALGORITHMS[kind]
    return str(kind or "Migrad")


#: ``ROOT::Math::EMinimizerType``, the algorithm a ``Minuit2Minimizer`` is built with. The
#: numbers are ROOT's, because a macro passes the constant and a script may pass the number.
kMigrad: int = 0
kSimplex: int = 1
kCombined: int = 2
kScan: int = 3
kFumili: int = 4
kMigradBFGS: int = 5
kFumili2: int = 6

#: ``EMinimizerType`` by name, so ``Minuit2Minimizer("Fumili")`` and
#: ``Minuit2Minimizer(ROOT.Math.kFumili)`` are the same request.
EMinimizerType: dict[str, int] = {
    "Migrad": kMigrad,
    "Simplex": kSimplex,
    "Combined": kCombined,
    "Scan": kScan,
    "Fumili": kFumili,
    "MigradBFGS": kMigradBFGS,
    "Fumili2": kFumili2,
}

#: The same table the other way, so a constant can be read back as its name.
_ALGORITHMS: dict[int, str] = {value: name for name, value in EMinimizerType.items()}
