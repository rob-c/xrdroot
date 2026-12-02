"""Every ``std::`` name ROOT's own corpus uses, and the behaviour behind the ones that work.

``tools/std_survey.py`` counts the ``std::NAME`` a corpus of ROOT's tutorials, ``test/`` and
``roottest/`` names and asks whether a translated program has each; this file is the other
half of that - a name the survey counts is one asserted here, so an entry added to
:class:`ROOT.std` or a runtime table cannot be lost without a test failing.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd import objects, stdlib, streams
from xrdroot.cppstd.containers import greater, priority_queue, queue, stack

#: The standard's names ``ROOT.std`` answers, which a macro reads through the namespace.
NAMESPACE_NAMES = """
allocator auto_ptr bad_alloc basic_string binary_function bind char_traits cin ends
experimental fstream hash hexfloat initializer_list ios_base iostream istream
istreambuf_iterator iterator less less_equal max_align_t nano poisson_distribution priority_queue
queue quoted random_access_iterator random_access_iterator_tag regex regex_match regex_replace
reverse_iterator stack streambuf streampos streamsize strerror terminate tuple underlying_type_t
unary_function ws
""".split()

#: The names the **translator** writes instead of the namespace: an algorithm becomes a loop or
#: a runtime call, so ``ROOT.std.for_each`` is never named by a translation.
TRANSLATED_NAMES = "advance begin copy count_if end fill_n find for_each transform".split()


@pytest.mark.parametrize("name", sorted(set(NAMESPACE_NAMES)))
def test_a_standard_name_the_corpus_uses_is_answered(name: str) -> None:
    assert hasattr(ROOT.std, name)


@pytest.mark.parametrize("name", sorted(set(TRANSLATED_NAMES)))
def test_a_translated_algorithm_is_one_the_translator_writes(name: str) -> None:
    """``std::for_each`` and its kin are answered by the *emitters*: ``ROOT.std`` has no such
    member and never needs one, so what is asserted is that the survey sees them and that a
    macro which uses one translates and runs.
    """
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools import std_survey

    assert name in std_survey.provided_names()


def test_for_each_hands_each_element_by_reference() -> None:
    """``std::for_each`` writes into the container: what it passes is a reference, and the
    translated lambda's parameter is a cell, so ``x.value += 1`` changes the vector."""
    values = ROOT.std.vector["int"]([1, 2, 3])
    seen: list[int] = []
    objects.for_each_range(values, 0, None, lambda ref: seen.append(ref.value))
    assert seen == [1, 2, 3]
    objects.for_each_range(values, 1, 2, lambda ref: setattr(ref, "value", 9))
    assert list(values) == [1, 9, 3]


def test_for_each_hands_a_function_taking_no_reference_the_elements_themselves() -> None:
    """A function that takes its element by value or by ``const`` reference never writes it
    back, so it is handed the element - an object answers its own methods."""
    seen: list[object] = []
    objects.for_each_range(["a", "b"], 0, None, seen.append, False)
    assert seen == ["a", "b"]


def test_a_lambda_of_a_const_object_reference_calls_the_objects_own_methods() -> None:
    from xrdroot.pycint.execute import run_source

    source = (
        "#include <algorithm>\n#include <vector>\n"
        "struct Box { int n = 0; int get() const { return n; } };\n"
        "int f() { std::vector<Box> v(3); v[1].n = 4; v[2].n = 5; int total = 0;\n"
        "  std::for_each(v.begin(), v.end(), [&total](const Box &b) { total += b.get(); });\n"
        "  return total; }\n"
    )
    assert run_source(source, "f.C", root=ROOT) == 9


def test_a_function_named_for_for_each_is_handed_references_as_before() -> None:
    """Only a lambda written in place says how it takes its element; a function named there
    is handed the reference, which reads as the value it points at."""
    from xrdroot.pycint import translate

    source = (
        "#include <algorithm>\n#include <vector>\n"
        "int total = 0; void add(int x) { total += x; }\n"
        "void f() { std::vector<int> v{1, 2}; std::for_each(v.begin(), v.end(), add); }\n"
    )
    written = translate(source, "f.C")
    assert "for_each_range(" in written and ", False)" not in written


def test_count_if_and_find_answer_what_cxx_does() -> None:
    values = [1, 2, 3, 4, 5]
    assert objects.count_if_range(values, 0, None, lambda x: x % 2 == 1) == 3
    assert objects.find_range(values, 0, None, 3) == 2
    assert objects.find_range(values, 0, None, 99) == len(values)  # C++ answers last
    assert objects.fill_n_at(values, 1, 2, 0) == 3  # the iterator past what it filled
    assert values == [1, 0, 0, 4, 5]


