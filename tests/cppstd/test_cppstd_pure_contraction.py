"""Floating-point contraction: ``a * b + c`` rounded once where clang fuses it, twice where not."""

from __future__ import annotations

import ctypes
import math
from fractions import Fraction
from typing import Any

import numpy as np
import pytest

from xrdroot.cppstd import contraction

#: ``0.1 * 10 - 1`` rounded once: the product of the doubles nearest 0.1 and 10 is not 1.
ONCE = 5.551115123125783e-17


@pytest.fixture
def fusing(monkeypatch):
    """This machine made one that fuses, as the arm64 Mac ROOT's oracle runs on does."""
    monkeypatch.setattr(contraction, "CONTRACTS", True)


@pytest.fixture
def separate(monkeypatch):
    """This machine made one that does not fuse, as x86-64 ROOT's baseline build does not."""
    monkeypatch.setattr(contraction, "CONTRACTS", False)


def test_only_arm64_under_either_name_contracts_its_multiply_adds():
    assert contraction.contracts("arm64") and contraction.contracts("AArch64")
    assert not contraction.contracts("x86_64") and not contraction.contracts("AMD64")


def test_a_fused_multiply_add_of_doubles_is_the_exact_sum_rounded():
    assert contraction.fma(2.0, 3.0, 1.0) == 7.0
    assert contraction.fma(0.1, 10.0, -1.0) == ONCE
    assert contraction.fma(np.float32(0.5), 3, np.float64(1.0)) == 2.5


def test_the_rational_fallback_rounds_once_and_keeps_cs_infinities_and_zeros():
    """What a Python without ``math.fma`` and a machine without a C library would use."""
    assert contraction._exact_fma(0.1, 10.0, -1.0) == ONCE
    assert contraction._exact_fma(math.inf, 2.0, 1.0) == math.inf
    assert math.isnan(contraction._exact_fma(math.inf, 0.0, 1.0))
    zero = contraction._exact_fma(-0.0, 1.0, -0.0)
    assert zero == 0.0 and math.copysign(1.0, zero) == -1.0
    assert contraction._exact_fma(1e308, 10.0, 0.0) == math.inf
    assert contraction._exact_fma(-1e308, 10.0, 0.0) == -math.inf


def test_the_c_librarys_fma_is_used_and_the_rational_one_where_there_is_none(monkeypatch):
    assert contraction._c_fma()(0.1, 10.0, -1.0) == ONCE

    def missing(*args, **kwargs):
        raise OSError("no C library here")

    monkeypatch.setattr(ctypes, "CDLL", missing)
    assert contraction._c_fma() is contraction._exact_fma


def test_arrays_are_fused_element_by_element_exactly_as_the_c_library_fuses_each():
    rng = np.random.default_rng(7)
    a = rng.standard_normal(4000) * 10.0 ** rng.integers(-6, 6, 4000)
    b = rng.standard_normal(4000) * 10.0 ** rng.integers(-6, 6, 4000)
    c = np.where(np.arange(4000) % 2, -(a * b), rng.standard_normal(4000))
    found = contraction.fma(a, b, c)
    assert found.tolist() == [contraction._scalar(*each) for each in zip(a, b, c, strict=True)]


def test_array_elements_beyond_the_exact_algorithm_are_worked_out_one_at_a_time():
    """A factor past ``2**995`` would overflow the split, and a product or a result below
    ``2**-960`` would go subnormal; those few are each the C library's."""
    a = np.array([2.0**1000, 1e-300, 0.1, 1e-170, 0.0])
    b = np.array([0.5, 1e-300, 10.0, 1e-170, 5.0])
    c = np.array([1.0, 1e-310, -1.0, -1e-340, 1e-320])
    found = contraction.fma(a, b, 0.0 + c)
    assert found.tolist() == [contraction._scalar(*each) for each in zip(a, b, c, strict=True)]
    assert contraction.fma(0.1, np.array([10.0, 20.0]), -1.0)[0] == ONCE


def test_a_fused_multiply_add_of_floats_is_rounded_once():
    """A float's ``x * y + z`` is exact in a double but for the add; where that rounding
    lands on the midpoint of two floats, what the add lost decides the float, not ties to
    even."""
    step = 2.0**-24
    above = 1 + 2**-12, step * (1 - 2**-12 + step)  # a product of step + 2**-60
    assert contraction.fmaf(*above, 1.0) == 1 + 2 * step
    below = 1 - 2**-11, step * (1 + 2**-11 + 2**-22)  # a product of step - 2**-57
    assert contraction.fmaf(*below, 1 + 2 * step) == 1 + 2 * step
    assert contraction.fmaf(1.0, step, 1.0) == 1.0  # a true tie goes to the even float
    assert contraction.fmaf(1.0, 0.5, 0.25) == 0.75  # a float already
    assert contraction.fmaf(1.0, 0.1, 0.0) == float(np.float32(0.1))


