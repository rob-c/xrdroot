"""Baskets fetched ahead of a loop over a file on a network, and kept for its next step."""

from __future__ import annotations

import io
import threading
import weakref
from types import SimpleNamespace

import numpy as np
import pytest

from xrdroot import create, file, streaming
from xrdroot.chain import Chain
from xrdroot.file import ROOTFile, Source, open_root
from xrdroot.streaming import Stream
from xrdroot.tree import DEFAULT_STEP, Basket, _held_on

#: How long a test waits for a thread of the stream's before it is a failure.
PATIENT = 20


def record(count: int, size: int = 10, start: int = 100, indexed: int = 0) -> SimpleNamespace:
    """A branch of ``count`` baskets of ten entries, one after another in the file."""
    return SimpleNamespace(
        basket_entry=[10 * at for at in range(count + 1)],
        basket_seek=[start + size * at for at in range(count)],
        basket_bytes=[size] * count,
        entry_offset_len=indexed,
    )


class Remote:
    """A file on a network: its vector reads are kept, and may be told to fail."""

    def __init__(self, log: list, fail: bool = False) -> None:
        self.log, self.fail, self.closed = log, fail, threading.Event()

    def readv(self, ranges: list[tuple[int, int]]) -> list[bytes]:
        if self.fail:
            raise ConnectionError("the server went away")
        self.log.append(list(ranges))
        return [b"%d" % seek for seek, _ in ranges]

    def close(self) -> None:
        self.closed.set()


def stream_of(log: list, fail: bool = False) -> tuple[Stream, list[Remote]]:
    opened: list[Remote] = []

    def reopen() -> Remote:
        opened.append(Remote(log, fail))
        return opened[-1]

    found = Stream.over(Remote([]), reopen, lambda raw, indexed: (int(raw), indexed))
    assert found is not None
    return found, opened


def started(stream: Stream, branch: SimpleNamespace) -> None:
    """The first basket of a branch, which the reader reads itself."""
    assert stream.take(branch, 0) is None
    stream.served(branch, 0)


def test_a_branch_read_in_order_is_fetched_ahead_from_its_second_basket_on() -> None:
    log: list = []
    stream, _ = stream_of(log)
    branch = record(5, indexed=7)
    started(stream, branch)
    assert log == []
    assert [stream.take(branch, at) for at in (1, 2, 3, 4)] == [
        (110, True), (120, True), (130, True), (140, True),
    ]  # fmt: skip
    assert log == [[(110, 10), (120, 10), (130, 10), (140, 10)]]  # one read brought them all
    assert stream.take(branch, 5) is None  # past the last there is none to send for
    stream.close()


def test_the_branches_of_a_loop_are_fetched_together_in_the_order_of_their_entries() -> None:
    log: list = []
    stream, _ = stream_of(log)
    one, two = record(4), record(4, start=1000)
    started(stream, one)
    started(stream, two)
    assert stream.take(one, 1) == (110, False)
    assert stream.take(two, 1) == (1010, False)
    assert stream.take(one, 2) == (120, False)
    assert log[0] == [(110, 10), (120, 10), (130, 10)]
    assert log[1] == [(1010, 10), (1020, 10), (1030, 10)]
    stream.close()


def test_a_reader_that_jumps_is_left_to_read_for_itself(monkeypatch) -> None:
    monkeypatch.setattr(streaming, "GROUP", 20)
    log: list = []
    stream, _ = stream_of(log)
    branch = record(40)
    started(stream, branch)
    assert stream.take(branch, 1) == (110, False)
    assert stream.take(branch, 30) is None and stream._waiting == 0
    stream.served(branch, 30)
    assert stream.take(branch, 31) == (410, False)  # and fetched for again once it settles
    stream.close()


def test_baskets_a_reader_steps_over_are_dropped(monkeypatch) -> None:
    stream, _ = stream_of([])
    branch = record(6)
    started(stream, branch)
    assert stream.take(branch, 1) == (110, False)
    assert stream.take(branch, 4) == (140, False)
    assert stream._waiting == 10  # only the last is still to be asked for
    stream.close()


def test_a_basket_kept_inside_its_branch_ends_the_walk() -> None:
    stream, _ = stream_of([])
    branch = record(4)
    branch.basket_seek[2] = 0  # the bytes are in the tree's own record
    started(stream, branch)
    assert stream.take(branch, 1) == (110, False)
    assert stream.take(branch, 2) is None
    stream.close()


def test_a_branch_that_goes_short_is_served_and_one_done_with_is_let_go(monkeypatch) -> None:
    monkeypatch.setattr(streaming, "GROUP", 20)
    monkeypatch.setattr(streaming, "BUDGET", 40)
    monkeypatch.setattr(streaming, "PATIENCE", 2)
    stream, _ = stream_of([])
    done, read = record(50), record(50, start=1000)
    started(stream, done)
    assert stream.take(done, 1) == (110, False)  # and the budget is now full of its baskets
    started(stream, read)
    kept = stream._walks[id(done)]
    assert stream.take(read, 1) == (1010, False) and kept.coming
    for at in range(2, 50):
        assert stream.take(read, at) == (1000 + 10 * at, False)
    assert not kept.coming and kept.ahead is None
    stream.close()


