"""What a gesture answers from: values read once, and each cut's answer kept as a mask.

A picture of ten million entries is a pass over the file every time it is painted, and a window
paints for reasons that are not reads: a cut switched off, a number in a cut changed, another
chart, a region dragged across the picture. So the values an expression holds are read **once per
tree and kept with no cut applied to them**, and a cut's answer is kept as a boolean mask over the
entries. Everything the window shows is then an answer over those two things:

- the picture under the live cut is the values the mask keeps, binned as the engine bins them -
  the same booking, the same flow bins, the same moments, because it is the engine's own filling
  that is handed the arrays rather than a second implementation of its rules;
- the outline before the cut is the same column binned with no mask at all;
- the statistics are the mean and deviation of the masked values, which is what the reader was
  shown before any of this was kept;
- a cut's row count, N-1, and the region line's count are a count of a mask or of an anded pair of
  them, which is why a drag is answered while the mouse is still moving.

The values of an expression are the shape the tree's own reader gives them: one number per entry,
or - for a branch of a collection such as a list of jets - one number per element, with the
offsets that say where each entry's run begins. A mask is over *entries*, so an entry that passes
repeats its answer for every element it holds, exactly as ``TTree::Draw`` pairs a cut with the
collection it loops over.

What is kept is bounded. A column of ten million doubles is eighty megabytes and a mask of them is
ten, so a session that kept every branch it ever plotted would end up holding the file. Instead one
gibibyte is the whole of the memory - :data:`BUDGET` - and the least recently used column or mask
goes when the next does not fit. A column that does not fit on its own is not kept at all, and the
gesture that wanted it is answered by the engine instead: slower, and never wrong.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar, cast

import numpy as np

from ...booking import histogram_members, profile_members
from ...errors import UnsupportedFeatureError
from ...formula import compile_formula
from ...formula.ops import truth
from ...formula.select import TreeNames
from ...formula.together import evaluate_together
from ...hist import Histogram
from ...jagged import Jagged
from ...treedraw import (
    ESTIMATE,
    DrawnHistogram,
    DrawnProfile,
    Filling,
    axes_for,
    is_integer,
    plan,
)

__all__ = ["BUDGET", "SLICE", "Column", "Held", "Mask", "histogram", "keepable"]

#: What may be held: a column of values or a cut's mask, each of which the budget is spent on.
_Held = TypeVar("_Held", "Column", "Mask")

#: The memory a session may spend on kept values and masks, in bytes: one gibibyte. A column of
#: ten million doubles is eighty megabytes, so this is a dozen of them - more branches than a
#: picture of one tree ever shows at once, and a ceiling on what a long session can grow to.
BUDGET = 1 << 30

#: How many entries one chunk of a read covers: the first slice, and every chunk after it. A
#: picture drawn from the first chunk answers in under a second on a file behind an XRootD door,
#: and two hundred thousand entries fill a hundred bins well enough to see a peak arrive.
SLICE = 200_000

#: How many entries one call of the engine's own ``Fill`` is given. A whole column is one array
#: per axis going in and nine more coming out of ``TH1::Fill`` - ninety bytes an entry - so a
#: picture is filled a slice at a time and what it costs is the slice's, whatever the tree's length.
FEED = 1 << 18

#: How many entries of a mask are read at once when a page of rows asks which ones pass: a
#: window of the mask is a hundred kilobytes, and the alternative is an index of every entry.
WINDOW = 1 << 17

#: The declared types of the branches whose values are numbers: the ones a kept column can hold
#: and hand back to a formula exactly as the tree read them.
NUMBERS = ("float", "int", "uint", "bool")

#: What a compile of a cut may raise on its way to being refused: a name the tree does not hold,
#: a formula the language does not read, a polygon whose name nothing stands for.
_MISTAKES = (KeyError, ValueError, TypeError, UnsupportedFeatureError)


@dataclass(frozen=True)
class Column:
    """One expression's values over the entries read so far, with no cut applied to them.

    ``content`` is one value per entry, or one per element when the expression loops over a
    collection - ``jet_pt`` on a file that holds a list of jets per event - with ``offsets``
    saying where each entry's run of values begins. ``rows`` is how many entries of the tree the
    column covers: the whole tree once a read has finished, fewer while one is still coming in,
    which is what makes a first slice a picture rather than a promise.
    """

    content: np.ndarray[Any, Any]
    offsets: np.ndarray[Any, Any] | None = None
    rows: int = 0

    @classmethod
    def of(cls, values: Any, rows: int) -> Column:
        """One chunk of a read as a column: an array of values, or the rows of a collection.

        The values are kept at the width the tree stored them in - four bytes for a ``float32``
        branch, one for a ``bool`` - because that is what a column of ten million entries costs
        and what the budget is spent on. Widening a ``float32`` on arrival is eight bytes an entry
        for a number the file wrote in four; where an answer needs doubles, the sum over them is
        taken in doubles rather than the values being kept as ones.
        """
        if isinstance(values, Jagged):
            offsets = np.asarray(values.offsets, dtype=np.int64)
            return cls(_stored(values.content), offsets - offsets[0], int(rows))
        return cls(_stored(values), None, int(rows))

    @property
    def loops(self) -> bool:
        """Whether the values are the elements of a collection rather than one per entry."""
        return self.offsets is not None

    @property
    def nbytes(self) -> int:
        """How much memory this column takes, which is what the budget is spent on.

        A column read a chunk at a time is a window onto the buffer the whole read was given, so
        what it costs is the buffer's size and not the part of it filled so far: the budget is a
        promise about what the session holds, and the session holds the buffer.
        """
        offsets = 0 if self.offsets is None else _allocated(self.offsets)
        return _allocated(self.content) + offsets

    def lengths(self) -> np.ndarray[Any, Any]:
        """How many values each entry contributes: one for a column of one number per entry."""
        if self.offsets is None:
            return np.ones(self.rows, dtype=np.int64)
        return np.diff(self.offsets)

    def shaped(self) -> Any:
        """The values as the formula machinery reads them from the tree: rows, or one per entry."""
        return self.content if self.offsets is None else Jagged(self.content, self.offsets)

    def take(self, passing: Any) -> np.ndarray[Any, Any]:
        """The values of the entries ``passing`` keeps, which is what a picture is binned from.

        A mask is over entries, so an entry of a collection carries its answer to every one of
        its elements: repeating it is what makes a cut on one branch pair with a list of jets on
        another exactly as the engine's own loop pairs them.
        """
        if passing is None:
            return self.content
        return self.slice(0, self.rows, passing)

    def slice(self, low: int, high: int, passing: Any = None) -> np.ndarray[Any, Any]:
        """Entries ``low`` up to ``high`` as the fills take them, under a mask over the entries.

        A picture is binned a slice at a time, so the values a cut keeps are copied a slice at a
        time as well: the mask repeated over a collection's elements is one array per entry and
        the values another, and neither of them needs to be the whole column's length.
        """
        if self.offsets is None:
            part = self.content[low:high]
            return part if passing is None else part[_kept_of(passing, low, high)]
        part = self.content[int(self.offsets[low]) : int(self.offsets[high])]
        if passing is None:
            return part
        runs = np.diff(self.offsets[low : high + 1])
        return part[np.repeat(_kept_of(passing, low, high), runs)]

    def count(self, passing: Any = None) -> int:
        """How many fills these values make: one per entry, or one per element of a collection.

        A picture of two expressions pairs their fills, which is why the number the two have to
        agree on is this one and not the entries they were read for. With no cut the answer is
        where the last entry's run ends, which is two numbers of the offset table and not a
        difference over all of it: a difference of a column of seventy million entries is half a
        gigabyte of ``int64`` for a count that is one number, and a picture asks for it.
        """
        if self.offsets is None:
            if passing is None:
                return self.rows
            return int(np.count_nonzero(_kept_of(passing, 0, self.rows)))
        if passing is None:
            return int(self.offsets[self.rows]) - int(self.offsets[0])
        runs = np.diff(self.offsets[: self.rows + 1])
        return int(runs[_kept_of(passing, 0, self.rows)].sum())

    def grown(self, values: Any) -> Column:
        """This column with the next chunk of a read added to it, offsets shifted into place."""
        more = Column.of(values, len(values))
        if more.offsets is None and self.offsets is None:
            return Column(np.concatenate((self.content, more.content)), None,
                          self.rows + more.rows)  # fmt: skip
        if more.offsets is None or self.offsets is None:
            raise UnsupportedFeatureError(
                "this reading came back with one chunk of a collection and one of a plain column, "
                "so its values cannot be joined into one column; read the expression on its own"
            )
        shifted = more.offsets + int(self.offsets[-1])
        return Column(
            np.concatenate((self.content, more.content)),
            np.concatenate((self.offsets, shifted[1:])),
            self.rows + more.rows,
        )


@dataclass(frozen=True)
class Mask:
    """One cut's answer over the entries: which of them it passes, one boolean each.

    A cut is kept as a mask and not as the list of entries that pass it, because every question
    the window asks of a cut is asked of all the entries at once: a page of rows is the mask's
    own indices, a count is how many of them are true, and a picture's bars are the values its
    true entries hold.
    """

    passing: np.ndarray[Any, Any]
    #: Whether the cut's own value is not nought or one, which is when ``Draw`` weighs each entry
    #: by it rather than keeping it. A count is the same either way - a weight of nought is not a
    #: fill - so the row counts stand, and a picture is left to the engine that weighs.
    weighs: bool = False

    @classmethod
    def whole(cls, entries: int) -> Mask:
        """The mask of a selection that cuts nothing, which is every entry there is."""
        return cls(np.ones(int(entries), dtype=bool))

    @property
    def rows(self) -> int:
        """How many entries this answer is over: the tree's, once the read has finished."""
        return int(self.passing.size)

    @property
    def count(self) -> int:
        """How many entries the cut keeps."""
        return int(np.count_nonzero(self.passing))

    @property
    def everything(self) -> bool:
        """Whether the cut keeps every entry, which is when a picture needs no copy of them."""
        return bool(self.passing.all())

    @property
    def nbytes(self) -> int:
        """How much memory this mask takes, which is what the budget is spent on."""
        return int(self.passing.nbytes)

    def numbers(self, upto: int) -> np.ndarray[Any, Any]:
        """The first ``upto`` entry numbers that pass, in order: the rows a page of the table shows.

        Stopping at ``upto`` is what a page wants: the numbers of every passing entry of a tree of
        seventy million is a list of eight-byte integers the page will never show, and a page of a
        hundred reads a hundred of them - a window of the mask at a time, so that no array here is
        the size of the tree.
        """
        found: list[np.ndarray[Any, Any]] = []
        got, at = 0, 0
        while got < upto and at < self.passing.size:
            here = np.flatnonzero(self.passing[at : at + WINDOW])
            if here.size:
                found.append(here + at)
                got += int(here.size)
            at += WINDOW
        return np.concatenate(found)[:upto] if found else np.zeros(0, dtype=np.int64)


