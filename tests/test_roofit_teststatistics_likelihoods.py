"""The component likelihoods behind ``RooFit::TestStatistics`` and their arithmetic."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core.kahan import KahanSum
from xrdroot.pyroot.roofit.commands import RooFit
from xrdroot.pyroot.roofit.multiprocess import Config, MultiProcess
from xrdroot.pyroot.roofit.teststatistics import (
    LikelihoodMode,
    LikelihoodWrapper,
    NLLFactory,
    RooAbsL,
    RooBinnedL,
    RooRealL,
    RooSubsidiaryL,
    RooSumL,
    RooUnbinnedL,
    SharedOffset,
    WrapperCalculationCleanFlags,
    _event_sum,
    buildLikelihood,
)
from xrdroot.roofit.cmdargs import RooCmdArg
from xrdroot.roofit.collections import RooArgList, RooArgSet
from xrdroot.roofit.data.datahist import RooDataHist
from xrdroot.roofit.data.dataset import RooDataSet
from xrdroot.roofit.pdfs.histpdf import RooHistFunc
from xrdroot.roofit.pdfs.realsum import RooRealSumPdf
from xrdroot.roofit.variables import RooRealVar


def _fit_command(name: str, *args: Any) -> Any:
    """A dynamically made command in the ``RooFit`` namespace."""
    return getattr(RooFit, name)(*args)


def _gaussian_data() -> tuple[Any, Any, Any]:
    """A Gaussian density and a small dataset generated from it."""
    workspace = ROOT.RooWorkspace("teststatistics_lik_ws", "teststatistics_lik_ws")
    workspace.factory("Gaussian::g(x[-10,10],m[0,-5,5],s[2,0.1,10])")
    pdf = workspace.pdf("g")
    data = pdf.generate(workspace.var("x"), 25)
    return workspace, pdf, data


def _binned_model() -> tuple[Any, Any]:
    """A four-bin sum density marked as a binned likelihood and its observed counts."""
    x = RooRealVar("x", "x", 0, 4)
    x.setBins(4)
    weight = RooRealVar("w", "w", 1)

    def hist(name: str, counts: tuple[float, ...]) -> RooDataHist:
        events = RooDataSet(f"s{name}", "s", RooArgSet(x, weight), RooCmdArg("WeightVar", "w"))
        for index, count in enumerate(counts):
            x.setVal(index + 0.5)
            events.add(RooArgSet(x), count)
        return RooDataHist(name, name, RooArgSet(x), events)

    signal = RooHistFunc("sig", "sig", RooArgSet(x), hist("sig_dh", (1.0, 4.0, 2.0, 0.0)))
    background = RooHistFunc("bkg", "bkg", RooArgSet(x), hist("bkg_dh", (3.0, 2.0, 1.0, 0.0)))
    mu = RooRealVar("mu", "mu", 1.0, -5, 10)
    model = RooRealSumPdf(
        "model",
        "model",
        RooArgList(signal, background),
        RooArgList(mu, RooRealVar("one", "one", 1.0)),
        True,
    )
    model.setAttribute("BinnedLikelihood")
    return model, hist("obs", (5.0, 7.0, 2.0, 0.0))


def _add_histograms(workspace: Any) -> None:
    """Import the three binned templates the simultaneous model uses."""
    x = workspace.var("x")
    templates = (
        ("gA", "h_sigA"),
        ("gB", "h_sigB"),
        ("u", "h_bkg"),
    )
    for pdf_name, hist_name in templates:
        made = workspace.pdf(pdf_name).generateBinned(x, 1000)
        getattr(workspace, "import")(made, ROOT.RooFit.Rename(hist_name))


def _unconstrained_simultaneous() -> tuple[Any, Any]:
    """Two summed channels sharing a category, with no constraint terms."""
    workspace = ROOT.RooWorkspace("ts_sim_open", "ts_sim_open")
    workspace.factory("Gaussian::gA(x[-10,10],-2,3)")
    workspace.factory("Gaussian::gB(x[-10,10],2,1)")
    workspace.factory("Uniform::u(x)")
    _add_histograms(workspace)
    workspace.factory("HistFunc::hf_sigA(x,h_sigA)")
    workspace.factory("HistFunc::hf_sigB(x,h_sigB)")
    workspace.factory("HistFunc::hf_bkg(x,h_bkg)")
    workspace.factory("ASUM::model_phys_A(mu[1,-1,10]*hf_sigA,one[1]*hf_bkg)")
    workspace.factory("ASUM::model_phys_B(mu*hf_sigB,one*hf_bkg)")
    workspace.factory("SIMUL::model(index[A,B],A=model_phys_A,B=model_phys_B)")
    pdf = workspace.pdf("model")
    data = pdf.generate([workspace.var("x"), workspace.cat("index")], ROOT.RooFit.AllBinned())
    return pdf, data


def _constrained_simultaneous() -> tuple[Any, Any, Any]:
    """Two summed channels, each constrained by a Gaussian subsidiary measurement."""
    workspace = ROOT.RooWorkspace("ts_sim_closed", "ts_sim_closed")
    workspace.factory("Gaussian::gA(x[-10,10],-2,3)")
    workspace.factory("Gaussian::gB(x[-10,10],2,1)")
    workspace.factory("Uniform::u(x)")
    _add_histograms(workspace)
    workspace.factory("HistFunc::hf_sigA(x,h_sigA)")
    workspace.factory("HistFunc::hf_sigB(x,h_sigB)")
    workspace.factory("HistFunc::hf_bkg(x,h_bkg)")
    workspace.factory(
        "ASUM::model_phys_A(mu_sig[1,-1,10]*hf_sigA,"
        "expr::mu_bkg_A('1+0.02*alpha_bkg_A',alpha_bkg_A[-5,5])*hf_bkg)"
    )
    workspace.factory(
        "ASUM::model_phys_B(mu_sig*hf_sigB,"
        "expr::mu_bkg_B('1+0.05*alpha_bkg_B',alpha_bkg_B[-5,5])*hf_bkg)"
    )
    workspace.factory("Gaussian:model_subs_A(alpha_bkg_obs_A[0],alpha_bkg_A,1)")
    workspace.factory("Gaussian:model_subs_B(alpha_bkg_obs_B[0],alpha_bkg_B,1)")
    workspace.factory("PROD::model_A(model_phys_A,model_subs_A)")
    workspace.factory("PROD::model_B(model_phys_B,model_subs_B)")
    workspace.factory("SIMUL::model(index[A,B],A=model_A,B=model_B)")
    pdf = workspace.pdf("model")
    data = pdf.generate([workspace.var("x"), workspace.cat("index")], ROOT.RooFit.AllBinned())
    return workspace, pdf, data


def test_the_base_likelihood_introspection_names_the_density() -> None:
    _workspace, pdf, data = _gaussian_data()
    nll = pdf.createNLL(data)
    base = RooAbsL(pdf, data, nll)
    assert base.get() is base
    assert base.GetClassName() == "RooAbsL"
    assert base.GetName() == "likelihood of pdf g"
    assert base.GetTitle() == "likelihood of pdf " + pdf.GetTitle()
    assert base.GetInfo() == "RooAbsL::g"
    with pytest.raises(NotImplementedError, match="pure virtual"):
        base.evaluatePartition([0.0, 1.0], 0, 1)


def test_the_base_likelihood_reports_its_events_parameters_and_value() -> None:
    _workspace, pdf, data = _gaussian_data()
    nll = pdf.createNLL(data)
    base = RooAbsL(pdf, data, nll)
    assert base.getNEvents() == base.numDataEntries() == data.numEntries()
    assert base.getNComponents() == 1
    assert base.GetComponents() == []
    assert base.isExtended() is False
    assert base.value() == nll.getVal()
    assert [one.GetName() for one in base.getParameters(None)] == ["m", "s"]


def test_an_unbinned_likelihood_evaluates_sections_by_event_fraction() -> None:
    _workspace, pdf, data = _gaussian_data()
    leaf = RooUnbinnedL(pdf, data)
    assert leaf.GetClassName() == "RooUnbinnedL"
    assert leaf.GetName() == "likelihood of pdf g"
    assert leaf.GetInfo() == "RooUnbinnedL::g"
    assert leaf.getNEvents() == 25
    assert leaf.getNComponents() == 1
    assert leaf.GetComponents() == []
    whole = leaf.evaluatePartition([0.0, 1.0], 0, 1).Sum()
    assert whole == leaf.value()
    first = leaf.evaluatePartition([0.0, 0.5], 0, 0).Sum()
    second = leaf.evaluatePartition([0.5, 1.0], 0, 0).Sum()
    assert first + second == pytest.approx(whole, rel=1e-12)
    quarter = leaf.evaluatePartition([0.0, 0.25], 0, 0).Sum()
    middle = leaf.evaluatePartition([0.25, 0.5], 0, 0).Sum()
    assert quarter + middle == pytest.approx(first, rel=1e-12)


def test_an_unbinned_likelihood_refuses_an_invalid_section() -> None:
    _workspace, pdf, data = _gaussian_data()
    leaf = RooUnbinnedL(pdf, data)
    for bad in ((-0.1, 0.5), (0.8, 0.2), (0.1, 1.1)):
        with pytest.raises(ValueError, match="Invalid input values for section"):
            leaf.evaluatePartition(list(bad), 0, 0)


def test_an_extended_unbinned_likelihood_reports_the_flag() -> None:
    _workspace, pdf, data = _gaussian_data()
    extended = NLLFactory(pdf, data).Extended(RooAbsL.Extended.Yes).build()
    assert extended.isExtended() is True
    assert extended.evaluatePartition([0.0, 1.0], 0, 1).Sum() == extended.value()


def test_an_unbinned_likelihood_section_with_no_events_has_no_event_term() -> None:
    pdf, data = _unconstrained_simultaneous()
    only_a = data.split(pdf.index, True)[0]
    omitted = NLLFactory(pdf, only_a).Extended(RooAbsL.Extended.No).build()
    assert omitted.getNComponents() == 1
    kept = NLLFactory(pdf, only_a).Extended(RooAbsL.Extended.Yes).build()
    assert kept.getNComponents() == 2
    empty = kept.GetComponents()[1]
    assert empty.getNEvents() == 0
    assert empty.evaluatePartition([0.5, 1.0], 0, 0).Sum() == 0.0


def test_a_binned_likelihood_sums_poisson_terms_over_sections() -> None:
    model, observed = _binned_model()
    direct = RooBinnedL(model, observed)
    assert direct.GetClassName() == "RooBinnedL"
    assert direct.value() == model.createNLL(observed).getVal()
    built = buildLikelihood(model, observed)
    assert isinstance(built, RooBinnedL)
    assert built.value() == direct.value()
    first = built.evaluatePartition([0.0, 0.5], 0, 0).Sum()
    second = built.evaluatePartition([0.5, 1.0], 0, 0).Sum()
    assert first + second == pytest.approx(built.value(), rel=1e-12)
    assert built.evaluatePartition([0.0, 1.0], 0, 1).Sum() == built.value()
    assert built.evaluatePartition([0.0, 0.25], 0, 0).Sum() < first


def test_a_simultaneous_likelihood_splits_its_data_by_category_state() -> None:
    pdf, data = _unconstrained_simultaneous()
    built = buildLikelihood(pdf, data)
    assert isinstance(built, RooSumL)
    assert built.GetClassName() == "RooSumL"
    assert built.GetName() == "likelihood of pdf model"
    assert built.GetInfo() == "RooSumL::model"
    assert built.getNComponents() == 2
    assert [one.GetClassName() for one in built.GetComponents()] == [
        "RooUnbinnedL",
        "RooUnbinnedL",
    ]
    assert built.evaluatePartition([0.0, 1.0], 0, 2).Sum() == built.value()
    first = built.evaluatePartition([0.0, 0.5], 0, 2).Sum()
    second = built.evaluatePartition([0.5, 1.0], 0, 2).Sum()
    assert first + second == pytest.approx(built.value(), rel=1e-12)


def test_the_options_and_component_range_select_parts_of_a_simultaneous_likelihood() -> None:
    pdf, data = _unconstrained_simultaneous()
    built = buildLikelihood(pdf, data)
    partial = built.evaluatePartition([0.0, 1.0], 0, 1).Sum()
    first_component = built.GetComponents()[0].evaluatePartition([0.0, 1.0], 0, 0).Sum()
    assert partial == pytest.approx(first_component, rel=1e-12)
    excluded = NLLFactory(pdf, data).Extended(RooAbsL.Extended.No).build()
    assert excluded.value() != built.value()
    included = NLLFactory(pdf, data).Extended(RooAbsL.Extended.Yes).build()
    assert included.value() == built.value()


def test_a_direct_sum_likelihood_adds_the_components_it_is_given() -> None:
    _workspace, pdf, data = _gaussian_data()
    leaf = RooUnbinnedL(pdf, data)
    total = RooSumL(pdf, data, [leaf])
    assert total.getNComponents() == 1
    assert total.GetComponents() == [leaf]
    assert total.value() == leaf.value()
    assert total.evaluatePartition([0.0, 1.0], 0, 1).Sum() == total.value()
    assert total.evaluatePartition([0.0, 0.5], 0, 1).Sum() == pytest.approx(
        leaf.evaluatePartition([0.0, 0.5], 0, 0).Sum(), rel=1e-12
    )
    assert total.evaluatePartition([0.0, 0.5], 1, 1).Sum() == 0.0


def _constrained_likelihood() -> tuple[Any, Any, RooAbsL]:
    """A Gaussian product with one constraint term, its NLL and its TestStatistics tree."""
    workspace, _pdf, data = _gaussian_data()
    workspace.factory("Gaussian::constraint(m_obs[0], m, 1)")
    workspace.factory("PROD::full(g, constraint)")
    full = workspace.pdf("full")
    direct = full.createNLL(data)
    return direct, full, buildLikelihood(full, data)


def test_a_constrained_likelihood_adds_its_subsidiary_term() -> None:
    _direct, _full, built = _constrained_likelihood()
    assert isinstance(built, RooSumL)
    assert built.getNComponents() == 2
    leaf, subsidiary = built.GetComponents()
    assert isinstance(leaf, RooUnbinnedL)
    assert isinstance(subsidiary, RooSubsidiaryL)
    assert subsidiary.GetClassName() == "RooSubsidiaryL"
    assert subsidiary.GetName() == "subsidiary_pdf_of_likelihood for pdf full"
    assert subsidiary.GetTitle() == "Subsidiary PDF set of simultaneous PDF likelihood for pdf full"
    assert subsidiary.GetInfo() == "RooSubsidiaryL::likelihood for pdf full"


def test_a_constrained_likelihood_value_is_the_leaf_plus_the_constraints() -> None:
    direct, _full, built = _constrained_likelihood()
    _leaf, subsidiary = built.GetComponents()
    assert subsidiary.evaluatePartition([0.0, 0.5], 0, 0).Sum() == 0.0
    assert subsidiary.evaluatePartition([0.5, 1.0], 0, 0).Sum() == pytest.approx(
        direct._constraint_sum(), rel=1e-12
    )
    assert built.evaluatePartition([0.0, 1.0], 0, 2).Sum() == built.value()
    assert built.value() == direct.getVal()


def test_a_simultaneous_constrained_likelihood_puts_its_subsidiary_last() -> None:
    workspace, pdf, data = _constrained_simultaneous()
    observed = ROOT.RooArgSet(workspace.var("alpha_bkg_obs_A"), workspace.var("alpha_bkg_obs_B"))
    built = NLLFactory(pdf, data).GlobalObservables(observed).build()
    assert built.getNComponents() == 3
    components = built.GetComponents()
    assert [one.GetClassName() for one in components] == [
        "RooUnbinnedL",
        "RooUnbinnedL",
        "RooSubsidiaryL",
    ]
    assert components[2].GetInfo() == "RooSubsidiaryL::likelihood for pdf model"
    direct = pdf.createNLL(data, _fit_command("GlobalObservables", *list(observed)))
    assert built.value() == direct.getVal()
    whole = built.evaluatePartition([0.0, 1.0], 0, 3).Sum()
    assert whole == built.value()
    first = built.evaluatePartition([0.0, 0.5], 0, 3).Sum()
    second = built.evaluatePartition([0.5, 1.0], 0, 3).Sum()
    assert first + second == pytest.approx(whole, rel=1e-12)


def test_a_real_likelihood_delegates_the_roofit_real_contract() -> None:
    _workspace, pdf, data = _gaussian_data()
    leaf = RooUnbinnedL(pdf, data)
    real = RooRealL("nll", "nll", leaf)
    assert real.getRooAbsL() is leaf
    assert real.getVal() == leaf.value()
    assert real.offset is False
    real.offset = True
    assert real.offset is True
    real.offset = False
    assert real.offset is False


def test_a_real_likelihood_computes_and_exposes_its_parameters() -> None:
    _workspace, pdf, data = _gaussian_data()
    leaf = RooUnbinnedL(pdf, data)
    real = RooRealL("nll", "nll", leaf)
    assert real.compute({}) == leaf.value()
    assert [one.GetName() for one in real.getParameters(None)] == ["m", "s"]
    assert [one.GetName() for one in real.getVariables()] == ["m", "s"]
    assert [one.GetName() for one in real.value_leaves()] == ["m", "s"]
    assert real.defaultErrorLevel() == 0.5
    assert real.evaluate_nll() == leaf.value()


def test_modular_create_nll_returns_a_real_likelihood_and_refuses_an_offset() -> None:
    _workspace, pdf, data = _gaussian_data()
    direct = pdf.createNLL(data).getVal()
    modular = pdf.createNLL(data, _fit_command("ModularL", True))
    assert isinstance(modular, RooRealL)
    assert isinstance(modular.getRooAbsL(), RooAbsL)
    assert modular.GetName() == "likelihood"
    assert modular.GetTitle() == ""
    assert modular.getVal() == direct
    keyword = pdf.createNLL(data, ModularL=True)
    assert isinstance(keyword, RooRealL)
    assert keyword.getVal() == direct
    offset = _fit_command("Offset", "initial")
    assert pdf.createNLL(data, _fit_command("ModularL", True), offset) is None
    assert pdf.createNLL(data, ModularL=True, Offset="initial") is None


def test_event_sum_packs_a_bad_probability() -> None:
    good = np.array([0.5, 0.25])
    weights = np.array([1.0, 2.0])
    assert _event_sum(good, weights).Sum() == pytest.approx(5.0 * math.log(2.0), rel=1e-12)
    bad = _event_sum(np.array([-1.0]), np.array([1.0]))
    assert math.isnan(bad.Sum())


def test_the_wrapper_reports_the_value_the_likelihood_had_at_creation() -> None:
    _workspace, pdf, data = _gaussian_data()
    source = buildLikelihood(pdf, data)
    clean = WrapperCalculationCleanFlags()
    wrapper = LikelihoodWrapper(source, clean, SharedOffset())
    assert wrapper.getResult().Sum() == 0.0
    wrapper.evaluate()
    assert clean.likelihood is True
    assert wrapper.getResult().Sum() == source.value()
    assert isinstance(wrapper.getResult(), KahanSum)


def test_multiprocess_config_keeps_workers_and_timing() -> None:
    workers = Config.getDefaultNWorkers()
    timing = Config.getTimingAnalysis()
    try:
        Config.setDefaultNWorkers(3)
        assert Config.getDefaultNWorkers() == 3
        Config.setDefaultNWorkers(0)
        assert Config.getDefaultNWorkers() == 3
        Config.setTimingAnalysis(True)
        assert Config.getTimingAnalysis() is True
        Config.setTimingAnalysis(False)
        assert Config.getTimingAnalysis() is False
        assert MultiProcess.Config is Config
    finally:
        Config.setDefaultNWorkers(workers)
        Config.setTimingAnalysis(timing)


def test_multiprocess_config_likelihood_job_starts_automatic() -> None:
    assert Config.LikelihoodJob.automaticNEventTasks == 0
    assert Config.LikelihoodJob.automaticNComponentTasks == 0
    assert Config.LikelihoodJob.defaultNEventTasks == 0
    assert Config.LikelihoodJob.defaultNComponentTasks == 0


def test_a_single_task_multiprocess_wrapper_matches_the_serial_value() -> None:
    _workspace, pdf, data = _gaussian_data()
    leaf = buildLikelihood(pdf, data)
    old_event = Config.LikelihoodJob.defaultNEventTasks
    old_component = Config.LikelihoodJob.defaultNComponentTasks
    try:
        Config.LikelihoodJob.defaultNEventTasks = 0
        Config.LikelihoodJob.defaultNComponentTasks = 0
        wrapper = LikelihoodWrapper.create(
            LikelihoodMode.multiprocess,
            leaf,
            WrapperCalculationCleanFlags(),
            SharedOffset(),
        )
        wrapper.evaluate()
        assert wrapper.getResult().Sum() == leaf.value()
    finally:
        Config.LikelihoodJob.defaultNEventTasks = old_event
        Config.LikelihoodJob.defaultNComponentTasks = old_component


def test_a_multiprocess_wrapper_splits_events_like_a_job() -> None:
    _workspace, pdf, data = _gaussian_data()
    leaf = buildLikelihood(pdf, data)
    old_event = Config.LikelihoodJob.defaultNEventTasks
    old_component = Config.LikelihoodJob.defaultNComponentTasks
    old_workers = Config.getDefaultNWorkers()
    try:
        Config.setDefaultNWorkers(2)
        Config.LikelihoodJob.defaultNEventTasks = 2
        Config.LikelihoodJob.defaultNComponentTasks = 1
        wrapper = LikelihoodWrapper.create(
            LikelihoodMode.multiprocess,
            leaf,
            WrapperCalculationCleanFlags(),
            SharedOffset(),
        )
        wrapper.evaluate()
        boundary = 25 * 1 // 2 / 25
        first = leaf.evaluatePartition([0.0, boundary], 0, 0)
        second = leaf.evaluatePartition([boundary, 1.0], 0, 0)
        assert wrapper.getResult().Sum() == (first + second).Sum()
        assert wrapper.getResult().Sum() == pytest.approx(leaf.value(), rel=1e-12)
    finally:
        Config.setDefaultNWorkers(old_workers)
        Config.LikelihoodJob.defaultNEventTasks = old_event
        Config.LikelihoodJob.defaultNComponentTasks = old_component


def test_a_multiprocess_wrapper_splits_a_sum_into_component_tasks() -> None:
    pdf, data = _unconstrained_simultaneous()
    built = buildLikelihood(pdf, data)
    old_event = Config.LikelihoodJob.defaultNEventTasks
    old_component = Config.LikelihoodJob.defaultNComponentTasks
    old_workers = Config.getDefaultNWorkers()
    try:
        Config.setDefaultNWorkers(2)
        Config.LikelihoodJob.defaultNEventTasks = 1
        Config.LikelihoodJob.defaultNComponentTasks = 2
        wrapper = LikelihoodWrapper.create(
            LikelihoodMode.multiprocess,
            built,
            WrapperCalculationCleanFlags(),
            SharedOffset(),
        )
        wrapper.evaluate()
        first = built.evaluatePartition([0.0, 1.0], 0, 1)
        second = built.evaluatePartition([0.0, 1.0], 1, 2)
        assert wrapper.getResult().Sum() == (first + second).Sum()
        Config.LikelihoodJob.defaultNComponentTasks = 0
        automatic = LikelihoodWrapper.create(
            LikelihoodMode.multiprocess,
            built,
            WrapperCalculationCleanFlags(),
            SharedOffset(),
        )
        automatic.evaluate()
        assert automatic.getResult().Sum() == pytest.approx(built.value(), rel=1e-12)
    finally:
        Config.setDefaultNWorkers(old_workers)
        Config.LikelihoodJob.defaultNEventTasks = old_event
        Config.LikelihoodJob.defaultNComponentTasks = old_component


def test_a_multiprocess_wrapper_evaluates_a_subsidiary_term() -> None:
    direct, _full, built = _constrained_likelihood()
    subsidiary = built.GetComponents()[1]
    wrapper = LikelihoodWrapper.create(
        LikelihoodMode.multiprocess,
        subsidiary,
        WrapperCalculationCleanFlags(),
        SharedOffset(),
    )
    wrapper.evaluate()
    assert wrapper.getResult().Sum() == pytest.approx(
        direct._constraint_sum(), rel=1e-12
    )


def test_a_wrapper_refuses_a_bare_abstract_likelihood() -> None:
    _workspace, pdf, data = _gaussian_data()
    base = RooAbsL(pdf, data, pdf.createNLL(data))
    with pytest.raises(TypeError, match="LikelihoodWrapper expects"):
        LikelihoodWrapper(base, WrapperCalculationCleanFlags(), SharedOffset())


def test_a_multiprocess_binned_wrapper_evaluates_the_whole_value() -> None:
    model, observed = _binned_model()
    built = buildLikelihood(model, observed)
    wrapper = LikelihoodWrapper.create(
        LikelihoodMode.multiprocess,
        built,
        WrapperCalculationCleanFlags(),
        SharedOffset(),
    )
    wrapper.evaluate()
    assert wrapper.getResult().Sum() == pytest.approx(built.value(), rel=1e-12)


def test_a_multiprocess_wrapper_with_one_component_task_evaluates_the_sum() -> None:
    pdf, data = _unconstrained_simultaneous()
    built = buildLikelihood(pdf, data)
    old_event = Config.LikelihoodJob.defaultNEventTasks
    old_component = Config.LikelihoodJob.defaultNComponentTasks
    try:
        Config.LikelihoodJob.defaultNEventTasks = 1
        Config.LikelihoodJob.defaultNComponentTasks = 1
        wrapper = LikelihoodWrapper.create(
            LikelihoodMode.multiprocess,
            built,
            WrapperCalculationCleanFlags(),
            SharedOffset(),
        )
        wrapper.evaluate()
        assert wrapper.getResult().Sum() == pytest.approx(built.value(), rel=1e-12)
    finally:
        Config.LikelihoodJob.defaultNEventTasks = old_event
        Config.LikelihoodJob.defaultNComponentTasks = old_component
