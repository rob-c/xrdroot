"""``<algorithm>``'s other families and ``<numeric>``'s scans, as the runtime answers them.

Each helper is called the way the emitter calls it - a container, the two ends of a range as
indices, and the predicate or comparator the macro wrote - so the test pins the answer a C++
program sees, not the Python under it.
"""

from __future__ import annotations

import pytest

from xrdroot.cppstd.containers import back_inserter, std
from xrdroot.cppstd.objects import (
    adjacent_difference_range,
    adjacent_find_range,
    copy_if_range,
    equal_bounds,
    equal_values,
    exclusive_scan_range,
    find_end_range,
    find_first_of_range,
    greatest_common_divisor,
    includes_range,
    inclusive_scan_range,
    is_heap_range,
    is_heap_until_range,
    is_partitioned_range,
    least_common_multiple,
    lexicographical_range,
    lower_bound_place,
    make_heap_range,
    merged_range,
    midpoint,
    minmax_element_range,
    minmax_range,
    minmax_value,
    mismatch_range,
    move_range,
    partial_sum_range,
    partition_point_range,
    partition_range,
    pop_heap_range,
    push_heap_range,
    reduce_range,
    remove_if_range,
    replace_if_range,
    search_range,
    set_range,
    sort_heap_range,
    swap_ranges_range,
    transform_binary_range,
    transform_reduce_range,
    unique_copy_range,
    upper_bound_place,
)


def numbers(*values: int):
    """A ``std::vector<int>`` holding ``values``, which is what the emitter hands a helper."""
    return std.vector["int"](list(values))


def collected(*values: int):
    """A vector written through ``std::back_inserter``, and the hander the algorithms take."""
    target = std.vector["int"]()
    for value in values:
        target.push_back(value)
    return target, back_inserter(target)


def test_the_bounds_of_a_sorted_range_name_the_places_the_value_is_not_before() -> None:
    """``upper_bound`` is where the run of equal values ends, ``lower_bound`` where it starts."""
    ranged = numbers(1, 3, 3, 4)
    assert upper_bound_place(ranged, 0, None, 3)._position == 3
    assert lower_bound_place(ranged, 0, None, 3)._position == 1
    low, high = equal_bounds(ranged, 0, None, 3).first, equal_bounds(ranged, 0, None, 3).second
    assert (low._position, high._position) == (1, 3)
    assert upper_bound_place(ranged, 1, 2, 9)._position == 2  # the range's end


def test_a_bound_with_a_comparator_reads_the_order_the_comparator_gives() -> None:
    """A macro sorting downwards asks its bounds for the reverse order, as C++ lets it."""
    bigger = lambda one, other: one > other  # noqa: E731 - the comparator a macro writes
    ranged = numbers(4, 3, 3, 1)
    assert lower_bound_place(ranged, 0, None, 3, bigger)._position == 1
    assert upper_bound_place(ranged, 0, None, 3, bigger)._position == 3


def test_two_sorted_ranges_merge_and_combine_into_whatever_is_written_through() -> None:
    """``std::merge`` and the four set operations, each keeping what the standard says it does."""
    left, right = numbers(1, 3, 5), numbers(2, 3, 6)
    target, out = collected()
    merged_range(left, 0, None, right, 0, None, out, 0)
    assert list(target) == [1, 2, 3, 3, 5, 6]
    for which, wanted in (
        ("union", [1, 2, 3, 5, 6]),
        ("intersection", [3]),
        ("difference", [1, 5]),
        ("symmetric_difference", [1, 2, 5, 6]),
    ):
        target, out = collected()
        set_range(left, 0, None, right, 0, None, out, 0, which)
        assert list(target) == wanted, which


def test_the_two_ranges_of_a_set_operation_are_read_in_the_order_a_comparator_gives() -> None:
    """A merge and a combination ordered downwards answer in that order, with ``less`` given."""
    bigger = lambda one, other: one > other  # noqa: E731
    left, right = numbers(5, 3, 1), numbers(6, 3, 2)
    target, out = collected()
    merged_range(left, 0, None, right, 0, None, out, 0, bigger)
    assert list(target) == [6, 5, 3, 3, 2, 1]
    target, out = collected()
    set_range(left, 0, None, right, 0, None, out, 0, "difference", bigger)
    assert list(target) == [5, 1]


