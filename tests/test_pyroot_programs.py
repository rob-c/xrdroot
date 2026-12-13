"""ROOT's programs, found by their names by a command a macro runs."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from xrdroot.pyroot.core import programs
from xrdroot.pyroot.core.system import gSystem


def test_every_program_is_found_where_none_is_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    for name in programs.PROGRAMS:
        assert gSystem.GetFromPipe(f"command -v {name}").Data().endswith(f"/{name}")


def test_an_installed_program_comes_before_its_stand_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installed = tmp_path / "hadd"
    installed.write_text("#!/bin/sh\necho installed\n")
    installed.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    assert gSystem.GetFromPipe("hadd") == "installed"


def test_a_stand_in_is_the_subcommand_with_its_words_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    done = programs.captured("hist2workspace --help 'two words'")
    assert done.returncode == 0
    assert done.stderr.startswith("\nusage: hist2workspace [-h] [-v] [-vv]")


def test_the_macros_own_path_is_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PATH")
    assert programs.captured("command -v rootls").stdout.strip().endswith("/rootls")
    assert "PATH" not in os.environ


def test_a_status_is_what_system_gives() -> None:
    assert programs.execute("exit 3") == 3 << 8
    assert programs.execute("kill -9 $$") == 9
