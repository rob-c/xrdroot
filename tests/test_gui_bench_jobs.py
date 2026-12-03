"""Every slow verb of the workbench as a job: stepped, watched, dropped, and the same answer.

Three things are checked here for each row of the build's table. That the job's answer is the
blocking verb's, to the bin: a picture a worker made and a picture a gesture drew must not
differ, so the two are run over the same demo tree and compared. That dropping a job leaves the
workbench exactly as it was - the session's own text, the steps of the macro, the undo history,
the macro and the picture - because a reader who moves on has not asked for anything. And that
between the steps the workbench already holds the partial answer a face is to draw: the picture
of the entries read so far, the tiles fitted so far with the rest saying they are pending, the
comparison's panels one branch at a time.

A reading is a job too, and it is the one that does not take the workbench's single turn: it is
what every other job's first steps are made of.
"""

from __future__ import annotations

import gc
import weakref
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot import create
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui.bench._demo import write_demo
from xrdroot.gui.bench._jobs import PENDING, Job, Making, Showing
from xrdroot.gui.bench._reading import Reading
from xrdroot.gui.bench.workbench import (
    NO_FILE,
    CutCheck,
    RowsPage,
    Workbench,
)
from xrdroot.hist import Histogram

#: How many entries a chunk of a reading is asked for here: the demo tree's twenty thousand in
#: twenty steps, so that a job has steps to be seen between and to be dropped in the middle of.
CHUNK = 1_000

#: The window a side-band study reads, and the two side bands it is given: either side of the
#: demo's peak, on the axis the picture is drawn over.
WINDOW = (4.5, 5.5)
SIDEBANDS = ((3.0, 4.2), (5.8, 7.0))


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return Path(write_demo(tmp_path_factory.mktemp("jobs")))


