"""The members a container of strings or of objects has, and the strings' own numeric edges.

These call the standard classes the way a macro's Python is written, so the branches a
translated program reaches only through a particular spelling - an ``fstream``'s comparator,
a ``compare`` with a substring, a functor used without its template argument - are pinned
here rather than through a program that would have to spell each of them out.
"""

from __future__ import annotations

import pytest

from xrdroot.cppstd import containers, optional, printf, streams, strings
from xrdroot.cppstd import variant as variant_module


def test_a_vector_of_strings_compares_erases_and_holds_its_order() -> None:
    made = containers.TEMPLATES["vector"]["std::string"]
    left, right = made(["a", "b"]), made(["a", "c"])
    assert (left < right, left <= right, right > left, right >= left) == (True, True, True, True)
    assert (left != right, left == right) == (True, False)
    assert (left < ["a", "b"]) is False and (left <= ["a", "b"]) is True
    erased = made(["a", "b", "c"])
    erased.erase(erased.begin() + 1)
    assert list(erased) == ["a", "c"]
    erased.assign(2, "z")
    assert list(erased) == ["z", "z"]  # n copies of the value, as C++ replaces the contents
    walked = made(["x", "y"]).rbegin().__deref__()
    assert (walked, made(["x"]).rend()._position) == ("y", -1)


def test_a_vector_of_objects_walks_backwards_and_swaps_its_elements() -> None:
    made = containers.TEMPLATES["vector"]["std::string"]
    first, second = made(["a"]), made(["b"])
    first.swap(second)
    assert list(first) == ["b"] and list(second) == ["a"]
    assert made(["a"]).crbegin()._position == 0 and made(["a"]).crend()._position == -1


def test_a_vector_of_objects_also_answers_python_for_what_is_no_sequence() -> None:
    value = containers.TEMPLATES["vector"]["std::string"](["a"])
    for comparison in ("__lt__", "__le__", "__gt__", "__ge__"):
        assert getattr(value, comparison)(3) is NotImplemented


def test_comparing_a_vector_with_something_that_is_no_sequence_answers_python() -> None:
    value = containers.TEMPLATES["vector"]["int"]([1, 2])
    with pytest.raises(TypeError):
        value < 3  # noqa: B015 - the comparison itself is the test
    with pytest.raises(TypeError):
        value <= 3  # noqa: B015
    with pytest.raises(TypeError):
        value > 3  # noqa: B015
    with pytest.raises(TypeError):
        value >= 3  # noqa: B015


def test_a_map_walks_backwards_swaps_and_answers_its_equality() -> None:
    first = containers.TEMPLATES["map"]["std::string", "int"]({"a": 1, "b": 2})
    assert first.rbegin().first == "b" and first.rend()._position == -1
    second = containers.TEMPLATES["map"]["std::string", "int"]({"c": 3})
    first.swap(second)
    assert first.keys() == ["c"] and second.keys() == ["a", "b"]
    assert (first == first, first == second, first == 3) == (True, False, False)


def test_a_set_swaps_its_elements_and_keeps_its_own_identity() -> None:
    first = containers.TEMPLATES["set"]["int"]([1])
    second = containers.TEMPLATES["set"]["int"]([2])
    first.swap(second)
    assert sorted(first) == [2] and sorted(second) == [1]


def test_a_functor_folds_when_it_is_called_itself() -> None:
    assert containers.std.plus(1, 2) == 3
    assert repr(containers.std.multiplies).startswith("<std::multiplies")


def test_each_functor_is_the_operation_cpp_declares_for_the_type_it_was_asked_for() -> None:
    made = containers.std
    assert made.less["int"]()(1, 2) is True and made.less_equal["int"]()(2, 2) is True
    assert made.greater["int"]()(3, 2) is True and made.greater_equal["int"]()(1, 2) is False
    assert made.negate["int"]()(3) == -3 and made.minus["int"]()(5, 2) == 3
    assert made.divides["int"]()(6, 3) == 2 and made.modulus["int"]()(7, 3) == 1
    assert made.equal_to["int"]()(1, 1) is True and made.not_equal_to["int"]()(1, 1) is False
    assert made.logical_and["int"]()(1, 0) is False and made.logical_or["int"]()(1, 0) is True
    assert made.logical_not["int"]()(0) is True


def test_a_tuple_holds_its_types_and_refuses_a_template_it_cannot_hold() -> None:
    made = containers.std.tuple["int", "std::string"]
    value = made(1, "x")
    assert tuple(value) == (1, "x") and value.kinds[0] == containers.np.dtype("int32")
    assert repr(containers.std.tuple).startswith("<std.tuple")


