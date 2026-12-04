"""The workbench's loop and its two services: lanes, latest wins, progress, snapshots, refusals.

Every test here drives :class:`~xrdroot.gui.bench._client.InlineService`, which is the loop in
this process advanced a step at a time: how many steps of a job happen before a cancel, a newer
request or a quick verb is dealt with is a number a test says, and never a race it waits for.
The tests of a real child are in ``test_gui_bench_service_process.py``.
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import xrdroot.gui.bench as package
from xrdroot import create
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui.bench import _service
from xrdroot.gui.bench._client import Delivery, InlineService
from xrdroot.gui.bench._demo import write_demo
from xrdroot.gui.bench._kept import SLICE
from xrdroot.gui.bench._service import (
    CANCELLED,
    DONE,
    PROGRESS,
    READY,
    REFUSED,
    Event,
    Loop,
    Request,
    Verb,
    lane_of,
)
from xrdroot.gui.bench._snapshot import Snapshot, Toggles, carried
from xrdroot.gui.bench.workbench import Workbench

#: How many entries the long tree holds: two whole chunks and a half, so that reading one of its
#: columns is three steps and not one, and a lane can be pre-empted between two of them.
LONG = SLICE * 4 + SLICE // 2 + 1

#: How many events one of these tests will take before it decides a gesture is stuck. It is a
#: count of turns and not a clock: a turn that makes no progress is a failure at once.
TURNS = 5_000


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return Path(write_demo(tmp_path_factory.mktemp("service")))


@pytest.fixture(scope="module")
def long_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A tree of two and a half slices, written with the package's own writer.

    A read of one of its columns is three chunks, which is what makes progress a sequence and a
    pre-emption something a test can stand in the middle of. It is written here rather than
    checked in: the tree is the point and nothing about it needs to be the same twice.
    """
    path = tmp_path_factory.mktemp("service-long") / "long.root"
    rng = np.random.default_rng(7)
    with create(str(path)) as held:
        held["events"] = {"m": rng.normal(5.0, 0.3, LONG), "w": rng.exponential(2.0, LONG)}
    return path


@pytest.fixture
def bench(demo: Path) -> Workbench:
    """A workbench with the demo file open and its mass column shown."""
    workbench = Workbench()
    workbench.open(demo)
    workbench.activate("demo.root:events/m")
    return workbench


@pytest.fixture
def service(bench: Workbench) -> Any:
    """The loop in this process, over that workbench, closed when the test is over."""
    made = InlineService(bench)
    yield made
    made.close()


def _kinds(events: list[Event]) -> list[tuple[int, str]]:
    """The ticket and kind of each event, which is the order a face sees them in."""
    return [(one.ticket, one.kind) for one in events]


def _one(events: list[Event], ticket: int, kind: str) -> Event:
    """The one event of a kind a ticket was answered with."""
    found = [one for one in events if one.ticket == ticket and one.kind == kind]
    assert found, f"no {kind} for ticket {ticket}: {_kinds(events)}"
    return found[0]


def _settle(service: InlineService) -> list[Event]:
    """Take every event a settled loop has made, failing rather than turning for ever."""
    seen: list[Event] = []
    for _ in range(TURNS):
        service.turn()
        seen.extend(one for one in service.events() if one.kind != READY)
        if service.loop.idle:
            return seen
    raise AssertionError(f"the loop did not settle: {_kinds(seen)[-5:]}")


# -- every lane: progress, the answer, and the snapshot that comes with it -------------------


def test_a_picture_reports_progress_with_the_partial_picture_and_answers_with_a_snapshot(
    long_tree: Path,
) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        ticket = service.send("", "showing", "m")
        seen = _settle(service)
    finally:
        service.close()
    first = _one(seen, ticket, PROGRESS).payload
    assert first.fraction is not None
    assert first.fraction < 1.0
    assert first.plot_data is not None
    assert first.detail.endswith("entries")
    done = _one(seen, ticket, DONE).payload
    assert isinstance(done.snapshot, Snapshot)
    assert done.snapshot.expression == "m"
    assert done.snapshot.axes == ("m",)
    assert done.longest >= 0.0


