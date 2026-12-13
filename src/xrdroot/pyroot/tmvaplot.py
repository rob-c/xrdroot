"""ROOT graph and canvas construction for the TMVA engine's ROC arrays.

Numerical ROC rates and sample selection belong to TMVA. These internal
adapters retain its public TGraph return types, titles, axes, line colors and
canvas/legend behavior. Beside them stands ``TMVA::ROCCurve``, which a program
makes of numbers of its own and asks for the same.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..tmva.roccurve import Curve
from .stl import std

__all__: list[str] = []


def result_graph(title: Any, sensitivity: Any, specificity: Any) -> Any:
    """A ClassificationResult names and titles its public graph after the method."""
    from .core.graphs import TGraph

    graph = TGraph(len(sensitivity), np.asarray(sensitivity), np.asarray(specificity))
    graph.SetName(title)
    graph.SetTitle(title)
    return graph


def factory_graph(title: Any, sensitivity: Any, specificity: Any, titled: Any) -> Any:
    """Factory graphs optionally title their axes, retaining ROOT's default when suppressed."""
    from .core.graphs import TGraph

    graph = TGraph(len(sensitivity), np.asarray(sensitivity), np.asarray(specificity))
    if titled:
        graph.SetTitle("Signal efficiency vs. Background rejection")
        graph.GetXaxis().SetTitle("Signal efficiency")
        graph.GetYaxis().SetTitle("Background rejection")
    graph.SetName(str(title))
    return graph


class ROCCurve:
    """``TMVA::ROCCurve``: the curve of outputs, signal and background, in ROOT's five ways.

    The number of points ROOT's methods take is only read to see that it is more than two: the
    curve has a point an event, whatever is asked for.
    """

    def __init__(self, *given: Any) -> None:
        if len(given) == 1:  # tuples, which ROOT takes as being in order already
            table = [(float(one[0]), float(one[1]), bool(one[2])) for one in given[0]]
            outputs, heavy, flagged = ([row[at] for row in table] for at in range(3))
            self._curve = Curve(outputs, flagged, heavy)
        elif len(given) == 3 or _flags(given[1]):
            self._curve = Curve.ordered(*(list(one) for one in given))
        else:
            values = [*given[0], *given[1]]
            signal = [True] * len(given[0]) + [False] * len(given[1])
            weights = [*given[2], *given[3]] if len(given) == 4 else None
            self._curve = Curve.ordered(values, signal, weights)
        self._graph: Any = None

    def _points(self, asked: int) -> Curve:
        """The curve, or the two corners that are all there is of one of two points."""
        return self._curve if asked > 2 else Curve([], [])

    def GetROCIntegral(self, points: int = 41) -> float:
        return self._points(points).integral()

    def GetEffSForEffB(self, effB: float, num_points: int = 41) -> float:
        return self._points(num_points).eff_s_for_eff_b(float(effB))

    def GetROCCurve(self, points: int = 100) -> Any:
        """The graph of specificity against sensitivity, which the curve keeps as ROOT's does."""
        from .core.graphs import TGraph

        curve = self._points(points)
        across, up = curve.sensitivity(), curve.specificity()
        self._graph = TGraph(len(across), across, up)
        return self._graph

    def GetMvas(self) -> Any:
        """``(output, weight, is signal)`` of each event, in the curve's order."""
        curve = self._curve
        held = (curve.values, curve.weights, curve.signal)
        rows = zip(*(one.tolist() for one in held), strict=True)
        return std.vector["tuple<float,float,bool>"](list(rows))


def _flags(given: Any) -> bool:
    """Is this the ``std::vector<bool>`` of targets, and not a background's outputs?"""
    return bool(np.asarray(list(given)).dtype == bool)


def roc_canvas(factory: Any, dataset: Any) -> Any:
    """``GetROCCurve(dataloader)``: a canvas of every method's ROC curve, with a legend."""
    from .graphics.canvas import TCanvas
    from .graphics.legend import TLegend

    name = dataset.GetName() if hasattr(dataset, "GetName") else str(dataset)
    canvas = TCanvas(name, "ROC Curve", 800, 600)
    legend = TLegend(0.15, 0.15, 0.35, 0.3, "MVA Method")
    colour = 1
    for position, item in enumerate(factory.booked.get(name, [])):
        graph = factory.GetROCCurve(name, item.method.name)
        graph.SetLineWidth(2)
        graph.SetLineColor(colour)
        colour += 1
        if colour == 5 or colour == 10 or colour == 11:
            colour += 1
        graph.Draw("AL" if position == 0 else "L")
        legend.AddEntry(graph, item.method.name, "l")
    legend.Draw()
    canvas._tmva_legend = legend  # type: ignore[attr-defined]
    return canvas
