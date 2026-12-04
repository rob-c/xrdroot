"""The face's end of a workbench: sends gestures, drains events, and owns the process.

A window talks to a :class:`Service` and nothing else. There are two, and they answer the same
four things - ``send`` a gesture and get its ticket, ``cancel`` one, ``events`` for what has
happened since the last look, and ``fileno`` for what to watch when there is nothing to look at
yet - so a face written against one is a face written against the other, and a test that runs
the loop inline is a test of the same rules the process obeys.

:class:`InlineService` is the loop in this process, advanced one step by :meth:`InlineService.turn`:
no thread, no pipe, no clock, so a test says exactly how many steps of a job happen before the
next message is dealt with. :class:`ProcessService` is the loop in a child started with
``multiprocessing``'s ``spawn``, over one duplex pipe, and it is the one a window uses: a step
of a job is a step in another process, so the window's own event loop never waits for one.

**A child that dies is replaced.** The pipe reports end-of-file, or the process says it is not
alive, and every ticket still outstanding is answered ``refused`` with a sentence. The loop
writes the session after every gesture that changed it, and the replacement child's first act
is to reopen it, so the tree, the cuts and the steps come back and the reader asks again only
for what the gesture that was running would have answered.
"""

from __future__ import annotations

import multiprocessing
import pathlib
import shutil
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

from ...errors import UnsupportedFeatureError
from ._service import (
    CANCELLED,
    DONE,
    PROGRESS,
    READY,
    REFUSED,
    Cancel,
    Done,
    Event,
    Loop,
    Request,
)
from ._snapshot import Snapshot, Toggles
from .workbench import Workbench

__all__ = ["Delivery", "InlineService", "ProcessService", "Service"]

#: How long a child is given to leave of its own accord, and again after being terminated: a
#: step of a job is at most a second or two, and a child that has not noticed the stop by then
#: is not going to.
GRACE = 2.0

#: What a ticket is answered with when the process it was sent to has died.
DIED = (
    "the workbench's process stopped answering while it was asked for {verb} · it was killed or "
    "it crashed, so a new one was started and the session it had written was reopened - the "
    "answer to this request was lost, so ask again"
)


class Service(Protocol):
    """What a face may do with a workbench that may be in another process.

    ``snapshot`` is the last state the service has seen, ``send`` asks for a gesture and answers
    its ticket, ``cancel`` drops a ticket or a lane, ``events`` is everything that has happened
    since the last call, ``fileno`` is the descriptor to watch for the next event - ``None`` when
    there is nothing to watch - and ``close`` puts down whatever is behind the service.
    """

    @property
    def snapshot(self) -> Snapshot | None:
        """The workbench as the last event that had one left it."""

    def send(self, lane: str, verb: str, *args: Any, **kwargs: Any) -> int:
        """Ask for one gesture in one lane, and answer the ticket its events will carry."""

    def cancel(self, ticket_or_lane: int | str) -> None:
        """Drop one ticket's request, or every request waiting in one lane."""

    def events(self) -> list[Event]:
        """Everything waiting, with only the newest ``progress`` of each ticket."""

    def fileno(self) -> int | None:
        """The descriptor to watch for the next event, or ``None`` when there is none."""

    def close(self) -> None:
        """Let go of the workbench: its job dropped and its files closed."""


@dataclass
class Delivery:
    """What a face has been handed: every event but the superseded progress of a ticket.

    A read reports once a step and a window repaints twice a second, so the queue of progress
    events is not what it wants: it wants the newest, and it wants it in the place in the order
    where the newest happened. Every other kind is kept, because a done, a refusal and a cancel
    are each a fact a face has to act on and none of them is repeated.
    """

    #: The state as the newest ready or done left it.
    snapshot: Snapshot | None = None
    #: Every event not yet taken, oldest first.
    events: list[Event] = field(default_factory=list)

    def accept(self, events: Iterable[Event]) -> None:
        """Take one batch of events: keep them, and keep the snapshot they carry if any."""
        for event in events:
            if event.kind == READY:
                self.snapshot = cast("Snapshot", event.payload)
            if event.kind == DONE:
                self.snapshot = cast("Done", event.payload).snapshot
            self.events.append(event)

    def take(self) -> list[Event]:
        """Everything waiting, and nothing of it left behind."""
        newest = {one.ticket: at for at, one in enumerate(self.events) if one.kind == PROGRESS}
        kept = [one for at, one in enumerate(self.events)
                if one.kind != PROGRESS or newest[one.ticket] == at]  # fmt: skip
        self.events = []
        return kept