class Held:
    """The values and masks a session holds, inside a byte budget, least recently used first out.

    ``budget`` is set on the workbench and is the whole of the memory this class may spend: when
    the next column does not fit, the one asked for longest ago goes, and a column larger than
    the budget is not held at all - :meth:`keep` answers ``None`` and the caller reads its picture
    the slow way rather than trading the rest of the session for it.
    """

    def __init__(self, budget: int = BUDGET) -> None:
        #: The bytes of values and masks this session may hold at once.
        self.budget = int(budget)
        self._held: OrderedDict[tuple[Any, str], Column | Mask] = OrderedDict()
        self._spent = 0
        self._compiled: dict[tuple[Any, str], Any] = {}
        self._trees: dict[Any, Any] = {}

    # -- what is held ------------------------------------------------------------------------

    def __len__(self) -> int:
        """How many things are held: a column per expression, a mask per cut."""
        return len(self._held)

    @property
    def bytes(self) -> int:
        """How much of the budget is spent now."""
        return self._spent

    def column(self, viewer: Any, expression: str) -> Column | None:
        """One expression's values, or nothing when they are not held."""
        held = self._get((viewer, str(expression)))
        return held if isinstance(held, Column) else None

    def mask(self, viewer: Any, cut: str | None) -> Mask | None:
        """One cut's answer, from the values kept; nothing when they are not held to answer from.

        A cut of nothing is the mask that keeps every entry: the engine's own fill of an
        unselected draw is every entry at weight one, which is what that mask stands for.
        """
        text = "" if cut is None else str(cut).strip()
        held = self._get((viewer, text))
        if isinstance(held, Mask):
            return held
        if not text:
            # The mask of a selection that cuts nothing is one array of true, made once: every
            # entry there is, which is what an unselected draw fills at weight one.
            return self._hold((viewer, ""), Mask.whole(int(viewer.entries)))
        found = self._answered(viewer, text)
        return None if found is None else self._hold((viewer, text), found)

    def passing(self, viewer: Any, texts: Sequence[str]) -> Mask | None:
        """The entries every one of ``texts`` keeps, as one mask, or nothing when one is unknown.

        The selection the window shows is the cuts switched on joined with ``&&``, so keeping
        each cut's answer separately is what makes switching one off or moving it down the flow
        a different conjunction of masks rather than a new pass over the file.
        """
        found = self._masks(viewer, texts)
        return None if found is None else self._conjunction(viewer, found)

    def _masks(self, viewer: Any, texts: Sequence[str]) -> list[Mask] | None:
        """Each cut's mask, or nothing when one of them is not answerable from what is held."""
        if not texts:
            whole = self.mask(viewer, "")  # a selection that cuts nothing keeps every entry
            return None if whole is None else [whole]
        masks = [self.mask(viewer, one) for one in texts]
        answered = [one for one in masks if one is not None]
        return answered if len(answered) == len(masks) else None

    def _conjunction(self, viewer: Any, found: list[Mask]) -> Mask:
        """Masks anded over the entries they all reach, which is what their cuts spell."""
        rows = min((one.rows for one in found), default=int(viewer.entries))
        together = np.ones(rows, dtype=bool) if not found else found[0].passing[:rows]
        for one in found[1:]:
            together = together & one.passing[:rows]
        # Two cuts joined with ``&&`` are a condition whatever they are made of: C's ``&&`` answers
        # nought or one, so a weight of one for every entry that passes both.
        weighs = len(found) == 1 and found[0].weighs
        return Mask(np.asarray(together, dtype=bool), weighs)

    # -- the questions asked of them ---------------------------------------------------------

    def values(self, viewer: Any, expressions: Sequence[str],
               cut: str | None = None) -> dict[str, Any] | None:  # fmt: skip
        """The values the selection keeps, one array per expression, from what is held.

        A column of a collection is answered as the entries' elements rather than as one number
        per entry, which is what a scatter, a statistics box and a region's count all want - and
        nothing at all when a column is not held, so that the caller reads it the slow way.
        """
        names = [str(one) for one in expressions]
        held = self._answered_columns(viewer, names)
        if held is None:
            return None
        passing = self.mask(viewer, cut)
        return None if passing is None else self._taken(names, held, passing)

    def _answered_columns(self, viewer: Any, names: Sequence[str]) -> list[Column] | None:
        """The columns named, or nothing when one is not held or cannot be answered as it is."""
        held = [self.column(viewer, one) for one in names]
        if not all(one is not None for one in held):
            return None
        if any(not keepable(viewer, one, self) for one in names):
            return None
        return [one for one in held if one is not None]

    def _taken(self, names: Sequence[str], held: list[Column],
               passing: Mask) -> dict[str, Any] | None:  # fmt: skip
        """The values the mask keeps, or nothing when the columns ran past the mask's answer."""
        if not passing.everything and any(one.rows != passing.rows for one in held):
            return None  # a column read further than the cut's answer reaches: not one selection
        keep = None if passing.everything else passing.passing
        return {name: one.take(keep) for name, one in zip(names, held, strict=True)}

    def drawn(self, viewer: Any, expression: str, texts: Sequence[str], bins: Any = None,
              option: str = "", selection: str = "") -> Histogram | None:  # fmt: skip
        """``expression`` drawn under the selection ``texts`` names, from the values held.

        The selection is given as the cuts it is made of rather than as the string they are
        joined into, because its answer is their masks anded and not another reading of the
        expression they spell - which is what makes N-1 the picture of three ands.
        """
        passing = self.passing(viewer, texts)
        if passing is None:
            return None
        return histogram(viewer, str(expression), self, passing, bins=bins, option=option,
                         selection=selection)  # fmt: skip

    # -- reading into it ---------------------------------------------------------------------

    def remember(self, viewer: Any, expression: str, values: Any, entries: int) -> Column | None:
        """Add one chunk of a read to a column, holding it if the budget allows."""
        text = str(expression)
        held = self.column(viewer, text)
        if held is None:
            return self._hold((viewer, text), Column.of(values, int(entries)))
        if held.rows >= int(entries):
            return held  # a resumed reading overlapping what is already here
        grown = held.grown(values)
        return self._hold((viewer, text), grown)

    def keep(self, viewer: Any, expression: str, column: Column) -> Column | None:
        """Hold a column read outside a reading, if it fits in what is left of the budget."""
        return self._hold((viewer, str(expression)), column)

    def forget(self, viewer: Any = None) -> None:
        """Drop what is held for one tree, or for all of them when no tree is named."""
        for key in [one for one in self._held if self._mine(one, viewer)]:
            self._spent -= self._held.pop(key).nbytes
        self._compiled = {one: value for one, value in self._compiled.items()
                          if not self._mine(one, viewer)}  # fmt: skip
        self._trees = {one: value for one, value in self._trees.items() if one is not viewer}

    @staticmethod
    def _mine(key: tuple[Any, str], viewer: Any) -> bool:
        """Whether a held key is one tree's: every tree's, when no tree is named."""
        return viewer is None or key[0] is viewer

    # -- the machinery beneath ---------------------------------------------------------------

    def names(self, viewer: Any) -> Any:
        """``TreeNames`` over one tree, made once: what compiles an expression against it."""
        if viewer not in self._trees:
            self._trees[viewer] = TreeNames(viewer.tree)
        return self._trees[viewer]

    def formula(self, viewer: Any, text: str) -> Any:
        """One expression compiled against this tree, the session's polygons standing by name."""
        key = (viewer, str(text))
        if key not in self._compiled:
            self._compiled[key] = compile_formula(
                str(text), self.names(viewer), aliases=viewer.polygons or None)
        return self._compiled[key]

    def branches(self, viewer: Any, text: str) -> tuple[str, ...]:
        """The branches an expression reads, or nothing when the expression does not read."""
        try:
            return tuple(self.formula(viewer, text).branches)
        except _MISTAKES:
            return ()

    def _answered(self, viewer: Any, text: str) -> Mask | None:
        """One cut worked out from the values held, or nothing when they do not answer for it."""
        found = self._read_by(viewer, text)
        if found is None:
            return None
        columns, rows = found
        try:
            values, valid = evaluate_together(
                [self.formula(viewer, text)], columns, entries=int(viewer.entries),
                rows=rows)[0]  # fmt: skip
        except _MISTAKES:
            return None
        if isinstance(values, Jagged):
            return None  # a cut that answers per element is not a mask over the entries
        return _answer(np.asarray(valid, dtype=bool), np.asarray(values))

    def _read_by(self, viewer: Any, text: str) -> tuple[dict[str, Any], int] | None:
        """The values a cut's branches hold, as its formula reads them, and how far they reach."""
        branches = self.branches(viewer, text)
        held = [self.column(viewer, one) for one in branches]
        if not branches or not all(one is not None for one in held):
            return None
        rows = {one.rows for one in held if one is not None}
        if len(rows) != 1:
            return None  # one column read further than another: not a selection of one tree
        return _shaped(branches, held), rows.pop()

    def _get(self, key: tuple[Any, str]) -> Column | Mask | None:
        held = self._held.get(key)
        if held is not None:
            self._held.move_to_end(key)
        return held

    def _hold(self, key: tuple[Any, str], entry: _Held) -> _Held | None:
        """Hold one thing, letting the least recently used go until it fits."""
        if entry.nbytes > self.budget:
            self._held.pop(key, None)
            return None
        if key in self._held:
            self._spent -= self._held.pop(key).nbytes
        self._held[key] = entry
        self._spent += entry.nbytes
        self._trim()
        return entry

    def _trim(self) -> None:
        """Let the least recently used go until the session is back inside its budget."""
        while self._spent > self.budget and self._held:
            self._spent -= self._held.popitem(last=False)[1].nbytes


