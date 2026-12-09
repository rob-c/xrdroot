"""Every slow verb of the workbench as a job that can be stepped, watched and cancelled.

A window that calls a verb and waits is a window that has stopped: reading a branch of a
nine-million-entry tree takes eight seconds, a cut five, and while either is happening the face
that asked is a grey rectangle. So every verb that can be slow is a *job*: :meth:`Job.step` does
one bounded piece of the work and answers whether more remains, :attr:`Job.fraction` and
:attr:`Job.detail` are what the face shows while it does, :meth:`Job.cancel` drops it when the
reader's next gesture makes it pointless, and :attr:`Job.result` is what the blocking verb would
have returned.

The blocking verb is then nothing but its own job run to the end
(:meth:`_Stepped.run`), which is the point: a picture drawn by a worker and a picture drawn by a
gesture cannot disagree, because there is one piece of code that draws it. ``show``, ``open``,
``explore``, ``fit``, ``rows`` and the rest keep their signatures and their behaviour - every test
of them passes unchanged - and each has a twin named with the present participle that hands back
the job instead: :meth:`~xrdroot.gui.bench.workbench.Workbench.showing`, ``opening``,
``exploring``, ``fitting``, ``paging``.

**One job at a time touches the workbench.** A job writes into the kept values, the viewer and the
session, and none of those take two writers: a second job started while one is unfinished is
refused in a sentence naming the first, and a window's worker starts the next one only when the
last is done or cancelled. The workbench keeps only a weak handle on an unfinished job, because
a job holds the workbench it writes into: a strong reference back would be a pair that only the
collector can break, and a window dropped with a job in hand would keep its file open until it
came round. So the job belongs to whoever started it, and a job nobody holds any more is one
that can never be stepped again - a cancel, and the workbench puts back what it found.

**Cancelling is clean.** A job that is cancelled puts back what it found - the session, the steps,
the undo history, the picture and the tiles - so the reader is looking at exactly what they were
looking at before the gesture. What a *read* has read stays kept, because a kept column is an
answer and not a change: a later job resumes from where the cancelled one stopped and reads
nothing again.

**Between the steps the workbench already holds the partial answer**, so a face paints without
computing anything of its own: :attr:`~xrdroot.gui.bench.workbench.Workbench.plot_data` is the
picture of the entries read so far, ``tiles`` is every tile with the fitted ones final and the
rest saying :data:`PENDING`, and ``study`` is the comparison's panels one branch at a time.
"""

from __future__ import annotations

import weakref
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Generic, Protocol, TypeVar, cast

from ...errors import ROOTError, UnsupportedFeatureError
from ._reading import Reading
from .plotdata import PlotData

__all__ = [
    "NOTHING",
    "PENDING",
    "STEP",
    "Comparing",
    "Counting",
    "Exploring",
    "Frozen",
    "Job",
    "Making",
    "Paging",
    "Showing",
]

#: The longest a step of any job here is meant to take on the nine-million-entry ATLAS file the
#: design note measures, in CPU seconds. A step that is longer is one the code cannot cut smaller
#: - a single minimisation, or a whole file's key list - and it is named in the build's notes with
#: its measurement and the reason.
STEP = 0.1

#: What a tile says while its own fit has not been made yet. A panel draws a turning mark beside
#: one that answers this, because a tile that said nothing would read as one that found nothing
#: in the bins - and an empty answer and an unasked question are not the same thing.
PENDING = "being fitted"

#: Nothing yet: a job's answer before it is done. A marker of its own and not ``None``, which is
#: what several verbs answer with.
NOTHING = object()

#: What a user's mistake arrives as: the engine's refusals, a formula that does not read, a path
#: that is not there. The same four :data:`xrdroot.gui.bench.workbench._MISTAKES` names, because
#: a job reads and refuses in exactly the places the gesture it replaced read and refused.
_MISTAKES = (ROOTError, OSError, ValueError, KeyError)


def reads_nothing() -> tuple[str, ...]:
    """The expressions of a job that reads nothing: a switch, N-1, a page, a write.

    Those verbs are answered from the masks and the values already kept, so they have no read to
    step through and are one step each. A job that says nothing at all means "the plot's own",
    which is what a picture and a fit read, so "nothing" has to be said out loud.
    """
    return ()


