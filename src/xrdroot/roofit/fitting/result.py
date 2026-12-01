"""``RooFitResult``: what a fit found - parameters before and after, errors, correlations, status.

``fitTo(data, Save())`` hands one back, and ``Print()`` prints it in
RooFit's table, ``Print("v")`` with the constant parameters and the
initial values beside the final ones, in ROOT's column widths and
``%12.4e`` numbers. The global correlations appear only once something has
asked for a correlation, as in ROOT, where they are made on first use.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..collections import RooArgList, RooArgSet, as_list
from ..matrix import TMatrixDSym
from ..messages import ERROR, log
from ..printing import RooPrintable, g, kClassName, kName, kValue
from ..variables import RooRealVar

__all__ = ["RooFitResult"]


#: ``kRed``, the colour of the error bars and the bounding box.
RED = 632
#: ``kBlue``, the colour of the correlation lines and their axes.
BLUE = 600
#: ``kDashed``, the style of the bounding box and the correlation lines.
DASHED = 2


#: ``covQual``'s words, as the table says them.
QUALITY = {
    -1: "Unknown, matrix was externally provided",
    0: "Not calculated at all",
    1: "Approximation only, not accurate",
    2: "Full matrix, but forced positive-definite",
    3: "Full, accurate covariance matrix",
}


def _global_cc(cov: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Minuit's global correlation coefficients: ``sqrt(1 - 1/(V_ii (V^-1)_ii))``."""
    if cov.size == 0:
        return np.zeros(0)
    try:
        inverse = np.linalg.inv(cov)
    except np.linalg.LinAlgError:  # a fit with no covariance: its matrix is all zeros
        return np.zeros(len(cov))
    with np.errstate(invalid="ignore", divide="ignore"):
        found = 1.0 - 1.0 / (np.diag(cov) * np.diag(inverse))
    return np.sqrt(np.clip(np.nan_to_num(found), 0.0, None))


def _constants(minimizer: Any) -> RooArgList:
    """Copies of the parameters held constant in the fit."""
    return RooArgList([p.clone(p.GetName()) for p in minimizer.all_params if p.isConstant()])


def _floating_covariance(minimizer: Any) -> np.ndarray[Any, Any]:
    """Minuit's covariance of the floating parameters - zeros, if it has none."""
    minuit = minimizer.minuit
    index = [i for i, p in enumerate(minimizer.params) if not p.isConstant()]
    if minuit.covariance is None:
        return np.zeros((len(index), len(index)))
    return np.array(minuit.covariance, dtype=np.float64)[np.ix_(index, index)]


def _correlation_axis(start: tuple[float, float], end: tuple[float, float]) -> Any:
    """The ``TGaxis`` the ``A`` option puts beside a correlation line: -1 to +1, 502 ticks."""
    from ...plugins import require

    axis = require("root.class", "TGaxis")(
        start[0], start[1], end[0], end[1], -1.0, +1.0, 502, "-=")
    axis.SetLineColor(BLUE)
    return axis


