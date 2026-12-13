"""The remaining fitters: the fraction FCN and the panels.

Each is ROOT's own class doing ROOT's own job on data this project already holds: the ``FCN``
behind :class:`~.fraction.TFractionFitter`, and the two widgets - a fit panel and a fit
editor - which are recorded here rather than refused, because a macro opens them and never
asks them for anything a headless process can do.

Nothing in this module draws. ``Show``/``Hide`` record the state a macro would have
seen and are answered as no-ops, which is the project's rule for a click-only widget.
"""

from __future__ import annotations

from typing import Any

import numpy as np

__all__ = [
    "TFitEditor",
    "TFitPanel",
    "TFractionFitFCN",
]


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
        """``GetNUsed()``: ROOT answers the number of bins used; none are dropped here."""
        return 0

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
