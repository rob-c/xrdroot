"""Duration literals share their original units while ROOT pad lengths stay adapted."""

from __future__ import annotations

import pytest

from cppstdsupport import isolated


@pytest.mark.parametrize(("suffix", "value", "period"), [
    ("ns", 1500, 1e-9),
    ("us", 25, 1e-6),
    ("ms", -2.5, 1e-3),
    ("s", 1.25, 1.0),
    ("min", 2, 60.0),
    ("h", 0.5, 3600.0),
])
def test_duration_literals_keep_all_units_as_durations(suffix, value, period) -> None:
    from xrdroot.cppstd import units
    from xrdroot.pycint.runtime import adapters
    from xrdroot.pycxx.runtime import units as legacy

    assert legacy.DURATIONS is units.DURATIONS
    assert legacy.duration_literal is units.duration_literal
    for made in (
        units.duration_literal(suffix, value),
        legacy.user_literal(suffix, value),
        adapters.user_literal(suffix, value),
    ):
        assert made is not None and made.count() == value and made.period == period


def test_root_pad_literal_dispatch_remains_in_the_interpreter_adapter(monkeypatch) -> None:
    from types import SimpleNamespace

    from xrdroot.pycint.runtime import adapters as units

    seen = []
    token = object()

    def normal(value):
        seen.append(value)
        return token

    monkeypatch.setattr(units, "ROOT", SimpleNamespace(RPadLength=SimpleNamespace(Normal=normal)))
    assert units.user_literal("_normal", 0.25) is token
    assert seen == [0.25]
    with pytest.raises(KeyError, match="_unknown"):
        units.user_literal("_unknown", 1)


def test_duration_literals_work_without_root_or_the_interpreter() -> None:
    isolated("""
from xrdroot.cppstd.units import DURATIONS, duration_literal
assert set(DURATIONS) == {'ns', 'us', 'ms', 's', 'min', 'h'}
ms = duration_literal('ms', 250)
assert ms is not None and ms.count() == 250 and ms.period == 1e-3
ns = duration_literal('ns', 1500)
assert ns is not None and ns.count() == 1500 and ns.period == 1e-9
assert duration_literal('_normal', 0.25) is None
""")
