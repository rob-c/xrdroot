"""The two maths layers ROOT splits into ``MathCore``/``MathMore``, under both spellings.

The British modules are the project's own names for the layers; the American ones re-export the
same functions, so a caller who writes ROOT's spelling gets the same objects. The values are
checked against what ROOT 6.40.04 prints for them (``~/.local/root-oracle``).
"""

from __future__ import annotations

import math

import pytest

from xrdroot import mathcore, mathmore, maths, mathscore, mathsmore


def test_the_two_layers_carry_their_spellings():
    assert maths.MathsCore is mathscore
    assert maths.MathCore is mathcore
    assert maths.MathsMore is mathsmore
    assert maths.MathMore is mathmore
    assert mathcore.erf is mathscore.erf
    assert mathmore.lambert_W0 is mathsmore.lambert_W0
    assert mathcore.__all__ == mathscore.__all__
    assert mathmore.__all__ == mathsmore.__all__


def test_the_mathscore_layer_is_the_free_functions_root_declares():
    assert mathscore.Pi() == pytest.approx(math.pi)
    assert mathscore.erf(0.5) == pytest.approx(0.5204998778130465)
    assert mathscore.landau_pdf(0.0) == pytest.approx(0.1788541609, abs=1e-9)
    assert mathscore.rootmath.erf is mathscore.erf
    assert len(mathscore.__all__) > 70


def test_the_complete_elliptic_integrals_match_root():
    # ROOT: comp_ellint_1(0.5) = 1.6857503548125963, comp_ellint_2(0.5) = 1.4674622093394274.
    assert mathsmore.comp_ellint_1(0.5) == pytest.approx(1.6857503548125963, abs=1e-15)
    assert mathsmore.comp_ellint_2(0.5) == pytest.approx(1.4674622093394274, abs=1e-15)
    assert mathmore.comp_ellint_1(-0.5) == pytest.approx(mathsmore.comp_ellint_1(0.5))
    with pytest.raises(ValueError, match=r"needs \|k\| <= 1"):
        mathsmore.comp_ellint_1(1.5)
    with pytest.raises(ValueError, match=r"needs \|k\| <= 1"):
        mathsmore.comp_ellint_2(-2.0)


def test_the_incomplete_elliptic_integrals_match_root():
    # ROOT: ellint_1(0.5, 0.7) = 0.71362050286777778, ellint_2(0.5, 0.7) = 0.68682918035227036.
    assert mathsmore.ellint_1(0.5, 0.7) == pytest.approx(0.71362050286777778, abs=1e-15)
    assert mathsmore.ellint_2(0.5, 0.7) == pytest.approx(0.68682918035227036, abs=1e-15)
    # A quarter turn is the complete integral, which the two agree on.
    assert mathsmore.ellint_1(0.5, 0.5 * math.pi) == pytest.approx(mathsmore.comp_ellint_1(0.5),
                                                                   rel=1e-15)  # fmt: skip
    assert mathsmore.ellint_2(0.5, 0.5 * math.pi) == pytest.approx(mathsmore.comp_ellint_2(0.5),
                                                                   rel=1e-15)  # fmt: skip
    with pytest.raises(ValueError, match=r"needs \|k\| <= 1"):
        mathsmore.ellint_1(1.5, 0.5)
    with pytest.raises(ValueError, match=r"needs \|k\| <= 1"):
        mathsmore.ellint_2(2.0, 0.5)


def test_the_zeta_function_matches_root():
    # ROOT: riemann_zeta(3) = 1.2020569031595945.
    assert mathsmore.riemann_zeta(3.0) == pytest.approx(1.2020569031595945, abs=1e-15)
    assert mathsmore.riemann_zeta(2.0) == pytest.approx(math.pi ** 2 / 6, abs=1e-12)
    with pytest.raises(ValueError, match="for s > 1"):
        mathsmore.riemann_zeta(1.0)


def test_the_exponential_integral_is_ei_and_matches_root():
    # ROOT: expint(1) = Ei(1) = 1.8951178163559366, and Ei is not E1.
    assert mathsmore.expint(1.0) == pytest.approx(1.8951178163559366, abs=1e-14)
    assert mathsmore.expint(0.0) == -math.inf
    # Ei of a negative argument is the negative of Ei of its magnitude, which is what the
    # series gives once the logarithm takes the absolute value.
    assert mathsmore.expint(-1.0) == pytest.approx(-0.21938393439552029, abs=1e-14)
    # Above 40 the asymptotic series takes over, which is where GSL switches.
    # ROOT: expint(50) = 1.058563689713169e+20, where the asymptotic series takes over.
    assert mathsmore.expint(50.0) == pytest.approx(1.058563689713169e20, rel=1e-15)


def test_lambert_s_w_matches_root_and_refuses_the_wrong_domain():
    # ROOT: lambert_W0(1) = 0.56714329040978384.
    assert mathsmore.lambert_W0(1.0) == pytest.approx(0.56714329040978384, abs=1e-15)
    assert mathsmore.lambert_W0(0.0) == 0.0
    # The principal branch is real down to -1/e, and the negative branch is solved there.
    # ROOT: lambert_W0(-0.2) = -0.25917110181907377.
    assert mathsmore.lambert_W0(-0.2) == pytest.approx(-0.25917110181907377, abs=1e-15)
    with pytest.raises(ValueError, match="not real below"):
        mathsmore.lambert_W0(-1.0)
