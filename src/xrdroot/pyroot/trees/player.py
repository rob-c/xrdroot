"""``Draw``, ``Scan``, ``Print`` and ``Show``: ROOT's ``TTreePlayer``, over xrdroot's.

``Draw`` and ``Scan`` are :meth:`xrdroot.TTree.draw` and ``scan`` with
ROOT's arguments - ``varexp, selection, option, nentries, firstentry`` - and
ROOT's return value, the number of entries (or fills) selected. What ``Draw``
fills is put in ``gDirectory`` under its name (``htemp`` unless ``>>name``
says otherwise), handed to the current pad unless the option says ``goff``,
and a ``varexp`` of ``>>name`` alone fills an entry list with the entries
the selection keeps, as ``TTree::Draw(">>elist", cut, "entrylist")`` does.
"""

from __future__ import annotations

import fnmatch
import re
import sys
from typing import Any

import numpy as np

from ...drawspec import split_names
from ...errors import UnsupportedFeatureError
from ...jagged import Jagged
from ...limits import DBL_MAX
from ._base import hooks
from .friends import _Friends
from .printing import element_lines, show_lines, tree_lines

__all__ = ["_Player", "MAX_ENTRIES"]

#: ``TTree::kMaxEntries``: the ``nentries`` that means all of them.
MAX_ENTRIES = 1_000_000_000_000_000_000
#: The settings ``Scan``'s option can carry: ROOT lowercases the option and reads each
#: ``name=value`` out of it, ``col=`` being the ``printf`` conversions one per column.
SCAN_OPTIONS = re.compile(r"(colsize|precision)=(\d+)")
SCAN_COLUMNS = re.compile(r"col=([0-9a-z#.:]*)")


def _count(nentries: int) -> int | None:
    return None if nentries >= MAX_ENTRIES or nentries < 0 else int(nentries)


def _scan_settings(option: str) -> tuple[dict[str, int], list[str] | None]:
    """``colsize=``, ``precision=`` and ``col=`` as ``TTreePlayer::Scan`` reads them."""
    lowered = str(option or "").lower()
    found = dict(SCAN_OPTIONS.findall(lowered))
    columns = SCAN_COLUMNS.search(lowered)
    conversions = None if columns is None else columns.group(1).split(":")
    return {key: int(value) for key, value in found.items()}, conversions


def _entries_before(varexp: str, registry: Any) -> float:
    """The entries of the histogram ``>>name`` fills, if it is there already - to count fills by."""
    from ...drawspec import target

    name = target(varexp).name
    held = registry.get(name) if name is not None else None
    return float(getattr(held, "entries", 0.0))


