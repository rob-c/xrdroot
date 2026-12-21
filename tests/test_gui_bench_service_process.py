"""The workbench's loop in a child of its own: the start, the close, and the death it recovers from.

These tests are few and each is bounded by a deadline, because they start a real process: what
they wait on is the pipe - ``select`` on :meth:`ProcessService.fileno` - and a run that hangs
fails at the deadline instead of being waited out. The rules a face waits by are tested in
``test_gui_bench_service.py``, against the same loop stepped in this process.
"""

from __future__ import annotations

import dataclasses
import multiprocessing
import os
import select
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest

from xrdroot.gui.bench._client import InlineService, ProcessService, _child_main, _ending
from xrdroot.gui.bench._demo import write_demo
from xrdroot.gui.bench._service import CANCELLED as _CANCELLED
from xrdroot.gui.bench._service import DONE, READY, REFUSED, Event, Request
from xrdroot.gui.bench._snapshot import Snapshot
from xrdroot.gui.bench.workbench import Workbench

#: How long any one of these waits for the child before it calls the child stuck. Generous: this
#: machine runs everything at once, and a test that fails on a slow machine teaches nothing.
DEADLINE = 60.0


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return Path(write_demo(tmp_path_factory.mktemp("process")))


def _until(service: Any, ticket: int, kind: str, deadline: float = DEADLINE) -> Event:
    """Wait, on the pipe and never on a clock, for one event of one kind and one ticket."""
    end = time.monotonic() + deadline
    while True:
        for event in service.events():
            if event.ticket == ticket and event.kind == kind:
                return cast("Event", event)
        left = end - time.monotonic()
        assert left > 0, f"the child said nothing of {kind!r} for ticket {ticket} in {deadline}s"
        select.select([service.fileno()], [], [], left)


def _alike(one: Any, other: Any) -> bool:
    """Whether two pieces of a picture are the same, arrays compared value by value."""
    if isinstance(one, tuple):
        return _tuples_alike(one, other)
    if isinstance(one, np.ndarray) or isinstance(other, np.ndarray):
        return bool(np.array_equal(one, other, equal_nan=True))
    if dataclasses.is_dataclass(one) and not isinstance(one, type):
        return _dataclasses_alike(one, other)
    return one is other if one is None or other is None else bool(one == other)


def _tuples_alike(one: Any, other: Any) -> bool:
    """Whether two tuples agree element by element, and are the same length."""
    if not isinstance(other, tuple) or len(one) != len(other):
        return False
    return all(_alike(ours, theirs) for ours, theirs in zip(one, other, strict=True))


def _dataclasses_alike(one: Any, other: Any) -> bool:
    """Whether two dataclasses are of one type and agree field by field."""
    if type(one) is not type(other):
        return False
    return all(_alike(getattr(one, field.name), getattr(other, field.name))
               for field in dataclasses.fields(one))  # fmt: skip


def _fields_alike(one: Any, other: Any) -> None:
    """Say which field of two dataclasses differs, if one does."""
    assert type(one) is type(other), f"{type(one)} is not {type(other)}"
    for field in dataclasses.fields(one):
        ours, theirs = getattr(one, field.name), getattr(other, field.name)
        assert _alike(ours, theirs), f"{field.name}: {ours!r} is not {theirs!r}"


def _gone(pid: int, deadline: float = DEADLINE) -> bool:
    """Whether a process is gone, asked of the system and not of the object that started it."""
    end = time.monotonic() + deadline
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.01)
    return False


def test_the_child_starts_and_says_ready_with_a_snapshot() -> None:
    service = ProcessService()
    try:
        ready = _until(service, 0, READY)
        assert isinstance(ready.payload, Snapshot)
        assert ready.payload.status.startswith("no file is open yet")
        assert service.fileno() is not None
        assert service.pid is not None
        assert service.snapshot == ready.payload
    finally:
        service.close()


def test_a_picture_from_the_child_is_the_picture_the_workbench_makes_here(demo: Path) -> None:
    here = Workbench()
    here.open(demo)
    mine = here.show("m")
    service = ProcessService()
    try:
        opened = service.send("", "opening", str(demo))
        _until(service, opened, DONE)
        drawn = service.send("", "showing", "m")
        done = _until(service, drawn, DONE)
    finally:
        service.close()
    _fields_alike(done.payload.result, mine)
    assert done.payload.snapshot.expression == "m"
    assert done.payload.snapshot.current == "demo.root:events"


def test_a_request_sent_before_ready_is_answered(demo: Path) -> None:
    service = ProcessService()
    try:
        ticket = service.send("", "opening", str(demo))
        done = _until(service, ticket, DONE)
        assert done.payload.result is not None
        assert done.payload.snapshot.files[0].name == "demo.root"
    finally:
        service.close()


def test_a_clean_close_leaves_no_child_behind(demo: Path) -> None:
    service = ProcessService()
    ticket = service.send("", "opening", str(demo))
    _until(service, ticket, DONE)
    pid = service.pid
    assert pid is not None
    service.close()
    assert _gone(pid), f"the child {pid} is still running after close()"
    assert service.pid is None
    assert service.fileno() is None


