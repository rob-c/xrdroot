"""``TTreeViewer``: ROOT's own name for the spreadsheet over a tree.

ROOT spells this class ``TTreeViewer`` and reaches it as ``tree->StartViewer()``;
both are here, over the engine in :mod:`xrdroot.treeview`. The subclass adds
nothing — the pyroot tree is unwrapped through its ``_xrd`` — so the viewer a
macro opens is the same object a Python session opens, with the same columns,
pages, plots and cuts.
"""

from __future__ import annotations

from ...treeview import TTreeViewer as _Spreadsheet

__all__ = ["TTreeViewer"]


class TTreeViewer(_Spreadsheet):
    """``TTreeViewer(tree)``: the tree as a spreadsheet — browse, page, plot, cut.

    >>> viewer = TTreeViewer(tree)                  # doctest: +SKIP
    >>> viewer[0:50]                                # the first page of rows
    >>> viewer.plot("mu_pt")                        # the histogram of one gesture
    >>> viewer.cut = "nmuon >= 2"                   # the page and the plot both answer
    """

    classname = "TTreeViewer"
