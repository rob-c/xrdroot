"""``TSPlot``: every event's share of each species, from the species' shapes.

The sPlot technique (Pivk and Le Diberder) asks the densities how much an event looks like
each species, and turns that into a weight per event and per species by inverting the
matrix of their overlaps: given species ``j`` with density ``f_j(x_i)`` at event ``i``,

    V_jk = sum_i f_j(x_i) f_k(x_i),        s_j(i) = sum_k (V^-1)_jk f_k(x_i) / sum_kl (V^-1)_kl.

The weights are what an analysis plots histograms with once the data are a mixture, which is
why they travel with the dataset rather than with the fit: ``TSPlot`` keeps one per event and
species, and answers yields as the sum of the weights of that species.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..errors import UnsupportedFeatureError

__all__ = ["TSPlot"]

#: The precision below which a species' overlap matrix counts as singular - two densities that
#: are the same shape give no way of telling their events apart, and ROOT says so too.
SINGULAR = 1e-12


class TSPlot:
    """``TSPlot``: the sWeights of a dataset for the species its densities describe."""

    classname = "TSPlot"
    CLASS_TITLE = "sPlot"

    def __init__(self, name: Any = "", title: Any = "", data: Any = None,
                 pdfs: Any = (), species: Any = ()) -> None:  # fmt: skip
        self._name = str(name)
        self._title = str(title)
        self._data = data
        self._pdfs = list(pdfs)
        self._species = [str(one) if isinstance(one, str) else str(one.GetName())
                         for one in species]  # fmt: skip
        self._weights = self._computed()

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
        """Every event as the values of the observables the densities are functions of."""
        events = []
        for index in range(int(self._data.numEntries())):
            events.append({str(one.GetName()): float(one.getVal())
                           for one in self._data.get(index)})  # fmt: skip
        return events

    def _density(self, pdf: Any, event: dict[str, float]) -> float:
        """One density at one event: the observables held at the event's values, then read."""
        for observable in pdf.getObservables(self._data):
            observable.setVal(event[str(observable.GetName())])
        return float(pdf.getVal())

    def GetNSpecies(self) -> int:
        return len(self._species)

    def GetNEvents(self) -> int:
        return int(self._weights.shape[0])

    def GetSWeight(self, event: int, species: Any) -> float:
        """One event's weight for one species, by name or by the order the species were given."""
        column = (self._species.index(str(species)) if isinstance(species, str)
                  else int(species))
        return float(self._weights[int(event)][column])

    def GetSWeights(self) -> list[list[float]]:
        """Every weight, as rows of events and columns of species."""
        return [[float(value) for value in row] for row in self._weights]

    def GetYieldFromSWeight(self, species: Any) -> float:
        """The species' yield: the sum of its weights over the events."""
        column = (self._species.index(str(species)) if isinstance(species, str)
                  else int(species))
        return float(self._weights[:, column].sum())

    def GetYieldError(self, species: Any) -> float:
        """The yield's error, from the weights themselves - the sum of their squares."""
        column = (self._species.index(str(species)) if isinstance(species, str)
                  else int(species))
        return float(np.sqrt((self._weights[:, column] ** 2).sum()))

    def GetSWeightError(self, event: int, species: Any) -> float:
        """One weight's error: it is a coefficient of the fit, so it is known exactly here."""
        self.GetSWeight(event, species)
        return 0.0

    def GetSpecies(self) -> list[str]:
        return list(self._species)

    def IsValid(self) -> bool:
        """Whether weights were made at all; a tool built without them refuses at construction."""
        return bool(self._weights.size > 0)

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._title

    def Print(self, option: str = "") -> None:
        """ROOT's one-line summary: how many events, how many species, and their yields."""
        for index, species in enumerate(self._species):
            print(f"{self._name}: {species} yield {self._weights[:, index].sum():.6g}")

    def __repr__(self) -> str:
        return f"<TSPlot {self._name} {self.GetNEvents()} events, {self.GetNSpecies()} species>"
