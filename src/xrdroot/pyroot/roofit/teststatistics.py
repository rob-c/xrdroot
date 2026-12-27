"""``RooFit::TestStatistics``: the likelihood wrappers RooFit's minimiser drives.

ROOT 6.40 puts a second likelihood API beside the legacy one: ``RooAbsL``
holds a likelihood, ``NLLFactory`` builds it from a density and data, and a
``LikelihoodWrapper`` evaluates it in a chosen mode. The serial mode evaluates
the whole likelihood; the multiprocess mode performs ROOT's event and component
task split in this process, starting from the first task's compensated sum as
ROOT's job does, so the two modes differ only where ROOT's own rounding does.

The component classes split the likelihood the way ROOT's own test-statistics
classes do: an unbinned density over events, a binned density over bins, a sum
over components and a subsidiary term for constraint densities. ``evaluatePartition``
slices each component by a fraction of its events, with the extended term on the
first section and the constraint term on the last, so the sections add up to the
whole value the legacy likelihood gives.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...roofit.fitting.binned import binned_part, binned_terms
from ...roofit.pdf import RooAbsPdf
from ...roofit.real import RooAbsReal
from ..core.kahan import KahanSum
from .multiprocess import Config

__all__ = [
    "LikelihoodMode",
    "LikelihoodType",
    "LikelihoodWrapper",
    "NLLFactory",
    "OffsettingMode",
    "RooAbsL",
    "RooBinnedL",
    "RooRealL",
    "RooSubsidiaryL",
    "RooSumL",
    "RooUnbinnedL",
    "SharedOffset",
    "TestStatistics",
    "WrapperCalculationCleanFlags",
    "buildLikelihood",
]


class WrapperCalculationCleanFlags:
    """Whether a wrapper has evaluated the likelihood since the last parameter update."""

    def __init__(self) -> None:
        self.likelihood = False
        self.gradient = False

    def set_all(self, value: bool) -> None:
        """Mark both the likelihood and the gradient clean or dirty."""
        self.likelihood = bool(value)
        self.gradient = bool(value)


class LikelihoodType:
    """The kinds of likelihood component the factory can build."""

    unbinned = "unbinned"
    binned = "binned"
    subsidiary = "subsidiary"
    sum = "sum"


class LikelihoodMode:
    """How a wrapper evaluates: in this process, or in worker processes."""

    serial = "serial"
    multiprocess = "multiprocess"


class OffsettingMode:
    """Which components carry an offset: only the likelihood's, or the subsidiary terms too."""

    legacy = "legacy"
    full = "full"


class SharedOffset:
    """The offset values shared between a likelihood and its wrapper.

    ROOT keeps two vectors so an offset minimisation can swap between the normal
    and the squared-weight values without rebuilding either; an empty vector
    holds the unoffset value zero.
    """

    def __init__(self) -> None:
        self._offsets: list[KahanSum] = []
        self._saved: list[KahanSum] = []

    def clear(self) -> None:
        """Forget every component's offset."""
        self._offsets.clear()
        self._saved.clear()

    def swap(self, component_keys: Any) -> None:
        """Swap the saved and current offset of each named component."""
        for key in component_keys:
            self._offsets[key], self._saved[key] = self._saved[key], self._offsets[key]

    def offsets(self) -> list[KahanSum]:
        """The current offset of each component."""
        return self._offsets

    def offsets_save(self) -> list[KahanSum]:
        """The offset each component had before the last swap."""
        return self._saved


