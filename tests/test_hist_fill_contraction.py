"""A fill's running sums as ROOT's compiled ``+=`` adds them: fused on a machine that fuses.

``fTsumwx2 += w*x*x`` is one fused multiply-add on arm64 - the product ``w*x`` times
``x``, added to the sum with one rounding - and so are ``fTsumw2``, ``fTsumwx``, the
cross moments, a weighted bin's ``fSumw2`` and a profile's sums of squares. ROOT 6.40.04
on an arm64 Mac fills ``hpx`` of tree201 with exactly these sums; where nothing fuses,
every product is rounded before it is added. An entry at a time and an array at a time
must leave the same doubles either way.
"""

from __future__ import annotations

import copy

import numpy as np
import pytest

from xrdroot import Histogram
from xrdroot.cppstd import contraction
from xrdroot.profile import Profile

RNG = np.random.default_rng(17)
X, Y = RNG.standard_normal(2000), RNG.standard_normal(2000)
W = RNG.uniform(0.5, 1.5, 2000)


def _loop(total: float, heads, lasts) -> float:
    for head, last in zip(heads, lasts, strict=True):
        total = contraction.fmuladd(float(head), float(last), total)
    return total


def _moments(histogram):
    return {name: float(home[name]) for name, home in histogram._moment_homes().items()}


@pytest.mark.parametrize("fuses", [True, False])
def test_the_moments_are_the_compiled_loops_whichever_way_they_are_filled(monkeypatch, fuses):
    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    one = Histogram.book("h", (40, -4.0, 4.0), (40, -4.0, 4.0))
    many = copy.deepcopy(one)
    for x, y, w in zip(X, Y, W, strict=True):
        one.fill_one([float(x), float(y)], float(w))
    many.fill(X, Y, weight=W)
    found = _moments(one)
    assert found == _moments(many)
    assert found["fTsumw2"] == _loop(0.0, W, W)
    assert found["fTsumwx2"] == _loop(0.0, W * X, X)
    assert found["fTsumwxy"] == _loop(0.0, W * X, Y)
    assert one.variances(flow=True).tolist() == many.variances(flow=True).tolist()


def test_on_a_fusing_machine_the_sums_of_squares_are_not_the_separately_rounded_ones(
    monkeypatch,
):
    monkeypatch.setattr(contraction, "CONTRACTS", True)
    filled = Histogram.book("h", (100, -4.0, 4.0))
    for x in X[:11]:  # the eleventh square is the first whose two roundings part
        filled.fill_one([float(x)], 1.0)
    separate = 0.0
    for x in X[:11]:
        separate += float(x) * float(x)
    assert _moments(filled)["fTsumwx2"] == _loop(0.0, X[:11], X[:11]) != separate


@pytest.mark.parametrize("fuses", [True, False])
def test_a_profiles_sums_of_squares_are_the_compiled_loops(monkeypatch, fuses):
    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    one = Profile.book("p", (20, -4.0, 4.0))
    many = copy.deepcopy(one)
    for x, y, w in zip(X, Y, W, strict=True):
        one.fill_one([float(x), float(y)], float(w))
    many.fill(X, Y, weight=W)
    assert _moments(one) == _moments(many)
    assert one._value_squares().tolist() == many._value_squares().tolist()
    assert _moments(one)["fTsumwy2"] == _loop(0.0, W * Y, Y)


@pytest.mark.parametrize("fuses", [True, False])
def test_the_spread_is_the_mean_square_less_the_squared_mean_in_one_multiply_add(
    monkeypatch, fuses
):
    """``GetStdDev``: ``stats[3]/stats[0] - x*x``, fused where ROOT's compiler fuses it."""
    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    filled = Histogram.book("h", (100, -4.0, 4.0))
    filled.fill(X)
    sums = _moments(filled)
    mean = sums["fTsumwx"] / sums["fTsumw"]
    expected = contraction.fmuladd(-mean, mean, sums["fTsumwx2"] / sums["fTsumw"])
    assert filled.std() == np.sqrt(abs(expected))