class Job(Protocol):
    """One slow verb, as something that can be stepped, watched and dropped.

    ``step`` does one bounded piece of the work and says whether more remains; ``fraction`` and
    ``detail`` are what a face shows while it does; ``cancel`` drops it; and ``result`` is what
    the blocking verb would have returned, once there is one.

    One job at a time: a job is the only thing that writes into the workbench, so a second one
    started while the first is unfinished is refused in a sentence naming the first. A window's
    worker therefore runs one job, a step per turn of its own loop, and starts the next only when
    the last is done - or cancelled, since a cancelled job has put back what it found. It holds
    the job it is running, and the workbench does not: what the workbench keeps is a weak handle,
    because a job holds the workbench it writes into and a second strong reference back would be a
    pair only the collector could break. A job nobody holds any more is a job nothing can step
    again, and the workbench puts back what it found as a cancel would have put it back.

    A reading (:class:`~xrdroot.gui.bench._reading.Reading`) is a job too, and it is the one that
    does not take that turn: it is what every job's first steps *are*, and what the window's own
    worker drives directly when the reader only clicks another branch.
    """

    @property
    def label(self) -> str:
        """What the reader is told is happening: "Fitting Crystal Ball", "Reading lep_pt"."""

    @property
    def fraction(self) -> float | None:
        """How much of it is done, from nought to one, or ``None`` when that cannot be known."""

    @property
    def detail(self) -> str:
        """The count beside the label: "6 of 10 functions", "12.4 of 72.8 million entries"."""

    @property
    def done(self) -> bool:
        """Whether the whole of it is made, which is when :attr:`result` has an answer."""

    @property
    def cancelled(self) -> bool:
        """Whether somebody dropped it before its last step."""

    @property
    def result(self) -> Any:
        """What the blocking verb would have returned; refused in a sentence before ``done``."""

    def step(self) -> bool:
        """Do one bounded piece of the work, and answer whether more of it remains."""

    def cancel(self) -> None:
        """Stop, and put the workbench back as it was before the job began."""


@dataclass(frozen=True)
class Frozen:
    """What the workbench held when a verb was asked for, for a cancelled job to put back.

    ``snapshot`` is the workbench's own undo record - the session, the scratch, the expression
    and how it is binned - and ``picture`` is everything a job may move besides it: what the plot
    shows, the study over it, the bars last painted, the spline's found count and the tiles. The
    history is kept apart because a job that recorded a gesture must not leave the record of it
    behind when it is dropped.
    """

    snapshot: Any
    undo: tuple[Any, ...]
    redo: tuple[Any, ...]
    picture: tuple[Any, ...]


#: What a job answers with, which is whatever the blocking verb it stands for returns.
_Answer = TypeVar("_Answer")


def _pieces(stepped: _Stepped[Any]) -> Iterator[None]:
    """One job's pieces, as a generator that does not keep the job it is the pieces of.

    A generator's frame holds what it was made with until it is asked for its last piece, so a
generator made of the job itself - ``self._worked()`` - is a pair of references with no way in
from outside: the collector frees it, and never at the moment the job is dropped. Until it does,
the job's own references to the workbench stand, and a workbench dropped with a job still held
this way keeps its file open - a ``ResourceWarning`` in whichever test the collection lands on,
which is exactly what a blocked-dropped window must not leave behind. Made over a
:mod:`weakref` proxy, the frame holds a handle instead of the job, so the last reference to a
job dropped is the last reference the pieces have too, and both go at once.
    """
    return type(stepped)._worked(weakref.proxy(stepped))