class RooAbsL:
    """A likelihood over a density and its data, as the test-statistics API holds it."""

    class Extended:
        """Whether the likelihood includes the extended Poisson term."""

        Auto = "auto"
        Yes = "yes"
        No = "no"

    def __init__(self, pdf: Any, data: Any, nll: Any) -> None:
        self.pdf = pdf
        self.data = data
        self._nll = nll
        self._class_name = "RooAbsL"
        self._info_name = "" if pdf is None else pdf.GetName()
        self._title_name = "" if pdf is None else pdf.GetTitle()
        self._n_events = 0 if data is None else int(data.numEntries())
        self._n_data_entries = self._n_events
        self._n_components = 1
        self._extended = bool(getattr(nll, "extended", False))
        self._components: list[RooAbsL] = []

    def value(self) -> float:
        """The likelihood's current value, worked out through its RooNLLVar."""
        return float(self._nll.getVal())

    def get(self) -> RooAbsL:
        """The likelihood itself, as a smart pointer's ``get()`` answers."""
        return self

    def GetClassName(self) -> str:
        """The C++ class name ROOT's introspection reports."""
        return self._class_name

    def GetName(self) -> str:
        """The likelihood's name, as ROOT spells it for a density."""
        return "likelihood of pdf " + self._info_name

    def GetTitle(self) -> str:
        """The likelihood's title, from its density's title."""
        return "likelihood of pdf " + self._title_name

    def GetInfo(self) -> str:
        """The class and density name ROOT's introspection reports."""
        return self._class_name + "::" + self._info_name

    def getNEvents(self) -> int:
        """How many events this likelihood's own data has."""
        return self._n_events

    def numDataEntries(self) -> int:
        """The number of data entries the likelihood was built from."""
        return self._n_data_entries

    def getNComponents(self) -> int:
        """How many component likelihoods this one holds."""
        return self._n_components

    def GetComponents(self) -> list[RooAbsL]:
        """The component likelihoods, channels first and subsidiary terms last."""
        return list(self._components)

    def isExtended(self) -> bool:
        """Whether the extended Poisson term is part of this likelihood."""
        return self._extended

    def getParameters(self, *args: Any, **kwargs: Any) -> Any:
        """The parameters the likelihood depends on."""
        return self._nll.getParameters(*args, **kwargs)

    def evaluatePartition(
        self, section: Any, components_begin: int = 0, components_end: int = 0
    ) -> KahanSum:
        """How a concrete likelihood evaluates a fraction of its events and components."""
        del section, components_begin, components_end
        raise NotImplementedError(
            "RooAbsL::evaluatePartition is a pure virtual method; "
            "use one of the concrete likelihood classes."
        )


def _is_extended(pdf: Any, extended: Any) -> bool:
    """``RooAbsL::isExtendedHelper``: the requested mode, or the density's own."""
    if extended == RooAbsL.Extended.Auto:
        return bool(pdf.extendMode() != 0)
    return bool(extended == RooAbsL.Extended.Yes)


def _section_bounds(section: Any, n_events: int) -> tuple[float, float, int, int]:
    """ROOT's ``Section``: validate the fractional range and turn it into event indices."""
    begin_fraction = float(section[0])
    end_fraction = float(section[1])
    if (begin_fraction > end_fraction) or (begin_fraction < 0) or (end_fraction > 1):
        raise ValueError(
            "Invalid input values for section; begin must be >= 0, end <= 1 and begin < end."
        )
    begin = int(n_events * begin_fraction)
    end = n_events if end_fraction == 1 else int(n_events * end_fraction)
    return begin_fraction, end_fraction, begin, end


def _probs(pdf: Any, columns: dict[str, Any], nset: Any, rng: Any) -> Any:
    """The density's per-event probabilities, as the likelihood evaluates them."""
    from ...roofit import kernels

    with kernels.likelihood():
        return np.asarray(pdf.value(dict(columns), nset, rng), dtype=np.float64)


def _event_sum(probs: Any, weights: Any) -> KahanSum:
    """``-sum w log p`` as the engine's reducer sums it, with its badness marker."""
    from ...roofit.fitting.nll import _log_terms

    total, badness = _log_terms(probs, weights)
    if badness:
        from ...roofit.nanpack import pack

        return KahanSum(float(pack(badness)), 0.0)
    return KahanSum(float(total.total), float(total.carry))


def _weight_sum(weights: Any) -> float:
    """The section's weights in the compensated sum ROOT adds for simultaneous terms."""
    total = KahanSum(0.0)
    for one in weights.tolist():
        total.Add(float(one))
    return float(total.Sum())


