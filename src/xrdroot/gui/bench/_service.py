"""The loop that owns one workbench and steps its jobs, with no window anywhere near it.

:mod:`~xrdroot.gui.bench._jobs` made every slow verb of the workbench a job that can be stepped
and cancelled. A thread stepping those jobs was measured on a tree of seventy-two million
entries and the window's event loop still stalled for eight tenths of a second to nearly two:
a step is three hundred milliseconds to a second of Python holding the interpreter, and a
thread that holds the interpreter holds the window with it. A process does not. So this module
is the whole of the workbench's side of that process: one :class:`Loop`, holding one
:class:`~xrdroot.gui.bench.workbench.Workbench`, stepping one job at a time, and answering the
messages a face sends it.

**Every gesture is a message.** A request is ``(ticket, lane, verb, args, kwargs)`` of plain
picklable data, and an event is ``(ticket, kind, payload)`` with ``kind`` one of ``progress``
(the share, the count, and the partial answer the workbench already holds between two steps),
``done`` (the answer, a snapshot and the longest step it took), ``refused`` (a full sentence),
``cancelled``, and the one unsolicited ``ready`` when the loop has started and reopened the
session its predecessor wrote.

**One job in flight, latest wins per lane, the picture first.** The jobs layer allows one
unfinished job per workbench, so this loop holds one and keeps at most one waiting request per
lane (:data:`LANES`, highest priority first). A new request in a lane replaces the request
waiting there and cancels a job of that lane in flight, because the reader's newer gesture is
the one they are looking at; a request in a higher lane than the job in flight cancels that job
and puts its request back to wait, where it resumes from the values its read already kept; a
request in a lower lane waits its turn, and ``save`` is never cancelled by anything but its own
cancel, because a file half written is worse than a picture half drawn. A verb that reads
nothing is answered between two steps of whatever is in flight, in arrival order - unless the
workbench refuses it while a job is unfinished, and then it waits for that job to end.

**The registry is one table.** :data:`VERBS` says, for every verb a face may ask for, what
answers it and which lane it waits in; a verb that is not in it is refused in a sentence. There
is no second list to drift, which is how ``notes.md`` and this code cannot disagree.
"""

from __future__ import annotations

import pathlib
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

from ...errors import ROOTError, UnsupportedFeatureError
from ...viewsession import PlotStep
from ._snapshot import Snapshot, Toggles, carried
from .workbench import Workbench

__all__ = [
    "CANCELLED",
    "DONE",
    "LANES",
    "PROGRESS",
    "READY",
    "REFUSED",
    "VERBS",
    "Cancel",
    "Done",
    "Event",
    "Loop",
    "Progress",
    "Request",
    "Verb",
    "lane_of",
]

#: An event's kinds. ``progress`` is what a face paints while it waits, ``done`` is the gesture's
#: answer with a snapshot of everything else, ``refused`` is a full sentence saying why a gesture
#: did nothing, ``cancelled`` is a ticket dropped by a newer gesture or by its own cancel, and
#: ``ready`` is the one event nobody asked for: the loop has started and reopened the session.
PROGRESS = "progress"
DONE = "done"
REFUSED = "refused"
CANCELLED = "cancelled"
READY = "ready"

#: The lanes a request waits in, in the order the loop serves them. ``files`` is first because a
#: reader opening a file has asked for a whole new sample and every picture of the old one is
#: about to be thrown away; ``picture`` comes before the cuts and the tiles because that is what
#: the reader is looking at; ``save`` comes last because it is a file write that is never
#: interrupted, and a lane that has to wait for it is waiting for the disk.
LANES = ("files", "picture", "cuts", "tiles", "rows", "sparklines", "save")

#: What a cancelled ticket is answered with: a newer request in its lane took its place, or a
#: face named its ticket, or its lane, in a cancel. A sentence, because Messages may show it.
REPLACED = "a newer request in this lane replaced this one, so it was dropped before it ran"
DROPPED = "this request was cancelled"
CLOSED = "the workbench was closed before this request ran"

