"""``xrdroot.special``: ROOT's own special functions, against the numbers ROOT prints.

Each expected value was printed by ROOT 6.40.04 itself for exactly this call, so the test pins
ROOT's polynomial approximations - not a more accurate SciPy function, whose last places differ.
"""

from __future__ import annotations

import pytest

from xrdroot import special

#: What ROOT 6.40.04 prints, to the last place it prints, for each call below.
ROOTS = {
    "beta_cf": 1.8804664723032063,
    "bessel_i0": 3.2898391723912903,
    "bessel_j0": -0.048383775826756847,
    "bessel_k0": 0.062347554191019179,
    "bessel_y1": 0.14591813750831284,
    "di_log": 0.58224052646501223,
}


def test_the_special_functions_answer_what_root_prints() -> None:
    """Each one to a few units in the last place: the same polynomial, evaluated in Python."""
    assert special.beta_cf(0.3, 2.0, 3.0) == pytest.approx(ROOTS["beta_cf"], rel=1e-15)
    assert special.bessel_i0(2.5) == pytest.approx(ROOTS["bessel_i0"], rel=1e-15)
    assert special.bessel_j0(2.5) == pytest.approx(ROOTS["bessel_j0"], rel=1e-14)
    assert special.bessel_k0(2.5) == pytest.approx(ROOTS["bessel_k0"], rel=1e-15)
    assert special.bessel_y1(2.5) == pytest.approx(ROOTS["bessel_y1"], rel=1e-14)
    assert special.di_log(0.5) == pytest.approx(ROOTS["di_log"], rel=1e-15)


def test_the_dilogarithm_follows_roots_five_regions() -> None:
    """ROOT's ``ddilog`` branches five times; each branch is here, with ROOT's value for ``x``."""
    assert special.di_log(1.0) == pytest.approx(1.6449340668482264, rel=1e-15)  # pi^2/6
    assert special.di_log(-1.0) == pytest.approx(-0.8224670334241132, rel=1e-15)
    assert special.di_log(2.0) == pytest.approx(2.4674011002723395, rel=1e-15)
    assert special.di_log(-3.0) == pytest.approx(-1.9393754207667091, rel=1e-15)
    assert special.di_log(-1.5) == pytest.approx(-1.1473806603755707, rel=1e-15)
    assert special.di_log(-0.75) == pytest.approx(-0.64276126883997886, rel=1e-15)
    assert special.di_log(-0.25) == pytest.approx(-0.23590029768626342, rel=1e-15)
    # ROOT's own approximation answers a rounding residue at zero, not an exact zero
    assert special.di_log(0.0) == pytest.approx(5.5511151231257827e-17, abs=0.0)


def test_the_bessel_functions_take_both_of_roots_approximations() -> None:
    """Below and above the switch each approximation applies - ``3.75`` for I and K, ``8`` for
    J and Y - with ROOT's values for the calls either side of it."""
    assert special.bessel_i0(0.5) == pytest.approx(1.0634833439946074, rel=1e-15)
    assert special.bessel_i1(0.5) == pytest.approx(0.25789430328903556, rel=1e-15)
    assert special.bessel_i1(-5.0) == pytest.approx(-24.335641845705506, rel=1e-13)
    assert special.bessel_k0(0.5) == pytest.approx(0.9244190350213235, rel=1e-14)
    assert special.bessel_k1(0.5) == pytest.approx(1.6564411280110791, rel=1e-14)
    assert special.bessel_k1(5.0) == pytest.approx(0.004044613383208274, rel=1e-14)


def test_the_oscillating_bessel_functions_take_roots_far_field_forms() -> None:
    """``J`` and ``Y`` switch to their asymptotic form past ``8``; the sign of an odd ``J`` of a
    negative argument is ROOT's."""
    assert special.bessel_j0(0.5) == pytest.approx(0.93846980742354058, rel=1e-15)
    assert special.bessel_j0(10.0) == pytest.approx(-0.24593576438444589, rel=1e-13)
    assert special.bessel_j1(0.5) == pytest.approx(0.24226845767957006, rel=1e-15)
    assert special.bessel_j1(-10.0) == pytest.approx(-0.043472746339342741, rel=1e-12)
    assert special.bessel_y0(0.5) == pytest.approx(-0.44451873376270784, rel=1e-14)
    assert special.bessel_y0(10.0) == pytest.approx(0.055671167430951227, rel=1e-12)
    assert special.bessel_y1(0.5) == pytest.approx(-1.4714723918672943, rel=1e-14)


