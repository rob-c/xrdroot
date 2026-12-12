"""``TVirtualFitter``: the last fit, as ROOT's old fitting interface reaches it, and its bands.

ROOT keeps the fitter of the most recent ``Fit`` behind
``TVirtualFitter::GetFitter()``, a :class:`TBackCompFitter` over its result; what
tutorials still ask of it is the choice of minimiser and ``GetConfidenceIntervals``,
the band a fitted function's parameter errors give it - :func:`confidence_intervals`,
which ``TFitResult`` offers too. Asked for a fitter before any fit,
``TVirtualFitter::Fitter`` makes a :class:`TFitter`, which is Minuit to be driven by
hand: a function, its parameters and commands.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...cppstd.cells import Cell
from ...errors import UnsupportedFeatureError
from ...fit.defaults import DEFAULTS, minimizer_type, set_minimizer
from ...function.distributions import normal_quantile, student_quantile
from .messages import message
from .objects import TNamed
from .tminuit import TMinuit, give

__all__ = ["TVirtualFitter", "TBackCompFitter", "TFitter"]

#: The result of the latest ``Fit``, and the fitter ``GetFitter`` hands back: that fit's, or
#: one ``Fitter`` made since for so many parameters.
LATEST: dict[str, Any] = {"result": None, "fitter": None, "room": 0}


#: ``flag`` of a call of a fit's function for its value alone, neither the first nor the last.
VALUE = 4


def user_objective(option: str, function: Any) -> tuple[Any, Any]:
    """What option ``U`` minimises: the function ``SetFCN`` gave the current fitter, and the
    same of the parameters alone. Neither without that option or that function, where ROOT fits
    as if it had not been asked.

    The function finds its model through the fitter, so that is put there first, as ROOT puts
    it; the number of parameters and the value are references, which are cells here.
    """
    fitter = TVirtualFitter.GetFitter()
    if "U" not in option.upper() or fitter is None:
        return None, None
    fitter.SetUserFunc(function)
    fcn = fitter.GetFCN()
    return fcn, None if fcn is None else _of_parameters(fcn)


def _of_parameters(fcn: Any) -> Any:
    """A function in Minuit's form, as one of the parameters that answers its value."""

    def objective(params: Any) -> float:
        npar, value = Cell(len(params), "int"), Cell(0.0, "double")
        back = fcn(npar, None, value, np.asarray(params, dtype=np.float64), VALUE)
        return float(value.value if back is None else back)

    return objective


def remember(result: Any, fitted: Any = None, function: Any = None, fcn: Any = None) -> None:
    """The fit just made, as the one ``TVirtualFitter`` and the bands after it speak of; it
    keeps the function option ``U`` minimised, for the next fit to use again."""
    fitter = TBackCompFitter(result)
    fitter.SetObjectFit(fitted)
    fitter.SetUserFunc(function)
    fitter.SetFCN(fcn)
    LATEST["result"] = result
    TVirtualFitter.SetFitter(fitter)


def correction(result: Any, cl: float, norm: bool = True) -> float:
    """The band's width per unit of error: Student's quantile scaled by the fit's chi2/ndf.

    Without a chi2 to scale by, as for a likelihood fit, it is the normal quantile.
    """
    if norm and result.chi2 > 0 and result.ndf > 0:
        scale = np.sqrt(result.chi2 / result.ndf)
        return float(student_quantile(0.5 + cl / 2, result.ndf) * scale)
    return float(normal_quantile(0.5 + cl / 2, 1.0))


def _gradients(function: Any, points: np.ndarray[Any, Any], params: np.ndarray[Any, Any]) -> Any:
    """The function's derivative in each parameter at each point, by a four-point difference."""
    columns = []
    for index, value in enumerate(params):
        step = 1e-3 * max(abs(value), 1.0)
        values = []
        for shift in (-2, -1, 1, 2):
            moved = params.copy()
            moved[index] = value + shift * step
            values.append(np.asarray(function.evaluate(points, moved), dtype=np.float64))
        columns.append((values[0] - 8 * values[1] + 8 * values[2] - values[3]) / (12 * step))
    return np.stack(columns, axis=-1)


