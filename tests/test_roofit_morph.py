"""``RooIntegralMorph``: the density between two densities as alpha moves from 0 to 1.

The numbers are ROOT 6.40.04's: the first density at 1, the second at 0, and
between them a peak that has moved, not a sum of two.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT


@pytest.fixture
def morph():
    x = ROOT.RooRealVar("x", "x", -10.0, 10.0)
    first_mean = ROOT.RooRealVar("m1", "m1", 0.0)
    first_sigma = ROOT.RooRealVar("s1", "s1", 1.0, 0.1, 5.0)
    second_mean = ROOT.RooRealVar("m2", "m2", 2.0)
    second_sigma = ROOT.RooRealVar("s2", "s2", 0.5, 0.1, 5.0)
    first = ROOT.RooGaussian("g1", "g1", x, first_mean, first_sigma)
    second = ROOT.RooGaussian("g2", "g2", x, second_mean, second_sigma)
    alpha = ROOT.RooRealVar("alpha", "alpha", 0.0, 1.0)
    alpha.setBins(50, "cache")
    morphed = ROOT.RooIntegralMorph("lmorph", "lmorph", first, second, x, alpha)
    return x, alpha, morphed


#: ROOT's normalised values at ``x`` of 0.5 and 1.5, for each ``alpha``.
MORPHED = {
    0.0: [0.00958745759530454, 0.500812602562088],
    0.25: [0.177398077254672, 0.638307648642292],
    1.0: [0.351716820176353, 0.129519739559359],
}


def _values(morphed, x):
    found = []
    for point in (0.5, 1.5):
        x.setVal(point)
        found.append(morphed.getVal(ROOT.RooArgSet(x)))
    return found


@pytest.mark.parametrize("where", MORPHED)
def test_alpha_at_zero_is_the_second_density_and_at_one_the_first(morph, where):
    x, alpha, morphed = morph
    alpha.setVal(where)
    assert _values(morphed, x) == pytest.approx(MORPHED[where], rel=1e-8)


def test_the_shapes_of_every_bin_of_alpha_are_kept_when_asked(morph, capsys):
    x, alpha, morphed = morph
    assert "g1/g2" in repr(morphed)
    morphed.setCacheAlpha(True)
    alpha.setVal(0.25)
    assert _values(morphed, x) == pytest.approx(MORPHED[0.25], rel=1e-8)
    assert "filling multi-dimensional cache" + "." * 50 in capsys.readouterr().out
