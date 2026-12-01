"""``TSPlot``: every event's share of each species, from the species' shapes.

The sPlot technique (Pivk and Le Diberder) asks the densities how much an event looks like
each species, and turns that into a weight per event and per species by inverting the matrix
of their overlaps: given species ``j`` with density ``f_j(x_i)`` at event ``i``,

    V_jk = sum_i f_j(x_i) f_k(x_i),        s_j(i) = sum_k (V^-1)_jk f_k(x_i) / sum_kl (V^-1)_kl.

The weights are what an analysis plots histograms with once the data are a mixture, which is
why ROOT's ``TSPlot`` also hands out the control plots - the weights per species, the
variables they were made from, and the densities at each event - and this does the same.
"""

from __future__ import annotations

import typing as _typing
from typing import Any

import numpy as np

from ..errors import UnsupportedFeatureError
from ..rootobject import TObjectBase

__all__ = ["Bins", "TSPlot"]

#: The precision below which a species' overlap matrix counts as singular - two densities that
#: are the same shape give no way of telling their events apart, and ROOT says so too.
SINGULAR = 1e-12


class Bins:
    """A one-dimensional histogram, as ``TSPlot``'s control plots need one.

    ``pyroot`` hands in ``TH1F`` where a macro expects a real histogram; this is what is used
    otherwise, so the engine needs nothing above it.
    """

    classname = "Bins"

    def __init__(self, name: str = "", title: str = "", bins: int = 100,
                 low: float = 0.0, high: float = 1.0) -> None:  # fmt: skip
        self._name = str(name)
        self._title = str(title)
        self._edges = np.linspace(float(low), float(high), int(bins) + 1)
        self._counts = np.zeros(int(bins), dtype=float)
        self._sum = np.zeros(int(bins), dtype=float)

    def Fill(self, value: float, weight: float = 1.0) -> int:
        """One entry in its bin, summing the weights the way ROOT's histograms do."""
        index = int(np.searchsorted(self._edges, float(value), side="right")) - 1
        index = min(max(index, 0), len(self._counts) - 1)
        self._counts[index] += weight
        self._sum[index] += weight * weight
        return index + 1

    def GetBinContent(self, index: int) -> float:
        return float(self._counts[int(index) - 1])

    def GetBinError(self, index: int) -> float:
        return float(np.sqrt(self._sum[int(index) - 1]))

    def GetEntries(self) -> float:
        return float(self._counts.sum())

    def GetNbinsX(self) -> int:
        return len(self._counts)

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._title

    def __repr__(self) -> str:
        return f"<Bins {self._name} {self.GetNbinsX()} bins, {self.GetEntries():.6g} entries>"


