"""``xrdroot view``: the file's tree served as the workbench, and where it says it is.

The command is checked through a fake Dash — the page is built and the app is asked to run,
never started — so what is under test is the wiring: the port it was told, the tree it took
from the file, the session it reopened, and the refusals it makes in a sentence.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from test_gui_and_html import _fake_dash_modules, _FakeDash
from xrdroot import create, open_root
from xrdroot.cli import COMMANDS, main
from xrdroot.cli import view as view_cli
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.treeview import TTreeViewer


@pytest.fixture()
def fake_dash(monkeypatch: Any):
    """The established fakes, injected for one test and really gone after it."""
    dash_module, html, dcc = _fake_dash_modules()
    for name, module in (("dash", dash_module), ("dash.html", html), ("dash.dcc", dcc)):
        sys.modules.pop(name, None)
        monkeypatch.setitem(sys.modules, name, module)
    _FakeDash.callbacks.clear()
    _FakeDash.runs.clear()
    yield dash_module


@pytest.fixture()
def one_tree(tmp_path: Path) -> Path:
    """A file holding one tree, which is the tree ``rootbrowse`` would open too."""
    path = tmp_path / "one.root"
    with create(str(path)) as held:
        held["events"] = {"m": np.linspace(0.0, 10.0, 40), "q": np.arange(40, dtype=np.int32)}
    return path


@pytest.fixture()
def two_trees(tmp_path: Path) -> Path:
    """A file holding two, so the command has to be told which rather than guessing."""
    path = tmp_path / "two.root"
    with create(str(path)) as held:
        held["first"] = {"m": np.linspace(0.0, 10.0, 20)}
        held["second"] = {"m": np.linspace(0.0, 5.0, 10)}
    return path


def _parsed(*arguments: str) -> Any:
    """The namespace ``xrdroot view`` is handed, parsed by the command's own parser."""
    from xrdroot.cli import build_parser

    return build_parser().parse_args(["view", *arguments])


def test_the_command_is_listed_after_browse_in_the_one_registry() -> None:
    assert COMMANDS.index("view") == COMMANDS.index("browse") + 1
    assert _parsed("data.root").tree is None and _parsed("data.root").port == view_cli.PORT


def test_the_file_and_its_only_tree_are_served_on_the_port_asked_for(
    fake_dash: Any, one_tree: Path, capsys: Any,
) -> None:
    status = view_cli.run(_parsed(str(one_tree), "--port", "9123"))
    assert status == 0
    assert _FakeDash.runs == [(9123, False)]  # the page is never really started
    said = capsys.readouterr().out
    assert said == "the tree viewer is at http://127.0.0.1:9123/\n"


def test_a_named_tree_is_the_one_served(fake_dash: Any, two_trees: Path) -> None:
    assert view_cli.run(_parsed(str(two_trees), "second")) == 0
    assert _FakeDash.runs == [(view_cli.PORT, False)]


def test_a_file_with_several_trees_refuses_in_a_sentence_naming_them(
    fake_dash: Any, two_trees: Path,
) -> None:
    with pytest.raises(KeyError, match="holds 2 trees"):
        view_cli.run(_parsed(str(two_trees)))


def test_a_saved_session_is_reopened_instead_of_a_file(
    fake_dash: Any, one_tree: Path, tmp_path: Path,
) -> None:
    made = TTreeViewer(open_root(str(one_tree))["events"]).add_cut("mass", "m > 3.0")
    saved = made.save_session(tmp_path / "session.json")
    assert view_cli.run(_parsed("--session", saved)) == 0
    assert _FakeDash.runs == [(view_cli.PORT, False)]


def test_a_file_and_a_session_together_are_refused_rather_than_one_ignored(
    fake_dash: Any, one_tree: Path, tmp_path: Path,
) -> None:
    made = TTreeViewer(open_root(str(one_tree))["events"])
    saved = made.save_session(tmp_path / "session.json")
    with pytest.raises(UnsupportedFeatureError, match="a session already names the file"):
        view_cli.run(_parsed(str(one_tree), "--session", saved))
    assert _FakeDash.runs == []


def test_neither_a_file_nor_a_session_is_refused_rather_than_served(
    fake_dash: Any,
) -> None:
    with pytest.raises(UnsupportedFeatureError, match="neither a file nor a session is named"):
        view_cli.run(_parsed())
    assert _FakeDash.runs == []


def test_the_command_line_prints_the_refusal_as_one_line_and_exits_with_trouble(
    fake_dash: Any, capsys: Any,
) -> None:
    assert main(["view"]) == 2
    said = capsys.readouterr().err
    assert said.startswith("xrdroot view: xrdroot view serves one tree and neither a file")
    assert said.endswith("\n") and "Traceback" not in said
