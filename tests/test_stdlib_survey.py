"""``tools/stdlib_survey.py``: the standard library's names, and which the translator answers."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tools import stdlib_survey


def _fake(pytest_monkeypatch: pytest.MonkeyPatch, host: dict[str, Any]) -> None:
    """The survey runs against a small fake host and runtime, not the whole of pyroot."""
    stream = SimpleNamespace(cout=object, endl=object)
    pytest_monkeypatch.setattr(stdlib_survey, "std_host", lambda: SimpleNamespace(**host))
    pytest_monkeypatch.setattr(stdlib_survey, "runtime", lambda: stream)


def test_the_survey_classifies_each_kind_and_lists_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "macro.C").write_text(
        "std::cout << std::endl;\n"
        "std::vector<int> v;\n"
        "std::min(1, 2);\n"
        "std::swap(1, 2);\n"
        "std::strcat(1, 2);\n"
        "std::type_info t;\n"
        "std::ios_base::failbit;\n"
        "std::regexp r;\n"
    )
    _fake(monkeypatch, {"vector": object, "ios_base": SimpleNamespace()})
    assert stdlib_survey.main([str(tmp_path), "--list", "missing"]) == 0
    report = capsys.readouterr().out
    assert report.startswith("9 std:: names, 8 of the standard library's public API\n")
    assert "  resolved     6   75.0%" in report
    assert "  refused      0    0.0%" in report
    assert "  missing      1   12.5%" in report
    assert "  member       1   12.5%" in report
    assert "  unlisted     1   12.5%" in report
    assert "<typeinfo> std::type_info (missing)" in report
    assert "missing:\n  std::type_info (1)" in report


def test_the_ratchet_fails_below_its_floor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "macro.C").write_text("std::cout << std::endl;\nstd::type_info t;\n")
    _fake(monkeypatch, {})
    assert stdlib_survey.main([str(tmp_path), "--min-percent", "60"]) == 0
    assert stdlib_survey.main([str(tmp_path), "--min-percent", "100"]) == 1
    assert "66.7% resolve, and the floor is 100%" in capsys.readouterr().out


def test_the_names_the_parser_or_the_traits_answer_need_no_runtime() -> None:
    # ``std::enable_if_t<...>`` chooses an overload and is never translated
    # (`pycxx.parse_decl`); a trait is folded to its constant.
    assert stdlib_survey.classify("std::enable_if_t") == "resolved"
    assert stdlib_survey.classify("std::is_same_v") == "resolved"
    assert stdlib_survey.classify("std::numeric_limits") == "resolved"


def test_the_layers_the_real_pair_answers() -> None:
    # Against the released pair itself, a handful of names that must never
    # regress: the runtime's, the host's, a free function, a namespace walk.
    assert stdlib_survey.classify("std::cout") == "resolved"
    assert stdlib_survey.classify("std::vector") == "resolved"
    assert stdlib_survey.classify("std::sort") == "resolved"
    assert stdlib_survey.classify("std::chrono::milliseconds") == "resolved"