def test_a_page_of_rows_is_answered_in_the_rows_lane(service: InlineService) -> None:
    ticket = service.send("", "paging", 0, 5)
    seen = _settle(service)
    page = _one(seen, ticket, DONE).payload.result
    assert page.start == 0 and len(page.rows) == 5
    assert page.columns == ("m", "pt", "eta", "nj")


def test_a_sparkline_is_answered_in_the_sparklines_lane(service: InlineService) -> None:
    ticket = service.send("sparklines", "sparkline", "m")
    seen = _settle(service)
    answer = _one(seen, ticket, DONE).payload.result
    assert answer is not None and len(answer) > 0


def test_a_cut_is_answered_in_the_cuts_lane_and_then_kept(service: InlineService) -> None:
    ticket = service.send("", "cutting", "pt > 5")
    seen = _settle(service)
    check = _one(seen, ticket, DONE).payload.result
    assert check.ok and check.passed < check.total
    kept = service.send("", "keeping", None)
    seen = _settle(service)
    done = _one(seen, kept, DONE)
    assert done.payload.result == "cut 1"
    assert [row.name for row in done.payload.snapshot.cuts] == ["cut 1"]


def test_a_fit_is_answered_in_the_tiles_lane(service: InlineService) -> None:
    service.send("", "showing", "m")
    _settle(service)
    ticket = service.send("", "fitting", "expo")
    seen = _settle(service)
    answer = _one(seen, ticket, DONE).payload.result
    assert answer.kind == "fit"
    assert answer.summary


def test_a_file_is_opened_in_the_files_lane(tmp_path: Path) -> None:
    workbench = Workbench()
    service = InlineService(workbench)
    try:
        ticket = service.send("", "open_demo", str(tmp_path / "where"))
        seen = _settle(service)
        done = _one(seen, ticket, DONE)
        assert done.payload.result is not None
        assert done.payload.snapshot.current == "demo.root:events"
        opened = service.send("", "opening", str(tmp_path / "where" / "demo.root"))
        seen = _settle(service)
        assert _one(seen, opened, DONE).payload.result is not None
    finally:
        service.close()


def test_a_write_is_answered_in_the_save_lane(tmp_path: Path, service: InlineService) -> None:
    ticket = service.send("save", "saving", str(tmp_path / "analysis.C"), "macro")
    seen = _settle(service)
    written = _one(seen, ticket, DONE).payload.result
    assert written is not None and Path(written).exists()


def test_a_study_is_answered_in_the_tiles_lane(service: InlineService) -> None:
    service.send("", "showing", "m")
    _settle(service)
    ticket = service.send("", "studying")
    seen = _settle(service)
    assert _one(seen, ticket, DONE).payload.result.kind in ("sideband", "none")


# -- refusals ---------------------------------------------------------------------------------


def test_a_job_refused_inside_a_step_is_answered_in_a_sentence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workbench = Workbench()
    sentence = "a page of a tree this window cannot read · open a file and try again"

    def refuse(*_args: Any) -> Any:
        raise UnsupportedFeatureError(sentence)

    monkeypatch.setattr(type(workbench), "_rows_page", refuse)
    service = InlineService(workbench)
    try:
        ticket = service.send("", "paging")
        seen = _settle(service)
    finally:
        service.close()
    assert _one(seen, ticket, REFUSED).payload == sentence
    assert service.loop.idle


def test_a_verb_refused_before_it_starts_is_answered_in_a_sentence(
    tmp_path: Path, service: InlineService
) -> None:
    ticket = service.send("save", "saving", str(tmp_path / "x"), "nonsense")
    seen = _settle(service)
    said = _one(seen, ticket, REFUSED).payload
    assert "'nonsense' is not something this window writes" in said


def test_a_quick_verb_that_refuses_is_answered_in_a_sentence(service: InlineService) -> None:
    ticket = service.send("", "children", "demo.root:nosuch")
    seen = _settle(service)
    said = _one(seen, ticket, REFUSED).payload
    assert "holds no key called 'nosuch'" in said


def test_a_verb_the_registry_does_not_name_is_refused_with_the_verbs_that_exist(
    service: InlineService,
) -> None:
    ticket = service.send("", "teleporting")
    seen = _settle(service)
    said = _one(seen, ticket, REFUSED).payload
    assert "'teleporting' is not a verb this workbench answers" in said
    assert "verbs answered between steps" in said


