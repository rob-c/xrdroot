"""What a tree viewer session did, as plain data a ROOT macro can replay.

Every gesture at the viewer that produces a result (a plot, a peak fit, a side-band
study, a subtraction, a saved pass) appends one step here, holding the full selection it
was made under and the explicit binning it used. The steps are the session's memory and
the export's only input: :func:`xrdroot.viewmacro.write_macro` reads nothing else, so what
the macro replays is exactly what was done, whatever the cut list says by then.

The design is ``docs/architecture/the-tree-viewer-is-the-analysis-workbench.md``.
"""

from __future__ import annotations

import json
import os
import pathlib
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar, cast, get_args, get_origin, get_type_hints

from .errors import UnsupportedFeatureError
from .transport import parse

__all__ = [
    "MarkedRegion",
    "MarkedShape",
    "NamedCut",
    "PeakStep",
    "PlotStep",
    "SaveStep",
    "Session",
    "SidebandStep",
    "SplineStep",
    "Step",
    "SubtractStep",
    "SurfaceStep",
    "join",
    "local_file",
    "refuse_to_write_over",
    "same_file",
]

#: A region of one axis, ``(low, high)``.
Region = tuple[float, float]


@dataclass
class NamedCut:
    """One cut of the viewer's ordered list: kept by name, switched on or off."""

    name: str
    expression: str
    enabled: bool = True


@dataclass
class MarkedRegion:
    """One region a reader marked on an expression's axis: a name, and two ends.

    A region is a condition with a name - ``band 1``, ``peak`` - and it is kept with the
    expression it was marked on and not with the picture it was dragged on, so two side bands
    marked on ``mass`` are still there when ``time`` is drawn. It lives on the session because
    a region is part of what a session did: undone like a cut, saved with the rest, and
    written into the macro as the range of the fit that used it.
    """

    name: str
    low: float
    high: float


@dataclass
class MarkedShape:
    """One region a reader marked on a picture of two expressions: a name, a kind, its corners.

    A rectangle and an ellipse are two opposite corners of the box they are drawn in, a polygon
    every corner in the order they were clicked; the two expressions are the axes the picture was
    drawn over, so that a shape knows what its cut says without a picture in front of it. It is a
    region of two axes the way :class:`MarkedRegion` is a region of one: kept with the session,
    undone like a cut, and written into the macro - a polygon as the ``TCutG`` it is.
    """

    name: str
    kind: str
    x_expression: str
    y_expression: str
    x: tuple[float, ...]
    y: tuple[float, ...]


@dataclass(frozen=True)
class PlotStep:
    """``expression`` histogrammed under ``cut`` with ``bins`` bins over ``[low, high)``.

    ``chart`` is ROOT's draw option when the plot was drawn as one of the named ways of
    drawing rather than as the default of how many expressions it holds - ``LEGO2`` for a
    lego of ``pt:m`` - and empty when the default was what was drawn. A step that keeps its
    option is one the macro can print again as the line ROOT would have drawn it with.
    """

    kind: ClassVar[str] = "plot"
    expression: str
    cut: str
    bins: int
    low: float
    high: float
    chart: str = ""


@dataclass(frozen=True)
class PeakStep:
    """A peak fit: the plot, then ``model`` fitted with ``option`` over ``fit_range``
    (``None`` for the whole axis), and what the viewer found, for the macro to print
    beside its own answer."""

    kind: ClassVar[str] = "peak"
    expression: str
    cut: str
    bins: int
    low: float
    high: float
    model: str
    option: str
    fit_range: Region | None
    parameters: tuple[float, ...]
    errors: tuple[float, ...]
    chi2: float
    ndf: int
    #: Where the minimiser started, when the viewer seeded the fit itself or was handed the
    #: values: a fit's answer depends on its start, so the macro books a named ``TF1`` and
    #: sets them rather than letting ROOT initialise the same model differently. ``None``
    #: means the engine's own initialisation, which the macro reproduces by fitting by name.
    initial: tuple[float, ...] | None = None
    #: The regions the fit was made to, when it was made to regions and not to a range: the
    #: macro then rejects the bins between them with ROOT's ``TF1::RejectPoint``, because a
    #: ROOT fit takes one range and a side-band study needs two.
    regions: tuple[Region, ...] | None = None
    #: The bounds each parameter was kept in, when the fit was seeded: a bound is part of what
    #: made the answer, so a replay that dropped it could find another minimum entirely.
    limits: tuple[tuple[float, float] | None, ...] | None = None
    #: The fitted function as C++, over ``x[0]`` and ``p[i]``, recorded by whatever made the fit:
    #: a ROOT fit takes one range, so a fit made to several regions is replayed by a function
    #: that rejects the bins between them, and that function has to be written out. It is data
    #: like the seed and the bounds - what the replay needs - and not a rendering of anything.
    body: str = ""