class _LeafL(RooAbsL):
    """Common event slicing for the unbinned and binned component likelihoods."""

    def _init_leaf(
        self,
        pdf: Any,
        data: Any,
        nll: Any,
        *,
        extended: Any,
        whole: bool,
        columns: dict[str, Any] | None,
        weights: Any,
        nset: Any,
        sim_count: int,
    ) -> None:
        super().__init__(pdf, data, nll)
        raw_columns = dict(data.columns()) if columns is None else columns
        raw_weights = np.asarray(
            data.weights() if weights is None else weights, dtype=np.float64
        )
        self._class_name = self.__class__.__name__
        self._columns = raw_columns
        self._weights = raw_weights
        self._n_events = len(raw_weights)
        self._n_data_entries = len(raw_weights)
        self._n_components = 1
        self._extended = _is_extended(pdf, extended)
        self._extends = bool(getattr(nll, "extended", False) and pdf.canBeExtended())
        self._binned = binned_part(pdf)
        self._nset = frozenset(nll.nset) if nset is None else frozenset(nset)
        self._rng = nll.rng
        self._sim_count = int(sim_count)
        self._whole_nll = nll if whole else None

    def evaluatePartition(
        self, section: Any, components_begin: int = 0, components_end: int = 0
    ) -> KahanSum:
        """Evaluate this component over the fractional event range."""
        del components_begin, components_end
        begin_fraction, end_fraction, begin, end = _section_bounds(section, self._n_events)
        if begin_fraction == 0 and end_fraction == 1 and self._whole_nll is not None:
            return KahanSum(float(self._whole_nll.getVal()), 0.0)
        return self._section_value(begin_fraction, begin, end)

    def _section_value(self, begin_fraction: float, begin: int, end: int) -> KahanSum:
        columns = {name: values[begin:end] for name, values in self._columns.items()}
        weights = self._weights[begin:end]
        return self._part_value(begin_fraction, columns, weights)

    def _part_value(
        self, begin_fraction: float, columns: dict[str, Any], weights: Any
    ) -> KahanSum:
        if self._binned is not None:
            total, events, _bad = binned_terms(self._binned, columns, weights)
            result = KahanSum(float(total.total), float(total.carry))
            weight_sum = events
        else:
            active = weights != 0
            result = self._unbinned_value(begin_fraction, columns, active, weights)
            weight_sum = _weight_sum(weights[active])
        if self._sim_count > 1:
            result.Add(weight_sum * math.log(self._sim_count))
        return result

    def _unbinned_value(
        self,
        begin_fraction: float,
        columns: dict[str, Any],
        active: Any,
        weights: Any,
    ) -> KahanSum:
        result = KahanSum(0.0)
        if active.any():
            chosen = {name: values[active] for name, values in columns.items()}
            probs = _probs(self.pdf, chosen, self._nset, self._rng)
            result = _event_sum(probs, weights[active])
        if self._extends and begin_fraction == 0:
            result += self._extended_value()
        return result

    def _extended_value(self) -> float:
        active = self._weights[self._weights != 0]
        return float(
            self._nll._extended_term(self.pdf, active, active, self._nset, self._rng)
        )


class RooUnbinnedL(_LeafL):
    """An unbinned likelihood: one event's density at a time, Kahan-summed."""

    def __init__(
        self,
        pdf: Any,
        data: Any,
        extended: Any = None,
        evalBackend: Any = None,
        *,
        _nll: Any = None,
        _whole: bool = True,
        _columns: dict[str, Any] | None = None,
        _weights: Any = None,
        _nset: Any = None,
        _sim_count: int = 1,
    ) -> None:
        del evalBackend
        request = RooAbsL.Extended.Auto if extended is None else extended
        nll = pdf.createNLL(data) if _nll is None else _nll
        self._init_leaf(
            pdf,
            data,
            nll,
            extended=request,
            whole=_whole,
            columns=_columns,
            weights=_weights,
            nset=_nset,
            sim_count=_sim_count,
        )


class RooBinnedL(_LeafL):
    """A binned likelihood: Poisson terms over the data's bins, empty bins included."""

    def __init__(
        self,
        pdf: Any,
        data: Any,
        *,
        _nll: Any = None,
        _whole: bool = True,
        _columns: dict[str, Any] | None = None,
        _weights: Any = None,
        _nset: Any = None,
        _sim_count: int = 1,
    ) -> None:
        nll = pdf.createNLL(data) if _nll is None else _nll
        self._init_leaf(
            pdf,
            data,
            nll,
            extended=RooAbsL.Extended.Auto,
            whole=_whole,
            columns=_columns,
            weights=_weights,
            nset=_nset,
            sim_count=_sim_count,
        )


