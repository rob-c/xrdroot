"""``TEnv`` and ``gEnv``: resources read from ``.rootrc`` files, set in code, typed when asked."""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core import environ


def test_gEnv_has_roots_defaults_and_the_rootrc_files_over_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert ROOT.gEnv.GetValue("Gui.BackgroundColor", "") == "#e8e8e8"
    home = tmp_path / "home"
    home.mkdir()
    (home / ".rootrc").write_text("Gui.BackgroundColor: #ffffff\n# a comment: here\nWeird\n")
    (tmp_path / ".rootrc").write_text("Unix.Local: yes\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(tmp_path)
    made = environ._global()
    assert made.GetValue("Gui.BackgroundColor", "") == "#ffffff"
    assert made.Lookup("Gui.BackgroundColor").GetLevel() == ROOT.kEnvUser
    assert made.GetValue("Unix.Local", 0) == 1 and not made.Defined("# a comment")


def test_a_value_comes_back_as_the_type_of_the_default_asked_with() -> None:
    env = ROOT.TEnv()
    env.SetValue("WebGui.HttpThrd", "yes")
    env.SetValue("Count", 3)
    env.SetValue("Ratio: 0.5", None)
    env.SetValue("Flag", False)
    assert env.GetValue("WebGui.HttpThrd", 0) == 1 and env.GetValue("Flag", True) == 0
    assert env.GetValue("Count", 0) == 3 and env.GetValue("Count", "") == "3"
    assert env.GetValue("Ratio", 1.0) == 0.5 and env.GetValue("Missing", 7) == 7
    record = env.Lookup("Count")
    assert (record.GetName(), record.GetValue(), record.GetLevel()) == ("Count", "3",
                                                                       ROOT.kEnvChange)  # fmt: skip
    assert [r.GetName() for r in env.GetTable()] == ["WebGui.HttpThrd", "Count", "Ratio", "Flag"]


def test_a_resource_file_is_read_written_and_listed(tmp_path: Path, capsys) -> None:
    path = tmp_path / "my.rc"
    path.write_text("A.b: 1\nC.d:   text  \n")
    env = ROOT.TEnv(str(path))
    assert env.GetRcName() == str(path) and env.GetValue("C.d", "") == "text"
    assert env.ReadFile(tmp_path / "none.rc") == -1
    env.SetValue("E.f", 2.5)
    env.WriteFile(tmp_path / "local.rc", ROOT.kEnvLocal)
    assert (tmp_path / "local.rc").read_text() == "A.b: 1\nC.d: text\n"
    env.WriteFile(tmp_path / "all.rc")
    assert (tmp_path / "all.rc").read_text().endswith("E.f: 2.5\n")
    env.Print()
    assert "A.b:" in capsys.readouterr().out


def test_a_named_env_reads_the_users_file_then_the_working_directorys_and_saves_a_level(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    user, work = tmp_path / "user", tmp_path / "work"
    user.mkdir()
    work.mkdir()
    (user / "my.rc").write_text("Kept: here\nShared: user\nOld: 1\n")
    (work / "my.rc").write_text("Shared: local\n")
    monkeypatch.setenv("ROOTENV_USER_PATH", str(user))
    monkeypatch.chdir(work)
    env = ROOT.TEnv("my.rc")
    assert env.GetValue("Shared", "") == "local" and env.Lookup("Kept").GetLevel() == ROOT.kEnvUser
    env.SetValue("Fresh")
    env.SetValue("Old=2")
    env.SetValue("Mine", "x", ROOT.kEnvLocal)
    env.SaveLevel(ROOT.kEnvUser)
    saved = (user / "my.rc").read_text().splitlines()
    assert saved[:2] == ["Kept: here", "Shared: user"] and saved[2].split() == ["Old:", "2"]
    assert saved[3].split() == ["Fresh:", "1"] and (user / "my.rc.bak").exists()
    env.SaveLevel(ROOT.kEnvGlobal)  # ROOT's own etc directory is not written
    ROOT.TEnv().SaveLevel(ROOT.kEnvLocal)  # nor is a file for an env with no name
    env.SaveLevel(ROOT.kEnvLocal)
    assert (work / "my.rc").read_text().split() == ["Shared:", "local", "Mine:", "x"]
    fresh = ROOT.TEnv("other.rc")
    fresh.SetValue("New", 1, ROOT.kEnvLocal)
    fresh.SaveLevel(ROOT.kEnvLocal)
    assert (work / "other.rc").read_text().split() == ["New:", "1"]
    monkeypatch.setenv("HOME", str(work))  # the user file is still $ROOTENV_USER_PATH's
    here = ROOT.TEnv("my.rc")
    assert here.Lookup("Kept").GetLevel() == ROOT.kEnvUser
    assert here.Lookup("Shared").GetLevel() == ROOT.kEnvLocal
    monkeypatch.delenv("ROOTENV_USER_PATH")
    assert ROOT.TEnv("my.rc").Lookup("Kept") is None  # home's my.rc is the working one now


def test_a_resource_line_needs_no_punctuation_between_its_name_and_its_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ROOT's own ``testTEnv`` writes this file with no separator at all and reads it back."""
    (tmp_path / "envfile.txt").write_text(
        "string          mystring\n"
        'quotedstring    "my quoted string"\n'
        "int             99\n"
        "double          99.99\n"
        "nocrstring      mystring"
    )
    monkeypatch.chdir(tmp_path)
    env = ROOT.TEnv("envfile.txt")
    assert env.GetValue("string", "none") == "mystring"
    assert env.GetValue("quotedstring", "none") == '"my quoted string"'
    assert env.GetValue("int", 0) == 99 and env.GetValue("double", 0.0) == 99.99
    assert env.GetValue("nocrstring", "none") == "mystring"
    assert ROOT.TEnv("envfile.txt").GetValue("double = 99.99", "") == ""


def test_the_users_rootrc_is_read_where_rootenv_user_path_says(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``customRootrcPath.C`` sets the variable to its own directory and asks ``gEnv`` a value."""
    user = tmp_path / "user"
    user.mkdir()
    (user / ".rootrc").write_text("customVal.customVal: 1\n")
    monkeypatch.setenv("ROOTENV_USER_PATH", str(user))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    made = environ._global()
    assert made.GetValue("customVal.customVal", -1) == 1
    assert made.Lookup("customVal.customVal").GetLevel() == ROOT.kEnvUser
    monkeypatch.delenv("ROOTENV_USER_PATH")
    assert environ._global().GetValue("customVal.customVal", -1) == -1