class InlineService:
    """The loop in this process, advanced one step at a time by a caller and by nothing else.

    This is what a test of the loop's rules uses, and what a face with no process to spare may
    use: :meth:`turn` is one turn of the loop - every waiting message, then one step of the job
    in flight - so how many steps of a job happen before a cancel is dealt with is a number the
    test says and not a race it waits for.
    """

    def __init__(self, bench: Workbench | None = None, *, session: pathlib.Path | None = None,
                 toggles: Toggles | None = None) -> None:  # fmt: skip
        #: The loop itself, which a test may read to see what is in flight and what waits.
        self.loop = Loop(bench, session=session, toggles=toggles)
        self._delivery = Delivery()
        self._delivery.accept([Event(0, READY, self.loop.begin())])

    @property
    def snapshot(self) -> Snapshot | None:
        """The workbench as the last gesture that finished left it."""
        return self._delivery.snapshot

    def send(self, lane: str, verb: str, *args: Any, **kwargs: Any) -> int:
        """Ask for one gesture and answer its ticket; nothing is worked on until :meth:`turn`."""
        return self.loop.post(lane, verb, *args, **kwargs)

    def cancel(self, ticket_or_lane: int | str) -> None:
        """Drop one ticket's request, or every request waiting in one lane."""
        self.loop.cancelling(ticket_or_lane)

    def turn(self) -> bool:
        """Take one turn of the loop, and answer whether anything moved."""
        moved = self.loop.turn()
        self._delivery.accept(self.loop.take())
        return moved

    def settle(self, turns: int = 100_000) -> None:
        """Turn until nothing is in flight and nothing waits: what a test says to finish a gesture.

        Refused in a sentence rather than turning for ever when a job makes no progress: a test
        that hangs has told nobody what is wrong, and this is the same file that says a step is
        bounded.
        """
        for _ in range(turns):
            if not self.turn() and self.loop.idle:
                return
        raise UnsupportedFeatureError(
            f"the workbench's loop did not settle in {turns} turns · a job that makes no "
            "progress, or a verb that waits for a job that never ends, is what this means"
        )

    def events(self) -> list[Event]:
        """Everything waiting, with only the newest ``progress`` of each ticket."""
        self._delivery.accept(self.loop.take())
        return self._delivery.take()

    def fileno(self) -> int | None:
        """``None``: the loop is stepped by the caller, so there is no descriptor to watch."""
        return None

    def close(self) -> None:
        """Let go of the workbench: its job dropped and its files closed."""
        self.loop.close()


class _Child(Protocol):
    """The little of a process this file asks for, so that the ending can be tested without one."""

    def join(self, timeout: float | None = None) -> None:
        """Wait for it to end."""

    def is_alive(self) -> bool:
        """Whether it is still running."""

    def terminate(self) -> None:
        """Signal it to stop."""

    def kill(self) -> None:
        """Kill it outright."""


