"""The layers of a perceptron, and the activations of a deep network's."""

from __future__ import annotations

import numpy as np

from xrdroot.tmva.methods.mlp import layer_sizes
from xrdroot.tmva.networks import activate


def test_the_activations_are_tmvas_functions_of_their_input():
    x = np.array([-2.0, 0.5])
    assert list(activate("symmrelu", x)) == [2.0, 0.5]
    assert list(activate("softsign", x)) == [-2.0 / 3.0, 0.5 / 1.5]
    assert np.allclose(activate("gauss", x), np.exp(-x * x))
    assert list(activate("linear", x)) == [-2.0, 0.5]


def test_the_mlps_layers_are_counted_in_the_number_of_variables():
    assert layer_sizes("N+5, ,N,3,n", 4, 1) == [4, 9, 4, 3, 4, 1]
