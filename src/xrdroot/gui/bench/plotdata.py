"""What the workbench's plot shows, as plain data any face can draw.

The workbench decides *what* is on the plot - the bars of a histogram, a fitted curve, the
shaded window of a side-band study, the drag selection - and a face decides only *how* to paint
it. Keeping that split as frozen dataclasses of NumPy arrays is what lets the Qt window and the
browser draw the same picture, and lets the workbench be tested without either.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np

#: How a set of bars is meant to read: the histogram being explored, the same before the
#: selection (drawn behind, lighter), or what a study subtracted.
BarsStyle = Literal["data", "before", "subtracted"]

#: How a shaded band is meant to read: the drag selection, a side-band study's signal window,
#: or one of its side bands.
BandStyle = Literal["selection", "window", "sideband"]


@dataclass(frozen=True)
class Bars:
    """One binned distribution: ``len(edges) == len(values) + 1``, errors per bin."""

    edges: np.ndarray
    values: np.ndarray
    errors: np.ndarray
    label: str
    style: BarsStyle = "data"


@dataclass(frozen=True)
class Curve:
    """A function drawn over the bars, sampled densely enough to look smooth: a fitted peak,
    or a side-band study's background."""

    x: np.ndarray
    y: np.ndarray
    label: str


@dataclass(frozen=True)
class Band:
    """A shaded range of the horizontal axis, ``[low, high)``."""

    low: float
    high: float
    style: BandStyle = "selection"


@dataclass(frozen=True)
class Cells:
    """A two-dimensional histogram as a heat map: ``values[i, j]`` is the cell between
    ``x_edges[i:i + 2]`` and ``y_edges[j:j + 2]``."""

    x_edges: np.ndarray
    y_edges: np.ndarray
    values: np.ndarray


@dataclass(frozen=True)
class PlotData:
    """Everything one plot shows. ``cells`` is set for a 2-D expression (and ``bars`` is then
    empty); an empty plot - nothing open yet, or an expression that refused - has neither and
    says why in ``message``."""

    title: str = ""
    x_label: str = ""
    y_label: str = "entries"
    bars: tuple[Bars, ...] = ()
    curves: tuple[Curve, ...] = ()
    bands: tuple[Band, ...] = ()
    cells: Cells | None = None
    log_y: bool = False
    message: str = ""
    #: The entries the plotted selection kept, for the plot's own corner label.
    entries: int = 0
    #: Labels drawn in the plot's corner, ``(name, value)``: a fit's mean and sigma, a side
    #: band's signal - what a reader wants without opening the study panel.
    notes: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    @property
    def empty(self) -> bool:
        """Nothing to draw: the face shows ``message`` instead."""
        return not self.bars and self.cells is None
