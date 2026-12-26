"""ROOT's optional ``VecOps`` arguments, comparators and range templates, and ``RVec`` plumbing."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint import runtime
from xrdroot.pyroot.rdf import rvec


def test_an_rvec_at_returns_the_element_or_the_fallback_it_was_given() -> None:
    values = ROOT.RVecI([10, 20, 30])
    assert values.at(1) == 20
    assert values.at(1, 99) == 20
    assert values.at(7, 99) == 99
    assert values.at(-1, 99) == 99
    with pytest.raises(IndexError):
        values.at(7)


def test_an_in_place_ufunc_updates_the_rvec_and_returns_it() -> None:
    values = ROOT.RVecD([1.0, 2.0, 3.0])
    values += 1
    assert list(values) == [2.0, 3.0, 4.0]
    values *= 2
    assert list(values) == [4.0, 6.0, 8.0]


def test_a_ufunc_with_an_explicit_out_answers_with_the_outputs_given() -> None:
    values = ROOT.RVecD([1.5, 2.5])
    whole, part = np.empty(2), np.empty(2)
    result = np.modf(values, out=(whole, part))
    assert result == (whole, part)
    assert list(whole) == [0.5, 0.5]
    assert list(part) == [1.0, 2.0]
    created = np.add(values, 1, out=(None,))
    assert list(created) == [2.5, 3.5]


def test_an_rvec_made_from_a_c_array_indexes_its_elements() -> None:
    memory = runtime.array("int", 3, [1, 2, 3])
    values = ROOT.RVec["int"](memory, 3)
    assert list(values) == [1, 2, 3]
    assert values[0] == 1
    assert values.at(7, 99) == 99
    assert type(values.data()) is np.ndarray
    assert not values.Owns() and not values.isSmall()


def test_vecops_reads_character_and_object_rvecs_as_collections() -> None:
    assert ROOT.VecOps.Sum(ROOT.RVec["char"]([1, 2, 3])) == 6
    words = ROOT.RVec["std::string"](["b", "a"])
    assert ROOT.VecOps.Size(words) == 2
    assert [list(row) for row in ROOT.VecOps.Combinations(words, 1)] == [[0, 1]]
    assert list(ROOT.VecOps.Sort(words)) == ["a", "b"]
    assert list(ROOT.VecOps.Sort(words, lambda a, b: a < b)) == ["a", "b"]
    assert list(ROOT.VecOps.Sort(words, lambda a, b: a > b)) == ["b", "a"]


def test_vecops_reads_a_std_vector_and_plain_values_as_they_are() -> None:
    assert ROOT.VecOps.Sum(ROOT.std.vector["int"]([1, 2, 3])) == 6
    assert ROOT.VecOps.Mean(ROOT.RVecD([2.0, 4.0]), 0.0) == 3.0


def test_an_integer_rvec_divides_as_c_does() -> None:
    numbers = ROOT.RVecI([1, 2, 3])
    other = ROOT.RVecI([3, 4, 5])
    assert list(numbers / other) == [0, 0, 0]
    assert list(numbers / 2) == [0, 1, 1]
    assert list(-numbers / 2) == [0, -1, -1]
    assert list(2 / numbers) == [2, 1, 0]
    assert (numbers / other).dtype == numbers.dtype
    assert list(ROOT.RVecD([1.5, 2.5]) / 2) == [0.75, 1.25]


def test_an_rvec_swap_exchanges_two_small_vectors() -> None:
    first = ROOT.RVecI([1, 2, 3])
    second = ROOT.RVecI([4, 5])
    ROOT.VecOps.swap(first, second)
    assert (list(first), list(second)) == ([4, 5], [1, 2, 3])
    assert first.isSmall()
    assert second.isSmall()
    words = ROOT.RVec["std::string"](["a"])
    others = ROOT.RVec["std::string"](["b", "c"])
    words.swap(others)
    assert (list(words), list(others)) == (["b", "c"], ["a"])
    first.swap(first)
    assert list(first) == [4, 5]


def test_std_swap_keeps_two_small_rvecs_small() -> None:
    first = ROOT.RVecI([1, 2, 3])
    second = ROOT.RVecI([4])
    first.std_swap(second)
    assert (list(first), list(second)) == ([4], [1, 2, 3])
    assert first.isSmall() and second.isSmall()


def test_std_swap_leaves_both_rvecs_regular_when_their_storage_classes_differ() -> None:
    small = ROOT.RVecI([1, 2])
    regular = ROOT.RVecI(list(range(20)))
    small.std_swap(regular)
    assert list(small) == list(range(20))
    assert list(regular) == [1, 2]
    assert small.isSmall() is False and regular.isSmall() is False


def test_an_rvec_swap_exchanges_regular_and_adopting_storage() -> None:
    backing = ROOT.RVecI([7, 8, 9])
    adopting = ROOT.RVecI(backing.data(), backing.size())
    regular = ROOT.RVecI(list(range(20)))
    ROOT.VecOps.swap(adopting, regular)
    assert list(adopting) == list(range(20))
    assert adopting.isSmall() is False
    assert adopting.Owns()
    assert list(regular) == [7, 8, 9]
    assert regular.isSmall() is False
    assert regular.Owns() is False


def test_a_small_rvec_swap_with_an_adopting_one_keeps_both_allocated() -> None:
    small = ROOT.RVecI([1, 2, 3])
    adopted_backing = ROOT.RVecI([4, 5, 6])
    adopted = ROOT.RVecI(adopted_backing.data(), adopted_backing.size())
    ROOT.VecOps.swap(small, adopted)
    assert list(small) == [4, 5, 6]
    assert small.Owns() is False
    assert list(adopted) == [1, 2, 3]
    assert adopted.Owns() is True


def test_an_adopting_rvec_swap_with_a_small_one_keeps_both_allocated() -> None:
    small = ROOT.RVecI([7, 8])
    backing = ROOT.RVecI([9, 10, 11])
    adopting = ROOT.RVecI(backing.data(), backing.size())
    ROOT.VecOps.swap(adopting, small)
    assert list(adopting) == [7, 8]
    assert adopting.Owns() is True
    assert list(small) == [9, 10, 11]
    assert small.Owns() is False
    assert adopting.isSmall() is False
    assert small.isSmall() is False


def test_an_rvec_swap_grows_vectors_that_cannot_hold_each_other() -> None:
    grew = ROOT.RVecI()
    for number in range(13):
        grew.push_back(number)
    assert grew.isSmall() is False
    reserved = ROOT.RVecI()
    reserved.reserve(20)
    assert reserved.isSmall() is False
    long_regular = ROOT.RVecI(list(range(20)))
    small_long = ROOT.RVecI([1, 2, 3])
    ROOT.VecOps.swap(small_long, long_regular)
    assert small_long.isSmall() is False and long_regular.isSmall() is False
    long_regular_again = ROOT.RVecI(list(range(20)))
    small_long_again = ROOT.RVecI([1, 2, 3])
    ROOT.VecOps.swap(long_regular_again, small_long_again)
    assert long_regular_again.isSmall() is False and small_long_again.isSmall() is False
    assigned = ROOT.RVecI()
    assigned.assign(range(20))
    assert assigned.isSmall() is False


def test_root_internal_vecops_reports_the_inline_storage_size() -> None:
    sizes = ROOT.Internal.VecOps.RVecInlineStorageSize
    assert sizes.value["int"] == 12
    assert sizes.value["double"] == 8
    assert repr(ROOT.Internal.VecOps) == "<namespace ROOT::Internal::VecOps>"


def test_root_vdt_exposes_the_fast_maths_functions() -> None:
    import math

    assert ROOT.vdt.fast_exp(1.0) == pytest.approx(math.exp(1.0), rel=1e-6)
    assert ROOT.vdt.fast_log(1.0) == 0.0
    assert ROOT.vdt.fast_sin(0.0) == 0.0
    assert ROOT.vdt.fast_cos(0.0) == 1.0
    assert repr(ROOT.vdt) == "<namespace vdt>"
    with pytest.raises(AttributeError, match="vdt has no_such_function"):
        _ = ROOT.vdt.no_such_function


def test_root_vdt_is_the_same_namespace_each_time() -> None:
    assert ROOT.vdt is ROOT.vdt


def test_a_predicate_comparator_is_turned_into_root_s_three_way_order() -> None:
    def less(a: int, b: int) -> bool:
        return a < b

    assert rvec._comparison(less, 1, 3) == -1
    assert rvec._comparison(less, 3, 1) == 1
    assert rvec._comparison(less, 2, 2) == 0


def test_sort_and_stable_sort_follow_a_comparator_and_its_equality() -> None:
    values = ROOT.RVecI([3, 1, 2, 1])
    assert list(ROOT.VecOps.Sort(values)) == [1, 1, 2, 3]
    assert list(ROOT.VecOps.StableSort(values)) == [1, 1, 2, 3]
    assert list(ROOT.VecOps.Sort(values, lambda a, b: a < b)) == [1, 1, 2, 3]
    assert list(ROOT.VecOps.StableSort(values, lambda a, b: a > b)) == [3, 2, 1, 1]
    reverse = ROOT.std.greater["int"]()
    assert list(ROOT.VecOps.Sort(values, reverse)) == [3, 2, 1, 1]


def test_sorting_nested_rvecs_orders_their_elements_element_by_element() -> None:
    nested = ROOT.RVec["RVecF"]([[2.0], [1.0]])
    assert [list(row) for row in ROOT.VecOps.Sort(nested)] == [[1.0], [2.0]]
    inner = ROOT.RVec["std::string"](["b"])
    other = ROOT.RVec["std::string"](["a"])
    words = ROOT.RVec[type(inner)]([inner, other])
    assert [list(row) for row in ROOT.VecOps.Sort(words)] == [["a"], ["b"]]


def test_unique_and_from_rvec_return_the_values_root_does() -> None:
    assert list(ROOT.VecOps.Unique(ROOT.RVecI([3, 1, 3, 2]))) == [1, 2, 3]
    raw = ROOT.VecOps.FromRVec(ROOT.RVecD([1.0, 2.0]))
    assert isinstance(raw, np.ndarray) and list(raw) == [1.0, 2.0]
    assert list(ROOT.VecOps.FromRVec([1, 2])) == [1, 2]


def test_product_and_mean_take_root_s_initial_value_and_empty_default() -> None:
    values = ROOT.RVecD([2.0, 3.0, 4.0])
    assert ROOT.VecOps.Product(values) == 24.0
    assert ROOT.VecOps.Product(values, 1.5) == 36.0
    assert ROOT.VecOps.Mean(values) == 3.0
    assert ROOT.VecOps.Mean(values, 1.5) == 3.5
    empty = ROOT.RVecD()
    assert ROOT.VecOps.Mean(empty) == 0.0
    assert ROOT.VecOps.Mean(empty, 42.0) == 42.0


def test_take_pads_with_the_default_it_was_given() -> None:
    values = ROOT.RVecI([1, 2, 3])
    assert list(ROOT.VecOps.Take(values, [2, 0])) == [3, 1]
    assert list(ROOT.VecOps.Take(values, [0, 3], -999)) == [1, -999]
    assert list(ROOT.VecOps.Take(values, 5, 1)) == [1, 2, 3, 1, 1]
    assert list(ROOT.VecOps.Take(values, -5, 1)) == [1, 1, 1, 2, 3]


def test_take_pads_an_object_rvec_with_the_default_it_was_given() -> None:
    words = ROOT.RVec["std::string"](["a", "b"])
    taken = ROOT.VecOps.Take(words, [0, 5], "z")
    assert list(taken) == ["a", "z"]


def test_argsort_and_stable_argsort_follow_a_comparator() -> None:
    values = ROOT.RVecI([3, 1, 2])
    assert list(ROOT.VecOps.Argsort(values)) == [1, 2, 0]
    assert list(ROOT.VecOps.StableArgsort(values)) == [1, 2, 0]
    assert list(ROOT.VecOps.Argsort(values, lambda a, b: a > b)) == [0, 2, 1]
    assert list(ROOT.VecOps.StableArgsort(values, lambda a, b: a < b)) == [1, 2, 0]


def test_linspace_generates_root_s_endpoint_and_integral_ranges() -> None:
    assert list(ROOT.VecOps.Linspace(1, 5, 5)) == [1.0, 2.0, 3.0, 4.0, 5.0]
    assert list(ROOT.VecOps.Linspace(3, 12, 5, False)) == [3.0, 4.8, 6.6, 8.4, 10.2]
    assert list(ROOT.VecOps.Linspace(3, 12, 1)) == [3.0]
    assert list(ROOT.VecOps.Linspace(1, 10, 0)) == []
    assert list(ROOT.VecOps.Linspace(1, 2, 2**63)) == []
    assert list(ROOT.VecOps.Linspace["int", "int"](1, 10, 3)) == [1, 5, 10]
    assert list(ROOT.VecOps.Linspace["int", "unknown"](1, 4, 2)) == [1.0, 4.0]
    assert repr(ROOT.VecOps.Linspace) == "<ROOT::VecOps::Linspace template>"


def test_logspace_generates_root_s_exponents_and_base() -> None:
    assert list(ROOT.VecOps.Logspace(0, 2, 3)) == pytest.approx([1.0, 10.0, 100.0])
    assert list(ROOT.VecOps.Logspace(1, 5, 0)) == []
    assert list(ROOT.VecOps.Logspace(1, 5, 1, False, 2.0)) == pytest.approx([2.0])
    assert list(ROOT.VecOps.Logspace(1, 2, 2, False, 2.0)) == pytest.approx([2.0, 2.0**1.5])
    assert list(ROOT.VecOps.Logspace["int", "int"](1, 5, 3)) == [10, 1000, 100000]
    assert list(ROOT.VecOps.Logspace["int", "int"](1, 5, 2**63)) == []


def test_arange_generates_root_s_ranges_and_refuses_a_zero_step() -> None:
    assert list(ROOT.VecOps.Arange(1, 13, 5)) == [1.0, 6.0, 11.0]
    assert list(ROOT.VecOps.Arange(1.0, -14.0, -1.2)) == pytest.approx(
        [1.0, -0.2, -1.4, -2.6, -3.8, -5.0, -6.2, -7.4, -8.6, -9.8, -11.0, -12.2, -13.4]
    )
    assert list(ROOT.VecOps.Arange(0, 0, 5)) == []
    assert list(ROOT.VecOps.Arange(1, 5, 0)) == []
    assert list(ROOT.VecOps.Arange(5, 0, 1)) == []
    assert list(ROOT.VecOps.Arange["unsigned int", "unsigned int"](5, 9, 1)) == [5, 6, 7, 8]


def test_construct_builds_four_vectors_from_root_s_columns() -> None:
    pts = ROOT.RVec["float"]([15.5, 34.32])
    etas = ROOT.RVec["float"]([0.3, 2.2])
    phis = ROOT.RVec["float"]([0.1, 3.02])
    masses = ROOT.RVec["float"]([105.65, 105.65])
    vectors = ROOT.VecOps.Construct["ROOT::Math::PtEtaPhiMVector"](pts, etas, phis, masses)
    assert len(vectors) == 2
    assert vectors[0] == ROOT.Math.PtEtaPhiMVector(
        np.float32(15.5), np.float32(0.3), np.float32(0.1), np.float32(105.65)
    )


def test_invariant_masses_px_py_pz_m_pairs_cartesian_four_momenta() -> None:
    x1 = ROOT.RVecD([1.0, 0.0])
    x2 = ROOT.RVecD([-1.0, 0.0])
    zero = ROOT.RVecD([0.0, 0.0])
    m1 = ROOT.RVecD([0.0, 2.0])
    m2 = ROOT.RVecD([0.0, 3.0])
    masses = ROOT.VecOps.InvariantMasses_PxPyPzM(x1, zero, zero, m1, x2, zero, zero, m2)
    assert list(masses) == pytest.approx([2.0, 5.0])


def test_a_parametrised_template_takes_one_or_several_type_arguments() -> None:
    assert list(rvec._linspace(("int",), (1, 4, 2))) == pytest.approx([1.0, 4.0])
    assert list(rvec._linspace(("int", "int"), (1, 4, 2))) == [1, 4]
    assert rvec._numeric_dtype("int", "double") == np.dtype("int32")
    assert rvec._numeric_dtype("unknown", "double") == np.dtype("float64")
    assert rvec._numeric_dtype(None, "double") == np.dtype("float64")