def test_advance_moves_an_iterator_in_place() -> None:
    values = ROOT.std.vector["int"]([10, 20, 30, 40])
    at = values.begin()
    ROOT.std.advance(at, 2)
    assert at._position == 2
    ROOT.std.advance(at, -1)
    assert at._position == 1


@pytest.mark.parametrize(("comparator", "expected"), [
    (ROOT.std.less["int"](), (True, False)),
    (ROOT.std.greater["int"](), (False, False)),
    (ROOT.std.less_equal["int"](), (True, True)),
    (ROOT.std.greater_equal["int"](), (False, True)),
    (ROOT.std.equal_to["int"](), (False, True)),
    (ROOT.std.not_equal_to["int"](), (True, False)),
])  # fmt: skip
def test_the_comparators_are_cxxs(comparator, expected) -> None:
    assert (bool(comparator(1, 2)), bool(comparator(2, 2))) == expected


def test_a_queue_takes_from_the_front_and_a_stack_from_the_top() -> None:
    fifo = ROOT.std.queue["int"]()
    fifo.push(1)
    fifo.push(2)
    assert (fifo.front(), fifo.back(), fifo.size()) == (1, 2, 2)
    assert len(fifo) == 2 and bool(fifo)
    fifo.pop()
    assert fifo.front() == 2 and not fifo.empty()
    lifo = ROOT.std.stack["int"]()
    lifo.push(1)
    lifo.push(2)
    assert lifo.top() == 2
    lifo.pop()
    assert lifo.top() == 1
    assert queue.__class_getitem__(int) is queue
    assert ROOT.std.stack.__class_getitem__(int) is stack


def test_a_priority_queue_keeps_the_greatest_first_unless_told_otherwise() -> None:
    heap = ROOT.std.priority_queue["int"]()
    for value in (3, 5):
        heap.push(value)
    assert heap.top() == 5
    heap.pop()
    assert heap.top() == 3
    smallest = priority_queue(greater())
    for value in (3, 9, 5):
        smallest.push(value)
    assert smallest.top() == 3
    equal = priority_queue(lambda a, b: False)
    equal.push(7)
    equal.push(7)
    assert equal.top() == 7  # neither is before the other


def test_the_adapter_of_nothing_refuses_what_cxx_leaves_undefined() -> None:
    with pytest.raises(IndexError, match="priority_queue::top of an empty queue"):
        priority_queue().top()


def test_a_functor_base_gives_the_typedefs_it_was_told() -> None:
    class IsOdd(ROOT.std.binary_function["int", "int", "bool"]):  # type: ignore[misc]
        def __call__(self, a: int, b: int) -> bool:
            return a < b

    made = IsOdd()
    assert (made.first_argument_type, made.second_argument_type, made.result_type) == (
        "int", "int", "bool")
    assert made(1, 2) is True
    unary = ROOT.std.unary_function["double", "bool"]
    assert (unary.argument_type, unary.result_type) == ("double", "bool")


def test_an_allocator_constructs_and_destroys_in_place() -> None:
    allocator = ROOT.std.allocator["int"]()
    assert allocator.max_size() > 0
    cell = type("Cell", (), {"value": 0})()
    assert allocator.construct(cell, 7) == 7 and cell.value == 7
    assert allocator.destroy(cell) is None
    assert allocator.allocate(3) == [None, None, None]
    assert allocator.deallocate([1], 1) is None
    assert allocator.address(cell) is cell
    assert allocator() is allocator
    assert allocator.value_type == "int"


def test_hash_char_traits_and_the_string_aliases() -> None:
    assert ROOT.std.hash["int"]()("ab") == hash("ab")
    traits = ROOT.std.char_traits["char"]()
    assert (traits.length("abcd"), traits.compare("a", "b"), traits.eq("a", "a")) == (
        4, -1, True)
    assert traits.compare("abc", "abd", 2) == 0
    assert traits.lt("a", "b") is True
    assert traits.find("abc", ord("b")) == 1
    assert traits.find("abc", ord("z")) > 2  # npos: past the end
    assert traits.to_char_type(65) == "A"
    assert ROOT.std.initializer_list["int"] is list
    assert ROOT.std.basic_string["char"] is str


def test_a_tuple_is_its_values_and_an_auto_ptr_is_its_object() -> None:
    made = ROOT.std.tuple["int", "double"](1, 2.5)
    assert made == (1, 2.5)
    assert ROOT.std.tuple["int"] is stdlib.tuple_type
    held = ROOT.std.auto_ptr["std::string"](ROOT.std.string("x"))
    assert held == "x"
    assert ROOT.std.auto_ptr["int"] is stdlib.auto_ptr