class _Stepped(Generic[_Answer]):
    """The stepping every job shares: a generator of bounded pieces, and what a face reads.

    The work of a job is a generator that yields once for each piece it has finished, so that the
    pieces cannot drift apart from the count of them: :meth:`step` is one ``next``, the last
    ``next`` raising ``StopIteration`` is the end, and the generator's own last line leaves the
    answer in :attr:`_result`.

    ``fraction`` and ``detail`` are what a job of this shape has to say about itself while it
    runs, and each kind of job answers them out of its own pieces: the shares of a reading and of
    a read-then-made verb by what has been read, an explore's by the tiles made of the tiles to
    make, a comparison's by the branches compared. A verb with nothing to count answers nothing -
    a face draws a turning mark - which is what :class:`Job` says ``None`` is for.
    """

    def __init__(self, label: str, bench: Any) -> None:
        self._label = str(label)
        #: The workbench this job is the work of, held until the job is over and let go of then.
        #: The workbench keeps only a weak handle on the job (:func:`_pieces` says why), so this
        #: is the one strong reference either way: dropping the job drops what it held of the tree.
        self._bench: Any = bench
        self._moment: Frozen = bench._frozen()
        self._work: Iterator[None] = _pieces(self)
        self._result: Any = NOTHING
        self._steps = 0
        self._done = False
        self._cancelled = False

    # -- what a face reads while the job runs ------------------------------------------------

    @property
    def label(self) -> str:
        """What the reader is told is happening."""
        return self._label

    @property
    def done(self) -> bool:
        """Whether the whole of it is made."""
        return self._done

    @property
    def steps(self) -> int:
        """How many steps it has taken so far, which is what a test counts a bounded step by."""
        return self._steps

    @property
    def moment(self) -> Frozen:
        """What the workbench held when this job began: what a cancel puts back, and what the
        workbench puts back by itself when the job is dropped by everybody that held it."""
        return self._moment

    @property
    def cancelled(self) -> bool:
        """Whether somebody dropped it before its last step."""
        return self._cancelled

    @property
    def result(self) -> _Answer:
        """What the blocking verb would have returned, refused in a sentence before there is one."""
        if not self._done:
            raise UnsupportedFeatureError(
                f"{self.label} has not finished, so it has no answer yet · step it until step() "
                "answers False, and its result is what the verb that runs it would have returned"
            )
        return cast("_Answer", self._result)

    def step(self) -> bool:
        """Do one bounded piece of the work, and answer whether more of it remains."""
        if self._done or self._cancelled:
            return False
        self._steps += 1
        bench = self._bench  # the workbench this step is a step of, and not held once it is over
        bench._entered()
        try:
            next(self._work)
        except StopIteration:
            self._done = True
            self._released()
            self._finished()
            return False
        except BaseException:
            self.cancel()
            raise
        finally:
            bench._left()
        return True

    def run(self) -> _Answer:
        """Step to the end, which is what a blocking verb is: the job, and its answer."""
        while self.step():
            continue
        return self.result

    def cancel(self) -> None:
        """Stop, and put the workbench back as it was: a cancelled job changes nothing."""
        if self._cancelled or self._done:
            return
        self._cancelled = True
        self._stopped()
        self._bench._thawed(self._moment)
        self._released()
        self._finished()

    def _finished(self) -> None:
        """Tell the workbench this job is over, and stop holding it: the job and it refer to one
        another, and neither a dropped window nor a dropped job may wait for a collection."""
        bench, self._bench = self._bench, None
        bench._job_ended(self)

    def _stopped(self) -> None:
        """What this job owes of its own when it is dropped: stopping a read, closing a file."""

    def _released(self) -> None:
        """Let go of what the job no longer needs: a read keeps its viewer and its values alive.

        A job's own work is made of closures over the workbench - ``lambda: self._opened(path)``
        - and of the read of the values it needed, so a job that kept them after its last step
        would hold its workbench's file open for as long as somebody went on holding the job.
        Each kind of job lets go of its own here, and of nothing a face still reads.
        """

    def _worked(self) -> Iterator[None]:
        """The pieces of the work, one ``yield`` each: the last line leaves the answer."""
        raise NotImplementedError