def test_a_request_naming_another_lane_is_refused_with_the_lane_it_waits_in(
    service: InlineService,
) -> None:
    ticket = service.send("save", "showing", "m")
    seen = _settle(service)
    said = _one(seen, ticket, REFUSED).payload
    assert "'showing' waits in the 'picture' lane" in said


def test_a_registry_entry_nothing_answers_is_refused_rather_than_raising(
    monkeypatch: pytest.MonkeyPatch, service: InlineService
) -> None:
    monkeypatch.setitem(_service.VERBS, "teleporting", Verb("teleporting"))
    ticket = service.send("", "teleporting")
    seen = _settle(service)
    assert "is a verb of the registry and neither" in _one(seen, ticket, REFUSED).payload


def test_a_registry_entry_with_a_missing_middle_is_refused_too(
    monkeypatch: pytest.MonkeyPatch, service: InlineService
) -> None:
    monkeypatch.setitem(_service.VERBS, "teleporting", Verb("explorer.teleport"))
    ticket = service.send("", "teleporting")
    seen = _settle(service)
    assert "is a verb of the registry" in _one(seen, ticket, REFUSED).payload


def test_a_message_that_is_not_a_request_or_a_cancel_is_refused(service: InlineService) -> None:
    with pytest.raises(UnsupportedFeatureError, match="takes a request or a cancel"):
        service.loop.receive("a gesture, in words")


# -- cancelling -------------------------------------------------------------------------------


def test_a_cancel_by_ticket_drops_a_read_and_puts_the_workbench_back(long_tree: Path) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    workbench.show("w")
    before = workbench.plot_data
    service = InlineService(workbench)
    try:
        ticket = service.send("", "showing", "m")
        service.turn()
        assert service.loop.snapshot is not None
        service.cancel(ticket)
        seen = _settle(service)
        back = (workbench.expression, workbench.plot_data.title, workbench.partial)
    finally:
        service.close()
    assert _one(seen, ticket, CANCELLED).payload.strip()
    assert back == ("w", before.title, False)


def test_a_cancel_by_lane_drops_what_waits_in_it_and_the_job_of_that_lane(
    long_tree: Path,
) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        reading = service.send("", "showing", "m")
        service.turn()
        waiting = service.send("", "paging")
        service.turn()
        service.cancel("rows")
        service.cancel("picture")
        seen = _settle(service)
    finally:
        service.close()
    assert _one(seen, reading, CANCELLED)
    assert _one(seen, waiting, CANCELLED)


def test_a_cancel_of_a_lane_with_nothing_in_it_does_nothing(service: InlineService) -> None:
    service.cancel("tiles")
    seen = _settle(service)
    assert seen == []


def test_a_cancel_of_a_ticket_already_answered_does_nothing(service: InlineService) -> None:
    ticket = service.send("", "paging", 0, 2)
    _settle(service)
    service.cancel(ticket)
    assert _settle(service) == []


def test_a_cancel_of_a_quick_verb_waiting_for_a_job_drops_it(long_tree: Path) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        service.send("", "showing", "m")
        service.turn()
        slow = service.send("", "set_spline_knots", 4)
        service.cancel(slow)
        seen = _settle(service)
    finally:
        service.close()
    assert _one(seen, slow, CANCELLED)


# -- latest wins, and the picture first -------------------------------------------------------


def test_a_newer_request_in_one_lane_replaces_the_one_waiting_there(
    long_tree: Path,
) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        service.send("", "showing", "m")
        service.turn()
        older = service.send("", "paging", 0, 2)
        newer = service.send("", "paging", 2, 2)
        seen = _settle(service)
    finally:
        service.close()
    assert _one(seen, older, CANCELLED).payload.startswith("a newer request")
    assert _one(seen, newer, DONE).payload.result.start == 2


def test_the_picture_pre_empts_the_tiles_lane_which_then_resumes_and_finishes(
    service: InlineService,
) -> None:
    service.send("", "showing", "m")
    _settle(service)
    exploring = service.send("", "exploring")
    service.turn()
    picture = service.send("", "showing", "pt")
    seen = _settle(service)
    order = _kinds(seen)
    assert (exploring, CANCELLED) not in order
    assert order.index((picture, DONE)) < order.index((exploring, DONE))
    assert len(_one(seen, exploring, DONE).payload.result) == 10


