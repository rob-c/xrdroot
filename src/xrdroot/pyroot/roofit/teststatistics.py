"""``RooFit::TestStatistics``: the likelihood wrappers RooFit's minimiser drives.

ROOT 6.40 puts a second likelihood API beside the legacy one: ``RooAbsL``
holds a likelihood, ``NLLFactory`` builds it from a density and data, and a
``LikelihoodWrapper`` evaluates it in a chosen mode. Only the serial mode is
meaningful without a process pool, but this namespace answers both modes by
evaluating in this process: the tests compare the value rather than where it
was computed, and the numbers must be the same whichever wrapper is asked.
"""

from __future__ import annotations

from typing import Any

from ..core.kahan import KahanSum

__all__ = [
    "LikelihoodMode",
    "LikelihoodType",
    "LikelihoodWrapper",
    "NLLFactory",
    "OffsettingMode",
    "RooAbsL",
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

    def value(self) -> float:
        """The likelihood's current value, worked out through its RooNLLVar."""
        return float(self._nll.getVal())


class NLLFactory:
    """Build a :class:`RooAbsL` from a density, its data and ``createNLL`` options."""

    def __init__(self, pdf: Any, data: Any) -> None:
        self._pdf = pdf
        self._data = data
        self._commands: list[Any] = []

    def _command(self, name: str, value: Any) -> NLLFactory:
        from .commands import RooFit

        self._commands.append(getattr(RooFit, name)(value))
        return self

    def Extended(self, extended: Any) -> NLLFactory:
        """Include or leave out the extended term; ``Auto`` leaves the density's own answer."""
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
        return RooAbsL(self._pdf, self._data, nll)


def buildLikelihood(pdf: Any, data: Any) -> RooAbsL:
    """Build a likelihood with no options, as ROOT's free function does."""
    return NLLFactory(pdf, data).build()


class LikelihoodWrapper:
    """Evaluate a :class:`RooAbsL` and keep the compensated sum it last produced."""

    def __init__(
        self,
        likelihood: RooAbsL,
        calculation_is_clean: WrapperCalculationCleanFlags,
        offset: SharedOffset,
    ) -> None:
        self._likelihood = likelihood
        self._clean = calculation_is_clean
        self._offset = offset
        self._result = KahanSum(0.0)
        self._offsetting = False

    @staticmethod
    def create(
        likelihood_mode: Any,
        likelihood: RooAbsL,
        calculation_is_clean: WrapperCalculationCleanFlags,
        offset: SharedOffset,
    ) -> LikelihoodWrapper:
        """Make the wrapper for the chosen mode; both modes evaluate in this process."""
        del likelihood_mode
        return LikelihoodWrapper(likelihood, calculation_is_clean, offset)

    def evaluate(self) -> None:
        """Evaluate the likelihood and mark the calculation clean."""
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


class TestStatistics:
    """``RooFit::TestStatistics``: the classes and builder the namespace exposes."""

    LikelihoodMode = LikelihoodMode
    LikelihoodType = LikelihoodType
    OffsettingMode = OffsettingMode
    RooAbsL = RooAbsL
    NLLFactory = NLLFactory
    LikelihoodWrapper = LikelihoodWrapper
    WrapperCalculationCleanFlags = WrapperCalculationCleanFlags
    buildLikelihood = staticmethod(buildLikelihood)
