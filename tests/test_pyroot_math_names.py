"""``ROOT::Math``'s scalar functions: every name the MathCore headers declare, pinned.

``Math/PdfFuncMathCore.h``, ``ProbFuncMathCore.h``, ``QuantFuncMathCore.h`` and
``SpecFuncMathCore.h`` declare 130 free functions between them, and a macro may call any of
them. The numbers below are what the ROOT 6.40.04 oracle printed for the same arguments.

Two kinds of name are covered here. The ``*_cdf``/``*_quantile`` pair of each family is the
compiled ROOT function, pinned value by value. The older ``*_prob``/``*_quant`` family is
``#ifdef HAVE_OLD_STAT_FUNC`` in ROOT - not in the oracle's build - so it is pinned the way
ROOT defines it: one line each, as the *upper* tail (``*_prob`` is ``*_cdf_c``) or the lower
(``*_quant`` is ``*_cdf``), and likewise ``*_prob_inv``/``*_quant_inv`` against the quantiles.
"""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as root

M = root.Math


@pytest.mark.parametrize(
    ("name", "arguments", "lower", "upper"),
    [
        ("breitwigner", (2.0, 1.5, 0.5), 0.8524163823495667, 0.1475836176504332),
        ("cauchy", (2.0, 1.5), 0.7951672353008665, 0.20483276469913347),
        ("chisquared", (3.0, 4.0, 0.5), 0.3553642070645722, 0.6446357929354278),
        ("exponential", (1.5, 2.0, 0.5), 0.8646647167633873, 0.1353352832366127),
        ("fdistribution", (2.0, 3.0, 5.0, 0.5), 0.6778346286938096, 0.3221653713061904),
        ("gamma", (2.0, 3.0, 1.5, 0.5), 0.08030139707139418, 0.9196986029286058),
        ("gaussian", (1.0, 2.0, 0.5), 0.5987063256829237, 0.4012936743170763),
        ("lognormal", (2.0, 1.0, 0.5, 0.5), 0.11720610376847473, 0.8827938962315253),
        ("normal", (1.0, 2.0, 0.5), 0.5987063256829237, 0.4012936743170763),
        ("tdistribution", (1.5, 4.0, 0.5), 0.8130495168499705, 0.18695048315002943),
        ("uniform", (1.5, 1.0, 3.0, 0.5), 0.0, 1.0),
    ],
)
def test_each_distributions_two_tails_match_roots_mathcore(
    name: str, arguments: tuple[float, ...], lower: float, upper: float
) -> None:
    assert getattr(M, f"{name}_cdf")(*arguments) == pytest.approx(lower, rel=1e-13)
    assert getattr(M, f"{name}_cdf_c")(*arguments) == pytest.approx(upper, rel=1e-13)