def test_a_request_in_a_lower_lane_waits_for_the_one_in_flight(service: InlineService) -> None:
    service.send("", "showing", "m")
    _settle(service)
    exploring = service.send("", "exploring")
    rows = service.send("", "paging")
    service.turn()
    seen = _settle(service)
    order = _kinds(seen)
    assert order.index((exploring, DONE)) < order.index((rows, DONE))


def test_save_is_never_pre_empted_by_a_picture_and_the_files_lane_is_first() -> None:
    assert not _service._outranks("files", "save")
    assert _service._outranks("files", "picture")
    assert not _service._outranks("save", "rows")
    assert _service.LANES.index("files") < _service.LANES.index("picture")


# -- quick verbs ------------------------------------------------------------------------------


def test_a_quick_verb_is_answered_between_two_steps_of_a_read(long_tree: Path) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        reading = service.send("", "showing", "m")
        service.turn()
        quick = service.send("", "macro", "analysis")
        seen = _settle(service)
    finally:
        service.close()
    order = _kinds(seen)
    assert order.index((quick, DONE)) < order.index((reading, DONE))
    assert (reading, PROGRESS) in order


def test_a_quick_verb_that_wants_a_job_waits_for_the_one_in_flight(long_tree: Path) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        reading = service.send("", "showing", "m")
        service.turn()
        slow = service.send("", "set_spline_knots", 4)
        seen = _settle(service)
    finally:
        service.close()
    order = _kinds(seen)
    assert order.index((reading, DONE)) < order.index((slow, DONE))


def test_a_switch_over_the_pad_travels_to_the_snapshot(service: InlineService) -> None:
    ticket = service.send("", "toggling", "grid", True)
    seen = _settle(service)
    assert _one(seen, ticket, DONE).payload.snapshot.grid is True
    assert service.snapshot is not None and service.snapshot.stats is True


def test_a_switch_that_does_not_exist_is_refused(service: InlineService) -> None:
    ticket = service.send("", "toggling", "log_y", True)
    seen = _settle(service)
    assert "'log_y' is not a switch over the pad" in _one(seen, ticket, REFUSED).payload


def test_the_explorers_stand_is_kept_with_the_face_it_was_chosen_in(
    service: InlineService,
) -> None:
    service.send("", "showing", "m")
    _settle(service)
    stand = "Gaussian + exponential"
    ticket = service.send("", "exploring", stand=stand)
    seen = _settle(service)
    assert _one(seen, ticket, DONE).payload.snapshot.stand == stand


# -- the snapshot -----------------------------------------------------------------------------


def test_a_snapshot_of_a_workbench_with_nothing_open_says_so(bench: Workbench) -> None:
    empty = Workbench()
    snapshot = Snapshot.of(empty)
    assert snapshot.status.startswith("no file is open yet")
    assert snapshot.axes == ()
    assert snapshot.columns == ()
    assert snapshot.files == ()
    assert snapshot.marked == 0
    assert snapshot.undo is None and snapshot.redo is None
    assert snapshot.fit == ""
    assert snapshot.stand == Toggles().stand


def _drawn(bench: Workbench) -> None:
    """Draw, mark, cut, keep, fit and say something, so that every panel has a state to carry."""
    bench.show("m", record=True)
    bench.add_region(4.5, 5.5)
    bench.try_cut("pt > 5")
    bench.keep()
    bench.fit("expo")
    bench.say("a sentence a face passed on")


def test_a_snapshot_carries_the_picture_and_the_cuts_a_window_paints(bench: Workbench) -> None:
    _drawn(bench)
    snapshot = Snapshot.of(bench)
    assert snapshot.status.startswith("demo.root · events · 20,000 entries")
    assert snapshot.expression == "m"
    assert snapshot.chart
    assert [row.name for row in snapshot.cuts] == ["cut 1"]
    assert snapshot.steps
    assert snapshot.marked > 0
    assert snapshot.current == "demo.root:events"


def test_a_snapshot_carries_the_panels_beside_the_picture(bench: Workbench) -> None:
    _drawn(bench)
    snapshot = Snapshot.of(bench)
    assert snapshot.undo is not None
    assert snapshot.redo is None
    assert snapshot.messages == ("a sentence a face passed on",)
    assert [one.name for one in snapshot.regions] == ["band 1"]
    assert snapshot.shapes == ()
    assert snapshot.columns == ("m", "pt", "eta", "nj")
    assert [(row.name, row.current) for row in snapshot.files] == [("demo.root", True)]
    assert snapshot.fit