@dataclass(frozen=True)
class SplineStep:
    """A spline fitted to the bins: ROOT's ``TSpline3`` - or ``TSpline5``, a ``quintic`` - through
    knots whose heights the fit found.

    A spline is its knots, so a step that replays one is a step that records them: their
    abscissas, the heights the solve found, and the error it put on each of those heights. There
    is no model name to fit again and no seed to set, because the fit is one linear solve whose
    answer the macro can simply be handed.

    ``covariance`` is the covariance of those heights, kept when the spline was fitted to regions:
    the background a gap between two side bands is given is the spline's integral across it, its
    error is that integral's gradient times this matrix, and the macro computes both so that the
    estimate it prints is the one the card showed rather than a number copied into the text.
    """

    kind: ClassVar[str] = "spline"
    expression: str
    cut: str
    bins: int
    low: float
    high: float
    #: Where the knots stand, how high the fit put them, and the error on each height.
    knots: tuple[float, ...]
    heights: tuple[float, ...]
    errors: tuple[float, ...]
    chi2: float
    ndf: int
    fit_range: Region | None
    #: ``cubic`` for ROOT's ``TSpline3`` or ``quintic`` for its ``TSpline5``: the word the reader
    #: chose, since a macro names the class and a session names the choice.
    shape: str = "cubic"
    regions: tuple[Region, ...] | None = None
    covariance: tuple[tuple[float, ...], ...] | None = None


@dataclass(frozen=True)
class SurfaceStep:
    """A function of two variables fitted to the cells of a flat picture: ROOT's ``TF2`` on a
    ``TH2``.

    It is a step of its own and not a :class:`PeakStep` because a picture of two expressions is
    binned twice: the histogram the macro books is a ``TH2`` with a count and a range on each
    axis, and the box the fit was made over has four ends where a peak's has two. The model, the
    seed and the bounds are exactly as a peak's are - a fit's answer depends on all three, and
    ROOT's own initialisation of a two-variable shape is ``Init2DGaus``, which is the start this
    step exists to replace - and ``option`` is ``B``, keep the parameters you were given.
    """

    kind: ClassVar[str] = "surface"
    expression: str
    cut: str
    xbins: int
    xlow: float
    xhigh: float
    ybins: int
    ylow: float
    yhigh: float
    model: str
    option: str
    #: The box the fit was made over, ``(x low, x high, y low, y high)``: the picture's own, since
    #: every cell shown is fitted, so that the ``TH2`` the macro books holds the cells that were
    #: fitted and the ``TF2`` it hands ROOT is booked over the same four ends.
    fit_box: tuple[float, float, float, float] | None
    parameters: tuple[float, ...]
    errors: tuple[float, ...]
    chi2: float
    ndf: int
    #: Where the minimiser started and the bounds it kept each parameter in: ROOT replays the fit
    #: that is on the screen only if it starts where this one started and is held where it was
    #: held.
    initial: tuple[float, ...] | None = None
    limits: tuple[tuple[float, float] | None, ...] | None = None
    #: The entries the peak is made of, and the error the covariance puts on them.
    entries: float = 0.0
    entries_error: float = 0.0


@dataclass(frozen=True)
class SidebandStep:
    """A side-band study of ``expression``: ``model`` fitted to the side bins, read off
    over ``window``; ``sidebands`` ``None`` means everything outside the window."""

    kind: ClassVar[str] = "sideband"
    expression: str
    cut: str
    bins: int
    low: float
    high: float
    window: Region
    sidebands: tuple[Region, ...] | None
    model: str
    observed: float
    expected: float


@dataclass(frozen=True)
class SubtractStep:
    """The side-band-subtracted distribution of ``target``: its histogram in the window
    less ``scale`` times its histogram in the side bands, the background fitted on
    ``expression`` (binned ``bins``/``low``/``high``) and ``target`` binned
    ``target_bins``/``target_low``/``target_high``."""

    kind: ClassVar[str] = "subtract"
    target: str
    expression: str
    cut: str
    bins: int
    low: float
    high: float
    target_bins: int
    target_low: float
    target_high: float
    window: Region
    sidebands: tuple[Region, ...] | None
    model: str
    scale: float