class _Reading(_Stepped[_Answer], Generic[_Answer]):
    """A job whose first steps are the reads it needs: one bounded chunk of the tree each.

    ``expressions`` answers which expressions the work reads, asked when the reading begins and
    not when the job is made, because the work itself is what decides them - a picture's axes are
    the plot's axes only once the picture has become the plot's. ``None`` is the plot's own: the
    expressions its axes name and the branches its live selection reads.
    """

    def __init__(self, label: str, bench: Any,
                 expressions: Callable[[], Sequence[str] | None] | None = None) -> None:
        self._expressions = expressions
        self._reading: Reading | None = None
        super().__init__(label, bench)

    @property
    def fraction(self) -> float | None:
        """The share of the tree read, while it is being read, and nothing after that."""
        if self._done:
            return 1.0
        if self._reading is not None and not self._reading.done:
            return self._reading.fraction
        return None

    @property
    def detail(self) -> str:
        """How far the read has reached, in the reading's own words."""
        if self._reading is not None and not self._reading.done:
            return self._reading.detail
        return ""

    def _painter(self) -> Any:
        """What this job's read fills a chunk at a time, if the job is filling anything."""
        return None

    def _stopped(self) -> None:
        """Stop the read: what it has read stays kept, and a later reading resumes from there."""
        if self._reading is not None:
            self._reading.cancel()

    def _released(self) -> None:
        """Let go of the read, and with it the viewer and the values it answered from."""
        self._reading = None
        self._expressions = None


def _chunks(job: _Reading[Any]) -> Iterator[None]:
    """One step a chunk of the read, and nothing at all when there is nothing to read.

    A read the tree refuses is not a refusal of the job: what cannot be kept is drawn by the
    engine in the work's own step, in its own words, which is the answer the reader has always
    been given.

    A function of the job and not a method of it, because a generator's frame holds what it was
    made with until its last piece: called as ``job._chunks()`` the frame would hold the job
    itself, and the job would go on holding the workbench - and its file - until the collector
    broke the pair (:func:`_pieces` says why that must not be how a dropped window lets go).
    """
    try:
        job._reading = job._bench._chunked(
            job._bench._read_for_the_plot() if job._expressions is None else job._expressions())
    except _MISTAKES:
        return
    job._reading.painter = job._painter()
    while True:
        try:
            more = job._reading.step()
        except _MISTAKES:
            return
        if not more:
            return
        yield


class Making(_Reading[_Answer], Generic[_Answer]):
    """A verb whose work is one call once what it reads is read: a fit, a study, a write.

    ``make`` is the blocking verb's own body, so the two cannot disagree: the verb is this job
    run to its end. Everything a phase of a verb writes - the step of the macro, the entry in the
    undo history, the sentence in Messages - is written once, in ``make``, and never per step and
    never when the job is cancelled.
    """

    def __init__(self, label: str, bench: Any, make: Callable[[], _Answer],
                 expressions: Callable[[], Sequence[str] | None] | None = None,
                 detail: str = "") -> None:  # fmt: skip
        #: The verb's own body, in a one-place list because a finished job lets go of it: it is
        #: usually a closure over the workbench - ``lambda: self._fitted(model)`` - and a job
        #: that kept one would keep its workbench's file open for as long as it was held.
        self._make: list[Callable[[], _Answer]] = [make]
        self._detail = str(detail)
        super().__init__(label, bench, expressions)

    @property
    def detail(self) -> str:
        """The count beside the label, which is the read's while there is a read to count."""
        said = super().detail
        return said or self._detail

    def _worked(self) -> Iterator[None]:
        yield from _chunks(self)
        self._result = self._make[0]()

    def _released(self) -> None:
        """Let go of the verb's own body, and of the read it was made after."""
        super()._released()
        self._make.clear()


class Counting(_Reading[Any]):
    """A cut being tried: its branches read a chunk at a time, its answer counted a slice.

    Two phases over one tree, and both bounded: the read is what the cut's own branches cost,
    and the count is one expression worked out over a slice of what was read. A count used to
    be the engine's own pass over the whole column, which on a file of seventy-two million
    entries is half a minute of a window showing a turning mark; a slice a step is a mask one
    byte an entry, the count so far as the detail a face paints, and a mask that is kept, so
    that *Keep* after it reads nothing at all.
    """

    def __init__(self, bench: Any, text: str) -> None:
        #: The cut's own text, in a one-place list for the reason ``Making`` gives: a finished job
        #: lets go of what it held of its workbench.
        self._text: list[str] = [str(text)]
        #: The selection being counted, while the read before it is over and no longer.
        self._slices: Any = None
        super().__init__(f"Trying {text!s}", bench,
                         expressions=lambda: bench._branches_of(str(text)))  # fmt: skip

    @property
    def fraction(self) -> float | None:
        """The read's share while it reads, and the count's once there is a count to report."""
        if self._done:
            return 1.0
        if self._slices is not None:
            return float(self._slices.fraction)
        return super().fraction

    @property
    def detail(self) -> str:
        """How far the read has reached, and then how far the count has."""
        said = super().detail
        return said or ("" if self._slices is None else str(self._slices.detail))

    def _worked(self) -> Iterator[None]:
        yield from _chunks(self)
        try:
            slices = self._bench._slicing(self._text[0])
            if slices is not None:
                self._slices = slices
                while slices.step():
                    yield
        except _MISTAKES:
            self._result = self._bench._cut_counted(self._text[0], None)
            return
        self._result = self._bench._cut_counted(self._text[0], self._slices)

    def _released(self) -> None:
        """Let go of the read, of the selection counted after it, and of the cut's own text."""
        super()._released()
        self._slices = None
        self._text.clear()


