"""Baskets fetched before they are asked for, when a file is far away.

A loop over a remote tree asks for one basket of one branch, waits a round trip for
it, unpacks it, and asks for the next: the link stands idle while the loop works, and
the loop while the link does. Measured on the two gigabytes of one public dimuon
sample, that was a fifteenth of what the same link carries when it is kept busy.

ROOT answers this with its ``TTreeCache`` - learn which branches a loop reads, and bring
the baskets those will want next in one vector read - and this does the same. A
:class:`Stream` belongs to one open file. It watches the baskets its branches ask for;
once a branch has asked for two in a row it is being walked, and from then on the
baskets every walked branch wants next are fetched in the order of their entries, over
a few connections at once, and unpacked on the threads that fetched them.

Nothing is fetched for a reader that jumps about, and how far ahead a stream reads
grows with what has been used of it, so the first page of a tree still costs a page.
A fetch that fails is no error: the basket is read again the ordinary way, which says
what is wrong if anything still is.
"""

from __future__ import annotations

import queue
import threading
from bisect import bisect_right
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import Future
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .objects import BranchRecord

__all__ = ["BUDGET", "CONNECTIONS", "GROUP", "Stream", "vector_read"]

#: Connections one file is streamed over. ROOT's loop opens one for each of its threads.
CONNECTIONS = 6

#: Bytes asked for in one vector read, on one connection.
GROUP = 2 << 20

#: The most bytes on their way or waiting to be used, however far a loop has come.
BUDGET = 96 << 20

#: How often the others may have to go short, for each branch there is, before what is kept
#: for a branch nobody has asked for in that time is let go.
PATIENCE = 16

#: One basket on its way: its seek point, its length, whether its entries are indexed.
Wanted = tuple[int, int, bool]


def vector_read(handle: Any) -> Callable[[Any], list[bytes]] | None:
    """The vector read of an open file, under whatever buffering it is wrapped in."""
    raw = getattr(handle, "raw", handle)
    return getattr(getattr(raw, "file", raw), "readv", None)


class _Lines:
    """The connections of one stream, each with a thread of its own.

    The threads are daemons, and hold nothing of the stream's but the queue: a program
    that ends in the middle of a loop must not wait for megabytes nobody will read.
    """

    def __init__(self, reopen: Callable[[], Any], parse: Callable[[bytes, bool], Any]) -> None:
        self._reopen = reopen
        self._parse = parse
        self._jobs: queue.SimpleQueue[tuple[list[Wanted], list[Future[Any]]] | None]
        self._jobs = queue.SimpleQueue()
        self._started = 0

    def fetch(self, wanted: list[Wanted]) -> list[Future[Any]]:
        """One vector read of these baskets, and the promise of each."""
        promises: list[Future[Any]] = [Future() for _ in wanted]
        if self._started < CONNECTIONS:
            self._started += 1
            threading.Thread(target=self._run, daemon=True, name="xrdroot-stream").start()
        self._jobs.put((wanted, promises))
        return promises

    def _run(self) -> None:
        handle = None
        while (job := self._jobs.get()) is not None:
            wanted, promises = job
            try:
                handle = handle if handle is not None else self._reopen()
                self._bring(handle, wanted, promises)
            except Exception as why:  # whoever wants the basket reads it the ordinary way
                for promise in promises:
                    if not promise.done():
                        promise.set_exception(why)
        if handle is not None:
            handle.close()

    def _bring(self, handle: Any, wanted: list[Wanted], promises: list[Future[Any]]) -> None:
        read = vector_read(handle)
        assert read is not None  # a stream is made only over a handle that has one
        bodies = read([(seek, size) for seek, size, _ in wanted])
        for (_, _, indexed), body, promise in zip(wanted, bodies, promises, strict=True):
            promise.set_result(self._parse(bytes(body), indexed))

    def close(self) -> None:
        """Let the threads go, each closing its connection; what was queued is dropped."""
        while not self._jobs.empty():
            self._jobs.get()
        for _ in range(self._started):
            self._jobs.put(None)


class _Walk:
    """One branch being read: where the reader is, and what is on its way to it."""

    __slots__ = ("record", "entries", "seeks", "sizes", "indexed", "expected", "ahead",
                 "coming", "idle")  # fmt: skip

    def __init__(self, record: BranchRecord) -> None:
        #: Held, so that no other branch is ever taken for this one by its ``id``.
        self.record = record
        self.entries: Sequence[int] = record.basket_entry
        self.seeks: Sequence[int] = record.basket_seek
        self.sizes: Sequence[int] = record.basket_bytes
        self.indexed = record.entry_offset_len > 0
        #: The basket a reader going through them in order asks for next.
        self.expected = -1
        #: The first basket not yet sent for; none while the branch is not being walked.
        self.ahead: int | None = None
        self.coming: dict[int, Future[Any]] = {}
        #: How often another branch went short since this one was last asked for.
        self.idle = 0

    def more(self) -> bool:
        """Is there a basket to send for? One kept inside the branch has no seek point."""
        return (
            self.ahead is not None and self.ahead < len(self.seeks) and self.seeks[self.ahead] > 0
        )

    def starts(self) -> int:
        """The entry the next basket to send for begins at."""
        assert self.ahead is not None
        return self.entries[self.ahead]


