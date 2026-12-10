"""``HistoND`` and ``HistoNSparseD``: a frame's histograms of many axes, as ROOT books them.

ROOT's model is a ``THnDModel``: the arguments of ``THnD``'s constructor, which make the
histogram as they would anywhere - its axes titled from ``"title;x;y"`` - or a ``THnD``
already made, of which the model keeps the name, the title and the bins, and so not the
titles of its axes. xrdroot's frame takes a histogram already booked
(:meth:`xrdroot.rdf.RDataFrame.HistoND`), so either is made one here; and a weight's column
given the old way - last in the list of columns - is warned of as ROOT warns of it.
"""

from __future__ import annotations

from typing import Any

from ...ndhist import NDHistogram
from ...rdf.models import many_axes
from ..core.messages import muffled
from ..core.ndhists import THnD
from ..core.sparse import THnSparseD

__all__ = ["book"]

#: The class whose constructor each method's model has the arguments of.
CLASSES = {"HistoND": THnD, "HistoNSparseD": THnSparseD}

#: ROOT's warning of a weight given as one column more than the histogram has axes.
DEPRECATED = (
    "Passing the column with the weights as the last column in the list is deprecated. "
    "Instead, pass it as a separate argument, e.g. '{}(model, cols, weightCol)'."
)


def book(inner: Any, what: str, model: Any, columnList: Any, wName: Any = "") -> Any:
    """``inner``'s ``HistoND`` or ``HistoNSparseD`` - ``what`` says which - of ROOT's
    arguments: the model a histogram, or what its constructor takes."""
    if isinstance(model, NDHistogram):
        booked = many_axes(model, what, titled=False)
    else:
        booked = CLASSES[what](*model)._xrd
    columns = [str(each) for each in columnList]
    if not wName and len(columns) == booked.dimensions + 1:
        muffled("Warning", what, DEPRECATED.format(what))
    return getattr(inner, what)(booked, columns, str(wName) or None)
