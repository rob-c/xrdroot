"""``gSystem``, ``TRint`` and ``TPluginManager``: real where they can be, recorded where not."""

from __future__ import annotations

import os

import pytest

import xrdroot.pyroot as R
from xrdroot.pyroot.core import system


def test_a_system_answers_for_environment_variables_for_real(tmp_path):
    system_object = R.TSystem()
    assert system_object.Getenv("HOME") == os.environ["HOME"]
    assert system_object.Getenv("XRDROOT_NOT_SET_AT_ALL") == ""
    system_object.Setenv("XRDROOT_TEST_VARIABLE", "1")
    assert os.environ["XRDROOT_TEST_VARIABLE"] == "1"


def test_a_system_answers_for_paths_and_files_for_real(tmp_path):
    system_object = R.TSystem()
    # ``AccessPathName`` answers backwards - true when the path cannot be reached - and
    # ROOT's TSystem has no ``IsDirectory``/``IsFile`` (the 6.40 oracle refuses both names).
    assert system_object.AccessPathName(os.path.join(os.environ["HOME"], "does-not-exist"))
    assert system_object.AccessPathName("/tmp") is False
    # ``MakeDirectory`` is POSIX ``mkdir``, not recursive: a path under a missing parent
    # answers -1 (the 6.40 oracle measures -1 for one).
    directory = tmp_path / "made"
    assert system_object.MakeDirectory(str(directory)) == 0
    assert system_object.AccessPathName(str(directory)) is False
    assert system_object.MakeDirectory(str(tmp_path / "no-such-dir" / "under")) == -1
    written = tmp_path / "file.txt"
    written.write_text("x")
    assert system_object.AccessPathName(str(written)) is False
    assert system_object.Unlink(str(written)) == 0
    assert not written.exists()
    assert system_object.Unlink(str(written)) == -1


def test_expandpathname_expands_a_tilde_and_a_variable():
    system = R.TSystem()
    assert system.ExpandPathName("~").startswith("/")
    assert system.ExpandPathName("$HOME/x") == os.path.join(os.environ["HOME"], "x")


def test_exec_runs_the_command_and_answers_system_s_waiting_status():
    """``Exec`` runs the command, as ROOT's does - the recording shape answered 0 for
    every command and lost the exit code a script shifts down itself, and
    ``test_pyroot_session.py`` already pins ``exit 3`` as ``3 << 8``."""
    system_object = R.TSystem()
    assert system_object.Exec("true") == 0
    assert system_object.Exec("exit 3") == 3 << 8


def test_the_process_has_one_system_and_every_name_says_the_same_object():
    """``ROOT.gSystem`` is the object itself, the same one the library loader reaches
    through ``sys.modules`` - one system, not a factory and not two."""
    assert R.gSystem is system.gSystem
    assert isinstance(R.gSystem, R.TSystem)
    assert R.gSystem() is R.gSystem  # a script that calls the pointer gets the object itself


def test_the_session_classes_are_the_host_s_one_class_under_both_names():
    """``TRint`` and ``TApplication`` read from the module that keeps the system are the very
    class the namespace answers - the host's session class - and nothing else is made up there."""
    from xrdroot.pyroot.core import systemsession

    assert systemsession.TRint is systemsession.TApplication is R.TRint
    with pytest.raises(AttributeError, match="has no attribute 'TNotASession'"):
        systemsession.TNotASession  # noqa: B018 - the lookup is what is tested


def test_a_plugin_handler_is_found_by_the_class_it_serves():
    manager = R.TPluginManager()
    assert manager.FindHandler("TFile") is None
    manager.AddHandler("TFile", "libRIO")
    handler = manager.FindHandler("TFile")
    assert (handler.GetClass(), handler.GetPlugin()) == ("TFile", "libRIO")
    assert handler.LoadPlugin() == -1


def test_a_session_runs_lines_through_the_interpreter_it_was_given():
    class Interpreter:
        def __init__(self) -> None:
            self.lines: list[str] = []

        def process_line(self, line: str) -> None:
            self.lines.append(line)

    session = R.TRint()
    interpreter = Interpreter()
    session.SetInterpreter(interpreter)
    assert session.ProcessLine("int x = 1;") == 0
    # ``Run`` is the event loop a batch program has nothing to wait in (ROOT's own
    # ``TApplication::Run``), not a line runner.
    assert session.Run() is None
    assert interpreter.lines == ["int x = 1;"]
    assert session.GetHistory() == ["int x = 1;"]
    session.Clear()
    assert session.GetHistory() == []


def test_a_session_without_an_interpreter_runs_through_groot_s_line_processor():
    session = R.TRint("app")
    assert session.GetName() == "app"
    session.SetPrompt("xrd [0] ")
    assert session.GetPrompt() == "xrd [0] "
    # No interpreter was handed over, so the line goes to ``gROOT``'s processor, and
    # the history keeps it either way.
    assert session.ProcessLine("6 * 7") == 42
    assert session.GetHistory() == ["6 * 7"]


def test_a_directory_under_a_file_cannot_be_made_and_is_reported_not_raised(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    # -1 is the oracle's answer for a directory that could not be made, not 1.
    assert R.TSystem().MakeDirectory(str(blocker / "underneath")) == -1