def _stored(values: Any) -> np.ndarray[Any, Any]:
    """One chunk's values as an array of the width the tree stored them in, without widening."""
    return np.asarray(values)


def _allocated(array: np.ndarray[Any, Any]) -> int:
    """The bytes an array's own buffer takes: a window onto a bigger one costs the whole of it."""
    while isinstance(getattr(array, "base", None), np.ndarray):
        array = array.base
    return int(array.nbytes)


def _kept_of(passing: Any, low: int, high: int) -> np.ndarray[Any, Any]:
    """The part of a mask over the entries that covers ``low`` up to ``high``, as booleans."""
    return np.asarray(passing[low:high], dtype=bool)


def _answer(valid: np.ndarray[Any, Any], numbers: np.ndarray[Any, Any]) -> Mask:
    """A cut's values as the mask they stand for: where it is true, and whether it weighs.

    ``Draw`` multiplies each fill by the selection's value, so a cut whose value is nought or one
    keeps an entry or does not, and one whose value is anything else weighs it; a count is the
    same either way and a picture is not, which is what :attr:`Mask.weighs` says.
    """
    passing = valid & truth(numbers)
    weighs = not bool(np.all((numbers == 0) | (numbers == 1)))
    return Mask(passing, weighs)


def keepable(viewer: Any, expression: str, held: Held) -> bool:
    """Whether a kept column of ``expression`` can be answered as the tree reads it.

    A branch of a fixed-size array, a column of strings, and a member of a split object whose
    values the engine takes out of the object rather than off the branch are shapes a flat kept
    column does not reproduce. A picture of one of those is drawn by the engine: what the kept
    path cannot honour is not answered wrong, only answered slower.
    """
    types = viewer.tree.typenames()
    for name in held.branches(viewer, expression):
        kind = types.get(name)
        if kind is None or "[" in str(name) or not str(kind).startswith(NUMBERS):
            return False
    return True


