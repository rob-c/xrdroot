"""The suite's fixtures put a session-wide statistics state back after module fixtures.

A module-scoped fixture can run a RooFit fit before a function-scoped fixture is
entered; that fit asks for the minimizer type, which ROOT remembers for the whole
process. The next test must still start with the defaults a fresh session has.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from xrdroot.fit import defaults
from xrdroot.roostats import asimov, config


def _statistics_fixture() -> Any:
    """The suite's put-it-back fixture, loaded from this tree's ``conftest.py``."""
    spec = importlib.util.spec_from_file_location(
        "_statistics_conftest", Path(__file__).with_name("conftest.py")
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._fresh_statistics_defaults.__wrapped__


def test_a_module_fixtures_fit_does_not_leave_its_minimizer_defaults_for_the_next_test() -> None:
    """A fit run before the fixture was entered leaves no Minimizer, strategy or switch behind."""
    saved_defaults = dict(defaults.DEFAULTS)
    saved_config = dict(config.CONFIG.__dict__)
    saved_level = list(asimov._LEVEL)
    defaults.DEFAULTS.update(Minimizer="Minuit2", Algorithm="Migrad", Strategy=0)
    config.CONFIG.useLikelihoodOffset = True
    asimov._LEVEL[0] = -1
    restored = _statistics_fixture()()
    next(restored)
    try:
        defaults.DEFAULTS["Strategy"] = 2
    finally:
        try:
            next(restored)
        except StopIteration:
            pass
    try:
        assert defaults.DEFAULTS["Minimizer"] == ""
        assert defaults.DEFAULTS["Algorithm"] == "Migrad"
        assert defaults.DEFAULTS["Strategy"] == 1
        assert config.CONFIG.useLikelihoodOffset is False
        assert asimov._LEVEL == [1]
    finally:
        defaults.DEFAULTS.clear()
        defaults.DEFAULTS.update(saved_defaults)
        config.CONFIG.__dict__.clear()
        config.CONFIG.__dict__.update(saved_config)
        asimov._LEVEL[:] = saved_level
