"""Draws rounded as the machine's build of ROOT rounds them: fused on arm64, apart elsewhere."""

from __future__ import annotations

import pytest

from pyrandom import MersenneTwister, contraction

#: ``Gaus(0, 1)`` from ROOT 6.40.04's ``TRandom3(4357)`` on an arm64 Mac, which fuses.
GAUS_FUSED = [0.9989327176093982, -0.43476438941434026, 0.7817962561955081]
#: The same draws with each multiply and add rounded apart, as an x86-64 build gives them.
GAUS_SEPARATE = [0.9989327176093981, -0.43476438941434026, 0.7817962561955079]


def test_only_arm64_under_either_name_contracts():
    assert contraction.contracts("arm64") and contraction.contracts("aarch64")
    assert not contraction.contracts("x86_64")


@pytest.mark.parametrize(("fuses", "expected"), [(True, GAUS_FUSED), (False, GAUS_SEPARATE)])
def test_gaus_is_fused_where_the_machine_fuses(monkeypatch, fuses, expected):
    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    drawn = MersenneTwister(4357)
    assert [drawn.gaus(0.0, 1.0) for _ in range(3)] == expected
    assert MersenneTwister(4357).gaus(0.0, 1.0, n=3).tolist() == expected


def test_arrays_and_numbers_are_fused_alike():
    assert contraction.fma(0.1, 10.0, -1.0) == 5.551115123125783e-17
    assert contraction.fma([0.1], 10.0, -1.0).tolist() == [5.551115123125783e-17]