def histogram(viewer: Any, expression: str, held: Held, passing: Mask, bins: Any = None,
              option: str = "", selection: str = "") -> Histogram | None:  # fmt: skip
    """One drawn picture from kept values and a kept mask, or nothing when it cannot be honoured.

    The booking, the binning and the filling are the engine's own - the same plan read out of the
    same strings, the same axis found from the first ``GetEstimate()`` entries, the same
    ``TH1::Fill`` per entry - so a picture made here is bin for bin the one ``Draw`` makes of the
    same selection. What differs is only where the values came from and how much of them arrives
    at once, which is why the two can be held against each other and have to agree.
    """
    found = _planned(viewer, expression, held, passing, option, selection)
    if found is None:
        return None
    chosen, target, columns = found
    binned = len(columns) - (chosen.kind == "prof")
    axes = axes_for(target, bins, chosen.kind, binned)
    filler = Filling(_booked(chosen, axes), axes, _integers(viewer, held, chosen, binned),
                     ESTIMATE, None)  # fmt: skip
    fills = _fed(filler, columns, None if passing.everything else passing.passing)
    filled = cast("DrawnHistogram | DrawnProfile", filler.finish())
    filled.selected = fills  # ``TTree::Draw``'s return value: the fills it made
    return filled


def _fed(filler: Filling, columns: Sequence[Column], keep: Any) -> int:
    """Fill the engine's booking a slice of entries at a time: how many fills were made.

    One array of ten million doubles at once is ten arrays inside ``TH1::Fill`` - the bins of each
    axis, the global cell, the weights kept, the coordinates placed - and every one of them is the
    size of the tree. Sliced, each of them is the size of the slice, so the memory a picture costs
    is the slice's and not the tree's, and the fills are made in the same order as they ever were.
    """
    rows = columns[0].rows
    made = 0
    for low in range(0, rows, FEED):
        part = [one.slice(low, min(low + FEED, rows), keep) for one in columns]
        made += len(part[0])
        filler.feed(part, np.ones(len(part[0]), dtype=np.float64))
    return made


