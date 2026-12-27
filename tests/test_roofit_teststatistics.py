"""``RooFit::TestStatistics`` wraps the likelihood a minimiser evaluates."""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core.kahan import KahanSum
from xrdroot.pyroot.roofit.commands import RooFit
from xrdroot.pyroot.roofit.teststatistics import (
    LikelihoodMode,
    LikelihoodType,
    LikelihoodWrapper,
    NLLFactory,
    OffsettingMode,
    RooAbsL,
    SharedOffset,
    TestStatistics,
    WrapperCalculationCleanFlags,
    buildLikelihood,
)


def _gaussian_data() -> tuple[Any, Any, Any]:
    """A Gaussian workspace, its density and a small dataset generated from it."""
    workspace = ROOT.RooWorkspace("teststatistics_ws", "teststatistics_ws")
    workspace.factory("Gaussian::g(x[-10,10],m[0,-5,5],s[2,0.1,10])")
    pdf = workspace.pdf("g")
    data = pdf.generate(workspace.var("x"), 25)
    return workspace, pdf, data


def test_a_wrapper_evaluates_the_likelihood_its_nll_factory_built() -> None:
    _workspace, pdf, data = _gaussian_data()
    direct = pdf.createNLL(data)
    likelihood = buildLikelihood(pdf, data)
    assert isinstance(likelihood, RooAbsL)
    assert likelihood.value() == direct.getVal()
    clean = WrapperCalculationCleanFlags()
    wrapper = LikelihoodWrapper.create(LikelihoodMode.serial, likelihood, clean, SharedOffset())
    assert isinstance(wrapper, LikelihoodWrapper)
    wrapper.evaluate()
    assert (clean.likelihood, clean.gradient) == (True, False)
    assert isinstance(wrapper.getResult(), KahanSum)
    assert wrapper.getResult().Sum() == direct.getVal()
    assert wrapper.isOffsetting() is False
    wrapper.enableOffsetting(True)
    assert wrapper.isOffsetting() is True
    wrapper.enableOffsetting(False)
    assert wrapper.isOffsetting() is False


def test_clean_flags_mark_both_the_likelihood_and_the_gradient() -> None:
    clean = WrapperCalculationCleanFlags()
    assert (clean.likelihood, clean.gradient) == (False, False)
    clean.set_all(True)
    assert (clean.likelihood, clean.gradient) == (True, True)
    clean.set_all(False)
    assert (clean.likelihood, clean.gradient) == (False, False)


def test_the_namespace_evaluates_both_likelihood_modes_in_this_process() -> None:
    _workspace, pdf, data = _gaussian_data()
    assert TestStatistics.LikelihoodWrapper is LikelihoodWrapper
    assert TestStatistics.RooAbsL is RooAbsL
    source = TestStatistics.buildLikelihood(pdf, data)
    wrapper = TestStatistics.LikelihoodWrapper.create(
        TestStatistics.LikelihoodMode.multiprocess,
        source,
        WrapperCalculationCleanFlags(),
        SharedOffset(),
    )
    assert wrapper.getResult().Sum() == 0.0


def test_the_namespace_exposes_the_likelihood_enumerations() -> None:
    assert (
        TestStatistics.LikelihoodMode.serial,
        TestStatistics.LikelihoodMode.multiprocess,
        TestStatistics.LikelihoodType.unbinned,
        TestStatistics.LikelihoodType.binned,
        TestStatistics.LikelihoodType.subsidiary,
        TestStatistics.LikelihoodType.sum,
        TestStatistics.OffsettingMode.legacy,
        TestStatistics.OffsettingMode.full,
    ) == (
        LikelihoodMode.serial,
        LikelihoodMode.multiprocess,
        LikelihoodType.unbinned,
        LikelihoodType.binned,
        LikelihoodType.subsidiary,
        LikelihoodType.sum,
        OffsettingMode.legacy,
        OffsettingMode.full,
    )


def test_the_nll_factory_passes_each_option_to_create_nll() -> None:
    workspace, _pdf, data = _gaussian_data()
    workspace.factory("Gaussian::model(x, m, s)")
    workspace.factory("Gaussian::constraint(m_obs[0], m, 1)")
    workspace.factory("PROD::full(model, constraint)")
    full = workspace.pdf("full")
    observed = workspace.var("m_obs")
    constrained = ROOT.RooArgSet(workspace.var("m"))
    constraints = ROOT.RooArgSet(workspace.pdf("constraint"))
    plain = NLLFactory(full, data)
    assert plain.Extended(RooAbsL.Extended.Auto) is plain
    assert plain.Extended(RooAbsL.Extended.Yes) is plain
    assert plain.Extended(RooAbsL.Extended.No) is plain
    built = (
        NLLFactory(full, data)
        .Extended(RooAbsL.Extended.No)
        .ConstrainedParameters(constrained)
        .ExternalConstraints(constraints)
        .GlobalObservables(observed)
        .GlobalObservablesTag("globals")
        .EvalBackend(RooFit.EvalBackend("cpu"))
        .build()
    )
    assert isinstance(built, RooAbsL)
    assert [one.GetName() for one in plain._commands] == ["Extended", "Extended"]


def test_a_shared_offset_swaps_its_current_and_saved_components() -> None:
    offset = SharedOffset()
    assert offset.offsets() == []
    assert offset.offsets_save() == []
    offset.offsets().extend([KahanSum(1.5), KahanSum(2.5)])
    offset.offsets_save().extend([KahanSum(-1.5), KahanSum(-2.5)])
    offset.swap([0, 1])
    assert [one.Sum() for one in offset.offsets()] == [-1.5, -2.5]
    assert [one.Sum() for one in offset.offsets_save()] == [1.5, 2.5]
    offset.clear()
    assert offset.offsets() == []
    assert offset.offsets_save() == []


def test_shared_offset_is_found_from_the_root_namespace_and_other_names_are_not() -> None:
    assert ROOT.SharedOffset is SharedOffset
    assert ROOT.RooFit.TestStatistics is TestStatistics
    assert getattr(ROOT, "no_such_roofit_global", None) is None
    missing = "no_such_root_name"
    with pytest.raises(AttributeError):
        getattr(ROOT, missing)