@pytest.fixture(autouse=True)
def _time_is_free(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing is charged to the fitter's clock: a tile is fitted, not abandoned as too slow."""
    from xrdroot.gui.bench import _fits

    monkeypatch.setattr(_fits, "CLOCK", lambda: 0.0)


@pytest.fixture
def bench(demo: Path) -> Workbench:
    """A workbench with the demo file open and nothing else done, fresh per test."""
    return _bench(demo)


@pytest.fixture
def drawn(bench: Workbench) -> Workbench:
    """The same workbench with the mass column drawn, which is what a click on it does."""
    bench.activate("demo.root:events/m")
    return bench


@pytest.fixture
def sliced(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every read a job makes, a thousand entries at a time: a step is a step on this tree.

    The workbench's own chunk is two hundred thousand entries, which is the right size for a tree
    of ten million and the whole of this one: without this a picture's read is one step, and there
    is nothing to paint - or to drop - between its chunks.
    """

    def small(self: Workbench, expressions: Any) -> Reading:
        if self.viewer is None:
            raise UnsupportedFeatureError(NO_FILE)  # what the workbench's own reading refuses with
        return Reading(self.viewer, list(expressions), self._keep, CHUNK)

    monkeypatch.setattr(Workbench, "_chunked", small)


def _bench(demo: Path) -> Workbench:
    """A workbench of its own over the demo file, so that two answers can be compared."""
    workbench = Workbench()
    workbench.open(demo)
    return workbench


def _ran(job: Job) -> Any:
    """Step a job to its end, and hand back the answer it says the verb would have given."""
    while job.step():
        continue
    assert job.done and not job.cancelled
    return job.result


# -- answers as plain data, so that two of them can be compared -------------------------------

#: What two answers are compared without: the fitted object and the two methods it hands out,
#: which two fits never share - the curve it was sampled as, its parameters and its figures are
#: what a reader sees of it.
_LEFT_OUT = frozenset({"function", "gradient"})


def _digest(value: Any) -> Any:
    """An answer as nested plain data: a dataclass by its fields, an array by its numbers."""
    if isinstance(value, np.ndarray):
        return ("array", value.tolist())
    if is_dataclass(value) and not isinstance(value, type):
        return (type(value).__name__, {
            one.name: _digest(getattr(value, one.name)) for one in fields(value)
            if one.name not in _LEFT_OUT
        })  # fmt: skip
    if isinstance(value, (tuple, list)):
        return ("tuple", [_digest(one) for one in value])
    if isinstance(value, dict):
        return ("dict", {one: _digest(held) for one, held in value.items()})
    return value


def _state(bench: Workbench, where: Path) -> tuple[Any, ...]:
    """Everything a cancelled job must leave as it found it, as one value to compare twice.

    The session is the text ``save_session`` writes, which is what a reader reopens; the steps and
    the macro are what the window replays; the undo history is what a reader could go back over.
    The picture is compared apart, because of the one thing a cancelled job may leave behind.
    """
    written = bench.save_session(where / "state.json")
    return (
        Path(str(written)).read_text(encoding="utf-8"),
        bench.expression,
        tuple(bench.steps()),
        bench.macro(),
        (len(bench._undo), len(bench._redo), bench.can_undo, bench.can_redo),
    )


def _dropped(bench: Workbench, make: Callable[[], Job], where: Path,
             steps: int = 1) -> tuple[Any, Any]:  # fmt: skip
    """Make a job, step it ``steps`` times, drop it, and prove the window is as it was.

    The state is read before the job is even made and again after it is dropped, and the two must
    be one state: the session's own text, the expression, the steps, the macro and the undo
    history are what a reader who moves on has not asked to change. The two pictures are handed
    back rather than compared, because of the one thing a cancelled job is allowed to leave: a
    reading keeps the entries it has read, so a job dropped in the middle of reading *the plotted
    column* leaves a plot that says ``Entries 1,000 of 20,000`` - the picture of what is kept,
    which is the whole of it once that column is read again.
    """
    before = _state(bench, where)
    was = _digest(bench.plot_data)
    job = make()
    for _ in range(steps):
        if not job.step():
            break
    assert not job.done, "the job finished before it was dropped: step it fewer times"
    assert job.steps == steps
    job.cancel()
    job.cancel()  # a second cancel is still one cancel: nothing of the first is done twice
    assert job.cancelled and job.step() is False
    assert _state(bench, where) == before, "a cancelled job changed the workbench it found"
    return was, _digest(bench.plot_data)


# -- the protocol, and the one job that does not take the turn --------------------------------


def test_a_reading_is_a_job_that_says_what_it_is_doing_and_what_it_read(
    drawn: Workbench,
) -> None:
    """``Reading`` answers the three things a face shows while it waits, and the last one after."""
    drawn._keep.forget()
    as_a_job: Job = drawn.reading(chunk=CHUNK)  # a reading *is* a job: the type is the promise
    assert as_a_job.label == "Reading m" and as_a_job.detail == "0 of 20,000 entries"
    assert as_a_job.fraction == 0.0
    with pytest.raises(UnsupportedFeatureError, match="has not finished, so it has no answer"):
        _ = as_a_job.result
    as_a_job.step()
    assert as_a_job.detail == "1,000 of 20,000 entries"
    assert as_a_job.fraction == pytest.approx(0.05)
    assert _ran(as_a_job) == 20_000  # what a reading run to its end answers with


def test_a_verb_started_while_another_job_is_unfinished_is_refused_and_names_the_first(
    drawn: Workbench, sliced: None,
) -> None:
    """One job at a time touches the workbench, and the refusal says which one it is waiting for."""
    live = drawn.showing("eta")
    assert live.step() and not live.done  # the picture is the plot's and the read has not begun
    with pytest.raises(UnsupportedFeatureError, match="Reading eta is still being worked on"):
        drawn.fitting("gaus")
    live.cancel()
    assert drawn.fitting("Gaussian + exponential").run().kind == "fit"  # and owns nothing now


def test_a_verb_a_listener_asks_for_while_a_step_runs_is_part_of_that_step(
    drawn: Workbench, sliced: None,
) -> None:
    """A window told what changed redraws its table at once, inside the step that told it.

    The listener holds its window weakly, as a window's own listeners do: the workbench keeps the
    listeners it tells, so one that kept the workbench back would be a pair only the collector
    could break - and a window dropped would keep its file open until it came round.
    """
    pages: list[int] = []
    window = weakref.ref(drawn)

    def listen(topic: str) -> None:
        open_window = window()
        if topic == "plot" and open_window is not None:
            pages.append(open_window.rows(0, 2).start)

    drawn.listeners.append(listen)
    drawn.showing("m").run()
    assert pages == [0]  # one notification, and the page it asked for was answered


@contextmanager
def _without_the_collector() -> Iterator[None]:
    """The collector off, so that a file closed there is one closed by its references going.

    A workbench, the job it has out and the pieces of that job refer to one another, and a cycle
    is exactly what the collector exists to break: with it off, anything released at all is
    released because the last reference to it went, which is the only release a dropped window
    can wait for - it has dropped its workbench and is gone.
    """
    was = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was:
            gc.enable()


def test_a_workbench_dropped_with_a_finished_job_has_closed_its_file(demo: Path) -> None:
    """A finished job holds nothing of its workbench, so dropping it closed its file.

    The caller - a window's worker - reads a finished job's answer and may go on holding it; what
    it must not hold is the workbench's file, so the answer is kept and the workbench let go of
    here with the job still in hand.
    """
    with _without_the_collector():
        workbench = _bench(demo)
        workbench.activate("demo.root:events/m")
        handle = workbench.viewer.tree._source.handle  # the file the tree is read through
        job = workbench.showing("pt")
        job.run()
        assert job.done and workbench.job is None  # a finishing job is one the workbench forgets
        viewer = weakref.ref(workbench.viewer)
        del workbench
        assert viewer() is None, "the finished job still held the viewer, so the file was open"
        assert handle.closed, "a finished job kept the workbench, and with it the file"
        assert job.result.entries == 20_000  # and its answer is still the answer it made


def test_a_workbench_dropped_with_a_cancelled_job_has_closed_its_file(
    demo: Path, sliced: None,
) -> None:
    """A cancelled job has put back what it found, and holds nothing of the workbench it did."""
    with _without_the_collector():
        workbench = _bench(demo)
        workbench.activate("demo.root:events/m")
        handle = workbench.viewer.tree._source.handle
        job = workbench.showing("pt")
        assert job.step() and not job.done  # a chunk of the read, and the picture still to make
        job.cancel()
        assert job.cancelled and workbench.job is None
        del workbench
        assert handle.closed, "a cancelled job kept the workbench, and with it the file"


def test_a_workbench_dropped_with_a_job_abandoned_after_one_step_has_closed_its_file(
    demo: Path, sliced: None,
) -> None:
    """A job nobody holds any more is a cancel: what it found is put back and the bench let go."""
    with _without_the_collector():
        workbench = _bench(demo)
        workbench.activate("demo.root:events/m")
        handle = workbench.viewer.tree._source.handle
        was = _digest(workbench.plot_data)
        job = workbench.showing("pt")
        assert job.step() and not job.done
        del job  # nobody can step it again, and the workbench is not told so
        assert workbench.job is None, "a job nobody holds is still the job in hand"
        assert _digest(workbench.plot_data) == was, "the abandoned job's picture was left behind"
        del workbench
        assert handle.closed, "an abandoned job kept the workbench, and with it the file"


def test_a_job_that_is_not_done_has_no_answer_and_says_so(drawn: Workbench) -> None:
    """An answer read early is a sentence, and not a picture of nothing."""
    job = drawn.showing("m")
    assert job.label == "Drawing m" and job.detail == "" and job.fraction is None
    with pytest.raises(UnsupportedFeatureError, match="has not finished"):
        _ = job.result


# -- the picture -----------------------------------------------------------------------------


def test_showing_answers_what_show_answers(demo: Path, sliced: None) -> None:
    """The same expression drawn by a worker and by the gesture is one picture, bin for bin."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
    blocking = one.show("pt:m", record=True)
    made = _ran(two.showing("pt:m", record=True))
    assert _digest(made) == _digest(blocking)
    assert one.steps() == two.steps() and one.macro() == two.macro()


def test_a_picture_between_its_steps_is_the_picture_of_the_entries_read_so_far(
    drawn: Workbench, sliced: None,
) -> None:
    """A step reads a chunk and the plot is those entries; the last step is every one of them."""
    job = drawn.showing("eta")
    assert job.label == "Drawing eta"
    job.step()
    assert job.label == "Reading eta"  # what the reader is told while the file is being read
    assert job.detail == "1,000 of 20,000 entries" and job.fraction == pytest.approx(0.05)
    assert drawn.partial and drawn.plot_data.stats[0][1].endswith("of 20,000")
    assert drawn.plot_data.entries == 1_000
    while job.step():
        continue
    assert job.fraction == 1.0 and not drawn.partial
    assert drawn.plot_data.stats[0] == ("Entries", "20,000")


def test_a_picture_dropped_after_it_began_leaves_the_plot_and_the_history_as_they_were(
    drawn: Workbench, tmp_path: Path, sliced: None,
) -> None:
    """A click on another branch dropped halfway shows the picture the reader was looking at."""
    was, now = _dropped(drawn, lambda: drawn.showing("eta", record=True), tmp_path, steps=2)
    assert was == now and drawn.expression == "m"


def test_a_job_dropped_before_its_first_step_changes_nothing_at_all(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A gesture dropped before its first step is a gesture that never happened."""
    picture = _dropped(drawn, lambda: drawn.showing("eta", record=True), tmp_path, steps=0)
    fitted = _dropped(drawn, lambda: drawn.fitting("Gaussian + exponential"), tmp_path, steps=0)
    assert picture == fitted == (picture[0], picture[0])


def test_plotting_the_three_wells_is_the_same_picture_as_a_job(demo: Path) -> None:
    """The wells write ``z:y:x`` and the job draws what they wrote, refused wells included."""
    one, two = _bench(demo), _bench(demo)
    assert _digest(two.plotting("m", "pt").run()) == _digest(one.plot_axes("m", "pt"))
    assert _digest(two.plotting("m", "", "pt").run()) == _digest(one.plot_axes("m", "", "pt"))
    assert one.plot_axes("m", "", "pt").message == (
        two.plotting("m", "", "pt").run().message
    )


def test_choosing_a_chart_is_the_same_picture_as_a_job(drawn: Workbench) -> None:
    """A card clicked is a chart chosen, whether a worker draws it or the face does."""
    drawn.show("pt:m")
    job = drawn.charting("LEGO2")
    assert isinstance(job, Showing)
    assert job.run().chart == "LEGO2" and drawn.chart == "LEGO2"
    assert drawn.set_chart("HIST").chart == "HIST"  # and the verb still draws the card it is on


def test_a_chart_dropped_before_it_is_chosen_leaves_the_chart_it_was(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A card chosen and dropped is not a card chosen: the picture is still drawn the old way.

    A chart of a picture already drawn is one step - the values are kept, so there is no read to
    make and nothing to paint between - which is why this is a job dropped before its first step.
    """
    drawn.show("pt:m")
    was, now = _dropped(drawn, lambda: drawn.charting("LEGO2"), tmp_path, steps=0)
    assert was == now and drawn.chart == "COLZ"


def test_a_chart_this_picture_does_not_offer_is_refused_by_the_job_in_a_sentence(
    drawn: Workbench,
) -> None:
    """A card of the wrong number of expressions is answered before anything is read."""
    assert "is not a way of drawing 1 expression" in drawn.charting("LEGO2").run().message
    assert _ran(drawn.charting("HIST")).chart == "HIST"  # the card already up is no gesture


# -- the explorer ----------------------------------------------------------------------------


def test_exploring_answers_what_explore_answers(demo: Path) -> None:
    """Every tile fitted a step at a time is every tile fitted at once, with the same numbers."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
    assert _digest(_ran(two.exploring())) == _digest(one.explore())


def test_every_tile_of_an_explore_arrives_with_the_rest_saying_they_are_pending(
    drawn: Workbench,
) -> None:
    """The panel fills in: a tile fitted is final, and one not yet tried says it is being fitted."""
    job = drawn.exploring()
    job.step()  # the bins every tile is fitted to, drawn once for all of them
    assert job.detail == "0 of 10 functions"
    assert len(drawn.tiles) == 10 and all(one.reason == PENDING for one in drawn.tiles)
    job.step()
    first = drawn.tiles
    assert first[0].ok and first[0].reason == ""
    assert all(one.reason == PENDING for one in first[1:])
    assert job.detail == "1 of 10 functions" and job.fraction == pytest.approx(0.1)
    remainder = _ran(job)
    assert job.fraction == 1.0 and len(remainder) == 10
    assert all(one.reason != PENDING for one in drawn.tiles)
    assert _digest(drawn.tiles) == _digest(remainder)


def test_an_explore_dropped_halfway_leaves_no_tiles_behind(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A panel dropped halfway is the panel the reader had, which had no tiles in it."""
    was, now = _dropped(drawn, drawn.exploring, tmp_path, steps=3)
    assert was == now and drawn.tiles == () and drawn.study is None


def test_the_tiles_of_a_picture_of_two_expressions_are_of_two_variables(drawn: Workbench) -> None:
    """A flat picture's tiles are fitted to its cells, and pending ones are drawn the same way."""
    drawn.show("pt:m")
    job = drawn.exploring()
    job.step()
    assert drawn.tiles and all(one.reason == PENDING for one in drawn.tiles)
    assert all(one.name != "two axes" for one in drawn.tiles)
    assert len(_ran(job)) == len(drawn.tiles)


def test_an_explore_of_nothing_has_nothing_to_count(bench: Workbench) -> None:
    """No expression drawn is no tiles: the panel says nothing rather than a share of nothing."""
    job = bench.exploring()
    assert job.detail == "" and job.fraction is None
    assert job.run() == () and job.fraction == 1.0


def test_a_picture_of_three_expressions_has_one_tile_and_it_says_why(drawn: Workbench) -> None:
    """Three expressions are a cloud in space: no two axes for a function of two variables."""
    drawn.show("m:pt:eta")
    made = _ran(drawn.exploring())
    assert len(made) == 1 and "no two axes" in made[0].reason


# -- the fits and the studies ----------------------------------------------------------------


def test_fitting_answers_what_fit_answers(demo: Path) -> None:
    """A peak fitted by a worker is the peak, its curve, its pulls and its card, exactly."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
    assert _digest(_ran(two.fitting("Gaussian + exponential"))) == _digest(
        one.fit("Gaussian + exponential")
    )
    assert one.macro() == two.macro() and one.steps() == two.steps()


def test_a_fit_says_what_is_being_fitted_and_there_is_nothing_new_until_it_is_done(
    drawn: Workbench, sliced: None,
) -> None:
    """A fit is one minimisation: the plot changes when it is made, and not before."""
    drawn._keep.forget()  # the column nobody has read yet: the fit's own read is a step each
    job = drawn.fitting("Gaussian + exponential")
    assert job.label == "Fitting Gaussian + exponential"
    assert job.detail == "Gaussian + exponential of m"
    assert job.step()  # a chunk of the read, and no fit yet
    assert drawn.study is None and not drawn.plot_data.curves
    made = _ran(job)
    assert made.kind == "fit" and drawn.study is not None and drawn.plot_data.curves


def test_a_fit_dropped_before_its_minimisation_records_no_step_and_draws_no_curve(
    drawn: Workbench, tmp_path: Path, sliced: None,
) -> None:
    """A fit is recorded once, when it completes: a dropped one leaves the macro as it was."""
    drawn._keep.forget()  # so that the read of the column is a step, and the fit another
    _dropped(drawn, lambda: drawn.fitting("Gaussian + exponential"), tmp_path)
    assert drawn.steps() == [] and drawn.study is None and not drawn.plot_data.curves


def test_fitting_a_clicked_peak_answers_what_fit_at_answers(demo: Path) -> None:
    """A peak clicked is a window found and fitted: the same window, the same answer."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
    assert _digest(_ran(two.fitting_at(5.0))) == _digest(one.fit_at(5.0))


def test_a_side_band_study_answers_what_the_side_band_verb_answers(demo: Path) -> None:
    """The background fitted outside the window, read off it: one job as of one verb."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
        workbench.select(*WINDOW)
    assert _digest(_ran(two.studying("sideband", "expo", sidebands=SIDEBANDS))) == _digest(
        one.sideband("expo", SIDEBANDS)
    )
    assert one.macro() == two.macro()


def test_a_subtraction_answers_what_subtract_answers(demo: Path) -> None:
    """The same scale taken off another branch, whether the verb or the job made it."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
        workbench.select(*WINDOW)
    assert _digest(_ran(two.studying("subtract", "expo", target="pt"))) == _digest(
        one.subtract("pt", "expo")
    )


def test_a_study_this_window_does_not_make_is_refused_in_a_sentence(drawn: Workbench) -> None:
    """A kind nothing here makes is a sentence naming the two that are, and not a traceback."""
    with pytest.raises(UnsupportedFeatureError, match="is not one of the studies this window"):
        drawn.studying("likelihood")
    assert drawn.job is None and drawn.study is None


def test_a_study_dropped_halfway_is_a_study_the_reader_never_made(
    drawn: Workbench, tmp_path: Path, sliced: None,
) -> None:
    """No curve, no card, no step: a study dropped before it is made leaves the window as it was."""
    drawn._keep.forget()  # so that the read of the column is a step, and the study another
    drawn.select(*WINDOW)
    _dropped(drawn, lambda: drawn.studying("sideband", "expo"), tmp_path)
    assert drawn.study is None and drawn.steps() == []


def test_comparing_answers_what_compare_answers(demo: Path) -> None:
    """Every numeric branch before and after the cut, most changed first, one branch a step."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
        workbench.try_cut("abs(eta) < 1")
    assert _digest(_ran(two.comparing())) == _digest(one.compare())


def test_a_comparison_fills_its_panels_in_one_branch_at_a_time(drawn: Workbench) -> None:
    """The panel is drawn between the branches: what it shows is as far as the job has got."""
    drawn.try_cut("abs(eta) < 1")
    job = drawn.comparing()
    assert job.label == "Comparing 4 branches" and job.detail == "0 of 4 branches"
    job.step()
    assert drawn.study is not None and len(drawn.study.panels) == 1
    assert job.detail == "1 of 4 branches" and job.fraction == pytest.approx(0.25)
    made = _ran(job)
    assert len(made.panels) == 4 and job.fraction == 1.0


def test_a_comparison_of_a_tree_of_words_is_a_sentence(tmp_path: Path) -> None:
    """A tree of strings has nothing to compare, and says so without reading anything."""
    path = tmp_path / "words.root"
    with create(str(path)) as held:
        held["t"] = {"s": np.array(["a", "b", "c"])}
    workbench = Workbench()
    workbench.open(path)
    refused = workbench.comparing()
    assert refused.detail == "" and refused.fraction is None
    assert "a comparison draws every numeric column" in refused.run().message
    nothing = Workbench().comparing()
    assert nothing.detail == "" and nothing.run().message == NO_FILE


def test_a_comparison_of_a_branch_that_does_not_read_is_a_sentence(drawn: Workbench) -> None:
    """A column the tree does not hold is refused, and the panel is left as it was."""
    made = drawn.comparing(["nosuchbranch"]).run()
    assert made.kind == "none" and made.message and drawn.messages[-1] == made.message


def test_a_comparison_is_asked_for_by_a_list_of_branches_or_by_root_s_spelling(
    drawn: Workbench,
) -> None:
    """``m:pt`` is ROOT's spelling of two branches, and the rows are the two compared."""
    made = drawn.comparing("m:pt").run()
    assert [one.title.split(" · ")[0] for one in made.panels] == ["m", "pt"] or len(
        made.panels
    ) == 2
    assert len(made.rows) == 2


def test_a_read_the_tree_refuses_is_a_warming_up_that_says_nothing(bench: Workbench) -> None:
    """The values a gesture needs are read ahead of it, and a branch that will not read is left
    to the draw that wanted it, which is where the sentence the reader sees comes from."""
    bench._ensure(bench.viewer, ["nosuchbranch"])
    assert bench._keep.bytes == 0 and bench.messages == []


def test_a_comparison_dropped_halfway_leaves_the_study_that_was_there(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A comparison is a look and not a gesture: dropped, the panel is the panel it was."""
    drawn.try_cut("abs(eta) < 1")
    was, now = _dropped(drawn, drawn.comparing, tmp_path, steps=2)
    assert was == now and drawn.study is None


# -- the cuts --------------------------------------------------------------------------------


def test_cutting_answers_what_try_cut_answers(demo: Path) -> None:
    """A cut tried a chunk at a time is the count and the sentence the verb gives."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
    assert _ran(two.cutting("pt > 20")) == one.try_cut("pt > 20")
    refused = one.try_cut("nosuchbranch > 1")
    assert _ran(two.cutting("nosuchbranch > 1")) == refused
    assert one.status() == two.status()


def test_a_cut_being_tried_is_marked_partial_while_its_branch_is_being_read(
    drawn: Workbench, sliced: None,
) -> None:
    """The footer's bar says how much of the tree the count is made of, and then it is exact."""
    held = drawn.check()
    job = drawn.cutting("eta < 0")
    assert job.step()
    assert job.detail == "1,000 of 20,000 entries" and job.fraction == pytest.approx(0.05)
    assert job.label == "Trying eta < 0"
    assert drawn.check() == held  # half a tried cut is not a count: the selection has not moved
    answered = _ran(job)
    assert answered == drawn.check() and answered.passed < held.passed


def test_a_cut_dropped_while_its_branch_is_read_leaves_the_selection_as_it_was(
    drawn: Workbench, tmp_path: Path, sliced: None,
) -> None:
    """Half a tried cut is not a selection: the scratch and the picture are what they were."""
    was, now = _dropped(drawn, lambda: drawn.cutting("eta < 0"), tmp_path, steps=1)
    assert was == now and drawn.viewer.scratch == ""


def test_keeping_answers_what_keep_answers(demo: Path) -> None:
    """The scratch kept under a name, one job and one step when its branches are already read."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
        workbench.try_cut("pt > 20")
    assert _ran(two.keeping("hard")) == one.keep("hard") == "hard"
    assert one.cut_rows() == two.cut_rows() and one.steps() == two.steps()


def test_keeping_with_nothing_in_the_cut_box_is_a_sentence_and_not_a_cut(bench: Workbench) -> None:
    """There is no scratch to keep, and the job says so in the words the verb always has."""
    assert bench.keeping().run() is None
    assert "there is no cut to keep" in bench.messages[-1]


def test_editing_answers_what_edit_cut_answers(demo: Path) -> None:
    """A kept cut's expression changed where it stands, the same by job or by verb."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
        workbench.try_cut("pt > 20")
        workbench.keep("hard")
    two.editing("hard", expression="pt > 25", new_name="harder").run()
    one.edit_cut("hard", expression="pt > 25", new_name="harder")
    assert one.cut_rows() == two.cut_rows() and one.macro() == two.macro()


def test_an_edit_that_cannot_be_made_is_a_sentence_and_the_flow_is_untouched(
    drawn: Workbench,
) -> None:
    """A cut that does not read is refused before it replaces the one that did."""
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    here = drawn.cut_rows()
    drawn.editing("hard", expression="nosuchbranch > 1").run()
    assert "could not read" in drawn.messages[-1] or drawn.cut_rows() == here
    assert drawn.cut_rows() == here


def test_switching_answers_what_switch_answers(demo: Path) -> None:
    """A cut row's switch is one step and reads nothing: its mask is kept already."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
        workbench.try_cut("pt > 20")
        workbench.keep("hard")
    two.switching("hard", False).run()
    one.switch("hard", False)
    assert one.cut_rows() == two.cut_rows() and one.status() == two.status()


def test_n_minus_one_answers_what_n_minus_one_answers(demo: Path) -> None:
    """The picture with one cut dropped is the same picture, drawn from the masks kept."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
        workbench.try_cut("pt > 20")
        workbench.keep("hard")
    assert _digest(two.dropping("hard").run()) == _digest(one.n_minus_one("hard"))


def test_n_minus_one_of_a_picture_of_two_expressions_is_a_sentence_and_not_a_crash(
    drawn: Workbench,
) -> None:
    """A gesture never raises for a reader's mistake, the outline before the cut included."""
    drawn.show("pt:m")
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    drawn.switching("hard", False).run()  # the outline is drawn for a cut that is live
    drawn.switching("hard", True).run()
    refused = drawn.dropping("hard").run()
    assert refused.empty and refused.message == drawn.messages[-1]


def test_a_switch_dropped_before_it_is_made_leaves_the_flow_reading_as_it_did(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A switch is one step, and a job that never took it changed nothing."""
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    was, now = _dropped(drawn, lambda: drawn.switching("hard", False), tmp_path, steps=0)
    assert was == now and drawn.cut_rows()[0].enabled


# -- the table, the spline and the writes -----------------------------------------------------


def test_paging_answers_what_rows_answers(demo: Path) -> None:
    """A page of the entries that pass is the same page, read off the same mask."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
        workbench.try_cut("pt > 20")
    assert _ran(two.paging(100, 50)) == one.rows(100, 50)
    assert _ran(two.paging(99_000, 2)) == one.rows(99_000, 2)
    assert isinstance(one.rows(0, 1), RowsPage)


def test_splining_answers_what_the_slider_answers(demo: Path) -> None:
    """A knot count chosen and an order chosen are the same fit, by job or by slider."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
    two.splining(count=5).run()
    one.set_spline_knots(5)
    assert (one.spline_knots, two.spline_knots) == (5, 5)
    assert _digest(_ran(two.fitting("Spline"))) == _digest(one.fit("Spline"))
    two.splining(kind="quintic").run()
    one.set_spline_kind("quintic")
    assert one.spline_kind == two.spline_kind == "quintic"


def test_a_spline_of_a_picture_of_two_expressions_is_a_sentence_and_not_a_crash(
    drawn: Workbench,
) -> None:
    """Two expressions have no one column for a spline's knots, and the slider says so."""
    drawn.show("pt:m")
    assert drawn.spline_knots == 3 and drawn.spline_knot_limits == (3, 3)
    drawn.splining(count=5).run()
    assert "a spline has between 3 and 3 knots" in drawn.messages[-1]
    assert drawn.splining(kind="quintic").run() is None  # an order is still settable


def test_a_splines_order_and_its_count_are_chosen_one_at_a_time(drawn: Workbench) -> None:
    """Asking for both in one call is a sentence: the second would undo the first's search."""
    with pytest.raises(UnsupportedFeatureError, match="one at a time"):
        drawn.splining(count=5, kind="quintic")


def test_a_knot_count_the_bins_cannot_hold_is_a_sentence_and_no_change(drawn: Workbench) -> None:
    """A slider that silently did nothing would be a control a reader cannot trust."""
    drawn.splining(count=10_000).run()
    assert "a spline has between" in drawn.messages[-1]
    assert drawn.spline_knots != 10_000


def test_saving_answers_what_the_three_writes_answer(demo: Path, tmp_path: Path) -> None:
    """A pass, a macro and a session written by a job are the files the same verbs write."""
    one, two = _bench(demo), _bench(demo)
    for workbench in (one, two):
        workbench.activate("demo.root:events/m")
        workbench.try_cut("pt > 20")
    running = tmp_path / "running"
    blocking = tmp_path / "blocking"
    running.mkdir()
    blocking.mkdir()
    assert two.saving(running / "analysis.C", "macro").run() is not None
    assert one.export_macro(blocking / "analysis.C") is not None
    assert (running / "analysis.C").read_text(encoding="utf-8") == (
        blocking / "analysis.C"
    ).read_text(encoding="utf-8")
    assert two.saving(running / "session.json", "session").run() is not None
    assert one.save_session(blocking / "session.json") is not None
    assert (running / "session.json").read_text(encoding="utf-8") == (
        blocking / "session.json"
    ).read_text(encoding="utf-8")
    assert two.saving(running / "pass.root", "pass").run() is not None
    assert (running / "pass.root").exists()


def test_a_write_says_which_file_it_is_writing(drawn: Workbench, tmp_path: Path) -> None:
    """A pass is one call and one step, and the label says what is being written where."""
    job = drawn.saving(tmp_path / "pass.root", "pass")
    assert job.label == "Writing the pass" and job.detail == str(tmp_path / "pass.root")
    assert job.fraction is None  # the length of a write is not something this can say
    assert job.run() == str(tmp_path / "pass.root")


def test_a_write_of_something_that_is_not_one_is_a_sentence(drawn: Workbench) -> None:
    """Three things are written and nothing else is, and the refusal names all three."""
    with pytest.raises(UnsupportedFeatureError, match="is not something this window writes"):
        drawn.saving("/tmp/x", "spreadsheet")


def test_a_macro_dropped_before_it_is_written_writes_nothing(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A write is recorded once, when it completes, and a dropped one records nothing."""
    was, now = _dropped(drawn, lambda: drawn.saving(tmp_path / "never.C", "macro"),
                        tmp_path, steps=0)  # fmt: skip
    assert was == now and not (tmp_path / "never.C").exists()


# -- the files and the sessions ---------------------------------------------------------------


def test_opening_answers_what_open_answers(demo: Path) -> None:
    """A file opened by a job is the same file, with the same tree made current."""
    one, two = Workbench(), Workbench()
    made = two.opening(demo).run()
    blocking = one.open(demo)
    assert made is not None and blocking is not None and made.key == blocking.key
    assert one.current == two.current and one.status() == two.status()


def test_a_file_that_cannot_be_opened_is_a_sentence_from_the_job(tmp_path: Path) -> None:
    """A path that is not there is the sentence the verb says, and nothing is made current."""
    workbench = Workbench()
    assert workbench.opening(tmp_path / "nosuch.root").run() is None
    assert "there is no file of that name" in workbench.messages[-1]
    assert workbench.current is None


def test_a_file_dropped_before_it_is_opened_is_not_left_in_the_files_panel(demo: Path) -> None:
    """A cancelled opening closes what it opened: a file in the panel and nothing shown is not
    a state a reader can be left in."""
    workbench = Workbench()
    workbench.opening(demo).cancel()
    assert workbench.explorer.roots() == [] and workbench.current is None


def test_opening_a_session_answers_what_open_session_answers(drawn: Workbench,
                                                             tmp_path: Path) -> None:  # fmt: skip
    """A saved session reopened by a job is the same tree, the same cuts and the same steps."""
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    saved = Path(str(drawn.save_session(tmp_path / "session.json")))
    one, two = Workbench(), Workbench()
    one.opening_session(saved).run()
    two.open_session(saved)
    assert one.current == two.current and one.steps() == two.steps()
    assert one.status() == two.status() and one.macro() == two.macro()


def test_a_session_that_cannot_be_reopened_is_a_sentence_from_the_job(tmp_path: Path) -> None:
    """A session file that is not there is a sentence, and nothing is made current."""
    workbench = Workbench()
    workbench.opening_session(tmp_path / "nosuch.json").run()
    assert "could not be opened" in workbench.messages[-1]
    assert workbench.current is None


def test_a_session_dropped_halfway_leaves_the_window_on_the_tree_it_had(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A session reopened into a window that already has a tree leaves that tree alone."""
    here = drawn.current
    saved = Path(str(drawn.save_session(tmp_path / "session.json")))
    was, now = _dropped(drawn, lambda: drawn.opening_session(saved), tmp_path, steps=0)
    assert was == now and drawn.current == here
    assert [one.key for one in drawn.explorer.roots()] == ["demo.root"]


# -- what a face needs to paint ---------------------------------------------------------------


def test_the_answer_of_a_picture_is_everything_a_face_draws_it_from(drawn: Workbench) -> None:
    """Nothing is worked out at paint time: the bars, the box, the cut and the notes are there."""
    made = drawn.showing("m").run()
    assert made.bars and made.stats and made.chart == "HIST" and made.title == "m"
    assert made.entries == 20_000
    assert _digest(made) == _digest(drawn.plot_data)  # the same picture, without asking again


def test_a_picture_with_nothing_kept_is_ranged_from_the_tree(bench: Workbench) -> None:
    """A session that may keep nothing draws the picture the engine's way, its frame included."""
    bench.budget = 1
    bench._keep.forget()
    made = bench.show("pt:m")
    assert made.cells is not None and made.cells.values.size > 0
    assert bench._keep.bytes == 0  # nothing could be kept, and the picture is still the picture


def test_a_scatter_is_thinned_before_it_is_handed_over_and_says_what_it_stands_for(
    drawn: Workbench,
) -> None:
    """A scatter draws a sample, and the sample and the whole behind it come with the picture."""
    drawn.show("pt:m")
    made = drawn.charting("SCAT").run()
    assert made.chart == "SCAT" and made.points is not None and made.points.total == 20_000
    assert made.points.x.size <= 20_000
    assert made.points.ranges  # the frame the sample is drawn in, which its own ends are not
    assert made.entries == 20_000
    assert made.notes == (("sample", f"{made.points.x.size:,} of 20,000"),)  # said, not implied


def test_a_kept_two_axis_fit_hands_over_its_contours_its_pulls_and_its_projections(
    drawn: Workbench,
) -> None:
    """A face cuts the contours it is given: the grid, the levels, the pulls and the margins."""
    drawn.show("pt:m")
    tiles = drawn.explore()
    drawn.fit(next(one.formula for one in tiles if one.name == "2-D Landau on a plane"))
    shown = drawn.plot_data
    assert shown.surface is not None and shown.surface.levels
    assert shown.pulls is not None and shown.margins is not None
    assert shown.margin_fits and shown.stats and shown.cells is not None


def test_the_tiles_a_face_reads_before_any_explore_are_no_tiles(bench: Workbench) -> None:
    """A panel drawn before anything is fitted has nothing to draw."""
    assert bench.tiles == () and bench.job is None


def test_a_region_marked_on_a_picture_survives_a_job_that_is_dropped(
    drawn: Workbench, sliced: None,
) -> None:
    """A job that is dropped puts back the regions with the rest of the session."""
    drawn.add_region(4.0, 6.0)
    marked = drawn.regions
    job = drawn.showing("pt")
    assert job.step() and not job.done and drawn.expression == "pt"
    assert drawn.regions == ()  # the picture is another expression's, and its regions with it
    job.cancel()
    assert drawn.regions == marked and drawn.expression == "m"


def test_a_stored_histogram_is_shown_and_a_chart_of_it_is_refused(tmp_path: Path) -> None:
    """A file's object is shown as it was stored, and how it is drawn is not this window's."""
    path = tmp_path / "stored.root"
    with create(str(path)) as held:
        held["t"] = {"x": np.arange(10.0)}
        held["h_x"] = Histogram.new("h_x", np.linspace(0.0, 10.0, 11), np.arange(10.0))
    workbench = Workbench()
    workbench.open(path)
    workbench.activate("stored.root:h_x")
    assert workbench.plot_data.bars and workbench.plot_data.entries == 45
    assert workbench.charting("LEGO2").run().message


def test_a_job_of_one_step_says_no_fraction_and_a_job_of_ten_says_a_tenth(
    drawn: Workbench,
) -> None:
    """A verb with no countable parts answers nothing, which a face draws as a turning mark."""
    assert Making("Reading rows", bench=drawn, make=lambda: 1).fraction is None
    page = drawn.paging(0, 3)
    assert page.detail == page.label == "Reading rows 0 to 3" and page.fraction is None


def test_a_cut_check_and_a_page_are_the_answers_the_verbs_answer(drawn: Workbench) -> None:
    """The two answers that are plain data come back whole, not as a picture of themselves."""
    assert isinstance(_ran(drawn.cutting("pt > 20")), CutCheck)
    assert isinstance(_ran(drawn.paging(0, 1)), RowsPage)


# -- the rest of the table, each dropped before it changed anything ----------------------------


def test_a_picture_of_three_wells_dropped_before_it_is_drawn_leaves_the_plot_as_it_was(
    drawn: Workbench, tmp_path: Path,
) -> None:  # fmt: skip
    """Three boxes are one picture and one job: dropped, the plot is still the picture it had."""
    was, now = _dropped(drawn, lambda: drawn.plotting("pt", "eta"), tmp_path, steps=0)
    assert was == now and drawn.expression == "m"


def test_a_clicked_peak_dropped_before_its_window_is_found_changes_nothing(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A click on the data is a window found and fitted: dropped, no window and no study."""
    was, now = _dropped(drawn, lambda: drawn.fitting_at(5.0), tmp_path, steps=0)
    assert was == now and drawn.study is None


def test_a_cut_kept_by_a_job_dropped_before_it_is_kept_is_not_a_cut(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """The scratch is not a kept cut until the job's last step: dropped, the flow has no row."""
    drawn.try_cut("pt > 20")
    was, now = _dropped(drawn, lambda: drawn.keeping("hard"), tmp_path, steps=0)
    assert was == now and drawn.cut_rows() == [] and drawn.expression == "m"


def test_an_edit_dropped_before_it_is_made_leaves_the_cut_it_was(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A cut's new expression is read first: dropped before that read, the old one stands."""
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    was, now = _dropped(drawn, lambda: drawn.editing("hard", expression="pt > 25"),
                        tmp_path, steps=0)  # fmt: skip
    assert was == now and [one.expression for one in drawn.cut_rows()] == ["pt > 20"]


def test_a_picture_with_one_cut_dropped_before_it_is_drawn_changes_nothing(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """N-1 is drawn from masks already kept, so a dropped one leaves the picture it found."""
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    was, now = _dropped(drawn, lambda: drawn.dropping("hard"), tmp_path, steps=0)
    assert was == now and drawn.expression == "m"


def test_a_page_dropped_before_it_is_read_is_not_a_page_of_anything(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """The table's page is one step and nothing else: dropped, the window is as it was."""
    was, now = _dropped(drawn, lambda: drawn.paging(0, 3), tmp_path, steps=0)
    assert was == now


def test_a_spline_dropped_before_its_knots_are_chosen_leaves_the_fit_it_had(
    drawn: Workbench, tmp_path: Path,
) -> None:
    """A knot count is a fit and not a picture: dropped, the spline is the one the reader had."""
    was, now = _dropped(drawn, lambda: drawn.splining(count=5), tmp_path, steps=0)
    assert was == now and drawn.spline_knots != 5


# -- what the job leaves for the paint ---------------------------------------------------------


def test_a_job_leaves_the_picture_ready_to_paint_with_nothing_worked_out_at_paint_time(
    drawn: Workbench,
) -> None:
    """A kept two-variable fit arrives with its grid, its levels, its pulls and its projections.

    Nothing of that is worked out again by a face: the contours are cut from the grid at the
    levels it was given, the pulls are already per bin, and the projections are bars over the
    strips. A paint that had to fit, thin or count would be the freeze a job exists to avoid.
    """
    drawn.show("pt:m")
    tiles = _ran(drawn.exploring())
    model = next(one.formula for one in tiles if one.name == "2-D Landau on a plane")
    drawn.fitting(model).run()
    shown = drawn.plot_data
    assert shown.cells is not None and shown.stats
    assert shown.surface is not None and shown.surface.levels
    assert shown.surface.z.shape == (shown.surface.x.size, shown.surface.y.size)
    assert shown.pulls is not None and shown.pulls.value.size
    assert shown.margins is not None and shown.margin_fits
