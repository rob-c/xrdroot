"""The standard library C++ programs reach for: containers' members, algorithms, tuples.

Each test runs a block the way a macro runs one and reads what it wrote, so the test pins
the answer a C++ program would see rather than the Python the translation happens to be.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint import Refusal, translate
from xrdroot.pycint.execute import run_source


def block(capsys: pytest.CaptureFixture[str], body: str) -> str:
    """Run a block against the real ``ROOT`` namespace, whose ``std`` is the one a macro sees."""
    run_source("{\n" + body + "\n}\n", "t.C", root=ROOT)
    return capsys.readouterr().out


def test_erasing_a_vector_shrinks_it_from_the_place_or_the_range_it_names(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<int> v{1,2,3,4,5};
    v.erase(v.begin() + 1);
    printf("%d %d %d\\n", (int)v.size(), v[1], v.back());
    v.erase(v.begin(), v.begin() + 2);
    printf("%d %d\\n", (int)v.size(), v.front());"""
    assert block(capsys, source) == "4 3 5\n2 4\n"


def test_a_vector_compares_its_elements_and_swaps_them_with_another(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<int> a{1,2}, b{1,3};
    printf("%d %d %d %d\\n", a == b, a != b, a < b, b > a);
    a.swap(b);
    printf("%d %d\\n", a[1], b[1]);"""
    assert block(capsys, source) == "0 1 1 1\n3 2\n"


def test_assign_can_give_a_vector_a_count_of_one_value(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<int> v; v.assign(3, 7);
    printf("%d %d\\n", (int)v.size(), v[2]);
    std::vector<int> w; w.assign(v);
    printf("%d %d\\n", (int)w.size(), w[0]);"""
    assert block(capsys, source) == "3 7\n3 7\n"


def test_a_reverse_walk_reads_the_elements_backwards(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<int> v{1,2,3};
    for (auto it = v.rbegin(); it != v.rend(); ++it) printf("%d", *it);
    printf("\\n");
    std::set<int> s{2, 3};
    for (auto it = s.rbegin(); it != s.rend(); ++it) printf("%d", *it);
    printf("\\n");"""
    assert block(capsys, source) == "321\n32\n"


def test_a_map_and_a_set_answer_the_bounds_of_a_key(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::map<std::string,int> m{{"a",1},{"c",3}};
    printf("%s %s\\n", m.lower_bound("b")->first.c_str(), m.upper_bound("a")->first.c_str());
    std::set<int> s{1, 3, 5};
    printf("%d %d %d %d\\n", *s.lower_bound(2), *s.upper_bound(1),
           (s.find(3) != s.end()), (s.find(4) == s.end()));"""
    assert block(capsys, source) == "c c\n3 3 1 1\n"


def test_a_tuple_holds_one_of_each_type_and_get_reads_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::tuple<int,std::string,double> t(1, "x", 0.5);
    printf("%d %s %g\\n", std::get<0>(t), std::get<1>(t).c_str(), std::get<2>(t));
    auto u = std::make_tuple(2, 3.5);
    printf("%d %g\\n", std::get<0>(u), std::get<1>(u));"""
    assert block(capsys, source) == "1 x 0.5\n2 3.5\n"


def test_counting_and_the_every_questions_read_a_container_in_one_pass(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<int> v{1,2,2,3};
    printf("%d %d\\n", (int)std::count(v.begin(), v.end(), 2),
           (int)std::count_if(v.begin(), v.end(), [](int x) { return x > 1; }));
    printf("%d %d %d\\n", std::all_of(v.begin(), v.end(), [](int x) { return x > 0; }),
           std::any_of(v.begin(), v.end(), [](int x) { return x == 3; }),
           std::none_of(v.begin(), v.end(), [](int x) { return x > 9; }));"""
    assert block(capsys, source) == "2 3\n1 1 1\n"


def test_find_unique_and_remove_are_the_places_the_erase_idiom_hands_over(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<int> v{1,2,3,4};
    auto it = std::find(v.begin(), v.end(), 3);
    printf("%d %d\\n", (it != v.end()), *it);
    std::vector<int> d{1,2,2,3,3};
    d.erase(std::unique(d.begin(), d.end()), d.end());
    for (int x : d) printf("%d", x);
    printf("\\n");
    d.erase(std::remove(d.begin(), d.end(), 2), d.end());
    for (int x : d) printf("%d", x);
    printf("\\n");"""
    assert block(capsys, source) == "1 3\n123\n13\n"


def test_rotate_nth_element_and_partial_sort_move_a_range_about(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<int> r{1,2,3,4,5};
    std::rotate(r.begin(), r.begin() + 2, r.end());
    for (int x : r) printf("%d", x);
    printf("\\n");
    std::vector<int> w{5,1,4,2,3};
    std::partial_sort(w.begin(), w.begin() + 3, w.end());
    for (int x : w) printf("%d", x);
    printf("\\n");
    std::vector<int> n{5,1,4,2,3};
    std::nth_element(n.begin(), n.begin() + 2, n.end());
    printf("%d\\n", n[2]);"""
    assert block(capsys, source) == "34512\n12345\n3\n"


def test_inner_product_bounds_and_fill_answer_what_the_algorithm_says(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<int> v{1,2,3};
    printf("%d\\n", std::inner_product(v.begin(), v.end(), v.begin(), 0));
    printf("%d %d\\n", *std::lower_bound(v.begin(), v.end(), 2),
           std::binary_search(v.begin(), v.end(), 9));
    std::vector<int> f(3);
    std::fill(f.begin(), f.end(), 7);
    for (int x : f) printf("%d", x);
    printf("\\n");
    printf("%d %d\\n", *std::max_element(v.begin(), v.end()),
           *std::min_element(v.begin(), v.end()));"""
    assert block(capsys, source) == "14\n2 0\n777\n3 1\n"


def test_a_duration_counts_in_its_own_ticks_and_casts_as_chrono_casts(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``using namespace std::chrono`` brings ``milliseconds`` in by name, and a cast to
    ``seconds`` truncates toward zero, as ``duration_cast`` does."""
    source = """using namespace std::chrono;
    milliseconds ms(1500);
    seconds s = duration_cast<seconds>(ms);
    printf("%d %d %d %d\\n", (int)ms.count(), (int)s.count(),
           ms > s, ms == milliseconds(1500));"""
    assert block(capsys, source) == "1500 1 1 1\n"


def test_a_wide_twister_and_its_distributions_are_libcxxs_numbers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::mt19937_64 big(42);
    std::uniform_int_distribution<int> die(1, 6);
    std::cout << big() << std::endl;
    std::cout << die(big) << std::endl;"""
    assert block(capsys, source) == "13930160852258120406\n1\n"


def test_a_shared_pointer_counts_the_owners_it_gained_and_gave_back(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """auto p = std::make_shared<int>(7);
    auto q = p;
    printf("%d %d %d\\n", *p, (int)p.use_count(), p == q);
    q.reset();
    printf("%d\\n", (int)p.use_count());"""
    assert block(capsys, source) == "7 2 1\n1\n"


def test_an_int_wraps_at_its_width_and_an_unsigned_comes_round_from_below(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """int a = 2000000000; a = a + a;
    unsigned u = 4000000000u; u = u + u;
    unsigned v = 0; v = v - 1;
    int p = 1; for (int i = 0; i < 31; ++i) p *= 2;
    printf("%d %u %u %d %d\\n", a, u, v, p, p - 1);"""
    assert block(capsys, source) == "-294967296 3705032704 4294967295 -2147483648 2147483647\n"


def test_a_compound_assignment_that_cannot_overflow_is_left_to_python(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``&``, ``|``, ``^`` and ``>>`` cannot carry past the width, so no wrap is written."""
    source = """int a = 12;
    a &= 10; a |= 1; a ^= 4; a >>= 1;
    printf("%d\\n", a);"""
    assert block(capsys, source) == "6\n"


def test_clamp_holds_a_value_between_its_two_bounds(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """printf("%d %d %d\\n", std::clamp(15, 0, 10), std::clamp(-5, 0, 10),
           std::clamp(5, 0, 10));"""
    assert block(capsys, source) == "10 0 5\n"


def test_a_functor_from_functional_folds_the_range_it_is_given(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<int> v{1,2,3,4};
    printf("%d\\n", std::accumulate(v.begin(), v.end(), 1, std::multiplies<int>()));
    printf("%d\\n", std::accumulate(v.begin(), v.end(), 0, std::plus<int>()));"""
    assert block(capsys, source) == "24\n10\n"


def test_the_stream_flags_of_showbase_and_uppercase_change_how_a_number_is_written(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::cout << std::showbase << std::hex << 255 << " " << std::oct << 8
              << std::dec << 42 << std::endl;
    std::cout << std::hex << std::uppercase << 48879 << std::nouppercase
              << std::showbase << std::dec << std::endl;"""
    assert block(capsys, source) == "0xff 01042\n0XBEEF\n"


def test_a_complex_number_answers_its_norm_its_argument_and_its_conjugate(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::complex<double> z(1, 2);
    printf("%g %g %g\\n", std::norm(z), std::arg(z), std::conj(z).imag());
    printf("%g\\n", std::isnan(std::nan("")));"""
    assert block(capsys, source) == "5 1.10715 -2\n1\n"


def test_a_string_bounds_check_compares_a_substring_and_reads_its_ends(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::string s = "abcdef";
    printf("%c%c %d %d\\n", s.front(), s.back(),
           s.compare(0,2,"abd"), s.compare("abc"));
    try { s.at(9); } catch (std::out_of_range &e) { printf("oor\\n"); }
    printf("%d\\n", std::stoi("42"));"""
    assert block(capsys, source) == "af -1 1\noor\n42\n"


def test_a_conversion_out_of_an_ints_range_throws_out_of_range(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """try { std::stoi("99999999999999999999"); }
    catch (std::out_of_range &e) { printf("oor\\n"); }
    try { std::stol("999999999999999999999999"); }
    catch (std::out_of_range &e) { printf("long\\n"); }
    printf("%ld\\n", std::stol("123456789012"));"""
    assert block(capsys, source) == "oor\nlong\n123456789012\n"


def test_the_character_classes_are_cs_ascii_ones_and_take_either_form_of_a_char(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """printf("%d %d %d %d\\n", std::isdigit('7'), std::isdigit('a'),
           std::isspace(' '), std::isalpha('a'));
    printf("%d %d %d\\n", std::isalnum('_'), std::ispunct('!'), std::iscntrl('\\n'));
    printf("%c%c\\n", std::toupper('x'), std::tolower('Y'));
    std::vector<char> v{'q'};
    printf("%d %d\\n", (int)std::isdigit(v[0]), std::isprint(v[0]));"""
    assert block(capsys, source) == "1 0 1 1\n0 1 1\nXy\n0 1\n"


@pytest.mark.parametrize(
    ("call", "why"),
    [
        ("std::find(v.begin(), v.end())", r"std::find with 2 arguments"),
        ("std::unique(v.begin())", r"std::unique with 1 arguments"),
        ("std::remove(v.begin(), v.end())", r"std::remove with 2 arguments"),
        ("std::all_of(v.begin(), v.end())", r"std::all_of with 2 arguments"),
        ("std::lower_bound(v.begin(), v.end())", r"std::lower_bound with 2 arguments"),
        ("std::fill(v.begin(), v.end())", r"std::fill with 2 arguments"),
        ("std::max_element(v.begin())", r"std::max_element with 1 arguments"),
        ("std::inner_product(v.begin(), v.end(), v.begin())", r"std::inner_product with 3"),
        ("std::rotate(v.begin(), v.begin())", r"std::rotate with 2 arguments"),
        ("std::rotate(v.begin(), w.begin(), v.end())", r"a rotate place that is not in the range"),
        ("std::count(v.begin(), v.end())", r"std::count with 2 arguments"),
        ("std::clamp(1, 0)", r"std::clamp with 2 arguments"),
    ],
)
def test_an_algorithm_given_the_wrong_arguments_is_refused_by_name(call: str, why: str) -> None:
    """A macro that asks an algorithm for something it does not take is refused where it is
    written, with the name and the count, rather than left to fail inside the runtime."""
    source = "void t() { std::vector<int> v{1}; std::vector<int> w{2}; auto x = " + call + "; }"
    with pytest.raises(Refusal, match=why):
        translate(source, "t.C")


def test_a_float_and_a_double_read_a_char_vectors_text_element_as_its_number(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<char> v{'7'};
    double d = v[0]; float f = v[0];
    printf("%g %g %d\\n", d, f, (int)std::isdigit(v[0]));"""
    assert block(capsys, source) == "55 55 1\n"


def test_a_char_vectors_element_converts_to_an_int_as_its_number(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<char> v{'7'};
    int n = v[0];
    printf("%d %c\\n", n, (char)n);"""
    assert block(capsys, source) == "55 7\n"


def test_a_strings_members_that_answer_a_char_read_as_one_in_a_stream(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::string s = "ab";
    std::cout << s.front() << s.back() << s.at(1) << " " << s.compare(0, 1, "a") << std::endl;"""
    assert block(capsys, source) == "abb 0\n"


def test_a_range_loop_over_a_temporary_string_writes_into_the_temporary(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::string s = "ab";
    for (char &c : std::string(s)) c = c + 1;
    printf("%s\\n", s.c_str());"""
    assert block(capsys, source) == "ab\n"


def test_arithmetic_on_a_char_vectors_element_is_on_its_number(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::vector<char> v{'7'};
    int n = v[0] - '0';
    printf("%d\\n", n);"""
    assert block(capsys, source) == "7\n"


def test_sprintf_with_its_count_used_writes_the_buffer_and_answers_its_length(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``sprintf``'s result is the number of characters it wrote, which is the length of the
    text it put in the buffer - so the buffer is given its text and ``len`` of it is the
    answer, in one Python expression."""
    source = """char b[32];
    int n = sprintf(b, "%d-%s", 7, "ab");
    printf("%s %d\\n", b, n);"""
    assert block(capsys, source) == "7-ab 4\n"


def test_a_string_writer_gives_its_buffer_the_text_and_answers_the_length() -> None:
    """``snprintf`` answers the length the whole text has while cutting the buffer to its size,
    which is one expression with three steps; a buffer that is a caller's memory cannot be given
    its text back at all, which is refused rather than half-written."""
    text = translate('void t() { char b[8]; int n = snprintf(b, 4, "%d", 1); }', "t.C")
    assert "snprintf_text(" in text and "len(" in text
    with pytest.raises(Refusal, match=r"its buffer is not a variable of this function"):
        translate('void t(char *out) { int n = sprintf(out, "%d", 1); }', "t.C")
    with pytest.raises(Refusal, match=r"sprintf\(\) with fewer than 2 arguments"):
        translate("void t() { char b[8]; int n = sprintf(b); }", "t.C")


def test_a_smart_pointer_member_this_kit_cannot_answer_is_refused_by_name() -> None:
    """``use_count``, ``reset``, ``get`` and ``release`` are the ones it does answer."""
    with pytest.raises(Refusal, match=r"the smart pointer's swap\(\)"):
        translate("void t() { auto p = std::make_shared<int>(1); long n = p.swap(3); }", "t.C")


def test_every_spelling_of_a_braced_vector_builds_the_elements_cpp_builds(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``v{{a, b}}``, ``v({{a, b}})`` and ``v({a, b})`` are one list of elements however the
    brace elision split them, and an element that is itself a list keeps its own list."""
    source = """struct Point { int x; double y; };
    std::vector<Point> one{{1, 2.0}};
    std::vector<Point> two({{3, 4.0}, {5, 6.0}});
    std::vector<int> flat({1, 2, 3});
    std::vector<std::vector<int>> grid{{1, 2, 3}};
    printf("%d %d %g %d %d %d\\n", (int)one.size(), (int)two.size(), two[1].y,
           (int)flat.size(), (int)grid.size(), grid[0][2]);"""
    assert block(capsys, source) == "1 2 6 3 1 3\n"


def test_a_braced_vector_of_whole_elements_keeps_them_as_they_are(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """struct Point { int x; };
    Point one; one.x = 5;
    std::vector<Point> v{one};
    printf("%d %d\\n", (int)v.size(), v[0].x);"""
    assert block(capsys, source) == "1 5\n"


def test_a_range_loop_over_a_temporary_string_changes_nothing_it_could_read_again(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::string source = "ab";
    for (char &c : source) c = c + 1;
    printf("%s\\n", source.c_str());"""
    assert block(capsys, source) == "bc\n"


def test_a_vector_of_a_program_struct_is_filled_from_braces_as_cpp_fills_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """struct Point { int x; double y; };
    std::vector<Point> v{{3,1.5},{1,2.5}};
    std::sort(v.begin(), v.end(), [](const Point &a, const Point &b) { return a.x < b.x; });
    for (auto &p : v) printf("%d:%g ", p.x, p.y);
    printf("\\n");
    v.push_back({9, 0.5});
    printf("%d %d\\n", (int)v.size(), v[2].x);"""
    assert block(capsys, source) == "1:2.5 3:1.5 \n3 9\n"


def test_a_loop_that_writes_a_strings_characters_changes_the_string(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::string s = "abc";
    for (char &c : s) c = c + 1;
    printf("%s\\n", s.c_str());
    int total = 0;
    for (char c : s) total += c - 'a';
    printf("%d\\n", total);"""
    assert block(capsys, source) == "bcd\n6\n"


def test_a_char_map_key_and_a_char_comparison_read_as_characters_where_cpp_does(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::map<char,int> m; m['a'] = 1; m['b'] = 2;
    for (auto &kv : m) std::cout << kv.first << kv.second;
    std::cout << std::endl;
    char c = 'q';
    printf("%d %d %d\\n", c == 'q', c < 'r', (int)c);"""
    assert block(capsys, source) == "a1b2\n1 1 113\n"


def test_a_floating_division_by_zero_is_cs_infinity_and_not_an_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """double z = 0.0;
    printf("%g %g %g\\n", 1.0/0.0, -1.0/0.0, 1.0/z);
    printf("%g\\n", 0.0/0.0);"""
    assert block(capsys, source) == "inf -inf inf\nnan\n"


def test_the_other_algorithm_families_run_the_way_the_macro_writes_them(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The bounds with a comparator, the merges and set operations, the partitions, the heaps,
    the two-range searches and the scans: each written as a macro writes it, and its answer."""
    source = """std::vector<int> v{1, 3, 3, 5};
    printf("%d %d\\n", (int)(std::upper_bound(v.begin(), v.end(), 3) - v.begin()),
           (int)(std::lower_bound(v.begin(), v.end(), 3) - v.begin()));
    auto lower_is_greater = [](int a, int b) { return a > b; };
    std::vector<int> d{5, 3, 3, 1};
    printf("%d\\n", (int)(std::lower_bound(d.begin(), d.end(), 3, lower_is_greater) - d.begin()));
    std::vector<int> other{2, 3, 6};
    std::vector<int> both;
    std::set_union(v.begin(), v.end(), other.begin(), other.end(), std::back_inserter(both));
    printf("%d %d\\n", (int)both.size(), both[2]);
    std::vector<int> common;
    std::set_intersection(v.begin(), v.end(), other.begin(), other.end(),
                          std::back_inserter(common));
    printf("%d\\n", (int)common.size());
    auto positive = [](int n) { return n > 0; };
    printf("%d %d\\n", std::includes(v.begin(), v.end(), other.begin(), other.end()),
           std::is_partitioned(v.begin(), v.end(), positive));
    auto split = std::partition(v.begin(), v.end(), positive);
    printf("%d %d\\n", (int)(split - v.begin()),
           (int)(std::partition_point(v.begin(), v.end(), positive) - v.begin()));
    std::vector<int> h{3, 1, 4, 1, 5};
    std::make_heap(h.begin(), h.end());
    printf("%d %d\\n", h.front(), std::is_heap(h.begin(), h.end()));
    std::sort_heap(h.begin(), h.end());
    printf("%d %d\\n", h.front(), h.back());
    auto pair = std::minmax_element(v.begin(), v.end());
    printf("%d %d\\n", *pair.first, *pair.second);
    printf("%d %d\\n", std::minmax(3, 5).first, std::minmax({4, 2, 8}).second);
    std::vector<int> w{1, 2, 3, 1, 2};
    std::vector<int> three{1, 2};
    printf("%d %d %d\\n", (int)(std::find_first_of(w.begin(), w.end(), three.begin(),
                                                   three.end()) - w.begin()),
           (int)(std::search(w.begin(), w.end(), three.begin(), three.end()) - w.begin()),
           (int)(std::find_end(w.begin(), w.end(), three.begin(), three.end()) - w.begin()));
    printf("%d %d\\n", (int)(std::adjacent_find(w.begin(), w.end()) - w.begin()),
           std::lexicographical_compare(three.begin(), three.end(), w.begin(), w.end()));
    printf("%d %d\\n", std::equal(three.begin(), three.end(), w.begin()),
           (int)(std::mismatch(three.begin(), three.end(), w.begin()).first - three.begin()));
    std::vector<int> copied;
    std::copy_if(w.begin(), w.end(), std::back_inserter(copied), [](int n) { return n > 1; });
    std::vector<int> runs;
    std::unique_copy(w.begin(), w.end(), std::back_inserter(runs));
    printf("%d %d\\n", (int)copied.size(), (int)runs.size());
    std::vector<int> sums;
    std::partial_sum(w.begin(), w.end(), std::back_inserter(sums));
    printf("%d %d\\n", sums[1], std::accumulate(w.begin(), w.end(), 0));
    std::vector<int> gaps;
    std::adjacent_difference(w.begin(), w.end(), std::back_inserter(gaps));
    printf("%d %d\\n", gaps[1], std::gcd(12, 18));
    auto it = w.begin();
    std::advance(it, 2);
    printf("%d %d %d\\n", *it, *std::next(it), *std::prev(it, 2));
    printf("%d\\n", (int)std::distance(w.begin(), w.end()));"""
    assert block(capsys, source) == (
        "3 1\n1\n6 3\n1\n0 1\n4 4\n5 1\n1 5\n1 5\n3 8\n0 0 3\n5 1\n1 2\n3 5\n3 9\n"
        "1 6\n3 1 1\n5\n"
    )


@pytest.mark.parametrize(
    ("call", "why"),
    [
        ("std::merge(v.begin(), v.end(), w.begin(), w.end())", r"std::merge with 4 arguments"),
        ("std::set_union(v.begin(), v.end(), w.begin(), w.end())", r"std::set_union with 4"),
        ("std::includes(v.begin(), v.end(), w.begin())", r"std::includes with 3 arguments"),
        ("std::partition(v.begin(), v.end())", r"std::partition with 2 arguments"),
        ("std::is_partitioned(v.begin(), v.end())", r"std::is_partitioned with 2 arguments"),
        ("std::make_heap(v.begin())", r"std::make_heap with 1 arguments"),
        ("std::minmax_element(v.begin())", r"std::minmax_element with 1 arguments"),
        ("std::minmax(1, 2, 3)", r"std::minmax with 3 arguments"),
        ("std::lexicographical_compare(v.begin(), v.end(), w.begin())", r"with 3 arguments"),
        ("std::equal(v.begin())", r"std::equal with 1 arguments"),
        ("std::mismatch(v.begin())", r"std::mismatch with 1 arguments"),
        ("std::find_first_of(v.begin(), v.end(), w.begin())", r"with 3 arguments"),
        ("std::adjacent_find(v.begin())", r"std::adjacent_find with 1 arguments"),
        ("std::copy_if(v.begin(), v.end(), w.begin())", r"std::copy_if with 3 arguments"),
        ("std::unique_copy(v.begin(), v.end(), w.begin(), 1, 2)", r"with 5 arguments"),
        ("std::replace_if(v.begin(), v.end(), 1)", r"std::replace_if with 3 arguments"),
        ("std::swap_ranges(v.begin(), w.begin())", r"std::swap_ranges with 2 arguments"),
        ("std::transform(v.begin(), v.end(), w.begin(), v.begin(), 1, 2)", r"of two ranges"),
        ("std::partial_sum(v.begin(), v.end())", r"std::partial_sum with 2 arguments"),
        ("std::gcd(1)", r"std::gcd with 1 arguments"),
        ("std::upper_bound(v.begin(), v.end())", r"std::upper_bound with 2 arguments"),
        ("std::equal_range(v.begin(), v.end(), 1, 2, 3)", r"std::equal_range with 5"),
        ("std::next(v.begin(), 1, 2)", r"std::next with 3 arguments"),
        ("std::distance(v.begin())", r"std::distance with 1 arguments"),
        ("std::advance(v.begin())", r"std::advance with 1 arguments"),
        ("std::memcmp(v.begin(), v.end())", r"std::memcmp with 2 arguments"),
        ("std::memset(1, 2, 3)", r"memset\(\) into memory this translator does not own"),
        ("std::strcpy(w.begin(), v.begin())", r"its buffer is not a variable of this function"),
        ("std::strncpy(w.begin(), v.begin())", r"std::strncpy with 2 arguments"),
    ],
)  # fmt: skip
def test_a_standard_call_given_the_wrong_arguments_is_refused_by_name(call: str, why: str) -> None:
    """Every one of the standard's calls this kit writes says what it takes, and refuses the
    rest where the macro wrote them rather than failing inside the runtime."""
    source = (
        "void t() { std::vector<int> v{1}; std::vector<int> w{2};"
        " auto x = " + call + "; }"
    )
    with pytest.raises(Refusal, match=why):
        translate(source, "t.C")


def test_a_character_array_takes_the_text_c_writes_into_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``snprintf`` truncating to the buffer and answering the whole length, ``strcpy``,
    ``strncpy``, ``strcat``, ``memset``, ``memcpy`` and ``memcmp`` over text and numbers."""
    source = """char buffer[8];
    int n = snprintf(buffer, 4, "%s", "abcdef");
    printf("%d %s\\n", n, buffer);
    strcpy(buffer, "hi");
    printf("%s\\n", buffer);
    strcat(buffer, "!");
    strncpy(buffer, "xyz", 1);
    buffer[1] = 0;
    printf("%s\\n", buffer);
    char copy[8];
    memset(copy, 'a', 3);
    copy[3] = 0;
    memcpy(copy, "pq", 2);
    printf("%s %d\\n", copy, memcmp("abc", "abd", 3) < 0);
    int cells[2] = {5, 5};
    memset(cells, 0, 8);
    printf("%d %d\\n", cells[0], cells[1]);
    std::vector<int> numbers{5, 5};
    std::memset(numbers.data(), 0, 8);
    printf("%d %d\\n", numbers[0], numbers[1]);"""
    assert block(capsys, source) == "6 abc\nhi\nx\npqa 1\n0 0\n0 0\n"