def test_string_at_refuses_a_place_past_the_end_and_reads_one_inside_it() -> None:
    assert strings.at_char("abc", 1) == ord("b")
    with pytest.raises(IndexError):
        strings.at_char("abc", 3)
    with pytest.raises(IndexError):
        strings.at_char("abc", -1)


def test_compare_reads_the_substrings_of_its_five_argument_form() -> None:
    assert strings.compare("abcdef", 1, 2, "bcdef", 0, 2) == 0
    assert strings.compare("abcdef", 1, 2, "abcdef", 2, 2) < 0
    assert strings.compare("abc", "abd") < 0
    with pytest.raises(TypeError):
        strings.compare("abc", 0, 1)
    with pytest.raises(IndexError):
        strings.compare("abc", 9, 1, "x")


def test_a_char_reads_as_its_number_and_a_number_as_its_character() -> None:
    assert strings.char_code("a") == 97 and strings.char_code(97) == 97
    assert strings.char_text("a") == "a" and strings.char_text(97) == "a"
    assert strings.text_from_codes([104, 105]) == "hi"


def test_a_long_conversion_refuses_text_that_is_no_number() -> None:
    with pytest.raises(ValueError):
        strings.stol("nope")


def test_a_map_entry_walked_by_reference_writes_into_the_map() -> None:
    """``for (auto &p : m)`` in C++ walks ``pair<const K, V> &``, so ``p.second`` is the map's
    own entry: ``entries()`` hands those over, where iterating gives copies."""
    m = containers.std.map["std::string", "int"]([("x", 1), ("y", 3)])
    for entry in m.entries():
        assert entry.first in ("x", "y")
        entry.second = entry.second * 2
    assert dict(m.items()) == {"x": 2, "y": 6}
    # Iterating the map itself still hands over copies, which is what a by-value loop sees.
    for entry in m:
        entry.second = 99
    assert dict(m.items()) == {"x": 2, "y": 6}


def test_a_stringstream_reads_back_what_was_written_into_it() -> None:
    """``std::stringstream`` is ``ostringstream`` and ``istringstream`` at once: what ``<<`` wrote
    is what ``>>`` and ``getline`` read, and a read past the end sets ``failbit``."""
    made = streams.stringstream()
    made.write("42 3.5 tail")
    assert made.extract("int") == 42
    assert made.extract("double") == 3.5
    assert made.extract("word") == "tail"
    assert made.failed is False
    assert made.extract("int") == 0 and made.failed is True
    lines = streams.stringstream("a,b,c")
    assert [lines.getline(",") for _ in range(3)] == ["a", "b", "c"]


def test_an_optional_holds_a_value_or_nothing_and_says_which() -> None:
    """``std::optional<T>``: ``has_value`` and a bare ``if`` say whether one is there, ``value``
    answers it or throws ``std::bad_optional_access``, and ``value_or`` a fallback."""
    held = containers.std.optional["int"](5)
    assert held.has_value() and bool(held) and held.value() == 5
    empty = containers.std.optional["int"]()
    assert not empty.has_value() and empty.value_or(3) == 3
    assert empty == optional.nullopt and held != optional.nullopt
    with pytest.raises(Exception, match="bad optional access"):
        empty.value()
    assert optional.make_optional(7).value() == 7


def test_a_queue_pushes_at_the_back_and_reads_both_ends() -> None:
    """``std::queue``: ``front`` and ``back`` of what was pushed, and ``pop`` taking the front."""
    queued = containers.std.queue["int"]()
    for value in (1, 2, 3):
        queued.push(value)
    assert (queued.front(), queued.back(), queued.size(), len(queued)) == (1, 3, 3, 3)
    queued.pop()
    assert queued.front() == 2 and not queued.empty()
    queued.emplace(4)
    assert queued.back() == 4


def test_a_stack_pushes_and_pops_at_its_top() -> None:
    """``std::stack``: ``top`` is what ``pop`` takes away."""
    stacked = containers.std.stack["int"]()
    stacked.push(10)
    stacked.push(20)
    assert stacked.top() == 20 and stacked.size() == 2
    stacked.pop()
    assert stacked.top() == 10
    stacked.emplace(30)
    assert stacked.top() == 30