def test_the_service_is_done_with_after_it_is_closed() -> None:
    service = ProcessService()
    service.close()
    service.close()
    assert service.events() == []
    assert service.fileno() is None
    assert service.pid is None


def test_events_over_a_pipe_that_has_died_start_a_new_child() -> None:
    service = ProcessService()
    try:
        _until(service, 0, READY)
        lost = service.send("", "paging", 0, 2)
        service._here = _Broken(service._here)
        refused = _until(service, lost, REFUSED)
        assert "stopped answering" in refused.payload
        assert isinstance(_until(service, 0, READY).payload, Snapshot)
    finally:
        service.close()


def test_a_close_over_a_pipe_that_has_died_does_not_raise() -> None:
    service = ProcessService()
    _until(service, 0, READY)
    pid = service.pid
    assert pid is not None
    service._here = _Broken(service._here)
    service.close()
    assert _gone(pid)


def test_a_killed_child_is_reported_replaced_and_the_session_comes_back(demo: Path) -> None:
    service = ProcessService()
    try:
        opened = service.send("", "opening", str(demo))
        _until(service, opened, DONE)
        for verb, args in (("showing", ("m", None, None, None, True)), ("cutting", ("pt > 5",))):
            _until(service, service.send("", verb, *args), DONE)
        _until(service, service.send("", "keeping"), DONE)
        pid = service.pid
        assert pid is not None
        os.kill(pid, signal.SIGSTOP)
        lost = service.send("", "paging", 0, 2)
        os.kill(pid, signal.SIGKILL)
        refused = _until(service, lost, REFUSED)
        assert "stopped answering" in refused.payload
        assert _gone(pid)
        answer = service.send("", "macro", "analysis")
        back = _until(service, answer, DONE).payload.snapshot
    finally:
        service.close()
    assert [row.name for row in back.cuts] == ["cut 1"]
    assert back.expression == "m"
    assert back.current == "demo.root:events"


class _Stubborn:
    """A child that will not leave: it answers that it is alive until it has been killed twice."""

    def __init__(self) -> None:
        self.manners: list[str] = []
        self.checks = 0

    def join(self, timeout: float | None = None) -> None:
        """Wait for it, which is what a real one would spend its grace doing."""

    def is_alive(self) -> bool:
        """Alive for the first two looks, and gone after the third."""
        self.checks += 1
        return self.checks < 3

    def terminate(self) -> None:
        """Be told to stop."""
        self.manners.append("terminate")

    def kill(self) -> None:
        """Be killed outright."""
        self.manners.append("kill")


def test_a_child_that_will_not_leave_is_terminated_and_then_killed() -> None:
    child = _Stubborn()
    _ending(child)
    assert child.manners == ["terminate", "kill"]


def test_the_entry_a_child_runs_is_the_loop_itself(demo: Path, tmp_path: Path) -> None:
    """The child's own function, run here in a thread, so that its lines are covered in-process.

    What it does beyond putting the parent's import path back is call the loop, and the loop is
    exactly what :class:`InlineService` steps - so this is the same code a child runs, without a
    child, and the process tests above are about the process and not about the loop again.
    """
    here, there = multiprocessing.Pipe(duplex=True)
    thread = threading.Thread(
        target=_child_main,
        args=(there, list(sys.path), str(tmp_path / "session.json")),
        daemon=True,
    )
    thread.start()
    try:
        assert here.poll(DEADLINE), "the entry never said it was ready"
        assert here.recv().kind == READY
        here.send(Request(1, "files", "opening", (str(demo),), {}))
        seen: list[Event] = []
        end = time.monotonic() + DEADLINE
        while not any(one.ticket == 1 and one.kind == DONE for one in seen):
            left = end - time.monotonic()
            answer = [(one.ticket, one.kind) for one in seen]
            assert left > 0, f"the entry answered nothing: {answer}"
            assert here.poll(left), "the entry went quiet"
            seen.append(here.recv())
        here.send(None)
    finally:
        thread.join(DEADLINE)
        here.close()
        there.close()
    assert not thread.is_alive(), "the loop did not stop when the pipe was closed under it"


def test_a_face_that_uses_the_loop_inline_can_be_hung_up_and_stepped_by_hand(
    demo: Path,
) -> None:
    service = InlineService()
    try:
        ticket = service.send("", "opening", str(demo))
        service.settle()
        assert [event.kind for event in service.events()][-1] == DONE
        assert service.snapshot is not None and service.snapshot.current == "demo.root:events"
        assert service.fileno() is None
        assert ticket > 0
    finally:
        service.close()


class _Zombie:
    """A child that is gone, over a pipe that has not said so: the ``is_alive`` rule of recovery."""

    def join(self, timeout: float | None = None) -> None:
        """Wait for it, which is what a real one would spend its grace doing."""

    def is_alive(self) -> bool:
        """Gone."""
        return False

    def terminate(self) -> None:
        """Never reached: a child that is not alive is not terminated."""

    def kill(self) -> None:
        """Never reached either."""


