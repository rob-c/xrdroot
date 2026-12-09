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

import copy
import os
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
from ._format import count

__all__ = [
    "BUDGET",
    "BUDGET_ENV",
    "SELECT",
    "SLICE",
    "Column",
    "Held",
    "Mask",
    "Painting",
    "Slices",
    "Sweeping",
    "default_budget",
    "histogram",
    "keepable",
]

#: What may be held: a column of values or a cut's mask, each of which the budget is spent on.
_Held = TypeVar("_Held", "Column", "Mask")

#: The memory a session may spend on kept values and masks, in bytes: one gibibyte. A column of
#: ten million doubles is eighty megabytes, so this is a dozen of them - more branches than a
#: picture of one tree ever shows at once, and a ceiling on what a long session can grow to.
BUDGET = 1 << 30

#: Environment variable overriding :data:`BUDGET` in mebibytes for multi-GB files.
BUDGET_ENV = "XRDROOT_VIEWER_BUDGET_MB"


def default_budget() -> int:
    """The default byte budget for kept columns and masks, honouring :data:`BUDGET_ENV`."""
    raw = os.environ.get(BUDGET_ENV, "").strip()
    if raw.isdigit() and int(raw) > 0:
        return int(raw) << 20
    return BUDGET

#: How many entries one chunk of a read covers: the first slice, and every chunk after it. A
#: picture drawn from the first chunk answers in under a second on a file behind an XRootD door,
#: and two hundred thousand entries fill a hundred bins well enough to see a peak arrive.
SLICE = 200_000

#: How many entries one slice of a *selection* covers at most: the values a cut is worked out
#: from, and the mask it fills. Five times a read's chunk, because a selection is one formula
#: over values already in memory - no basket is opened whatever the slice - so what a slice
#: costs is mostly the call and not the reading: a walk of seventy-two million entries is
#: seventy-three steps of it and 0.5 s, where three hundred and sixty chunks of a read's size
#: are 1.6 s of the same arithmetic.
SELECT = 1_000_000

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
            return self.content.ravel() if self.content.ndim > 1 else self.content
        return self.slice(0, self.rows, passing)

    def slice(self, low: int, high: int, passing: Any = None) -> np.ndarray[Any, Any]:
        """Entries ``low`` up to ``high`` as the fills take them, under a mask over the entries.

        A picture is binned a slice at a time, so the values a cut keeps are copied a slice at a
        time as well: the mask repeated over a collection's elements is one array per entry and
        the values another, and neither of them needs to be the whole column's length.
        """
        if self.offsets is None:
            part = self.content[low:high]
            if passing is not None:
                part = part[_kept_of(passing, low, high)]
            return part.ravel() if part.ndim > 1 else part
        part = self.content[int(self.offsets[low]) : int(self.offsets[high])]
        if passing is None:
            return part
        runs = np.diff(self.offsets[low : high + 1])
        return part[np.repeat(_kept_of(passing, low, high), runs)]

    def piece(self, low: int, high: int) -> Any:
        """Entries ``low`` up to ``high`` in the shape the formula machinery reads them in.

        A slice of a selection is worked out over a slice of the values, and the shape of a
        slice has to be the shape the whole column is: one number per entry, or a collection of
        rows with the offsets that say where each entry's run begins - a flat array of a
        collection's elements would be read as one value per entry and counted wrong.
        """
        if self.offsets is None:
            return self.content[low:high]
        start, stop = int(self.offsets[low]), int(self.offsets[high])
        return Jagged(self.content[start:stop], self.offsets[low : high + 1] - start)

    def count(self, passing: Any = None) -> int:
        """How many fills these values make: one per entry, or one per element of a collection.

        A picture of two expressions pairs their fills, which is why the number the two have to
        agree on is this one and not the entries they were read for. With no cut the answer is
        where the last entry's run ends, which is two numbers of the offset table and not a
        difference over all of it: a difference of a column of seventy million entries is half a
        gigabyte of ``int64`` for a count that is one number, and a picture asks for it.
        """
        if self.offsets is None:
            width = int(np.prod(self.content.shape[1:]))
            if passing is None:
                return self.rows * width
            return int(np.count_nonzero(_kept_of(passing, 0, self.rows))) * width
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