def test_a_snapshot_carries_the_switches_the_face_holds_itself(bench: Workbench) -> None:
    _drawn(bench)
    snapshot = Snapshot.of(bench, Toggles(grid=True, stats=False, before=False, stand="Line"))
    assert (snapshot.grid, snapshot.stats, snapshot.before) == (True, False, False)
    assert snapshot.stand == "Line"


def test_a_snapshot_says_what_undo_and_redo_would_do(bench: Workbench) -> None:
    bench.show("m", record=True)
    bench.try_cut("pt > 5")
    bench.keep()
    after = Snapshot.of(bench)
    assert after.undo is not None and after.redo is None
    bench.undo()
    undone = Snapshot.of(bench)
    assert undone.redo is not None


def test_a_snapshot_of_a_picture_drawn_from_a_read_still_coming_says_it_is_partial(
    long_tree: Path,
) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        ticket = service.send("", "showing", "m")
        service.turn()
        seen = service.events()
        partial = workbench.partial
    finally:
        service.close()
    assert _one(seen, ticket, PROGRESS)
    assert partial


def test_no_event_on_the_demo_file_is_larger_than_two_megabytes(service: InlineService) -> None:
    tickets = [
        service.send("", "showing", "m"),
        service.send("", "paging", 0, 50),
        service.send("", "exploring"),
        service.send("", "comparing"),
    ]
    seen: list[Event] = []
    for _ in range(TURNS):
        service.turn()
        seen.extend(service.events())
        if service.loop.idle:
            break
    assert len(_kinds(seen)) >= len(tickets)
    assert max(len(pickle.dumps(one)) for one in seen) < 2 * 1024 * 1024


# -- the session a replacement loop reopens ---------------------------------------------------


def test_the_session_is_written_after_a_gesture_that_changed_it(tmp_path: Path, demo: Path) -> None:
    session = tmp_path / "kept.json"
    workbench = Workbench()
    workbench.open(demo)
    service = InlineService(workbench, session=session)
    try:
        service.send("", "showing", "m", None, None, None, True)
        _settle(service)
        assert session.exists()
        kept = workbench.viewer.session.to_json()
        service.send("", "paging", 0, 2)
        _settle(service)
        assert workbench.viewer.session.to_json() == kept
    finally:
        service.close()


def test_a_loop_that_was_replaced_reopens_the_session_it_left(tmp_path: Path, demo: Path) -> None:
    session = tmp_path / "kept.json"
    first = Workbench()
    first.open(demo)
    service = InlineService(first, session=session)
    try:
        service.send("", "showing", "m", None, None, None, True)
        _settle(service)
        service.send("", "cutting", "pt > 5")
        _settle(service)
        service.send("", "keeping")
        _settle(service)
    finally:
        service.close()
    replacement = Loop(session=session)
    try:
        snapshot = replacement.begin()
        assert [row.name for row in snapshot.cuts] == ["cut 1"]
        assert replacement.bench.expression == "m"
        assert snapshot.partial is False
    finally:
        replacement.close()


def test_a_session_with_a_cut_and_no_picture_reopens_without_drawing_one(
    tmp_path: Path, demo: Path
) -> None:
    session = tmp_path / "kept.json"
    first = Workbench()
    first.open(demo)
    service = InlineService(first, session=session)
    try:
        service.send("", "cutting", "pt > 5")
        _settle(service)
        service.send("", "keeping")
        _settle(service)
    finally:
        service.close()
    replacement = Loop(session=session)
    try:
        snapshot = replacement.begin()
        assert [row.name for row in snapshot.cuts] == ["cut 1"]
        assert replacement.bench.expression == ""
    finally:
        replacement.close()


def test_a_session_whose_file_has_gone_is_a_sentence_and_an_empty_workbench(
    tmp_path: Path,
) -> None:
    session = tmp_path / "kept.json"
    gone = Path(write_demo(tmp_path / "gone"))
    first = Workbench()
    first.open(gone)
    service = InlineService(first, session=session)
    try:
        service.send("", "showing", "m", None, None, None, True)
        _settle(service)
    finally:
        service.close()
    gone.unlink()
    replacement = Loop(session=session)
    try:
        snapshot = replacement.begin()
        assert snapshot.current is None
        assert any("could not be opened" in one for one in snapshot.messages)
    finally:
        replacement.close()