class _Player(_Friends):
    """What a tree draws, scans and prints."""

    def _view(self) -> Any:
        """What is drawn and scanned: every entry, or the ones the entry list names."""
        backing = self._backing()
        if self._entry_list is None:
            return backing
        from .copying import subset

        return subset(backing, self._entry_list._entries(), self._name or "tree")

    def Draw(  # type: ignore[override]  # TTree::Draw takes a tree's arguments, not TObject's
        self,
        varexp: str,
        selection: str = "",
        option: str = "",
        nentries: int = MAX_ENTRIES,
        firstentry: int = 0,
    ) -> int:
        """``TTree::Draw``: fill a histogram, profile or graph; how many were selected."""
        text = str(varexp).strip()
        selection, option = str(selection or ""), str(option or "")
        special = self._special_draw(text, selection, option, nentries, int(firstentry))
        if special is not None:
            return special
        from . import scatter

        if scatter.wanted(text, option):
            selected = scatter.draw(
                self, text, selection, option, _count(nentries), int(firstentry)
            )
            if selected is not None:
                return selected
        registry = hooks.registry()
        before = _entries_before(text, registry)
        made = self._view().draw(
            text,
            selection,
            option,
            entries=_count(nentries),
            first_entry=int(firstentry),
            histograms=registry,
            aliases=self._selection_aliases(),
            weight=None if self._weight == 1 else self._weight,
            estimate=self._estimate,
        )
        if "goff" not in option.lower():
            hooks.draw(hooks.wrap(made), option)
        self._draw_histogram = hooks.wrap(made)
        self._drawn: Any = (text, selection, _count(nentries), int(firstentry))
        return int(getattr(made, "selected", made.entries - before))

    def _special_draw(
        self, text: str, selection: str, option: str, nentries: int, firstentry: int
    ) -> int | None:
        """``Draw(">>list")``, and ``Draw("hpx.GetRMS()")`` of methods of whole objects;
        ``None`` for any other expression."""
        if text.startswith(">>"):
            return self._draw_list(text[2:].strip(), selection, nentries, firstentry)
        if len(split_names(text.split(">>")[0])) > 3:
            return self._draw_values(text, selection, option, _count(nentries), firstentry)
        from .methods import method_draw

        return method_draw(self, text, selection, option, _count(nentries), firstentry)

    def _drawn_values(self, axis: int) -> Any:
        """The values the last ``Draw`` computed for its ``axis``-th expression, as ``GetV1``
        and its kin hand them back: one per entry the selection kept."""
        drawn = getattr(self, "_drawn", None) or []
        if isinstance(drawn, tuple):  # worked out the first time they are asked for
            drawn = self._drawn = self._evaluated(*drawn)
        return drawn[axis] if axis < len(drawn) else None

    def _evaluated(self, text: str, selection: str, count: int | None, first: int) -> list[Any]:
        """Each expression a ``Draw`` drew, for the rows its selection kept.

        The selection is asked for as well as the drawn expressions, and dropped again:
        a selection over a collection keeps *elements*, one per row the draw made, and
        a column that is one value per entry has to be repeated to those rows before it
        is the array ROOT hands back from ``GetV1`` and its kin.
        """
        parts = split_names(text.split(">>")[0])
        cut = selection or None
        batches = list(self._view().iterate(
            parts if cut is None else [*parts, cut], entry_start=first,
            entry_stop=_stop(first, count), cut=cut, aliases=self._selection_aliases(),
        ))  # fmt: skip
        widths = [_row_widths(batch) for batch in batches]
        return [_joined_values(batches, part, widths) for part in parts]

    def _draw_values(
        self, text: str, selection: str, option: str, count: int | None, first: int
    ) -> int:
        """A draw of more than three expressions: with ``goff``, each one's values for
        ``GetVal(i)``, and how many entries the selection kept - as ROOT keeps them; the
        pictures of so many variables at once, parallel coordinates and candles, are refused."""
        lowered = option.lower()
        if "goff" not in lowered:
            from ...errors import UnsupportedFeatureError

            drawn = (
                "parallel coordinates (TParallelCoord)"
                if "para" in lowered
                else ("candles of each variable" if "candle" in lowered else "a picture of them")
            )
            raise UnsupportedFeatureError(
                f"{text!r} draws more than three variables at once, and {drawn} is not drawn "
                f"here; draw with option goff and use GetVal(i), or draw them three at a time"
            )  # fmt: skip
        values = self._evaluated(text, selection, count, first)
        self._drawn = values
        return 0 if not values else len(values[0])

    def GetVal(self, index: int) -> Any:
        """``GetVal(i)``: the values the last ``Draw`` computed for its ``i``-th expression."""
        return self._drawn_values(int(index))

    def GetHistogram(self) -> Any:
        """The histogram booked by the last Draw, including a scatter's empty frame."""
        return getattr(self, "_draw_histogram", None)

    def GetV1(self) -> Any:
        return self._drawn_values(0)

    def GetV2(self) -> Any:
        return self._drawn_values(1)

    def GetV3(self) -> Any:
        return self._drawn_values(2)

    def GetV4(self) -> Any:
        return self._drawn_values(3)

    def GetSelectedRows(self) -> int:
        values = self._drawn_values(0)
        return 0 if values is None else len(values)

    def GetMinimum(self, columname: Any = "") -> float:
        """``TTree::GetMinimum``: the smallest value the leaf ``columname`` holds, over the tree.

        >>> t = TTree("t", ""); x = np.zeros(1); t.Branch("x", x, "x/D")   # doctest: +SKIP
        >>> t.GetMinimum("x")                                            # doctest: +SKIP
        """
        return self._extreme(str(columname), smallest=True)

    def GetMaximum(self, columname: Any = "") -> float:
        """``TTree::GetMaximum``: the largest value the leaf ``columname`` holds, over the tree."""
        return self._extreme(str(columname), smallest=False)

    def _extreme(self, columname: str, smallest: bool) -> float:
        """ROOT's ``GetMinimum`` and ``GetMaximum``, which read a leaf and nothing else.

        ROOT finds a *leaf* called ``columname`` - not an expression, and not the
        members of a split object - and answers 0 for a name it finds none of,
        which is what a typo looks like here too. It walks the entries the tree's
        own entry list selects, taking every element of a leaf that holds
        several, and compares strictly, so a NaN is never the answer it gives;
        with nothing read the answer stays at the largest or smallest double.
        """
        owner, leaf = self._leaf(columname)
        if leaf is None:
            return 0.0  # ROOT's GetLeaf finds no leaf, and its minimum is 0
        if leaf.text:
            raise UnsupportedFeatureError(
                f"{columname!r} holds text, and ROOT's GetMinimum reads a leaf's value as a "
                f"number; compare the strings in a selection, or read the column with "
                f"arrays() and pick the smallest of it yourself"
            )
        rows = None if self._entry_list is None else self._entry_list._entries()
        values = owner._backing().arrays([leaf.column], entries=rows)[leaf.column]
        numbers = np.asarray(getattr(values, "content", values), dtype=np.float64).ravel()
        numbers = numbers[~np.isnan(numbers)]
        if not len(numbers):
            return DBL_MAX if smallest else -DBL_MAX
        return float(numbers.min() if smallest else numbers.max())

    def _leaf(self, columname: str) -> tuple[Any, Any]:
        """The tree a leaf of that name belongs to, and the leaf.

        ROOT's ``GetLeaf`` looks through the tree and then through its friends, so a
        friend's ``y`` is an extreme of the tree it was added to, read at the same
        entry numbers.
        """
        for tree in (self, *[friend for _, friend in self._friends]):
            found = next((leaf for leaf in tree._leaves() if leaf.name == columname), None)
            if found is not None:
                return tree, found
        return None, None

    def _draw_list(self, name: str, selection: str, nentries: int, firstentry: int) -> int:
        """``Draw(">>elist", cut)``: the entries the cut keeps, as a ``TEntryList``."""
        from .entrylist import TEntryList

        adding = name.startswith("+")
        name = name.lstrip("+").strip()
        stop = None if _count(nentries) is None else firstentry + int(nentries)
        kept = [
            int(entry)
            for batch in self._view().iterate(
                ["Entry$"],
                entry_start=firstentry,
                entry_stop=stop,
                cut=selection or None,
                aliases=self._selection_aliases(),
            )
            for entry in batch["Entry$"]
        ]
        if self._entry_list is not None:
            kept = [int(self._entry_list.GetEntry(entry)) for entry in kept]
        registry = hooks.registry()
        found = registry.get(name) if adding else None
        made = found if isinstance(found, TEntryList) else TEntryList(name, selection)
        made._enter_many(kept, self)
        registry[name] = made
        return len(kept)

    def Scan(
        self,
        varexp: str = "",
        selection: str = "",
        option: str = "",
        nentries: int = MAX_ENTRIES,
        firstentry: int = 0,
    ) -> int:
        """``TTree::Scan``: print ROOT's table of values; how many entries it selected."""
        settings, conversions = _scan_settings(option)
        text = self._view().scan(
            str(varexp or ""),
            str(selection or ""),
            entries=_count(nentries),
            first_entry=int(firstentry),
            width=settings.get("colsize"),
            precision=settings.get("precision"),
            conversions=conversions,
            file=sys.stdout,
            aliases=self._selection_aliases(),
            on_error=_column_refused,
        )
        found = re.search(r"==> (\d+) selected", text)
        if found is not None:
            return int(found.group(1))
        return len({line.split("*")[1] for line in text.splitlines()[3:-1] if "*" in line})

    def Print(self, option: str = "") -> None:
        """``TTree::Print``: the tree, then every branch, in ROOT's table."""
        layout = self._layout()
        record, packed = self._record(layout)
        lines = tree_lines(
            self._name, self._title, self.GetEntries(), layout, self._tree_key, record, packed
        )
        wanted = str(option or "")
        pattern = wanted if wanted and wanted not in ("all", "toponly") else "*"
        count = 0
        for branch in layout:
            if fnmatch.fnmatchcase(branch.name, pattern):
                more, count = element_lines(branch, count)
                lines.extend(more)
            else:
                count += len(branch.walk())
        print("\n".join(lines))

    def Show(self, entry: int = -1, lenmax: int = 20) -> None:
        """``TTree::Show``: every leaf's values in one entry - the last read, unless told."""
        if entry != -1:
            self.GetEntry(int(entry))
        at = max(self._read_entry, 0)
        self._read_entry = at
        leaves = [
            (leaf, self._batch.value(leaf.column, at))
            for leaf in self._leaves()
            if self._active(leaf.column)
        ]
        print("\n".join(show_lines(at, leaves)))

    def SetAlias(self, alias: str, expression: str) -> bool:
        self._aliases[alias] = expression
        return True

    def GetAlias(self, alias: str) -> str | None:
        return self._aliases.get(alias)

    def SetWeight(self, weight: float = 1.0, option: str = "") -> None:
        self._weight = float(weight)

    def GetWeight(self) -> float:
        return self._weight

    def SetEstimate(self, estimate: int = 1_000_000) -> None:
        self._estimate = int(estimate) if estimate > 0 else self._estimate

    def GetEstimate(self) -> int:
        return self._estimate

    def SetScanField(self, count: int = 50) -> None:
        """How many rows ``Scan`` pauses after in ROOT; a script never waits here."""