#: How many partial pictures a running job may hand a face: one when it starts and one at each
#: tenth of the work after that. A picture is made from every entry read so far, so handing one
#: with each of three hundred and sixty steps of a read of seventy-two million entries is a full
#: pass over the tree per step - the read takes two seconds and the pictures take half an hour.
#: Ten of them is what a reader can see arrive, and the tenths are the numbers a footer shows.
PAINT = 10

#: What a user's mistake arrives as, the same four names
#: :data:`~xrdroot.gui.bench.workbench._MISTAKES` gives: a formula that does not read, a path
#: that is not there, a key a stale session names - and every ``UnsupportedFeatureError``, which
#: is the workbench's way of saying a gesture cannot be done at all.
_MISTAKES = (ROOTError, OSError, ValueError, KeyError)


@dataclass(frozen=True)
class Verb:
    """One thing a face may ask the workbench for: what answers it, and where it waits.

    ``path`` is dotted into the face's own switches first and the workbench second, so that
    ``toggling`` is answered by :class:`~xrdroot.gui.bench._snapshot.Toggles` and ``undo`` by
    :meth:`~xrdroot.gui.bench.workbench.Workbench.undo` without a branch anywhere. ``lane`` of
    ``None`` is a verb answered between two steps of whatever is in flight; a lane is a verb
    that reads the tree or draws a picture, and it waits in that lane's turn. ``stepped`` is a
    verb whose answer is a job the loop steps; the rest are one call.
    """

    path: str
    lane: str | None = None
    stepped: bool = False


#: Every verb a face may ask for, and what answers it. One registry, so that this table and the
#: one in ``notes.md`` cannot disagree, and so that a verb nobody wrote is refused by name.
VERBS: dict[str, Verb] = {
    # -- the workbench's own job twins, stepped a step at a time -----------------------------
    "opening": Verb("opening", "files", stepped=True),
    "opening_session": Verb("opening_session", "files", stepped=True),
    "showing": Verb("showing", "picture", stepped=True),
    "plotting": Verb("plotting", "picture", stepped=True),
    "charting": Verb("charting", "picture", stepped=True),
    "splining": Verb("splining", "picture", stepped=True),
    "cutting": Verb("cutting", "cuts", stepped=True),
    "keeping": Verb("keeping", "cuts", stepped=True),
    "switching": Verb("switching", "cuts", stepped=True),
    "editing": Verb("editing", "cuts", stepped=True),
    "dropping": Verb("dropping", "cuts", stepped=True),
    "exploring": Verb("exploring", "tiles", stepped=True),
    "fitting": Verb("fitting", "tiles", stepped=True),
    "fitting_at": Verb("fitting_at", "tiles", stepped=True),
    "studying": Verb("studying", "tiles", stepped=True),
    "comparing": Verb("comparing", "tiles", stepped=True),
    "paging": Verb("paging", "rows", stepped=True),
    "saving": Verb("saving", "save", stepped=True),
    # -- reads and draws that hand back no job: one step each, in their lane ------------------
    "open_demo": Verb("open_demo", "files"),
    "preview": Verb("preview", "picture"),
    "try_cut": Verb("try_cut", "cuts"),
    "check": Verb("check", "cuts"),
    "cut_rows": Verb("cut_rows", "cuts"),
    "n_minus_one": Verb("n_minus_one", "cuts"),
    "keep_regions": Verb("keep_regions", "cuts"),
    "region_entries": Verb("region_entries", "cuts"),
    "sparkline": Verb("sparkline", "sparklines"),
    # -- answered between two steps, in arrival order -----------------------------------------
    "activate": Verb("activate"),
    "choose_tree": Verb("choose_tree"),
    "close": Verb("close_file"),
    "close_all": Verb("close_files"),
    "undo": Verb("undo"),
    "redo": Verb("redo"),
    "select": Verb("select"),
    "select_box": Verb("select_box"),
    "clear_selection": Verb("clear_selection"),
    "zoom": Verb("zoom"),
    "add_region": Verb("add_region"),
    "move_region": Verb("move_region"),
    "rename_region": Verb("rename_region"),
    "remove_region": Verb("remove_region"),
    "clear_regions": Verb("clear_regions"),
    "add_shape": Verb("add_shape"),
    "add_band": Verb("add_band"),
    "move_shape": Verb("move_shape"),
    "mark_peak": Verb("mark_peak"),
    "remove_cut": Verb("remove_cut"),
    "move_cut": Verb("move_cut"),
    "remove_step": Verb("remove_step"),
    "set_log_y": Verb("set_log_y"),
    "set_overlay_scale": Verb("set_overlay_scale"),
    "set_spline_knots": Verb("set_spline_knots"),
    "set_spline_kind": Verb("set_spline_kind"),
    "macro": Verb("macro"),
    "steps": Verb("steps"),
    "say": Verb("say"),
    "completions": Verb("completions"),
    "children": Verb("explorer.children"),
    "find": Verb("explorer.find"),
    "toggling": Verb("toggling"),
}