def test_a_fetch_that_fails_leaves_the_reader_to_read_for_itself() -> None:
    stream, opened = stream_of([], fail=True)
    branch = record(5)
    started(stream, branch)
    assert stream.take(branch, 1) is None
    stream.close()
    assert opened[0].closed.wait(PATIENT)


def test_a_basket_that_will_not_unpack_spoils_none_before_it() -> None:
    def parse(raw: bytes, indexed: bool) -> int:
        if raw == b"120":
            raise ValueError("not a basket")
        return int(raw)

    stream = Stream.over(Remote([]), lambda: Remote([]), parse)
    assert stream is not None
    branch = record(4)
    started(stream, branch)
    assert stream.take(branch, 1) == 110
    assert stream.take(branch, 2) is None
    stream.close()


def test_closing_a_stream_drops_what_was_queued_and_closes_its_connections() -> None:
    held, entered = threading.Event(), threading.Event()
    opened: list[Remote] = []

    class Slow(Remote):
        def readv(self, ranges):
            entered.set()
            held.wait(PATIENT)
            return super().readv(ranges)

    def reopen() -> Remote:
        opened.append(Slow([]))
        return opened[-1]

    lines = streaming._Lines(reopen, lambda raw, indexed: raw)
    lines._started = streaming.CONNECTIONS - 1  # one line, so that the second job queues
    lines.fetch([(1, 1, False)])
    assert entered.wait(PATIENT)
    lines.fetch([(2, 1, False)])
    lines.close()
    held.set()
    assert opened[0].closed.wait(PATIENT)
    assert opened[0].log == [[(1, 1)]]


def test_a_line_that_never_had_work_opens_nothing() -> None:
    lines = streaming._Lines(pytest.fail, pytest.fail)
    lines._jobs.put(None)
    lines._run()


def test_a_file_that_cannot_be_opened_again_or_read_in_vectors_is_not_streamed() -> None:
    assert Stream.over(Remote([]), None, int) is None
    assert Stream.over(io.BytesIO(), Remote, int) is None


class Served(io.BytesIO):
    """A ROOT file's bytes as a server gives them: read at a place, or in vectors."""

    def readv(self, ranges: list[tuple[int, int]]) -> list[bytes]:
        held = self.getvalue()
        return [held[seek : seek + size] for seek, size in ranges]


@pytest.fixture
def remote_tree(tmp_path):
    """The same tree twice: read from disk, and from a server that streams it."""
    import xrdroot

    path = tmp_path / "flat.root"
    rng = np.random.default_rng(3)
    with xrdroot.create(path) as made:
        made["t"] = {"x": rng.normal(size=200_000), "n": rng.integers(0, 9, 200_000)}
    held = path.read_bytes()
    source = Source(Served(held), "root://far//flat.root", owned=True, reopen=lambda: Served(held))
    with open_root(path) as near, ROOTFile(source) as far:
        yield near["t"], far["t"], source


def test_a_remote_tree_read_in_steps_gives_what_the_local_one_does(remote_tree) -> None:
    near, far, source = remote_tree
    for start in range(0, 200_000, 7_000):
        for name in ("x", "n"):
            stop = min(start + 7_000, 200_000)
            assert np.array_equal(far[name].array(start, stop), near[name].array(start, stop))
    assert source.stream() is not None
    source.close()
    assert source._stream is None


def test_a_source_in_another_process_does_not_stream_on_its_parents_connections(
    remote_tree, monkeypatch
) -> None:
    _, _, source = remote_tree
    monkeypatch.setattr(source, "_pid", -1)
    assert source.stream() is None


def test_a_basket_a_loop_steps_through_is_kept_and_a_pages_is_not() -> None:
    basket = Basket(0, 8, 1_000_000, 0, bytes(8_000_000), np.zeros(0, np.int32))
    assert not _held_on(basket, 100)
    assert _held_on(basket, DEFAULT_STEP)


def test_a_step_ending_just_inside_a_basket_keeps_it_and_a_page_there_does_not(
    remote_tree,
) -> None:
    _, far, _ = remote_tree
    branch = far["x"]
    end = branch.record.basket_entry[3]
    basket = Basket(0, 8, 1_000_000, 0, bytes(8_000_000), np.zeros(0, np.int32))
    for start, kept in ((end - DEFAULT_STEP, True), (end - 100, False)):
        last = [index for index, _, _ in branch._spans(start, end + 5)][-1]
        assert last == 3
        assert _held_on(basket, branch._share) is kept


