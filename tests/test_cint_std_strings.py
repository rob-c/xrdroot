"""``std::string``'s members that change or search a string, and ``std::transform`` over one."""

from __future__ import annotations

import pytest

from cintfake import fake
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import (
    find_first_not_of,
    find_first_of,
    find_last_not_of,
    find_last_of,
    npos,
    resize,
    tolower,
    toupper,
    transformed,
)


def block(capsys: pytest.CaptureFixture[str], body: str) -> str:
    run_source("{\n" + body + "\n}\n", "t.C", root=fake())
    return capsys.readouterr().out


def test_resize_and_assign_change_the_string_they_are_called_on(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::string s = "abcdef"; s.resize(3); std::string t = "x"; t.assign(s);
    t.resize(5, '-'); printf("%s %s %d\\n", s.c_str(), t.c_str(), (int)t.size());"""
    assert block(capsys, source) == "abc abc-- 5\n"


def test_the_find_of_family_searches_for_any_of_a_set_of_characters(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = r"""std::string p = "/a/b\\c.C";
    printf("%d %d %d %d\n", (int)p.find_last_of("\\/"), (int)p.find_first_of("/"),
           (int)p.find_first_not_of("/a"), (int)p.find_last_not_of("C."));"""
    assert block(capsys, source) == "4 0 3 5\n"


def test_transform_rewrites_a_string_one_character_at_a_time(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """std::string n = "Cable";
    std::transform(n.begin(), n.end(), n.begin(),
                   [](unsigned char c) { return (char)std::tolower(c); });
    printf("%s\\n", n.c_str());"""
    assert block(capsys, source) == "cable\n"


def test_transform_writes_an_array_through_a_pointer_to_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """double a[3] = {1, 2, 3}; double b[3];
    std::transform(a, a + 3, b, [](double x) { return 2 * x; });
    printf("%g %g\\n", b[0], b[2]);
    std::transform(a, a + 2, b + 1, [](double x) { return -x; });
    printf("%g %g %g\\n", b[0], b[1], b[2]);"""
    assert block(capsys, source) == "2 6\n2 -1 -2\n"


def test_transform_writes_a_container_in_place() -> None:
    items = [1, 2, 3]
    assert transformed(items, 0, None, items, 0, lambda x: x * 10) is items
    assert items == [10, 20, 30]
    assert transformed("abc", 1, None, "xyz", 1, toupper) == "xBC"


def test_transform_with_a_second_input_range_writes_the_pair_into_the_place_named() -> None:
    """``std::transform(a1, a2, b1, out, op)`` - the two-range form - is the pair of the two
    ranges written through ``out``, which is what the statement does."""
    source = """void t() { std::vector<int> a{1}, b{2}, out(1);
    std::transform(a.begin(), a.end(), b.begin(), out.begin(),
                   [](int x, int y) { return x + y; }); }"""
    text = translate(source, "t.C")
    assert "transform_binary_range(" in text


def test_the_runtime_string_searches_give_npos_when_nothing_is_found() -> None:
    assert find_first_of("abc", "xyz") == npos and find_last_of("abc", "xyz") == npos
    assert find_first_not_of("aaa", "a") == npos and find_last_not_of("aaa", "a") == npos
    assert find_last_of("a/b/c", "/", 2) == 1
    assert resize("ab", 4) == "ab\0\0"
    assert tolower(ord("Q")) == ord("q") and tolower(200) == 200 and toupper(200) == 200


def test_c_str_of_a_string_whose_type_is_not_known_is_the_string() -> None:
    text = translate("void t() { printf(\"%s\", ss.str().c_str()); p->c_str(); }", "t.C")
    assert "printf('%s', cstr(ROOT.ss.str()))" in text and "ROOT.p.c_str()" in text


def test_a_character_of_a_tstring_is_the_number_cpp_gives(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """TString s = "ulong"; if (s[0] == 'u') printf("%d %c\\n", s[1], s[2]);"""
    run_source("{\n" + source + "\n}\n", "t.C")
    assert capsys.readouterr().out == "108 o\n"


def test_a_tstring_gives_its_characters_as_a_view_and_as_data() -> None:
    """``View`` is the ``std::string_view`` a ``TString`` is read through, which here is the
    string itself: a Python ``str`` shares nothing that could be changed under it, which is
    what a view is for. ``gtest/net/net/testParallelMergingFile`` builds a ``std::string``
    from one."""
    from xrdroot.pyroot.core.strings import TString

    held = TString("parallelMergeTest")
    assert (held.View(), held.Data(), str(held)) == (
        "parallelMergeTest", "parallelMergeTest", "parallelMergeTest")