class RooSubsidiaryL(RooAbsL):
    """The constraint densities gathered out of the likelihood, summed as one term."""

    def __init__(
        self,
        name: Any,
        pdfs: Any = None,
        parameter_set: Any = None,
        *,
        _nll: Any = None,
    ) -> None:
        del pdfs, parameter_set
        super().__init__(None, None, _nll)
        self._class_name = "RooSubsidiaryL"
        self._parent = str(name)
        self._info_name = self._parent
        self._n_events = 0
        self._n_data_entries = 0
        self._n_components = 0
        self._extended = False

    def GetName(self) -> str:
        """ROOT's subsidiary name: the parent's name behind a fixed prefix."""
        return "subsidiary_pdf_of_" + self._parent

    def GetTitle(self) -> str:
        """ROOT's subsidiary title, naming its parent."""
        return "Subsidiary PDF set of simultaneous PDF " + self._parent

    def evaluatePartition(
        self, section: Any, components_begin: int = 0, components_end: int = 0
    ) -> KahanSum:
        """The constraints belong to the section that ends at the last event."""
        del components_begin, components_end
        if float(section[1]) == 1.0:
            return KahanSum(float(self._nll._constraint_sum()), 0.0)
        return KahanSum(0.0)


class RooSumL(RooAbsL):
    """A likelihood that sums component likelihoods, with ROOT's section order."""

    def __init__(
        self,
        pdf: Any,
        data: Any,
        components: Any,
        extended: Any = None,
        *,
        _nll: Any = None,
    ) -> None:
        request = RooAbsL.Extended.Auto if extended is None else extended
        nll = pdf.createNLL(data) if _nll is None else _nll
        super().__init__(pdf, data, nll)
        self._class_name = "RooSumL"
        self._n_components = len(components)
        self._components = list(components)
        self._n_events = int(data.numEntries())
        self._n_data_entries = self._n_events
        self._extended = _is_extended(pdf, request)

    def evaluatePartition(
        self, section: Any, components_begin: int = 0, components_end: int = 0
    ) -> KahanSum:
        """Sum the chosen components' sections, or the whole likelihood in one piece."""
        begin_fraction, end_fraction, _begin, _end = _section_bounds(section, self._n_events)
        del _begin, _end
        whole = components_begin == 0 and components_end == self._n_components
        if begin_fraction == 0 and end_fraction == 1 and whole:
            return KahanSum(float(self._nll.getVal()), 0.0)
        result = KahanSum(0.0)
        for component in self._components[components_begin:components_end]:
            result += component.evaluatePartition(section, 0, 0)
        return result


def _make_leaf(
    pdf: Any,
    data: Any,
    nll: Any,
    extended: Any,
    whole: bool,
    *,
    columns: dict[str, Any] | None = None,
    weights: Any = None,
    nset: Any = None,
    sim_count: int = 1,
) -> RooAbsL:
    """The component class a density's binned part asks for."""
    leaf_type = RooBinnedL if binned_part(pdf) is not None else RooUnbinnedL
    if leaf_type is RooBinnedL:
        return RooBinnedL(
            pdf,
            data,
            _nll=nll,
            _whole=whole,
            _columns=columns,
            _weights=weights,
            _nset=nset,
            _sim_count=sim_count,
        )
    return RooUnbinnedL(
        pdf,
        data,
        extended=extended,
        _nll=nll,
        _whole=whole,
        _columns=columns,
        _weights=weights,
        _nset=nset,
        _sim_count=sim_count,
    )


def _simultaneous_components(
    pdf: Any, data: Any, nll: Any, extended: Any
) -> list[RooAbsL] | None:
    """One leaf per simultaneous state, as ``NLLFactory::getSimultaneousComponents`` splits."""
    channels = getattr(pdf, "channels", None)
    if channels is None:
        return None
    columns = dict(data.columns())
    weights = np.asarray(data.weights(), dtype=np.float64)
    states = np.asarray(columns[pdf.index.GetName()])
    include_empty = _is_extended(pdf, extended)
    entries: list[tuple[Any, dict[str, Any], Any]] = []
    for label in sorted(channels):
        component_pdf = channels[label]
        keep = states == pdf.index.lookupIndex(label)
        if not keep.any() and not include_empty:
            continue
        chosen = {name: values[keep] for name, values in columns.items()}
        entries.append((component_pdf, chosen, weights[keep]))
    count = len(entries)
    children: list[RooAbsL] = []
    for component_pdf, chosen, chosen_weights in entries:
        children.append(
            _make_leaf(
                component_pdf,
                data,
                nll,
                extended,
                False,
                columns=chosen,
                weights=chosen_weights,
                nset=nll.nset & component_pdf.dependents(),
                sim_count=count,
            )
        )
    return children