@dataclass(frozen=True)
class SaveStep:
    """The entries ``cut`` keeps (``failed``: removes) written as a tree to ``path``;
    ``columns`` ``None`` keeps every branch."""

    kind: ClassVar[str] = "save"
    path: str
    cut: str
    columns: tuple[str, ...] | None
    failed: bool


#: Any one recorded step.
Step = (
    PlotStep | PeakStep | SplineStep | SurfaceStep | SidebandStep | SubtractStep | SaveStep
)

#: Every step type by its ``kind``, for reading a session back.
STEPS: dict[str, type] = {
    one.kind: one
    for one in (
        PlotStep, PeakStep, SplineStep, SurfaceStep, SidebandStep, SubtractStep, SaveStep
    )
}


def join(parts: list[str]) -> str:
    """The parts of a selection as one expression: empty parts dropped, a single part
    returned exactly as written, several each parenthesised and joined by ``&&``.

    No parentheses round a lone part, because the common case is a viewer with one cut
    and the string it answers with has to be the string the user typed — it is quoted
    back in the grid's own heading, and it is what ends up in a macro.
    """
    kept = [str(one) for one in parts if str(one).strip()]
    if not kept:
        return ""
    if len(kept) == 1:
        return kept[0]
    return " && ".join(f"({one})" for one in kept)


def _spelled(value: Any) -> str:
    """``value`` as the local path it names, or the string it is when it names no local file.

    A view opened on ``file:///data/x.root`` holds that URL as its source, and the same file
    typed into a save box is ``/data/x.root``; a write to either is a write to the other. The
    transport is asked only about a string that has a scheme in it, because parsing every
    destination would import it on gestures - the macro tab is rebuilt on each - that never
    write anything. A URL the transport does not call local is left as it is: a file on
    another host is not this file, however alike the two paths look.
    """
    text = str(value)
    if "://" not in text:
        return text
    url = parse(text)
    return str(url.path) if url.is_local else text


def local_file(value: Any) -> pathlib.Path | None:
    """``value`` as the file on this machine it names, or ``None`` when it is on another host.

    A write is made at a name in a directory, so it needs one: a ``file://`` URL is the path
    it wraps and has the directory its file is in, and a ``root://host//path`` is a file that
    is not here at all. Whoever writes asks this before it makes a name beside the
    destination, so that a URL the transport does not call local is refused rather than
    spelled into a relative directory called ``root:``.
    """
    spelled = str(value)
    if "://" not in spelled:
        return pathlib.Path(spelled)
    url = parse(spelled)
    return pathlib.Path(str(url.path)) if url.is_local else None


def same_file(one: Any, other: Any) -> bool:
    """Whether ``one`` and ``other`` name one file, as files and not as strings.

    A symbolic link to the file being read, a relative spelling of it from another directory,
    and the ``file://`` URL that wraps it, are that same file; comparing the strings would
    call them two, which is exactly how a save lands on the data it is showing. Where both
    exist the system is asked - ``os.path.samefile`` - and a destination that does not exist
    yet, the ordinary case for a save, is compared by where each path resolves to.
    """
    try:
        return os.path.samefile(_spelled(one), _spelled(other))
    except OSError:
        return pathlib.Path(_spelled(one)).resolve() == pathlib.Path(_spelled(other)).resolve()


def refuse_to_write_over(destination: Any, held: Iterable[Any], what: str) -> None:
    """Refuse to write ``what`` to ``destination`` when that is a file already open.

    ``held`` is every file the window has open for reading and ``what`` names the write in
    the sentence - "the pass", "the session", "the macro" - so that a reader is told which
    gesture was stopped. Writing one of them would truncate the very data the view is
    showing, and it is refused here, before anything is created or opened for writing, so
    that no face of the workbench can go round it.
    """
    for one in held:
        if str(one) and same_file(destination, one):
            raise UnsupportedFeatureError(
                f"{what} cannot be written to {destination!s}, because that is {one!s}, "
                "the file this view is reading; choose another name, so that the file being "
                "read is not written over"
            )


def _as_declared(declared: Any, value: Any) -> Any:
    """``value`` as its dataclass declares it: a region a pair again, a tuple a tuple.

    JSON has no tuples, and a step's regions being tuples is what makes a step hashable
    and what tells a reader it is a pair of ends and not a list of anything. Rather than
    a converter per class — which would have to be kept in step with the fields — the
    annotations themselves say which fields are tuples and how deep the nesting goes.
    """
    if value is None:
        return None
    members = get_args(declared)
    if type(None) in members:
        return _as_declared(members[0], value)
    if get_origin(declared) is tuple:
        each = members if members[1] is not Ellipsis else [members[0]] * len(value)
        return tuple(_as_declared(one, item) for one, item in zip(each, value, strict=True))
    return declared(value)