def _is_whole(passing: np.ndarray[Any, Any]) -> bool:
    """Whether ``passing`` is the zero-allocation stride-0 all-True view."""
    return (
        passing.ndim == 1
        and passing.strides == (0,)
        and (passing.size == 0 or bool(passing[0]))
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
        """The mask of a selection that cuts nothing: a 1-byte stride-0 view over ``entries``."""
        return cls(np.broadcast_to(np.True_, (int(entries),)))

    @property
    def rows(self) -> int:
        """How many entries this answer is over: the tree's, once the read has finished."""
        return int(self.passing.size)

    @property
    def count(self) -> int:
        """How many entries the cut keeps."""
        if _is_whole(self.passing):
            return self.rows
        return int(np.count_nonzero(self.passing))

    @property
    def everything(self) -> bool:
        """Whether the cut keeps every entry, which is when a picture needs no copy of them."""
        if _is_whole(self.passing):
            return True
        return bool(self.passing.all())

    @property
    def nbytes(self) -> int:
        """How much memory this mask stands for in the budget."""
        return int(self.passing.nbytes)

    def numbers(self, upto: int) -> np.ndarray[Any, Any]:
        """The first ``upto`` entry numbers that pass, in order: the rows a page of the table shows.

        Stopping at ``upto`` is what a page wants: the numbers of every passing entry of a tree of
        seventy million is a list of eight-byte integers the page will never show, and a page of a
        hundred reads a hundred of them - a window of the mask at a time, so that no array here is
        the size of the tree.
        """
        if _is_whole(self.passing):
            return np.arange(min(max(int(upto), 0), self.rows), dtype=np.int64)
        return _first_true(self.passing, int(upto))


class Slices:
    """One selection worked out over the entries a slice at a time.

    A cut over a column of seventy-two million entries used to be one expression evaluated over
    every one of them: a temporary of the tree's own size for each node of the expression's tree,
    and one step of a job that a face could paint nothing new between. Taken a slice at a time it
    is a temporary the size of the slice, and the mask it fills is one byte an entry, which is
    what the budget pays for; the count so far is a number a face may show while the rest is
    worked out.

    A selection over a collection answers per element and not per entry - ``lep_pt > 25000`` on a
    tree whose leptons are a list is true of some of the leptons of an entry and not of others -
    so what such a cut keeps is a count of fills and not a mask over the entries. That is why
    :attr:`count` is the number of fills the selection makes, which is the number ``Draw``
    reports, and why :attr:`mask` is nothing at all for one: a mask of the entries could not
    stand for what it keeps.
    """

    def __init__(self, viewer: Any, held: Held, text: str, branches: Sequence[str],
                 columns: dict[str, Column] | None, rows: int,
                 chunk: int = SELECT, collect: bool = False) -> None:
        self._viewer = viewer
        self._held = held
        self._text = str(text)
        #: The columns the selection is worked out from when they are held, and nothing when
        #: each slice is read from the tree instead - a selection whose values the budget would
        #: not hold is still counted a slice at a time, never a tree at a time.
        self._columns = columns
        self._names = tuple(branches)
        self._formula = held.formula(viewer, self._text)
        self._rows = int(rows)
        self._chunk = _slice_of(self._rows, chunk)
        self._at = 0
        self._done = False
        #: Whether a selection over a collection keeps the entries with any element kept as well:
        #: what a page of rows is read from, and not what a count needs.
        self._collect = bool(collect)
        #: Whether the selection answers per element rather than per entry.
        self._loops = False
        #: What each entry the selection has decided keeps, once it is known to be one per entry.
        #: A walk that asked for the entries of a selection over a collection has it from the
        #: start, because every element's answer has an entry to be kept for.
        self._passing: np.ndarray[Any, Any] | None = (
            np.zeros(self._rows, dtype=bool) if self._collect else None)
        self._weighs = False
        self._count = 0
        self._mask: Mask | None = None

    # -- what a face reads while it runs ---------------------------------------------------

    @property
    def rows(self) -> int:
        """How many entries the selection is worked out over: the tree's own."""
        return self._rows

    @property
    def count(self) -> int:
        """How many fills the selection has made so far, which is what ``Draw`` reports."""
        return self._count

    @property
    def done(self) -> bool:
        """Whether every entry has been decided."""
        return self._done

    @property
    def fraction(self) -> float:
        """The share of the entries decided so far, from nought to one."""
        return 1.0 if self._rows <= 0 else min(1.0, self._at / self._rows)

    @property
    def detail(self) -> str:
        """``12.4 of 72.8 million entries``: how far the count has reached."""
        return f"{count(self._at)} of {count(self._rows)} entries"

    @property
    def mask(self) -> Mask | None:
        """What the entries the selection keeps are, once it is done and if it is one per entry.

        ``None`` for a selection over a collection, which no mask of the entries stands for, and
        ``None`` until the last slice is worked out.
        """
        return self._mask

    def numbers(self, upto: int) -> np.ndarray[Any, Any]:
        """The first ``upto`` entry numbers the selection keeps, in the order the tree has them.

        What a page of rows is read from: the entries it shows are named rather than discovered,
        so only the baskets holding them are read. An entry of a collection is kept when any of
        its elements is, which is the entry a page of that selection lists at all.
        """
        if self._passing is None:
            return np.zeros(0, dtype=np.int64)
        return _first_true(self._passing[: self._at], int(upto))

    def entries_mask(self) -> Mask:
        """Which entries the selection keeps at all, once it is done: what a page is read from.

        Only a walk that asked for them has them, and what it asked for is which entries to read
        - not which elements of them a picture is made of - so this mask is the page's own and is
        never one a picture is drawn from.
        """
        assert self._passing is not None
        return Mask(self._passing[: self._at])

    @property
    def passing(self) -> int:
        """How many entries the selection keeps of the ones decided so far."""
        if self._passing is None:
            return 0
        return int(np.count_nonzero(self._passing[: self._at]))

    # -- the work, a slice a step ----------------------------------------------------------

    def step(self) -> bool:
        """Work out the next slice of entries, and answer whether any are left after it."""
        if self._done:
            return False
        high = min(self._at + self._chunk, self._rows)
        self._decided(self._at, high)
        self._at = high
        if self._at < self._rows:
            return True
        self._settled()
        return False

    def run(self) -> Mask | None:
        """Work out every slice, which is what a blocking count is: the mask, or nothing."""
        while self.step():
            continue
        return self.mask

    def _decided(self, low: int, high: int) -> None:
        """Work out one slice, and add what it keeps to the count."""
        values, valid = self._evaluated(low, high)
        keeps, weighs = _kept_by(valid, values)
        self._weighs = self._weighs or weighs
        self._count += int(np.count_nonzero(keeps))
        if isinstance(values, Jagged):
            # A selection over a collection keeps fills and not entries, so its answer is no mask
            # of the entries - but which *entries* it keeps at all is still a thing a page needs,
            # and it is asked for only by the caller that pages rather than counts.
            self._loops = True
            if self._collect:
                self._kept_entries(low, high, keeps, values.offsets)
            return
        if self._passing is None:
            if not self._collect and self._rows > self._held.budget:
                return
            self._passing = np.zeros(self._rows, dtype=bool)
        self._passing[low:high] = keeps

    def _kept_entries(self, low: int, high: int, keeps: np.ndarray[Any, Any],
                      offsets: np.ndarray[Any, Any]) -> None:  # fmt: skip
        """Which of one slice's entries the selection keeps at all: those with an element kept."""
        assert self._passing is not None  # allocated by the constructor of a walk
        runs = np.diff(np.asarray(offsets))
        inside = np.repeat(np.arange(high - low), runs)[keeps]
        self._passing[low:high] = np.bincount(inside, minlength=high - low) > 0

    def _evaluated(self, low: int, high: int) -> tuple[Any, Any]:
        """One slice of the selection's values, and which of them are ones a cut can read.

        ``Entry$`` and its neighbours are numbered from where the slice stands in the tree, so
        that a selection that counts entries answers the same number a whole pass would.
        """
        columns = self._read(low, high)
        return evaluate_together([self._formula], columns, entries=self._rows,
                                 rows=high - low,
                                 entry_numbers=np.arange(low, high))[0]  # fmt: skip

    def _read(self, low: int, high: int) -> dict[str, Any]:
        """The slice of every branch the selection names, from the values kept or the tree."""
        if self._columns is None:
            return dict(self._viewer.chunk(list(self._names), low, high))
        return {name: one.piece(low, high) for name, one in self._columns.items()}

    def _settled(self) -> None:
        """The mask the entries kept make, held for whoever asks what this cut keeps next."""
        self._done = True
        if self._loops or self._passing is None:
            return
        self._mask = self._held.keep_mask(self._viewer, self._text,
                                         Mask(self._passing, self._weighs))  # fmt: skip


class Held:
    """The values and masks a session holds, inside a byte budget, least recently used first out.

    ``budget`` is set on the workbench and is the whole of the memory this class may spend: when
    the next column does not fit, the one asked for longest ago goes, and a column larger than
    the budget is not held at all - :meth:`keep` answers ``None`` and the caller reads its picture
    the slow way rather than trading the rest of the session for it.
    """

    def __init__(self, budget: int | None = None) -> None:
        #: The bytes of values and masks this session may hold at once.
        self.budget = default_budget() if budget is None else int(budget)
        self._held: OrderedDict[tuple[Any, ...], Column | Mask] = OrderedDict()
        self._spent = 0
        #: What each selection's count came to, when a count of it has been made: a number, and
        #: the one thing a count of a selection over a collection leaves behind besides its walk.
        self._counts: dict[tuple[Any, str], int] = {}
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
        active = [one for one in found if not _is_whole(one.passing)]
        if not active:
            return Mask.whole(rows)
        together = active[0].passing[:rows]
        for one in active[1:]:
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

    def keep_mask(self, viewer: Any, text: str, mask: Mask) -> Mask | None:
        """Hold one cut's answer, if it fits in what is left of the budget.

        What a count works out a slice at a time is held the same way a whole one is, so the
        gesture after it - *Keep*, a picture under the cut, a page of rows - reads nothing.
        """
        return self._hold((viewer, str(text)), mask)

    def sliced(self, viewer: Any, text: str, chunk: int = SELECT,
               collect: bool = False) -> Slices | None:  # fmt: skip
        """One selection worked out a slice of entries at a time, or nothing when it cannot be.

        The values it is worked out from are the ones held when they cover the tree, which is
        what makes a cut on a branch already drawn cost no read at all; a selection over a
        branch nobody has read yet is read from the tree a slice at a time, so that counting it
        costs a slice of memory however long the tree is. Nothing comes back for an expression
        that reads nothing at all, which is a cut that cannot be counted rather than one that
        keeps no entries. ``collect`` asks which *entries* a selection over a collection keeps,
        which is what a page of rows is read from and what a count has no use for.
        """
        branches = self.branches(viewer, str(text))
        if not branches:
            return None
        rows = int(viewer.entries)
        held = [self.column(viewer, one) for one in branches]
        ready = all(one is not None and one.rows >= rows for one in held)
        columns = ({name: one for name, one in zip(branches, held, strict=True)
                    if one is not None} if ready else None)  # fmt: skip
        return Slices(viewer, self, str(text), branches, columns, rows, chunk, collect)

    def passing_held(self, viewer: Any, texts: Sequence[str]) -> Mask | None:
        """The entries every one of ``texts`` keeps, when every one of them is already held.

        A picture is painted a chunk at a time under the selection as it stands, and working a
        cut out from the values held is a pass over the whole column - so a picture is painted
        this way only under cuts whose answer is already there, which is every cut that has been
        tried and kept. A cut whose answer is not there is drawn by the engine, as it always was.
        """
        found = [self._get((viewer, str(one).strip())) for one in texts]
        if not found or any(not isinstance(one, Mask) for one in found):
            return None
        return self._conjunction(viewer, [cast("Mask", one) for one in found])

    def counted_cut(self, viewer: Any, text: str) -> int | None:
        """The fills a selection makes, when a count of it has been kept, and nothing otherwise.

        A selection over a collection keeps no mask of the entries, so a cut row's number used to
        be the engine's own pass over the tree - every time the list was drawn, which is after
        every gesture. A count that has been made is a number, and it is the same number.
        """
        return self._counts.get((viewer, str(text).strip()))

    def keep_count(self, viewer: Any, text: str, count: int) -> None:
        """Hold what a count of one selection came to, for the list that asks after it."""
        self._counts[(viewer, str(text).strip())] = int(count)

    def walked(self, viewer: Any, text: str) -> Mask | None:
        """The entries a selection over a collection keeps at all, if a page has found them.

        A page needs to know which entries to read, and a selection that answers per element
        keeps no mask of the entries a picture may be drawn from - so what a page's own walk
        found is kept here, apart from the masks the pictures are answered from, and a second
        page of the same selection costs a lookup instead of a walk.
        """
        return cast("Mask | None", self._get((viewer, str(text), "walk")))

    def keep_walk(self, viewer: Any, text: str, mask: Mask) -> Mask | None:
        """Hold what a walk of a selection keeps, inside the budget like everything else."""
        return self._hold((viewer, str(text), "walk"), mask)

    def forget(self, viewer: Any = None) -> None:
        """Drop what is held for one tree, or for all of them when no tree is named."""
        for key in [one for one in self._held if self._mine(one, viewer)]:
            self._spent -= self._held.pop(key).nbytes
        self._counts = self._only(self._counts, viewer)
        self._compiled = self._only(self._compiled, viewer)
        self._trees = {one: value for one, value in self._trees.items() if one is not viewer}

    def _only(self, found: dict[Any, Any], viewer: Any) -> dict[Any, Any]:
        """The keys that are not this tree's: what is left of a cache after a tree is let go."""
        return {one: value for one, value in found.items() if not self._mine(one, viewer)}

    @staticmethod
    def _mine(key: tuple[Any, ...], viewer: Any) -> bool:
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

    def _looping(self, viewer: Any, text: str) -> bool:
        """Whether the selection answers per element, which is when it keeps no mask of entries.

        Decided from the expression's own shape and not from what it evaluates to: working a
        column of seventy-two million values out and then finding that the answer is one per
        element is a pass over the tree for a mask that cannot exist.
        """
        try:
            return bool(self.formula(viewer, str(text)).per_element)
        except _MISTAKES:
            return False  # a cut that does not read is the caller's to refuse, in its own words

    def _answered(self, viewer: Any, text: str) -> Mask | None:
        """One cut worked out from the values held, or nothing when they do not answer for it."""
        if self._looping(viewer, text):
            return None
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

    def _get(self, key: tuple[Any, ...]) -> Column | Mask | None:
        held = self._held.get(key)
        if held is not None:
            self._held.move_to_end(key)
        return held

    def _hold(self, key: tuple[Any, ...], entry: _Held) -> _Held | None:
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


def _slice_of(rows: int, chunk: int) -> int:
    """How many entries one slice of a selection covers: what was asked for, and never the tree.

    A slice is bounded from below by a read's chunk and from above by :data:`SELECT`, and it is
    at most a quarter of the tree whatever it was asked for - so a tree of a handful of slices
    is four steps and never one, and the memory a selection costs is a slice of the values
    rather than the values.
    """
    return max(1, min(int(chunk), max(SLICE, int(rows) // 4)))


def _stored(values: Any) -> np.ndarray[Any, Any]:
    """One chunk's values as an array of the width the tree stored them in, without widening."""
    return np.asarray(values)


def _flat(values: Any) -> np.ndarray[Any, Any]:
    """One slice's values as the one array of fills they make: a collection's elements, or a column.

    A picture under a selection over a collection is filled element by element, which is why the
    offsets a column of a collection is kept with are not wanted here: the fills are the content.
    """
    return np.asarray(values.content if isinstance(values, Jagged) else values)


def _allocated(array: np.ndarray[Any, Any]) -> int:
    """The bytes an array's own buffer takes: a window onto a bigger one costs the whole of it."""
    while isinstance(getattr(array, "base", None), np.ndarray):
        array = array.base
    return int(array.nbytes)


def _first_true(passing: Any, upto: int) -> np.ndarray[Any, Any]:
    """The numbers of the first ``upto`` true entries of a mask, in order, a window at a time.

    Stopping at ``upto`` is what a page wants: the numbers of every passing entry of a tree of
    seventy million is a list of eight-byte integers the page will never show, and a page of a
    hundred reads a hundred of them - a window of the mask at a time, so that no array here is
    the size of the tree.
    """
    whole = np.asarray(passing)
    found: list[np.ndarray[Any, Any]] = []
    got, at = 0, 0
    while got < upto and at < whole.size:
        here = np.flatnonzero(whole[at : at + WINDOW])
        if here.size:
            found.append(here + at)
            got += int(here.size)
        at += WINDOW
    return np.concatenate(found)[:upto] if found else np.zeros(0, dtype=np.int64)


def _kept_of(passing: Any, low: int, high: int) -> np.ndarray[Any, Any]:
    """The part of a mask over the entries that covers ``low`` up to ``high``, as booleans."""
    return np.asarray(passing[low:high], dtype=bool)


def _kept_by(valid: Any, values: Any) -> tuple[np.ndarray[Any, Any], bool]:
    """Which of a selection's values are true, and whether any of them is more than one.

    A selection over a collection answers once per element, so what it keeps is the elements it
    is true of and not the entries they belong to: the content of the collection is what is
    counted, exactly as ``Draw`` counts the fills it makes.
    """
    inside = valid.content if isinstance(valid, Jagged) else valid
    numbers = values.content if isinstance(values, Jagged) else values
    read = np.asarray(numbers)
    passing = np.asarray(inside, dtype=bool) & truth(read)
    return passing, not bool(np.all((read == 0) | (read == 1)))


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


class Painting:
    """One distribution's bars, filled a chunk of entries at a time as the read brings them.

    The picture of a column read in one pass used to be made once at the end of the read, and
    every partial picture before it another pass over everything read *so far* - so a read of a
    column of seventy-two million entries spent ten pictures' worth of binning on top of the
    read, and the tenth a face is handed at a seventh of the tree was a binning of ten million
    values. Filled a chunk at a time into the histogram already booked, the picture costs the one
    pass it always did and the pictures between the steps cost nothing at all, and the last chunk
    leaves exactly the histogram the whole pass would have left: the engine's own plan, the
    engine's own booking from the first ``GetEstimate()`` fills, the engine's own ``Fill``, and
    the same values in the same order.

    Nothing is kept by this: what it holds is a histogram of a hundred bins and the values of the
    entries the booking has not been made from yet, which is the one array the engine holds back
    whatever the tree's length.
    """

    def __init__(self, viewer: Any, held: Held, expression: str, passing: Mask | None,
                 bins: Any = None, option: str = "", selection: str = "") -> None:  # fmt: skip
        self._viewer = viewer
        self._held = held
        self._expression = str(expression)
        self._passing = passing
        chosen, target = plan(self._expression, str(selection), str(option), None, None, None)
        if chosen.kind == "graph" or chosen.options.norm or (
                passing is not None and passing.weighs):  # fmt: skip
            raise UnsupportedFeatureError(
                f"a picture of {self._expression} under this selection is drawn by the engine, "
                "because a scatter, a draw scaled to a sum of one, and a selection that weighs "
                "each entry by its own value are three things a kept column does not stand for"
            )
        binned = len(chosen.parts) - (chosen.kind == "prof")
        axes = axes_for(target, bins, chosen.kind, binned)
        #: The parts of the expression the fills are made of, in the order the engine reads them.
        self._parts = list(chosen.parts)
        self._filler = Filling(_booked(chosen, axes), axes, _integers(viewer, held, chosen, binned),
                               ESTIMATE, None)  # fmt: skip
        self._filled = 0
        #: Whether the read gave up on this picture: a read whose values the budget will not hold
        #: stops before it has read a chunk it would throw away, and what it had filled is then a
        #: part of a tree rather than the picture of one - so the workbench draws it instead.
        self.abandoned = False

    @property
    def passing(self) -> Any:
        """Which entries the selection keeps, and nothing when it keeps every one of them.

        A chunk of a read is binned under this slice of it: the entries a cut keeps are the same
        whether they are asked for a chunk at a time or all at once.
        """
        return None if self._passing is None else self._passing.passing

    @property
    def parts(self) -> tuple[str, ...]:
        """The parts of the expression the fills are made of, in the order the engine reads them."""
        return tuple(self._parts)

    def feed(self, values: dict[str, Any], keep: Any = None) -> None:
        """Bin one chunk of a read into the picture, of the entries ``keep`` says the cut keeps."""
        columns = [Column.of(values[one], len(values[self._parts[0]])) for one in self._parts]
        parts = [one.slice(0, one.rows, keep) for one in columns]
        self._filled += len(parts[0])
        self._filler.feed(parts, np.ones(len(parts[0]), dtype=np.float64))

    def feed_elements(self, values: dict[str, Any], keep: Any, runs: Any = None,
                      expression: str = "") -> None:  # fmt: skip
        """Bin one slice's *elements* into the picture, of the ones a selection keeps.

        A selection that answers per element - ``lep_pt > 25000`` on a branch that holds a list
        of leptons - keeps elements and not entries, so what it leaves is a mask of the values
        rather than a mask of the entries, and the picture is filled from it directly. It is the
        fill ``TTree::Draw`` makes of the same selection: the same values, in the same order, a
        slice of the tree at a time.

        ``runs`` is how many elements each entry of the slice holds, and it is what pairs a
        column of one value per entry - ``met_et`` drawn under a cut on ``lep_pt`` - with a
        selection that answers once per lepton: the engine repeats the one along the other, and
        so does this, entry by entry and in the entry's own order.
        """
        fills = np.size(keep)
        taken = []
        for name in self._parts:
            one = _flat(values[name])
            if one.size != fills and runs is not None and one.size == len(runs):
                one = np.repeat(one, runs)
            if one.size != fills:
                raise UnsupportedFeatureError(
                    f"a picture of {expression or self._expression} and this selection do not "
                    "pair their values, so they are not one picture a slice of entries can fill "
                    "· draw the expression and the selection over branches of the same shape"
                )
            taken.append(one[np.asarray(keep, dtype=bool)])
        if not taken or not taken[0].size:
            return  # a slice the selection keeps none of is a slice that fills nothing
        self._filled += int(taken[0].size)
        self._filler.feed(taken, np.ones(taken[0].size, dtype=np.float64))

    def histogram(self) -> Any:
        """The bars as they stand, which is what a picture between two steps is drawn from.

        Before a million fills have arrived the axes have not been booked, and finishing the
        filling here would book them from the little that has come and leave the rest of the read
        filling a picture booked too small: what is unbooked is finished on a copy, and the
        filling the rest of the read goes into is left exactly as it was.
        """
        filler = self._filler
        made = cast("DrawnHistogram | DrawnProfile",
                    copy.deepcopy(filler).finish() if filler.histogram is None
                    else filler.finish())  # fmt: skip
        made.selected = self._filled  # ``TTree::Draw``'s return value: the fills it made
        return made


class Sweeping:
    """One picture painted a slice of entries at a time under a selection of its own.

    A picture under a cut over a collection is the one a read cannot fill: the read keeps a column
    per entry and the cut answers per element, so no mask of the entries says which of an entry's
    elements the picture is made of - and the whole of it used to be one engine draw of the tree,
    twenty-one seconds on the file the design note measures, in one step, with no picture until it
    was over. Worked out a slice of entries at a time it is a temporary the size of the slice, a
    picture that is up at the first step and complete at the last, and a last that is exactly the
    picture the engine's own draw makes: the same plan, the same booking from the same first
    fills, the same ``TH1::Fill``, the same values in the same order. What it costs is a slice of
    the *values* and not a slice of the tree when the columns are kept, which is why a picture
    under a cut that has just been counted reads nothing at all.
    """

    def __init__(self, viewer: Any, held: Held, painting: Painting, text: str | None,
                 chunk: int = SLICE, start: int = 0) -> None:  # fmt: skip
        self._viewer, self._held = viewer, held
        #: The picture the slices are filled into, which the workbench hands a face between steps.
        self.painting = painting
        #: The selection, compiled once against the tree: every slice is this formula evaluated.
        #: Nothing at all for the outline behind the bars, which is the same column with no
        #: selection - every element a fill of weight one, and nothing to work out.
        self._formula = None if text is None else held.formula(viewer, str(text))
        #: Every branch the picture and its selection read, once each: one read of the slice.
        self._names = painting.parts if self._formula is None else tuple(
            dict.fromkeys((*self._formula.branches, *painting.parts)))  # fmt: skip
        self._rows = int(viewer.entries)
        self._chunk = _slice_of(self._rows, chunk)
        self._at = max(0, int(start))
        #: Whether the picture was given up on: a selection that weighs each entry by its own
        #: value is no fill of weight one, and the workbench then draws it the engine's way.
        self.abandoned = False

    @property
    def rows(self) -> int:
        """How many entries the picture is painted from: the tree's own."""
        return self._rows

    @property
    def done(self) -> bool:
        """Whether every entry has been painted, and the picture is the whole picture."""
        return self._at >= self._rows

    @property
    def fraction(self) -> float:
        """The share of the entries painted so far, from nought to one."""
        return 1.0 if self._rows <= 0 else min(1.0, self._at / self._rows)

    @property
    def detail(self) -> str:
        """``12.4 of 72.8 million entries``: how far the picture has been filled."""
        return f"{count(self._at)} of {count(self._rows)} entries"

    def step(self) -> bool:
        """Paint the next slice of the entries, and answer whether any are left after it."""
        if self.done:
            return False
        low, high = self._at, min(self._at + self._chunk, self._rows)
        read = self._read(low, high)
        keeps, runs = self._keeps(read, low, high)
        self.painting.feed_elements(read, keeps, runs, self._expression)
        self._at = high
        return not self.done

    @property
    def _expression(self) -> str:
        """What the picture is of, for a refusal that says which picture it could not fill."""
        return "" if self._formula is None else self._formula.text

    def _keeps(self, read: dict[str, Any], low: int, high: int) -> tuple[Any, Any]:
        """Which of one slice's fills the selection keeps, and how many each entry holds.

        All of them and no runs without a selection, which is the outline behind the bars. A
        selection that weighs each entry by its own value is no fill of weight one - ``Draw``
        multiplies the weight by it - so it is refused here rather than filled wrong, and the
        workbench then draws the picture the engine's way.
        """
        if self._formula is None:
            return np.ones(len(_flat(read[self._names[0]])), dtype=bool), None
        values, valid = evaluate_together(
            [self._formula], read, entries=self._rows, rows=high - low,
            entry_numbers=np.arange(low, high))[0]  # fmt: skip
        keeps, weighs = _kept_by(valid, values)
        if weighs:
            raise UnsupportedFeatureError(
                f"{self._formula.text!r} weighs each entry by its own value rather than keeping "
                "it, and a weight of two is not a fill of weight one · draw the picture under a "
                "selection that answers nought or one"
            )
        runs = None if not isinstance(values, Jagged) else np.diff(np.asarray(values.offsets))
        return keeps, runs

    def _read(self, low: int, high: int) -> dict[str, Any]:
        """The slice of every branch the picture and its selection name, once each.

        From the values kept when they cover the tree, which is what makes a picture under a cut
        that has just been counted a walk over values already in memory, and from the tree a
        slice at a time when they are not - the read a cut's own count makes, and never the tree.
        """
        held = {name: self._held.column(self._viewer, name) for name in self._names}
        if all(one is not None and one.rows >= self._rows for one in held.values()):
            return {name: one.piece(low, high) for name, one in held.items() if one is not None}
        return dict(self._viewer.chunk(list(self._names), low, high))
