"""``TMultiLayerPerceptron``: the layout, the training, the weights and the exports.

ROOT trains a network with back-propagation and one of six learning methods; what a script
sees is the layout it gave, the errors ``Train`` prints each epoch, the outputs ``Result``
and ``Evaluate`` give, and the weights ``DumpWeights`` writes. Every one of those is checked
here, and the default method - BFGS - is checked against ROOT 6.40.04's own numbers: the
expected weights and outputs in ``tests/data/mlp-bfgs-6.40.json`` were made by training the
same tree from the same starting weights with the oracle, so a difference is this library's.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core import hooks
from xrdroot.pyroot.mlp import EDataSet, ELearningMethod, ENeuronType, TMultiLayerPerceptron

DATA = Path(__file__).resolve().parent / "data" / "mlp-bfgs-6.40.json"


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Any):
    yield from fresh(tmp_path)


def small(name: str = "tree", entries: int = 20) -> Any:
    """A tree of ``entries`` entries, its three columns a fixed function of the index."""
    tree = ROOT.TNtuple(name, name, "x:y:f:u:v")
    for index in range(entries):
        x = (index % 8) * 0.13 - 0.4
        y = ((index * 3) % 9) * 0.11 - 0.35
        tree.Fill(x, y, x * x - y + 0.25 * x * y, x + y, x - y)
    return tree


def network(layout: str = "x,y:3:f", tree: Any = None, training: Any = "Entry$%2==0",
            test: Any = "Entry$%2==1") -> TMultiLayerPerceptron:
    """A network over :func:`small`, trained and tested on alternate entries."""
    return TMultiLayerPerceptron(layout, small() if tree is None else tree, training, test)


def fixed(net: TMultiLayerPerceptron, start: float = -0.31, step: float = 0.053) -> None:
    """Give every weight a fixed number, so a training starts from a known place."""
    for index, item in enumerate(net._weights_of()):
        item.SetWeight(start + step * index)


def epochs_printed(out: str) -> list[str]:
    """The ``Epoch:`` lines of a run's output."""
    return [line for line in out.splitlines() if line.startswith("Epoch:")]


# -- the layout ---------------------------------------------------------------------


def test_a_network_is_built_from_its_layout_string() -> None:
    net = network()
    expect(
        (net.GetStructure(), "x,y:3:f"),
        ([neuron.GetName() for neuron in net._network],
         ["x", "y", "HiddenL1:N0", "HiddenL1:N1", "HiddenL1:N2", "f"]),
        (len(net._synapses), 9),
        (net.GetType(), ENeuronType.kSigmoid),
        (net._out_type, ENeuronType.kLinear),
        (net.GetLearningMethod(), ELearningMethod.kBFGS),
        (len(net._training), 10),
        (len(net._test), 10),
        (net.ClassName(), "TMultiLayerPerceptron"),
        (net.GetTitle(), "a Neural Network"),
    )


def test_a_network_with_no_data_holds_its_layout_and_no_neurons() -> None:
    net = TMultiLayerPerceptron("x,y:3:f")
    expect((net.GetStructure(), "x,y:3:f"), (net._network, []), (net._data, None))


def test_a_malformed_structure_names_the_layer_that_is_missing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    TMultiLayerPerceptron(":3:f", small())
    TMultiLayerPerceptron("x,y:3:", small())
    printed = capsys.readouterr().err
    assert "malformed structure. No input layer." in printed
    assert "malformed structure. No output layer." in printed


def test_a_trailing_bang_makes_the_output_layer_a_classifier() -> None:
    tree = small()
    one = TMultiLayerPerceptron("x,y:3:f!", tree)
    many = TMultiLayerPerceptron("x,y:3:f,u!", tree)
    expect(
        (one.GetStructure(), "x,y:3:f"),
        (one._out_type, ENeuronType.kSigmoid),
        (many._out_type, ENeuronType.kSoftmax),
        (len(many._last_layer), 2),
    )


def test_each_hidden_layer_is_told_which_neurons_share_it() -> None:
    """A softmax neuron normalises over its layer, which only the network can tell it."""
    net = TMultiLayerPerceptron("x,y:2:3:f", small())
    first, second = net._network[2:4], net._network[4:7]
    expect(
        (len(first[0]._layer), 2),
        (len(second[0]._layer), 0),  # ROOT leaves the last hidden layer untold
        (len(net._last_layer[0]._layer), 1),
    )