def _marks(held: dict[str, Any]) -> dict[str, list[MarkedRegion]]:
    """The regions a session wrote, by expression, read back as the regions they were."""
    return {
        str(expression): [MarkedRegion(**one) for one in marked]
        for expression, marked in held.items()
    }


def _shapes(held: dict[str, Any]) -> dict[str, list[MarkedShape]]:
    """The shapes a session wrote, by expression, their corners tuples again and not lists.

    JSON has no tuples, and a shape's corners are a run of numbers rather than a list of anything:
    a session read back has to give the same shape, or a saved rectangle would not compare equal
    to the one that was drawn and the region line would read a cut of nothing.
    """
    declared = get_type_hints(MarkedShape)
    return {
        str(expression): [
            MarkedShape(**{
                name: _as_declared(declared[name], value) for name, value in one.items()
            })
            for one in made
        ]
        for expression, made in held.items()
    }


def _step(held: dict[str, Any]) -> Step:
    """One step read back: its fields coerced to the types its own class declares."""
    kind = str(held["kind"])
    if kind not in STEPS:
        raise UnsupportedFeatureError(
            f"the session holds a {kind!r} step, and this xrdroot reads plot, peak, spline, "
            "surface, sideband, subtract and save steps; the session was written by a version "
            "with a study this one does not know, so it cannot be replayed faithfully"
        )
    step_type = STEPS[kind]
    declared = get_type_hints(step_type)
    made: Any = step_type(
        **{
            name: _as_declared(declared[name], value)
            for name, value in held.items()
            if name != "kind"
        }
    )
    return cast("Step", made)


@dataclass
class Session:
    """A viewer session: the source, the cut list, and the steps in the order made.

    ``chart`` is the way of drawing the session last chose - ROOT's draw option, ``LEGO2``,
    ``PROF`` - and empty while the plot is drawn the default way for its number of
    expressions. It sits on the session rather than on a step because it is how the reader is
    looking at the data now, and a session reopened should look the way it was left.
    """

    file: str = ""
    tree: str = ""
    cuts: list[NamedCut] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    chart: str = ""
    #: The regions marked on each expression's axis, by expression: a region belongs to the
    #: column it was dragged on, so redrawing another column and coming back finds it again.
    regions: dict[str, list[MarkedRegion]] = field(default_factory=dict)
    #: The regions marked on a picture of two expressions, by the expression the picture was
    #: drawn from: a rectangle is not a pair of halves of two other shapes, so a shape is kept
    #: with the pair it was marked on and is there again when that pair is drawn.
    shapes: dict[str, list[MarkedShape]] = field(default_factory=dict)

    def selection(self) -> str:
        """The enabled cuts, joined: what the macro's pass keeps.

        The scratch is deliberately not here: a cut being tried is not yet part of the
        analysis, and the pass a session writes must be the pass its author kept.
        """
        return join([one.expression for one in self.cuts if one.enabled])

    def to_json(self) -> str:
        """The session as JSON, each step tagged with its ``kind``; regions as pairs."""
        return json.dumps(
            {
                "file": self.file,
                "tree": self.tree,
                "cuts": [asdict(one) for one in self.cuts],
                "steps": [{"kind": one.kind, **asdict(one)} for one in self.steps],
                "chart": self.chart,
                "regions": {
                    expression: [asdict(one) for one in marked]
                    for expression, marked in self.regions.items()
                },
                "shapes": {
                    expression: [asdict(one) for one in made]
                    for expression, made in self.shapes.items()
                },
            },
            indent=2,
        )

    @classmethod
    def from_json(cls, text: str) -> Session:
        """The session :meth:`to_json` wrote, back exactly (tuples as tuples).

        A session written before the workbench had charts holds no ``chart`` at all, and
        reads back as a plot drawn the default way, which is how it was drawn. One written
        before it had regions holds none either, and reads back with none marked - which is
        what it was.
        """
        held: dict[str, Any] = json.loads(text)
        return cls(
            file=str(held["file"]),
            tree=str(held["tree"]),
            cuts=[NamedCut(**one) for one in held["cuts"]],
            steps=[_step(one) for one in held["steps"]],
            chart=str(held.get("chart", "")),
            regions=_marks(held.get("regions", {})),
            shapes=_shapes(held.get("shapes", {})),
        )