def test_arrays_of_floats_are_fused_and_rounded_to_a_float_element_by_element():
    step = 2.0**-24
    firsts = np.array([1 + 2**-12, 1 - 2**-11, 1.0, 1.0])
    seconds = np.array([step * (1 - 2**-12 + step), step * (1 + 2**-11 + 2**-22), step, 0.5])
    addends = np.array([1.0, 1 + 2 * step, 1.0, 0.25])
    found = contraction.fmaf(firsts, seconds, addends)
    assert found.tolist() == [1 + 2 * step, 1 + 2 * step, 1.0, 0.75]


def test_fmuladd_fuses_on_a_machine_that_contracts(fusing):
    assert contraction.fmuladd(0.1, 10.0, -1.0) == ONCE
    assert contraction.fmuladd(1.0, 0.1, 0.2) == contraction.fma(1.0, 0.1, 0.2) == 0.1 + 0.2
    assert contraction.fmuladd(0.1, 1.0, 0.2) == 0.1 + 0.2
    assert contraction.fmuladd(np.float64(0.1), 10, -1) == ONCE
    assert contraction.fmuladd(np.array([0.1]), 10.0, -1.0).tolist() == [ONCE]
    assert contraction.fmuladd(np.array([True]), 2.0, 1.0).tolist() == [3.0]


def test_fmuladd_rounds_the_product_and_the_sum_apart_on_one_that_does_not(separate):
    assert contraction.fmuladd(0.1, 10.0, -1.0) == 0.0
    assert contraction.fmuladd(np.array([0.1]), 10.0, -1.0).tolist() == [0.0]


def test_what_is_not_a_number_is_multiplied_and_added_as_it_defines_those(fusing):
    """An object with arithmetic of its own, or an array of objects, is not a number to fuse."""
    assert contraction.fmuladd("ab", 2, "c") == "ababc"
    held = np.array([1, "x"], dtype=object)
    assert contraction.fmuladd(held, 2, held).tolist() == [3, "xxx"]
    assert contraction.fmuladd(Fraction(1, 3), 3, Fraction(1, 2)) == Fraction(3, 2)
    assert contraction.fmuladdf(Fraction(1, 2), 3, 1) == 2.5


def test_a_float_multiply_add_is_rounded_once_or_twice_as_the_machine_compiles_it(monkeypatch):
    step = 2.0**-24
    below = 1 - 2**-11, step * (1 + 2**-11 + 2**-22)
    monkeypatch.setattr(contraction, "CONTRACTS", True)
    assert contraction.fmuladdf(*below, 1 + 2 * step) == 1 + 2 * step
    monkeypatch.setattr(contraction, "CONTRACTS", False)
    # The product rounds to ``step`` first, and the sum then lies on a midpoint: to even.
    assert contraction.fmuladdf(*below, 1 + 2 * step) == 1 + 4 * step


def _loop(total: float, heads, lasts) -> float:
    """``total += h * l`` a step at a time, each step one fused multiply-add."""
    for head, last in zip(heads, lasts, strict=True):
        total = contraction.fma(float(head), float(last), total)
    return total


def test_a_fused_running_sum_is_the_loops_to_the_bit(fusing):
    """The squares of normal numbers, whose fused and plain sums part early and often, and
    weighted sums that hover about zero, which part all along the run."""
    rng = np.random.default_rng(11)
    x, w = rng.standard_normal(3000), rng.uniform(0.5, 1.5, 3000)
    for heads, lasts in ((x, x), (w, x), (w * x, x)):
        assert contraction.accumulate(0.25, heads, lasts) == _loop(0.25, heads, lasts)
    assert contraction.accumulate(1.0, [], []) == 1.0
    assert math.isnan(contraction.accumulate(0.0, [1.0, math.nan, 2.0], [1.0, 1.0, 1.0]))


def test_a_plain_running_sum_adds_each_product_in_turn(separate):
    assert contraction.accumulate(0.0, [0.1, 1.0], [10.0, -1.0]) == 0.0
    assert contraction.accumulate(-1.0, [0.1], [10.0]) == 0.0


def _steps(total: float, heads: Any, lasts: Any) -> float:
    """``total += h * l`` a step at a time, each step one correctly rounded ``fma``.

    Bound to ``_scalar`` rather than called as ``contraction.fma``: the public one asks what
    kind of number it has been given on every step, and these runs are millions of steps long.
    """
    fma = contraction._scalar
    for head, last in zip(np.asarray(heads).tolist(), np.asarray(lasts).tolist(), strict=True):
        total = fma(head, last, total)
    return total