def test_the_constructor_reads_its_arguments_as_root_overloads_them() -> None:
    tree = small()
    positional = TMultiLayerPerceptron("x,y:3:f", "x", tree, "Entry$%2==0", "Entry$%2==1")
    named = TMultiLayerPerceptron("x,y:3:f", weight="1", data=tree,
                                  training="Entry$%2==0", test="Entry$%2==1")
    typed = TMultiLayerPerceptron("x,y:3:f", tree, "Entry$%2==0", "Entry$%2==1",
                                  int(ENeuronType.kTanh))
    expect(
        (positional._weight, "x"),
        (len(named._training), 10),
        (named._weight, "1"),
        (typed.GetType(), ENeuronType.kTanh),
    )


def test_a_data_set_can_be_given_after_the_network_is_made(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = TMultiLayerPerceptron("x,y:3:f")
    net.SetData(small())
    expect((len(net._network), 6), (net._training, None))
    net.SetData(None)
    assert "Error: data already defined." in capsys.readouterr().err


def test_the_event_weight_weights_every_entry_of_the_sample() -> None:
    tree = small()
    net = TMultiLayerPerceptron("x,y:3:f", tree, "Entry$%2==0", "Entry$%2==1")
    net.SetEventWeight("x")
    expect((len(net._weights), 20), (net._event_weight(3), float(net._weights[3])),
           (net._event_weight(0) - float(net._weights[0]), 0.0))
    bare = TMultiLayerPerceptron("x,y:3:f")
    bare.SetEventWeight("y")  # no data yet: kept for when there is one
    expect((bare._weight, "y"), (bare._event_weight(0), 1.0))


def test_a_network_built_from_an_array_branch_is_refused_in_a_sentence(
    tmp_path: Any,
) -> None:
    from frames import write_muons

    tree = ROOT.TFile.Open(write_muons(tmp_path / "muons.root", entries=20)).Get("Events")
    with pytest.raises(UnsupportedFeatureError, match="array branch"):
        TMultiLayerPerceptron("Muon_pt:2:f", tree)


def test_a_learning_method_and_every_parameter_read_back_as_they_were_set() -> None:
    net = network()
    net.SetLearningMethod(ELearningMethod.kBatch)
    net.SetEta(0.25)
    net.SetEpsilon(0.5)
    net.SetDelta(0.125)
    net.SetEtaDecay(0.9)
    net.SetTau(2.5)
    net.SetReset(7)
    expect(
        (net.GetLearningMethod(), ELearningMethod.kBatch),
        (net.GetEta(), 0.25),
        (net.GetEpsilon(), 0.5),
        (net.GetDelta(), 0.125),
        (net.GetEtaDecay(), 0.9),
        (net.GetTau(), 2.5),
        (net.GetReset(), 7),
    )


# -- training -----------------------------------------------------------------------


def test_training_without_both_samples_says_what_is_missing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    TMultiLayerPerceptron("x,y:3:f").Train(2)
    assert "Training/Test samples still not defined" in capsys.readouterr().err


def test_training_prints_an_epoch_every_step_it_is_asked_to(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    fixed(net)
    net.Train(5, "text+ update=2")
    printed = capsys.readouterr()
    expect(
        (epochs_printed(printed.out),
         ["Epoch: 0 learn=0.202875 test=0.21158",
          "Epoch: 2 learn=0.190639 test=0.201543",
          "Epoch: 4 learn=0.118187 test=0.136912"]),
        (printed.out.splitlines()[0], "Training the Neural Network"),
        (printed.out.splitlines()[-1], "Training done."),
        (printed.err.strip(), "Info in <TMultiLayerPerceptron::Train>: Using 10 train and 10 "
                              "test entries."),
    )


def test_an_update_with_no_digits_prints_every_epoch_instead_of_stopping(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """ROOT divides by the step it read; a zero would stop its training with a signal."""
    net = network()
    fixed(net)
    net.Train(3, "text+ update=")
    assert len(epochs_printed(capsys.readouterr().out)) == 3


def test_the_plus_option_starts_from_the_weights_the_network_has(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    fixed(net)
    before = [item.GetWeight() for item in net._weights_of()]
    net.Train(0, "text+")
    expect(([item.GetWeight() for item in net._weights_of()], before))
    net.Train(1, "+")
    assert [item.GetWeight() for item in net._weights_of()] != before
    assert capsys.readouterr().out.splitlines()[0] == "Training the Neural Network"


def test_a_minimum_training_error_stops_before_the_next_epoch_starts(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    fixed(net)
    net.Train(50, "text+ minErrorTrain", 10.0)
    expect((len(epochs_printed(capsys.readouterr().out)), 1))


def test_a_minimum_test_error_stops_the_training_before_it_starts(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    fixed(net)
    net.Train(50, "text+ minErrorTest", 1e10)
    expect((len(epochs_printed(capsys.readouterr().out)), 0))


def test_every_learning_method_moves_the_weights_and_lowers_the_error() -> None:
    for method in ELearningMethod:
        net = network()
        fixed(net)
        net.SetLearningMethod(method)
        # "+" keeps the weights the test fixed, and the stochastic method's shuffle - which
        # ROOT seeds from the clock - is given a seed of its own, so this is the same run
        # every time.
        net._seed = 2024
        before = net.GetError(EDataSet.kTraining)
        net.Train(3, "+")
        assert net.GetError(EDataSet.kTraining) < before, method


def test_the_stochastic_method_steps_after_every_entry_of_a_shuffled_sample(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    fixed(net)
    net.SetLearningMethod(ELearningMethod.kStochastic)
    net._seed = 2024
    net.Train(2, "text+")
    expect((len(epochs_printed(capsys.readouterr().out)), 2),
           (net.GetError(EDataSet.kTraining) < 1.0, True))


def test_a_narrowing_to_nothing_leaves_the_weights_where_they_were() -> None:
    """ROOT's second loop: the error never falls, so no interval is ever bracketed."""
    net = network()
    fixed(net)
    net._prepare()
    origin = [item.GetWeight() for item in net._weights_of()]
    net._direction = [0.0] * len(origin)
    net._dataset_error = lambda which: 1.0
    expect((net._line_search(), True),
           ([item.GetWeight() for item in net._weights_of()], origin),
           (net._last_alpha, 0.05))


def test_a_widening_that_never_finds_a_rising_error_ends_the_search() -> None:
    """ROOT's first loop: a hundred wider steps, each still improving on the one before."""
    net = network()
    fixed(net)
    net._prepare()
    net._direction = [0.0] * len(net._weights_of())
    errors = iter([5.0, 1.0] + [1.0] * 200)
    net._dataset_error = lambda which: next(errors)
    assert net._line_search() is True


def test_bfgs_starts_over_when_the_gradient_did_not_change() -> None:
    net = network()
    fixed(net)
    net._prepare()
    net._step_bfgs(5)  # not a reset epoch, and gamma and delta are orthogonal
    expect((net._bfgsh.shape, (15, 15)), (net._bfgsh[0][0], 1.0))


def test_a_line_search_that_fails_twice_stops_the_training_as_root_does(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    fixed(net)
    net._prepare()
    net._line_search = lambda: True  # no interval is ever found
    net.Train(3, "text+")
    printed = capsys.readouterr()
    assert "Line search fail" in printed.err
    expect((len(epochs_printed(printed.out)), 1))  # the epoch it failed in is still reported


def test_a_training_whose_error_has_gone_to_not_a_number_stops_saying_so(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    fixed(net)
    net.SetLearningMethod(ELearningMethod.kBatch)
    net._dataset_error = lambda which: math.nan if which == EDataSet.kTraining else 0.0
    net.Train(4, "text+")
    printed = capsys.readouterr()
    assert "Stop." in printed.err
    expect((epochs_printed(printed.out), ["Epoch: 0 learn=nan test=0"]))


def test_the_graph_option_draws_the_two_training_curves() -> None:
    """Drawing goes through the hook the graphics install; with none, it is remembered."""
    net = network()
    fixed(net)
    net.Train(3, "graph update=1")
    drawn = [obj.ClassName() for obj, _ in hooks.DRAWN]
    expect((ROOT.gPad.GetName(), "NNtraining"),
           (drawn[0], "TMultiGraph"),
           (hooks.DRAWN[0][1], "LA"),
           (drawn[-1], "TLegend"))


def test_the_graph_option_draws_in_the_canvas_already_there() -> None:
    canvas = ROOT.TCanvas("existing", "existing")
    net = network()
    fixed(net)
    net.Train(2, "graph current +")
    expect((ROOT.gPad == canvas, True), (ROOT.gPad.GetName(), "existing"),
           (net.GetError(EDataSet.kTraining) < 1.0, True))


def test_randomize_draws_roots_own_stream_from_the_seed_it_is_given() -> None:
    """ROOT's ``Randomize`` is a ``TRandom3`` draw per synapse, then one per neuron.

    The fifteen numbers are what ``TRandom3(1234).Rndm() - 0.5`` gives there, taken from the
    6.40.04 oracle: a fixed seed therefore starts both networks from the same weights, and the
    clock's seed is what leaves ROOT's own two runs - and so this one - with different epochs.
    """
    expect_weights = [-0.30848055, -0.00233633, 0.12210877, 0.31783844, -0.06227226,
                      0.11211189, 0.28535858, 0.27135992, 0.27997581, 0.36066977,
                      -0.22740739, -0.34936303, -0.22353574, -0.30148124, 0.30187217]
    net = network()
    net.Randomize(1234)
    drawn = ([synapse.GetWeight() for synapse in net._synapses]
             + [neuron.GetWeight() for neuron in net._network])
    expect((drawn, [pytest.approx(value, abs=1e-8) for value in expect_weights]))


def test_randomize_gives_every_weight_a_start_and_a_seed_makes_it_repeatable() -> None:
    first, second, third = network(), network(), network()
    first.Randomize(1234)
    second.Randomize(1234)
    third.Randomize(4321)
    started = [item.GetWeight() for item in first._weights_of()]
    expect(
        ([item.GetWeight() for item in second._weights_of()], started),
        (all(-0.5 <= weight < 0.5 for weight in started), True),
        ([item.GetWeight() for item in third._weights_of()] == started, False),
    )


# -- what the training gives back -----------------------------------------------------


def test_the_error_of_one_entry_and_of_a_sample() -> None:
    net = network()
    fixed(net)
    sample = net.GetError(EDataSet.kTraining)
    assert sample == pytest.approx(sum(net.GetError(entry) for entry in net._training))
    assert net.GetError(0) == pytest.approx(net._event_error(0))


def test_an_error_of_a_network_with_no_samples_is_over_the_whole_tree() -> None:
    net = TMultiLayerPerceptron("x,y:3:f")
    net.SetData(small())
    fixed(net)
    assert net.GetError(EDataSet.kTest) != 0.0
    expect((TMultiLayerPerceptron("x,y:3:f").GetError(EDataSet.kTraining), 0.0))


def test_a_result_is_one_output_for_one_entry_of_the_tree() -> None:
    net = network()
    fixed(net)
    expect(
        (net.Result(0), net.Result(0, 0)),
        (net.Result(0, 7), 0.0),
        (net.Result(3), net.Result(3, 0)),
    )


def test_evaluate_gives_the_output_for_a_set_of_inputs() -> None:
    tree = small()
    net = TMultiLayerPerceptron("x,y:3:f", tree, "Entry$%2==0", "Entry$%2==1")
    fixed(net)
    tree.GetEntry(4)
    expect(
        (net.Evaluate(0, [tree.x, tree.y]), pytest.approx(net.Result(4, 0))),
        (net.Evaluate(3, [0.0, 0.0]), 0.0),
    )


def test_a_sigmoid_output_errors_by_the_binary_cross_entropy() -> None:
    tree = ROOT.TNtuple("t", "t", "x:t")
    for x, target in ((-1.0, 0.0), (1.0, 1.0), (0.5, 0.5)):
        tree.Fill(x, target)
    net = TMultiLayerPerceptron("x:2:t!", tree)
    for neuron in net._network:
        neuron.SetWeight(1e4)  # every sigmoid saturates at one
    # A target of zero against an output of one, and a target between them, are ROOT's
    # DBL_MAX; the entry with a target of one is an ordinary logarithm.
    assert net.GetError(EDataSet.kTraining) > 1e308


def test_a_sigmoid_output_of_zero_against_a_target_of_one_is_the_largest_number() -> None:
    tree = ROOT.TNtuple("t", "t", "x:t")
    tree.Fill(1.0, 1.0)
    net = TMultiLayerPerceptron("x:2:t!", tree)
    for neuron in net._network:
        neuron.SetWeight(-1e4)  # the hidden sigmoid is zero, the output's input -1e4
    expect((net.Result(0), 0.0), (net.GetError(EDataSet.kTraining) > 1e308, True))


def test_a_softmax_output_errors_by_the_one_of_c_cross_entropy() -> None:
    tree = ROOT.TNtuple("t", "t", "x:t:u")
    tree.Fill(1.0, 1.0, 0.0)
    net = TMultiLayerPerceptron("x:2:t,u!", tree)
    for synapse in net._synapses:
        synapse.SetWeight(0.0)  # both hidden neurons give one half
    net._last_layer[0].SetWeight(-1000.0)  # so this softmax underflows to zero
    net._last_layer[1].SetWeight(700.0)
    expect((net.Result(0, 0), 0.0), (net.Result(0, 1), 1.0))
    assert net.GetError(EDataSet.kTraining) > 1e308


def test_a_network_reads_the_tree_again_when_the_tree_it_reads_changes() -> None:
    net = network()
    fixed(net)
    before = net.Result(2)
    net._attached = 0  # as a chain that moved to another tree makes it
    net._current_tree = -1
    expect((net.Result(2), before), (net._tree_weight, float(net._data.GetWeight())))


# -- drawing ------------------------------------------------------------------------


def test_draw_result_draws_one_output_over_a_sample() -> None:
    net = network()
    fixed(net)
    ROOT.gDirectory.Add(ROOT.TH1D("MLP_test0", "MLP_test0", 50, 1, -1))
    net.DrawResult(0, "test")  # the histogram the directory already holds is reused
    hist = ROOT.gDirectory.Get("MLP_test0")
    expect((hist.GetEntries(), 10.0), (hist.GetName(), "MLP_test0"))


def test_draw_result_draws_the_training_sample_over_the_test_one() -> None:
    net = network()
    fixed(net)
    net.DrawResult(0, "test train")
    expect((ROOT.gDirectory.Get("MLP_train0").GetEntries(), 10.0))


def test_draw_result_compares_each_output_with_its_target() -> None:
    net = network()
    fixed(net)
    net.DrawResult(0, "traincomp")
    first = ROOT.gDirectory.Get("MLP_train0_comp")
    net.DrawResult(0, "traincomp")  # the second time reuses the histogram it made
    expect((first.GetEntries(), 10.0), (ROOT.gDirectory.Get("MLP_train0_comp") is first, True))


def test_draw_result_of_no_output_and_of_no_sample_says_so(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    fixed(net)
    net.DrawResult(9, "test")
    net.DrawResult(0, "")
    printed = capsys.readouterr().err
    assert "no such output." in printed
    assert "no dataset." in printed


def test_draw_result_without_a_test_sample_says_so(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = TMultiLayerPerceptron("x,y:3:f", small())
    fixed(net)
    net.DrawResult(0, "test")
    assert "no dataset." in capsys.readouterr().err


def test_the_network_is_drawn_as_neurons_synapses_and_labels() -> None:
    net = network()
    fixed(net)
    ROOT.TCanvas("net", "net")
    net.Draw()
    # Nine synapses, six neurons, the two inputs' names and the output's.
    kinds = [obj.ClassName() for obj, _ in hooks.DRAWN]
    expect((kinds.count("TLine"), 9), (kinds.count("TMarker"), 6), (kinds.count("TText"), 3),
           ([obj.GetTitle() for obj, _ in hooks.DRAWN if obj.ClassName() == "TText"],
            ["x", "y", "f"]))


# -- the weights on disk --------------------------------------------------------------


def test_a_weights_file_is_written_in_roots_shape() -> None:
    net = network()
    fixed(net)
    net.DumpWeights("weights.txt")
    text = Path("weights.txt").read_text().splitlines()
    expect(
        (text[0], "#input normalization"),
        (text[3], "#output normalization"),
        (text[5], "#neurons weights"),
        (text[12], "#synapses weights"),
        (len(text), 22),
    )


def test_the_weights_come_back_as_they_went_out() -> None:
    """``DumpWeights`` then ``LoadWeights`` is the same network, to the last bit."""
    net = network()
    net.Randomize(99)
    net.Train(3, "+")
    before = [net.Result(entry, 0) for entry in range(20)]
    net.DumpWeights("weights.txt")
    other = network()
    other.LoadWeights("weights.txt")
    expect(
        ([other.Result(entry, 0) for entry in range(20)], before),
        ([item.GetWeight() for item in other._weights_of()],
         [item.GetWeight() for item in net._weights_of()]),
    )


def test_the_weights_are_dumped_to_the_standard_output_when_no_file_is_named(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    fixed(net)
    net.DumpWeights("-")
    assert capsys.readouterr().out.startswith("#input normalization")


def test_a_dump_and_a_load_without_a_file_name_are_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    net = network()
    expect((net.DumpWeights(""), False), (net.LoadWeights(""), False))
    assert "Invalid file name" in capsys.readouterr().err


def test_a_load_reads_the_normalisations_as_the_floats_root_reads_them() -> None:
    """ROOT's ``LoadWeights`` reads the two numbers of a normalisation as ``Float_t``."""
    Path("weights.txt").write_text(
        "#input normalization\n0.30000000000000004 0.1\n0.2 0.3\n"
        "#output normalization\n1 0\n#neurons weights\n" + "\n".join(["0"] * 6) +
        "\n#synapses weights\n" + "\n".join(["0"] * 9) + "\n"
    )
    net = network()
    net.LoadWeights("weights.txt")
    expect((net._first_layer[0].GetNormalisation(),
            [float(np.float32(0.3)), float(np.float32(0.1))]))


# -- the exports ----------------------------------------------------------------------


def test_the_network_is_exported_as_cxx() -> None:
    net = network()
    fixed(net)
    net.Export("nn", "C++")
    header = Path("nn.h").read_text()
    source = Path("nn.cxx").read_text()
    assert "class nn { " in header
    assert "double Value(int index,double in0,double in1);" in header
    assert "double Value(int index, double* input);" in header
    assert "#include <cmath>" in source
    assert "return neuron" in source


def test_the_network_is_exported_as_fortran() -> None:
    net = network()
    fixed(net)
    net.Export("nn", "FORTRAN")
    source = Path("nn.f").read_text()
    assert "double precision function nn(x, index)" in source
    assert "synapse" in source
    assert "SIGMOID" in Path("sigmoid.f").read_text().upper()


def test_the_network_is_exported_as_python_and_gives_what_evaluate_gives() -> None:
    net = network()
    fixed(net)
    net.Export("nnExport", "PYTHON")
    namespace: dict[str, Any] = {}
    exec(Path("nnExport.py").read_text(), namespace)  # the module this test just exported
    exported = namespace["nnExport"]()
    params = [0.25, -0.5]
    expect((exported.value(0, *params), pytest.approx(net.Evaluate(0, params))))


def test_an_export_of_an_unknown_language_writes_nothing(tmp_path: Any) -> None:
    network().Export("none", "COBOL")
    expect((sorted(path.name for path in tmp_path.iterdir()), []))


def test_exporting_a_network_that_uses_an_external_formula_warns(
    capsys: pytest.CaptureFixture[str],
) -> None:
    ROOT.TFormula("mlpSigmoid", "1/(1+exp(-x))")
    ROOT.TFormula("mlpSlope", "exp(-x)/(1+exp(-x))^2")
    net = TMultiLayerPerceptron("x,y:2:f", small(), None, None, int(ENeuronType.kExternal),
                                "mlpSigmoid", "mlpSlope")
    net.Export("nn", "C++")
    assert "external function" in capsys.readouterr().err


# -- ROOT's own numbers ---------------------------------------------------------------


def trained_as_root_did() -> tuple[TMultiLayerPerceptron, dict[str, Any]]:
    """The network of ``tests/data/mlp-bfgs-6.40.json``, trained the way ROOT trained it."""
    data = json.loads(DATA.read_text())
    tree = ROOT.TNtuple("tree", "tree", "x:y:f")
    for x, y, value in zip(data["x"], data["y"], data["f"], strict=True):
        tree.Fill(x, y, value)
    net = TMultiLayerPerceptron(data["layout"], tree, data["training"], data["test"])
    norms = data["start_normalisation"]
    Path("start.txt").write_text(
        "\n".join(
            ["#input normalization", f"{norms[0][0]:.6f} {norms[0][1]:.6f}",
             f"{norms[1][0]:.6f} {norms[1][1]:.6f}", "#output normalization",
             f"{norms[2][0]:.6f} {norms[2][1]:.6f}", "#neurons weights"]
            + [f"{weight:.6f}" for weight in data["start_weights"][:6]]
            + ["#synapses weights"] + [f"{weight:.6f}" for weight in data["start_weights"][6:]]
        ) + "\n"
    )
    net.LoadWeights("start.txt")
    net.Train(data["epochs"], "text+")
    return net, data


def trained_weights(net: TMultiLayerPerceptron) -> list[float]:
    """Every number ``DumpWeights`` writes, in the order it writes them."""
    norms = ([neuron.GetNormalisation() for neuron in net._first_layer]
             + [neuron.GetNormalisation() for neuron in net._last_layer])
    return [value for pair in norms for value in pair] + [
        item.GetWeight() for item in net._weights_of()]


def test_the_default_method_trains_to_roots_weights(capsys: pytest.CaptureFixture[str]) -> None:
    """BFGS on a fixed tree, from fixed weights, gives ROOT's own network.

    ROOT writes a weight with six significant digits, so a weight agrees to half a unit in
    the sixth of them: 5e-6 of a weight of one, and of the weight of 1.55 here, 3.2e-6 - which
    is why five in the million is the comparison. The recorded epoch lines are ROOT's own.
    """
    net, data = trained_as_root_did()
    printed = capsys.readouterr().out
    wanted = [float(value) for value in data["weights_after"]]
    for index, (found, other) in enumerate(zip(trained_weights(net), wanted, strict=True)):
        assert found == pytest.approx(other, rel=5e-6), index
    assert printed.splitlines()[0] == "Training the Neural Network"
    assert printed.splitlines()[-1] == "Training done."
    assert len(epochs_printed(printed)) == data["epochs"]


def test_the_default_method_gives_roots_outputs_for_the_trained_network() -> None:
    """The outputs, at a tolerance of 1e-9: where the same network evaluated twice parts.

    The oracle prints those to seventeen digits, and the difference measured here is in the
    eleventh, from ROOT's sigmoid being a polynomial through a table of the logistic's values.
    """
    net, data = trained_as_root_did()
    for index, other in enumerate(data["results"]):
        assert net.Result(index) == pytest.approx(other, rel=1e-9), index


# -- the pieces the rest of the file reaches only through a state that is hard to make ----

def test_a_sample_is_read_from_an_event_list_or_from_a_list_of_numbers() -> None:
    tree = small()
    kept = SimpleNamespace(GetN=lambda: 3, GetEntry=lambda index: index * 2)
    net = TMultiLayerPerceptron("x,y:3:f", tree)
    net.SetTrainingDataSet(kept)
    net.SetTestDataSet([5, 7])
    expect(([int(entry) for entry in net._training], [0, 2, 4]),
           ([int(entry) for entry in net._test], [5, 7]))
    net.SetTrainingDataSet("")  # no cut at all keeps every entry
    expect((len(net._training), 20))


def test_a_weight_of_an_array_branch_is_refused_in_a_sentence_naming_what_to_do(
    tmp_path: Any,
) -> None:
    from frames import write_muons

    tree = ROOT.TFile.Open(write_muons(tmp_path / "muons.root", entries=20)).Get("Events")
    net = TMultiLayerPerceptron("nMuon:2:nMuon", tree)
    with pytest.raises(UnsupportedFeatureError, match="array branch"):
        net.SetEventWeight("Muon_pt")


def test_a_network_whose_data_is_only_set_later_reads_no_entry_before_it() -> None:
    net = TMultiLayerPerceptron("x,y:3:f")
    net.GetEntry = net._get_entry  # the private call, which a network with no data ignores
    net.GetEntry(3)
    expect((net._row, [0]))
    net.SetData(None)  # nothing to build, and nothing built
    expect((net._network, []))


def test_a_normalised_input_is_divided_by_its_own_mean_and_rms() -> None:
    tree = small()
    net = TMultiLayerPerceptron("@x,@y:2:f", tree, "Entry$%2==0", "Entry$%2==1")
    column = [float(value) for value in net._first_layer[0]._values]
    mean = sum(column) / len(column)
    rms = math.sqrt(sum(value * value for value in column) / len(column) - mean * mean)
    expect((net._first_layer[0].GetNormalisation()[1], pytest.approx(mean)),
           (net._first_layer[0].GetNormalisation()[0], pytest.approx(rms)))
    plain = TMultiLayerPerceptron("x,y:2:f", tree)
    expect((plain._first_layer[0].GetNormalisation(), [1.0, 0.0]))


def test_a_chain_that_moved_to_another_tree_takes_that_tree_s_weight() -> None:
    net = network()
    fixed(net)
    net._current_tree = -1  # as a chain that moved to its second tree leaves it
    net.Result(0)
    expect((net._current_tree, int(net._data.GetTreeNumber())),
           (net._tree_weight, float(net._data.GetWeight())))


def test_the_fallback_step_is_taken_when_a_line_search_finds_no_interval() -> None:
    for method in (ELearningMethod.kSteepestDescent, ELearningMethod.kRibierePolak,
                   ELearningMethod.kFletcherReeves):
        net = network()
        fixed(net)
        net._prepare()
        net._line_search = lambda: True
        step = net._steps()[method]
        step(0)  # a reset epoch, which leaves a direction the next one can follow
        before = [item.GetWeight() for item in net._weights_of()]
        step(3)
        # The batch step moves every weight once, by the summed derivative's own step.
        assert [item.GetWeight() for item in net._weights_of()] != before, method


def test_a_second_line_search_that_succeeds_leaves_the_epoch_running() -> None:
    net = network()
    fixed(net)
    net._prepare()
    answers = iter([True, False])
    net._line_search = lambda: next(answers)
    expect((net._step_bfgs(0), False))


def test_bfgs_follows_its_hessian_once_gamma_and_delta_have_a_product() -> None:
    net = network()
    fixed(net)
    net._prepare()
    identity = np.eye(15)
    net._step_bfgs(0)  # the first epoch is a reset, which leaves an identity Hessian
    net._step_bfgs(1)  # the second updates that estimate from gamma and delta
    expect((net._bfgsh.shape, (15, 15)), (bool(np.allclose(net._bfgsh, identity)), False))


def test_a_training_sample_of_no_entries_sums_no_derivative() -> None:
    net = network()
    fixed(net)
    net.SetTrainingDataSet("Entry$<0")  # a cut that keeps nothing
    net.ComputeDEDw()
    expect((len(net._training), 0), (net._accumulated(), [0.0] * 15))


def test_an_error_of_an_output_layer_that_is_not_there_is_zero() -> None:
    net = TMultiLayerPerceptron("x,y:3:f", small())
    fixed(net)
    net._last_layer = []
    expect((net.GetError(0), 0.0))


def test_the_binary_cross_entropy_of_a_target_between_the_two_ends() -> None:
    tree = ROOT.TNtuple("t", "t", "x:t")
    tree.Fill(0.0, 0.5)
    net = TMultiLayerPerceptron("x:2:t!", tree)
    fixed(net, start=0.0, step=0.0)  # a hidden value of 0.5, an output of 0.5
    target = net._last_layer[0].GetTarget()
    output = net._last_layer[0].GetValue()
    expect((target, 0.5), (output, pytest.approx(0.5)),
           (net.GetError(EDataSet.kTraining),
            pytest.approx(-0.5 * math.log(output / 0.5) - 0.5 * math.log(
                (1 - output) / 0.5))))


def test_draw_result_with_nocanv_draws_in_the_canvas_already_there() -> None:
    ROOT.TCanvas("existing", "existing")
    net = network()
    fixed(net)
    net.DrawResult(0, "test nocanv")
    expect((ROOT.gPad.GetName(), "existing"),
           (ROOT.gDirectory.Get("MLP_test0").GetEntries(), 10.0))


def test_the_network_is_drawn_past_a_layer_whose_synapses_run_out() -> None:
    """A layout with more synapses drawn than built still draws every neuron."""
    net = TMultiLayerPerceptron("x,y:2:1:f", small())
    net._synapses = net._synapses[:3]  # fewer than the drawing walks over
    net.Draw()
    kinds = [obj.ClassName() for obj, _ in hooks.DRAWN]
    expect((kinds.count("TLine"), 7), (kinds.count("TMarker"), 6))


def test_a_tanh_network_is_exported_with_its_own_activation() -> None:
    net = TMultiLayerPerceptron("x,y:2:f", small(), None, None, int(ENeuronType.kTanh))
    fixed(net)
    net.Export("tanh_nn", "C++")
    net.Export("tanh_nn", "FORTRAN")
    net.Export("tanh_nn", "PYTHON")
    expect((Path("tanh_nn.cxx").read_text().count("tanh(input)"), 2),
           (Path("tanh_nn.f").read_text().count("tanh(neuron"), 2),
           (Path("tanh_nn.py").read_text().count("tanh(input)"), 2))


def test_a_gaussian_network_is_exported_with_its_own_activation() -> None:
    net = TMultiLayerPerceptron("x,y:2:f", small(), None, None, int(ENeuronType.kGauss))
    fixed(net)
    net.Export("gauss_nn", "C++")
    net.Export("gauss_nn", "FORTRAN")
    net.Export("gauss_nn", "PYTHON")
    expect((Path("gauss_nn.cxx").read_text().count("exp(-input*input)"), 2),
           (Path("gauss_nn.f").read_text().count("exp(-neuron"), 2),
           (Path("gauss_nn.py").read_text().count("exp(-input*input)"), 2))


def test_a_softmax_output_layer_is_exported_over_its_whole_layer() -> None:
    net = TMultiLayerPerceptron("x,y:2:f,u!", small(), None, None)
    fixed(net)
    net.Export("soft_nn", "C++")
    net.Export("soft_nn", "FORTRAN")
    net.Export("soft_nn", "PYTHON")
    expect((Path("soft_nn.cxx").read_text().count("exp(input) / ("), 2),
           (Path("soft_nn.f").read_text().count("div = exp(neuron"), 2),
           (Path("soft_nn.py").read_text().count("exp(input) / ("), 2))


def test_a_neuron_that_is_off_is_exported_as_the_zero_it_gives() -> None:
    net = TMultiLayerPerceptron("x,y:2:f", small(), None, None, int(ENeuronType.kOff))
    fixed(net)
    net.Export("off_nn", "C++")
    net.Export("off_nn", "PYTHON")
    expect((Path("off_nn.cxx").read_text().count("(0.0 * "), 2),
           (Path("off_nn.py").read_text().count("return 0."), 3))


def test_a_network_of_no_arguments_at_all_holds_nothing() -> None:
    net = TMultiLayerPerceptron()
    expect((net.GetStructure(), ""), (net._data, None), (net._network, []))


def test_a_training_sample_of_no_entries_takes_the_whole_tree_to_sum() -> None:
    """ROOT sums over the tree when no training list was ever made."""
    net = TMultiLayerPerceptron("x,y:3:f", small())
    fixed(net)
    net.ComputeDEDw()
    expect((net._training, None), (net._accumulated() != [0.0] * 15, True))


def test_the_graph_option_updates_every_step_it_is_asked_to() -> None:
    """An epoch that is not due is recorded on the curves and not redrawn."""
    net = network()
    fixed(net)
    net.Train(3, "graph update=2")  # epochs 0 and 2 are drawn, epoch 1 is only recorded
    expect(([obj.ClassName() for obj, _ in hooks.DRAWN].count("TMultiGraph"), 1),
           (ROOT.gPad.GetName(), "NNtraining"))