def _from_nll(pdf: Any, data: Any, nll: Any, extended: Any) -> RooAbsL:
    """The likelihood class tree ``NLLFactory::build`` assembles for a density and its NLL."""
    components = _simultaneous_components(pdf, data, nll, extended)
    if components is None:
        if getattr(nll, "constraints", None):
            leaf = _make_leaf(pdf, data, nll, extended, False)
            subsidiary = RooSubsidiaryL("likelihood for pdf " + pdf.GetName(), _nll=nll)
            return RooSumL(pdf, data, [leaf, subsidiary], extended, _nll=nll)
        return _make_leaf(pdf, data, nll, extended, True)
    if getattr(nll, "constraints", None):
        components.append(RooSubsidiaryL("likelihood for pdf " + pdf.GetName(), _nll=nll))
    return RooSumL(pdf, data, components, extended, _nll=nll)


class RooRealL(RooAbsReal):
    """A RooAbsReal around a TestStatistics likelihood, for any RooFit context."""

    def __init__(self, name: str, title: str, likelihood: RooAbsL) -> None:
        super().__init__(name, title)
        self._likelihood = likelihood
        self._nll = likelihood._nll

    @property
    def offset(self) -> bool:
        """Whether the minimiser's offset is applied to the likelihood."""
        return bool(self._nll.offset)

    @offset.setter
    def offset(self, value: bool) -> None:
        self._nll.offset = bool(value)

    def getRooAbsL(self) -> RooAbsL:
        """The likelihood this real-valued wrapper holds."""
        return self._likelihood

    def getVal(self, nset: Any = None) -> float:
        """The likelihood whole, through its own partition interface."""
        del nset
        result = self._likelihood.evaluatePartition(
            [0.0, 1.0], 0, self._likelihood.getNComponents()
        )
        return float(result.Sum())

    def compute(self, ctx: Any) -> Any:
        """Evaluate at the parameters a plot or integral fixes to values."""
        return self._nll.compute(ctx)

    def getParameters(self, *args: Any, **kwargs: Any) -> Any:
        """The parameters the wrapped likelihood depends on."""
        return self._nll.getParameters(*args, **kwargs)

    def getVariables(self, *args: Any, **kwargs: Any) -> Any:
        """The variables of the wrapped likelihood, as the density's accessor names them."""
        return self._nll.getVariables(*args, **kwargs)

    def value_leaves(self) -> list[Any]:
        """The value leaves of the wrapped likelihood."""
        return list(self._nll.value_leaves())

    def defaultErrorLevel(self) -> float:
        """The error level the wrapped likelihood asks the minimiser for."""
        return float(self._nll.defaultErrorLevel())

    def evaluate_nll(self) -> float:
        """The raw likelihood, as the minimiser's error handler asks for it."""
        return float(self._nll.evaluate_nll())


class NLLFactory:
    """Build a :class:`RooAbsL` from a density, its data and ``createNLL`` options."""

    def __init__(self, pdf: Any, data: Any) -> None:
        self._pdf = pdf
        self._data = data
        self._commands: list[Any] = []
        self._extended: Any = RooAbsL.Extended.Auto

    def _command(self, name: str, value: Any) -> NLLFactory:
        from .commands import RooFit

        self._commands.append(getattr(RooFit, name)(value))
        return self

    def Extended(self, extended: Any) -> NLLFactory:
        """Include or leave out the extended term; ``Auto`` leaves the density's own answer."""
        self._extended = extended
        if extended == RooAbsL.Extended.Auto:
            return self
        return self._command("Extended", extended == RooAbsL.Extended.Yes)

    def ConstrainedParameters(self, constrained: Any) -> NLLFactory:
        """The parameters whose constraint terms belong in the likelihood."""
        return self._command("Constrain", constrained)

    def ExternalConstraints(self, constraints: Any) -> NLLFactory:
        """Constraint densities from outside the density that are part of the fit."""
        return self._command("ExternalConstraints", constraints)

    def GlobalObservables(self, observables: Any) -> NLLFactory:
        """The visible variables the constraint terms are normalised over."""
        return self._command("GlobalObservables", observables)

    def GlobalObservablesTag(self, tag: Any) -> NLLFactory:
        """The attribute naming the global observables instead of listing them."""
        return self._command("GlobalObservablesTag", tag)

    def EvalBackend(self, backend: Any) -> NLLFactory:
        """The evaluation backend the likelihood is built for."""
        return self._command("EvalBackend", backend)

    def build(self) -> RooAbsL:
        """The likelihood the accumulated options describe."""
        nll = self._pdf.createNLL(self._data, *self._commands)
        return _from_nll(self._pdf, self._data, nll, self._extended)