class Showing(_Reading[PlotData]):
    """One picture: the values it is drawn from read a chunk at a time, and then the picture.

    Two pictures are made by this one job - a newly drawn expression and the same expression
    drawn another way - because both are "the plot's state checked, the values read, the picture
    painted", and a face that has to start one and then the other would have two ways of drawing
    a plot to keep in agreement. Between the steps the plot is the picture of the entries read so
    far (:attr:`~xrdroot.gui.bench.workbench.Workbench.plot_data`), which is what the statistics
    box says in its own words - ``Entries 1,200,000 of 9,796,409``.
    """

    def __init__(self, bench: Any, expression: str = "", bins: Any = None, low: Any = None,
                 high: Any = None, record: bool = False, chart: str = "", refusal: str = "",
                 announce: bool = True) -> None:  # fmt: skip
        self._expression = str(expression)
        self._bins, self._low, self._high = bins, low, high
        self._record, self._chart = bool(record), str(chart)
        self._refusal, self._announce = str(refusal), bool(announce)
        self._sweep: Any = None
        super().__init__(f"Drawing {self._expression or 'a picture'}", bench,
                         expressions=bench._read_for_the_picture)

    @property
    def fraction(self) -> float | None:
        """The share read, or the share streamed when the column exceeds the cache budget."""
        if self._sweep is not None and not self._done:
            return float(self._sweep.fraction)
        return super().fraction

    @property
    def detail(self) -> str:
        """How far the read or bounded-RAM stream has reached."""
        if self._sweep is not None and not self._done:
            return str(self._sweep.detail)
        return super().detail

    @property
    def label(self) -> str:
        """What is happening: the read of the picture's values, and then the picture."""
        if self._sweep is not None and not self._done:
            return self._label
        reading = self._reading
        if reading is not None and not reading.done:
            return reading.label
        return self._label

    def _worked(self) -> Iterator[None]:
        answered = self._answered()
        if answered is not None:
            self._result = answered
            return
        yield from _chunks(self)
        if self._bench._needs_stream():
            yield from self._stream()
        # The outline behind the picture is a pass over the column, so it is painted after the
        # read that filled the bars and a slice of it a step: a picture of a column under a cut
        # used to end with four seconds of one step, filling the shape the cut took away.
        yield from self._bench._outline_steps()
        self._result = self._made()

    def _stream(self) -> Iterator[None]:
        """Stream an oversized column in bounded slices from where the read stopped."""
        start = 0 if self._reading is None else self._reading.entries_read
        try:
            sweep = self._bench._streaming_wanted(start=start)
            self._sweep = sweep
            while sweep.step():
                yield
        except _MISTAKES:
            assert self._bench._painting is not None
            self._bench._painting.abandoned = True
        finally:
            self._sweep = None

    def _painter(self) -> Any:
        """The picture this read is filling, kept on the workbench while the job runs.

        A face paints :attr:`~xrdroot.gui.bench.workbench.Workbench.plot_data` between two steps,
        and that is the picture the read has filled so far - so the painting belongs to the
        workbench for as long as the job does, and is let go of when the job is over or dropped.
        """
        self._bench._painting = self._bench._painting_for()
        return self._bench._painting

    def _released(self) -> None:
        """Let go of the read, and of the picture and outline it was filling."""
        self._sweep = None
        self._bench._painting, self._bench._outline = None, None
        super()._released()

    def _answered(self) -> PlotData | None:
        """What the picture answers before it reads an entry: a refusal, or a chart already up."""
        answered: PlotData | None
        if self._refusal:
            answered = self._bench._empty(self._refusal)
        elif self._chart:
            answered = self._bench._chart_aimed(self._chart)
        else:
            answered = self._bench._aimed(self._expression, self._bins, self._low, self._high)
        return answered

    def _made(self) -> PlotData:
        """The step that paints the picture, records it and answers it."""
        before = self._moment.snapshot
        made: PlotData
        if self._chart:
            made = self._bench._chart_drawn(self._chart, before)
        else:
            made = self._bench._picture_made(self._record, before, self._announce)
        return made