def test_a_quick_verb_that_changed_the_session_writes_it_too(
    tmp_path: Path, demo: Path
) -> None:
    """Undoing a step is one call and no job, and it changes what a replacement child reopens."""
    session = tmp_path / "kept.json"
    workbench = Workbench()
    workbench.open(demo)
    service = InlineService(workbench, session=session)
    try:
        service.send("", "showing", "m", None, None, None, True)
        _settle(service)
        assert '"kind": "plot"' in session.read_text()
        service.send("", "undo")
        _settle(service)
        assert workbench.steps() == []
        written = session.read_text()
    finally:
        service.close()
    assert '"steps": []' in written


def test_a_session_that_cannot_be_written_is_not_the_readers_problem(
    tmp_path: Path, bench: Workbench
) -> None:
    missing = tmp_path / "no-such-folder" / "kept.json"
    service = InlineService(bench, session=missing)
    try:
        ticket = service.send("", "showing", "pt", None, None, None, True)
        seen = _settle(service)
    finally:
        service.close()
    assert _one(seen, ticket, DONE).payload.snapshot.expression == "pt"
    assert not missing.exists()


def test_a_loop_closes_a_job_in_flight_and_every_request_that_was_waiting(
    long_tree: Path,
) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    service.send("", "showing", "m")
    service.turn()
    service.send("", "paging")
    service.turn()
    late = service.send("", "paging", 2, 2)
    slow = service.send("", "set_spline_knots", 4)
    service.turn()
    service.cancel("tiles")
    last = service.send("", "paging", 4, 2)
    service.close()
    closed = [(one.ticket, one.kind) for one in service.events()]
    for ticket in (late, slow, last):
        assert (ticket, CANCELLED) in closed
    assert service.loop.idle
    service.close()


# -- the delivery, the package's names, and the registry --------------------------------------


def test_only_the_newest_progress_of_a_ticket_is_handed_back() -> None:
    delivery = Delivery()
    snapshot = Snapshot()
    delivery.accept([Event(1, PROGRESS, "one"), Event(1, PROGRESS, "two"),
                     Event(1, DONE, _service.Done(None, snapshot)),
                     Event(2, READY, snapshot)])  # fmt: skip
    kept = [(one.ticket, one.kind) for one in delivery.take()]
    assert kept == [(1, PROGRESS), (1, DONE), (2, READY)]
    assert delivery.take() == []
    assert delivery.snapshot == snapshot


def test_the_package_hands_back_the_names_a_face_imports() -> None:
    assert package.Loop is Loop
    assert package.Snapshot is Snapshot
    assert package.InlineService is InlineService
    assert package.carried is carried
    assert "Request" in package.__all__


def test_every_verb_of_the_registry_is_answered_by_something(service: InlineService) -> None:
    holders = (service.loop.toggles, service.loop.bench)
    for verb, held in _service.VERBS.items():
        assert _service._found(holders, held.path) is not None, verb


def test_every_lane_of_the_registry_is_one_the_loop_serves() -> None:
    assert {one.lane for one in _service.VERBS.values()} - {None} == set(_service.LANES)
    assert lane_of("showing") == "picture"
    assert lane_of("undo") is None
    with pytest.raises(UnsupportedFeatureError, match="is not a verb"):
        lane_of("teleporting")


def test_a_request_sent_with_no_lane_takes_the_lane_its_verb_waits_in(
    service: InlineService,
) -> None:
    ticket = service.send("", "showing", "m")
    assert isinstance(ticket, int)
    seen = _settle(service)
    assert _one(seen, ticket, DONE)


def test_the_requests_the_loop_takes_are_plain_data() -> None:
    request = Request(3, "", "showing", ("m",), {"bins": 10})
    assert pickle.loads(pickle.dumps(request)) == request


# -- the ways a message can wait for another ---------------------------------------------------


