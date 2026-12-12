"""``TUnfold``, ``TUnfoldDensity`` and ``TUnfoldBinning``: Tikhonov-regularised matrix unfolding.

Unfolding recovers a truth distribution ``x`` from a measured distribution ``y`` smeared by a
response matrix ``A`` by minimising ``(y - A x)^T V^{-1} (y - A x) + tau^2 ||L x||^2``, with an
optional global area constraint and L-curve scan over regularisation strength ``tau``.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .objects import TNamed

__all__ = ["TUnfold", "TUnfoldBinning", "TUnfoldDensity"]


def _stencil_matrix(n_cols: int, stencil: tuple[float, ...]) -> np.ndarray[Any, Any]:
    """Build a finite-difference matrix whose rows apply ``stencil`` across ``n_cols`` bins."""
    n_rows = n_cols - len(stencil) + 1
    mat = np.zeros((n_rows, n_cols), dtype=np.float64)
    for i in range(n_rows):
        for offset, weight in enumerate(stencil):
            mat[i, i + offset] = weight
    return mat


def _regularisation_matrix(n_cols: int, mode: int) -> np.ndarray[Any, Any]:
    """Build the Tikhonov regularisation matrix ``L`` for ``mode``."""
    if mode == TUnfold.kRegModeNone or n_cols <= 0:
        return np.zeros((0, n_cols), dtype=np.float64)
    if mode == TUnfold.kRegModeSize or n_cols == 1:
        return np.eye(n_cols, dtype=np.float64)
    if mode == TUnfold.kRegModeDerivative or n_cols == 2:
        return _stencil_matrix(n_cols, (-1.0, 1.0))
    return _stencil_matrix(n_cols, (1.0, -2.0, 1.0))


def _extract_response(hist_a: Any, histmap: int) -> np.ndarray[Any, Any]:
    """Read a 2-D response histogram into shape ``(n_measured, n_truth)``."""
    nx, ny = int(hist_a.GetNbinsX()), int(hist_a.GetNbinsY())
    raw = np.zeros((nx, ny), dtype=np.float64)
    for ix in range(1, nx + 1):
        for iy in range(1, ny + 1):
            raw[ix - 1, iy - 1] = float(hist_a.GetBinContent(ix, iy))
    # kHistMapOutputHoriz: x-axis is truth (columns), y-axis is measured (rows).
    return raw.T if histmap == TUnfold.kHistMapOutputHoriz else raw


def _solve_tikhonov(
    mat_a: np.ndarray[Any, Any],
    vec_y: np.ndarray[Any, Any],
    inv_v: np.ndarray[Any, Any],
    reg_l: np.ndarray[Any, Any],
    tau: float,
    constrain_area: bool,
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Solve ``(A^T V^{-1} A + tau^2 L^T L) x = A^T V^{-1} y`` and return ``(x, cov)``."""
    at_v = mat_a.T @ inv_v
    normal = at_v @ mat_a + (tau * tau) * (reg_l.T @ reg_l)
    rhs = at_v @ vec_y
    n_truth = mat_a.shape[1]
    eye_eps = 1e-15 * max(float(np.max(np.abs(normal))), 1.0) * np.eye(n_truth)
    inv_normal = np.linalg.pinv(normal + eye_eps)
    x_hat = inv_normal @ rhs
    if constrain_area and float(np.sum(x_hat)) > 0.0:
        x_hat = x_hat * (float(np.sum(vec_y)) / float(np.sum(x_hat)))
    cov = inv_normal @ (at_v @ mat_a) @ inv_normal.T
    return x_hat, cov


class TUnfoldBinning(TNamed):
    """``TUnfoldBinning``: named binning tree describing unfolded histogram axes."""

    CLASS_TITLE = "Binning scheme for TUnfold"

    def __init__(self, name: Any = "", nBins: int = 0, binNames: Any = None) -> None:
        super().__init__(str(name), str(name))
        del binNames
        self._axes: list[tuple[str, np.ndarray[Any, Any]]] = []
        self._unconnected = int(nBins)

    def AddAxis(
        self,
        name: Any,
        nBins: int,
        xMin: float,
        xMax: float,
        hasUnderflow: bool = False,
        hasOverflow: bool = False,
    ) -> bool:
        """``AddAxis``: append a uniform axis to this binning node."""
        del hasUnderflow, hasOverflow
        edges = np.linspace(float(xMin), float(xMax), int(nBins) + 1)
        self._axes.append((str(name), edges))
        return True

    def GetDistributionNumberOfBins(self) -> int:
        """Total number of bins across added axes (or unconnected bin count)."""
        if not self._axes:
            return self._unconnected
        total = 1
        for _, edges in self._axes:
            total *= len(edges) - 1
        return total

    def GetStartBin(self) -> int:
        return 1

    def GetEndBin(self) -> int:
        return self.GetStartBin() + self.GetDistributionNumberOfBins()

    def CreateHistogram(self, name: Any, originalAxisBinning: bool = False) -> Any:
        """Create a ``TH1D`` matching this binning's first axis or flat bin count."""
        del originalAxisBinning
        from .hists import TH1D

        if self._axes:
            _, edges = self._axes[0]
            return TH1D(str(name), str(name), len(edges) - 1, float(edges[0]), float(edges[-1]))
        nbins = max(self._unconnected, 1)
        return TH1D(str(name), str(name), nbins, 0.5, nbins + 0.5)