class ProcessService:
    """The loop in a child of its own, and the one duplex pipe the face talks to it over.

    ``spawn`` is the start method, not ``fork``: a forked child inherits whatever lock, thread
    or file another part of the process happened to hold, and the reader's window is a process
    with a great many of all three. ``spawn`` re-imports this package in the child, so the
    parent's own ``sys.path`` is handed over with the pipe: the engine trees are on pytest's
    ``pythonpath`` rather than installed, and a child that guessed its imports would fail only
    where it matters.
    """

    def __init__(self) -> None:
        self._folder = pathlib.Path(tempfile.mkdtemp(prefix="xrdroot-bench-"))
        #: Where the loop writes its session, so that a replacement child can reopen it.
        self._session = self._folder / "session.json"
        self._context = multiprocessing.get_context("spawn")
        self._delivery = Delivery()
        self._ticket = 0
        self._outstanding: dict[int, tuple[str, str]] = {}
        self._queue: list[Request | Cancel] = []
        self._ready = False
        self._process: Any = None
        self._here: Any = None
        self._start()

    @property
    def snapshot(self) -> Snapshot | None:
        """The workbench as the last event that had one left it."""
        return self._delivery.snapshot

    # -- what the child is told -----------------------------------------------------------

    def send(self, lane: str, verb: str, *args: Any, **kwargs: Any) -> int:
        """Ask for one gesture, queuing it until the child says it has started.

        A request sent before ``ready`` is held here and handed over when the child says it is
        there: the child's first act is to reopen a session, and a gesture that arrived during
        it must not be answered by a workbench that is not open yet.
        """
        self._ticket += 1
        request = Request(self._ticket, str(lane), str(verb), tuple(args), dict(kwargs))
        self._outstanding[request.ticket] = (request.verb, request.lane)
        self._crossing(request)
        return request.ticket

    def cancel(self, ticket_or_lane: int | str) -> None:
        """Drop one ticket's request, or every request waiting in one lane."""
        if isinstance(ticket_or_lane, int):
            self._outstanding.pop(ticket_or_lane, None)
        else:
            for ticket, (_verb, lane) in list(self._outstanding.items()):
                if lane == ticket_or_lane:
                    del self._outstanding[ticket]
        self._crossing(Cancel(ticket_or_lane))

    def _crossing(self, message: Request | Cancel) -> None:
        """Hand one message to the child, or hold it until the child is ready for it.

        A pipe whose other end has died fails on the write, and a face must not meet that as an
        exception from ``send``: the child is replaced here, the requests it owed are refused and
        this one is queued for the one that takes its place.
        """
        if not self._ready:
            self._queue.append(message)
            return
        try:
            self._here.send(message)
        except OSError:
            self._replaced()
            self._queue.append(message)

    # -- what the child says --------------------------------------------------------------

    def events(self) -> list[Event]:
        """Everything the child has said since the last call, and a refusal when it has died."""
        if self._process is not None:
            try:
                self._drain()
            except (EOFError, OSError):
                self._replaced()
            else:
                if not self._here.poll() and not self._process.is_alive():
                    self._replaced()
        return self._delivery.take()

    def _drain(self) -> None:
        """Take every event the pipe already holds, without waiting for another."""
        while self._here.poll():
            self._accept(self._here.recv())

    def _accept(self, event: Event) -> None:
        """Take one event: hand it on, and note what it says about the child and its tickets."""
        self._delivery.accept([event])
        if event.kind in (DONE, REFUSED, CANCELLED):
            self._outstanding.pop(event.ticket, None)
        if event.kind == READY:
            self._ready = True
            waiting, self._queue = self._queue, []
            for message in waiting:
                self._here.send(message)

    def _replaced(self) -> None:
        """A child that died: refuse what it owed an answer, and start one that reopens the session.

        The refusal is a sentence per ticket and not a silence, because a face waiting for an
        answer that will never come is a turning mark that never stops. The new child reads the
        session the old one wrote, so what the reader had - the tree, the cuts, the steps - is
        back before the first gesture is asked again.
        """
        self._ending()
        for ticket, (verb, _lane) in sorted(self._outstanding.items()):
            self._delivery.accept([Event(ticket, REFUSED, DIED.format(verb=verb))])
        self._outstanding.clear()
        self._start()

    # -- the child's life -----------------------------------------------------------------

    def _start(self) -> None:
        """Start one child over a fresh pipe, with this process's own import path."""
        here, there = self._context.Pipe(duplex=True)
        self._process = self._context.Process(
            target=_child_main,
            args=(there, list(sys.path), str(self._session)),
            name="xrdroot-bench",
            daemon=True,
        )
        self._here = here
        self._ready = False
        self._process.start()
        # The child owns this end now: a parent that kept it open would never see end-of-file,
        # and would wait for a child that had died for as long as the window was open.
        there.close()

    def _ending(self) -> None:
        """Put down the child this service started, and the pipe to it.

        Called only while there is a child: a service whose child has already been put down has no
        pipe either, and asking it to close what it does not hold is what makes a second close
        do nothing at all.
        """
        process, self._process = self._process, None
        _ending(process)
        here, self._here = self._here, None
        here.close()

    def fileno(self) -> int | None:
        """The pipe's descriptor, which is what a window watches for the next event."""
        return None if self._here is None else int(self._here.fileno())

    @property
    def pid(self) -> int | None:
        """The pid of the child the loop is running in, or ``None`` once this service is closed."""
        return None if self._process is None else int(self._process.pid)

    def close(self) -> None:
        """Ask the child to stop, wait for it, make it stop, and leave no child and no file.

        The ask is a ``None`` down the pipe, which the loop reads as "stop" between two steps;
        what follows is a child that has not noticed, terminated and then killed, each with
        :data:`GRACE` seconds to be enough. Nothing is left running and no pipe is left open.
        """
        process, self._process = self._process, None
        if process is not None:
            try:
                self._here.send(None)
            except (OSError, ValueError):
                pass
            _ending(process)
            here, self._here = self._here, None
            here.close()
        shutil.rmtree(self._folder, ignore_errors=True)


def _ending(child: _Child) -> None:
    """Ask a child to go and make it go: a grace to leave, terminate, a grace, kill, join.

    A stub of a child is enough to test this, which is why it takes a protocol rather than a
    ``Process``: the three manners of ending are only all needed by a child that has stopped
    reading its pipe, and such a child cannot be written on purpose without one.
    """
    for manner in (None, child.terminate, child.kill):
        if manner is not None:
            manner()
        child.join(GRACE)
        if not child.is_alive():
            return


def _child_main(here: Any, sys_path: list[str], session: str) -> None:
    """A child's whole life: the parent's import path, then the loop, then the pipe until it ends.

    ``spawn`` re-imports this package here, and the engine trees are on the parent's
    ``pythonpath`` rather than installed, so the path that found them there is put back before
    anything else is imported. What follows is the loop and nothing of its own, so that every
    line of a child's behaviour is a line an in-process test also runs.
    """
    sys.path[:] = sys_path
    Loop(session=pathlib.Path(session)).serve(here)