def buildLikelihood(pdf: Any, data: Any) -> RooAbsL:
    """Build a likelihood with no options, as ROOT's free function does."""
    return NLLFactory(pdf, data).build()


def _likelihood_type(likelihood: RooAbsL) -> str:
    """The wrapper's kind for one concrete likelihood; ROOT rejects any other."""
    if isinstance(likelihood, RooUnbinnedL):
        return LikelihoodType.unbinned
    if isinstance(likelihood, RooBinnedL):
        return LikelihoodType.binned
    if isinstance(likelihood, RooSumL):
        return LikelihoodType.sum
    if isinstance(likelihood, RooSubsidiaryL):
        return LikelihoodType.subsidiary
    raise TypeError(
        "LikelihoodWrapper expects a RooUnbinnedL, RooBinnedL, RooSumL "
        "or RooSubsidiaryL likelihood."
    )


class LikelihoodWrapper:
    """Evaluate a :class:`RooAbsL` and keep the compensated sum it last produced."""

    def __init__(
        self,
        likelihood: RooAbsL,
        calculation_is_clean: WrapperCalculationCleanFlags,
        offset: SharedOffset,
        likelihood_mode: Any = LikelihoodMode.serial,
    ) -> None:
        self._likelihood = likelihood
        self._clean = calculation_is_clean
        self._offset = offset
        self._mode = likelihood_mode
        self._type = _likelihood_type(likelihood)
        self._result = KahanSum(0.0)
        self._offsetting = False
        self._n_event_tasks = Config.LikelihoodJob.defaultNEventTasks
        self._n_component_tasks = Config.LikelihoodJob.defaultNComponentTasks

    @staticmethod
    def create(
        likelihood_mode: Any,
        likelihood: RooAbsL,
        calculation_is_clean: WrapperCalculationCleanFlags,
        offset: SharedOffset,
    ) -> LikelihoodWrapper:
        """Make the wrapper for the chosen mode in this process."""
        return LikelihoodWrapper(
            likelihood, calculation_is_clean, offset, likelihood_mode
        )

    def _task_counts(self) -> tuple[int, int]:
        """The effective event and component task counts a new evaluation uses."""
        events = max(1, int(self._likelihood.getNEvents()))
        event_tasks = min(self._n_event_tasks or 1, events)
        component_tasks = self._n_component_tasks
        if not component_tasks:
            component_tasks = Config.getDefaultNWorkers()
        components = max(1, int(self._likelihood.getNComponents()))
        return event_tasks, min(max(1, int(component_tasks)), components)

    def _event_section(self, event_task: int, event_tasks: int) -> list[float]:
        """The event-fraction section of one event task, as ROOT's job computes it."""
        if event_tasks <= 1:
            return [0.0, 1.0]
        events = self._likelihood.numDataEntries()
        first = events * event_task // event_tasks
        last = events * (event_task + 1) // event_tasks
        begin = first / events if event_task > 0 else 0.0
        end = last / events if event_task < event_tasks - 1 else 1.0
        return [begin, end]

    def _component_bounds(
        self, component_task: int, component_tasks: int, components: int
    ) -> tuple[int, int]:
        """The half-open component range of one component task."""
        if component_tasks <= 1:
            return 0, components
        first = components * component_task // component_tasks
        if component_task == component_tasks - 1:
            return first, components
        return first, components * (component_task + 1) // component_tasks

    def _task_value(
        self, task: int, event_tasks: int, component_tasks: int
    ) -> KahanSum:
        """Evaluate one event-and-component task."""
        if self._type == LikelihoodType.subsidiary:
            return self._likelihood.evaluatePartition([0.0, 1.0], 0, 0)
        event_task = task % event_tasks
        section = self._event_section(event_task, event_tasks)
        if self._type in (LikelihoodType.unbinned, LikelihoodType.binned):
            return self._likelihood.evaluatePartition(section, 0, 0)
        component_task = task // event_tasks
        components = self._likelihood.getNComponents()
        first, last = self._component_bounds(component_task, component_tasks, components)
        result = KahanSum(0.0)
        for comp_ix in range(first, last):
            result += self._likelihood.evaluatePartition(
                section, comp_ix, comp_ix + 1
            )
        return result

    def _evaluate_tasks(self) -> None:
        """Split into ROOT's tasks, starting the sum from the first task's result."""
        event_tasks, component_tasks = self._task_counts()
        results = [
            self._task_value(task, event_tasks, component_tasks)
            for task in range(event_tasks * component_tasks)
        ]
        result = results[0]
        for other in results[1:]:
            result += other
        self._result = result

    def evaluate(self) -> None:
        """Evaluate the likelihood and mark the calculation clean."""
        if self._mode == LikelihoodMode.multiprocess:
            self._evaluate_tasks()
        else:
            self._result = KahanSum(self._likelihood.value())
        self._clean.likelihood = True

    def getResult(self) -> KahanSum:
        """The value the last evaluation produced."""
        return self._result

    def enableOffsetting(self, flag: bool) -> None:
        """Whether the wrapper's value includes the offset."""
        self._offsetting = bool(flag)

    def isOffsetting(self) -> bool:
        """Whether the wrapper currently applies an offset."""
        return self._offsetting


