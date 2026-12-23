"""ROOT's diagnostics of a frame's entry range: the words of a range past the data.

``RDatasetSpec.WithGlobalRange`` asks a frame for a range of entries, which a frame here
reads as a :class:`~xrdroot.rdf.distributed.Window` over the data. ROOT's
``RLoopManager::Run`` warns when the range ends past the data, and its reader -
``TTreeReader`` in one thread, ``TTreeProcessorMT`` in several - refuses a range that
begins past it; a window reads what there is of the range and says nothing. So the words
are said where ROOT says them: at the beginning of the loop that asked for the range,
which is the one moment a source's ``begin_loop`` is given.
"""

from __future__ import annotations

from typing import Any

from ...rdf.distributed import Window

__all__ = ["EntryRange"]

#: ROOT's warning, in ``RLoopManager::Run``, that the range asked for ends past the data.
STOPPED_EARLY = (
    "RDataFrame stopped processing after {} entries, whereas an entry range "
    "(begin={},end={}) was requested. Consider adjusting the end value of the entry range "
    "to a maximum of {}."
)

#: ROOT's error, from ``TTreeReader::SetEntryBase``, that the range begins past the data.
BEYOND_THE_END = (
    "The beginning entry specified via SetEntriesRange ({}) is equal to or beyond the total "
    "number of entries in the dataset ({}). Make sure to specify a beginning entry lower "
    "than the number of available entries."
)

#: ROOT's error, from ``TTreeReader::SetEntriesRange``, of the first entry it cannot reach.
NO_SUCH_ENTRY = "Error setting first entry {}: cannot access chain element"

#: ROOT's ``std::runtime_error`` of a loop whose reader could not be started.
READER_FAILED = "Something went wrong in initializing the TTreeReader."

#: ROOT's ``std::runtime_error`` of a reader that could not reach the entry asked for: one
#: thread walks to the end and the reader answers ROOT's ``kEntryNotFound`` (3).
READER_STATUS = "An error was encountered while processing the data. TTreeReader status code is: 3"

#: ROOT's ``std::logic_error`` of a range that begins past the data, in a multi-threaded run.
PROCESSOR_RANGE = (
    "A range of entries was passed in the creation of the TTreeProcessorMT, but the starting "
    "entry ({}) is larger than the total number of entries ({}) in the dataset."
)


class EntryRange(Window):
    """A window of the data that says what ROOT says of the range it was asked for.

    ``start`` and ``stop`` are what the data has of the range; ``asked`` is the range the
    specification named, unclamped, its end being ``None`` when it names none. ROOT makes
    the warning once per run of a loop, and the refusal of a range past the data every run.
    """

    def __init__(
        self, inner: Any, start: int, stop: int, asked: tuple[int, int | None], implicit: bool
    ) -> None:
        super().__init__(inner, start, stop)
        self.asked = asked
        #: Whether the loop's workers are ``EnableImplicitMT``'s, which cut the data into
        #: ranges of their own before any reader of one walks it.
        self.implicit = implicit
        #: Whether the loop has been warned: ROOT's ``Run`` makes its warning once.
        self.warned = False

    def change(self, inner: Any, start: int, stop: int) -> None:
        """Show another range - a task's, or the next one of ``ChangeBeginAndEndEntries`` -
        which is the range the next loop is judged by, and of which no loop has been told."""
        super().change(inner, start, stop)
        self.asked = (start, stop)
        self.warned = False

    def begin_loop(self) -> None:
        super().begin_loop()
        entries = len(self.inner)
        begin, end = self.asked
        if begin >= entries and end != begin:
            self._began_past_the_end(begin, entries)
        if self.warned or end is None or int(end) <= entries or self.stop <= self.start:
            return
        self.warned = True
        from ..core.messages import Warning

        Warning("RDataFrame::Run",
                STOPPED_EARLY.format(self.stop - self.start, begin, int(end), entries))  # fmt: skip

    def _began_past_the_end(self, begin: int, entries: int) -> None:
        """ROOT's refusal of a range that begins at or past the last entry of the data."""
        from ..core.messages import Error

        if self.implicit:
            raise RuntimeError(PROCESSOR_RANGE.format(begin, entries))
        Error("TTreeReader::SetEntryBase()", BEYOND_THE_END.format(begin, entries))
        if begin == entries:
            raise RuntimeError(READER_STATUS)
        Error("TTreeReader::SetEntriesRange()", NO_SUCH_ENTRY.format(begin))
        raise RuntimeError(READER_FAILED)