#: How many of a page's columns are read in one step. A page shows all eighty-one columns of the
#: table for its hundred rows, and a read of them is one basket opened and decoded per column
#: whatever the page holds - four tenths of a second for the whole page on the file the design
#: note measures, where a step of a job is meant to be under a tenth. Eight columns a step is
#: eleven steps of the same page, and the page after the seventh is the page so far.
PAGE_COLUMNS = 8


class Paging(_Stepped[Any]):
    """A page of the table: the selection walked a slice a step, and then the rows read.

    A page is bounded by the window's own height and not by the tree, so the rows are a handful
    of steps - the columns a few at a time, because a basket an entry is in is opened once per
    branch however few of its entries a page shows. What is not bounded by the page is where
    those rows *are*: under a selection that answers per element - a cut over a collection - no
    mask of the entries says which page to read, and the entries it keeps at all are found by
    walking the selection. A walk of seventy-two million entries is a slice a step here, so the
    footer's bar moves while it runs and the page arrives when it is found, and the walk's answer
    is kept for the next page.
    """

    def __init__(self, bench: Any, start: int = 0, count: int = 100) -> None:
        self._start, self._count = max(0, int(start)), max(0, int(count))
        #: The walk the page is read from, while it is being walked and not after.
        self._walk: Any = None
        #: How many of the page's columns have been read, and how many there will be to read.
        self._read = (0, 0)
        super().__init__(f"Reading rows {self._start} to {self._start + self._count}", bench)

    @property
    def fraction(self) -> float | None:
        """The walk's share while it walks, and then the page's own rows as they arrive."""
        if self._done:
            return 1.0
        walk = self._walk
        if walk is not None and not walk.done:
            return float(walk.fraction)
        read, columns = self._read
        return read / columns if columns else None

    @property
    def detail(self) -> str:
        """``12.4 of 72.8 million entries``: how far the walk that finds the page has reached.

        A page with no walk to count says the rows it is reading instead, and how many of its
        columns have come in - what it said when it read them all in one step, and in the same
        words a reader can act on.
        """
        walk = self._walk
        if walk is not None and not walk.done:
            return str(walk.detail)
        read, columns = self._read
        return self._label if not columns else f"{read} of {columns} columns"

    def _worked(self) -> Iterator[None]:
        self._walk = self._bench._walking(self._start + self._count)
        while self._walk is not None and self._walk.step():
            yield
        read = self._bench._rows_page(self._start, self._count, self._walk)
        while True:
            try:
                self._read = next(read)
            except StopIteration as ended:
                self._result = ended.value
                return
            yield

    def _released(self) -> None:
        """Let go of the walk: what it found is kept by the workbench, and it is not."""
        self._walk = None
        self._read = (0, 0)