def test_a_cancel_behind_a_held_back_request_is_still_dealt_with(long_tree: Path) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        service.send("", "showing", "m")
        service.turn()
        slow = service.send("", "set_spline_knots", 4)
        service.turn()
        late = service.send("", "paging", 0, 2)
        service.cancel("tiles")
        service.turn()
        seen = _settle(service)
    finally:
        service.close()
    order = _kinds(seen)
    assert order.index((slow, DONE)) < order.index((late, DONE))


def test_a_request_waits_behind_a_quick_verb_that_is_held_back(long_tree: Path) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        service.send("", "showing", "m")
        service.turn()
        slow = service.send("", "set_spline_knots", 4)
        rows = service.send("", "paging", 0, 2)
        service.turn()
        seen = _settle(service)
    finally:
        service.close()
    order = _kinds(seen)
    assert order.index((slow, DONE)) < order.index((rows, DONE))


def test_a_newer_request_in_the_lane_of_the_job_in_flight_cancels_that_job(
    long_tree: Path,
) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        older = service.send("", "showing", "m")
        service.turn()
        newer = service.send("", "showing", "w")
        seen = _settle(service)
    finally:
        service.close()
    order = _kinds(seen)
    assert _one(seen, older, CANCELLED).payload == _service.REPLACED
    assert order.index((older, CANCELLED)) < order.index((newer, DONE))


def test_a_cancel_of_a_ticket_waiting_in_a_lane_drops_it(long_tree: Path) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        service.send("", "showing", "m")
        service.turn()
        waiting = service.send("", "paging")
        service.turn()
        service.cancel(waiting)
        seen = _settle(service)
    finally:
        service.close()
    assert _one(seen, waiting, CANCELLED).payload == _service.DROPPED


def test_a_cancel_of_a_lane_before_the_loop_looks_at_it_drops_what_was_sent(
    service: InlineService,
) -> None:
    ticket = service.send("", "showing", "m")
    service.cancel("picture")
    seen = _settle(service)
    assert _one(seen, ticket, CANCELLED).payload == _service.DROPPED


def test_a_cancel_of_a_ticket_before_the_loop_looks_at_it_drops_it(service: InlineService) -> None:
    ticket = service.send("", "paging")
    service.cancel(ticket)
    seen = _settle(service)
    assert _one(seen, ticket, CANCELLED).payload == _service.DROPPED


def test_a_write_with_no_file_is_answered_and_no_session_is_written(tmp_path: Path) -> None:
    session = tmp_path / "kept.json"
    service = InlineService(Workbench(), session=session)
    try:
        ticket = service.send("save", "saving", str(tmp_path / "x.C"), "macro")
        seen = _settle(service)
    finally:
        service.close()
    assert _one(seen, ticket, DONE).payload.result is None
    assert not session.exists()


def test_a_cancel_of_a_lane_whose_request_has_already_arrived_drops_it(
    long_tree: Path,
) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        service.send("", "showing", "m")
        service.turn()
        waiting = service.send("", "paging")
        service.turn()
        service.cancel("rows")
        seen = _settle(service)
    finally:
        service.close()
    assert _one(seen, waiting, CANCELLED).payload == _service.DROPPED


def test_a_cancel_of_a_ticket_already_answered_while_another_waits_does_nothing(
    long_tree: Path,
) -> None:
    workbench = Workbench()
    workbench.open(long_tree)
    service = InlineService(workbench)
    try:
        answered = service.send("", "paging", 0, 2)
        _settle(service)
        service.send("", "showing", "m")
        service.turn()
        service.send("", "paging", 2, 2)
        service.turn()
        service.cancel(answered)
        seen = _settle(service)
    finally:
        service.close()
    assert [one.ticket for one in seen if one.ticket == answered] == []


def test_a_loop_that_cannot_settle_says_so_rather_than_turning_for_ever() -> None:
    service = InlineService(Workbench())
    try:
        service.send("", "paging")
        with pytest.raises(UnsupportedFeatureError, match="did not settle in 0 turns"):
            service.settle(0)
    finally:
        service.close()


# -- what crosses a pipe, and what cannot -----------------------------------------------------


def test_a_tile_crosses_without_the_function_it_was_fitted_with(tmp_path: Path) -> None:
    """A spline's function is built from a lambda, so a tile keeps the picture and not the fit."""
    workbench = Workbench()
    workbench.open(Path(write_demo(tmp_path / "tiles")))
    workbench.activate("demo.root:events/m")
    workbench.show("m")
    fitted = [tile for tile in workbench.explore() if tile.function is not None]
    assert fitted, "no tile of the explorer was fitted at all"
    for tile in fitted:
        assert pickle.dumps(carried(tile))
        assert carried(tile).function is None
        assert carried(tile).name == tile.name


