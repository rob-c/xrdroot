"""``TMLPAnalyzer``: which inputs a trained network uses, and how far it is from the truth.

The analyser answers two questions about a network, and both come from the two trees
``GatherInformations`` fills: how far every output moves when one input is nudged by a
tenth of its RMS - the leverage ``CheckNetwork`` prints and ``DrawDInputs`` stacks - and
how far each output is from the value the tree says it should have had, which
``DrawTruthDeviations`` and its two relatives profile against the truth or an input.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.pyroot.core import hooks
from xrdroot.pyroot.mlp import TMLPAnalyzer, TMultiLayerPerceptron


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Any):
    yield from fresh(tmp_path)


def small(entries: int = 20) -> Any:
    """A tree whose three columns are fixed functions of the entry's number."""
    tree = ROOT.TNtuple("tree", "tree", "x:y:f:u:v")
    for index in range(entries):
        x = (index % 8) * 0.13 - 0.4
        y = ((index * 3) % 9) * 0.11 - 0.35
        tree.Fill(x, y, x * x - y + 0.25 * x * y, x + y, x - y)
    return tree


def analysed(layout: str = "x,y:3:f", **named: Any) -> tuple[TMultiLayerPerceptron,
                                                            TMLPAnalyzer]:
    """A network over :func:`small`, its weights fixed, and an analyser of it."""
    tree = named.pop("tree", None) or small()
    net = TMultiLayerPerceptron(layout, tree, "Entry$%2==0", "Entry$%2==1")
    for index, item in enumerate(net._weights_of()):
        item.SetWeight(-0.31 + 0.053 * index)
    return net, TMLPAnalyzer(net)


# -- the network's shape ----------------------------------------------------------------


def test_the_analyser_counts_the_layers_and_the_neurons_of_each() -> None:
    _net, ana = analysed("x,y:3:2:f,u")
    expect(
        (ana.GetLayers(), 4),
        (ana.GetNeurons(1), 2),
        (ana.GetNeurons(2), 3),
        (ana.GetNeurons(3), 2),
        (ana.GetNeurons(4), 2),
        (ana.GetNeurons(0), -1),
        (ana.GetNeurons(5), -1),
        (ana.ClassName(), "TMLPAnalyzer"),
        (ana.GetTitle(), "A simple analysis class for MLP"),
    )


def test_the_analyser_names_the_expression_each_input_neuron_reads() -> None:
    _net, ana = analysed("@x,y:3:f")
    expect(
        (ana.GetNeuronFormula(0), "x"),  # the normalisation's @ is not the expression's
        (ana.GetNeuronFormula(1), "y"),
        (ana.GetNeuronFormula(2), "NO SUCH NEURON"),
        (ana.GetNeuronFormula(-1), "NO SUCH NEURON"),
    )


def test_the_analyser_names_the_neurons_of_the_two_outer_layers() -> None:
    _net, ana = analysed("x,y:3:f,u")
    expect(
        (ana.GetInputNeuronTitle(0), "x"),
        (ana.GetInputNeuronTitle(2), "NO SUCH NEURON"),
        (ana.GetOutputNeuronTitle(0), "f"),
        (ana.GetOutputNeuronTitle(1), "u"),
        (ana.GetOutputNeuronTitle(2), "NO SUCH NEURON"),
    )


