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
from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar, cast, get_args, get_origin, get_type_hints

from .errors import UnsupportedFeatureError

__all__ = [
    "NamedCut",
    "PeakStep",
    "PlotStep",
    "SaveStep",
    "Session",
    "SidebandStep",
    "Step",
    "SubtractStep",
    "join",
]

#: A region of one axis, ``(low, high)``.
Region = tuple[float, float]


@dataclass
class NamedCut:
    """One cut of the viewer's ordered list: kept by name, switched on or off."""

    name: str
    expression: str
    enabled: bool = True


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
Step = PlotStep | PeakStep | SidebandStep | SubtractStep | SaveStep

#: Every step type by its ``kind``, for reading a session back.
STEPS: dict[str, type] = {
    one.kind: one for one in (PlotStep, PeakStep, SidebandStep, SubtractStep, SaveStep)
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


def _step(held: dict[str, Any]) -> Step:
    """One step read back: its fields coerced to the types its own class declares."""
    kind = str(held["kind"])
    if kind not in STEPS:
        raise UnsupportedFeatureError(
            f"the session holds a {kind!r} step, and this xrdroot reads plot, peak, sideband, "
            "subtract and save steps; the session was written by a version with a study this "
            "one does not know, so it cannot be replayed faithfully"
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
            },
            indent=2,
        )

    @classmethod
    def from_json(cls, text: str) -> Session:
        """The session :meth:`to_json` wrote, back exactly (tuples as tuples).

        A session written before the workbench had charts holds no ``chart`` at all, and
        reads back as a plot drawn the default way, which is how it was drawn.
        """
        held: dict[str, Any] = json.loads(text)
        return cls(
            file=str(held["file"]),
            tree=str(held["tree"]),
            cuts=[NamedCut(**one) for one in held["cuts"]],
            steps=[_step(one) for one in held["steps"]],
            chart=str(held.get("chart", "")),
        )