def test_includes_reads_whether_every_element_of_the_second_range_is_in_the_first() -> None:
    """``std::includes``: a range inside another, one that is not, and one that starts later."""
    ranged = numbers(1, 2, 3, 4)
    assert includes_range(ranged, 0, None, numbers(2, 4), 0, None)
    assert not includes_range(ranged, 0, None, numbers(2, 9), 0, None)
    assert not includes_range(ranged, 0, None, numbers(0, 1), 0, None)
    assert not includes_range(numbers(), 0, None, numbers(1), 0, None)
    assert includes_range(ranged, 0, None, numbers(), 0, None)


def test_partitioning_a_range_splits_it_where_the_predicate_first_says_no() -> None:
    """``partition`` and its two questions: where the split is, and whether one is there."""
    odd = lambda value: value % 2 == 1  # noqa: E731
    ranged = numbers(1, 2, 3, 4)
    at = partition_range(ranged, 0, None, odd)
    assert list(ranged) == [1, 3, 2, 4] and at._position == 2
    assert is_partitioned_range(ranged, 0, None, odd)
    assert not is_partitioned_range(numbers(2, 1), 0, None, odd)
    assert is_partitioned_range(numbers(), 0, None, odd)
    assert partition_point_range(ranged, 0, None, odd)._position == 2


def test_a_heap_keeps_its_top_first_and_sorts_out_of_its_order_one_element_at_a_time() -> None:
    """The four heap operations, and the two questions about the order they keep."""
    ranged = numbers(3, 1, 4, 1, 5)
    make_heap_range(ranged, 0, None)
    assert ranged[0] == 5 and is_heap_range(ranged, 0, None)
    ranged.push_back(9)
    push_heap_range(ranged, 0, None)
    assert ranged[0] == 9
    pop_heap_range(ranged, 0, None)
    assert ranged[-1] == 9 and ranged[0] == 5
    sort_heap_range(ranged, 0, len(ranged) - 1)  # the popped element is no longer in the heap
    assert list(ranged) == [1, 1, 3, 4, 5, 9]


def test_a_heap_told_a_greater_comparator_keeps_the_smallest_on_top() -> None:
    """``std::greater`` turns the heap round, and ``is_heap_until`` names what breaks it."""
    bigger = lambda one, other: one > other  # noqa: E731
    ranged = numbers(3, 1, 4, 1, 5)
    make_heap_range(ranged, 0, None, bigger)
    assert ranged[0] == 1 and is_heap_range(ranged, 0, None, bigger)
    ranged.push_back(0)
    push_heap_range(ranged, 0, None, bigger)
    assert ranged[0] == 0
    pop_heap_range(ranged, 0, None, bigger)
    assert ranged[-1] == 0
    sort_heap_range(ranged, 0, len(ranged) - 1, bigger)  # a greater heap sorts downwards
    assert list(ranged) == [5, 4, 3, 1, 1, 0]
    assert is_heap_until_range(numbers(2, 1), 0, None, bigger)._position == 1
    assert is_heap_until_range(numbers(2, 1), 0, None)._position == 2


def test_the_smallest_and_the_largest_of_a_range_or_of_two_values() -> None:
    """``minmax_element`` names both places, ``minmax`` both values, and an empty range refuses."""
    ranged = numbers(3, 1, 4, 1, 5)
    places = minmax_element_range(ranged, 0, None)
    assert (places.first._position, places.second._position) == (1, 4)
    assert minmax_value(3, 5).second == 5
    assert minmax_value(5, 3).first == 3
    both = minmax_range(numbers(4, 2, 8), 0, None)
    assert (both.first, both.second) == (2, 8)
    bigger = lambda one, other: one > other  # noqa: E731
    assert minmax_element_range(ranged, 0, None, bigger).first._position == 4
    assert minmax_range(numbers(4, 2), 0, None, bigger).first == 4
    with pytest.raises(Exception, match="empty range"):
        minmax_range(numbers(), 0, None)