class _Never:
    """A child that never leaves, to walk the ending past every manner of making it."""

    def __init__(self) -> None:
        self.manners: list[str] = []

    def join(self, timeout: float | None = None) -> None:
        """Wait for it, which is what a real one would spend its grace doing."""

    def is_alive(self) -> bool:
        """Alive, always: only a real process would ever say otherwise."""
        return True

    def terminate(self) -> None:
        """Be told to stop."""
        self.manners.append("terminate")

    def kill(self) -> None:
        """Be killed outright."""
        self.manners.append("kill")


def test_a_child_the_pipe_has_not_noticed_dying_is_still_replaced() -> None:
    service = ProcessService()
    try:
        _until(service, 0, READY)
        # Reap the real child before simulating a dead one. A live child can answer
        # between send() and events(), leaving no outstanding ticket to refuse.
        service._here.send(None)
        service._ending()
        here, there = multiprocessing.Pipe()
        with here, there:
            service._here = here
            service._process = _Zombie()
            lost = service.send("", "paging")
            assert there.poll() and there.recv().ticket == lost
            refused = _until(service, lost, REFUSED)
        assert "stopped answering" in refused.payload
        back = _until(service, 0, READY)
        assert isinstance(back.payload, Snapshot)
    finally:
        service.close()


def test_an_ending_that_is_ignored_three_times_gives_up_after_the_kill() -> None:
    child = _Never()
    _ending(child)
    assert child.manners == ["terminate", "kill"]


def test_a_cancel_travels_to_the_child_by_ticket_and_by_lane(demo: Path) -> None:
    service = ProcessService()
    try:
        ticket = service.send("", "opening", str(demo))
        _until(service, ticket, DONE)
        quiet = service.send("", "paging", 0, 2)
        service.cancel(quiet)
        assert quiet not in service._outstanding
        other = service.send("picture", "showing", "m")
        by_lane = service.send("rows", "paging", 0, 2)
        service.cancel("rows")
        assert by_lane not in service._outstanding
        assert other in service._outstanding
        _until(service, by_lane, _CANCELLED)
    finally:
        service.close()


class _Broken:
    """A pipe whose child has died: it refuses writes and answers reads with end-of-file."""

    def __init__(self, real: Any) -> None:
        self._real = real

    def send(self, message: Any) -> None:
        """Refuse, as a socketpair whose other end has gone does."""
        raise BrokenPipeError("the child is gone")

    def poll(self, timeout: float = 0.0) -> bool:
        """Say there is something waiting, as a pipe with end-of-file on it does."""
        return True

    def recv(self) -> Any:
        """Answer with end-of-file, which is what a reader of a dead child's pipe gets."""
        raise EOFError("the child is gone")

    def close(self) -> None:
        """Close what it stands in for."""
        self._real.close()


def test_a_send_into_a_dead_child_s_pipe_is_refused_and_taken_by_the_next_one() -> None:
    service = ProcessService()
    try:
        _until(service, 0, READY)
        service._here = _Broken(service._here)
        ticket = service.send("", "paging", 0, 2)
        refused = _until(service, ticket, REFUSED)
        assert "stopped answering" in refused.payload
        _until(service, 0, READY)
        again = service.send("", "macro")
        assert _until(service, again, DONE).payload.snapshot is not None
    finally:
        service.close()


def _running(demo: Path, tmp_path: Path) -> tuple[list[Any], threading.Thread]:
    """One child's entry, run in this process, and the pipes either side of it."""
    here, there = multiprocessing.Pipe(duplex=True)
    thread = threading.Thread(
        target=_child_main,
        args=(there, list(sys.path), str(tmp_path / "session.json")),
        daemon=True,
    )
    thread.start()
    return [here, there], thread


def test_the_loop_stops_when_the_pipe_is_closed_under_it(tmp_path: Path) -> None:
    pipes, thread = _running(Path("."), tmp_path)
    here, there = pipes
    try:
        assert here.poll(DEADLINE), "the entry never said it was ready"
        assert here.recv().kind == READY
    finally:
        here.close()
        thread.join(DEADLINE)
        there.close()
    assert not thread.is_alive(), "the loop went on after the pipe was closed under it"


def _event(pipe: Any, ticket: int, kind: str, deadline: float = DEADLINE) -> Event | None:
    """Read events off a pipe until one of a kind for a ticket arrives, or the deadline passes."""
    end = time.monotonic() + deadline
    while True:
        left = end - time.monotonic()
        assert left > 0, f"the child said nothing of {kind!r} for ticket {ticket} in {deadline}s"
        assert pipe.poll(left), f"the child went quiet before {kind!r} for ticket {ticket}"
        event = pipe.recv()
        if event.ticket == ticket and event.kind == kind:
            return cast("Event", event)