@pytest.mark.parametrize(
    ("name", "arguments", "lower", "upper"),
    [
        ("breitwigner", (0.3, 1.5), -0.54490689600402087, 0.54490689600402087),
        ("cauchy", (0.3, 1.5), -1.0898137920080417, 1.0898137920080417),
        ("chisquared", (0.3, 4.0), 2.1946984214069833, 4.878432966560409),
        ("exponential", (0.3, 2.0), 0.17833747196936617, 0.6019864021629681),
        ("gamma", (0.3, 3.0, 1.5), 2.870663691190594, 5.4233514987989855),
        ("gaussian", (0.3, 2.0), -1.0488010254160818, 1.0488010254160818),
        ("lognormal", (0.3, 1.0, 0.5), 2.091328988688217, 3.533186858164016),
        ("normal", (0.3, 2.0), -1.0488010254160818, 1.0488010254160818),
        ("uniform", (0.3, 1.0, 3.0), 1.5999999999999999, 2.3999999999999995),
        ("fdistribution", (0.3, 3.0, 5.0), 0.49736245782659444, 1.6045308429008165),
        ("tdistribution", (0.3, 4.0), -0.5686490630497052, 0.5686490630497052),
    ],
)
def test_each_distributions_two_quantiles_match_roots_mathcore(
    name: str, arguments: tuple[float, ...], lower: float, upper: float
) -> None:
    assert getattr(M, f"{name}_quantile")(*arguments) == pytest.approx(lower, rel=1e-12)
    assert getattr(M, f"{name}_quantile_c")(*arguments) == pytest.approx(upper, rel=1e-12)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("breitwigner", (2.0, 1.5, 0.5)),
        ("cauchy", (2.0, 1.5)),
        ("chisquared", (3.0, 4.0, 0.5)),
        ("exponential", (1.5, 2.0, 0.5)),
        ("fdistribution", (2.0, 3.0, 5.0, 0.5)),
        ("gamma", (2.0, 3.0, 1.5, 0.5)),
        ("gaussian", (1.0, 2.0, 0.5)),
        ("lognormal", (2.0, 1.0, 0.5, 0.5)),
        ("normal", (1.0, 2.0, 0.5)),
        ("tdistribution", (1.5, 4.0, 0.5)),
        ("uniform", (1.5, 1.0, 3.0, 0.5)),
    ],
)
def test_roots_older_prob_and_quant_names_are_the_tails_they_are_defined_as(
    name: str, arguments: tuple[float, ...]
) -> None:
    """ROOT's ``*_prob`` is the integral from ``x`` to infinity, ``*_quant`` from zero to ``x``."""
    assert getattr(M, f"{name}_prob")(*arguments) == getattr(M, f"{name}_cdf_c")(*arguments)
    assert getattr(M, f"{name}_quant")(*arguments) == getattr(M, f"{name}_cdf")(*arguments)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("breitwigner", (0.3, 1.5)),
        ("cauchy", (0.3, 1.5)),
        ("exponential", (0.3, 2.0)),
        ("gaussian", (0.3, 2.0)),
        ("lognormal", (0.3, 1.0, 0.5)),
        ("normal", (0.3, 2.0)),
        ("uniform", (0.3, 1.0, 3.0)),
        ("chisquared", (0.3, 4.0)),
        ("gamma", (0.3, 3.0, 1.5)),
    ],
)
def test_roots_older_inverse_names_are_the_quantiles_they_are_defined_as(
    name: str, arguments: tuple[float, ...]
) -> None:
    assert getattr(M, f"{name}_prob_inv")(*arguments) == getattr(M, f"{name}_quantile_c")(
        *arguments
    )
    if hasattr(M, f"{name}_quant_inv"):
        assert getattr(M, f"{name}_quant_inv")(*arguments) == getattr(M, f"{name}_quantile")(
            *arguments
        )


def test_the_cauchy_quantiles_read_the_tangent_form_root_writes_theirs_with() -> None:
    """``cauchy_quantile`` is ``b tan(pi (z - 1/2))``; below the middle ROOT writes it as a
    reciprocal instead, and both ends are infinite."""
    assert M.cauchy_quantile(0.75, 2.0) == pytest.approx(1.9999999999999998, rel=1e-15)
    assert M.cauchy_quantile(0.25, 2.0) == pytest.approx(-2.0000000000000004, rel=1e-15)
    assert M.cauchy_quantile_c(0.75, 2.0) == pytest.approx(-1.9999999999999998, rel=1e-15)
    assert M.cauchy_quantile(0.0, 2.0) == -math.inf
    assert M.cauchy_quantile(1.0, 2.0) == math.inf
    assert M.cauchy_quantile_c(0.0, 2.0) == math.inf
    assert M.cauchy_quantile_c(1.0, 2.0) == -math.inf


