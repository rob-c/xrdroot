"""Three pure-Python fitting families, a closed table, and refusals that name a package."""

from __future__ import annotations

import importlib
import sys
import types
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.fit import backends


@pytest.fixture(autouse=True)
def isolated_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make ``importlib.import_module`` answer only from ``sys.modules``.

    The engines are real packages on this project's path - ``iminuit2`` lives in
    ``src/`` - so a test that wants "nothing is installed" cannot rely on the
    modules being absent; it has to take the file system out of the question.
    """

    def only_loaded(name: str) -> Any:
        try:
            return sys.modules[name]
        except KeyError:
            raise ImportError(name) from None

    monkeypatch.setattr(importlib, "import_module", only_loaded)


@pytest.fixture(name="fake")
def fake_fixture() -> Iterator[Callable[..., None]]:
    """Install empty modules under the given names, and take them out again."""
    installed: list[str] = []

    def install(*names: str) -> None:
        for name in names:
            module = types.ModuleType(name)
            module.marker = name  # type: ignore[attr-defined]
            sys.modules[name] = module
            installed.append(name)

    yield install
    for name in installed:
        sys.modules.pop(name, None)


def test_the_table_is_exactly_three_pure_python_families() -> None:
    assert list(backends.FAMILIES) == ["minuit1", "minuit2", "fumili"]
    assert backends.FAMILIES["minuit1"][2] == "pyminuit"
    assert backends.FAMILIES["minuit2"][2] == "pyminuit2"
    assert backends.FAMILIES["fumili"][2] == "pyfumili"


def test_no_family_may_name_the_compiled_iminuit_package() -> None:
    """``iminuit`` is Minuit2 in C++; it is the thing these three replace."""
    for names, _, _ in backends.FAMILIES.values():
        assert "iminuit" not in names


def test_nothing_installed_is_reported_as_three_missing_families() -> None:
    assert backends.installed() == ()
    assert backends.missing() == ("minuit1", "minuit2", "fumili")


def test_a_family_is_installed_when_its_module_imports(fake: Callable[..., None]) -> None:
    fake("pyminuit")
    assert backends.installed() == ("minuit1",)
    assert backends.missing() == ("minuit2", "fumili")


def test_the_first_importable_name_supplies_the_family(fake: Callable[..., None]) -> None:
    fake("iminuit2")
    assert backends.require("minuit2").marker == "iminuit2"
    fake("pyminuit2")
    assert backends.require("minuit2").marker == "pyminuit2"


@pytest.mark.parametrize(
    ("kind", "module"),
    [("minuit1", "pyminuit"), ("fumili", "pyfumili"), ("fumili", "ifumili")],
)
def test_each_single_name_family_resolves_to_its_module(
    fake: Callable[..., None], kind: str, module: str
) -> None:
    fake(module)
    assert backends.require(kind).marker == module


def test_a_missing_family_refusal_names_the_pip_install() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        backends.require("fumili")
    spoken = str(caught.value)
    assert "pip install pyfumili" in spoken
    assert "TFumili" in spoken
    assert spoken.startswith("this fit needs")


def test_a_missing_family_refusal_lists_every_name_that_was_tried() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        backends.require("minuit2")
    assert "``pyminuit2`` or ``iminuit2``" in str(caught.value)


def test_an_unknown_family_is_refused_with_the_three_that_exist() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        backends.require("ceres")
    spoken = str(caught.value)
    assert "'ceres' is not one of xrdroot's fitting engines" in spoken
    assert "fumili, minuit1, minuit2" in spoken


def test_an_import_error_falls_through_to_the_next_name(
    monkeypatch: pytest.MonkeyPatch, fake: Callable[..., None]
) -> None:
    fake("pyminuit2", "iminuit2")

    def first_name_broken(name: str) -> Any:
        if name == "pyminuit2":
            raise ImportError(name)
        return sys.modules[name]

    monkeypatch.setattr(importlib, "import_module", first_name_broken)
    assert backends.require("minuit2").marker == "iminuit2"