def lane_of(verb: str) -> str | None:
    """Which lane a verb waits in, ``None`` for one answered between two steps.

    Refused in a sentence naming the verbs that do exist, because a face asking for one that
    does not is a mistake a reader can act on - and because a registry that quietly answered
    nothing would be a button that does nothing, which is worse than one that says why.
    """
    try:
        return VERBS[verb].lane
    except KeyError:
        quick = sorted(one for one, held in VERBS.items() if held.lane is None)
        raise UnsupportedFeatureError(
            f"{verb!r} is not a verb this workbench answers · a face asks for a job's own twin or "
            f"for one of the {len(quick)} verbs answered between steps, {', '.join(quick[:4])} "
            f"and the rest, and {verb!r} is neither"
        ) from None


@dataclass(frozen=True)
class Request:
    """One gesture on its way to the loop: plain data, so that it can cross a pipe as it is.

    ``lane`` is what the face believes it is asking in. It may be empty - the verb's own lane is
    then used - and a lane that is not the verb's own is refused rather than obeyed, so that the
    registry stays the one place a lane is decided.
    """

    ticket: int
    lane: str
    verb: str
    args: tuple[Any, ...] = ()
    kwargs: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Cancel:
    """A cancel on its way to the loop: one ticket's, or every request waiting in one lane."""

    what: int | str


@dataclass(frozen=True)
class Event:
    """One thing that happened, as a face hears it: which ticket it is about, and what."""

    ticket: int
    kind: str
    payload: Any = None


@dataclass(frozen=True)
class Progress:
    """What a face paints between two steps of a job.

    ``plot_data``, ``tiles`` and ``study`` are the workbench's own partial answers - the picture
    of the entries read so far, the tiles fitted so far with the rest saying
    :data:`~xrdroot.gui.bench._jobs.PENDING`, and the comparison's panels one branch at a time -
    so that a face painting while a job runs computes nothing of its own and cannot disagree
    with the finished gesture.
    """

    fraction: float | None = None
    detail: str = ""
    plot_data: Any = None
    tiles: tuple[Any, ...] = ()
    study: Any = None


@dataclass(frozen=True)
class Done:
    """A gesture's answer: what the blocking verb would have returned, and everything else.

    ``longest`` is the longest single step the job took, in seconds, timed by the loop itself.
    It is here because a step is what a window would have stalled for had it run in the window's
    own process: a build that measures this build reads it rather than timing the pipe.
    """

    result: Any
    snapshot: Snapshot
    longest: float = 0.0


class Work(Protocol):
    """What the loop holds while a request is being worked on: a job, or one call.

    :class:`~xrdroot.gui.bench._jobs.Job` is one of these already, which is why the loop can
    step a gesture and a test can step the same gesture by hand and get the same answer.
    """

    @property
    def fraction(self) -> float | None:
        """How much of it is done, from nought to one, or ``None`` when that cannot be known."""

    @property
    def detail(self) -> str:
        """The count beside the label: ``6 of 10 functions``, ``12.4 of 72.8 million entries``."""

    @property
    def result(self) -> Any:
        """What the blocking verb would have returned, once there is an answer."""

    def step(self) -> bool:
        """Do one bounded piece of the work, and answer whether more of it remains."""

    def cancel(self) -> None:
        """Stop, and put the workbench back as it was before the job began."""