class TUnfold(TNamed):
    """``TUnfold``: Tikhonov-regularised least-squares unfolding with L-curve scan."""

    CLASS_TITLE = "Unfolding with Tikhonov regularisation"

    kHistMapOutputHoriz = 1
    kHistMapOutputVert = 2
    kRegModeNone = 0
    kRegModeSize = 1
    kRegModeDerivative = 2
    kRegModeCurvature = 3
    kEConstraintNone = 0
    kEConstraintArea = 1

    def __init__(
        self,
        hist_A: Any,
        histmap: int = kHistMapOutputHoriz,
        regmode: int = kRegModeSize,
        constraint: int = kEConstraintArea,
    ) -> None:
        super().__init__("TUnfold", "TUnfold")
        self._histmap = int(histmap)
        self._regmode = int(regmode)
        self._constraint = int(constraint)
        self._mat_a = _extract_response(hist_A, self._histmap)
        self._reg_l = _regularisation_matrix(self._mat_a.shape[1], self._regmode)
        self._vec_y = np.zeros(self._mat_a.shape[0], dtype=np.float64)
        self._inv_v = np.eye(self._mat_a.shape[0], dtype=np.float64)
        self._x = np.zeros(self._mat_a.shape[1], dtype=np.float64)
        self._cov = np.zeros((self._mat_a.shape[1], self._mat_a.shape[1]), dtype=np.float64)
        self._tau = 0.0
        self._chi2_a = 0.0
        self._chi2_l = 0.0

    def SetInput(
        self, hist_y: Any, scaleBias: float = 0.0, oneOverZeroError: float = 0.0
    ) -> int:
        """``SetInput(hist_y)``: load measured data vector and diagonal variance matrix."""
        del scaleBias
        n_meas = self._mat_a.shape[0]
        self._vec_y = np.array(
            [float(hist_y.GetBinContent(i)) for i in range(1, n_meas + 1)], dtype=np.float64
        )
        errs = np.array(
            [float(hist_y.GetBinError(i)) for i in range(1, n_meas + 1)], dtype=np.float64
        )
        fallback = float(oneOverZeroError) if oneOverZeroError > 0 else 1.0
        inv_var = np.where(errs > 0.0, 1.0 / np.maximum(errs * errs, 1e-30), fallback * fallback)
        self._inv_v = np.diag(inv_var)
        return 0

    def DoUnfold(self, tau: float = 0.0) -> float:
        """``DoUnfold(tau)``: unfold at regularisation strength ``tau`` and return ``chi2_A``."""
        self._tau = float(tau)
        self._x, self._cov = _solve_tikhonov(
            self._mat_a,
            self._vec_y,
            self._inv_v,
            self._reg_l,
            self._tau,
            self._constraint == self.kEConstraintArea,
        )
        resid = self._vec_y - self._mat_a @ self._x
        self._chi2_a = float(resid @ self._inv_v @ resid)
        reg = self._reg_l @ self._x if self._reg_l.size else np.zeros(1)
        self._chi2_l = float(reg @ reg)
        return self._chi2_a

    def ScanLcurve(
        self,
        nPoint: int,
        tauMin: float,
        tauMax: float,
        lCurve: Any = None,
        logTauX: Any = None,
        logTauY: Any = None,
    ) -> int:
        """``ScanLcurve``: scan ``tau`` logarithmically and choose maximum L-curve curvature."""
        del logTauX, logTauY
        count = max(int(nPoint), 3)
        lo = max(float(tauMin), 1e-12)
        hi = max(float(tauMax), lo * 10.0)
        taus = np.geomspace(lo, hi, count)
        xs = np.empty(count, dtype=np.float64)
        ys = np.empty(count, dtype=np.float64)
        for i, tau in enumerate(taus):
            self.DoUnfold(float(tau))
            xs[i] = np.log10(max(self._chi2_a, 1e-30))
            ys[i] = np.log10(max(self._chi2_l, 1e-30))
        if lCurve is not None and hasattr(lCurve, "SetPoint"):
            for i in range(count):
                lCurve.SetPoint(i, float(xs[i]), float(ys[i]))
        best = _lcurve_corner(xs, ys)
        self.DoUnfold(float(taus[best]))
        return best

    def GetTau(self) -> float:
        return self._tau

    def GetChi2A(self) -> float:
        return self._chi2_a

    def GetChi2L(self) -> float:
        return self._chi2_l

    def GetLcurveX(self) -> float:
        return float(np.log10(max(self._chi2_a, 1e-30)))

    def GetLcurveY(self) -> float:
        return float(np.log10(max(self._chi2_l, 1e-30)))

    def GetNdf(self) -> int:
        return max(int(self._mat_a.shape[0] - self._mat_a.shape[1]), 0)

    def GetOutput(self, hist_out: Any, *args: Any) -> Any:
        """Fill ``hist_out`` with unfolded bin contents and errors."""
        del args
        for i, val in enumerate(self._x, start=1):
            hist_out.SetBinContent(i, float(val))
            hist_out.SetBinError(i, float(np.sqrt(max(self._cov[i - 1, i - 1], 0.0))))
        return hist_out

    def GetEmatrixTotal(self, ematrix: Any, *args: Any) -> Any:
        """Fill ``ematrix`` (2-D histogram) with the unfolded covariance matrix."""
        del args
        n = self._cov.shape[0]
        for i in range(n):
            for j in range(n):
                ematrix.SetBinContent(i + 1, j + 1, float(self._cov[i, j]))
        return ematrix

    def GetRhoIJtotal(self, rho: Any, *args: Any) -> Any:
        """Fill ``rho`` (2-D histogram) with the unfolded bin-to-bin correlation matrix."""
        del args
        n = self._cov.shape[0]
        diag = np.sqrt(np.maximum(np.diag(self._cov), 0.0))
        for i in range(n):
            for j in range(n):
                denom = float(diag[i] * diag[j])
                val = float(self._cov[i, j] / denom) if denom > 0 else 0.0
                rho.SetBinContent(i + 1, j + 1, val)
        return rho