def test_the_analyser_holds_no_trees_until_it_is_asked_to_gather(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = TMultiLayerPerceptron("x,y:3:f", small())
    ana = TMLPAnalyzer(net)
    expect((ana.GetIOTree(), None))
    ana.GatherInformations()  # no test sample to analyse
    assert "the network has no test sample" in capsys.readouterr().err


# -- gathering ---------------------------------------------------------------------------


def test_gathering_fills_a_tree_of_the_inputs_outputs_and_truths_and_one_of_leverages(
) -> None:
    _net, ana = analysed()
    ana.GatherInformations()
    io = ana.GetIOTree()
    expect(
        (int(io.GetEntries()), 10),  # one entry per test entry
        (int(ana._analysis.GetEntries()), 20),  # and one per input of each
        (io.GetName(), "MLP_iotree"),
        (len(ana._outs), 1),
        (len(ana._truths), 1),
    )


def test_the_io_tree_can_be_drawn_as_root_draws_it() -> None:
    """The tutorial's own drawing: the output less the truth, against the truth."""
    _net, ana = analysed()
    ana.GatherInformations()
    ana.GetIOTree().Draw("Out.Out0-True.True0:True.True0>>hDelta", "", "goff")
    drawn = ROOT.gDirectory.Get("hDelta")
    expect((int(drawn.GetEntries()), 10))


def test_a_branch_of_one_leaf_is_reached_by_root_s_other_spelling_of_it() -> None:
    _net, ana = analysed()  # one output, so the branch "Out" has the one leaf "Out0"
    ana.GatherInformations()
    expect((ana.GetIOTree().GetAlias("Out.Out0"), "Out"))


def test_the_leverage_of_an_input_is_the_rms_of_how_far_each_output_moves() -> None:
    _net, ana = analysed()
    ana._make_trees(ROOT.TTree, 2, 1)  # the analyser's own trees, without gathering
    ana._params[:] = [0.25, -0.5]
    ana._outs[:] = [0.0]
    first = ana._leverage(0, 0.1)
    second = ana._leverage(1, 0.1)
    assert first > 0.0 and second > 0.0
    # The three moves are made and undone, so the inputs are left as they were found.
    assert [float(value) for value in ana._params] == pytest.approx([0.25, -0.5])


def test_checking_the_network_prints_how_much_each_input_matters(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _net, ana = analysed()
    ana.GatherInformations()
    ana.CheckNetwork()
    printed = capsys.readouterr().out.splitlines()
    expect(
        (printed[0], "Network with structure: x,y:3:f"),
        (printed[1], "inputs with low values in the differences plot may not be needed"),
        ([line.split(" -> ")[0] for line in printed[2:]], ["x", "y"]),
        (all(" +/- " in line for line in printed[2:]), True),
    )


# -- drawing -----------------------------------------------------------------------------


def test_one_inputs_leverage_is_drawn() -> None:
    _net, ana = analysed()
    ana.GatherInformations()
    ana.DrawDInput(0)
    expect((len(hooks.DRAWN), 1), (hooks.DRAWN[0][0].ClassName(), "TH1F"),
           (hooks.DRAWN[0][0].GetEntries(), 10.0))


def test_every_inputs_leverage_is_drawn_as_one_stacked_histogram() -> None:
    _net, ana = analysed()
    ana.GatherInformations()
    ana.DrawDInputs()
    kinds = [obj.ClassName() for obj, _ in hooks.DRAWN]
    expect((kinds, ["THStack", "TLegend"]),
           (hooks.DRAWN[0][0].GetHists().GetEntries(), 2))
    canvas = ROOT.TCanvas("c", "c")  # with a pad, the stack is logged along y
    ana.DrawDInputs()
    expect((ROOT.gPad.GetLogy(), 1))
    canvas.Close()  # and with none there is nothing to log
    ana.DrawDInputs()
    expect((len(hooks.DRAWN), 6))


def test_the_output_is_drawn_for_the_signal_and_for_the_background() -> None:
    _net, ana = analysed()
    ana.DrawNetwork(0, "f>0", "f<0")
    kinds = [obj.ClassName() for obj, _ in hooks.DRAWN]
    stack = hooks.DRAWN[0][0]
    expect((kinds, ["THStack", "TLegend"]),
           (stack.GetHists().GetEntries(), 2),
           (stack.GetTitle(), "Neural net output (neuron 0)"))


def test_each_outputs_deviation_from_the_truth_is_profiled_against_the_truth() -> None:
    _net, ana = analysed()
    profile = ana.DrawTruthDeviation(0, "goff")
    expect(
        (profile.GetName(), "MLP_truthdev_0"),
        (profile.GetTitle(), "#Delta(output - truth) vs. truth for f"),
        (profile.GetXaxis().GetTitle(), "f"),
        (len(hooks.DRAWN), 0),  # goff: worked out and not drawn
    )
    ana.DrawTruthDeviation(0)
    expect((len(hooks.DRAWN), 1), (hooks.DRAWN[0][0].ClassName(), "TProfile"))


def test_every_outputs_deviation_is_stacked_and_legended() -> None:
    _net, ana = analysed("x,y:3:f,u")
    stack = ana.DrawTruthDeviations()
    kinds = [obj.ClassName() for obj, _ in hooks.DRAWN]
    expect((stack.GetHists().GetEntries(), 2),
           (stack.GetName(), "MLP_TruthDeviation"),
           (kinds, ["THStack", "TLegend"]),
           (stack.GetXaxis().GetTitle(), "f"))


def test_a_stacked_deviation_drawn_goff_is_worked_out_and_not_drawn() -> None:
    _net, ana = analysed("x,y:3:f,u")
    stack = ana.DrawTruthDeviations("goff")
    expect((stack.GetHists().GetEntries(), 2), (len(hooks.DRAWN), 0))


def test_one_outputs_deviation_is_profiled_against_each_input() -> None:
    _net, ana = analysed()
    profile = ana.DrawTruthDeviationInOut(1, 0, "goff")
    expect(
        (profile.GetName(), "MLP_truthdev_i1_o0"),
        (profile.GetTitle(), "#Delta(output - truth) of f vs. input y"),
        (profile.GetXaxis().GetTitle(), "y"),
        (len(hooks.DRAWN), 0),
    )
    ana.DrawTruthDeviationInOut(1, 0)
    expect((len(hooks.DRAWN), 1))


def test_one_outputs_deviation_is_stacked_against_every_input() -> None:
    _net, ana = analysed()
    stack = ana.DrawTruthDeviationInsOut()
    kinds = [obj.ClassName() for obj, _ in hooks.DRAWN]
    expect((stack.GetName(), "MLP_TruthDeviationIO_0"),
           (stack.GetHists().GetEntries(), 2),
           (kinds, ["THStack", "TLegend"]),
           (stack.GetXaxis().GetTitle(), "Input value"))


def test_a_stacked_deviation_against_the_inputs_drawn_goff_is_not_drawn() -> None:
    _net, ana = analysed()
    stack = ana.DrawTruthDeviationInsOut(0, "goff")
    expect((stack.GetHists().GetEntries(), 2), (len(hooks.DRAWN), 0))