def band(result: Any, points: Any, cl: float = 0.95, norm: bool = False) -> Any:
    """The fitted function's value at each point, and the half-width of its band there.

    ``TVirtualFitter`` asks for the band unscaled by chi2/ndf, as ROOT's does.
    """
    function = result.function
    points = np.asarray(points, dtype=np.float64)
    params = np.asarray(result.parameters, dtype=np.float64)
    grad = _gradients(function, points, params)
    spread = np.einsum("ni,ij,nj->n", grad, result.covariance, grad)
    values = np.asarray(function.evaluate(points, params), dtype=np.float64)
    return values, np.sqrt(np.maximum(spread, 0.0)) * correction(result, cl, norm)


def confidence_intervals(result: Any, obj: Any, cl: float = 0.95) -> None:
    """``GetConfidenceIntervals(obj, cl)``: fill a ``TGraphErrors`` or a histogram with the band.

    A graph's points keep their ``x`` and take the function's value and the
    band's half-width as ``y`` and its error; a histogram's bins, at their centres, do too.
    """
    if hasattr(obj, "SetBinContent"):
        _into_histogram(result, obj, cl)
    elif obj.ClassName() == "TGraphErrors":
        xs = np.asarray(obj.GetX(), dtype=np.float64)[: obj.GetN()]
        values, halves = band(result, xs, cl)
        for i, (x, y, half) in enumerate(zip(xs, values, halves, strict=False)):
            obj.SetPoint(i, x, y)
            obj.SetPointError(i, 0.0, half)
    elif obj.ClassName() == "TGraph2DErrors":
        _into_graph2d(result, obj, cl)
    else:
        message("Error", "GetConfidenceIntervals", "This object type is not supported")


def _into_graph2d(result: Any, graph: Any, cl: float) -> None:
    """Each point keeps its ``x`` and ``y``, and takes the function's value and the band's
    half-width as its ``z`` and its z error."""
    count = graph.GetN()
    xs, ys = (np.asarray(v, dtype=np.float64)[:count] for v in (graph.GetX(), graph.GetY()))
    values, halves = band(result, np.column_stack([xs, ys]), cl)
    for i in range(count):
        graph.SetPoint(i, xs[i], ys[i], values[i])
        graph.SetPointError(i, 0.0, 0.0, halves[i])


def _into_histogram(result: Any, h: Any, cl: float) -> None:
    """Each bin, at its centre, the function's value and the band's half-width as its error."""
    axes = [h.GetXaxis(), h.GetYaxis(), h.GetZaxis()][: result.function.dimensions]
    bins = [np.arange(1, axis.GetNbins() + 1) for axis in axes]
    cells = [grid.ravel() for grid in np.meshgrid(*bins, indexing="ij")]
    centres = [
        np.array([axis.GetBinCenter(int(b)) for b in column])
        for axis, column in zip(axes, cells, strict=False)
    ]
    values, halves = band(result, centres[0] if len(axes) == 1 else np.column_stack(centres), cl)
    for at, (value, half) in enumerate(zip(values, halves, strict=False)):
        bin = h.GetBin(*(int(column[at]) for column in cells))
        h.SetBinContent(bin, value)
        h.SetBinError(bin, half)