def _column_refused(refused: Any, name: str) -> None:
    """A column ``Scan`` could not compile, in ROOT's words: ``TTreeFormula::Compile`` says
    so and the scan prints the column empty rather than stopping."""
    from .formula import refused_expression

    refused_expression(refused, name)


def _stop(first: int, count: int | None) -> int | None:
    return None if count is None else first + count


def _row_widths(batch: dict[str, Any]) -> np.ndarray[Any, Any] | None:
    """How many values each entry of one batch was drawn as, when its rows are not one apiece.

    A selection over a collection keeps *elements*: a cut written on a fixed-size array
    branch, or on ``3`` of ``jet_pt``, passes some elements of an entry and not others,
    and ROOT then draws one row for each element it passed. What comes back from the read
    is that many values per entry in the columns that loop, and one per entry in those
    that do not - so the columns have to be paired up before anything is handed back as
    ``GetV1`` and its kin. ``None`` is a batch of one value per entry, which is the usual
    shape and needs no pairing.
    """
    for value in batch.values():
        if isinstance(value, Jagged):
            return np.asarray(value.lengths(), dtype=np.int64)
    return None


def _flat(value: Any) -> np.ndarray[Any, Any]:
    """One batch's values for one expression, every row of them in one array."""
    if isinstance(value, Jagged):
        return np.asarray(value.flat, dtype=np.float64)
    return np.asarray(value, dtype=np.float64)


def _joined_values(
    batches: list[dict[str, Any]], part: str, widths: list[np.ndarray[Any, Any] | None]
) -> Any:
    """One expression's values from every batch, as one array of doubles, one value per row.

    A column that is one value per entry is repeated to the rows its entry was drawn as,
    so that a pair drawn from a cut over a collection lines up element for element, as
    ROOT's own ``GetV1`` and ``GetV2`` do; a column that already holds those rows is left
    as it is.
    """
    found = [_flat(batch[part]) for batch in batches]
    values = np.concatenate(found) if found else np.zeros(0)
    rows = [one for one in widths if one is not None]
    if rows and len(values) == sum(len(one) for one in rows):
        return np.repeat(values, np.concatenate(rows), axis=0)
    return values