class RooFitResult(RooPrintable):
    """The outcome of one fit."""

    def __init__(self, name: str = "", title: str = "") -> None:
        self._name = str(name)
        self._title = str(title)
        self._status = 0
        self._cov_qual = -1
        self._min_nll = 0.0
        self._edm = 0.0
        self._invalid = 0
        self._const = RooArgList()
        self._init = RooArgList()
        self._final = RooArgList()
        self._cov = np.zeros((0, 0))
        self._history: list[tuple[str, int]] = []
        self._show_global = False

    def fill(self, minimizer: Any) -> None:
        """Take everything from a minimizer that has run."""
        from .minimizer import cov_quality

        minuit = minimizer.minuit
        self._status = minimizer.status
        self._cov_qual = cov_quality(minuit.fmin)
        self._min_nll = float(minuit.fval) - minimizer.offset()
        self._edm = float(minuit.fmin.edm)
        self._invalid = minimizer.invalid
        self._fill_parameters(minimizer)
        external = minimizer.external_covariance
        self._cov = _floating_covariance(minimizer) if external is None else external.copy()
        self._history = list(minimizer.history)

    def _fill_parameters(self, minimizer: Any) -> None:
        """The constant parameters, and the floating ones as they started and as they ended."""
        self._const = _constants(minimizer)
        floating = [p for p in minimizer.params if not p.isConstant()]
        floating_names = {p.GetName() for p in floating}
        self._init = RooArgList([p for p in minimizer.init_params if p.GetName() in floating_names])
        self._final = RooArgList([p.clone(p.GetName()) for p in floating])

    # -- what it holds ------------------------------------------------------------

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._title

    def SetName(self, name: str) -> None:
        self._name = str(name)

    def ClassName(self) -> str:
        return "RooFitResult"

    def status(self) -> int:
        return self._status

    def covQual(self) -> int:
        return self._cov_qual

    def setCovQual(self, quality: int) -> None:
        self._cov_qual = int(quality)

    def minNll(self) -> float:
        return self._min_nll

    def edm(self) -> float:
        return self._edm

    def numInvalidNLL(self) -> int:
        return self._invalid

    def numStatusHistory(self) -> int:
        return len(self._history)

    def statusCodeHistory(self, index: int) -> int:
        return self._history[index][1]

    def statusLabelHistory(self, index: int) -> str:
        return self._history[index][0]

    def constPars(self) -> RooArgList:
        return self._const

    def floatParsInit(self) -> RooArgList:
        return self._init

    def floatParsFinal(self) -> RooArgList:
        return self._final

    def Write(self, name: str = "", option: int = 0, bufsize: int = 0) -> int:
        """``Write``: into whatever directory is current, as a workspace is.

        A fit result is written by the ROOT layer, which owns the directories; this asks
        it for the current one rather than importing the layer above.
        """
        from ... import plugins

        current = plugins.lookup("roofit.current_directory")
        write = getattr(current(), "WriteTObject", None) if current is not None else None
        return int(write(self, name or self.GetName())) if write is not None else 0

    def plotOn(self, frame: Any, parName1: Any, parName2: Any, options: str = "ME") -> Any:
        """``plotOn(frame, par1, par2, options)``: the two parameters' correlation picture.

        The frame is the two-variable one of a fit's ``RooPlot(par1, par2, ...)``, and
        the options, not case sensitive, each add one piece: ``E`` the 39% error ellipse
        of the covariance at the minimum, ``1``/``2`` the 1-sigma error bars of each
        parameter, ``B`` their bounding box, ``H``/``V`` a line for reading the
        correlation coefficient off either axis, ``A`` an axis for the ``H`` or ``V``
        line, and ``M`` a marker at the fit - each with ROOT's own colour and style,
        put on the frame and the frame returned, or ``None`` if either parameter was
        not floated in the fit.
        """
        from ...plugins import require

        found = self._correlation_pair(parName1, parName2)
        if found is None:
            return None
        first, second = found
        said = str(options).upper()
        x1, x2 = float(first.getVal()), float(second.getVal())
        s1, s2 = float(first.getError()), float(second.getError())
        rho = float(self.correlation(parName1, parName2))
        self._shapes_on(frame, said, x1, x2, s1, s2, rho)
        self._lines_on(frame, said, x1, x2, s1, s2, rho)
        if "M" in said:
            marker = require("root.class", "TMarker")(x1, x2, 20)
            marker.SetMarkerColor(1)
            frame.addObject(marker)
        return frame

    def _correlation_pair(self, parName1: Any, parName2: Any) -> tuple[Any, Any] | None:
        """The two parameters as the fit floated them, or ``None`` with ROOT's word for one
        it did not."""
        first = self.floatParsFinal().find(parName1)
        second = self.floatParsFinal().find(parName2)
        for name, found in ((parName1, first), (parName2, second)):
            if found is None:
                log(self, ERROR, "InputArguments",
                    f"RooFitResult::correlationPlot: parameter not floated in fit: {name}")
                return None
        return first, second

    def _shapes_on(
        self, frame: Any, said: str, x1: float, x2: float, s1: float, s2: float, rho: float
    ) -> None:
        """The ``E`` ellipse, the ``1``/``2`` error bars and the ``B`` bounding box."""
        from ...plugins import require

        if "E" in said:
            from ..plot.ellipse import RooEllipse

            contour = RooEllipse("contour", x1, x2, s1, s2, rho, 100, 1)
            contour.SetLineWidth(2)
            frame.addPlotable(contour)
        if "1" in said:
            bar = require("root.class", "TLine")(x1 - s1, x2, x1 + s1, x2)
            bar.SetLineColor(RED)
            frame.addObject(bar)
        if "2" in said:
            bar = require("root.class", "TLine")(x1, x2 - s2, x1, x2 + s2)
            bar.SetLineColor(RED)
            frame.addObject(bar)
        if "B" in said:
            box = require("root.class", "TBox")(x1 - s1, x2 - s2, x1 + s1, x2 + s2)
            box.SetLineStyle(DASHED)
            box.SetLineColor(RED)
            box.SetFillStyle(0)
            frame.addObject(box)

    def _lines_on(
        self, frame: Any, said: str, x1: float, x2: float, s1: float, s2: float, rho: float
    ) -> None:
        """The ``H`` and ``V`` correlation lines, each with the ``A`` axis when asked."""
        if "H" in said:
            self._line_on(frame, said, (x1 - rho * s1, x2 - s2), (x1 + rho * s1, x2 + s2),
                          (x1 - s1, x2 - s2), (x1 + s1, x2 - s2))
        if "V" in said:
            self._line_on(frame, said, (x1 - s1, x2 - rho * s2), (x1 + s1, x2 + rho * s2),
                          (x1 - s1, x2 - s2), (x1 - s1, x2 + s2))

    def _line_on(
        self, frame: Any, said: str, start: tuple[float, float], end: tuple[float, float],
        axis_start: tuple[float, float], axis_end: tuple[float, float],
    ) -> None:  # fmt: skip
        """One dashed blue correlation line for reading ``rho`` off an axis, with its ``A`` axis."""
        from ...plugins import require

        line = require("root.class", "TLine")(start[0], start[1], end[0], end[1])
        line.SetLineStyle(DASHED)
        line.SetLineColor(BLUE)
        line.SetLineWidth(2)
        frame.addObject(line)
        if "A" in said:
            frame.addObject(_correlation_axis(axis_start, axis_end))

    def covarianceMatrix(self) -> TMatrixDSym:
        return TMatrixDSym(len(self._cov), self._cov)

    def correlationMatrix(self) -> TMatrixDSym:
        self._show_global = True
        sigma = np.sqrt(np.diag(self._cov))
        with np.errstate(invalid="ignore", divide="ignore"):
            corr = self._cov / np.outer(sigma, sigma)
        return TMatrixDSym(len(self._cov), np.nan_to_num(corr))

    def correlationHist(self, name: Any = "correlation_matrix") -> Any:
        """``correlationHist``: the correlation matrix as a ``TH2D`` - a parameter's column left
        to right, its row top to bottom, each labelled by name - from -1 to +1, as ROOT
        makes it."""
        from ...hist import Histogram
        from ..histograms import WRAP

        corr = self.correlationMatrix().values
        size = len(corr)
        edges = list(range(size + 1))
        made = Histogram.book(str(name), edges, edges, title=str(name))
        columns, rows = np.meshgrid(np.arange(size), np.arange(size), indexing="ij")
        made.fill(columns.ravel() + 0.5, size - rows.ravel() - 0.5, weight=corr.ravel())
        hist = WRAP[0](made)
        for at, par in enumerate(self._final.names()):
            hist.GetXaxis().SetBinLabel(at + 1, par)
            hist.GetYaxis().SetBinLabel(size - at, par)
        hist.SetMinimum(-1)
        hist.SetMaximum(+1)
        return hist

    def correlation(self, one: Any, two: Any = None) -> Any:
        """The correlation of two parameters, by name or by variable; of one, its row as
        variables."""
        self._show_global = True
        names = self._final.names()
        first = names.index(one if isinstance(one, str) else one.GetName())
        if two is None:
            return RooArgList(
                [
                    RooRealVar(
                        f"C[{names[first]},{n}]", "", float(self.correlationMatrix()(first, j))
                    )
                    for j, n in enumerate(names)
                ]
            )
        second = names.index(two if isinstance(two, str) else two.GetName())
        return float(self.correlationMatrix()(first, second))

    def globalCorr(self, par: Any = None) -> Any:
        self._show_global = True
        values = _global_cc(self._cov)
        if par is None:
            return RooArgList(
                [
                    RooRealVar(f"GC[{n}]", "", float(v))
                    for n, v in zip(self._final.names(), values, strict=False)
                ]
            )
        return float(
            values[self._final.names().index(par if isinstance(par, str) else par.GetName())]
        )

    def reducedCovarianceMatrix(self, params: Any) -> TMatrixDSym:
        """The covariance of ``params`` alone - the others taken as fixed at their values."""
        names = self._final.names()
        keep = [names.index(one.GetName()) for one in as_list(params)]
        inverse = np.linalg.inv(self._cov)[np.ix_(keep, keep)]
        return TMatrixDSym(len(keep), np.linalg.inv(inverse))

    def conditionalCovarianceMatrix(self, params: Any) -> TMatrixDSym:
        return self.reducedCovarianceMatrix(params)

    def randomizePars(self) -> RooArgList:
        """The final parameters drawn anew from their Gaussian covariance, with RooFit's
        generator."""
        from ..rng import generator

        chol = np.linalg.cholesky(self._cov)
        draws = np.array([generator().Gaus() for _ in range(len(self._cov))])
        shifted = np.array([p.getVal() for p in self._final]) + chol @ draws
        made = RooArgList([p.clone(p.GetName()) for p in self._final])
        for par, value in zip(made, shifted, strict=False):
            par.setVal(float(value))
        return made

    def createHessePdf(self, params: Any) -> Any:
        """``createHessePdf``: the fit as a Gaussian in ``params``, centred on the fitted values."""
        from ..pdfs.multivar import RooMultiVarGaussian

        names = self._final.names()
        chosen = sorted(
            (p for p in as_list(params) if p.GetName() in names),
            key=lambda p: names.index(p.GetName()),
        )
        index = [names.index(p.GetName()) for p in chosen]
        centres = []
        for i in index:
            made = self._final[i].clone(f"{names[i]}_centralvalue")
            made.setConstant(True)
            centres.append(made)
        cov = self._cov[np.ix_(index, index)]
        if len(index) < len(names):
            cov = np.linalg.inv(np.linalg.inv(self._cov)[np.ix_(index, index)])
        return RooMultiVarGaussian(
            f"pdf_{self._name}", f"P.d.f of {self._title}", chosen, centres, cov
        )

    def params(self) -> RooArgSet:
        return RooArgSet(self._final)

    # -- printing -----------------------------------------------------------------

    def printName(self) -> str:
        return self._name

    def printTitle(self) -> str:
        return self._title

    def printClassName(self) -> str:
        return "RooFitResult"

    def printValue(self) -> str:
        return f"{self._status}"

    def defaultPrintContents(self, option: Any) -> int:
        return kName | kClassName | kValue

    def defaultPrintStyle(self, option: Any) -> int:
        from ..printing import kStandard, kVerbose

        return kVerbose if "v" in str(option or "").lower() else kStandard

    def printMultiline(self, contents: int, verbose: bool, indent: str) -> str:
        """``RooFitResult::printMultiline``: the minimum, the matrix quality, the status, the
        table."""
        text = (
            f"\n{indent}  RooFitResult: minimized FCN value: {g(self._min_nll)}, estimated "
            "distance "
            f"to minimum: {g(self._edm)}\n{indent}                covariance matrix quality: "
            f"{QUALITY.get(self._cov_qual, '')}\n{indent}                Status : "
        )
        text += "".join(f"{label}={code} " for label, code in self._history) + "\n\n"
        text += self._verbose_table(indent) if verbose else self._table(indent)
        return text + "\n"

    def _table(self, indent: str) -> str:
        text = (
            f"{indent}    Floating Parameter    FinalValue +/-  Error   \n"
            f"{indent}  --------------------  --------------------------\n"
        )
        for par in self._final:
            text += (
                f"{indent}  {par.GetName():>20}  {par.getVal():12.4e} +/- {par.getError():9.2e}\n"
            )
        return text

    def _verbose_table(self, indent: str) -> str:
        text = self._constants(indent)
        asym = any(par.hasAsymError() for par in self._final)
        if asym:
            text += (
                f"{indent}    Floating Parameter  InitialValue    FinalValue (+HiError,-LoError)   "
                " "
                f"GblCorr.\n{indent}  --------------------  ------------  "
                "----------------------------------  --------\n"
            )
        else:
            text += (
                f"{indent}    Floating Parameter  InitialValue    FinalValue +/-  Error     "
                "GblCorr.\n"
                f"{indent}  --------------------  ------------  --------------------------  "
                "--------\n"
            )
        correlations = _global_cc(self._cov) if self._show_global else None
        for index, (start, par) in enumerate(zip(self._init, self._final, strict=False)):
            text += f"{indent}  {par.GetName():>20}{indent}  {start.getVal():12.4e}"
            text += f"{indent}  {par.getVal():12.4e}"
            if par.hasAsymError():
                text += f" (+{par.getAsymErrorHi():8.2e},-{-par.getAsymErrorLo():8.2e})".rjust(21)
            else:
                text += ("        " if asym else "") + f" +/- {par.getError():9.2e}"
            text += f"  {correlations[index]:8.6f}" if correlations is not None else "  <none>"
            text += "\n"
        return text

    def _constants(self, indent: str) -> str:
        if not len(self._const):
            return ""
        text = (
            f"{indent}    Constant Parameter    Value     \n"
            f"{indent}  --------------------  ------------\n"
        )
        for par in self._const:
            value = f"{par.getVal():12.4e}" if par.InheritsFrom("RooRealVar") else par.printValue()
            text += f"{indent}  {par.GetName():>20}  {value:>12}\n"
        return text + "\n"