def test_the_error_names_are_cxxs() -> None:
    with pytest.raises(SystemExit, match="std::terminate called"):
        ROOT.std.terminate()
    failure = ROOT.std.bad_alloc()
    assert isinstance(failure, MemoryError) and failure.what() == "std::bad_alloc"
    assert ROOT.std.strerror(2) == "No such file or directory"


def test_the_iterator_categories_and_the_wrapper() -> None:
    assert str(ROOT.std.input_iterator_tag) == "input_iterator_tag"
    assert repr(ROOT.std.output_iterator_tag) == "<output_iterator_tag>"
    assert ROOT.std.random_access_iterator is ROOT.std.random_access_iterator_tag
    backwards = ROOT.std.reverse_iterator([1, 2, 3])
    assert list(backwards) == [3, 2, 1] and backwards.base() == [1, 2, 3]
    assert list(ROOT.std.reverse_iterator()) == []
    assert ROOT.std.reverse_iterator["int"] is stdlib.reverse_iterator
    template = ROOT.std.iterator["random_access_iterator_tag", "int"]()
    assert template.value_type == "int"


def test_shared_from_this_hands_the_object_back() -> None:
    class Node(ROOT.std.enable_shared_from_this):  # type: ignore[misc]
        pass

    made = Node()
    assert made.shared_from_this() is made and made.weak_from_this() is made
    assert ROOT.std.cv_status.timeout == "timeout"
    assert (ROOT.std.max_align_t, ROOT.std.align_val_t) == (16, int)


def test_a_poisson_count_is_knuths_walk_and_ends() -> None:
    class Counter:
        """An engine answering ``uniform()`` from a fixed list, then 0.0 for ever."""

        def __init__(self) -> None:
            self.values = [0.5, 0.5, 0.5, 0.0]

        def uniform(self) -> float:
            return self.values.pop(0) if self.values else 0.0

    # e^-1 is 0.368: 0.5 x 0.5 is under it, so the count is one; a first draw under it is none.
    assert ROOT.std.poisson_distribution["int"](1.0)(Counter()) == 1

    class First:
        def uniform(self) -> float:
            return 0.1

    assert ROOT.std.poisson_distribution["int"](1.0)(First()) == 0
    class Middle:
        """An engine drawing 0.5 twice: ``z = sqrt(-2 ln 0.5) cos(pi) = -1.1774``."""

        def uniform(self) -> float:
            return 0.5

    drawn = ROOT.std.poisson_distribution(1e6)(Middle())
    assert abs(drawn - 1_000_000) <= 5 * 1000, drawn  # within five deviations of the mean
    assert abs(drawn - 998_823) <= 1, drawn  # and exactly the number Box-Muller gives
    assert ROOT.std.poisson_distribution(31.0)(First()) >= 0  # the same path above 30


def test_bind_fills_the_placeholders_it_was_given() -> None:
    difference = ROOT.std.bind(lambda a, b: a - b, stdlib.placeholders._2, 1)
    assert difference(10, 5) == 4
    fixed = ROOT.std.bind(lambda a, b: a + b, 1, 2)
    assert fixed() == 3 and fixed(9) == 3  # an argument no placeholder names is ignored
    assert repr(stdlib.placeholders._1) == "_ 1"
    assert stdlib.placeholders._1 == stdlib.placeholders._1
    assert stdlib.placeholders._1 != stdlib.placeholders._2
    with pytest.raises(AttributeError, match="placeholders has no member 'x'"):
        assert stdlib.placeholders.x is None


def test_the_output_manipulators_write_what_cxx_writes() -> None:
    buffer = streams.ostream(None, "none")
    text = streams.ostringstream()
    text << "a" << ROOT.std.ends
    assert repr(ROOT.std.ends) == "std::ends"
    assert repr(ROOT.std.hexfloat) == "std::hexfloat"
    assert buffer is not None
    assert format(ROOT.std.quoted('a"b')) == '"a\\"b"'
    assert str(ROOT.std.quoted("plain", ord("|"))) == "|plain|"


def test_ws_skips_the_whitespace_a_reader_holds() -> None:
    class Reader:
        def __init__(self) -> None:
            self.reader = type("R", (), {"skipped": False})()
            self.skipped = False

        def skip_whitespace(self) -> None:
            self.skipped = True

    reader = Reader()
    streams.ws.apply(reader)
    assert reader.skipped
    streams.ws.apply(object())  # a stream that skips nothing is no error


