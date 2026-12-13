"""``TMultiDimFit``: a quantity as a polynomial in several variables, as ROOT's class finds it.

Rows go in with ``AddRow``; ``FindParameterization`` chooses the terms and their coefficients,
and ``Fit("M")`` lets Minuit better them on the rows ``AddTestRow`` kept apart. The arithmetic
is :class:`pyfit.multidim.MultiDim`, which tries the candidates in ROOT's order and rounds as
ROOT does: which terms are kept hangs on comparisons that come out by a hair.

Powers are handed over and back plus one, as ROOT keeps them: a one is a variable left out.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pyfit.multidim import MultiDim, correlation

from ...cppstd.streams import cout
from .collections import TList
from .messages import message
from .multidimcode import write_code
from .multidimprint import report, table_heading, table_line
from .objects import TNamed

__all__ = ["TMultiDimFit"]

#: Room for how many rows the class begins with, for each variable.
_ROOM = 100
#: Fewer test rows than this for each coefficient are called very few.
_FEW = 50


class TMultiDimFit(TNamed):
    """``TMultiDimFit(n, type, "KV")``: ``K`` finds the correlations, ``V`` tells what it does."""

    kMonomials, kChebyshev, kLegendre = range(3)
    _latest: TMultiDimFit | None = None

    def __init__(self, dimension: int = 0, type: Any = 0, option: Any = "") -> None:
        if dimension:
            super().__init__("multidimfit", "Multi-dimensional fit object")
        else:
            super().__init__()
        self._fit = MultiDim(int(dimension), kind=int(type))
        self._correlated = "k" in str(option).lower()
        self._verbose = "v" in str(option).lower()
        self._correlation: Any = None
        self._histograms: TList | None = None
        self._booked: set[str] = set()
        self._bins = [100, 100]
        self._tested = (0.0, 0.0, 0.0)
        self._fitter: Any = None
        TMultiDimFit._latest = self

    @staticmethod
    def Instance() -> TMultiDimFit | None:
        """``Instance``: the one made last."""
        return TMultiDimFit._latest

    def IsFolder(self) -> bool:
        return True

    def Draw(self, option: Any = "d") -> None:
        """``Draw``: nothing, as ROOT's does."""

    # -- what is fitted, and how ------------------------------------------------------------

    def AddRow(self, x: Any, D: float, E: float = 0) -> None:
        """``AddRow``: a point to learn from, the quantity there, and its error squared."""
        self._fit.add(list(x)[: self._fit.dimensions], float(D), float(E))

    def AddTestRow(self, x: Any, D: float, E: float = 0) -> None:
        """``AddTestRow``: a point to test on, which ought to be among those learnt from."""
        fit = self._fit
        row = [float(value) for value in list(x)[: fit.dimensions]]
        fit.tests.add(row, float(D), float(E))
        for at, (value, low, high) in enumerate(zip(row, fit.low, fit.high, strict=True)):
            said = "variable %d (row: %d) too %s: %f %s %f"
            if value > high:
                message("Warning", "TMultiDimFit::AddTestRow", said, at, len(fit.tests), "large",
                        value, ">", float(high))  # fmt: skip
            if value < low:
                message("Warning", "TMultiDimFit::AddTestRow", said, at, len(fit.tests), "small",
                        value, "<", float(low))  # fmt: skip

    def Clear(self, option: Any = "") -> None:
        """``Clear``: no points, no powers, no limits and nothing found."""
        self._fit = MultiDim(0)
        self._fit.limits.min_angle = self._fit.limits.relative_error = 0.0
        self._fit.power_limit = 0.0
        self._correlated, self._correlation = False, None
        self._tested = (0.0, 0.0, 0.0)
        if self._histograms is not None:
            self._histograms.Clear(option)
        self._booked.clear()

    def SetMaxPowers(self, powers: Any) -> None:
        """``SetMaxPowers``: the highest power of each variable."""
        self._fit.most = [int(powers[at]) + 1 for at in range(self._fit.dimensions)]

    def SetPowers(self, powers: Any, terms: int) -> None:
        """``SetPowers``: these terms and no others, each its powers one after the other."""
        fit, size = self._fit, self._fit.dimensions
        rows = [[int(powers[i * size + j]) + 1 for j in range(size)] for i in range(int(terms))]
        fit.own = np.array(rows, dtype=np.int64)
        fit.count = fit.limits.terms = fit.limits.study = int(terms)

    def SetMaxAngle(self, angle: float = 0) -> None:
        """``SetMaxAngle``: how far from the quantity a function may point, in degrees."""
        if angle >= 90 or angle < 0:
            message("Warning", "TMultiDimFit::SetMaxAngle", "angle must be in [0,90)")
            return
        self._fit.limits.max_angle = float(angle)

    def SetMinAngle(self, angle: float = 1) -> None:
        """``SetMinAngle``: how far from those kept a function must point, in degrees."""
        if angle > 90 or angle <= 0:
            message("Warning", "TMultiDimFit::SetMinAngle", "angle must be in [0,90)")
            return
        self._fit.limits.min_angle = float(angle)

    def SetMaxFunctions(self, n: int) -> None:
        self._fit.count = int(n)

    def SetMaxStudy(self, n: int) -> None:
        self._fit.limits.study = int(n)

    def SetMaxTerms(self, terms: int) -> None:
        self._fit.limits.terms = int(terms)

    def SetMinRelativeError(self, error: float) -> None:
        self._fit.limits.relative_error = float(error)

    def SetPowerLimit(self, limit: float = 1e-3) -> None:
        self._fit.power_limit = float(limit)

    def SetBinVarX(self, nbbinvarx: int) -> None:
        self._bins[0] = int(nbbinvarx)

    def SetBinVarY(self, nbbinvary: int) -> None:
        self._bins[1] = int(nbbinvary)

    def Select(self, iv: Any) -> bool:
        """``Select``: whether the function of these powers may be tried, for a class derived
        from this one to say."""
        return True

    # -- the parameterisation ---------------------------------------------------------------

    def FindParameterization(self, option: Any = "") -> None:
        """``FindParameterization``: the terms chosen, their coefficients, and the errors."""
        fit = self._fit
        if self._verbose and fit.limits.study > 0:
            cout << table_heading()
        fit.find(self.Select, self._told if self._verbose else lambda kept: None)
        if self._correlated:
            self._correlation = correlation(fit.x, fit.means, fit.quantity)
        if self._histograms is not None:
            from .multidimhists import fill

            fill(self._histograms, self._booked, fit)

    def _told(self, kept: Any) -> None:
        cout << table_line(self._fit, kept)

    def Fit(self, option: Any = "") -> None:
        """``Fit("M")``: the coefficients that Minuit likes best for the test rows."""
        fit, wanted = self._fit, "m" in str(option).lower()
        away, *self._tested = fit.tested()  # type: ignore[assignment]
        if self._histograms is not None and "r4" in self._booked:
            self._histograms.FindObject("res_test").FillN(len(away), away, np.ones(len(away)))
        if not wanted:
            self.MakeChi2()
        if self.GetNCoefficients() * _FEW > len(fit.tests):
            message("Warning", "TMultiDimFit::Fit", "test sample is very small")
        if not wanted:
            message("Error", "TMultiDimFit::Fit", "invalid option")
            return
        self._bettered()

    def _bettered(self) -> None:
        """The fitter run from the coefficients found, and what it found put in their place."""
        from .fitters import TVirtualFitter

        fit, chi_square = self._fit, self._fit.test()

        def function(npar: Any, divs: Any, chi2: Any, coeffs: Any, flag: Any) -> None:
            fit.chi2 = chi_square(coeffs)
            chi2.value = fit.chi2

        self._fitter = fitter = TVirtualFitter.Fitter(None, self.GetNCoefficients())
        fitter.SetFCN(function)
        fitter.ExecuteCommand("SET PRINT", [-1.0], 1)
        for at, (value, error) in enumerate(zip(fit.coefficients, fit.errors, strict=True)):
            fitter.SetParameter(at, f"coeff{at:02d}", float(value), float(error), 0, 0)
        fitter.ExecuteCommand("MIGRAD", [-1.0], 1)
        each = range(self.GetNCoefficients())
        fit.coefficients = np.array([fitter.GetParameter(at) for at in each])
        fit.errors = np.array([fitter.GetParError(at) for at in each])

    def MakeChi2(self, coeff: Any = None) -> float:
        """``MakeChi2``: chi-square over the test rows, with these coefficients or its own."""
        fit = self._fit
        fit.chi2 = fit.test()(fit.coefficients if coeff is None else coeff)
        return fit.chi2

    def Eval(self, x: Any, coeff: Any = None) -> float:
        """``Eval``: the quantity at ``x``."""
        return self._fit(list(x)[: self._fit.dimensions], coeff)

    def EvalError(self, x: Any, coeff: Any = None) -> float:
        """``EvalError``: how well it is known there, the coefficients taken as independent."""
        return self._fit.error(list(x)[: self._fit.dimensions], coeff)

    # -- what ROOT writes and books ---------------------------------------------------------

    def MakeHistograms(self, option: Any = "A") -> None:
        """``MakeHistograms``: the histograms ``FindParameterization`` and ``Fit`` will fill."""
        from .multidimhists import book

        if not str(option):
            return
        if self._histograms is None:
            self._histograms = TList()
        self._booked |= book(self._histograms, str(option).lower(), self._fit, self._bins)

    def MakeCode(self, functionName: Any = "MDF", option: Any = "") -> None:
        """``MakeCode``: ``Eval`` as a C++ function, in a file of that name."""
        name = str(functionName)
        self._write(name if name.endswith((".C", ".cxx")) else f"{name}.C", "")

    def MakeMethod(self, className: Any = "MDF", option: Any = "") -> None:
        """``MakeMethod``: ``Eval`` as a method of a class, in ``<className>MDF.cxx``."""
        self._write(f"{className}MDF.cxx", str(className))

    def _write(self, name: str, owner: str) -> None:
        if not write_code(name, owner, self._fit):
            message("Error", "TMultiDimFit::MakeRealCode", "couldn't open output file '%s'", name)
        elif self._verbose:
            cout << f'Writing on file "{name}" ... done\n'

    def Print(self, option: Any = "ps") -> None:
        """``Print``: by letter, the parameters, the sample's statistics, the results, those of
        the fit, the coefficients, the correlations, and the formula (``m``)."""
        for part in report(self._fit, str(option).lower(), self._tested):
            if part == "fitter":
                if self._fitter is not None:
                    self._fitter.PrintResults(1, 1)
                    cout << "\n"
            elif part == "correlation":
                cout << "Correlation Matrix:\n-------------------"
                self.GetCorrelationMatrix().Print()
            else:
                cout << part

    # -- what was found ---------------------------------------------------------------------

    def GetChi2(self) -> float:
        return float(self._fit.chi2)

    def GetCoefficients(self) -> Any:
        return _vector(self._fit.coefficients)

    def GetCoefficientsRMS(self) -> Any:
        return _vector(self._fit.errors)

    def GetCorrelationMatrix(self) -> Any:
        from ..linalg.matrices import TMatrixD

        return TMatrixD() if self._correlation is None else TMatrixD(self._correlation)

    def GetError(self) -> float:
        return self._fit.error_squares

    def GetFunctionCodes(self) -> Any:
        """``GetFunctionCodes``: what became of each candidate, as ``Print`` explains."""
        found = self._fit.search
        return np.array([] if found is None else found.codes, dtype=np.int32)

    def GetFunctions(self) -> Any:
        """``GetFunctions``: each function kept, at every point learnt from."""
        from ..linalg.matrices import TMatrixD

        found = self._fit.search
        return TMatrixD() if found is None else TMatrixD(np.array(found.functions))

    def GetHistograms(self) -> TList | None:
        return self._histograms

    def GetMaxAngle(self) -> float:
        return self._fit.limits.max_angle

    def GetMaxFunctions(self) -> int:
        return self._fit.count

    def GetMaxPowers(self) -> Any:
        return np.array(self._fit.most, dtype=np.int32)

    def GetMaxQuantity(self) -> float:
        return self._shifted(self._fit.largest)

    def GetMinQuantity(self) -> float:
        return self._shifted(self._fit.smallest)

    def _shifted(self, quantity: float) -> float:
        """A quantity from the mean, as the class keeps them once it has found something."""
        return quantity - (self._fit.mean if self._fit.search is not None else 0.0)

    def GetMaxStudy(self) -> int:
        return self._fit.limits.study

    def GetMaxTerms(self) -> int:
        return self._fit.limits.terms

    def GetMaxVariables(self) -> Any:
        return _vector(self._fit.high)

    def GetMeanQuantity(self) -> float:
        return float(self._fit.mean)

    def GetMeanVariables(self) -> Any:
        return _vector(self._fit.means)

    def GetMinAngle(self) -> float:
        return self._fit.limits.min_angle

    def GetMinRelativeError(self) -> float:
        return self._fit.limits.relative_error

    def GetMinVariables(self) -> Any:
        return _vector(self._fit.low)

    def GetNVariables(self) -> int:
        return self._fit.dimensions

    def GetNCoefficients(self) -> int:
        return len(self._fit.coefficients)

    def GetPolyType(self) -> int:
        return self._fit.kind

    def GetPowerIndex(self) -> Any:
        """``GetPowerIndex``: which of the candidates was kept first, second, and so on."""
        found = self._fit.search
        return np.array([] if found is None else [one.index for one in found.kept], dtype=np.int32)

    def GetPowerLimit(self) -> float:
        return self._fit.power_limit

    def GetPowers(self) -> Any:
        """``GetPowers``: the powers, plus one, of every candidate, one after the other."""
        return np.array(self._fit.powers, dtype=np.int32).reshape(-1)

    def GetPrecision(self) -> float:
        return self._fit.precision

    def GetQuantity(self) -> Any:
        fit = self._fit
        return self._roomy(fit.points.quantity if fit.search is None else fit.quantity, 1)

    def GetSqError(self) -> Any:
        return self._roomy(self._fit.points.squares, 1)

    def GetVariables(self) -> Any:
        fit = self._fit
        return self._roomy(fit.points.x if fit.search is None else fit.x, _ROOM)

    def GetTestQuantity(self) -> Any:
        return self._roomy(self._fit.tests.quantity, 1)

    def GetTestSqError(self) -> Any:
        return self._roomy(self._fit.tests.squares, 1)

    def GetTestVariables(self) -> Any:
        return self._roomy(self._fit.tests.x, _ROOM)

    def _roomy(self, values: Any, room: int) -> Any:
        """The rows in a vector with room for more: it grows by half when it is full."""
        flat = np.ravel(values)
        size = self._fit.dimensions * room
        while size < len(flat):
            size += max(size // 2, 1)
        return _vector(np.concatenate([flat, np.zeros(size - len(flat))]))

    def GetResidualMax(self) -> float:
        return self._fit.furthest(1)[0]

    def GetResidualMin(self) -> float:
        return self._fit.furthest(-1)[0]

    def GetResidualMaxRow(self) -> int:
        return self._fit.furthest(1)[1]

    def GetResidualMinRow(self) -> int:
        return self._fit.furthest(-1)[1]

    def GetResidualSumSq(self) -> float:
        return self._fit.taken

    def GetRMS(self) -> float:
        return self._fit.spread

    def GetSampleSize(self) -> int:
        return len(self._fit.points)

    def GetSumSqAvgQuantity(self) -> float:
        return self._fit.total

    def GetSumSqQuantity(self) -> float:
        return self._fit.squares

    def GetTestError(self) -> float:
        return self._tested[0]

    def GetTestPrecision(self) -> float:
        return self._tested[1]

    def GetTestSampleSize(self) -> int:
        return len(self._fit.tests)


def _vector(values: Any) -> Any:
    from ..vectors import TVectorD

    return TVectorD(values)
