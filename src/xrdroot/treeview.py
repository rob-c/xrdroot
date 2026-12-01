"""``TTreeViewer``: the spreadsheet over a tree, the way Excel is over a csv file.

Opening a csv in a text editor shows its bytes; opening it in a spreadsheet shows its
*data* — a grid to scroll, a chart a gesture away, a filter typed rather than coded.
This module is that for a ``TTree``: the columns with their types and shapes, a page of
rows over a window, one live cut that reaches the page and the plots together, and plots
that are ``TTree::Draw``'s own bookings.

The viewer owns no reading, cutting or drawing. A page is :meth:`xrdroot.tree.TTree.arrays`
over a window, a plot is :func:`xrdroot.treedraw.draw`, a cut is the expression string
both of them already take — so what a user finds in the viewer survives into the analysis
unchanged: the cut typed at the grid is the first line of the real code.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from .errors import UnsupportedFeatureError
from .scan import scan
from .treedraw import draw

__all__ = ["Column", "TTreeViewer"]


class Column(NamedTuple):
    """One column of the tree, as the viewer lists it.

    ``type`` is the Python typename the branch declares; ``jagged`` says the column
    holds a variable-length array per entry; ``group`` is the split object the column
    belongs to, or ``None`` for a plain column.
    """

    name: str
    type: str
    jagged: bool
    group: str | None


def _engine(source: Any) -> Any:
    """The tree itself, whether handed a pyroot one (its engine under ``_xrd``) or an engine one."""
    held = getattr(source, "_xrd", source)
    if not hasattr(held, "arrays"):
        raise UnsupportedFeatureError(
            f"a TTreeViewer shows a tree's columns, and a {type(source).__name__} has none; "
            "open a file and pass f['tree'], or the tree itself"
        )
    return held


def _owner(name: str, groups: list[str]) -> str | None:
    """The split object a column belongs to, by its prefix: ``muons.pt`` belongs to ``muons``."""
    for group in groups:
        if name.startswith(group + "."):
            return group
    return None


class TTreeViewer:
    """The spreadsheet over ``source``: browse it, page it, plot it, cut it — with no code.

    >>> viewer = TTreeViewer(f["events"])              # doctest: +SKIP
    >>> viewer.columns()                               # names, types, shapes
    >>> viewer[1000:1050]                              # one page of rows
    >>> viewer.plot("mu_pt")                           # a histogram, one gesture
    >>> viewer.cut = "nmuon >= 2"                      # the page and the plot both answer

    ``cut`` is the one live expression, and it is the grammar ``TTree::Draw`` and
    ``RDataFrame::Filter`` already read, so nothing learned at the grid is lost when
    the question becomes an analysis.
    """

    classname = "TTreeViewer"

    def __init__(self, source: Any) -> None:
        self.tree = _engine(source)
        #: The one live cut expression; empty answers every entry.
        self.cut = ""
        #: Cuts kept by name, for the analysis to ask for back.
        self.named_cuts: dict[str, str] = {}

    # -- the schema: what the tree holds ---------------------------------------------

    @property
    def entries(self) -> int:
        """How many entries the tree holds, which is the grid's full height."""
        return int(self.tree.num_entries)

    def columns(self) -> list[Column]:
        """Every column this reader can decode, with its type, its shape and its split object."""
        types = self.tree.typenames()
        groups = self.tree.groups()
        return [
            Column(name, types.get(name, "?"), bool(self.tree.branches[name].is_jagged),
                   _owner(name, groups))
            for name in self.tree.readable()
        ]

    def unreadable(self) -> dict[str, str]:
        """The columns this reader cannot decode, each with its reason — never quietly missing."""
        return dict(getattr(self.tree, "unreadable", {}))

    def __repr__(self) -> str:
        rows = [f"{column.name:<24} {column.type:<12}{'variable' if column.jagged else ''}".rstrip()
                for column in self.columns()]
        head = f"<TTreeViewer: {self.entries} entries, {len(rows)} columns"
        head += f", cut {self.cut!r}>" if self.cut else ">"
        return "\n".join([head, *rows])

    # -- the grid: pages of rows over a window ----------------------------------------

    def page(self, start: int = 0, stop: int | None = None, columns: Any = None) -> dict[str, Any]:
        """Rows ``[start, stop)`` of the visible columns, as a dict of arrays, the cut applied.

        ``columns`` is a list of names, or one ``"a:b"`` string as ROOT spells it; with
        none, every column this reader can decode. With a cut live, the page holds the
        entries in the window that pass it — the grid and the plots cannot disagree.
        """
        if isinstance(columns, str):
            columns = columns.split(":")
        begin = max(int(start), 0)
        end = self.entries if stop is None else min(int(stop), self.entries)
        return dict(self.tree.arrays(columns, begin, end, cut=self.cut or None))

    def __getitem__(self, what: Any) -> Any:
        """One page of rows, Excel-style: ``viewer[10:20]`` is twenty rows, ``viewer[5]`` one."""
        if isinstance(what, slice):
            return self.page(what.start or 0, what.stop)
        row = self.page(int(what), int(what) + 1)
        return {name: value[0] for name, value in row.items()}

    def __len__(self) -> int:
        """The tree's entries — the grid's full height, whatever the cut leaves."""
        return self.entries

    def text(self, columns: Any = "*", first: int = 0, entries: int | None = None) -> str:
        """The page as ``TTree::Scan`` prints it, the cut applied.

        The batch tool and the viewer agree because there is one table: this is
        :func:`xrdroot.scan` over the same window and the same live cut.
        """
        return scan(self.tree, str(columns), self.cut, first_entry=int(first), entries=entries)

    # -- the plots and the cuts --------------------------------------------------------

    def plot(self, expression: str, cut: str | None = None, option: str = "") -> Any:
        """``expression`` drawn as ``TTree::Draw`` books it: a histogram of one column, a
        scatter of ``"y:x"``, a profile of ``"y:x"`` with PROF — the viewer's one gesture,
        on the cut that is live unless another is given."""
        return draw(self.tree, str(expression),
                    self.cut if cut is None else str(cut), str(option))

    def add_cut(self, name: str, expression: str) -> TTreeViewer:
        """Keep a cut by name and make it the live one — the analysis can ask for it back."""
        self.named_cuts[str(name)] = str(expression)
        self.cut = str(expression)
        return self
