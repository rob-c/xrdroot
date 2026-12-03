"""``TTreeViewer``: ROOT's own name for the spreadsheet over a tree.

ROOT spells this class ``TTreeViewer`` and reaches it as ``tree->StartViewer()``;
both are here, over the engine in :mod:`xrdroot.treeview`. The pyroot tree is
unwrapped through its ``_xrd``, so the viewer a macro opens is the same object a
Python session opens, with the same columns, pages, plots and cuts.

The one thing a pyroot session has that the engine's viewer cannot know of is a
``TCutG`` kept in ``gROOT``'s list of specials: ROOT's viewer reads a cut's name
in its cut box exactly as ``TTree::Draw`` reads it, because both ask
``TTreeFormula``. So every selection the engine's viewer compiles is handed the
names a selection may be written with - the tree's aliases and the session's
graphical cuts, see :mod:`~xrdroot.pyroot.trees.cuts`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ...scan import scan
from ...treedraw import draw
from ...treeview import TTreeViewer as _Spreadsheet
from ...treeview import _asked

__all__ = ["TTreeViewer"]


class _CutTree:
    """A tree whose selections are compiled with the names a session makes selectable.

    The engine's viewer binds a selection at three calls - ``arrays``, ``scan`` and
    ``draw`` - and only the first of them takes an alias mapping of its own; this wraps
    that one, so that the page, the printed table and the plots all read a graphical
    cut's name, and is the tree itself in every other respect.
    """

    def __init__(self, tree: Any, aliases: Any) -> None:
        self._tree = tree
        self._aliases = aliases

    def arrays(self, *args: Any, **kwargs: Any) -> Any:
        kwargs.setdefault("aliases", self._aliases())
        return self._tree.arrays(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._tree, name)

    def __contains__(self, name: object) -> bool:
        return name in self._tree

    def __getitem__(self, name: Any) -> Any:
        return self._tree[name]

    def __len__(self) -> int:
        return len(self._tree)


class TTreeViewer(_Spreadsheet):
    """``TTreeViewer(tree)``: the tree as a spreadsheet — browse, page, plot, cut.

    >>> viewer = TTreeViewer(tree)                  # doctest: +SKIP
    >>> viewer[0:50]                                # the first page of rows
    >>> viewer.plot("mu_pt")                        # the histogram of one gesture
    >>> viewer.cut = "nmuon >= 2"                   # the page and the plot both answer
    >>> viewer.cut = "cutg1"                        # a polygon dragged on a plot
    """

    classname = "TTreeViewer"

    def __init__(self, source: Any) -> None:
        super().__init__(source)
        ask = getattr(source, "_selection_aliases", None)
        #: The names a selection may be written with, asked afresh each time: a cut
        #: replaced, added or renamed is read as it stands then, as ROOT reads it.
        self._selection_names = ask if callable(ask) else None
        if self._selection_names is not None:
            self.tree = _CutTree(self.tree, self._selection_names)

    def _aliases(self) -> Mapping[str, str] | None:
        """A selection's names: the tree's own aliases and the session's graphical cuts."""
        if self._selection_names is None:
            return None
        found: Mapping[str, str] | None = self._selection_names()
        return found

    def text(self, columns: Any = "*", first: int = 0, entries: int | None = None) -> str:
        """The page as ``TTree::Scan`` prints it, the cut applied — a cut's name among them."""
        return scan(
            self.tree,
            str(columns),
            self.cut,
            first_entry=int(first),
            entries=entries,
            aliases=self._aliases(),
        )

    def _draw(
        self,
        expression: str,
        selection: str,
        option: str = "",
        bins: Any = None,
        low: Any = None,
        high: Any = None,
    ) -> Any:
        """One draw at the engine's own verb, its selection compiled with the session's cuts."""
        return draw(
            self.tree,
            str(expression),
            str(selection),
            str(option),
            bins=_asked(bins, low, high),
            aliases=self._aliases(),
        )