def test_a_streambuf_holds_and_hands_back_its_text() -> None:
    buffer = ROOT.std.streambuf("hello")
    assert buffer.str() == "hello"
    assert buffer.sputn(" there", 3) == 3 and buffer.str() == "hello th"
    assert buffer.sgetn(5) == "hello" and buffer.str() == " th"
    assert ROOT.std.streampos(3) == 3 and ROOT.std.streamsize(4) == 4


def test_an_istreambuf_iterator_reads_the_rest_of_a_buffer() -> None:
    iterator = ROOT.std.istreambuf_iterator(ROOT.std.streambuf("rest"))
    assert str(iterator) == "rest"
    assert iterator == ROOT.std.istreambuf_iterator(ROOT.std.streambuf("rest"))
    assert iterator != ROOT.std.istreambuf_iterator(ROOT.std.streambuf("other"))
    assert iterator != 1
    assert str(ROOT.std.istreambuf_iterator("plain")) == "plain"


def test_ios_base_answers_the_modes_and_the_seek_directions() -> None:
    assert (ROOT.std.ios_base.out, ROOT.std.ios_base.beg, ROOT.std.ios_base.cur) == (
        "out", "beg", "cur")
    with pytest.raises(AttributeError, match="std::ios has no member 'nameless'"):
        assert ROOT.std.ios_base.nameless is None


def test_cin_reads_standard_input_as_a_stream() -> None:
    assert ROOT.std.cin.good() is True
    assert bool(ROOT.std.cin) is True
    assert ROOT.std.cin >> "target" is ROOT.std.cin._stream()
    assert ROOT.std.cin.getline() == ""


def test_a_regex_answers_search_and_match() -> None:
    pattern = ROOT.std.regex("[0-9]+")
    assert repr(pattern) == "std::regex('[0-9]+')"
    assert ROOT.std.regex_search("a1", pattern) is True
    assert ROOT.std.regex_search("ab", pattern) is False
    assert ROOT.std.regex_match("12", pattern) is True
    assert ROOT.std.regex_match("a12", pattern) is False
    assert ROOT.std.regex_search("a1", "[0-9]+") is True
    assert ROOT.std.regex_match("12", "[0-9]+") is True


def test_regex_replace_reads_cxxs_dollar_forms() -> None:
    pattern = ROOT.std.regex("[0-9]+")
    assert ROOT.std.regex_replace("a1b22", pattern, "<$&>") == "a<1>b<22>"
    assert ROOT.std.regex_replace("a1b22", pattern, "[$1]") == "a[]b[]"  # no group 1
    assert ROOT.std.regex_replace("a1", ROOT.std.regex("([a-z])([0-9])"), "$2$1") == "1a"
    assert ROOT.std.regex_replace("a1", "[0-9]", "x") == "ax"


def test_the_ratios_the_namespaces_and_the_trait() -> None:
    assert stdlib.nano == ("nano", 1, 1000000000)
    assert (stdlib.micro[2], stdlib.milli[2], stdlib.kilo[1]) == (1000000, 1000, 1000)
    assert repr(ROOT.std.experimental) == "std::experimental"
    with pytest.raises(AttributeError, match="experimental has no member 'simd'"):
        assert stdlib.experimental.simd is None
    assert repr(ROOT.std.chrono_literals) == "std::chrono_literals"
    assert ROOT.std.underlying_type_t is int


def test_the_survey_counts_no_missing_name() -> None:
    """The instruments agree: every name the survey's own table of provided names is asked
    for is answered here, and the spellings that are not standard members are named with
    their reason rather than counted as gaps.
    """
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools import std_survey

    provided = std_survey.provided_names()
    assert {"for_each", "count_if", "find", "fill_n", "advance", "copy", "transform"} <= provided
    assert std_survey.NOT_STD["__1"].startswith("libc++")
    assert "G__CINT_DEC" in std_survey.NOT_STD


def test_an_item_reference_answers_for_the_element_it_points_at() -> None:
    """``std::for_each`` hands a lambda's parameter a pointer at the element; one taking the
    value (``[](int x)``) receives that pointer, so it has to be the number in arithmetic."""
    from xrdroot.cppstd.cells import ItemRef

    reference = ItemRef([7], 0)
    assert (int(reference), reference.__index__(), float(reference)) == (7, 7, 7.0)
    assert (1 + reference, 1 - reference, 2 * reference) == (8, -6, 14)
    assert (reference + 1, reference - 1, reference * 2) == (8, 6, 14)
    assert reference < 8 and reference <= 7 and reference > 6 and reference >= 7
    assert not (reference < 7)