def _lcurve_corner(xs: np.ndarray[Any, Any], ys: np.ndarray[Any, Any]) -> int:
    """Index of the interior point with largest discrete L-curve curvature."""
    best_idx = len(xs) // 2
    best_curv = -np.inf
    for i in range(1, len(xs) - 1):
        dx1, dy1 = xs[i] - xs[i - 1], ys[i] - ys[i - 1]
        dx2, dy2 = xs[i + 1] - xs[i], ys[i + 1] - ys[i]
        curv = dx1 * dy2 - dy1 * dx2
        if curv > best_curv:
            best_curv, best_idx = curv, i
    return best_idx


class TUnfoldDensity(TUnfold):
    """``TUnfoldDensity``: ``TUnfold`` with density-mode defaults and histogram-creating getters."""

    CLASS_TITLE = "Unfolding with Tikhonov regularisation and density scaling"

    def __init__(
        self,
        hist_A: Any,
        histmap: int = TUnfold.kHistMapOutputHoriz,
        regmode: int = TUnfold.kRegModeCurvature,
        constraint: int = TUnfold.kEConstraintArea,
        densityMode: int = 0,
        outputBins: TUnfoldBinning | None = None,
        inputBins: TUnfoldBinning | None = None,
    ) -> None:
        super().__init__(hist_A, histmap, regmode, constraint)
        self._density_mode = int(densityMode)
        self._output_bins = outputBins
        self._input_bins = inputBins

    def GetOutput(self, hist_out: Any, *args: Any) -> Any:
        """Return a newly created ``TH1D`` when given a name string, or fill ``hist_out``."""
        if isinstance(hist_out, str):
            from .hists import TH1D

            n = len(self._x)
            title = str(args[0]) if args else hist_out
            made = (
                self._output_bins.CreateHistogram(hist_out)
                if self._output_bins is not None
                else TH1D(hist_out, title, n, 0.5, n + 0.5)
            )
            return super().GetOutput(made)
        return super().GetOutput(hist_out, *args)

    def GetEmatrixTotal(self, ematrix: Any, *args: Any) -> Any:
        """Return a newly created ``TH2D`` when given a name string, or fill ``ematrix``."""
        if isinstance(ematrix, str):
            from .hists import TH2D

            n = self._cov.shape[0]
            title = str(args[0]) if args else ematrix
            made = TH2D(ematrix, title, n, 0.5, n + 0.5, n, 0.5, n + 0.5)
            return super().GetEmatrixTotal(made)
        return super().GetEmatrixTotal(ematrix, *args)
