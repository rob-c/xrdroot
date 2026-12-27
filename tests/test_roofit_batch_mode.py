"""``RooFit::Detail``'s normalisation-set template, ``Evaluator`` and ``BatchModeDataHelpers``.

ROOT's vectorised PDF tests compile a model for its normalisation set, take the dataset's
columns as spans and run an evaluator over them. These tests pin that surface and the
numbers ROOT 6.40.04 prints for the same Gaussian at ``x = -1, 0, 2``, and that the
evaluator agrees with the compiled model's scalar value at every event.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from refmachine import ROOTS_MACHINE
from xrdroot.pyroot.roofit import batch
from xrdroot.roofit.detail import CompileContext, JSONNode, JSONTree

#: A Gaussian with ``mu = 1``, ``sigma = 1.5`` evaluated at :data:`POINTS`, as ROOT 6.40.04
#: printed it under ``printf("%.17g")``.
PINNED = [0.10934004989188158, 0.21296533722503438, 0.21296533722503438]

#: The points the data holds, in the order the dataset was filled.
POINTS = [-1.0, 0.0, 2.0]


def gaussian() -> tuple[object, object, object, object]:
    """A Gaussian over ``x``, its normalisation set and a dataset of :data:`POINTS`."""
    x = ROOT.RooRealVar("x", "", -10.0, 10.0)
    mean = ROOT.RooRealVar("mu", "", 1.0)
    sigma = ROOT.RooRealVar("sigma", "", 1.5)
    pdf = ROOT.RooGaussian("gauss", "gauss", x, mean, sigma)
    norm = ROOT.RooArgSet(x)
    data = ROOT.RooDataSet("d", "d", ROOT.RooArgSet(x))
    for value in POINTS:
        x.setVal(value)
        data.add(ROOT.RooArgSet(x))
    return pdf, norm, x, data


def test_compiling_for_a_normalisation_set_answers_the_normalised_pdf_roofit_names():
    pdf, norm, _, _ = gaussian()
    compiled = ROOT.RooFit.Detail.compileForNormSet["RooAbsReal"](pdf, norm)
    plain = ROOT.RooFit.Detail.compileForNormSet(pdf, norm)
    assert type(compiled).__name__ == "RooNormalizedPdf"
    assert compiled.GetName() == "gauss_over_gauss_Int[x]"
    assert plain.GetName() == compiled.GetName()


def test_the_data_helpers_give_every_column_of_the_dataset_as_a_span_named_by_its_variable():
    _, _, _, data = gaussian()
    buffers = ROOT.std.stack["std::vector<double>"]()
    spans = ROOT.RooFit.BatchModeDataHelpers.getDataSpans(data, "", None, False, True, buffers)
    assert [item.first.GetName() for item in spans] == ["x"]
    assert [float(value) for value in spans[0].second] == POINTS
    lone = ROOT.RooFit.BatchModeDataHelpers.getDataSpans(data)
    assert [(item.first.GetName(), [float(v) for v in item.second]) for item in lone] == [
        ("x", POINTS)
    ]


def test_an_evaluator_answers_one_value_per_event_and_agrees_with_the_scalar_model():
    pdf, norm, x, data = gaussian()
    compiled = ROOT.RooFit.Detail.compileForNormSet["RooAbsReal"](pdf, norm)
    spans = ROOT.RooFit.BatchModeDataHelpers.getDataSpans(data)
    evaluator = ROOT.RooFit.Evaluator(compiled)
    evaluator.setInput(spans[0].first.GetName(), spans[0].second, False)
    result = evaluator.run()
    values = [float(value) for value in result]
    assert len(result) == len(POINTS)
    if ROOTS_MACHINE:
        assert values == PINNED
    else:
        # glibc and Apple libm round `sqrt` and `exp` differently from the darwin x86_64
        # run the reference numbers were printed on.
        assert values == pytest.approx(PINNED, rel=1e-12)
    for index, value in enumerate(POINTS):
        x.setVal(value)
        assert values[index] == compiled.getVal()
    vector = ROOT.std.vector["double"]()
    vector.assign(result.begin(), result.end())
    assert [float(value) for value in vector] == values


def test_an_evaluator_answers_a_constant_model_at_every_event_of_its_column():
    constant = ROOT.RooConstVar("c", "", 3.0)
    evaluator = ROOT.RooFit.Evaluator(constant)
    evaluator.setInput("c", np.array([1.0, 2.0]))
    assert [float(value) for value in evaluator.run()] == [3.0, 3.0]


def test_an_evaluator_given_no_column_of_the_model_answers_its_scalar_value():
    pdf, norm, _, _ = gaussian()
    compiled = ROOT.RooFit.Detail.compileForNormSet["RooAbsReal"](pdf, norm)
    evaluator = ROOT.RooFit.Evaluator(compiled)
    result = evaluator.run()
    assert len(result) == 1
    assert float(result[0]) == compiled.getVal()
    elsewhere = ROOT.RooFit.Evaluator(compiled, True)
    elsewhere.setInput("not_a_variable", np.array([1.0, 2.0]))
    assert len(elsewhere.run()) == 1
    empty = ROOT.RooFit.Evaluator(compiled)
    empty.setInput("x", np.array([], dtype=float))
    assert len(empty.run()) == 0


def test_eval_backend_names_each_backend_the_command_understands():
    value = ROOT.RooFit.EvalBackend.Value
    members = (value.Legacy, value.Cpu, value.Cuda, value.Codegen, value.CodegenNoGrad)
    assert list(members) == ["legacy", "cpu", "cuda", "codegen", "codegen_no_grad"]
    assert [ROOT.RooFit.EvalBackend(each).value() for each in members] == [0, 1, 2, 3, 4]
    assert ROOT.RooFit.EvalBackend(value.Cpu).name() == "cpu"


def test_the_roofit_namespace_offers_the_batch_mode_surface():
    assert ROOT.RooFit.Detail is batch.Detail
    assert ROOT.RooFit.Evaluator is batch.Evaluator
    assert ROOT.RooFit.BatchModeDataHelpers is batch.BatchModeDataHelpers
    assert batch.Detail.JSONNode is JSONNode and batch.Detail.JSONTree is JSONTree
    assert batch.Detail.CompileContext is CompileContext
    assert ROOT.RooFit.Detail.CompileContext is CompileContext


def test_a_compile_context_carries_its_mode_flags():
    """ROOT's ``CompileContext`` toggles and reads back the likelihood and bin-width modes."""
    context = CompileContext(ROOT.RooArgSet())
    assert (
        context.likelihoodMode(),
        context.binnedLikelihoodMode(),
        context.binWidthFuncFlag(),
    ) == (False, False, False)
    context.setLikelihoodMode(True)
    context.setBinnedLikelihoodMode(True)
    context.setBinWidthFuncFlag(True)
    assert (
        context.likelihoodMode(),
        context.binnedLikelihoodMode(),
        context.binWidthFuncFlag(),
    ) == (True, True, True)
