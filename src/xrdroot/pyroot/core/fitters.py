"""``TVirtualFitter``: the last fit, as ROOT's old fitting interface reaches it, and its bands.

ROOT keeps the fitter of the most recent ``Fit`` behind
``TVirtualFitter::GetFitter()``; what tutorials still ask of it is the choice
of minimiser, which xrdroot's fits always make as Minuit, and
``GetConfidenceIntervals``, the band a fitted function's parameter errors
give it - :func:`confidence_intervals`, which ``TFitResult`` offers too.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...cppstd.cells import Cell
from ...function.distributions import normal_quantile, student_quantile
from .messages import message
from .objects import TNamed

__all__ = ["TVirtualFitter", "TBackCompFitter"]

#: The result of the latest ``Fit``, and the fitter ``GetFitter`` hands back over it.
LATEST: dict[str, Any] = {"result": None, "fitter": None}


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
    _default = "Minuit"
    _active: Any = None
    _result: Any = None
    _object: Any = None
    _function: Any = None
    _fcn: Any = None

    @staticmethod
    def GetFitter() -> Any:
        """``GetFitter``: the latest fit's fitter, or before any fit the one ``Fitter`` made -
        ``None`` before either."""
        latest = LATEST["result"]
        if latest is None:
            return TVirtualFitter._active
        held = LATEST["fitter"]
        if held is None or held._result is not latest:
            held = LATEST["fitter"] = TBackCompFitter(latest)
        return held

    @staticmethod
    def Fitter(obj: Any = None, maxpar: int = 25) -> Any:
        """``TVirtualFitter::Fitter(obj, maxpar)``: active fitter or a fresh Minuit fitter.

        Given what is to be fitted, it is the fitter whose ``SetFCN`` says what ``Fit`` with
        option ``U`` is to minimise.
        """
        found = None if obj is None else TVirtualFitter.GetFitter()
        if found is None:
            found = TVirtualFitter._active = _VirtualMinuitFitter(int(maxpar))
        found.SetObjectFit(obj)
        return found

    # -- what a function to minimise asks of the fitter ------------------------------------

    def SetFCN(self, fcn: Any) -> None:
        """``SetFCN(fcn)``: what option ``U`` minimises, ``fcn(npar, gin, f, par, flag)``."""
        self._fcn = fcn

    def GetFCN(self) -> Any:
        return self._fcn

    def SetObjectFit(self, obj: Any) -> None:
        """``SetObjectFit``: the histogram or graph the function finds its points in."""
        self._object = obj

    def GetObjectFit(self) -> Any:
        return self._object

    def SetUserFunc(self, function: Any) -> None:
        """``SetUserFunc``: the ``TF1`` being fitted, which ``Fit`` gives it."""
        self._function = function

    def GetUserFunc(self) -> Any:
        return self._function

    @staticmethod
    def SetDefaultFitter(name: Any = "") -> None:
        """``SetDefaultFitter``: noted; every xrdroot fit minimises with Minuit's Migrad."""
        TVirtualFitter._default = str(name) or "Minuit"

    @staticmethod
    def GetDefaultFitter() -> str:
        return TVirtualFitter._default


class _VirtualMinuitFitter(TVirtualFitter):
    """Standalone ``TVirtualFitter`` backed by :class:`TMinuit` for custom-FCN fits."""

    def __init__(self, maxpar: int = 25) -> None:
        super().__init__("Minuit", "Minuit")
        from ..mathsfit import TMinuit

        self._minuit = TMinuit(int(maxpar))

    def SetParameter(
        self, ipar: int, parname: Any, value: float, verr: float, vlow: float, vhigh: float
    ) -> int:
        self._minuit.DefineParameter(
            int(ipar), str(parname), float(value), float(verr), float(vlow), float(vhigh)
        )
        return 0

    def SetFCN(self, fcn: Any) -> None:
        super().SetFCN(fcn)
        self._minuit.SetFCN(fcn)

    def ExecuteCommand(self, command: Any, args: Any = None, nargs: int = 0) -> int:
        self._minuit.mnexcm(str(command), args, int(nargs))
        return int(self._minuit._status)

    def GetNumberTotalParameters(self) -> int:
        return int(self._minuit._npars)

    def GetParameter(self, i: int) -> float:
        return float(self._minuit.GetParameterValue(int(i)))

    def GetParError(self, i: int) -> float:
        cov = self._minuit._covariance()
        if cov is None or int(i) >= cov.shape[0]:
            return float(self._minuit._step[int(i)])
        return float(np.sqrt(max(float(cov[int(i), int(i)]), 0.0)))

    def GetCovarianceMatrixElement(self, i: int, j: int) -> float:
        cov = self._minuit._covariance()
        return 0.0 if cov is None else float(cov[int(i), int(j)])


#: ``flag`` of a call of the function for its value alone, neither the first nor the last.
VALUE = 4


def user_objective(option: str, obj: Any, function: Any) -> Any:
    """What option ``U`` minimises, of the parameters alone - ``None`` without that option or
    without a ``SetFCN``, where ROOT fits as if it had not been asked.

    The function finds its points and its model through the fitter, so they are put there
    first; the number of parameters and the value are references, which are cells here.
    """
    fitter = TVirtualFitter.GetFitter()
    if "U" not in option.upper() or fitter is None or fitter.GetFCN() is None:
        return None
    fcn = fitter.GetFCN()
    fitter.SetObjectFit(obj)
    fitter.SetUserFunc(function)

    def objective(params: Any) -> float:
        npar, value = Cell(len(params), "int"), Cell(0.0, "double")
        fcn(npar, None, value, np.asarray(params, dtype=np.float64), VALUE)
        return float(value.value)

    return objective


def fitted(result: Any, obj: Any, function: Any, by_user: bool) -> None:
    """Note the fit just made: ``GetFitter`` is its fitter from here on, which keeps the
    function to minimise where option ``U`` used one, for the next fit to use again."""
    fcn = TVirtualFitter.GetFitter().GetFCN() if by_user else None
    LATEST["result"] = result
    found = TVirtualFitter.GetFitter()
    found.SetObjectFit(obj)
    found.SetUserFunc(function)
    found.SetFCN(fcn)


class TBackCompFitter(TVirtualFitter):
    """``TBackCompFitter``: what ``GetFitter`` hands back, over the latest fit's result."""

    def __init__(self, result: Any) -> None:
        super().__init__("BCFitter", "BackCompFitter")
        self._result = result

    def GetConfidenceIntervals(self, obj: Any, cl: float = 0.95) -> None:
        confidence_intervals(self._result, obj, cl)

    def GetNumberTotalParameters(self) -> int:
        return len(self._result.parameters)

    def GetParameter(self, i: int) -> float:
        return float(self._result.parameters[int(i)])

    def GetParError(self, i: int) -> float:
        return float(self._result.errors[int(i)])

    def GetCovarianceMatrixElement(self, i: int, j: int) -> float:
        return float(self._result.covariance[int(i), int(j)])
