"""``xrdroot view``: the workbench - a Qt window by default, or the page ``--web`` serves.

Both are checked through fakes: the window through a stand-in for ``open_window`` and for the
event loop, so what is under test is the wiring - the files it was told, the tree, the session,
the refusal a machine with no display gets - and the page through the established fake Dash,
which is asked to run rather than started.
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
from xrdroot.gui.browser import qt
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
    assert _parsed("data.root").files == ["data.root"]
    assert _parsed("data.root").tree is None and _parsed("data.root").port == view_cli.PORT
    assert _parsed("a.root", "b.root").files == ["a.root", "b.root"]
    assert _parsed().files == [] and _parsed().web is False


# -- the window, which is what the command opens unless it is told otherwise -----------------


@pytest.fixture()
def windowed(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """The window as the command opens it: built by a stand-in, its loop never started."""
    opened = []

    class FakeWindow:
        """What the command holds of a window: nothing, once it is closed."""

        def __init__(self, **named: Any) -> None:
            self.named = named

    def open_window(**named: Any) -> Any:
        opened.append(named)
        return FakeWindow(**named)

    monkeypatch.setattr("xrdroot.gui.qtbench.open_window", open_window)
    monkeypatch.setattr(qt, "run", lambda: 0)
    monkeypatch.setattr(qt, "has_display", lambda: True)
    return opened


def test_the_window_is_opened_on_the_files_and_the_tree_named(
    windowed: list[Any], one_tree: Path,
) -> None:
    assert view_cli.run(_parsed(str(one_tree), "--tree", "events")) == 0
    assert windowed == [{"paths": [str(one_tree)], "tree": "events", "session": None}]


def test_the_window_opens_with_nothing_named_on_its_welcome_page(windowed: list[Any]) -> None:
    assert view_cli.run(_parsed()) == 0
    assert windowed == [{"paths": [], "tree": None, "session": None}]


def test_a_session_is_reopened_in_the_window_as_well_as_a_file(
    windowed: list[Any], one_tree: Path, tmp_path: Path,
) -> None:
    made = TTreeViewer(open_root(str(one_tree))["events"]).add_cut("mass", "m > 3.0")
    saved = made.save_session(tmp_path / "session.json")
    assert view_cli.run(_parsed(str(one_tree), "--session", saved)) == 0
    assert windowed[0]["session"] == saved


def test_a_machine_with_no_display_is_refused_in_a_sentence_naming_web(
    monkeypatch: pytest.MonkeyPatch, capsys: Any,
) -> None:
    monkeypatch.setattr(qt, "has_display", lambda: False)
    with pytest.raises(UnsupportedFeatureError, match="serve it to a browser instead"):
        view_cli.run(_parsed("data.root"))
    assert main(["view", "data.root"]) == 2
    said = capsys.readouterr().err
    assert said.startswith("xrdroot view: this machine has no display") and "--web" in said


# -- the page ------------------------------------------------------------------------------


def test_the_file_and_its_only_tree_are_served_on_the_port_asked_for(
    fake_dash: Any, one_tree: Path, capsys: Any,
) -> None:
    status = view_cli.run(_parsed(str(one_tree), "--web", "--port", "9123"))
    assert status == 0
    assert _FakeDash.runs == [(9123, False)]  # the page is never really started
    said = capsys.readouterr().out
    assert said == "the tree viewer is at http://127.0.0.1:9123/\n"


def test_a_named_tree_is_the_one_served(fake_dash: Any, two_trees: Path) -> None:
    assert view_cli.run(_parsed(str(two_trees), "--web", "--tree", "second")) == 0
    assert _FakeDash.runs == [(view_cli.PORT, False)]


def test_a_tree_is_served_by_its_bare_name_wherever_in_the_file_it_sits(
    fake_dash: Any, tmp_path: Path,
) -> None:
    """The window finds a named tree the same way the page does: an analysis file keeps its
    tree in a folder, so ``--tree DecayTree`` has to mean the tree called that."""
    path = tmp_path / "folded.root"
    with create(str(path)) as held:
        held["Btree/DecayTree"] = {"m": np.linspace(0.0, 5.0, 10)}
        held["Lumi/lumi"] = {"m": np.linspace(0.0, 5.0, 3)}
    viewer = view_cli._opened_on(str(path), "DecayTree")
    assert viewer.session.tree == "Btree/DecayTree"  # what TFile::Get takes, folder and all
    assert viewer.entries == 10
    with pytest.raises(KeyError, match="holds 0 trees"):
        view_cli._opened_on(str(path), None)  # unnamed, a page takes a tree at the top and no other


def test_two_trees_of_one_name_are_refused_with_both_paths(tmp_path: Path) -> None:
    path = tmp_path / "twice.root"
    with create(str(path)) as held:
        held["one/Btree"] = {"m": np.linspace(0.0, 5.0, 4)}
        held["two/Btree"] = {"m": np.linspace(0.0, 5.0, 3)}
    with pytest.raises(UnsupportedFeatureError) as refused:
        view_cli._opened_on(str(path), "Btree")
    assert "one/Btree, two/Btree" in str(refused.value)


def test_a_file_with_several_trees_refuses_in_a_sentence_naming_them(
    fake_dash: Any, two_trees: Path,
) -> None:
    with pytest.raises(KeyError, match="holds 2 trees"):
        view_cli.run(_parsed(str(two_trees), "--web"))


def test_a_saved_session_is_reopened_instead_of_a_file(
    fake_dash: Any, one_tree: Path, tmp_path: Path,
) -> None:
    made = TTreeViewer(open_root(str(one_tree))["events"]).add_cut("mass", "m > 3.0")
    saved = made.save_session(tmp_path / "session.json")
    assert view_cli.run(_parsed("--web", "--session", saved)) == 0
    assert _FakeDash.runs == [(view_cli.PORT, False)]


def test_a_file_and_a_session_together_are_refused_rather_than_one_ignored(
    fake_dash: Any, one_tree: Path, tmp_path: Path,
) -> None:
    made = TTreeViewer(open_root(str(one_tree))["events"])
    saved = made.save_session(tmp_path / "session.json")
    with pytest.raises(UnsupportedFeatureError, match="a session already names the file"):
        view_cli.run(_parsed(str(one_tree), "--web", "--session", saved))
    assert _FakeDash.runs == []


def test_neither_a_file_nor_a_session_is_refused_rather_than_served(
    fake_dash: Any,
) -> None:
    with pytest.raises(UnsupportedFeatureError, match="neither a file nor a session is named"):
        view_cli.run(_parsed("--web"))
    assert _FakeDash.runs == []


def test_a_page_serves_one_file_and_several_are_refused_by_name(
    fake_dash: Any, one_tree: Path, two_trees: Path,
) -> None:
    with pytest.raises(UnsupportedFeatureError, match="serves one tree of one file, and 2"):
        view_cli.run(_parsed(str(one_tree), str(two_trees), "--web"))
    assert _FakeDash.runs == []


def test_the_command_line_prints_the_refusal_as_one_line_and_exits_with_trouble(
    fake_dash: Any, capsys: Any,
) -> None:
    assert main(["view", "--web"]) == 2
    said = capsys.readouterr().err
    assert said.startswith("xrdroot view: xrdroot view serves one tree and neither a file")
    assert said.endswith("\n") and "Traceback" not in said
