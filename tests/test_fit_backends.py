"""One pure-Python family — the one whose engine exists — and refusals that name a package."""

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

    The engine is a real package on this project's path - ``iminuit2`` lives in
    ``src/`` - so a test that wants "nothing is installed" cannot rely on the
    module being absent; it has to take the file system out of the question.
    """

    for name in ("pyminuit.minuit2", "iminuit2", "pyminuit.fumili", "ifumili"):
        monkeypatch.delitem(sys.modules, name, raising=False)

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


def test_the_table_lists_only_families_whose_engines_exist() -> None:
    assert list(backends.FAMILIES) == ["minuit2", "fumili"]
    assert backends.FAMILIES["minuit2"][2] == "pyminuit"
    assert backends.FAMILIES["fumili"][2] == "pyminuit"


def test_minuit1_is_not_offered_before_it_is_written() -> None:
    """A family with no module would report as permanently missing, and refuse in its name."""
    assert "minuit1" not in backends.FAMILIES


def test_no_family_may_name_the_compiled_iminuit_package() -> None:
    """``iminuit`` is Minuit2 in C++; it is the thing this family replaces."""
    for names, _, _ in backends.FAMILIES.values():
        assert "iminuit" not in names


def test_nothing_installed_is_reported_as_the_families_missing() -> None:
    assert backends.installed() == ()
    assert backends.missing() == ("minuit2", "fumili")


def test_a_family_is_installed_when_its_module_imports(fake: Callable[..., None]) -> None:
    fake("pyminuit.minuit2")
    assert backends.installed() == ("minuit2",)
    assert backends.missing() == ("fumili",)


def test_the_first_importable_name_supplies_the_family(fake: Callable[..., None]) -> None:
    fake("iminuit2")
    assert backends.require("minuit2").marker == "iminuit2"
    fake("pyminuit.minuit2")
    assert backends.require("minuit2").marker == "pyminuit.minuit2"


def test_a_missing_family_refusal_names_the_pip_install() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        backends.require("minuit2")
    spoken = str(caught.value)
    assert "pip install pyminuit" in spoken
    assert "Minuit2" in spoken
    assert spoken.startswith("this fit needs")


def test_a_missing_family_refusal_lists_every_name_that_was_tried() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        backends.require("minuit2")
    assert "``pyminuit.minuit2`` or ``iminuit2``" in str(caught.value)


@pytest.mark.parametrize("kind", ["minuit1", "ceres"])
def test_a_family_the_table_does_not_carry_is_refused_by_name(kind: str) -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        backends.require(kind)
    spoken = str(caught.value)
    assert f"{kind!r} is not a fitting engine xrdroot has" in spoken
    assert "minuit2" in spoken


def test_an_import_error_falls_through_to_the_next_name(
    monkeypatch: pytest.MonkeyPatch, fake: Callable[..., None]
) -> None:
    fake("pyminuit.minuit2", "iminuit2")

    def first_name_broken(name: str) -> Any:
        if name == "pyminuit.minuit2":
            raise ImportError(name)
        return sys.modules[name]

    monkeypatch.setattr(importlib, "import_module", first_name_broken)
    assert backends.require("minuit2").marker == "iminuit2"
