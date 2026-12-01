"""The remaining fitters: binomial efficiency, multi-dimensional fit, fraction FCN, and the panels.

Each is ROOT's own class doing ROOT's own job on data this project already holds:
a binomial efficiency fitted to two histograms, a polynomial in several variables,
the ``FCN`` behind :class:`~.fraction.TFractionFitter`, and the two widgets - a fit
panel and a fit editor - which are recorded here rather than refused, because a
macro opens them and never asks them for anything a headless process can do.

Nothing in this module draws. ``Show``/``Hide`` record the state a macro would have
seen and are answered as no-ops, which is the project's rule for a click-only widget.
"""

from __future__ import annotations

from typing import Any

import numpy as np

__all__ = [
    "TBinomialEfficiencyFitter",
    "TFitEditor",
    "TFitPanel",
    "TFractionFitFCN",
    "TMultiDimFit",
]

#: The Gaussian one-sigma confidence level a binomial error is quoted at.
SIGMA = 1.0


class TBinomialEfficiencyFitter:
    """``TBinomialEfficiencyFitter``: an efficiency ``num/den`` fitted with binomial errors."""

    def __init__(self, numerator: Any, denominator: Any) -> None:
        self._num = list(numerator) if hasattr(numerator, "__iter__") else [numerator]
        self._den = list(denominator) if hasattr(denominator, "__iter__") else [denominator]
        self._function: Any = None
        self._values: list[float] = []
        self._errors: list[float] = []
        self._chi2 = 0.0
        self._ndf = 0

    def _efficiencies(self) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """The ratio and its binomial error, bin by bin, empty denominators dropped."""
        ratios, errors = [], []
        for num, den in zip(self._num, self._den, strict=False):
            if den <= 0:
                continue
            ratio = num / den
            ratios.append(ratio)
            errors.append(np.sqrt(max(ratio * (1 - ratio), 1e-12) / den))
        return np.asarray(ratios), np.asarray(errors)

    def Fit(self, function: Any = None, option: str = "") -> int:
        """``Fit(fcn, option)``: least squares of the ratio against ``fcn``.

        The result is stored, as ROOT stores it: ``GetEfficiency``,
        ``GetEfficiencyError``, ``GetChi2`` and ``GetNDF`` read it back.
        """
        if function is not None:
            self._function = function
        from ...fit import minuit

        ratios, errors = self._efficiencies()
        if self._function is None or not len(ratios):
            self._ndf = max(len(ratios) - 0, 0)
            return 0
        count = self._function.GetNpar() if hasattr(self._function, "GetNpar") else 2

        def objective(parameters: Any) -> float:
            predicted = np.asarray(
                [float(self._function.Eval(x)) for x in np.linspace(0.0, 1.0, len(ratios))]
            )
            return float(np.sum(((ratios - predicted) / errors) ** 2))

        found = minuit.minimize(objective, [1.0 / count] * count, errordef=1.0)
        self._values = [float(value) for value in found.parameters]
        self._errors = [float(error) for error in found.errors]
        self._chi2 = float(found.fcn) if found.fcn is not None else 0.0
        self._ndf = max(len(ratios) - count, 0)
        return 0

    def GetEfficiency(self, index: int) -> float:
        """``GetEfficiency(i)``: a fitted parameter, in ROOT's spelling."""
        return self._values[index]

    def GetEfficiencyError(self, index: int) -> float:
        """``GetEfficiencyError(i)``: its error."""
        return self._errors[index]

    def GetChi2(self) -> float:
        """``GetChi2()``: the chi-square of the fit."""
        return self._chi2

    def GetNDF(self) -> int:
        """``GetNDF()``: its degrees of freedom."""
        return self._ndf


class TMultiDimFit:
    """``TMultiDimFit``: a polynomial in several variables, fitted by least squares.

    ``SetMaxPowers`` bounds each variable's power, ``AddRow`` records a point and
    ``FindMultiDimFit`` solves the normal equations for the coefficients of the
    basis - every product of powers up to the maximum of each variable.
    """

    def __init__(self, dimensions: int = 1, max_powers: Any = None) -> None:
        self._dims = int(dimensions)
        self._powers: list[int] = [int(one) for one in (max_powers or [1] * self._dims)]
        self._rows: list[list[float]] = []
        self._values: list[float] = []
        self._coefficients: np.ndarray[Any, Any] = np.zeros(0)

    def SetMaxPowers(self, powers: Any) -> None:
        """``SetMaxPowers(p)``: the highest power of each variable."""
        self._powers = [int(power) for power in powers]
        self._dims = len(self._powers)

    def SetPower(self, variable: int, power: float) -> None:
        """``SetPower(v, p)``: one variable's highest power."""
        self._powers[int(variable)] = int(power)

    def GetMaxPower(self, variable: int) -> int:
        """``GetMaxPower(v)``: that power, read back."""
        return self._powers[int(variable)]

    def GetDimension(self) -> int:
        """``GetDimension()``: how many variables a row has."""
        return self._dims

    def AddRow(self, data: Any, value: float) -> None:
        """``AddRow(row, f)``: one point of the table to fit."""
        self._rows.append([float(item) for item in data])
        self._values.append(float(value))

    def GetNrows(self) -> int:
        """``GetNrows()``: how many points have been added."""
        return len(self._rows)

    def _terms(self) -> list[tuple[int, ...]]:
        """Every product of powers inside the bounds, in a fixed order."""
        made: list[tuple[int, ...]] = []
        for index in range(len(self._rows[0]) if self._rows else self._dims):
            made = made or [()]
            made = [(*term, power) for term in made for power in range(self._powers[index] + 1)]
        return made

    def _design(self) -> np.ndarray[Any, Any]:
        """The basis evaluated at every row: one column per term."""
        terms = self._terms()
        return np.asarray([[self._term(row, term) for term in terms] for row in self._rows])

    def _term(self, row: Any, term: tuple[int, ...]) -> float:
        """One row's value of one term: the product of its entries' powers."""
        made = 1.0
        for index, power in enumerate(term):
            made *= float(row[index]) ** power
        return made

    def FindMultiDimFit(self) -> int:
        """``FindMultiDimFit()``: solve the normal equations, 0 on success."""
        if not self._rows:
            return 1
        design = self._design()
        values = np.asarray(self._values)
        self._coefficients = np.linalg.lstsq(design, values, rcond=None)[0]
        return 0

    def GetCoefficients(self) -> np.ndarray[Any, Any]:
        """``GetCoefficients()``: the fitted coefficients, in the basis order."""
        return self._coefficients

    def GetParameter(self, index: int) -> float:
        """``GetParameter(i)``: one coefficient."""
        return float(self._coefficients[index])

    def Eval(self, data: Any) -> float:
        """``Eval(row)``: the fitted polynomial at one point."""
        terms = self._terms()
        row = [float(item) for item in data]
        return float(
            sum(
                coefficient * np.prod([row[index] ** power for index, power in enumerate(term)])
                for coefficient, term in zip(self._coefficients, terms, strict=False)
            )
        )


