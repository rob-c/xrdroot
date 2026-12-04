"""Reading a tree a chunk at a time, so that a picture can be painted before the file is done.

A branch of ten million entries behind an XRootD door takes seconds to read whole, and a window
that shows nothing for three seconds has shown the reader nothing at all. So a read is made in
chunks: :meth:`Reading.step` reads the next one and answers whether the tree has more, and after
every step the workbench can paint the picture the entries read so far make. The first chunk is
the first slice - the thumbnails and the sparklines are drawn from it and never refined, because
a shape that is right at two hundred thousand entries does not need ten million to be worth
looking at.

The same reading is what the ordinary gestures run to the end: ``show``, ``plot_axes`` and the
plot button drive :meth:`Reading.run`, so nothing that existed before this module behaves any
differently - a blocking call is a reading nobody watches. What the chunking buys is the hook the
window's worker thread drives: a face reads a chunk, paints, and asks the reader whether it may
carry on; a gesture that made the read pointless calls :meth:`Reading.cancel`, and what had been
read is still kept and still resumable, because cancelling a reading is not undoing one.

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
from typing import Any

from ...errors import UnsupportedFeatureError
from ._format import count
from ._kept import SLICE, Held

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
        """Read the entries up to ``stop`` and keep them.

        A reading whose values the budget will not hold stops where it is: reading a tree that
        nothing will remember is the pass the kept path exists to avoid, so the gesture that
        wanted the picture reads it the engine's way instead.
        """
        read = self._viewer.chunk(self.expressions, self._rows, stop)
        for text, found in read.items():
            self._held.remember(self._viewer, text, found, stop)
        self._rows = stop
        self._done = self._rows >= self._total
        if not self._kept():
            self._cancelled = True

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
