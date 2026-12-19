"""``std::string_view(p, n)``: the ``n`` characters at a pointer, which is a page of bytes.

A sealed page is compared with what it was sealed from by reading its bytes back as
text - ``std::string_view(buffer.get(), size)`` - so the two-argument constructor of a
string has to be the characters at the pointer for ``n`` of them, and not Python's
``str(p, n)``, whose second argument is an encoding.
"""

from __future__ import annotations

import numpy as np
import pytest
from pycxx.std.cells import Cell

from cintfake import fake
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime.adapters import text_of


def output(capsys: pytest.CaptureFixture[str], source: str) -> str:
    run_source(source, "t.C", root=fake())
    return capsys.readouterr().out


class _Text:
    """Text a macro holds as an object of its own, which ``cstr`` reads as its text."""

    def __str__(self) -> str:
        return "abcdef"


def test_the_characters_at_a_pointer_are_the_count_the_program_gives() -> None:
    """A page's bytes read back as text: every byte one character, Latin-1's."""
    assert text_of("abcdef", 3) == "abc"
    assert text_of(b"ab\0cde", 6) == "ab\0cde"  # a NUL is a character, the count decides
    assert text_of(bytearray(b"abcd"), 2) == "ab"
    assert text_of(memoryview(b"abcd"), 1) == "a"
    assert text_of(np.frombuffer(b"page", dtype=np.uint8), 4) == "page"
    assert text_of(Cell(ord("x"), "char"), 1) == "x"
    assert text_of(7, 1) == "\a"  # a number, as a ``char`` C promotes it
    assert text_of(_Text(), 2) == "ab"  # anything a macro treats as text, as ``cstr`` reads it


def test_a_string_view_of_a_buffer_is_the_text_of_the_bytes_it_covers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    void t() {
       char *buffer = new char[8];
       buffer[0] = 'a'; buffer[1] = 'b'; buffer[2] = 'c'; buffer[3] = 0;
       unsigned long n = 3;
       printf("%s %s %zu\\n", std::string(std::string_view(buffer, n)).c_str(),
              std::string(buffer, n).c_str(), std::string_view(buffer, n).size());
    }
    """
    assert output(capsys, source) == "abc abc 3\n"


@pytest.mark.xfail(
    strict=True,
    reason="a string declared from a pointer and a count is the translator's own "
    "fill constructor: std::string_view v(p, n) is emitted as chr(n) * p, which "
    "pycxx's emit_vars._string_of does without asking what the second argument is",
)
def test_a_string_declared_from_a_buffer_is_the_text_of_the_bytes_it_covers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    void t() {
       char *buffer = new char[8];
       buffer[0] = 'a'; buffer[1] = 'b'; buffer[2] = 'c'; buffer[3] = 0;
       unsigned long n = 3;
       std::string_view held(buffer, n);
       std::string text(buffer, n);
       printf("%s %s %zu\\n", std::string(held).c_str(), text.c_str(), held.size());
    }
    """
    assert output(capsys, source) == "abc abc 3\n"


def test_a_string_of_a_count_and_a_character_is_still_the_character_repeated(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``std::string(3, 'x')``: the other two-argument form, which a count begins."""
    source = """
    void t() {
       std::string many(3, 'x');
       printf("%s\\n", many.c_str());
    }
    """
    assert output(capsys, source) == "xxx\n"


def test_a_string_view_of_a_buffer_is_written_as_the_runtime_s_text_of() -> None:
    """``std::string_view(p, n)`` in a call: the two-argument form a pointer begins."""
    text = translate(
        "void t(unsigned long n) {\nchar *p = new char[4];\n"
        "printf(\"%s\", std::string(std::string_view(p, n)).c_str());\n}\n",
        "t.C",
    )
    assert "text_of(p, n)" in text
    assert "str(p, n)" not in text


def test_a_string_of_a_pointer_and_a_count_is_not_the_count_and_character_form() -> None:
    """``std::string(3, 'x')``: the count is no pointer, so the translator writes it itself."""
    text = translate(
        "void t(unsigned n, char c) {\nprintf(\"%s\", std::string(n, c).c_str());\n}\n", "t.C"
    )
    assert "text_of(" not in text


def test_a_string_of_one_argument_is_not_the_two_the_runtime_reads() -> None:
    text = translate("void t() {\nprintf(\"%s\", std::string(\"ab\").c_str());\n}\n", "t.C")
    assert "text_of(" not in text


def test_a_buffer_of_no_known_type_is_still_the_characters_at_its_pointer() -> None:
    """``MakeUninitArray<char>(n).get()``: a pointer the translator cannot name the class of."""
    text = translate(
        "void t() {\nauto buf = MakeUninitArray<char>(4);\n"
        "printf(\"%s\", std::string_view(buf.get(), 3));\n}\n",
        "t.C",
    )
    assert "text_of(pointee(buf, 'get'), 3)" in text