def test_lexicographical_compare_reads_the_first_place_the_ranges_differ() -> None:
    """Before when an element is smaller, after when bigger, and a prefix is before."""
    assert lexicographical_range(numbers(1, 2), 0, None, numbers(1, 3), 0, None)
    assert not lexicographical_range(numbers(1, 3), 0, None, numbers(1, 2), 0, None)
    assert lexicographical_range(numbers(1), 0, None, numbers(1, 2), 0, None)
    assert not lexicographical_range(numbers(1, 2), 0, None, numbers(1, 2), 0, None)
    bigger = lambda one, other: one > other  # noqa: E731
    assert lexicographical_range(numbers(2), 0, None, numbers(1), 0, None, bigger)


def test_two_ranges_are_equal_when_their_elements_are() -> None:
    """``std::equal``: the same elements, a shorter second range, and a predicate of two."""
    assert equal_values(numbers(1, 2), 0, None, numbers(1, 2), 0, None)
    assert not equal_values(numbers(1), 0, None, numbers(1, 2), 0, None)
    same_parity = lambda one, other: one % 2 == other % 2  # noqa: E731
    assert equal_values(numbers(1, 2), 0, None, numbers(3, 4), 0, None, same_parity)


def test_mismatch_names_the_first_place_the_two_ranges_differ() -> None:
    """``std::mismatch``: the two iterators at the first difference, or at both ends."""
    places = mismatch_range(numbers(1, 2), 0, None, numbers(1, 3), 0, None)
    assert (places.first._position, places.second._position) == (1, 1)
    same_parity = lambda one, other: one % 2 == other % 2  # noqa: E731
    matched = mismatch_range(numbers(1), 0, None, numbers(1), 0, None, same_parity)
    assert matched.first._position == 1


def test_the_three_searches_look_for_the_second_range_inside_the_first() -> None:
    """``find_first_of``, ``search`` and ``find_end`` with and without a predicate."""
    ranged = numbers(1, 2, 3, 1, 2)
    assert find_first_of_range(ranged, 0, None, numbers(3), 0, None)._position == 2
    assert find_first_of_range(ranged, 0, None, numbers(9), 0, None)._position == 5
    same = lambda one, other: one == other  # noqa: E731
    assert find_first_of_range(ranged, 0, None, numbers(3), 0, None, same)._position == 2
    assert search_range(ranged, 0, None, numbers(1, 2), 0, None)._position == 0
    assert search_range(ranged, 0, None, numbers(9), 0, None)._position == 5
    assert search_range(ranged, 0, None, numbers(1, 2), 0, None, same)._position == 0
    assert find_end_range(ranged, 0, None, numbers(1, 2), 0, None)._position == 3
    assert find_end_range(ranged, 0, None, numbers(9), 0, None)._position == 5
    assert find_end_range(ranged, 0, None, numbers(1, 2), 0, None, same)._position == 3


def test_adjacent_find_names_the_first_element_matching_the_one_after_it() -> None:
    """``std::adjacent_find``: an equal pair, none at all, and a predicate of two."""
    assert adjacent_find_range(numbers(1, 2, 2), 0, None)._position == 1
    assert adjacent_find_range(numbers(1, 2, 4), 0, None)._position == 3
    rising = lambda one, other: one < other  # noqa: E731
    assert adjacent_find_range(numbers(1, 3, 5), 0, None, rising)._position == 0