def test_a_remote_file_nobody_closed_is_closed_as_the_program_ends(monkeypatch) -> None:
    monkeypatch.setattr(file, "_REMOTE", weakref.WeakSet())
    hooks: list[object] = []
    monkeypatch.setattr(
        file, "atexit", SimpleNamespace(register=hooks.append, unregister=lambda hook: None)
    )
    mine, parents, near = (Served(b"") for _ in range(3))
    held = [Source(mine, "root://far//a.root", owned=True),
            Source(parents, "root://far//b.root", owned=True),
            Source(near, "a.root", owned=True)]  # fmt: skip
    held[1]._pid = -1
    assert hooks == [file._close_remote]
    file._close_remote()
    assert [mine.closed, parents.closed, near.closed] == [True, False, False]


class Gone(Served):
    """A file whose server has gone: it is closed here, and says it could not say so there."""

    def close(self) -> None:
        was = self.closed
        super().close()
        if not was:
            raise ConnectionError("the server has gone")


def test_a_remote_file_that_will_not_close_leaves_none_of_the_others_open(monkeypatch) -> None:
    monkeypatch.setattr(file, "_REMOTE", weakref.WeakSet())
    monkeypatch.setattr(
        file, "atexit", SimpleNamespace(register=lambda hook: None, unregister=lambda hook: None)
    )
    handles = [Gone(b"") if at % 2 else Served(b"") for at in range(6)]
    held = [Source(handle, f"root://far//{at}.root", owned=True)
            for at, handle in enumerate(handles)]  # fmt: skip
    file._close_remote()
    assert len(held) == 6 and all(handle.closed for handle in handles)


def test_a_file_is_closed_even_when_a_friend_s_file_will_not_close() -> None:
    mine = Served(b"")
    source = Source(mine, "a.root", owned=True)
    source.companions.append(Source(Gone(b""), "friend.root", owned=True))
    with pytest.raises(ConnectionError, match="the server has gone"):
        source.close()
    assert mine.closed


def test_the_branches_a_loop_says_it_will_read_come_together_before_any_is_asked_for() -> None:
    log: list = []
    stream, _ = stream_of(log)
    one, two, empty = record(3), record(3, start=1000), record(0)
    stream.expect([one, two, empty], 15)  # entry 15 is in the second basket of ten
    assert stream.take(two, 1) == (1010, False)
    assert stream.take(one, 1) == (110, False)
    assert log == [[(110, 10), (1010, 10), (120, 10), (1020, 10)]]
    stream.expect([one], 25)  # on its way already, and so not asked for again
    assert stream.take(one, 2) == (120, False)
    stream.expect([one], 0)  # a second loop, from the start
    assert stream.take(one, 0) == (100, False)
    assert log[1] == [(100, 10), (110, 10), (120, 10)]
    stream.close()


def test_a_tree_and_a_chain_send_for_the_columns_they_are_told_of(tmp_path, monkeypatch) -> None:
    paths = []
    for number in range(2):
        paths.append(str(tmp_path / f"{number}.root"))
        with create(paths[-1]) as made:
            made["t"] = {"x": np.arange(5.0), "y": np.arange(5)}
    told: list = []
    with Chain("t", paths) as chain:
        chain.expect(["x"], 7)  # files that are here: nothing to send for
        monkeypatch.setattr(
            Source, "stream", lambda self: SimpleNamespace(
                expect=lambda records, entry: told.append(
                    (self is chain.tree(1)._source, [each.name for each in records], entry))),
        )  # fmt: skip
        chain.tree(1).branches["y"].record.file_name = "another.root"
        chain.expect(["x", "y", "no such column"], 7)
        chain.expect(["x"], 10)  # past the last entry there is no file
    assert told == [(True, ["x"], 2)]


def test_only_a_file_on_a_network_says_how_several_places_of_it_are_read_at_once(tmp_path) -> None:
    """An RNTuple brings a column's next pages together where that saves a wait apiece: a
    file on a disk has none to save, and one that cannot be asked so says so with ``None``."""
    log: list = []
    far = Source(Remote(log), "root://host//a.root", False)
    read = far.vector()
    assert read is not None
    assert read([(5, 1), (9, 1)]) == [b"5", b"9"]
    assert log == [[(5, 1), (9, 1)]]
    assert Source(io.BytesIO(b"root"), "http://host/a.root", False).vector() is None
    assert Source(Remote(log), str(tmp_path / "a.root"), False).vector() is None


def test_a_process_that_inherited_a_file_opens_it_before_it_reads_several_places() -> None:
    log: list = []
    opened = Remote(log)
    far = Source(Remote([]), "root://host//a.root", False, reopen=lambda: opened)
    far._pid = -1
    read = far.vector()
    assert read is not None
    read([(7, 1)])
    assert far.handle is opened
    assert log == [[(7, 1)]]