def _planned(viewer: Any, expression: str, held: Held, passing: Mask, option: str,
             selection: str) -> tuple[Any, Any, list[Column]] | None:  # fmt: skip
    """The plan and the values a kept picture is made of; nothing when the engine's is the one."""
    if not keepable(viewer, expression, held):
        return None
    chosen, target = plan(str(expression), str(selection), str(option), None, None, None)
    if chosen.kind == "graph" or chosen.options.norm or passing.weighs:
        # A scatter, a draw scaled to a sum of one, and a selection that weighs each entry by its
        # own value are three things a mask of booleans does not stand for.
        return None
    columns = _fills_of(viewer, held, chosen, passing)
    return None if columns is None else (chosen, target, columns)


def _fills_of(viewer: Any, held: Held, chosen: Any,
              passing: Mask) -> list[Column] | None:  # fmt: skip
    """Each part's values as the fills take them; nothing when they are not held or do not pair."""
    found = _parts_of(viewer, held, chosen)
    if found is None:
        return None
    if not _reaches(found, passing):
        return None  # a column read further than the mask reaches: not one selection of entries
    keep = None if passing.everything else passing.passing
    return found if _paired(found, keep) else None


def _parts_of(viewer: Any, held: Held, chosen: Any) -> list[Column] | None:
    """One kept column per part of the expression, or nothing when one of them is not held."""
    parts = [held.column(viewer, one) for one in chosen.parts]
    return None if any(one is None for one in parts) else [one for one in parts if one is not None]