def test_writing_a_range_somewhere_else_copies_what_is_kept_of_it() -> None:
    """``unique_copy``, ``copy_if``, ``move``, ``swap_ranges`` and the two-range ``transform``."""
    target, out = collected()
    unique_copy_range(numbers(1, 1, 2, 2, 3), 0, None, out, 0)
    assert list(target) == [1, 2, 3]
    target, out = collected()
    unique_copy_range(numbers(1, 2, 3), 0, None, out, 0, lambda one, other: False)
    assert list(target) == [1, 2, 3]
    target, out = collected()
    copy_if_range(numbers(1, 2, 3, 4), 0, None, out, 0, lambda value: value % 2 == 0)
    assert list(target) == [2, 4]
    target, out = collected()
    move_range(numbers(1, 2), 0, None, out, 0)
    assert list(target) == [1, 2]
    left, right = numbers(1, 2), numbers(3, 4)
    assert swap_ranges_range(left, 0, None, right, 0)._position == 2
    assert (list(left), list(right)) == ([3, 4], [1, 2])
    target, out = collected()
    transform_binary_range(numbers(1, 2), 0, None, numbers(10, 20), 0, out, 0,
                           lambda one, other: one + other)  # fmt: skip
    assert list(target) == [11, 22]


def test_removing_and_replacing_by_a_predicate_move_what_is_kept_down() -> None:
    """``remove_if`` leaves the kept elements first, ``replace_if`` writes in place."""
    ranged = numbers(1, 2, 3, 4)
    at = remove_if_range(ranged, 0, None, lambda value: value % 2 == 0)
    assert (at._position, list(ranged)[:2]) == (2, [1, 3])
    replace_if_range(ranged, 0, 2, lambda value: value > 1, 9)
    assert list(ranged)[:2] == [1, 9]


def test_the_sums_of_numeric_run_a_total_along_the_range() -> None:
    """``partial_sum`` and ``adjacent_difference``, with the default sum and with another."""
    assert list(_written(partial_sum_range, [1, 2, 3])) == [1, 3, 6]
    assert list(_written(adjacent_difference_range, [1, 3, 6])) == [1, 2, 3]
    assert list(_written(partial_sum_range, [1, 2, 3], lambda one, other: one * other)) == [1, 2, 6]
    assert list(_written(adjacent_difference_range, [1, 3, 6], lambda a, b: a * b)) == [1, 3, 18]


def test_reduce_folds_the_range_into_the_value_it_starts_from() -> None:
    """``std::reduce`` and ``std::transform_reduce``, which add unless told how to fold."""
    assert reduce_range(numbers(1, 2, 3), 0, None, 0) == 6
    assert reduce_range(numbers(1, 2, 3), 0, None, 1, lambda one, other: one * other) == 6
    assert transform_reduce_range(numbers(1, 2), 0, None, 0) == 3
    assert transform_reduce_range(numbers(1, 2), 0, None, 1, None, lambda value: value * 2) == 7
    assert transform_reduce_range(numbers(1, 2), 0, None, 1, lambda a, b: a * b,
                                  lambda value: value + 1) == 6  # fmt: skip


def test_the_two_scans_report_the_total_before_and_after_each_element() -> None:
    """``exclusive_scan`` answers the sum before an element, ``inclusive_scan`` with it."""
    assert list(_written(exclusive_scan_range, [1, 2, 3], 0)) == [0, 1, 3]
    assert list(_written(exclusive_scan_range, [1, 2, 3], 0, lambda a, b: a * b)) == [0, 0, 0]
    assert list(_written(inclusive_scan_range, [1, 2, 3])) == [1, 3, 6]
    assert list(_written(inclusive_scan_range, [1, 2, 3], lambda a, b: a * b)) == [1, 2, 6]


def _written(helper, values: list[int], *extra):
    """``helper`` over ``values``, read back out of a vector the scan wrote into."""
    target, out = collected()
    helper(numbers(*values), 0, None, out, 0, *extra)
    return target


def test_the_two_number_theoretic_functions_and_the_midpoint() -> None:
    """``std::gcd``, ``std::lcm`` and ``std::midpoint`` answer as their C++ definitions do."""
    assert greatest_common_divisor(12, 18) == 6
    assert greatest_common_divisor(-12, 18) == 6
    assert least_common_multiple(4, 6) == 12
    assert least_common_multiple(0, 6) == 0
    assert (midpoint(3, 4), midpoint(4, 3), midpoint(-3, -4)) == (3, 4, -3)
    assert midpoint(1.0, 2.0) == 1.5