def test_a_priority_queue_keeps_what_its_comparator_ranks_highest_on_top() -> None:
    """``std::priority_queue`` holds the largest on top, and the smallest with ``greater``."""
    ranked = containers.std.priority_queue["int"]()
    for value in (3, 1, 4, 1, 5):
        ranked.push(value)
    assert (ranked.top(), ranked.size()) == (5, 5)
    ranked.pop()
    assert ranked.top() == 4
    ranked.emplace(9)
    assert ranked.top() == 9 and not ranked.empty()
    smallest = containers.std.priority_queue["int", "std::vector<int>", "std::greater<int>"]()
    for value in (3, 1, 4):
        smallest.push(value)
    assert smallest.top() == 1
    smallest.pop()
    assert smallest.top() == 3


def test_a_full_adaptor_refuses_to_pop_and_two_swap_what_they_hold() -> None:
    """A ``pop`` of an empty queue is C++'s undefined read, which is refused here, and ``swap``
    exchanges the two adaptors' elements."""
    first = containers.std.queue["int"]()
    second = containers.std.queue["int"]()
    first.push(1)
    second.push(2)
    first.swap(second)
    assert (first.front(), second.front()) == (2, 1)
    first.pop()
    with pytest.raises(Exception, match="empty queue"):
        first.pop()
    stacked = containers.std.stack["int"]()
    with pytest.raises(Exception, match="empty stack"):
        stacked.pop()
    stacked.push(1)
    other = containers.std.stack["int"]()
    other.push(2)
    stacked.swap(other)
    assert stacked.top() == 2
    ranked = containers.std.priority_queue["int"]()
    with pytest.raises(Exception, match="empty priority_queue"):
        ranked.pop()
    ranked.push(1)
    spare = containers.std.priority_queue["int"]()
    spare.push(5)
    ranked.swap(spare)
    assert ranked.top() == 5


def test_an_optional_prints_says_both_kinds_of_equality_and_takes_a_new_value() -> None:
    """The parts of an optional a translation reaches for: its text, a comparison with
    ``nullopt`` and with another optional, and ``reset``/``emplace``/``swap``."""
    held = optional.optional(5)
    empty = optional.optional()
    assert repr(held) == "optional(5)" and repr(optional.nullopt) == "nullopt"
    assert not optional.nullopt and repr(empty) == "optional(None)"
    assert held == 5 and held != 6 and held == optional.optional(5) and held != empty
    assert held[0] == 5
    with pytest.raises(IndexError, match="an optional holds one value"):
        held[1]
    held.reset()
    assert not held.has_value() and held == optional.nullopt
    assert held.emplace(7) == 7 and held.value() == 7
    other = optional.optional(1)
    held.swap(other)
    assert (held.value(), other.value()) == (1, 7)


def test_a_variant_says_which_alternative_it_holds_and_what_it_is() -> None:
    """``std::variant``: its text, ``index``, ``holds_alternative``, ``valueless`` and ``bool``."""
    kinds = containers.std.variant["int", "double"]
    held = kinds(2.5)
    assert repr(held) == "variant(2.5)"
    assert held.index() == 1 and not held.valueless_by_exception()
    assert held.holds("double") and not held.holds("int")
    assert containers.std.variant_alternative(held) == "double"
    assert containers.std.holds_alternative("int", kinds(1))
    assert containers.std.variant_alternative(3) is None
    assert bool(kinds(1)) and not bool(kinds(0))
    assert kinds.__name__ == "variant<int, double>"
    assert held.__cpp_name__ == "std::variant<int, double>"
    with pytest.raises(TypeError, match="at least one type"):
        containers.std.variant[()]


def test_two_variants_are_equal_when_they_hold_the_same_alternative_and_value() -> None:
    """``v == w``: the alternative and the value, as C++ compares two variants."""
    kinds = containers.std.variant["int", "double"]
    assert kinds(1) == kinds(1) and not (kinds(1) == kinds(2))
    assert kinds(1) != kinds(1.0)  # the alternative differs, so the variants do
    assert kinds(1) != 1


def test_get_of_the_alternative_a_variant_does_not_hold_throws() -> None:
    """``std::get<T>`` and ``std::get<i>``: the value when it is the one asked for, else the
    exception; and a value that is no variant is a tuple of one."""
    kinds = containers.std.variant["int", "double"]
    held = kinds(2.5)
    with pytest.raises(Exception, match="bad_variant_access"):
        containers.std.get["int"](held)
    with pytest.raises(Exception, match="bad_variant_access"):
        containers.std.get[0](held)
    assert containers.std.get[0](kinds(1)) == 1
    with pytest.raises(IndexError, match="holds one value"):
        held[1]
    with pytest.raises(IndexError, match="which has one"):
        containers.std.get[1](3)
    with pytest.raises(TypeError, match="one alternative and one variant"):
        variant_module.get("int", 3, 4)


