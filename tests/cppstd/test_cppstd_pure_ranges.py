"""The standard algorithms a translated loop asks for, over a container's range.

Each is given the container and the half-open span the range names, which is how the
translator hands a ``begin()``/``end()`` pair over, and answers what C++ answers: a count,
a place, a value, or the elements moved about in place.
"""

from __future__ import annotations

from xrdroot.cppstd import objects


def test_counting_members_matches_the_value_and_predicate_over_a_span_only() -> None:
    values = [2, 2, 2, 2]
    assert objects.count_range(values, 0, 2, 2) == 2
    assert objects.count_if_range(values, 1, 3, lambda one: one == 2) == 2
    assert objects.count_if_range(values, None, None, lambda one: one > 5) == 0


def test_moving_a_range_about_a_place_turns_it_as_rotate_does() -> None:
    values = [1, 2, 3, 4, 5]
    objects.rotate_range(values, 0, None, 2)
    assert values == [3, 4, 5, 1, 2]


def test_nth_element_and_partial_sort_leave_the_order_they_promise() -> None:
    values = [5, 1, 4, 2, 3]
    objects.nth_element_range(values, 0, None, 2)
    assert values[2] == 3 and values[:2] == [1, 2]
    partial = [5, 1, 4, 2, 3]
    objects.partial_sort_range(partial, 0, None, 3)
    assert partial[:3] == [1, 2, 3]


def test_inner_product_multiplies_the_pairs_of_two_ranges_into_the_init() -> None:
    left, right = [1, 2, 3], [4, 5, 6]
    assert objects.inner_product_range(left, 0, None, right, 0) == 32
    assert objects.inner_product_range(left, 0, 2, right, 10) == 24


def test_the_extreme_algorithms_answer_an_iterator_the_program_can_step_and_read() -> None:
    values = [3, 9, 1]
    highest = objects.extreme_range(values, 0, None, True)
    lowest = objects.extreme_range(values, 0, None, False)
    assert highest.__deref__() == 9 and lowest.__deref__() == 1
    assert (lowest - highest) == 1 and highest._position == 1


def test_find_answers_the_place_it_found_and_the_end_when_it_found_nothing() -> None:
    values = [4, 5, 6]
    found = objects.find_range(values, 0, None, 5)
    assert found.__deref__() == 5 and found._position == 1
    missing = objects.find_range(values, 0, None, 9)
    assert missing._position == 3  # the end, as C++ answers for a value that is not there


def test_removing_and_uniquing_move_what_is_kept_down_and_answer_the_new_end() -> None:
    values = [1, 2, 2, 3, 3, 3]
    end = objects.unique_range(values, 0, None)
    assert values[:3] == [1, 2, 3] and end._position == 3
    others = [1, 2, 3, 2]
    erased = objects.remove_range(others, 0, None, 2)
    assert others[:2] == [1, 3] and erased._position == 2


def test_every_answers_all_any_and_none_of_a_predicate() -> None:
    values = [1, 2, 3]
    positive = lambda one: one > 0  # noqa: E731 - the predicate a program writes inline
    even = lambda one: one % 2 == 0  # noqa: E731
    assert (objects.every_range(values, 0, None, positive, "all_of")) is True
    assert (objects.every_range(values, 0, None, even, "any_of")) is True
    assert (objects.every_range(values, 0, None, even, "none_of")) is False


def test_lower_bound_and_binary_search_ask_a_sorted_range() -> None:
    values = [1, 3, 5, 7]
    assert objects.lower_bound_range(values, 0, None, 5)._position == 2
    assert objects.binary_search_range(values, 0, None, 5) is True
    assert objects.binary_search_range(values, 0, None, 6) is False


def test_clamp_answers_the_value_or_the_bound_it_is_past() -> None:
    assert objects.clamp(15, 0, 10) == 10
    assert objects.clamp(-5, 0, 10) == 0
    assert objects.clamp(5, 0, 10) == 5


def test_filling_a_range_writes_the_value_everywhere_in_it() -> None:
    values = [1, 2, 3, 4]
    objects.fill_range(values, 1, 3, 9)
    assert values == [1, 9, 9, 4]


def test_a_range_of_a_string_reads_that_texts_characters_as_their_numbers() -> None:
    assert objects.iterate("ab") == [ord("a"), ord("b")]
    assert list(objects.iterate("ab")) == [97, 98]


def test_a_range_that_holds_nothing_answers_the_init_and_the_place_it_began() -> None:
    assert objects.inner_product_range([], 0, None, [], 7) == 7
    assert objects.extreme_range([], 0, None, True)._position == 0  # ``end()`` of an empty range