def _identical(found: float, want: float) -> bool:
    """The same double: the same bits, or a NaN for a NaN, and the same zero."""
    if math.isnan(found) and math.isnan(want):
        return True
    return found == want and math.copysign(1.0, found) == math.copysign(1.0, want)


def test_a_running_sum_is_the_loops_to_the_bit_at_every_length(fusing):
    """Three hundred arrays of every size up to twenty thousand: the windows of the sum are
    doubled as it goes, so the lengths that straddle one are where an index can slip."""
    rng = np.random.default_rng(20261130)
    for size in rng.integers(0, 20_001, 300).tolist():
        heads = rng.standard_normal(size)
        lasts = rng.uniform(0.5, 1.5, size) if size % 2 else heads
        start = float(rng.standard_normal()) * 3.0
        assert _identical(
            contraction.accumulate(start, heads, lasts), _steps(start, heads, lasts)
        ), size


def test_a_running_sum_over_six_hundred_binades_is_the_loops(fusing):
    """Products and totals three hundred binades either side of one, where the bound on a
    product's error and the gap between doubles move by different amounts."""
    rng = np.random.default_rng(17)
    for _ in range(8):
        heads = rng.standard_normal(2000) * np.exp2(rng.integers(-300, 301, 2000))
        lasts = rng.standard_normal(2000) * np.exp2(rng.integers(-300, 301, 2000))
        assert _identical(contraction.accumulate(0.0, heads, lasts), _steps(0.0, heads, lasts))


def test_sums_that_cancel_to_zero_and_change_sign_are_the_loops(fusing):
    """A total that walks through zero again and again, and one that lands on it."""
    rng = np.random.default_rng(23)
    heads = rng.uniform(0.5, 1.5, 3000)
    for lasts in (np.where(np.arange(3000) % 2, -1.0, 1.0), rng.uniform(-1.0, 1.0, 3000)):
        assert _identical(contraction.accumulate(0.0, heads, lasts), _steps(0.0, heads, lasts))
    assert _identical(
        contraction.accumulate(0.0, [0.1, -0.2, 0.3], [10.0, 5.0, 10.0 / 3.0]),
        _steps(0.0, [0.1, -0.2, 0.3], [10.0, 5.0, 10.0 / 3.0]),
    )


#: Steps whose product's error is exactly half an ulp of the sum, on both sides of it, at a
#: power of two and beside one, and one step either side of that tie. A tie at an even sum
#: rounds back to the sum and does not part; at an odd one it rounds away and does.
TIES = [
    (1.0, 2.0, 2.0**-55),  # p = 2**-54, the half gap below a power of two; 1.0 is even
    (1.0, 2.0, 2.0**-54),  # p = 2**-53, the half gap above it; 1.0 is even
    (1.0 + 2**-52, 2.0, 2.0**-54),  # the same tie at an odd sum: it parts
    (1.0 + 2**-52, 2.0, -(2.0**-54)),  # and downwards at an odd sum
    (1.0 - 2**-53, 2.0, 2.0**-55),  # the tie below an odd sum, which parts
    (1.0, 2.0, 2.0**-55 * (1 - 2**-40)),  # a whisker short of the tie
    (1.0, 2.0, 2.0**-54 * (1 + 2**-40)),  # a whisker past it
]


def test_a_step_whose_product_error_is_exactly_the_half_gap_is_the_loops(fusing):
    """Every tie is a candidate, and whether it parts is the tie-to-even rule: the walk fuses
    each one, and both answers have to be the loop's."""
    for start, head, last in TIES:
        for heads, lasts in (([head], [last]), ([head] * 400, [last] * 400)):
            assert _identical(
                contraction.accumulate(start, heads, lasts), _steps(start, heads, lasts)
            )


def test_subnormal_products_and_sums_are_the_loops(fusing):
    """Products below the smallest normal double, where half an ulp is a fixed size rather
    than a share of the product, and sums that are subnormal themselves."""
    cases = [
        (0.0, [2.0**-600] * 9, [2.0**-500] * 9),
        (1e-320, [2.0**-700] * 9, [2.0**-400] * 9),
        (5e-324, [0.5] * 9, [5e-324] * 9),
        (0.0, [2.0**-1040] * 9, [2.0**-40] * 9),
    ]
    for start, heads, lasts in cases:
        assert _identical(contraction.accumulate(start, heads, lasts), _steps(start, heads, lasts))


