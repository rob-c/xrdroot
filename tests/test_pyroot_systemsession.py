"""``gSystem``, ``TRint`` and ``TPluginManager``: real where they can be, recorded where not."""

from __future__ import annotations

import os

import xrdroot.pyroot as R


def test_a_system_answers_for_environment_variables_for_real(tmp_path):
    system = R.TSystem()
    assert system.Getenv("HOME") == os.environ["HOME"]
    assert system.Getenv("XRDROOT_NOT_SET_AT_ALL") == ""
    system.Setenv("XRDROOT_TEST_VARIABLE", "1")
    assert os.environ["XRDROOT_TEST_VARIABLE"] == "1"


def test_a_system_answers_for_paths_and_files_for_real(tmp_path):
    system = R.TSystem()
    assert system.AccessPath(os.path.join(os.environ["HOME"], "does-not-exist")) == 1
    directory = tmp_path / "made" / "deep"
    # ``MakeDirectory`` makes one level, as ROOT's does; parents need ``mkdir(recursive=True)``.
    assert system.MakeDirectory(str(directory)) == -1
    assert system.mkdir(str(directory), True) == 0
    assert system.IsDirectory(str(directory))
    assert not system.IsFile(str(directory))
    written = tmp_path / "file.txt"
    written.write_text("x")
    assert system.IsFile(str(written))
    assert system.Unlink(str(written)) == 0
    assert not written.exists()
    assert system.Unlink(str(written)) == -1


def test_expandpathname_expands_a_tilde_and_a_variable():
    system = R.TSystem()
    assert system.ExpandPathName("~").startswith("/")
    assert system.ExpandPathName("$HOME/x") == os.path.join(os.environ["HOME"], "x")


def test_exec_records_the_command_instead_of_spawning_a_shell():
    system = R.TSystem()
    assert system.Exec("rm -rf /") == 0
    assert system.GetExecutedCommands() == ["rm -rf /"]


def test_the_process_has_one_system_and_it_is_the_same_object():
    """``gSystem`` is ROOT's global, not a factory: a macro writes ``gSystem->AccessPathName(f)``.

    The same object every time, and the inherited oracle-checked answers: ``AccessPathName``
    is *false when the path is reachable*, as a macro branches on it.
    """
    assert R.gSystem is R.gSystem
    assert R.gSystem.ClassName() == "TSystem"
    assert R.gSystem.AccessPathName(os.environ["HOME"]) is False
    assert R.gSystem.AccessPathName("/a/path/that/cannot/exist") is True
    assert R.gSystem.ProcessEvents() is False


def test_a_plugin_handler_is_found_by_the_class_it_serves():
    manager = R.TPluginManager()
    assert manager.FindHandler("TFile") is None
    manager.AddHandler("TFile", "libRIO")
    handler = manager.FindHandler("TFile")
    assert (handler.GetClass(), handler.GetPlugin()) == ("TFile", "libRIO")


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
    assert session.Run("int y = 2;") == 0
    assert interpreter.lines == ["int x = 1;", "int y = 2;"]
    assert session.GetHistory() == ["int x = 1;"]
    session.Clear()
    assert session.GetHistory() == []


def test_a_session_without_an_interpreter_records_without_running():
    session = R.TRint("app", "xrd [0] ")
    assert session.GetApp() == "app"
    assert session.GetPrompt() == "xrd [0] "
    session.SetPrompt(">>> ")
    assert session.GetPrompt() == ">>> "
    assert session.ProcessLine("anything") == 0
    assert session.Run("anything") == 0


def test_a_directory_under_a_file_cannot_be_made_and_is_reported_not_raised(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    assert R.TSystem().MakeDirectory(str(blocker / "underneath")) == -1