def test_a_variant_told_a_type_or_a_class_names_the_alternative_that_type_is() -> None:
    """``std::variant`` picks the alternative from a value's Python type, and names the ones a
    class or a ``TString`` stands for as the translator spells them."""
    class Marker:
        """A class of a program's, which a variant may hold as an alternative."""

    kinds = containers.std.variant["string", Marker]
    assert kinds("x").index() == 0
    assert kinds(Marker()).index() == 1
    assert containers.std.get[1](kinds(Marker())) is not None
    with pytest.raises(IndexError, match="which has one"):
        containers.std.get[1](3)  # a lone value is a tuple of one, as C++ makes it
    with pytest.raises(TypeError, match="one alternative and one variant"):
        variant_module.get("int", 3, 4)
    assert optional.optional(1).__deref__() == 1


def test_the_byte_writers_give_text_its_new_head_and_keep_the_tail() -> None:
    """``written_text`` keeps what a byte write did not reach, and ``text_stored`` gives an
    array of characters the numbers of the text it was handed."""
    assert strings.written_text("hi!", chr(97) * 2, 2) == "aa!"
    assert strings.written_text("hi!", "pq", 2) == "pq!"
    std = containers.std
    stored = std.vector["char"]([0, 0, 0])
    printf.text_stored(stored, "pq")
    assert list(stored) == ["p", "q", "\x00"]  # a vector<char> holds characters
    truncated = std.vector["char"]([0, 0, 0])
    printf.text_stored(truncated, "pq", 1)
    assert list(truncated) == ["p", "\x00", "\x00"]
    assert printf.text_stored("old", "new") == "new"
    assert printf.text_stored("old", "new", 2) == "ne"


def test_a_byte_comparison_copy_and_fill_read_text_and_numbers_alike() -> None:
    """``memcmp``, ``memcpy`` and ``memset``: a string's characters or a container's numbers."""
    assert printf.memory_compare("abc", "abd", 3) < 0
    assert printf.memory_compare([1, 2], [1, 2], 2) == 0
    assert printf.memory_compare([1], [1, 2], 2) < 0
    copied = containers.std.vector["int"]([0, 0, 0])
    assert printf.memory_copied(copied, [7, 8], 2) is copied and list(copied)[:2] == [7, 8]
    assert printf.memory_copied("aaa", "pq", 2) == "pqa"
    filled = containers.std.vector["int"]([5, 5])
    assert printf.memory_set(filled, 0, 8, 4) is filled and next(iter(filled)) == 0
    assert printf.memory_set("aa", 0, 2) == "\0\0"
    assert strings.strerror(-1) == "Unknown error: -1"


def test_a_value_pushed_into_a_heap_travels_up_past_every_element_it_outranks() -> None:
    """``std::push_heap`` sifts the new element up through the layers below the top."""
    from xrdroot.cppstd.objects import make_heap_range, push_heap_range

    ranged = containers.std.vector["int"]([10, 9, 8, 7, 6])
    make_heap_range(ranged, 0, None)
    ranged.push_back(20)
    push_heap_range(ranged, 0, None)
    assert ranged[0] == 20


def test_the_adaptors_and_the_templates_say_what_they_hold() -> None:
    """The reprs, lengths and template texts a translated program can print or ask for."""
    queued = containers.std.queue["int"]()
    queued.push(1)
    stacked = containers.std.stack["int"]()
    ranked = containers.std.priority_queue["int"]([1, 2])
    assert repr(queued) == "queue([1])" and len(queued) == 1
    assert repr(stacked).startswith("stack(") and len(stacked) == 0
    assert repr(ranked).startswith("priority_queue(") and len(ranked) == 2
    assert repr(containers.std.queue) == "<std.queue template>"
    assert containers.std.queue("int") is containers.std.queue["int"]  # ``std::queue<int>`` too
    assert containers.std.stack("int") is containers.std.stack["int"]
    assert containers.std.variant("int") is containers.std.variant["int"]
    with pytest.raises(TypeError, match="takes an element type"):
        containers.std.queue[()]
    with pytest.raises(IndexError, match="an iterator is at one element"):
        containers.std.vector["int"]([1]).begin()[1]
    assert containers.std.vector["int"]([1]).begin()[0] == 1


def test_a_priority_queue_sifts_past_a_child_that_outranks_its_brother() -> None:
    """``pop`` compares the two children before it moves one up, and takes the higher."""
    ranked = containers.std.priority_queue["int"]()
    for value in (1, 9, 8, 7):
        ranked.push(value)
    ranked.pop()
    assert ranked.top() == 8
    ranked.push(6)
    ranked.pop()
    assert ranked.top() == 7