def test_infinities_nans_and_negative_zeros_are_the_loops(fusing):
    """A total or a product that is infinite, a NaN in the middle of a run, and a zero that is
    signed: the fused step of each is the loop's, and the sign of a zero survives."""
    cases = [
        (0.0, [2.0, math.inf, 3.0], [3.0, 1.0, 5.0]),
        (0.0, [2.0, 3.0, 4.0], [3.0, math.inf, 5.0]),
        (math.inf, [2.0] * 3, [3.0] * 3),
        (-math.inf, [2.0] * 3, [3.0] * 3),
        (0.0, [2.0, math.nan, 3.0], [3.0, 1.0, 5.0]),
        (0.0, [2.0, 3.0, 4.0], [3.0, math.nan, 5.0]),
        (math.nan, [2.0] * 3, [3.0] * 3),
        (-0.0, [2.0] * 4, [-0.0] * 4),
        (0.0, [-2.0] * 4, [0.0] * 4),
        (-0.0, [-2.0, 2.0], [0.0, 0.0]),
    ]
    for start, heads, lasts in cases:
        assert _identical(contraction.accumulate(start, heads, lasts), _steps(start, heads, lasts))


def test_a_weight_of_one_is_the_plain_sum_and_one_weight_that_is_not_is_the_loops(fusing):
    """A fill with no weight is every fill of a tree's ``fTsumwx``: the products are exact, so
    the plain running sum is the fused one and nothing is fused at all."""
    rng = np.random.default_rng(29)
    values = rng.standard_normal(4000)
    plain = float(np.add.accumulate(np.concatenate(([0.25], values)))[-1])
    assert contraction.accumulate(0.25, np.ones(4000), values) == plain
    assert contraction.accumulate(0.25, values, np.ones(4000)) == plain
    for heavier in (0, 1999, 3999):
        weights = np.ones(4000)
        weights[heavier] = 3.0
        assert _identical(
            contraction.accumulate(0.0, weights, values), _steps(0.0, weights, values)
        ), heavier


def test_one_factor_for_every_product_is_the_loops(fusing):
    """A single head or a single last against a whole array, which NumPy broadcasts: the
    products are the array's, and the loop is the same one."""
    rng = np.random.default_rng(31)
    lasts = rng.standard_normal(200)
    assert _identical(contraction.accumulate(0.5, [2.0], lasts), _steps(0.5, [2.0] * 200, lasts))
    heads = rng.standard_normal(200)
    assert _identical(contraction.accumulate(0.5, heads, [3.0]), _steps(0.5, heads, [3.0] * 200))


def test_a_product_near_the_top_of_the_range_is_a_candidate_and_the_loops(fusing):
    """Products past ``_HUGE_ERROR`` bound their own error to infinity, so every one of those
    steps is fused: a fused step up there can overflow where the plain sum does not."""
    heads, lasts = np.full(20, 2.0), np.full(20, 2.0**1000)
    start = 2.0**1000
    assert _identical(contraction.accumulate(start, heads, lasts), _steps(start, heads, lasts))


def test_the_steps_that_may_part_are_fused_one_at_a_time_then_as_an_array(fusing, monkeypatch):
    """A run of ties is a run of candidates that never part: the first few are fused one at a
    time and the rest as an array, and the answer is the loop's either way."""
    heads, lasts = np.full(300, 2.0), np.full(300, 2.0**-54)
    assert _identical(contraction.accumulate(1.0, heads, lasts), _steps(1.0, heads, lasts))
    monkeypatch.setattr(contraction, "_WALK", 0)
    assert _identical(contraction.accumulate(1.0, heads, lasts), _steps(1.0, heads, lasts))
    parts = np.full(300, 2.0)
    parts[100] = 2.0**-53  # a step at an odd sum, which does part
    assert _identical(contraction.accumulate(1.0, heads, parts), _steps(1.0, heads, parts))


def test_a_tie_that_does_not_part_is_walked_past_to_the_one_that_does(fusing):
    """A tie at an even sum rounds back to it and leaves it as it was, so the next candidate is
    a later step: the walk has to fuse past the first before it finds the one that parts."""
    heads = np.array([2.0, 2.0, 2.0])
    lasts = np.array([2.0**-55, 2.0**-53, 2.0**-54])  # a tie, then an exact step, then a tie
    assert _identical(contraction.accumulate(1.0, heads, lasts), _steps(1.0, heads, lasts))


def test_sums_into_cells_are_each_cells_loop_over_its_own_entries(fusing):
    rng = np.random.default_rng(5)
    index, heads = rng.integers(0, 6, 500), rng.standard_normal(500)
    cells = np.full(6, 0.5)
    contraction.accumulate_at(cells, index, heads, heads)
    expected = [_loop(0.5, heads[index == cell], heads[index == cell]) for cell in range(6)]
    assert cells.tolist() == expected
    contraction.accumulate_at(cells, np.array([], dtype=np.int64), [], [])  # no entries
    assert cells.tolist() == expected


def test_sums_into_cells_add_the_products_in_turn_where_nothing_fuses(separate):
    cells = np.zeros(2)
    contraction.accumulate_at(cells, [0, 1, 0], [0.1, 2.0, 1.0], [10.0, 2.0, -1.0])
    assert cells.tolist() == [0.0, 4.0]