@dataclass
class _Call:
    """A request that is one call and no steps: a sparkline, a count, a page of the table.

    Its steps are one, so that the loop steps everything the same way and a lane's rules do not
    have two shapes. There is nothing to cancel: the call has either not begun, or returned.
    """

    make: Callable[[], Any]
    answer: Any = None

    #: Nothing to count, so nothing to say: a face draws a turning mark, and a call is over
    #: before any of this is read, so these are fields rather than properties.
    fraction: float | None = None
    detail: str = ""

    @property
    def result(self) -> Any:
        """What the call answered."""
        return self.answer

    def step(self) -> bool:
        """Make the call: one step, and the work is over."""
        self.answer = self.make()
        return False

    def cancel(self) -> None:
        """Nothing to stop: a call is over before a cancel could arrive."""


@dataclass
class _Flight:
    """One request the loop is working on: what it is, what steps it, and how long it took.

    ``lane`` is the lane the registry gave the verb and not the one the face named, which may be
    empty: every rule about priority and replacement is about the lane a request *waits* in.
    ``painted`` is the last tenth of the work whose picture was sent, nought to
    :data:`PAINT`; it starts at ``-1`` so that the first step's picture always goes.
    """

    request: Request
    lane: str
    work: Work
    longest: float = 0.0
    painted: int = -1