class Exploring(_Stepped[tuple[Any, ...]]):
    """Every function of the explorer's table fitted to what is shown, one fit a step.

    Nothing is recorded and nothing is notified: the tiles are a look at the data and not a
    gesture, which is what makes a panel that is *already* fitted the thing a reader meets. What
    a face draws between the steps is :attr:`partial` - each tile made final, and one saying
    :data:`PENDING` for each function not yet tried - through
    :attr:`~xrdroot.gui.bench.workbench.Workbench.tiles`.
    """

    def __init__(self, bench: Any, plan: Callable[[], tuple[tuple[str, Callable[[], Any]], ...]],
                 label: str = "Fitting every function") -> None:  # fmt: skip
        #: The plan of tiles, in a one-place list because a finished explore lets go of it: it is a
        #: closure over the workbench, which would otherwise be held by it for as long as this job
        #: is held, and with it the file behind every tile.
        self._plan: list[Callable[[], tuple[tuple[str, Callable[[], Any]], ...]]] = [plan]
        self._tiles: list[Any] = []
        self._todo: list[tuple[str, Callable[[], Any]]] = []
        #: The picture being painted before the tiles can be fitted, while it is being painted.
        self._painted: Any = None
        super().__init__(label, bench)

    @property
    def partial(self) -> tuple[Any, ...]:
        """The tiles as they stand: the fitted ones, then one pending for each still to come."""
        return (*self._tiles, *(self._bench._pending_tile(name) for name, _ in self._todo))

    @property
    def fraction(self) -> float | None:
        """The share of the picture painted, and then the share of the tiles made.

        A picture the tiles are fitted to may have to be painted first - a cut over a collection
        is no mask of the entries and no read fills it - and while it is painted the share is the
        picture's: a face that showed a turning mark through four seconds of filling would be
        showing nothing while the bars it is waiting for arrive.
        """
        if self._done:
            return 1.0
        painted = self._painted
        if painted is not None:
            return float(painted.fraction)
        counted = len(self._tiles) + len(self._todo)
        if not counted:
            return None
        return len(self._tiles) / counted

    @property
    def detail(self) -> str:
        """``6 of 10 functions``, or how far the picture they are fitted to has been painted."""
        painted = self._painted
        if painted is not None:
            return str(painted.detail)
        counted = len(self._tiles) + len(self._todo)
        return "" if not counted else f"{len(self._tiles)} of {counted} functions"

    def _worked(self) -> Iterator[None]:
        for sweep in self._bench._painting_steps():
            self._painted = sweep
            yield
        self._painted = None
        self._todo = list(self._plan[0]())
        yield  # the bins every tile is fitted to, drawn once for all of them
        while self._todo:
            _, make = self._todo.pop(0)
            self._tiles.append(make())
            yield
        self._result = self._bench._tiles_kept(tuple(self._tiles))

    def _released(self) -> None:
        """Let go of the plan and of the tiles it had not fitted yet: the made tiles stay, since
        they are what the panel draws - and of the picture it painted, which is now the pad's."""
        self._bench._painting, self._bench._outline = None, None
        self._painted = None
        self._plan.clear()
        self._todo.clear()


class Comparing(_Stepped[Any]):
    """*Compare*: every numeric branch before and after the selection, one branch a step.

    A branch's comparison is two draws of that branch, and eighty-one of them in one call is a
    panel that arrives after the window has stopped. One at a time, the panel fills in: what a
    face draws between the steps is :attr:`~xrdroot.gui.bench.workbench.Workbench.study`, whose
    panels are the branches compared so far, most changed first, exactly as the finished one is
    ordered.
    """

    def __init__(self, bench: Any, names: Sequence[str], refusal: str = "",
                 log_y: bool = False) -> None:  # fmt: skip
        self._names = [str(one) for one in names]
        self._refusal, self._log_y = str(refusal), bool(log_y)
        self._found: dict[str, Any] = {}
        super().__init__(f"Comparing {len(self._names)} branches", bench)

    @property
    def fraction(self) -> float | None:
        """The share of the branches compared."""
        if not self._names:
            return 1.0 if self._done else None
        return len(self._found) / len(self._names)

    @property
    def detail(self) -> str:
        """``6 of 81 branches``: how many are compared of how many there are."""
        return "" if not self._names else f"{len(self._found)} of {len(self._names)} branches"

    def _worked(self) -> Iterator[None]:
        bench = self._bench
        if self._refusal:
            self._result = bench._study_refused(self._refusal)
            return
        viewer = bench.viewer
        for name in self._names:
            try:
                found = viewer.compare([name])
            except _MISTAKES as why:
                self._result = bench._study_refused(str(why))
                return
            self._found.update(found)
            bench._study_shown(bench._compared(self._found))
            yield
        self._result = bench._study_shown(bench._compared(self._found))
        bench._notify("study")
