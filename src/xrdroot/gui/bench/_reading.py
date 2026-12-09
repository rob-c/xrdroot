"""Reading a tree a chunk at a time, so that a picture can be painted before the file is done.

A branch of ten million entries behind an XRootD door takes seconds to read whole, and a window
that shows nothing for three seconds has shown the reader nothing at all. So a read is made in
chunks: :meth:`Reading.step` reads the next one and answers whether the tree has more, and after
every step the workbench can paint the picture the entries read so far make. The first chunk is
the first slice - the thumbnails and the sparklines are drawn from it and never refined, because
a shape that is right at two hundred thousand entries does not need ten million to be worth
looking at.

A read is also where a column's memory is decided, and the decision is made once: the tree says
how many entries it has before the first chunk arrives, so the buffer the whole column goes into
is allocated then - one array of the width the file stored, one offset table above it for a
collection - and every chunk after it is written into the place it belongs. What a chunk costs is
a chunk, and what the column costs is the column; concatenating the whole of it again per chunk
is a copy of the tree for every two hundred thousand entries, which on a file of seventy-two
million is three hundred full copies and every one of them a gigabyte the reader never asked for.

What is safe from another thread, and what is not: a :class:`Reading` belongs to the thread that
drives it, and so does everything it writes into - the workbench's held values and masks, its
viewer and the file under it. One thread may step a reading to the end while the window's own
thread draws what is held already (:meth:`~xrdroot.gui.bench._kept.Held.column`, ``mask``,
``passing``, ``values`` and ``drawn`` all read what is there and never read the tree), but no two
threads may touch the held values at once: read the picture on the window's thread, or hand the
whole workbench to one thread at a time. That is the rule the window's worker will follow.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...jagged import Jagged
from ._format import count
from ._kept import SLICE, Column, Held

__all__ = ["Reading"]


class Reading:
    """One read of some expressions, a chunk of entries at a time.

    ``entries_read`` is where the read has reached and ``fraction`` the share of the tree that is,
    which is what the footer's bar and the statistics box say while it runs. A reading started
    again - after a cancel, or because the same picture was asked for twice - begins where the
    values already kept stop rather than at the first entry, so what a cancelled reading read is
    not read again.
    """

    def __init__(self, viewer: Any, expressions: Sequence[str], held: Held,
                 chunk: int = SLICE) -> None:  # fmt: skip
        self._viewer = viewer
        self._held = held
        #: The expressions this reading fills, in the order asked, each once.
        self.expressions = tuple(dict.fromkeys(str(one) for one in expressions))
        self._chunk = max(1, int(chunk))
        self._total = int(viewer.entries)
        self._rows = self._resume()
        self._done = not self.expressions or self._rows >= self._total
        self._cancelled = False
        #: What a picture drawn from these values is filled into, a chunk at a time, when the
        #: gesture that asked for the read is a picture: set by the job before its first step and
        #: never by the reading, because a read of its own is a read of no picture at all.
        self.painter: Any = None
        #: One buffer per expression, allocated from the first chunk and filled by the rest.
        self._stores: dict[str, _Store] = {}

    def _resume(self) -> int:
        """Where to start: the first entry no kept column of this reading has reached."""
        if not self.expressions:
            return 0
        rows = []
        for one in self.expressions:
            column = self._held.column(self._viewer, one)
            if column is None:
                return 0
            rows.append(column.rows)
        return min(rows)

    @property
    def total(self) -> int:
        """How many entries the tree holds: the whole of what this reading is a part of."""
        return self._total

    @property
    def label(self) -> str:
        """What the reader is told is happening: ``Reading lep_pt``.

        A reading is a job like any other - it is the one every other job's first steps are made
        of - so it answers the three things a face shows while it waits: this, the count of
        entries in :attr:`detail`, and the share of the tree in :attr:`fraction`.
        """
        return f"Reading {', '.join(self.expressions) or 'nothing'}"

    @property
    def detail(self) -> str:
        """How far the read has reached: ``12.4 of 72.8 million entries``, as the box says it."""
        return f"{count(self.entries_read)} of {count(self._total)} entries"

    @property
    def result(self) -> int:
        """The entries read, which is what ``run`` answers with; refused before the end."""
        if not self._done:
            raise UnsupportedFeatureError(
                f"the reading of {', '.join(self.expressions) or 'nothing'} has not finished, so "
                "it has no answer yet · step it until step() answers False, and its result is the "
                "entries it read"
            )
        return self.entries_read

    @property
    def entries_read(self) -> int:
        """How many entries have been read so far."""
        return min(self._rows, self._total)

    @property
    def fraction(self) -> float:
        """The share of the tree read so far, from nought to one: what a footer's bar shows.

        A reading that is over is all of itself, even when there was nothing to read; one that
        was cancelled where it stood is the share it had reached.
        """
        if self._done or self._total <= 0:
            return 1.0
        return min(1.0, self.entries_read / self._total)

    @property
    def done(self) -> bool:
        """Whether the whole tree has been read, which is when the picture is the whole picture."""
        return self._done

    @property
    def partial(self) -> bool:
        """Whether the picture painted now is a part of the whole one, as a first slice is."""
        return not self._done and not self._cancelled

    @property
    def cancelled(self) -> bool:
        """Whether somebody stopped this reading before its last chunk."""
        return self._cancelled

    def step(self) -> bool:
        """Read the next chunk, and answer whether the tree has entries after it.

        The chunk is one read of the tree - ``TTreeViewer.chunk`` - and what it read is added to
        the values kept, so the picture painted after this call is the picture of every entry
        read so far and of no others.
        """
        if self._cancelled or self._done:
            return False
        self._advance(min(self._rows + self._chunk, self._total))
        return not self._done

    def _advance(self, stop: int) -> None:
        """Read the entries up to ``stop`` into the buffers the column was given, and keep them.

        A reading whose values the budget will not hold stops before it has read a chunk it would
        have to throw away: reading a tree that nothing will remember is the pass the kept path
        exists to avoid, so the gesture that wanted the picture reads it the engine's way instead -
        a batch at a time, which is bounded by the batch and not by the tree.
        """
        low, read = self._rows, self._viewer.chunk(self.expressions, self._rows, stop)
        if not self._stores and not self._buffered(read, stop - low):
            if self.painter is not None:
                self._painted(read, low, stop)
                self._rows = stop
                self._abandoned()
            self._cancelled = True
            return
        for text, found in read.items():
            store = self._stores[text]
            store.add(found)
            self._held.keep(self._viewer, text, store.column())
        self._painted(read, low, stop)
        self._rows = stop
        self._done = self._rows >= self._total
        if not self._kept():
            self._abandoned()
            self._cancelled = True

    def _abandoned(self) -> None:
        """Give up on the picture this read was filling: what it holds is not the whole of one.

        A read the budget will not hold stops before it has read a chunk it would throw away, and
        the gesture that wanted the picture is answered by the engine instead - so a painting it
        had begun is marked abandoned and the workbench draws the picture the old way.
        """
        if self.painter is not None:
            self.painter.abandoned = True

    def _painted(self, read: dict[str, Any], low: int, stop: int) -> None:
        """Give the chunk just read to the picture it is a chunk of, if there is one.

        The mask is a slice of the one the selection is, because a picture is binned in the order
        the entries are read and a chunk is binned whole: an entry's answer to a cut is the same
        whether it is asked for a chunk at a time or all at once.
        """
        if self.painter is None:
            return
        keep = self.painter.passing[low:stop] if self.painter.passing is not None else None
        self.painter.feed(read, keep)

    def _buffered(self, read: dict[str, Any], rows: int) -> bool:
        """Give every expression a buffer for the whole read, or answer that the budget cannot.

        The tree's entry count is known before the first chunk, so what the columns will cost is
        known from the first chunk's own width: a column that is not going to fit is not half-read
        and then let go, it is never started.
        """
        stores = {text: self._carried(text, found, rows) for text, found in read.items()}
        if sum(one.nbytes for one in stores.values()) > self._held.budget:
            return False
        self._stores = stores
        return True

    def _carried(self, text: str, found: Any, rows: int) -> _Store:
        """The buffer for one expression, with what a cancelled reading already read in it.

        A reading begun again starts where the values kept stop, so the buffer it is given holds
        them from the first entry: what was read is copied into its place once, and not read again.
        An expression held *further* than that is carried only up to where this reading starts, so
        that what the next chunk writes is the entries it is a chunk of.
        """
        store = _Store.of(found, rows, self._total)
        held = self._held.column(self._viewer, text)
        if held is not None and self._rows and not store.rows:
            store.carry(held, min(held.rows, self._rows))
        return store

    def _kept(self) -> bool:
        """Whether any of what this reading read is held, and so whether reading on is worth it."""
        return any(self._held.column(self._viewer, one) is not None for one in self.expressions)

    def cancel(self) -> None:
        """Stop reading: what has been read stays kept, and a later reading resumes from there."""
        self._cancelled = True

    def run(self) -> int:
        """Read to the end, which is what a blocking gesture is: the entries read, in all."""
        while self.step():
            continue
        return self.entries_read


def _width(values: int) -> Any:
    """The narrowest integer an offset table reaching ``values`` values can be kept in.

    An offset is a count of values and not a byte position: a column of thirty-five million
    entries holds some hundreds of millions of values, which four bytes hold, where eight is a
    second copy of half the column. A tree long enough to need eight gets eight.
    """
    return np.int32 if values <= np.iinfo(np.int32).max else np.int64


def _wider(offsets: np.ndarray[Any, Any] | None, need: int) -> np.ndarray[Any, Any] | None:
    """The same offsets in a width that holds ``need`` values, when the one they have cannot."""
    if offsets is None or need <= int(np.iinfo(offsets.dtype).max):
        return offsets
    return offsets.astype(np.int64)


@dataclass
class _Store:
    """One expression's values over the whole tree, in one buffer filled a chunk at a time.

    ``content`` is allocated for every entry the tree holds - or, for a collection whose number of
    values is not known until it is read, for what the first chunk says the whole of it will be -
    and ``offsets`` for one more than the entries there are, because the entries do not change
    however many values they hold. Filling a chunk into its place is a write; rebuilding the
    column per chunk is a copy of the tree.
    """

    content: np.ndarray[Any, Any]
    offsets: np.ndarray[Any, Any] | None
    elements: int = 0
    rows: int = 0

    @classmethod
    def of(cls, values: Any, rows: int, total: int) -> _Store:
        """The buffer ``values`` - the first chunk of the read - says the whole column wants."""
        if isinstance(values, Jagged):
            content = np.asarray(values.content)
            share = content.size / rows if rows else 0.0
            #: A collection's values per entry are not known before the first chunk is read, so the
            #: room made for them is what that chunk found, with a little over for a tree whose
            #: entries are not all alike. A short guess grows by half, once, rather than per chunk.
            room = max(int(share * total * 1.05) + 1, content.size)
            return cls(np.empty(room, dtype=content.dtype),
                       np.zeros(int(total) + 1, dtype=_width(room)))  # fmt: skip
        content = np.asarray(values)
        return cls(np.empty((int(total), *content.shape[1:]), dtype=content.dtype), None)

    def add(self, values: Any) -> None:
        """Write one chunk into its place, which is where the last chunk stopped."""
        if self.offsets is not None:
            self._rows_in(values)
        else:
            chunk = np.asarray(values)
            self.content[self.rows : self.rows + len(chunk)] = chunk
            self.rows += len(chunk)
            self.elements = self.rows

    def carry(self, held: Column, rows: int) -> None:
        """Write the first ``rows`` entries of a column already read into this buffer."""
        if held.offsets is None:
            self.content[:rows] = held.content[:rows]
            self.rows = self.elements = rows
            return
        assert self.offsets is not None
        assert held.offsets is not None
        elements = int(held.offsets[rows])
        self._room(elements)
        self.content[:elements] = held.content[:elements]
        self.offsets[: rows + 1] = held.offsets[: rows + 1]
        self.elements, self.rows = elements, rows

    def _rows_in(self, values: Any) -> None:
        """A chunk of a collection: its values, and the offsets saying where each entry's run is."""
        content = np.asarray(values.content)
        offsets = np.asarray(values.offsets, dtype=np.int64)
        self._room(self.elements + content.size)
        assert self.offsets is not None
        self.content[self.elements : self.elements + content.size] = content
        self.offsets[self.rows : self.rows + offsets.size] = offsets - offsets[0] + self.elements
        self.elements += content.size
        self.rows += offsets.size - 1

    def _room(self, need: int) -> None:
        """Make room for ``need`` values, keeping what is there: a short guess grows by half."""
        self.offsets = _wider(self.offsets, need)
        if need <= self.content.size:
            return
        bigger = np.empty(max(need, int(self.content.size * 1.5) + 1), dtype=self.content.dtype)
        bigger[: self.elements] = self.content[: self.elements]
        self.content = bigger

    def column(self) -> Column:
        """What has been filled so far, as a window onto the one buffer."""
        offsets = None if self.offsets is None else self.offsets[: self.rows + 1]
        return Column(self.content[: self.elements], offsets, self.rows)

    @property
    def nbytes(self) -> int:
        """What this store costs: the buffers it was given, which is what the budget pays for."""
        return int(self.content.nbytes) + (0 if self.offsets is None else int(self.offsets.nbytes))