def _reaches(found: list[Column], passing: Mask) -> bool:
    """Whether every column covers the entries the mask answers for, which one picture needs."""
    return passing.everything or not any(one.rows != passing.rows for one in found)


def _paired(columns: Sequence[Column], keep: Any) -> bool:
    """Whether the fills are all of one length: two collections of two lengths pair their way."""
    return len({one.count(keep) for one in columns}) == 1


def _shaped(branches: Sequence[str], held: Sequence[Column | None]) -> dict[str, Any]:
    """One column per branch as a formula reads it, which is the shape the tree holds it in."""
    return {name: one.shaped() for name, one in zip(branches, held, strict=True)
            if one is not None}  # fmt: skip


def _integers(viewer: Any, held: Held, chosen: Any, binned: int) -> list[bool]:
    """Which binned parts are integer expressions, which is what books ROOT's integer bins."""
    return [is_integer(held.formula(viewer, one), viewer.tree) for one in chosen.parts[:binned]]

def _booked(chosen: Any, axes: Any) -> Callable[[Any], Histogram]:
    """How the kept fills are booked: ROOT's own members for the histogram or the profile."""

    def book(limits: Any) -> Histogram:
        specs = axes.fixed if limits is None else [tuple(one) for one in limits]
        if chosen.kind == "prof":
            made: Histogram = DrawnProfile(
                *profile_members(chosen.name, specs, chosen.title,
                                 chosen.options.profile or "", None, None))  # fmt: skip
        else:
            made = DrawnHistogram(
                *histogram_members(chosen.name, specs, chosen.title, "F", chosen.labels))
        if chosen.options.errors:
            made._ensure_sumw2()
        return made

    return book