def test_the_integer_order_i_bessel_sums_downwards_from_the_order_it_starts_at() -> None:
    """``BesselI`` for an order above one, which ROOT sums downwards and normalises with ``I_0``."""
    assert special.bessel_i(2, 0.5) == pytest.approx(0.031906148375295325, rel=1e-13)
    assert special.bessel_i(3, -0.5) == pytest.approx(-0.0026451119024654473, rel=1e-13)
    assert special.bessel_i(0, 0.5) == special.bessel_i0(0.5)
    assert special.bessel_i(1, 0.5) == special.bessel_i1(0.5)
    assert special.bessel_i(2, 0.0) == 0.0
    assert special.bessel_i(2, 1.0e12) == 0.0
    assert special.bessel_i(-1, 1.0) == 0.0


def test_the_integer_order_k_bessel_recurs_upwards_and_refuses_a_bad_argument() -> None:
    """``BesselK`` by upward recurrence, and zero where ROOT answers zero: a non-positive ``x``
    or a negative order."""
    assert special.bessel_k(2, 2.5) == pytest.approx(0.12146020671123273, rel=1e-13)
    assert special.bessel_k(0, 2.5) == special.bessel_k0(2.5)
    assert special.bessel_k(1, 2.5) == special.bessel_k1(2.5)
    assert special.bessel_k(2, 0.0) == 0.0
    assert special.bessel_k(2, -1.0) == 0.0
    assert special.bessel_k(-1, 1.0) == 0.0
    assert special.bessel_k0(0.0) == 0.0
    assert special.bessel_k1(-1.0) == 0.0


def test_the_string_hash_is_murmurhash_with_roots_seed() -> None:
    """``TMath::Hash`` is ``TString::Hash``: MurmurHash3_x64_128 seeded with ``0x6384BA69``,
    its low 32 bits the answer - ROOT's own numbers for these two strings."""
    assert special.hash_text("abc") == 1938420220
    assert special.hash_text("hello world") == 657778776
    assert special.hash_text(b"abc") == 1938420220
    assert special.hash_text("abcdef", 3) == special.hash_text("abc")


def test_the_array_helpers_order_places_and_answer_planes() -> None:
    """``BubbleHigh`` and ``BubbleLow`` hand back the places of an array, and the two vector
    helpers answer a normalized normal and a cross product's length."""
    values = [3.0, 1.0, 4.0, 1.0, 5.0]
    high, low = [0] * 5, [0] * 5
    special.bubble_high(values, high)
    special.bubble_low(values, low)
    assert high == [4, 2, 0, 1, 3]
    assert low == [1, 3, 0, 2, 4]
    special.bubble_high([], [])
    assert special.norm_cross([1, 0, 0], [0, 1, 0]) == (1.0, [0.0, 0.0, 1.0])
    assert special.normal2plane([0, 0, 0], [1, 0, 0], [0, 1, 0]) == [0.0, 0.0, 1.0]
    assert special.normal2plane([0, 0, 0], [1, 0, 0], [2, 0, 0]) == [0.0, 0.0, 0.0]
    assert special.ldexp(3.0, 4) == 48.0


def test_the_cubic_answers_roots_places_and_its_complex_flag() -> None:
    """``RootsCubic`` gives the three roots in ROOT's order, and says when a pair is complex."""
    assert special.roots_cubic([-6, 11, -6, 1]) == (False, 3.0, 2.0, 1.0)
    complex_pair, real, first, second = special.roots_cubic([-1, 0, 0, 1])
    assert complex_pair and real == pytest.approx(1.0) and first == pytest.approx(-0.5)
    assert second == pytest.approx(0.8660254037844386)
    assert special.roots_cubic([1, 2, 3, 0]) == (False, 0.0, 0.0, 0.0)
    with pytest.raises(ValueError, match="four coefficients"):
        special.roots_cubic([1, 2, 3])
