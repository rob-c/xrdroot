"""``TUnfoldIterativeEM``: unfolding by expectation maximisation, stopped early."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...unfold import Iteration
from ...unfold.inversion import Matrix
from ..core.objects import TObject
from .cells import assign, cells, give, plane
from .schemes import TUnfoldBinning
from .tunfold import _graph

__all__ = ["TUnfoldIterativeEM"]


class TUnfoldIterativeEM(TObject):
    """``TUnfoldIterativeEM``: each step shares the data out among the truth bins they are from."""

    CLASS_TITLE = "iterative Unfolding with scan of SURE"

    def __init__(self, hist_A: Any = None, histmap: int = 0, outputBins: Any = None,
                 inputBins: Any = None) -> None:  # fmt: skip
        super().__init__()
        if hist_A is None:
            return
        counts = plane(hist_A, cells(hist_A))
        axes = [hist_A.GetXaxis(), hist_A.GetYaxis()]
        if int(histmap) != 0:
            counts, axes = counts.T, axes[::-1]
        self._output = outputBins or TUnfoldBinning(axes[0], 1, 1)
        self._input = inputBins or TUnfoldBinning(axes[1], 0, 0)
        truths, measured = self._output.GetEndBin(), self._input.GetEndBin()
        counts = counts[: measured + 1, :truths]
        total = counts.sum(axis=0)
        response = counts[1:measured] / np.where(total != 0.0, total, 1.0)
        self._work = Iteration(response, total)

    def _say(self, level: str, method: str, text: str) -> None:
        """What the engine has to say, as ROOT's object says it."""
        getattr(self, level)(method, "%s", text)

    def _vector(self, hist: Any) -> Matrix:
        """The measured bins of a histogram."""
        values = np.asarray(cells(hist), dtype=np.float64)
        return values[1 : self._input.GetEndBin()].copy()

    def SetInput(self, hist_y: Any, scaleBias: float = 1.0) -> int:
        """``SetInput``: the data, and how the simulated truth it starts from is scaled."""
        self._work.data, self._work.scale = self._vector(hist_y), float(scaleBias)
        self._work.restart()
        return 0

    def SubtractBackground(self, hist_bgr: Any, name: Any, scale: float = 1.0) -> None:
        """``SubtractBackground``: what is expected beside the folded truth; it has no name here."""
        self._work.background += self._vector(hist_bgr) * float(scale)

    def DoUnfold(self, numIterations: int, hist_y: Any = None, scaleBias: float = 1.0) -> None:
        """``DoUnfold(steps)``, or ``DoUnfold(steps, data, scaleBias)``."""
        if hist_y is not None:
            self.SetInput(hist_y, scaleBias)
        self._work.run_to(int(numIterations))

    def ScanSURE(self, nIterMax: int, SURE: Any = None, df_deviance: Any = None) -> int:
        """``ScanSURE``: the number of steps of least unbiased risk, at which it is left."""
        found = self._work.scan(int(nIterMax), self._say)
        give([SURE, df_deviance], [
            _graph([float(step) for step in found.steps], found.risks),
            _graph(found.freedoms, found.deviances),
        ])  # fmt: skip
        return self._work.step

    def GetDeviance(self) -> float:
        return self._work.deviance()

    def GetDF(self) -> float:
        return self._work.freedom()

    def GetSURE(self) -> float:
        return self._work.risk()

    def GetOutput(self, histogramName: Any, histogramTitle: Any = None,
                  distributionName: Any = None, projectionMode: Any = None,
                  useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetOutput``: the truth after the steps made so far."""
        node = self._output.FindNode(distributionName or None)
        hist, sent = node.booked(histogramName, useAxisBinning, histogramTitle, projectionMode)
        self._fill(hist, sent[: node.GetEndBin()], self._work.truth, self._work.by_data)
        return hist

    def GetFoldedOutput(self, histogramName: Any, histogramTitle: Any = None,
                        distributionName: Any = None, projectionMode: Any = None,
                        useAxisBinning: bool = True, addBgr: bool = False) -> Any:  # fmt: skip
        """``GetFoldedOutput``: the truth as it would be measured, the backgrounds if asked."""
        node = self._input.FindNode(distributionName or None)
        hist, sent = node.booked(histogramName, useAxisBinning, histogramTitle, projectionMode)
        folded = self._work.response @ self._work.truth
        if addBgr:
            folded = folded + self._work.background
        by_data = self._work.response @ self._work.by_data
        self._fill(hist, sent[1 : node.GetEndBin()], folded, by_data)
        return hist

    def _fill(self, hist: Any, sent: Matrix, values: Matrix, by_data: Matrix) -> None:
        """Values into bins, with the errors of the data's Poisson fluctuations.

        Where several share a bin ROOT adds each one's variance to the *error* so far and takes
        the root, so the error of a sum is smaller than its variance would make it.
        """
        kept = np.flatnonzero(sent >= 0)
        moved = by_data[kept]
        covariance = (moved * self._work.data) @ moved.T
        for row, at in enumerate(kept):
            into = int(sent[at])
            together = sent[kept] == into
            assign(hist, np.array([into]), np.array([hist.GetBinContent(into) + values[at]]))
            hist.SetBinError(
                into, math.sqrt(hist.GetBinError(into) + float(covariance[row, together].sum()))
            )