class TSPlot(TObjectBase):
    """``TSPlot``: the sWeights of a dataset, and the control plots made from them."""

    classname = "TSPlot"
    CLASS_TITLE = "sPlot"

    #: The class a control plot is made with: ``TH1F`` when ``pyroot`` has installed it, and
    #: :class:`Bins` otherwise, so the engine imports nothing above itself.
    histogram: _typing.ClassVar[Any] = Bins

    def __init__(self, name: Any = "", title: Any = "", data: Any = None,
                 pdfs: Any = (), species: Any = (), initialNumbers: Any = ()) -> None:  # fmt: skip
        self._name = str(name)
        self._title = str(title)
        self._data = data
        self._pdfs = list(pdfs or ())
        self._species = [str(one) if isinstance(one, str) else str(one.GetName())
                         for one in species or ()]  # fmt: skip
        self._initial = [float(one) for one in initialNumbers or ()]
        self._nx, self._ny = 100, 100
        self._tree_name = ""
        self._tree_selection = ""
        self._tree_expression = ""
        self._weights = np.zeros((0, len(self._species)))
        self._hists: dict[str, list[Any]] = {}
        if data is not None and self._pdfs:
            self.MakeSPlot()

    # -- the technique -------------------------------------------------------------------

    def MakeSPlot(self) -> bool:
        """Work out the weights; a plot made with initial numbers skips this, as ROOT's does."""
        self._weights = self._computed()
        return True

    def _computed(self) -> np.ndarray:
        """The weight of every event for every species, from the densities' overlap."""
        if self._data is None or not self._pdfs:
            raise UnsupportedFeatureError(
                "a TSPlot needs a dataset and one density per species; pass data and pdfs to "
                "the constructor, as TSPlot(name, title, data, pdfs, species) does"
            )
        shapes = np.array([[self._density(pdf, event) for pdf in self._pdfs]
                           for event in self._values()], dtype=float)  # fmt: skip
        overlap = shapes.T @ shapes
        if np.linalg.cond(overlap) > 1.0 / SINGULAR:
            raise UnsupportedFeatureError(
                "these densities are the same shape, so no weight can tell their events "
                "apart; give each species a density that differs from the others"
            )
        inverse = np.linalg.inv(overlap)
        shared = shapes @ inverse
        return shared / shared.sum(axis=1, keepdims=True)

    def _values(self) -> list[dict[str, float]]:
        """Every event as the values of the variables it holds."""
        return [{str(one.GetName()): float(one.getVal()) for one in self._data.get(index)}
                for index in range(int(self._data.numEntries()))]  # fmt: skip

    def _density(self, pdf: Any, event: dict[str, float]) -> float:
        """One density at one event: the observables held at the event's values, then read."""
        for observable in pdf.getObservables(self._data):
            observable.setVal(event[str(observable.GetName())])
        return float(pdf.getVal())

    def _column(self, species: Any) -> int:
        return (self._species.index(str(species)) if isinstance(species, str)
                else int(species))  # fmt: skip

    # -- the weights ---------------------------------------------------------------------

    def GetSWeight(self, event: int, species: Any) -> float:
        """One event's weight for one species, by name or by the order the species were given."""
        return float(self._weights[int(event)][self._column(species)])

    def GetSWeights(self, *_: Any) -> list[list[float]]:
        """Every weight, as rows of events and columns of species."""
        return [[float(value) for value in row] for row in self._weights]

    def GetYieldFromSWeight(self, species: Any) -> float:
        """The species' yield: the sum of its weights over the events."""
        return float(self._weights[:, self._column(species)].sum())

    def GetYieldError(self, species: Any) -> float:
        """The yield's error, from the weights themselves - the sum of their squares."""
        return float(np.sqrt((self._weights[:, self._column(species)] ** 2).sum()))

    def GetSWeightError(self, event: int, species: Any) -> float:
        """One weight's error: it is a coefficient of the fit, so it is known exactly here."""
        self.GetSWeight(event, species)
        return 0.0

    def GetSpecies(self) -> list[str]:
        return list(self._species)

    def IsValid(self) -> bool:
        """Whether weights were made at all; a plot built without data refuses at construction."""
        return bool(self._weights.size > 0)

    def GetNevents(self) -> int:
        """How many events the weights cover."""
        return int(self._weights.shape[0])

    #: ROOT's own spelling in the C++ header is ``GetNevents``; a macro that writes the other
    #: one is asking the same question.
    GetNEvents = GetNevents

    def SetNEvents(self, count: Any) -> None:
        """ROOT's ``SetNEvents``: the number of events the plot was told to expect."""
        self._expected_events = int(count)

    def GetNspecies(self) -> int:
        return len(self._species)

    #: The other spelling a macro may write; both answer how many species there are.
    GetNSpecies = GetNspecies

    def SetNSpecies(self, count: Any) -> None:
        """How many species the plot works with, when they are named later."""
        self._species = [str(index) for index in range(int(count))]

    def SetInitialNumbersOfSpecies(self, numbers: Any) -> None:
        """Rough yields, which a plot made without densities works from."""
        self._initial = [float(one) for one in numbers]

    def GetInitialNumbersOfSpecies(self) -> list[float]:
        return list(self._initial)

    # -- the control plots ---------------------------------------------------------------

    def SetNX(self, bins: Any) -> None:
        """How many bins the control plots along x take."""
        self._nx = int(bins)

    def GetNX(self) -> int:
        return self._nx

    def SetNY(self, bins: Any) -> None:
        self._ny = int(bins)

    def GetNY(self) -> int:
        return self._ny

    def RefillHist(self) -> bool:
        """Empty every control plot and fill it again from the weights as they now stand."""
        self._hists = {}
        self.FillSWeightsHists()
        self.FillXvarHists()
        return True

    def FillSWeightsHists(self) -> bool:
        """One histogram per species, over the events, holding that species' weights."""
        made = []
        for index, species in enumerate(self._species):
            histogram = self.histogram(f"sWeight_{species}", f"sWeight of {species}", 100, -2, 2)
            for weight in self._weights[:, index]:
                histogram.Fill(float(weight))
            made.append(histogram)
        self._hists["sweights"] = made
        return True

    def GetSWeightsHists(self) -> list[Any]:
        """The per-species weight histograms, made on first ask."""
        if "sweights" not in self._hists:
            self.FillSWeightsHists()
        return self._hists["sweights"]

    def GetSWeightsHist(self, species: Any = 0) -> Any:
        """One species' weight histogram."""
        return self.GetSWeightsHists()[self._column(species)]

    def FillXvarHists(self) -> bool:
        """The x variables' distributions, one per species, weighted by that species' weight."""
        self._hists["xvar"] = self._filled("xvar", self._x_values())
        return True

    def GetXvarHists(self) -> list[Any]:
        if "xvar" not in self._hists:
            self.FillXvarHists()
        return self._hists["xvar"]

    def GetXvarHist(self, species: Any = 0) -> Any:
        return self.GetXvarHists()[self._column(species)]

    def FillYvarHists(self) -> bool:
        """The y variables' distributions: what a fit of sidebands would separate on."""
        self._hists["yvar"] = self._filled("yvar", self._y_values())
        return True

    def GetYvarHists(self) -> list[Any]:
        if "yvar" not in self._hists:
            self.FillYvarHists()
        return self._hists["yvar"]

    def GetYvarHist(self, species: Any = 0) -> Any:
        return self.GetYvarHists()[self._column(species)]

    def FillYpdfHists(self) -> bool:
        """Each species' density at every event - the shapes the weights were made from."""
        events = self._values()
        shapes = [[self._density(pdf, event) for event in events] for pdf in self._pdfs]
        self._hists["ypdf"] = self._filled("ypdf", shapes)
        return True

    def GetYpdfHists(self) -> list[Any]:
        if "ypdf" not in self._hists:
            self.FillYpdfHists()
        return self._hists["ypdf"]

    def GetYpdfHist(self, species: Any = 0) -> Any:
        return self.GetYpdfHists()[self._column(species)]

    def _x_values(self) -> list[list[float]]:
        """The first variable of every event, once per event - the control plot's x."""
        values = self._values()
        name = next(iter(values[0]))
        return [[event[name] for event in values]]

    def _y_values(self) -> list[list[float]]:
        """The second variable, where the dataset has one, and the first otherwise."""
        values = self._values()
        names = list(values[0])
        name = names[1] if len(names) > 1 else names[0]
        return [[event[name] for event in values]]

    def _filled(self, prefix: str, series: list[list[float]]) -> list[Any]:
        """One histogram per species: ``series`` is a value list per density, or one list."""
        made = []
        for index, species in enumerate(self._species):
            values = series[index] if index < len(series) and len(series) == len(self._species) \
                else series[0]  # fmt: skip
            low, high = (min(values), max(values)) if values else (0.0, 1.0)
            high = high if high > low else low + 1.0
            histogram = self.histogram(f"{prefix}_{species}", f"{prefix} of {species}",
                                       self._nx, low, high)  # fmt: skip
            for event, value in enumerate(values):
                histogram.Fill(float(value), float(self._weights[event][index])
                               if self._weights.size else 1.0)  # fmt: skip
            made.append(histogram)
        return made

    # -- the dataset a plot is made from -------------------------------------------------

    def SetTree(self, name: Any) -> None:
        """The name of the tree a macro would read the events out of."""
        self._tree_name = str(name)

    def GetTreeName(self) -> str:
        return self._tree_name

    def SetTreeSelection(self, selection: Any) -> None:
        self._tree_selection = str(selection)

    def GetTreeSelection(self) -> str:
        return self._tree_selection

    def GetTreeExpression(self) -> str:
        """The expression a tree would be read with: the selection, as a macro writes it."""
        return self._tree_expression or self._tree_selection

    def SetTreeExpression(self, expression: Any) -> None:
        self._tree_expression = str(expression)

    # -- what every ROOT object answers --------------------------------------------------

    def ClassName(self) -> str:
        """ROOT's ``ClassName``: the class a macro sees, which its ``Class()`` reports."""
        return self.classname

    def InheritsFrom(self, other: Any) -> bool:
        """Whether this object is one of ``other``'s, as ROOT's class hierarchy asks."""
        return str(other) in (self.classname, "TObject")

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._title

    def Print(self, option: str = "") -> None:
        """ROOT's one-line summary: how many events, how many species, and their yields."""
        for index, species in enumerate(self._species):
            print(f"{self._name}: {species} yield {self._weights[:, index].sum():.6g}")

    def __repr__(self) -> str:
        return f"<TSPlot {self._name} {self.GetNevents()} events, {self.GetNspecies()} species>"