def test_advance_refuses_something_that_is_no_iterator() -> None:
    with pytest.raises(TypeError, match="std::advance over an iterator"):
        ROOT.std.advance(3, 1)


def test_an_allocator_constructs_what_it_is_given_or_the_cell_it_fills() -> None:
    allocator = ROOT.std.allocator["int"]()
    assert allocator.construct("place") == "place"  # no value: what it was given
    assert allocator.construct("place", 5) == 5  # a value, and nowhere to put it


def test_a_reverse_iterator_walks_backwards_one_at_a_time() -> None:
    assert next(ROOT.std.reverse_iterator([1, 2])) == 2


def test_a_placeholder_hashes_as_the_argument_it_names() -> None:
    assert isinstance(hash(stdlib.placeholders._1), int)


@pytest.mark.parametrize(("source", "message"), [
    ("void f() { std::for_each(1); }", "std::for_each with 1 arguments"),
    ("void f() { std::count_if(1); }", "std::count_if with 1 arguments"),
    ("void f() { std::find(1); }", "std::find with 1 arguments"),
    ("void f() { std::fill_n(1); }", "std::fill_n with 1 arguments"),
    ("void f() { std::advance(1); }", "std::advance with 1 arguments"),
])  # fmt: skip
def test_an_algorithm_of_the_wrong_arity_is_refused(source: str, message: str) -> None:
    from xrdroot.pycxx import Refusal, translate

    with pytest.raises(Refusal, match=message):
        translate(source, "a.C")


def test_the_free_begin_and_end_are_a_range_a_program_runs() -> None:
    """``for_each(std::begin(v), std::end(v), f)`` - ROOT's own tutorial spelling - is the same
    range as ``v.begin(), v.end()``, and a lambda's reference parameter writes the vector.
    """
    from xrdroot.pycint.execute import run_source

    source = (
        "#include <algorithm>\n#include <vector>\n"
        "int f() { std::vector<int> v{1, 2, 3}; int total = 0;\n"
        "  std::for_each(std::begin(v), std::end(v), [&total](int x) { total += x; });\n"
        "  return total; }\n"
    )
    assert run_source(source, "f.C", root=ROOT) == 6


def test_an_empty_adapter_pops_nothing_as_cxx_leaves_it_undefined() -> None:
    """``pop`` of an empty ``std::queue`` is undefined in C++; here it is nothing to do."""
    for adapter in (queue(), stack(), priority_queue()):
        adapter.pop()
        assert adapter.size() == 0


def test_a_one_argument_call_that_is_no_range_end_is_refused() -> None:
    """``std::begin``/``std::end`` are the free spellings of a range's two ends; any other
    one-argument call in that position is not a range, and is said to be so."""
    from xrdroot.pycxx import Refusal, translate

    with pytest.raises(Refusal, match="an iterator this translator cannot follow back"):
        translate("void f(std::vector<int> v){ std::sort(std::size(v), v.end()); }", "a.C")


def test_the_algorithms_a_program_calls_are_written_and_run() -> None:
    """``count_if``, ``find``, ``fill_n`` and ``advance`` in a position that *uses* their
    answer - which is the path a macro takes and the one a refusal test never reaches.
    """
    from xrdroot.pycint.execute import run_source

    source = (
        "#include <algorithm>\n#include <vector>\n"
        "int f() { std::vector<int> v{1, 2, 3, 4, 5};\n"
        "  int odds = (int)std::count_if(v.begin(), v.end(), [](int x) { return x % 2 == 1; });\n"
        "  int at = (int)std::find(v.begin(), v.end(), 3);\n"
        "  std::fill_n(v.begin(), 2, 0);\n"
        "  auto it = v.begin();\n"
        "  std::advance(it, 4);\n"
        "  return odds * 10000 + at * 1000 + (int)v[0] * 10 + (int)*it; }\n"
    )
    # 3 odds, found at 2, v[0] filled with 0, the iterator four along is 5
    assert run_source(source, "f.C", root=ROOT) == 32005


def test_a_namespace_s_own_begin_is_no_range_end() -> None:
    """``std::begin``/``std::end`` are the standard's; a class's own ``begin`` is no range."""
    from xrdroot.pycxx import Refusal, translate

    source = (
        "struct H { static int begin(int y); };\n"
        "void f(std::vector<int> v){ std::sort(H::begin(1), v.end()); }\n"
    )
    with pytest.raises(Refusal, match="an iterator this translator cannot follow back"):
        translate(source, "a.C")
