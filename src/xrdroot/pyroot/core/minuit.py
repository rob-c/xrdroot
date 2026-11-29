"""The Minuit adapters: the ``Minimizer`` interface ROOT shows Minuit through.

ROOT exposes Minuit twice - as ``TMinuit``, the command-driven class, and as the
``ROOT::Math::Minimizer`` implementations the fitter and RooFit drive, ``TMinuitMinimizer``
and ``TLinearMinimizer``. This project's minimiser already is Minuit's algorithm (over
iminuit), so these are that interface under ROOT's names, and ``TFitter`` is the fitter's
view of the same object - which is ``TMinuitMinimizer`` in ROOT too.
"""

from __future__ import annotations

from typing import Any

from .mathstools import Minimizer

__all__ = ["TFitter", "TLinearMinimizer", "TMinuitMinimizer"]


class TMinuitMinimizer(Minimizer):
    """``TMinuitMinimizer``: Minuit behind the ``ROOT::Math::Minimizer`` interface."""

    def SetFCN(self, function: Any) -> Any:
        """``SetFCN(f)``: the function Minuit minimises, under ROOT's own name for it."""
        self.SetFunction(function)
        return self

    def GetMinuit(self) -> Any:
        """``GetMinuit()``: Minuit itself, which here is this object."""
        return self


class TLinearMinimizer(TMinuitMinimizer):
    """``TLinearMinimizer``: the minimiser Minuit uses for a linear problem, same interface."""


class TFitter(TMinuitMinimizer):
    """``TFitter``: the fitter's own minimiser, which is ``TMinuitMinimizer`` in ROOT too."""

    def GetMinuit(self) -> Any:
        """``GetMinuit()``: Minuit, which drives the fit."""
        return self

    def GetNumberTotalParameters(self) -> int:
        """``GetNumberTotalParameters()``: how many parameters the fit has."""
        return len(getattr(self, "_variables", {}))

    def GetNumberFreeParameters(self) -> int:
        """``GetNumberFreeParameters()``: how many are free, which without limits is all."""
        return self.GetNumberTotalParameters()
