"""``import ROOT`` and ``import cppyy`` as a script run by ``xrdroot run`` sees them."""

from __future__ import annotations

import importlib
import json
import json.decoder
import math
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from xrdroot.cli import main, shims
from xrdroot.cli.run import SPAWNED

#: The names the tests import under an alias, taken out of ``sys.modules`` after each.
ALIASED = ("ROOT", "jsonalias", "cppyy")


@pytest.fixture
def isolated(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The finders and aliased modules a test installs are taken away again after it."""
    importlib.import_module("xrdroot.pyroot")  # once, as itself, before any alias
    others = [finder for finder in sys.meta_path if not isinstance(finder, shims.Aliases)]
    monkeypatch.setattr(sys, "meta_path", others)
    kept = {name: module for name, module in sys.modules.items() if name.startswith(ALIASED)}
    yield
    for name in [name for name in sys.modules if name.startswith(ALIASED)]:
        del sys.modules[name]
    sys.modules.update(kept)


def test_an_alias_is_the_module_it_names_not_a_second_copy(isolated: None) -> None:
    sys.meta_path.insert(0, shims.Aliases("jsonalias", "json"))
    alias = importlib.import_module("jsonalias")
    decoder = importlib.import_module("jsonalias.decoder")
    assert alias is json
    assert decoder is json.decoder
    assert json.__spec__.name == "json" and json.decoder.__spec__.name == "json.decoder"


def test_an_alias_finds_nothing_for_other_names_or_missing_modules(isolated: None) -> None:
    finder = shims.Aliases("jsonalias", "json")
    assert finder.find_spec("jsonaliased") is None
    assert finder.find_spec("jsonalias.nowhere") is None
    assert finder.find_spec("jsonalias.decoder.deeper") is None  # a module is no package


def test_root_is_pyroot_and_its_modules_are_pyroots_own(isolated: None) -> None:
    root = shims.install_root()
    shims.install_root()  # twice is once
    pythonization = importlib.import_module("ROOT._pythonization")
    assert sys.modules["ROOT"] is root
    assert pythonization is importlib.import_module("xrdroot.pyroot._pythonization")
    assert sys.modules["ROOT.RDF"] is root.RDF
    assert sum(isinstance(finder, shims.Aliases) for finder in sys.meta_path) == 1


def test_cppyy_is_found_last_so_an_installed_cppyy_wins(isolated: None) -> None:
    shims.install_cppyy()
    shims.install_cppyy()
    aliases = [finder for finder in sys.meta_path if isinstance(finder, shims.Aliases)]
    assert [finder.alias for finder in aliases] == ["cppyy"]
    assert sys.meta_path[-1] is aliases[0]


def test_script_mode_has_nothing_to_tell_before_the_namespace_is_imported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delitem(sys.modules, "xrdroot.pyroot.core.messages", raising=False)
    assert shims.python_warnings(True) is False


def test_a_module_a_namespace_holds_is_imported_through_it(isolated: None) -> None:
    root = shims.install_root()
    distributed = importlib.import_module("ROOT.RDF.Distributed")
    assert distributed is root.RDF.Distributed and root.RDF.__name__ == "ROOT.RDF"
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("ROOT.RDF.NoSuchThing")


def test_an_object_taking_no_attributes_or_a_module_is_left_a_namespace_as_it_is() -> None:
    shims._as_package(object(), "ROOT.Nothing")
    shims._as_package(math, "ROOT.Math")
    assert math.__name__ == "math" and not hasattr(math, "__path__")


def test_root_answers_every_name_of_the_namespace_and_lists_them(isolated: None) -> None:
    """The module ``ROOT`` is one of the namespace's names, called ``ROOT`` - and it says so
    in ``dir()`` and refuses, as the namespace refuses, a name it has not."""
    root = shims.install_root()
    namespace = importlib.import_module("xrdroot.pyroot")
    assert shims.install_root() is root and root.__name__ == "ROOT"
    assert root.TH1F is namespace.TH1F and "TH1F" in root.__all__
    assert dir(root) == dir(namespace)
    with pytest.raises(AttributeError, match=r"xrdroot\.pyroot does not yet"):
        root.NotARootName  # noqa: B018


def test_a_script_silencing_messages_on_root_is_obeyed(
    isolated: None, capsys: pytest.CaptureFixture[str]
) -> None:
    """``ROOT.gErrorIgnoreLevel`` is a global a script sets on the module it imported, so
    the level is read from there - the namespace under it has not been written to."""
    root = shims.install_root()
    root.Warning("here", "shown")
    root.gErrorIgnoreLevel = root.kError
    root.Warning("here", "hidden")
    assert capsys.readouterr().err == "Warning in <here>: shown\n"


#: A script whose second process imports ``ROOT`` as it runs the script again to find ``area``.
SPAWNING = """
import multiprocessing
import sys
import ROOT

def area(side):
    return ROOT.TMath.Power(side, 2), ROOT.__name__

if __name__ == "__main__":
    with multiprocessing.get_context("spawn").Pool(1) as pool:
        print(pool.map(area, [2.0, 3.0]))
"""


def test_a_process_a_script_starts_imports_root_too(tmp_path: Path) -> None:
    """As the workers of a distributed frame's ``LocalCluster`` do, each a new interpreter."""
    script = tmp_path / "spawning.py"
    script.write_text(SPAWNING)
    ran = subprocess.run([sys.executable, "-m", "xrdroot", "run", str(script)],
                         capture_output=True, text=True, timeout=200)  # fmt: skip
    assert (ran.stdout, ran.returncode) == ("[(4.0, 'ROOT'), (9.0, 'ROOT')]\n", 0), ran.stderr


def test_the_root_found_on_the_path_makes_way_for_the_real_one(
    isolated: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delitem(sys.modules, "ROOT", raising=False)
    monkeypatch.syspath_prepend(str(SPAWNED))
    found = importlib.import_module("ROOT")
    assert isinstance(found, shims.RootModule) and sys.modules["ROOT"] is found
    assert found.TMath is importlib.import_module("xrdroot.pyroot").TMath


def test_a_script_has_the_spawned_processes_root_on_its_path_only_while_it_runs(
    isolated: None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = tmp_path / "path.py"
    script.write_text("import sys\nprint(sys.path[0])\n")
    before = list(sys.path)
    assert main(["run", str(script)]) == 0
    assert capsys.readouterr().out.strip() == str(SPAWNED) and sys.path == before
