"""``<regex>`` over Python's ``re``: the pattern, the results a search fills, and the searches."""

from __future__ import annotations

import pytest

from xrdroot.cppstd import regex as regex_module
from xrdroot.cppstd.regex import (
    match_results,
    regex,
    regex_constants,
    regex_match,
    regex_replace,
    regex_search,
    sub_match,
    text_of,
)


class Literal:
    """A ``TString``-like value: text a search reads through ``Data()``."""

    def __init__(self, text: str) -> None:
        self._text = text

    def Data(self) -> str:
        return self._text


class Stringy:
    """A ``std::string``-like value, whose text a search reads through ``c_str()``."""

    def __init__(self, text: str) -> None:
        self._text = text

    def c_str(self) -> str:
        return self._text


def test_a_pattern_compiles_with_the_flags_a_macro_writes_and_says_how_many_groups() -> None:
    """``std::regex``: the pattern compiled, ``mark_count`` the groups, and the flags it keeps."""
    folded = regex("ab", regex.icase)
    assert repr(folded) == "regex('ab')" and folded.flags_value() == regex.icase
    assert reformatch(folded, "AB")
    multiline = regex("^b", regex.multiline)
    found = multiline.compiled.search("a\nb")
    assert found is not None
    assert regex("(a)(b)").mark_count() == 2
    assert regex_constants.icase == regex.icase
    assert repr(match_results()) == "match_results([])"
    filled = match_results()
    assert regex_match("ab", filled, regex("a.")) and filled[0].str() == "ab"
    assert not regex_match("abc", regex("a."))


def reformatch(pattern: regex, text: str) -> bool:
    """Does ``pattern`` match the whole of ``text``?"""
    return regex_match(text, pattern)


def test_a_search_fills_the_results_a_caller_gave_it() -> None:
    """``regex_search`` with a ``std::smatch`` fills it: the groups, their places and the text
    around them, which is what a macro reads afterwards."""
    held = match_results()
    assert regex_search("abc123", held, regex("([a-z]+)([0-9]+)"))
    assert held.ready() and not held.empty() and held.size() == 3
    assert held[0].str() == "abc123" and held.str(1) == "abc" and held.str(2) == "123"
    assert (held.length(1), held.position(2)) == (3, 3)
    assert held.prefix().str() == "" and held.suffix().str() == ""
    assert [each.str() for each in held.begin()] == ["abc123", "abc", "123"]
    assert held.end() == []


def test_a_search_without_a_match_to_fill_answers_the_question_only() -> None:
    """``regex_search(s, re)``: whether the pattern is anywhere in the text, and no results."""
    assert regex_search("abc", regex("b"))
    assert not regex_search("abc", regex("z"))
    empty = match_results()
    assert not empty.ready() and empty.empty() and empty.size() == 0
    assert empty.prefix().str() == "" and empty.suffix().str() == ""


def test_a_group_that_did_not_take_part_in_the_match_is_no_text() -> None:
    """``std::sub_match``: the text it matched, its length and where it began, and its text."""
    absent = match_results()
    regex_search("ab", absent, regex("(a)(z)?"))
    assert absent.size() == 3 and not absent[2] and absent[2].str() == ""
    assert absent[2].position() == -1
    assert repr(absent[1]).startswith("sub_match('a')")
    assert sub_match("hi", 2) == "hi" and sub_match() != "hi"
    assert hash(sub_match("hi", 0)) == hash("hi")
    assert sub_match("hi", 0).length() == 2


def test_a_search_reads_a_string_a_tstring_and_text_alike() -> None:
    """The subject may be a ``str``, a ``TString``'s ``Data()`` or a ``std::string``'s ``c_str``."""
    assert text_of("plain") == "plain"
    assert text_of(Literal("data")) == "data"
    assert text_of(Stringy("cstr")) == "cstr"
    assert text_of(3) == "3"


def test_a_replacement_reads_c_plus_plus_s_dollar_formats() -> None:
    """``std::regex_replace``: ``$1``, ``$&``, ``$$``, several digits, a backslash, and only the
    first match when the caller asks for that."""
    pattern = regex("([a-z]+)@([a-z]+)")
    assert regex_replace("me@here", pattern, "$2:$1") == "here:me"
    assert regex_replace("a1b2", regex("[0-9]"), "<$&>") == "a<1>b<2>"
    assert regex_replace("x", regex("x"), "$$") == "$"
    assert regex_replace("a", regex("a"), "\\n") == "\n"  # a backslash is C++'s escape
    assert regex_replace("a1b2", regex("[0-9]"), "#", regex_constants.format_first_only) == "a#b2"
    grouped = regex("(a)(b)(c)(d)(e)(f)(g)(h)(i)(j)(k)")
    assert regex_replace("abcdefghijk", grouped, "$11") == "k"
    assert regex_replace("a", regex("a"), "$x") == "x"  # a dollar before anything else is that
    assert regex_replace("a", regex("a"), "x$") == "x$"  # a dollar at the very end is one too


def test_the_searches_refuse_what_they_do_not_read() -> None:
    """A search without a pattern, and a replacement without one, say what they take."""
    with pytest.raises(TypeError, match="regex_search here reads a string, a pattern"):
        regex_search("abc")
    with pytest.raises(TypeError, match="regex_match here reads a string, a pattern"):
        regex_match("abc", "abc")
    with pytest.raises(TypeError, match="regex_replace here reads a string, a pattern"):
        regex_replace("abc", "abc", "x")
    with pytest.raises(Exception, match="unterminated character set"):
        regex("[")  # Python's ``re`` refuses a pattern C++ would too
    assert regex_module.match_results is match_results