class TVirtualFitter(TNamed):
    """``TVirtualFitter``: the fitter behind the latest ``Fit``, and the minimiser to use."""

    CLASS_TITLE = "Abstract interface for fitting"
    #: The fitter ``Fitter`` makes; none named is ``"Minuit"``'s.
    _default = ""

    def __init__(self, name: str = "", title: str = "") -> None:
        super().__init__(name, title)
        self._fitted: Any = None
        self._function: Any = None
        self._fcn: Any = None

    @staticmethod
    def GetFitter() -> Any:
        """``GetFitter``: the current fitter - ``None`` before any fit and any ``Fitter``."""
        return LATEST["fitter"]

    @staticmethod
    def SetFitter(fitter: Any, maxpar: int = 25) -> None:
        """``SetFitter``: the current fitter, whoever made it."""
        LATEST["fitter"], LATEST["room"] = fitter, int(maxpar)

    @staticmethod
    def Fitter(obj: Any = None, maxpar: int = 25) -> Any:
        """``TVirtualFitter::Fitter(obj, maxpar)``: the current fitter, or a new ``TFitter``
        where there is none or it was made for fewer parameters; ``None`` where the default
        fitter is one that is made by fits alone."""
        fitter = LATEST["fitter"]
        if fitter is None or maxpar > LATEST["room"]:
            kind = TVirtualFitter._default or "Minuit"
            fitter = TFitter(maxpar) if kind == "Minuit" else None
            TVirtualFitter.SetFitter(fitter, maxpar if fitter else LATEST["room"])
        if fitter is not None:
            fitter.SetObjectFit(obj)
        return fitter

    @staticmethod
    def SetDefaultFitter(name: Any = "") -> None:
        """``SetDefaultFitter``: the minimiser of fits from now on; another than the last
        named drops the current fitter."""
        set_minimizer(str(name), "")
        if TVirtualFitter._default != str(name):
            TVirtualFitter._default, LATEST["fitter"] = str(name), None

    @staticmethod
    def GetDefaultFitter() -> str:
        return minimizer_type()

    @staticmethod
    def SetMaxIterations(niter: int = 5000) -> None:
        """``SetMaxIterations``: how many calls of its function a fit may make."""
        DEFAULTS["MaxFunctionCalls"] = int(niter)

    @staticmethod
    def GetMaxIterations() -> int:
        return int(DEFAULTS["MaxFunctionCalls"])

    @staticmethod
    def SetPrecision(prec: float = 1e-6) -> None:
        """``SetPrecision``: how near its minimum a fit stops, as a tolerance."""
        DEFAULTS["Tolerance"] = float(prec)

    @staticmethod
    def GetPrecision() -> float:
        return float(DEFAULTS["Tolerance"])

    def SetObjectFit(self, obj: Any) -> None:
        self._fitted = obj

    def GetObjectFit(self) -> Any:
        """``GetObjectFit``: the histogram or graph fitted."""
        return self._fitted

    def SetUserFunc(self, f: Any) -> None:
        self._function = f

    def GetUserFunc(self) -> Any:
        """``GetUserFunc``: the function fitted."""
        return self._function

    def SetFCN(self, fcn: Any) -> None:
        self._fcn = fcn

    def GetFCN(self) -> Any:
        return self._fcn


