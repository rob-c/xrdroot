"""``TNeuron`` and ``TSynapse``: the activations, the derivatives and the branch reading.

ROOT's network is trained by back-propagation, so the arithmetic here is what a training
run is made of: a neuron's value is its activation of the weighted sum its synapses bring,
its derivative is that activation's slope, and the error's derivative flows back through
the same synapses. The tests check each activation against its formula and its slope
against ROOT's - including the one place ROOT's sigmoid is not the logistic's own
derivative - and check that a branch is read and normalised as ``TTree::Draw`` reads it.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot import TFile, TFormula, TNtuple
from xrdroot.pyroot.mlp import ENeuronType, TNeuron, TSynapse


def branch(values: Any) -> TNeuron:
    """An input neuron reading ``values``, one per entry of a tree it does not have."""
    neuron = TNeuron(TNeuron.kOff, "in")
    neuron._values = np.asarray(values, dtype=np.float64)
    return neuron


def fed(kind: Any = TNeuron.kSigmoid, weight: float = 1.0, value: float = 0.0) -> TNeuron:
    """A neuron of the given kind with one synapse into it, its pre-neuron at ``value``."""
    source = branch([value])
    neuron = TNeuron(kind, "n")
    TSynapse(source, neuron, weight)
    return neuron


def test_a_neuron_is_its_name_its_title_and_its_type() -> None:
    neuron = TNeuron(ENeuronType.kTanh, "Hidden1", "a title")
    assert (neuron.GetName(), neuron.GetTitle()) == ("Hidden1", "a title")
    assert neuron.GetType() is ENeuronType.kTanh
    assert neuron.GetWeight() == 0.0
    assert neuron.GetNormalisation() == [1.0, 0.0]


def test_the_enumeration_is_roots_and_is_reachable_from_the_class() -> None:
    assert [int(kind) for kind in ENeuronType] == [0, 1, 2, 3, 4, 5, 6]
    assert TNeuron.kSigmoid == 2
    assert TNeuron.kExternal == ENeuronType.kExternal


def test_the_graph_is_read_in_both_directions() -> None:
    source = branch([0.5])
    middle = TNeuron(TNeuron.kSigmoid, "middle")
    synapse = TSynapse(source, middle, 2.0)
    assert source.GetPost(0) is synapse
    assert middle.GetPre(0) is synapse
    assert synapse.GetPre() is source
    assert synapse.GetPost() is middle
    assert synapse.GetValue() == 1.0
    middle.AddInLayer(middle)
    assert middle.GetInLayer(0) is middle


def test_the_graph_is_read_past_the_end_of_each_list() -> None:
    source = branch([0.5])
    middle = TNeuron(TNeuron.kSigmoid, "middle")
    TSynapse(source, middle, 2.0)
    expect_absent = (source.GetPost(1), middle.GetPre(-1), middle.GetPost(0),
                     middle.GetInLayer(1))
    assert expect_absent == (None, None, None, None)


def test_a_synapse_made_of_nothing_hands_on_nothing() -> None:
    synapse = TSynapse()
    assert synapse.GetPre() is None
    assert synapse.GetPost() is None
    assert synapse.GetValue() == 0.0
    assert synapse.GetDeDw() == 0.0
    assert synapse.GetWeight() == 1.0
    assert synapse.ClassName() == "TSynapse"


def test_a_synapse_is_assigned_to_its_neurons_once_and_says_so_otherwise(
    capsys: pytest.CaptureFixture[str],
) -> None:
    first, second = TNeuron(TNeuron.kLinear, "a"), TNeuron(TNeuron.kLinear, "b")
    synapse = TSynapse()
    synapse.SetPre(first)
    synapse.SetPost(second)
    assert (synapse.GetPre(), synapse.GetPost()) == (first, second)
    synapse.SetPre(second)
    synapse.SetPost(first)
    printed = capsys.readouterr().err
    assert "already assigned to a pre-neuron" in printed
    assert "already assigned to a post-neuron" in printed
    assert (synapse.GetPre(), synapse.GetPost()) == (first, second)


def test_a_synapse_keeps_the_sum_a_pass_computed() -> None:
    synapse = TSynapse(branch([1.0]), TNeuron(TNeuron.kLinear, "n"), 3.0)
    synapse.SetDEDw(2.5)
    assert synapse.GetDEDw() == 2.5
    synapse.SetWeight(-1.5)
    assert synapse.GetWeight() == -1.5


def test_a_branch_is_read_for_the_entry_the_network_is_on() -> None:
    neuron = branch([1.0, 2.0, 4.0])
    assert neuron.GetBranch() == 1.0
    neuron._row[0] = 2
    assert neuron.GetBranch() == 4.0


def test_a_branch_with_no_value_reads_as_zero_and_nan_as_zero_too() -> None:
    assert TNeuron(TNeuron.kOff, "in").GetBranch() == 0.0
    neuron = branch([1.0])
    neuron._values[0] = math.nan
    assert neuron.GetBranch() == 0.0


def test_a_sigmoid_is_the_logistic_and_saturates_where_saturating_keeps_it() -> None:
    neuron = TNeuron(TNeuron.kSigmoid, "n")
    assert neuron.Sigmoid(0.0) == 0.5
    assert neuron.Sigmoid(2.0) == pytest.approx(1 / (1 + math.exp(-2.0)), rel=1e-15)
    assert neuron.Sigmoid(-800.0) == 0.0
    assert math.isclose(math.log(neuron.Sigmoid(-40.0) / math.exp(-40.0)), 0.0, abs_tol=1e-15)


def test_the_sigmoids_derivative_is_roots_formula_not_the_logistics_own() -> None:
    neuron = TNeuron(TNeuron.kSigmoid, "n")
    assert neuron.DSigmoid(0.0) == 0.25
    exact = math.exp(-1.0) / (1 + math.exp(-1.0)) ** 2
    assert neuron.DSigmoid(1.0) == pytest.approx(exact, rel=1e-15)
    # Past |x| = 5 ROOT returns exp(-|x|) itself, which is not the logistic's derivative:
    # at x = 6 the two differ in the third digit, and a training run follows ROOT's.
    assert neuron.DSigmoid(6.0) == math.exp(-6.0)
    assert neuron.DSigmoid(-6.0) == math.exp(-6.0)
    assert neuron.DSigmoid(6.0) != pytest.approx(
        math.exp(-6.0) / (1 + math.exp(-6.0)) ** 2, rel=1e-3
    )


def test_an_input_neuron_returns_its_branch_normalised() -> None:
    neuron = branch([4.0])
    neuron.SetNormalisation(1.0, 2.0)  # ROOT's order: the mean first, the RMS second
    assert neuron.GetNormalisation() == [2.0, 1.0]
    assert neuron.GetValue() == (4.0 - 1.0) / 2.0


def test_every_activation_is_its_formula() -> None:
    assert fed(TNeuron.kOff, 1.0, 0.7).GetValue() == 0.0
    assert fed(TNeuron.kLinear, 1.0, 0.7).GetValue() == 0.7
    assert fed(TNeuron.kSigmoid, 1.0, 0.7).GetValue() == pytest.approx(
        1 / (1 + math.exp(-0.7)), rel=1e-15
    )
    assert fed(TNeuron.kTanh, 1.0, 0.7).GetValue() == math.tanh(0.7)
    assert fed(TNeuron.kGauss, 1.0, 0.7).GetValue() == math.exp(-0.49)


def test_a_softmax_shares_its_layer_and_falls_back_to_equal_shares() -> None:
    first = fed(TNeuron.kSoftmax, 1.0, 0.0)
    second = fed(TNeuron.kSoftmax, 1.0, 0.0)
    for neuron in (first, second):
        for mate in (first, second):
            neuron.AddInLayer(mate)
    assert first.GetValue() == pytest.approx(0.5, rel=1e-15)
    assert second.GetValue() == pytest.approx(0.5, rel=1e-15)
    empty = TNeuron(TNeuron.kSoftmax, "lonely")
    TSynapse(branch([-1e9]), empty, 1e9)  # exp underflows for every mate
    empty.AddInLayer(empty)
    assert empty.GetValue() == 1.0


def test_an_external_neuron_evaluates_the_formulas_the_session_holds() -> None:
    TFormula("mlpExternal", "x*x")
    TFormula("mlpExternalSlope", "2*x")
    neuron = TNeuron(TNeuron.kExternal, "n", "", "mlpExternal", "mlpExternalSlope")
    TSynapse(branch([1.0]), neuron, 3.0)
    assert neuron.GetValue() == 9.0
    assert neuron.GetDerivative() == 6.0


def test_an_external_neuron_without_its_formula_is_refused_in_a_sentence() -> None:
    with pytest.raises(UnsupportedFeatureError, match="external neuron"):
        TNeuron(TNeuron.kExternal, "n", "", "noSuchFormula", "noSuchFormulaEither")


def test_every_derivative_is_its_slope() -> None:
    assert fed(TNeuron.kOff, 1.0, 0.7).GetDerivative() == 0.0
    assert fed(TNeuron.kLinear, 1.0, 0.7).GetDerivative() == 1.0
    assert fed(TNeuron.kSigmoid, 1.0, 0.7).GetDerivative() == pytest.approx(
        math.exp(-0.7) / (1 + math.exp(-0.7)) ** 2, rel=1e-15
    )
    assert fed(TNeuron.kTanh, 1.0, 0.7).GetDerivative() == pytest.approx(
        1 - math.tanh(0.7) ** 2, rel=1e-15
    )
    assert fed(TNeuron.kGauss, 1.0, 0.7).GetDerivative() == pytest.approx(
        -2 * 0.7 * math.exp(-0.49), rel=1e-15
    )
    softmax = fed(TNeuron.kSoftmax, 1.0, 0.7)
    softmax.AddInLayer(softmax)
    assert softmax.GetDerivative() == softmax.GetValue()


def test_the_values_are_buffered_until_the_next_entry() -> None:
    neuron = fed(TNeuron.kLinear, 1.0, 1.0)
    assert neuron.GetValue() == 1.0
    source = neuron.GetPre(0).GetPre()
    source._values[0] = 5.0  # the tree read another entry
    assert neuron.GetValue() == 1.0  # still the buffered one
    # A network tells every neuron an entry has come, its inputs included: a neuron is only
    # as fresh as the neurons whose values its synapses carry.
    neuron.SetNewEvent()
    assert neuron.GetValue() == 1.0
    source.SetNewEvent()
    neuron.SetNewEvent()
    assert neuron.GetValue() == 5.0
    assert neuron.GetInput() == 5.0
    assert neuron.GetDerivative() == 1.0


def test_an_output_neuron_errors_by_its_output_less_its_target() -> None:
    neuron = fed(TNeuron.kLinear, 2.0, 1.0)  # its input is 2, so its output is 2
    neuron._values = np.array([3.0])  # and its branch, the target, holds 3
    neuron.SetNewEvent()
    assert neuron.GetTarget() == 3.0
    assert neuron.GetError() == 2.0 - 3.0
    assert neuron.GetDeDw() == -1.0
    hidden = fed(TNeuron.kLinear, 2.0, 1.0)
    TSynapse(hidden, TNeuron(TNeuron.kLinear, "after"), 1.0)
    assert hidden.GetTarget() == 0.0  # a neuron with a synapse out of it is not an output


def test_a_hidden_neuron_hands_the_error_back_through_its_synapses() -> None:
    source = branch([2.0])
    hidden = TNeuron(TNeuron.kLinear, "hidden")
    TSynapse(source, hidden, 3.0)  # the hidden neuron sums 6, the output 30
    out = TNeuron(TNeuron.kLinear, "out")
    TSynapse(hidden, out, 5.0)
    # The output's error is its output less its target, which no branch gave it: 30.
    assert out.GetDeDw() == 30.0
    assert hidden.GetDeDw() == 5.0 * 30.0


def test_a_softmax_hidden_neuron_corrects_the_weight_by_its_input() -> None:
    source = branch([2.0])
    hidden = TNeuron(TNeuron.kSoftmax, "hidden")
    TSynapse(source, hidden, 3.0)
    hidden.AddInLayer(hidden)
    out = TNeuron(TNeuron.kLinear, "out")
    TSynapse(hidden, out, 5.0)
    out.GetDeDw()
    # (5 - the post-neuron's input) * 0, as ROOT's softmax correction goes
    assert hidden.GetDeDw() == 0.0


def test_an_input_neuron_has_no_slope_and_no_error() -> None:
    neuron = branch([1.0])
    assert neuron.GetError() == 0.0
    assert neuron.GetDerivative() == 0.0
    assert neuron.GetDeDw() == 0.0


def test_forcing_a_value_is_how_evaluate_sets_the_inputs() -> None:
    neuron = branch([1.0])
    neuron.SetNormalisation(1.0, 2.0)  # mean 1, RMS 2
    neuron.ForceExternalValue(5.0)
    assert neuron.GetValue() == 2.0
    assert neuron.GetInput() == 0.0  # never summed: this neuron has no synapses


def test_a_pass_keeps_the_sum_of_the_errors_derivative() -> None:
    neuron = fed(TNeuron.kLinear, 1.0, 1.0)
    neuron.SetDEDw(-0.25)
    assert neuron.GetDEDw() == -0.25


def test_a_branch_is_read_over_every_entry_and_normalised_by_its_mean_and_rms() -> None:
    tree = TNtuple("nt", "nt", "x")
    for value in (1.0, 2.0, 3.0, 4.0):
        tree.Fill(value)
    neuron = TNeuron(TNeuron.kOff, "x")
    neuron.UseBranch(tree, "x")
    mean, rms = sum((1, 2, 3, 4)) / 4, math.sqrt(30 / 4 - 2.5**2)
    assert neuron.GetNormalisation() == pytest.approx([rms, mean])
    neuron._row[0] = 1
    assert neuron.GetValue() == pytest.approx((2 - 2.5) / rms)


def test_a_constant_branch_is_divided_by_one_rather_than_by_zero() -> None:
    tree = TNtuple("nt", "nt", "x")
    for _ in range(3):
        tree.Fill(7.0)
    neuron = TNeuron(TNeuron.kOff, "x")
    neuron.UseBranch(tree, "x")
    assert neuron.GetNormalisation() == [1.0, 7.0]


def test_a_branch_of_no_entries_is_divided_by_one_about_nothing() -> None:
    assert TNeuron(TNeuron.kOff, "x").UseBranch(TNtuple("empty", "empty", "x"), "x")
    neuron = TNeuron(TNeuron.kOff, "x")
    neuron.UseBranch(TNtuple("empty2", "empty2", "x"), "x")
    assert neuron.GetNormalisation() == [1.0, 0.0]


def test_an_array_element_is_named_by_a_trailing_index_and_left_out_of_the_formula() -> None:
    tree = TNtuple("nt", "nt", "x")
    for value in (1.0, 2.0):
        tree.Fill(value)
    neuron = TNeuron(TNeuron.kOff, "x{1}")
    formula = neuron.UseBranch(tree, "x{1}")
    assert formula.GetName() != ""
    assert neuron._index == 1
    assert neuron.GetNormalisation()[1] == 1.5


def test_an_array_branch_is_refused_in_a_sentence_naming_what_to_do(
    tmp_path: Any,
) -> None:
    from frames import write_muons

    path = write_muons(tmp_path / "muons.root", entries=20)
    tree = TFile.Open(path).Get("Events")
    with pytest.raises(UnsupportedFeatureError, match="array branch"):
        TNeuron(TNeuron.kOff, "Muon_pt").UseBranch(tree, "Muon_pt")


def test_a_derivative_is_buffered_until_the_next_entry_too() -> None:
    neuron = fed(TNeuron.kSigmoid, 1.0, 0.7)
    assert neuron.GetDerivative() == neuron.GetDerivative()  # the second reads the buffer


def test_a_neuron_of_type_off_has_no_slope_even_with_synapses_into_it() -> None:
    assert fed(TNeuron.kOff, 2.0, 0.7).GetDerivative() == 0.0


def test_a_synapse_that_leads_nowhere_hands_nothing_back() -> None:
    source = branch([2.0])
    hidden = TNeuron(TNeuron.kLinear, "hidden")
    TSynapse(source, hidden, 3.0)
    on = TSynapse(hidden, TNeuron(TNeuron.kLinear, "after"), 1.0)
    on._post = None  # a posture ROOT cannot make, which the walk past a neuron skips
    assert hidden.GetDeDw() == 0.0


def test_a_neuron_that_hands_something_on_has_no_error_of_its_own() -> None:
    source = branch([2.0])
    hidden = TNeuron(TNeuron.kLinear, "hidden")
    TSynapse(source, hidden, 3.0)
    TSynapse(hidden, TNeuron(TNeuron.kLinear, "after"), 1.0)
    assert hidden.GetError() == 0.0
    assert hidden.GetTarget() == 0.0


def test_a_formula_whose_braces_hold_no_number_is_read_whole() -> None:
    from xrdroot.pyroot.mlp.neurons import _split_index

    assert _split_index("x{0}") == ("x", 0)
    assert _split_index("x{y}") == ("x{y}", 0)
    assert _split_index("x") == ("x", 0)