class Stream:
    """The baskets of one remote file's branches, sent for ahead of the loop reading them."""

    def __init__(self, reopen: Callable[[], Any], parse: Callable[[bytes, bool], Any]) -> None:
        self._lines = _Lines(reopen, parse)
        self._walks: dict[int, _Walk] = {}
        #: Bytes sent for and not yet taken, and bytes taken since the stream began.
        self._waiting = 0
        self._used = 0

    @classmethod
    def over(cls, handle: Any, reopen: Any, parse: Callable[[bytes, bool], Any]) -> Stream | None:
        """A stream beside an open file, if it can be opened again and read in vectors."""
        if reopen is None or vector_read(handle) is None:
            return None
        return cls(reopen, parse)

    def take(self, record: BranchRecord, index: int) -> Any:
        """Basket ``index`` of a branch, or ``None`` for the caller to read it itself.

        ``None`` is the answer to a branch's first request and to one out of order.
        """
        walk = self._walks.get(id(record))
        if walk is None:
            walk = self._walks[id(record)] = _Walk(record)
        if index not in walk.coming:
            self._forget(walk)
            if index != walk.expected:
                return None
            walk.ahead = index
        walk.idle = 0
        self._skip(walk, index)
        self._send()
        if index not in walk.coming:
            self._short(walk)
        return self._arrived(walk, index)

    def expect(self, records: Iterable[BranchRecord], entry: int) -> None:
        """A loop is about to read these branches in order from ``entry``: they are walked from
        there already, and what they want first is sent for together - where each would have
        waited for a basket of its own, one after another."""
        for record in records:
            index = bisect_right(record.basket_entry, entry, 0, len(record.basket_seek)) - 1
            if index >= 0:
                walk = self._walks.setdefault(id(record), _Walk(record))
                if index not in walk.coming:
                    self._forget(walk)
                    walk.expected = walk.ahead = index
        self._send()

    def served(self, record: BranchRecord, last: int) -> None:
        """The caller read a branch's baskets up to ``last`` itself."""
        self._walks[id(record)].expected = last + 1

    def _arrived(self, walk: _Walk, index: int) -> Any:
        promise = walk.coming.pop(index, None)
        if promise is None:
            return None
        walk.expected = index + 1
        self._waiting -= walk.sizes[index]
        self._used += walk.sizes[index]
        try:
            return promise.result()
        except Exception:  # the caller's own read says what is wrong, if it still is
            self._forget(walk)
            return None

    def _forget(self, walk: _Walk) -> None:
        """Drop all that is on its way to a branch, which is no longer being walked."""
        self._skip(walk, len(walk.sizes))
        walk.ahead = None

    def _skip(self, walk: _Walk, index: int) -> None:
        """Drop the baskets before ``index``, which a reader in order has gone past."""
        for passed in [at for at in walk.coming if at < index]:
            del walk.coming[passed]
            self._waiting -= walk.sizes[passed]

    def _send(self) -> None:
        """Send for what the walked branches want next, a vector read at a time, for as long
        as another fits in what this stream has earned."""
        room = min(BUDGET, 2 * GROUP + 2 * self._used)
        while self._waiting + GROUP <= room:
            group = self._group(self._walks.values())
            if not group:
                return
            self._order(group)

    def _order(self, group: list[tuple[_Walk, int]]) -> None:
        promises = self._lines.fetch(
            [(walk.seeks[at], walk.sizes[at], walk.indexed) for walk, at in group]
        )
        for (walk, at), promise in zip(group, promises, strict=True):
            walk.coming[at] = promise

    def _short(self, walk: _Walk) -> None:
        """Send for what ``walk`` waits for, though the others' baskets fill what there is.

        A loop that reads its branches a stretch at a time asks for all it wants of one while
        the others' baskets wait their turn, so theirs are kept: only a branch that stays
        unasked for while the rest go short again and again has been done with.
        """
        for other in self._walks.values():
            other.idle += other is not walk
            if other.idle > PATIENCE * len(self._walks):
                self._forget(other)
                other.idle = 0
        self._order(self._group([walk]))

    def _group(self, walks: Iterable[_Walk]) -> list[tuple[_Walk, int]]:
        """The next baskets of ``walks`` in the order of their entries: one request's."""
        group: list[tuple[_Walk, int]] = []
        size = 0
        while size < GROUP:
            walk = min(filter(_Walk.more, walks), key=_Walk.starts, default=None)
            if walk is None:
                break
            assert walk.ahead is not None
            group.append((walk, walk.ahead))
            size += walk.sizes[walk.ahead]
            walk.ahead += 1
        self._waiting += size
        return group

    def close(self) -> None:
        self._walks.clear()
        self._lines.close()