def test_a_study_of_two_variables_carries_its_surface_and_not_the_fit_behind_it(
    tmp_path: Path,
) -> None:
    workbench = Workbench()
    workbench.open(Path(write_demo(tmp_path / "surface")))
    workbench.activate("demo.root:events/pt")
    workbench.plot_axes("pt", "m")
    workbench.set_chart("COLZ")
    study = workbench.fit("xylandau")
    surface = study.surface_fit
    assert surface is not None and surface.function is not None
    assert carried(study).surface_fit is not None
    assert carried(study).surface_fit.function is None
    assert pickle.dumps(carried(study))


def test_what_carried_leaves_alone_is_what_a_pipe_already_takes() -> None:
    assert carried(None) is None
    assert carried(Snapshot) is Snapshot
    assert carried(("a name", 2)) == ("a name", 2)


class _Pipe:
    """A pipe with its messages already in it, so that a stop after a request is one read."""

    def __init__(self, arriving: list[Any]) -> None:
        self._arriving = arriving
        self.sent: list[Event] = []

    def send(self, event: Event) -> None:
        """Keep what the loop said, which is what the test then looks at."""
        self.sent.append(event)

    def poll(self, timeout: float = 0.0) -> bool:
        """Whether there is a message left, which is true until the list runs out."""
        return bool(self._arriving)

    def recv(self) -> Any:
        """Take the next message."""
        return self._arriving.pop(0)


def test_a_stop_that_comes_with_a_request_is_read_without_waiting_for_another() -> None:
    loop = Loop(Workbench())
    pipe = _Pipe([Request(1, "", "steps"), None])
    loop.serve(pipe)
    assert [one.kind for one in pipe.sent] == [READY]
    assert loop.idle


class _Quiet:
    """A pipe that says nothing for the first looks and then hands over what was sent later."""

    def __init__(self, first: Any, then: list[Any], quiet: int = 2) -> None:
        self._first = [first]
        self._then = list(then)
        self._quiet = quiet
        self.sent: list[Event] = []

    def send(self, event: Event) -> None:
        """Keep what the loop said, which is what the test then looks at."""
        self.sent.append(event)

    def poll(self, timeout: float = 0.0) -> bool:
        """Empty for the first looks - an empty pipe, while a job runs - and then not."""
        if self._quiet:
            self._quiet -= 1
            return False
        return bool(self._first or self._then)

    def recv(self) -> Any:
        """Take the next message, the one the loop was given first and then what came later."""
        return self._first.pop(0) if self._first else self._then.pop(0)


def test_a_job_in_flight_reads_an_empty_pipe_without_waiting_for_a_message(demo: Path) -> None:
    """The loop looks at the pipe between two steps, so a cancel is seen within one step."""
    workbench = Workbench()
    workbench.open(demo)
    workbench.show("m")
    loop = Loop(workbench)
    pipe = _Quiet(Request(1, "tiles", "exploring"), [Request(2, "", "steps"), None], quiet=3)
    loop.serve(pipe)
    kinds = [one.kind for one in pipe.sent]
    assert kinds[0] == READY and PROGRESS in kinds
    assert (2, DONE) not in _kinds(pipe.sent)
    assert loop.idle


def test_a_long_job_hands_a_face_a_picture_at_each_tenth_and_no_more(tmp_path: Path) -> None:
    """A picture is made from everything read so far, so one per step would cost the whole tree."""
    path = tmp_path / "many.root"
    with create(str(path)) as held:
        held["events"] = {f"c{at}": np.arange(1_000.0) + at for at in range(20)}
    workbench = Workbench()
    workbench.open(path)
    workbench.show("c0")
    service = InlineService(workbench)
    try:
        ticket = service.send("", "comparing")
        seen = _settle(service)
    finally:
        service.close()
    progress = [one for one in seen if one.ticket == ticket and one.kind == PROGRESS]
    pictures = [one for one in progress if one.payload.plot_data is not None]
    assert 1 <= len(pictures) <= _service.PAINT + 1
    assert len(pictures) < len(progress)