class TFractionFitFCN:
    """``TFractionFitFCN``: the function ``TFractionFitter`` minimises.

    It is a callable of the fractions, so ROOT's ``SetFCN`` can take it, and it
    keeps the data and the simulated samples it was built with.
    """

    def __init__(self, data: Any = None, simulation: Any = None) -> None:
        self._data = data
        self._simulation = simulation
        self._parameters = np.zeros(0)
        self._calls = 0

    def SetData(self, data: Any) -> None:
        """``SetData(distribution)``: the observed distribution."""
        self._data = data

    def SetMC(self, simulation: Any) -> None:
        """``SetMC(simulation)``: the simulated samples being fitted."""
        self._simulation = simulation

    def SetParameters(self, parameters: Any) -> None:
        """``SetParameters(p)``: the fractions to evaluate at."""
        self._parameters = np.asarray(parameters, dtype=np.float64)

    def GetParameters(self) -> np.ndarray[Any, Any]:
        """``GetParameters()``: the fractions last set."""
        return self._parameters

    def GetNUsed(self) -> int:
        """``GetNUsed()``: the bins the fit uses - every bin of the data, none dropped."""
        return 0 if self._data is None else len(self._data)

    def __call__(self, parameters: Any) -> float:
        """The chi-square at ``parameters``: data against the weighted sum of the samples."""
        self._parameters = np.asarray(parameters, dtype=np.float64)
        self._calls += 1
        data = np.asarray(self._data if self._data is not None else [], dtype=np.float64)
        if not len(data):
            return 0.0
        total = np.zeros(len(data))
        for index, fraction in enumerate(self._parameters):
            sample = getattr(self._simulation, "__getitem__", None)
            if sample is not None:
                total += float(fraction) * np.asarray(sample(index), dtype=np.float64)
        error = np.sqrt(np.maximum(data, 1.0))
        return float(np.sum(((data - total) / error) ** 2))


class _Recorded:
    """The part both widgets share: what was asked of them, kept, and nothing drawn."""

    def __init__(self, name: str) -> None:
        self._name = name
        self.visible = False
        self.calls: list[str] = []

    def Show(self) -> None:
        """``Show()``: the panel is marked up; a batch session draws nothing."""
        self.visible = True
        self.calls.append("Show")

    def Hide(self) -> None:
        """``Hide()``: and marked down again."""
        self.visible = False
        self.calls.append("Hide")

    def IsVisible(self) -> bool:
        """``IsVisible()``: whether it was last shown."""
        return self.visible


class TFitEditor(_Recorded):
    """``TFitEditor``: ROOT's fit editor, recorded - it opens, it closes, it fits."""

    def __init__(self) -> None:
        super().__init__("Fit Editor")
        self._model: Any = None
        self._function: Any = None
        self._result: Any = None

    def ShowEditor(self) -> None:
        """``ShowEditor()``: open it."""
        self.Show()

    def HideEditor(self) -> None:
        """``HideEditor()``: close it."""
        self.Hide()

    def SetModel(self, model: Any = None, function: Any = None) -> None:
        """``SetModel(model, function)``: what is being fitted."""
        self._model, self._function = model, function

    def SetFitFunction(self, function: Any) -> None:
        """``SetFitFunction(f)``: the function it fits with."""
        self._function = function

    def GetFitFunction(self) -> Any:
        """``GetFitFunction()``: it, read back."""
        return self._function

    def PerformFit(self) -> Any:
        """``PerformFit()``: fit the model with the function, as the editor's button does."""
        from ...fit.hfit import fit_object

        self.calls.append("PerformFit")
        if self._model is None or self._function is None:
            self._result = None
            return None
        self._result = fit_object(self._model, self._function, "Q")
        return self._result

    def GetFitResult(self) -> Any:
        """``GetFitResult()``: what the last ``PerformFit`` found."""
        return self._result


class TFitPanel(_Recorded):
    """``TFitPanel``: ROOT's fit panel, recorded - it is opened and asked for its state."""

    def __init__(self) -> None:
        super().__init__("Fit Panel")
        self._options = ""

    def SetOptions(self, options: str) -> None:
        """``SetOptions(o)``: the fit options the panel's widgets would set."""
        self._options = str(options)

    def GetOptions(self) -> str:
        """``GetOptions()``: them."""
        return self._options