class TFitter(TVirtualFitter):
    """``TFitter``: Minuit to be driven by hand, as the fitter ROOT's oldest macros ask for."""

    CLASS_TITLE = "The ROOT standard fitter based on TMinuit"

    def __init__(self, maxpar: int = 25) -> None:
        super().__init__("MinuitFitter")
        self._minuit = TMinuit(maxpar)

    def GetMinuit(self) -> Any:
        """``GetMinuit``: the ``TMinuit`` this drives."""
        return self._minuit

    def Clear(self, option: Any = "") -> None:
        """``Clear``: every parameter forgotten."""
        self._minuit.mncler()

    def SetFCN(self, fcn: Any) -> None:
        """``SetFCN``: the function minimised, ``fcn(npar, gin, f, par, iflag)``."""
        super().SetFCN(fcn)
        self._minuit.SetFCN(fcn)

    def ExecuteCommand(self, command: Any, args: Any = None, nargs: int = 0) -> int:
        """``ExecuteCommand``: one of Minuit's commands with its numbers, and its error flag."""
        answer = np.zeros(1)
        self._minuit.mnexcm(command, args, nargs, answer)
        return int(answer[0])

    def SetParameter(self, ipar: int, parname: Any, value: float, verr: float, vlow: float,
                     vhigh: float) -> int:  # fmt: skip
        """``SetParameter``: a parameter's name, value, step and limits."""
        return self._minuit.DefineParameter(ipar, parname, value, verr, vlow, vhigh)

    def FixParameter(self, ipar: int) -> None:
        self._minuit.FixParameter(ipar)

    def ReleaseParameter(self, ipar: int) -> None:
        self._minuit.Release(ipar)

    def IsFixed(self, ipar: int) -> bool:
        return bool(self._out(ipar)[-1] == 0)

    def _out(self, ipar: int) -> list[Any]:
        """A parameter's value, error, limits and number among the free ones."""
        into = np.zeros((4, 1))
        inside = self._minuit.mnpout(ipar, None, *into)
        return [*into[:, 0], inside]

    def GetParameter(self, ipar: int, parname: Any = None, *into: Any) -> float:
        """``GetParameter(i)``: a parameter's value; with a name and four references, all that
        is known of it put there, and its number among the free ones."""
        if into:
            return self._minuit.mnpout(ipar, parname, *into)
        return float(self._out(ipar)[0])

    def GetParError(self, ipar: int) -> float:
        return float(self._out(ipar)[1])

    def GetParName(self, ipar: int) -> str:
        """``GetParName``: a parameter's name, and Minuit's word for the first with none."""
        names = [*self._minuit._program.names, ")UNDEFINED"]
        return names[ipar] if 0 <= ipar < len(names) else ""

    def GetNumberTotalParameters(self) -> int:
        return self._minuit.GetNumPars()

    def GetNumberFreeParameters(self) -> int:
        return self._minuit.GetNumFreePars()

    def GetErrors(self, ipar: int, eplus: Any, eminus: Any, eparab: Any, globcc: Any) -> int:
        """``GetErrors``: a parameter's MINOS errors, its parabolic one and its correlation."""
        self._minuit.mnerrs(ipar, eplus, eminus, eparab, globcc)
        return 0

    def GetStats(self, amin: Any, edm: Any, errdef: Any, nvpar: Any, nparx: Any) -> int:
        """``GetStats``: the minimum, how near it is, the error definition and the parameters;
        the answer is how good the error matrix is, 0 to 3."""
        status = np.zeros(1, dtype=np.int32)
        self._minuit.mnstat(amin, edm, errdef, nvpar, nparx, status)
        return int(status[0])

    def GetCovarianceMatrix(self) -> np.ndarray[Any, Any]:
        """``GetCovarianceMatrix``: the free parameters' error matrix, row after row."""
        size = self._minuit.GetNumPars()
        found = np.zeros(size * size)
        self._minuit.mnemat(found, size)
        return found

    def GetCovarianceMatrixElement(self, i: int, j: int) -> float:
        size = self._minuit.GetNumPars()
        if not (0 <= i < size and 0 <= j < size):
            message("Error", "TFitter::GetCovarianceMatrixElement",
                    "Illegal arguments i=%d, j=%d", i, j)  # fmt: skip
            return 0.0
        return float(self.GetCovarianceMatrix()[i * size + j])

    def PrintResults(self, level: int, amin: float) -> None:
        """``PrintResults``: Minuit's own table of the minimum."""
        self._minuit.mnprin(level, amin)


class TBackCompFitter(TVirtualFitter):
    """``TBackCompFitter``: what ``GetFitter`` hands back, over the latest fit's result."""

    def __init__(self, result: Any) -> None:
        super().__init__("LastFitter")
        self._result = result

    def GetConfidenceIntervals(self, obj: Any, cl: float = 0.95) -> None:
        confidence_intervals(self._result, obj, cl)

    def GetNumberTotalParameters(self) -> int:
        return len(self._result.parameters)

    def GetNumberFreeParameters(self) -> int:
        return sum(not fixed for fixed in self._result.fixed)

    def IsFixed(self, i: int) -> bool:
        return bool(self._result.fixed[int(i)])

    def GetParameter(self, i: int) -> float:
        return float(self._result.parameters[int(i)])

    def GetParError(self, i: int) -> float:
        return float(self._result.errors[int(i)])

    def GetParName(self, i: int) -> str:
        return str(self._result.parameter_names[int(i)])

    def GetCovarianceMatrixElement(self, i: int, j: int) -> float:
        return float(self._result.covariance[int(i), int(j)])

    def GetStats(self, amin: Any, edm: Any, errdef: Any, nvpar: Any, nparx: Any) -> int:
        """``GetStats``: the minimum, how near it is, the error definition and the parameters."""
        found = (self._result.fcn, self._result.edm, float(DEFAULTS["ErrorDef"]),
                 self.GetNumberFreeParameters(), self.GetNumberTotalParameters())  # fmt: skip
        for target, value in zip((amin, edm, errdef, nvpar, nparx), found, strict=True):
            give(target, value)
        return 0

    def ExecuteCommand(self, command: Any, args: Any = None, nargs: int = 0) -> int:
        """``ExecuteCommand``: refused, the fit being over and its function gone."""
        raise UnsupportedFeatureError(
            f"The command {str(command)!r} cannot be given to the fitter of a fit that has been "
            "made: set TVirtualFitter::SetDefaultFitter(\"Minuit\") and give it to gMinuit."
        )