def test_a_map_entry_reads_its_two_halves_and_writes_the_second() -> None:
    """``*it`` of a map is a pair: its text, its two items, its length and its index."""
    mapping = containers.std.map["string", "int"]()
    mapping["a"] = 1
    entry = next(iter(mapping.entries()))
    assert repr(entry).startswith("<map<string,int> entry")
    assert list(entry) == ["a", 1] and len(entry) == 2 and entry[1] == 1
    entry.second = 5
    assert mapping["a"] == 5


def test_a_variant_reads_its_value_by_index_and_says_what_an_unknown_alternative_is() -> None:
    """``*v`` and ``v[0]`` are the value; a type with no ``HOLDS`` spelling falls to the first
    alternative, and a ``bool`` is never a class's."""
    kinds = containers.std.variant["int", "double"]
    assert kinds(7).__deref__() == 7 and kinds(7)[0] == 7

    class Marker:
        """A class of a program's."""

    unusual = containers.std.variant["unknown_type", Marker]
    assert unusual(3).index() == 0  # no spelling for it, so the first alternative
    assert unusual(True).index() == 0  # a bool is no class's alternative
    assert containers.std.get[0](unusual(3)) == 3
    raised = variant_module.bad_variant_access()
    assert raised.what() == "bad_variant_access"


def test_get_of_the_alternative_held_answers_the_value_and_a_number_that_is_no_error() -> None:
    """``std::get<T>`` of the alternative held is the value; an error number the platform does
    not know is still text; and a pushed value that outranks nothing stays where it was."""
    kinds = containers.std.variant["int", "long"]
    assert containers.std.get["int"](kinds(2)) == 2
    assert strings.strerror(2 ** 70).startswith("Unknown")
    from xrdroot.cppstd.objects import make_heap_range, push_heap_range

    ranged = containers.std.vector["int"]([9, 1, 2])
    make_heap_range(ranged, 0, None)
    ranged.push_back(0)  # smaller than its parent, so it does not move
    push_heap_range(ranged, 0, None)
    assert list(ranged)[3] == 0


def test_an_allocator_hands_out_a_block_and_takes_it_back() -> None:
    """``std::allocator<T>``: ``allocate`` gives ``n`` values, the rest is what Python owns."""
    block = containers.std.allocator["int"]()
    values = block.allocate(3)
    values[0] = 7
    assert len(values) == 3 and block.max_size() > 0
    assert block.address(values) is values and block.deallocate(values, 3) is None
    assert block.destroy(values) is None and block.construct(values, 9) == 9
    assert block.construct(None, 4) == 4  # a slot that is no list is just the value built
    assert containers.std.allocator["double"]().allocate(1) == [0.0]


def test_char_traits_answers_a_strings_questions() -> None:
    """``std::char_traits<char>``: length, comparison, search, and the character conversions."""
    traits = containers.std.char_traits["char"]
    assert (traits.length("abc"), traits.compare("ab", "ac", 2) < 0) == (3, True)
    assert traits.compare("ab", "ab") == 0
    assert traits.eq("a", "a") and traits.lt("a", "b")
    assert traits.find("abcd", 3, ord("c")) == "cd" and traits.find("abcd", 2, ord("c")) is None
    assert traits.to_char_type(97) == "a" and traits.to_int_type("a") == 97
    assert traits.eof() == -1 and traits.not_eof(-1) == 0 and traits.not_eof(5) == 5
    assert list(traits.assign([None, None], 2, ord("z"))) == ["z", "z"]
    assert list(traits.copy([None, None], "ab", 2)) == ["a", "b"]


def test_an_initializer_list_and_the_other_utility_names_take_their_template() -> None:
    """``initializer_list<T>`` holds its braced list whole or its items one by one; the string
    and functor-tag names are the classes they stand for."""
    from xrdroot.cppstd import stdutil

    listed = containers.std.initializer_list["int"](1, 2)
    assert listed.size() == 2 and listed[0] == 1 and listed[-1] == 2
    assert stdutil.placeholder(1).__repr__() == "_1"
    assert containers.std.basic_string["char"]("x") == "x"
    assert containers.std.unary_function["int", "int"] is stdutil.unary_function
    assert (containers.std.ios_base.beg, containers.std.ios_base.out) == (0, 16)
    assert containers.std.ends == "\0"
    assert stdutil._empty("double") == 0.0 and stdutil._empty("string") == ""
    assert stdutil._empty("7") == 0  # a numeric spelling starts at zero, not at nothing
    assert stdutil._empty("SomeClass") is None  # a class's value is nothing here