def _modular_value(args: Any, kwargs: dict[str, Any]) -> bool:
    """Whether ``ModularL`` was asked for, as a command or a keyword."""
    values = [
        one.value(0, False)
        for one in args
        if getattr(one, "name", None) == "ModularL"
    ]
    values.extend(kwargs[name] for name in kwargs if name == "ModularL")
    return bool(values and values[-1])


def _strip_modular(args: Any, kwargs: dict[str, Any]) -> tuple[tuple[Any, ...], dict[str, Any]]:
    """The options without ``ModularL``, which only the wrapper handles."""
    kept = tuple(one for one in args if getattr(one, "name", None) != "ModularL")
    clean = {key: value for key, value in kwargs.items() if key != "ModularL"}
    return kept, clean


def _has_offset(args: Any, kwargs: dict[str, Any]) -> bool:
    """Whether the options ask for an offset, which the modular likelihood cannot share."""
    return any(getattr(one, "name", None) == "Offset" for one in args) or "Offset" in kwargs


_ORIGINAL_CREATE_NLL = RooAbsPdf.createNLL


def _modular_create_nll(self: Any, data: Any, *args: Any, **kwargs: Any) -> Any:
    """``createNLL(..., ModularL(true))``: the wrapper ROOT 6.40 returns for the new API."""
    if not _modular_value(args, kwargs):
        return _ORIGINAL_CREATE_NLL(self, data, *args, **kwargs)
    clean_args, clean_kwargs = _strip_modular(args, kwargs)
    if _has_offset(clean_args, clean_kwargs):
        from ...roofit import messages

        messages.log(
            self,
            messages.ERROR,
            "InputArguments",
            "RooFit::ModularL is incompatible with RooFit::Offset; use one or the other.",
        )
        return None
    nll = _ORIGINAL_CREATE_NLL(self, data, *clean_args, **clean_kwargs)
    likelihood = _from_nll(self, data, nll, RooAbsL.Extended.Auto)
    return RooRealL("likelihood", "", likelihood)


RooAbsPdf.createNLL = _modular_create_nll  # type: ignore[method-assign]


class TestStatistics:
    """``RooFit::TestStatistics``: the classes and builder the namespace exposes."""

    LikelihoodMode = LikelihoodMode
    LikelihoodType = LikelihoodType
    OffsettingMode = OffsettingMode
    RooAbsL = RooAbsL
    RooBinnedL = RooBinnedL
    RooRealL = RooRealL
    RooSubsidiaryL = RooSubsidiaryL
    RooSumL = RooSumL
    RooUnbinnedL = RooUnbinnedL
    NLLFactory = NLLFactory
    LikelihoodWrapper = LikelihoodWrapper
    WrapperCalculationCleanFlags = WrapperCalculationCleanFlags
    buildLikelihood = staticmethod(buildLikelihood)
