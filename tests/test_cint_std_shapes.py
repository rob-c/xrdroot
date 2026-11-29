"""The shapes the standard's calls take in a *value* position, and the refusals beside them.

``std::equal``, ``std::mismatch``, ``std::transform`` and friends are written here where the
prompt catches their value - or where a macro assigns it - rather than as statements, which is
the other half of what ``tests/test_cint_std_algorithms.py`` pins.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint import Refusal, translate
from xrdroot.pycint.execute import run_source


def block(capsys: pytest.CaptureFixture[str], body: str) -> str:
    """Run a block against the real ``ROOT`` namespace and read what it printed."""
    run_source("{\n" + body + "\n}\n", "t.C", root=ROOT)
    return capsys.readouterr().out


def test_equal_and_mismatch_over_two_ranges_in_a_value_position(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``std::equal`` with and without a predicate, both ranges named, and the shorter form
    ``std::mismatch`` takes where the second range has no end of its own."""
    source = """std::vector<int> a{1, 2}, b{1, 2}, c{1, 3};
    printf("%d %d\\n", std::equal(a.begin(), a.end(), b.begin(), b.end()),
           std::equal(a.begin(), a.end(), c.begin(), c.end()));
    printf("%d\\n", std::equal(a.begin(), a.end(), c.begin(), c.end(),
                               [](int x, int y) { return x % 2 == y % 2; }));
    printf("%d\\n", std::equal(a.begin(), a.end(), c.begin(),
                               [](int x, int y) { return x % 2 == y % 2; }));
    auto places = std::mismatch(a.begin(), a.end(), c.begin());
    printf("%d\\n", (int)(places.first - a.begin()));
    auto longer = std::mismatch(a.begin(), a.end(), c.begin(), c.end());
    printf("%d %d\\n", (int)(longer.first - a.begin()), (int)(longer.second - c.begin()));
    auto odd = std::mismatch(a.begin(), a.end(), c.begin(), c.end(),
                             [](int x, int y) { return x % 2 == y % 2; });
    printf("%d\\n", (int)(odd.first - a.begin()));"""
    assert block(capsys, source) == "1 0\n0\n0\n1\n1 1\n1\n"  # what clang++ prints


def test_transform_copy_and_for_each_in_a_value_position(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``std::transform`` of two ranges, ``std::copy`` and ``std::for_each`` asked for their
    value - which is the place written for the first two."""
    source = """std::vector<int> a{1, 2}, b{10, 20}, sums;
    auto written = std::transform(a.begin(), a.end(), b.begin(), std::back_inserter(sums),
                                  [](int x, int y) { return x + y; });
    printf("%d %d\\n", (int)sums.size(), sums[1]);
    std::vector<int> copied;
    auto place = std::copy(a.begin(), a.end(), std::back_inserter(copied));
    printf("%d\\n", (int)copied.size());
    int seen = 0;
    std::for_each(a.begin(), a.end(), [&seen](int n) { seen += n; });
    printf("%d\\n", seen);"""
    assert block(capsys, source) == "2 22\n2\n3\n"


def test_the_algorithm_refusals_of_the_value_forms() -> None:
    """Every value form says what it takes, and refuses the rest where the macro wrote it."""
    refusals = [
        ("std::binary_search(v.begin(), v.end())", r"std::binary_search with 2 arguments"),
        ("std::copy(v.begin(), v.end())", r"std::copy without a range and a place"),
        ("std::for_each(v.begin(), v.end())", r"std::for_each with 2 arguments"),
        ("std::copy_if(v.begin(), v.end(), w.begin())", r"std::copy_if with 3 arguments"),
        ("std::replace_if(v.begin(), v.end(), 1)", r"std::replace_if with 3 arguments"),
        ("std::swap_ranges(v.begin(), w.begin())", r"std::swap_ranges with 2 arguments"),
        ("std::memset(1, 2)", r"std::memset with 2 arguments"),
        ("std::memcpy(1, 2)", r"std::memcpy with 2 arguments"),
    ]
    for call, why in refusals:
        source = (
            "void t() { std::vector<int> v{1}; std::vector<int> w{2};"
            " auto x = " + call + "; }"
        )
        with pytest.raises(Refusal, match=why):
            translate(source, "t.C")


def test_a_string_writer_given_text_it_cannot_give_back_is_refused() -> None:
    """``strcpy`` into memory that is no variable of the program's, and ``sprintf`` whose
    buffer is a caller's - both refused rather than half-written."""
    with pytest.raises(Refusal, match="its buffer is not a variable of this function"):
        translate('void t(char *out) { char *p = strcpy(out, "x"); }', "t.C")
    # A ``strncpy`` in a value position without its count says what it takes; as a statement
    # the count is what the writer reads, and a missing one is no text to write.
    with pytest.raises(Refusal, match="std::strncpy with 2 arguments"):
        translate('void t(char *out) { char *p = strncpy(out, "x"); }', "t.C")


def test_memory_written_through_something_that_is_no_container_is_refused() -> None:
    """``memset`` of a scalar, and of a class this kit does not lay out byte by byte."""
    with pytest.raises(Refusal, match="memset\\(\\) into a number"):
        translate("void t() { int n = 0; memset(n, 0, 4); }", "t.C")