class Loop:
    """One workbench, one job in flight, and every message a face has sent it.

    The loop does no work of its own: :meth:`turn` deals with the messages that have arrived,
    starts the highest-priority request waiting if nothing is in flight, and takes one step of
    that job. A face in another process drives it over a pipe with :meth:`serve`; a test drives
    it by hand with :meth:`turn`, which is why the same code is covered both ways.
    """

    def __init__(self, bench: Workbench | None = None, *, session: pathlib.Path | None = None,
                 toggles: Toggles | None = None) -> None:  # fmt: skip
        #: The one workbench this loop owns: one job at a time writes into it, and this loop is
        #: the only thing that steps one.
        self.bench = Workbench() if bench is None else bench
        #: The face's own switches, copied into every snapshot.
        self.toggles = Toggles() if toggles is None else toggles
        #: Where the session is written after every gesture that changed it, so that a child
        #: that dies can be replaced by one that reopens what the reader had. ``None`` keeps
        #: nothing, which is what a test of the loop alone wants.
        self._session = session
        self._written = ""
        self._inbox: list[Request | Cancel] = []
        self._deferred: Request | None = None
        self._waiting: dict[str, Request] = {}
        self._flight: _Flight | None = None
        self._events: list[Event] = []
        self._snapshot = Snapshot.of(self.bench, self.toggles)
        self._ticket = 0
        self._closed = False

    # -- what a face asks ---------------------------------------------------------------

    def post(self, lane: str, verb: str, *args: Any, **kwargs: Any) -> int:
        """Take one gesture and answer its ticket; nothing about it is worked on yet.

        The ticket is the loop's own count, so a cancel can name one and a face never has to
        keep a second number beside it. The request waits in the inbox until the next
        :meth:`turn`, which is what keeps "answered between two steps" true of everything.
        """
        self._ticket += 1
        self._inbox.append(Request(self._ticket, str(lane), str(verb), tuple(args), dict(kwargs)))
        return self._ticket

    def cancelling(self, what: int | str) -> None:
        """Take one cancel: a ticket's, or every request waiting in one lane."""
        self._inbox.append(Cancel(what))

    def receive(self, message: Any) -> None:
        """Take one message off a pipe, refused in a sentence when it is not one of the two.

        A face in another process can only send :class:`Request` and :class:`Cancel`; anything
        else is a second version of the protocol talking to a first, which has to say so rather
        than be stepped as though it were a gesture.
        """
        if isinstance(message, (Request, Cancel)):
            self._inbox.append(message)
            return
        raise UnsupportedFeatureError(
            f"a workbench's loop takes a request or a cancel and was handed "
            f"{type(message).__name__} · the two faces of one protocol must agree on what "
            "crosses the pipe, so this one refuses rather than guesses"
        )

    # -- what a face hears --------------------------------------------------------------

    def take(self) -> list[Event]:
        """Everything that has happened since the last call, in the order it happened."""
        events, self._events = self._events, []
        return events

    @property
    def snapshot(self) -> Snapshot:
        """The workbench as the last gesture that finished left it."""
        return self._snapshot

    @property
    def idle(self) -> bool:
        """Whether there is nothing to do: no message, no job, nothing waiting or held back."""
        return (self._flight is None and not self._waiting and not self._inbox
                and self._deferred is None)  # fmt: skip

    # -- one turn ------------------------------------------------------------------------

    def turn(self) -> bool:
        """One turn: every waiting message, then one step of the job in flight.

        Answering ``True`` means the loop moved - it dealt with a message or took a step - so a
        caller that waits to be woken can tell a turn that did nothing from one that did, and
        a test stepping the loop by hand can stop when it stops moving.
        """
        dealt = self._deal()
        if self._flight is None:
            dealt = self._begin() or dealt
        if self._flight is not None:
            self._advance(self._flight)
            dealt = True
        return dealt

    def _deal(self) -> bool:
        """Apply every message waiting, in arrival order, holding back one that has to wait.

        A quick verb the workbench refuses while a job is unfinished is held back until that job
        is over, and the requests behind it were sent later and must not overtake it - the next
        turn reads them again once it has been answered. A *cancel* is dealt with wherever it is,
        even behind a held-back request, because a face that cancels the only thing it is waiting
        on must not go on waiting for it.
        """
        dealt = False
        while self._inbox:
            message = self._inbox[0]
            if isinstance(message, Cancel):
                self._inbox.pop(0)
                self._apply(message)
                dealt = True
                continue
            if self._deferred is not None:
                if not self._cancel_behind():
                    break
                dealt = True
                continue
            self._inbox.pop(0)
            if not self._apply(message):
                self._deferred = message
                dealt = True
                continue
            dealt = True
        if self._deferred is not None and self._flight is None:
            # Answered now: with no job in hand the workbench cannot refuse it as unfinished,
            # which is the one way a quick verb is ever held back.
            held, self._deferred = self._deferred, None
            self._apply(held)
            dealt = True
        return dealt

    def _cancel_behind(self) -> bool:
        """Apply the next cancel behind a held-back request, answering whether there was one.

        A request held back because the workbench is busy must not hold the cancel that drops it,
        or a face that cancels the only thing it is waiting on waits for an answer it cancelled.
        """
        later = next((at for at, one in enumerate(self._inbox) if isinstance(one, Cancel)), None)
        if later is None:
            return False
        self._apply(self._inbox.pop(later))
        return True

    def _apply(self, message: Request | Cancel) -> bool:
        """Apply one message, answering whether the loop may go on dealing with the next."""
        if isinstance(message, Cancel):
            self._cancelled(message.what)
            return True
        try:
            lane = lane_of(message.verb)
        except UnsupportedFeatureError as why:
            self._emit(message.ticket, REFUSED, str(why))
            return True
        if lane is None:
            return self._quick(message)
        if message.lane and message.lane != lane:
            self._emit(message.ticket, REFUSED, _mislaid(message.verb, lane))
            return True
        self._noted(message)
        self._queue(lane, message)
        return True

    def _quick(self, request: Request) -> bool:
        """Answer a verb that reads nothing, or say it has to wait for the job in flight."""
        answer: Any
        try:
            answer = self._verb(request)(*request.args, **request.kwargs)
        except _MISTAKES as why:
            if self._flight is not None:
                # The workbench has a job in hand and this verb wanted one of its own - it is
                # answered when that one is over, in the order it arrived.
                return False
            self._emit(request.ticket, REFUSED, str(why))
            return True
        # A quick verb changes the session as readily as a job does - an undo drops a step, a
        # region or a shape is saved with the steps - so the file a replacement child reopens
        # is written here too, and `_persist` writes nothing when nothing changed.
        self._persist()
        self._emit(request.ticket, DONE, Done(carried(answer), self._refresh()))
        return True

    def _verb(self, request: Request) -> Callable[..., Any]:
        """The callable one request names, looked for on the face's switches and then the bench."""
        return _found((self.toggles, self.bench), VERBS[request.verb].path)

    def _noted(self, request: Request) -> None:
        """Keep what a request says about the face itself: the explorer's chosen stand.

        The stand is the face's own choice - which table of functions the panel offers - so
        nothing but a request can say it, and a snapshot has to carry it for a window that was
        not the one that chose it.
        """
        if request.verb != "exploring":
            return
        said = request.args[0] if request.args else request.kwargs.get("stand", "")
        self.toggles.stand = str(said)

    def _queue(self, lane: str, request: Request) -> None:
        """Put one request in its lane: latest wins, and a higher lane pre-empts the job.

        A request in the lane of the job in flight cancels that job, because the reader's newer
        gesture is the one they are looking at and the older one is about to be thrown away. A
        request in a higher lane cancels the job in flight too, but its own request goes back to
        wait in its lane rather than being answered: a read's kept values stay kept, so it
        resumes where it stopped and reads nothing twice. ``save`` is the exception: a write is
        never interrupted by a picture, so nothing pre-empts it.
        """
        older = self._waiting.pop(lane, None)
        if older is not None:
            self._emit(older.ticket, CANCELLED, REPLACED)
        flight = self._flight
        if flight is not None and flight.lane == lane:
            self._stop(flight)
            self._emit(flight.request.ticket, CANCELLED, REPLACED)
            self._flight = None
            flight = None
        self._waiting[lane] = request
        if flight is not None and _outranks(lane, flight.lane):
            self._stop(flight)
            # Nothing of that lane is waiting: a request in it would have cancelled this job.
            self._waiting[flight.lane] = flight.request
            self._flight = None

    def _begin(self) -> bool:
        """Start the highest-priority request waiting, and answer whether one was started."""
        lane = next((one for one in LANES if one in self._waiting), None)
        if lane is None:
            return False
        request = self._waiting.pop(lane)
        try:
            work = self._work(request)
        except _MISTAKES as why:
            self._emit(request.ticket, REFUSED, str(why))
            return True
        self._flight = _Flight(request, lane, work)
        return True

    def _work(self, request: Request) -> Work:
        """Start one request: the job its twin hands back, or the one call that answers it.

        A job's first step is its first read, so the twin is called here and stepped in
        :meth:`_advance`; a verb that is one call is wrapped in a :class:`_Call` so that the
        loop's rules about lanes and steps hold for both without a second shape.
        """
        answer = self._verb(request)
        if not VERBS[request.verb].stepped:
            return _Call(lambda: answer(*request.args, **request.kwargs))
        return cast("Work", answer(*request.args, **request.kwargs))

    def _advance(self, flight: _Flight) -> None:
        """Take one step of one job, and hand the face the progress or the answer it made."""
        began = time.monotonic()
        more: bool
        try:
            more = flight.work.step()
        except _MISTAKES as why:
            self._stop(flight)
            self._flight = None
            self._emit(flight.request.ticket, REFUSED, str(why))
            return
        flight.longest = max(flight.longest, time.monotonic() - began)
        if more:
            self._emit(flight.request.ticket, PROGRESS, self._progress(flight))
            return
        answer = flight.work.result
        self._flight = None
        self._persist()
        self._emit(flight.request.ticket, DONE,
                   Done(carried(answer), self._refresh(), flight.longest))  # fmt: skip

    def _progress(self, flight: _Flight) -> Progress:
        """The share, the count, and the partial answer the workbench already holds.

        The tiles and the study are one per step because they *are* the step - a tile a fit, a
        panel a branch - and they are a handful of them. The picture is not: it is made from
        every entry read so far, so it is sent at the first step and then only when the work has
        crossed another tenth of itself.
        """
        tenth = -1 if flight.work.fraction is None else int(flight.work.fraction * PAINT)
        picture = None
        if tenth > flight.painted:
            picture, flight.painted = carried(self.bench.plot_data), tenth
        return Progress(
            fraction=flight.work.fraction,
            detail=flight.work.detail,
            plot_data=picture,
            tiles=carried(self.bench.tiles),
            study=carried(self.bench.study),
        )

    def _stop(self, flight: _Flight) -> None:
        """Drop one job's work: it puts the workbench back exactly as it found it."""
        flight.work.cancel()

    def _cancelled(self, what: int | str) -> None:
        """Answer one cancel: a ticket's, or every request waiting in a lane.

        A ticket that is neither in flight nor waiting is one that has already been answered,
        and cancelling it does nothing - a face may always be a moment behind the answer it is
        cancelling.
        """
        if isinstance(what, str):
            self._cancel_lane(what)
            return
        flight = self._flight
        if flight is not None and flight.request.ticket == what:
            self._stop(flight)
            self._flight = None
            self._emit(what, CANCELLED, DROPPED)
            return
        for lane, request in list(self._waiting.items()):
            if request.ticket == what:
                del self._waiting[lane]
                self._emit(what, CANCELLED, DROPPED)
                return
        self._untaken(what)

    def _cancel_lane(self, lane: str) -> None:
        """Cancel what waits in one lane and, if it is that lane's, the job in flight.

        A lane is the lane the registry gives a verb, so a cancel of ``picture`` also drops a
        request for a picture that has arrived and not yet been dealt with: everything waiting
        in a lane is what the face meant, whether or not the loop has looked at it yet.
        """
        waiting = self._waiting.pop(lane, None)
        if waiting is not None:
            self._emit(waiting.ticket, CANCELLED, DROPPED)
        flight = self._flight
        if flight is not None and flight.lane == lane:
            self._stop(flight)
            self._flight = None
            self._emit(flight.request.ticket, CANCELLED, DROPPED)

    def _untaken(self, ticket: int) -> None:
        """Drop one request that has been held back for a job, if it is that one.

        A cancel names a ticket a face has just been given. A request in the loop's inbox is
        dealt with before the cancel behind it ever is, so it is in a lane or in flight by
        then; the one place it can still be is here, held back because the workbench was busy.
        """
        if self._deferred is not None and self._deferred.ticket == ticket:
            self._deferred = None
            self._emit(ticket, CANCELLED, DROPPED)

    # -- the session a restarted loop reopens ---------------------------------------------

    def begin(self) -> Snapshot:
        """The loop's first act: reopen the session a predecessor wrote, then take stock.

        A child that was killed leaves the reader's work in the file the loop wrote after every
        gesture that changed the session, and reopening it is what makes a replacement child
        look like the one that died: the same tree, the same cuts, the same steps. A session
        file that refuses - the file it names has been moved since - is a sentence in Messages
        and an empty workbench, which is what a window that has lost its file can show.
        """
        if self._session is not None and self._session.exists():
            self.bench.open_session(self._session)
            viewer = self.bench.viewer
            self._written = "" if viewer is None else viewer.session.to_json()
            self._redrawn()
        return self._refresh()

    def _redrawn(self) -> None:
        """Draw the picture the reopened session last drew, so a window sees what it had.

        A session is the cuts, the steps and what was plotted; reopening it puts back the first
        two and forgets the view, because a stored step is a recipe rather than a picture. The
        last plot step *is* the recipe for the picture the reader was looking at when the child
        died, so it is drawn again here - unrecorded, since it is already a step of the session.
        """
        viewer = self.bench.viewer
        if viewer is None:
            return
        drawn = next((one for one in reversed(viewer.session.steps)
                      if isinstance(one, PlotStep)), None)  # fmt: skip
        if drawn is None:
            return
        self.bench.show(drawn.expression, drawn.bins, drawn.low, drawn.high)

    def _persist(self) -> None:
        """Write the session beside the loop when a gesture changed it, and never when it did not.

        Written through the viewer's own ``save_session``, because that is the format the
        viewer reopens: a session written here and read by :meth:`Workbench.open_session` is the
        same file a reader saves from the toolbar. A temporary file that cannot be written is
        not the reader's problem - the workbench still holds everything - so it is not reported.
        """
        if self._session is None:
            return
        viewer = self.bench.viewer
        if viewer is None:
            return
        text = viewer.session.to_json()
        if text == self._written:
            return
        try:
            viewer.save_session(str(self._session))
        except _MISTAKES:
            return
        self._written = text

    # -- the child's whole life -----------------------------------------------------------

    def serve(self, pipe: Any) -> None:
        """Run this loop off a duplex pipe until the pipe says stop: a child's whole life.

        The first thing sent is ``ready`` with a snapshot, so that a face which has just started
        a child can paint before it asks for anything - and so that a face can tell a child that
        has started from one that has not. ``close`` runs whatever happens, because a child that
        leaves a file open makes the parent's own exit a ``ResourceWarning``.
        """
        try:
            pipe.send(Event(0, READY, self.begin()))
            while self._turn(pipe):
                continue
        except (EOFError, OSError):
            return
        finally:
            self.close()

    def _turn(self, pipe: Any) -> bool:
        """One turn of the pipe's loop: what is waiting on it, one step, and what to send back.

        The read blocks only when the loop has nothing to do, which is what keeps a job running
        without a message to prompt it; with a job in flight the pipe is only looked at, so a
        cancel sent during a step is seen within one step.
        """
        if self.idle:
            if not self._received(pipe, block=True):
                return False
        else:
            # A stop that arrives while a job is running is obeyed between two of its steps:
            # the job is put back as a cancel would have put it back, and the child ends.
            if not self._received(pipe, block=False):
                return False
        self.turn()
        self._send(pipe, self.take())
        return True

    def _received(self, pipe: Any, *, block: bool) -> bool:
        """Take the messages waiting on the pipe, or answer ``False`` when it says stop."""
        if block:
            message = pipe.recv()
            if message is None:
                return False
            self.receive(message)
        while pipe.poll():
            message = pipe.recv()
            if message is None:
                return False
            self.receive(message)
        return True

    def _send(self, pipe: Any, events: Iterable[Event]) -> None:
        """Send everything that happened, in order."""
        for event in events:
            pipe.send(event)

    def close(self) -> None:
        """Let go of the workbench: the job in hand dropped, and every file closed.

        Dropping a job puts the workbench back before the files go, so that nothing of a gesture
        half made is left in a session somebody might save afterwards.
        """
        if self._closed:
            return
        self._closed = True
        flight = self._flight
        if flight is not None:
            self._stop(flight)
            self._flight = None
        for request in self._waiting.values():
            self._emit(request.ticket, CANCELLED, CLOSED)
        self._waiting.clear()
        for message in self._inbox:
            if isinstance(message, Request):
                self._emit(message.ticket, CANCELLED, CLOSED)
        self._inbox.clear()
        if self._deferred is not None:
            self._emit(self._deferred.ticket, CANCELLED, CLOSED)
            self._deferred = None
        self.bench.close_files()

    def _refresh(self) -> Snapshot:
        """Take the snapshot a done carries, and keep it as this loop's own last one."""
        self._snapshot = Snapshot.of(self.bench, self.toggles)
        return self._snapshot

    def _emit(self, ticket: int, kind: str, payload: Any = None) -> None:
        """Put one event where :meth:`take` finds it."""
        self._events.append(Event(ticket, kind, payload))


