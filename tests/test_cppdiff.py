"""``tools/cppdiff.py``: the cases compiled by a real compiler against the same ones translated."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from tools import cppdiff

CASES = Path(__file__).resolve().parent / "cppstd" / "cases"

needs_compiler = pytest.mark.skipif(
    cppdiff.compiler() is None, reason="no C++ compiler to compare against"
)


def test_the_cases_are_the_whole_programs_this_kit_is_measured_against() -> None:
    """Each case is a C++17 program with ``main``, which prints and returns zero."""
    found = cppdiff.cases([CASES])
    assert len(found) >= 3
    for path in found:
        text = path.read_text()
        assert "int main(" in text, path
        assert text.rstrip().endswith("}"), path


def test_a_case_is_found_by_what_its_path_holds(tmp_path: Path) -> None:
    """``--only`` narrows the corpus to the cases whose path contains its text."""
    (tmp_path / "algorithms_more.cpp").write_text("int main() { return 0; }\n")
    (tmp_path / "string_view.cpp").write_text("int main() { return 0; }\n")
    (tmp_path / "notes.txt").write_text("not a case\n")
    assert [p.name for p in cppdiff.cases([tmp_path])] == ["algorithms_more.cpp", "string_view.cpp"]
    assert [p.name for p in cppdiff.cases([tmp_path], "string_")] == ["string_view.cpp"]
    assert [p.name for p in cppdiff.cases([tmp_path / "string_view.cpp"])] == ["string_view.cpp"]


def test_a_difference_says_what_each_side_printed_and_a_match_says_nothing() -> None:
    """The report names the case, the compiler's output and the translated one's."""
    wanted = cppdiff.Outcome("1\n2\n", "", 0)
    got = cppdiff.Outcome("1\n", "boom", 1)
    assert cppdiff.differs(wanted, got)
    said = cppdiff.difference(Path("a.cpp"), wanted, got)
    assert said.startswith("### a.cpp") and "'1\\n2\\n'" in said and "boom" in said
    assert not cppdiff.differs(wanted, wanted)
    refused = cppdiff.Outcome("", "COMPILE ERROR:\nno such file", 1)
    assert cppdiff.differs(refused, wanted)
    said = cppdiff.difference(Path("b.cpp"), refused, wanted)
    assert "the compiler refused the case itself" in said


@needs_compiler
def test_the_cases_are_reproduced_by_the_translation(tmp_path: Path) -> None:
    """Every case: the same bytes from ``clang++``'s binary and from ``xrdroot run``.

    A case the compiler itself refuses is a broken case, never a passing one.
    """
    program = cppdiff.compiler()
    assert program is not None
    chosen = cppdiff.cases([CASES])
    failures = [why for path in chosen if (why := cppdiff.checked(path, program)) is not None]
    assert not failures, "\n\n".join(failures)


def test_the_runner_reports_a_missing_compiler_rather_than_passing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without a compiler there is nothing to compare against, which is said and not passed."""
    monkeypatch.setattr(cppdiff, "compiler", lambda: None)
    assert cppdiff.main([os.fspath(CASES)]) == 2
    assert "no C++ compiler" in capsys.readouterr().err


@needs_compiler
def test_every_case_runs_in_this_process_as_a_program_does():
    """Each case run by the translator in *this* process - no subprocess - so a case is also a
    test of the emitters it reaches, and its program starts at ``main`` as a program's does."""
    import contextlib
    import io

    from xrdroot.pycxx import run_source

    for path in cppdiff.cases([CASES]):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            module = run_source(path.read_text(), str(path), call=False)
            assert module["main"]() == 0, path
        assert printed.getvalue(), path
