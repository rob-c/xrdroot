"""``ROOT::Math::KahanSum``: the compensated sum ROOT's ``Math/Util.h`` makes."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint import translate


def test_a_summed_range_keeps_the_bits_a_plain_sum_drops():
    """``Add`` keeps the rounding in the carry, so the two tiny numbers survive a large one."""
    numbers = ROOT.std.vector["double"]([1e16, 1.0, 1.0])
    made = ROOT.Math.KahanSum["double", 4].Accumulate(numbers.begin(), numbers.end())
    plain = 1e16
    for one in (1.0, 1.0):
        plain += one
    assert made.Sum() == pytest.approx(plain)  # the sum itself is a float64's sum
    assert made.Carry() == 0.0 and made.Result() == made.Sum()


def test_a_whole_container_is_added_element_by_element():
    """ROOT's ``Add(const Container_t&)`` overload: a ``std::vector`` has no arithmetic of its
    own, so ``KahanAddSubtractAssignTest.MultipleAccumulators`` adds the container as a range."""
    made = ROOT.Math.KahanSum(1e16)
    made.Add(ROOT.std.vector["double"]([1.0, 1.0]))
    assert made.Sum() == 1e16 + 2.0  # the compensation carried the first one into the sum
    assert made.Carry() == 0.0 and made.Result() == made.Sum()


def test_an_initial_value_and_a_single_added_number():
    made = ROOT.Math.KahanSum(10.0)
    assert (made.Sum(), made.Carry()) == (10.0, 0.0)
    made.Add(0.5)
    assert made.Sum() == 10.5 and made.Result() == 10.5
    assert ROOT.Math.KahanSum().Sum() == 0.0  # the default argument, ``T{}``
    assert repr(made).startswith("<ROOT::Math::KahanSum sum=10.5")


def test_a_sum_made_from_a_sum_is_a_copy_as_c_plus_plus_reads_it():
    """``KahanSum(other)`` is the copy constructor - an exact match beats the ``T`` conversion -
    which is what a translated ``auto compare_sum {sum};`` asks of the class."""
    one = ROOT.Math.KahanSum(1.0, 0.25)
    copied = ROOT.Math.KahanSum(one)
    assert (copied.Sum(), copied.Carry()) == (1.0, 0.25)
    copied.Add(1.0)
    assert (one.Sum(), one.Carry()) == (1.0, 0.25)  # the copy is its own object


def test_two_compensated_sums_spend_both_carries_rather_than_adding_them():
    """``operator+=`` corrects the right-hand sum by the carry of *both* sides and keeps what the
    addition lost, so the carries of the pair are spent. ROOT's own comment says the result is
    consistent rather than exact, and ``KahanAddSubtractAssignTest.BelowFloatPrecision`` pins it.
    """
    one, other = ROOT.Math.KahanSum(1.0, 0.25), ROOT.Math.KahanSum(2.0, 0.5)
    added, taken = one + other, one - other
    assert (added.Sum(), added.Carry()) == (2.25, 0.0)
    assert (taken.Sum(), taken.Carry()) == (-0.75, 0.0)
    assert (other - one).Sum() == 0.75
    assert (-one).Sum() == -1.0 and (-one).Carry() == -0.25


def test_a_number_folds_into_a_sum_the_way_the_assigning_operators_do():
    """``operator+=(T)`` is ``Add``; the translator writes an assigning ``+=`` of a variable whose
    type it cannot know as ``x = x + <value>``, so the plain operators fold a number the same way.
    """
    one, other = ROOT.Math.KahanSum(1.0, 0.25), ROOT.Math.KahanSum(2.0, 0.5)
    assert (one + 1.0).Sum() == 1.75  # 1.0 less the 0.25 carry, added to the 1.0 sum
    assert (one - 1.0).Sum() == -0.25
    assert (one + 1.0).Carry() == 0.0  # a value is no carry, so the one it had is spent
    one += other
    assert (one.Sum(), one.Carry()) == (2.25, 0.0)
    one -= other
    assert (one.Sum(), one.Carry()) == (0.75, 0.0)
    one += 2.0
    assert one.Sum() == 2.75 and one.Carry() == 0.0
    one -= 2.0
    assert one.Sum() == 0.75
    assert one == ROOT.Math.KahanSum(0.75) and one != other
    assert one.__eq__(3) is NotImplemented and ROOT.Math.KahanSum.__hash__ is None


def test_a_carry_below_the_sums_precision_survives_a_large_and_a_small_number():
    """``KahanAddSubtractAssignTest.BelowFloatPrecision``: adding and taking away the same small
    number leaves the carry at zero, and the carry of the pair is spent, not accumulated."""
    large, small = 1e18, 1.0
    total, tiny = ROOT.Math.KahanSum(large), ROOT.Math.KahanSum(small)
    total += tiny
    assert total.Sum() == large and total.Carry() == -small
    total -= tiny
    assert (total.Sum(), total.Carry()) == (large, 0.0)
    total -= tiny
    assert total.Sum() == large and total.Carry() == small
    total += tiny
    assert (total.Sum(), total.Carry()) == (large, 0.0)


def test_the_template_subscript_is_the_one_class_of_a_compensated_sum():
    assert ROOT.Math.KahanSum["double"] is ROOT.Math.KahanSum
    assert ROOT.Math.KahanSum["double", 4] is ROOT.Math.KahanSum
    numbers = ROOT.std.vector["int"]([1, 2, 3])
    assert ROOT.Math.KahanSum.Accumulate(numbers.begin(), numbers.end(), 4.0).Sum() == 10.0


def test_add_indexed_accumulates_by_the_roots_vectorisable_entry_point():
    made = ROOT.Math.KahanSum["double", 4]()
    made.AddIndexed(1.5, 0)
    made.AddIndexed(2.5, 7)
    assert (made.Sum(), made.Carry()) == (4.0, 0.0)


def test_a_template_class_member_is_reached_through_its_subscript_in_a_translated_call():
    """``KahanSum<double, 4>::Accumulate``: the template arguments belong on the class's
    subscript, as they do on a constructor, not after the static member's name."""
    python = translate(
        "void t() { auto x = ROOT::Math::KahanSum<double, 4>::Accumulate(a, b); }", "t.C"
    )
    assert "ROOT.Math.KahanSum['double', 4].Accumulate(ROOT.a, ROOT.b)" in python