def _outranks(lane: str, other: str) -> bool:
    """Whether a request in ``lane`` goes before the job in ``other``.

    ``save`` is never pre-empted: a file being written is not a picture being redrawn, and
    interrupting a write leaves half a tree where the reader asked for one.
    """
    return other != "save" and LANES.index(lane) < LANES.index(other)


def _mislaid(verb: str, lane: str) -> str:
    """What a request in the wrong lane is refused with: the lane the registry gives that verb."""
    return (
        f"{verb!r} waits in the {lane!r} lane and not in the one this request named · one "
        f"registry decides where a verb waits, so send it in {lane!r} - or send no lane at all, "
        "and it takes its own"
    )


def _found(holders: Iterable[Any], path: str) -> Callable[..., Any]:
    """The callable a dotted path names, looked for on each holder in turn.

    A verb the registry names and nothing answers is a gap in the table and not a mistake a
    reader made, so it is refused in a sentence rather than raising an ``AttributeError`` from
    inside a step, where nobody would see it.
    """
    for holder in holders:
        target = _dotted(holder, path)
        if target is not None:
            return cast("Callable[..., Any]", target)
    raise UnsupportedFeatureError(
        f"{path!r} is a verb of the registry and neither the pad's own switches nor the "
        "workbench answers it · this is a gap in the table rather than anything a reader did"
    )


def _dotted(holder: Any, path: str) -> Any:
    """Walk a dotted name from one object, answering ``None`` when it is not there."""
    target: Any = holder
    for part in path.split("."):
        try:
            target = getattr(target, part)
        except AttributeError:
            return None
    return target