@pytest.mark.parametrize(
    ("label", "printed"),
    [
        ("breitwigner_quantile", -1.0000000000000002),
        ("breitwigner_quantile_c", 1.0000000000000002),
        ("cauchy_quantile", 1.9999999999999998),
        ("cauchy_quantile_c", -1.9999999999999998),
        ("lognormal_quantile", 2.091328988688217),
        ("lognormal_quantile_c", 3.533186858164016),
        ("uniform_quantile", 1.5),
        ("uniform_quantile_c", 2.5),
        ("cauchy_quantile_low", -6.155367074350508),
        ("cauchy_quantile_c_low", 6.155367074350508),
        ("landau_cdf", 0.24180592424078753),
        ("landau_cdf_c", 0.7581940757592125),
        ("landau_quantile", 0.18469249999999998),
        ("landau_quantile_c", 8.815925),
        ("landau_xm1", 0.21497732692402194),
        ("landau_xm2", 2.8347802532972395),
        ("nb_pdf_3", 0.12500000000000003),
        ("nb_pdf_frac", 0.0013309658147375532),
        ("nb_cdf_3", 0.8125),
        ("nb_cdf_c_3", 0.18749999999999994),
        ("nb_cdf_10", 0.40928219175797415),
        ("bigauss_1", 0.0484858644824),
        ("bigauss_2", 0.15915494309189535),
        ("cb_1", 2.5485092005634766),
        ("cb_2", 0.05702612399289207),
        ("cb_log", 4.816183962692507),
        ("cb_negalpha", 0.0033836925739527306),
        ("cb_zero_alpha", 0.0),
    ],
)
def test_the_landau_probability_and_density_names_match_roots_mathcore(
    label: str, printed: float
) -> None:
    calls = {
        "breitwigner_quantile": lambda: M.breitwigner_quantile(0.25, 2.0),
        "breitwigner_quantile_c": lambda: M.breitwigner_quantile_c(0.25, 2.0),
        "cauchy_quantile": lambda: M.cauchy_quantile(0.75, 2.0),
        "cauchy_quantile_c": lambda: M.cauchy_quantile_c(0.75, 2.0),
        "cauchy_quantile_low": lambda: M.cauchy_quantile(0.1, 2.0),
        "cauchy_quantile_c_low": lambda: M.cauchy_quantile_c(0.1, 2.0),
        "lognormal_quantile": lambda: M.lognormal_quantile(0.3, 1.0, 0.5),
        "lognormal_quantile_c": lambda: M.lognormal_quantile_c(0.3, 1.0, 0.5),
        "uniform_quantile": lambda: M.uniform_quantile(0.25, 1.0, 3.0),
        "uniform_quantile_c": lambda: M.uniform_quantile_c(0.25, 1.0, 3.0),
        "landau_cdf": lambda: M.landau_cdf(0.5, 2.0, 1.0),
        "landau_cdf_c": lambda: M.landau_cdf_c(0.5, 2.0, 1.0),
        "landau_quantile": lambda: M.landau_quantile(0.3, 2.5),
        "landau_quantile_c": lambda: M.landau_quantile_c(0.3, 2.5),
        "landau_xm1": lambda: M.landau_xm1(3.0, 2.0, 1.0),
        "landau_xm2": lambda: M.landau_xm2(3.0, 2.0, 1.0),
        "nb_pdf_3": lambda: M.negative_binomial_pdf(3, 0.5, 2.0),
        "nb_pdf_frac": lambda: M.negative_binomial_pdf(0, 0.3, 5.5),
        "nb_cdf_3": lambda: M.negative_binomial_cdf(3, 0.5, 2.0),
        "nb_cdf_c_3": lambda: M.negative_binomial_cdf_c(3, 0.5, 2.0),
        "nb_cdf_10": lambda: M.negative_binomial_cdf(10, 0.3, 5.5),
        "bigauss_1": lambda: M.bigaussian_pdf(0.5, -0.5, 1.5, 2.0, 0.3, 0.1, 0.2),
        "bigauss_2": lambda: M.bigaussian_pdf(0.0, 0.0),
        "cb_1": lambda: M.crystalball_integral(-3.0, 1.5, 5.0, 1.0),
        "cb_2": lambda: M.crystalball_integral(2.0, 1.5, 5.0, 1.0),
        "cb_log": lambda: M.crystalball_integral(-3.0, 1.5, 1.0, 2.0, 0.5),
        "cb_negalpha": lambda: M.crystalball_integral(-3.0, -1.5, 5.0, 1.0),
        "cb_zero_alpha": lambda: M.crystalball_integral(-3.0, 0.0, 5.0, 1.0),
    }
    assert calls[label]() == pytest.approx(printed, rel=1e-12, abs=1e-300)


def test_the_negative_binomial_refuses_a_probability_outside_its_range() -> None:
    """ROOT answers zero for these, where the beta function would not be defined."""
    assert M.negative_binomial_pdf(3, -0.5, 2.0) == 0.0
    assert M.negative_binomial_pdf(3, 1.5, 2.0) == 0.0
    assert M.negative_binomial_pdf(3, 0.5, -1.0) == 0.0
    assert M.negative_binomial_cdf(3, -0.5, 2.0) == 0.0
    assert M.negative_binomial_cdf_c(3, 1.5, 2.0) == 0.0


def test_the_crystalball_integral_of_a_zero_width_or_a_zero_alpha_is_zero() -> None:
    """Both are the values ROOT returns; the second after printing its error."""
    assert M.crystalball_integral(1.0, 1.5, 5.0, 0.0) == 0.0
    assert M.crystalball_integral(1.0, 0.0, 5.0, 1.0) == 0.0
