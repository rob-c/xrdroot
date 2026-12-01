"""The compensated sum RooFit's likelihoods add their terms with.

RooFit's ``KahanSum`` runs one running sum and one carry, so the compiled kernel must add
exactly the same steps in exactly the same order as the loop does: the likelihood's last bits
decide where Minuit goes, and a different sum is a different fit.
"""

from __future__ import annotations

import sys
from typing import Any

import numpy as np

from xrdroot.roofit.fitting import kahan
from xrdroot.roofit.fitting.kahan import COMPILED_ABOVE, Kahan


def _looped(total: float, carry: float, values: np.ndarray[Any, Any]) -> tuple[float, float]:
    """The recurrence written out, as the interpreter runs it."""
    for x in values:
        y = x - carry
        t = total + y
        carry = (t - total) - y
        total = t
    return total, carry


def test_a_large_array_sums_bit_identically_through_the_compiled_kernel(monkeypatch):
    monkeypatch.setattr(kahan, "_compiled", None)
    values = np.random.default_rng(7).normal(1.0, 0.1, COMPILED_ABOVE * 2)
    fast = Kahan().extend(values)
    slow_total, slow_carry = _looped(0.0, 0.0, values)
    assert fast.total == slow_total and fast.carry == slow_carry


def test_a_small_array_or_a_plain_list_stays_in_the_loop(monkeypatch):
    """Below the threshold the compiled loop is not worth its one-time compile."""
    monkeypatch.setattr(kahan, "_compiled", False)
    few = np.arange(3000.0)
    assert Kahan().extend(few).total == _looped(0.0, 0.0, few)[0]
    listed = Kahan().extend([0.5, 0.25, 0.125])
    assert (listed.total, listed.carry) == _looped(0.0, 0.0, np.array([0.5, 0.25, 0.125]))


def test_a_large_array_without_numba_sums_by_the_loop_just_the_same(monkeypatch):
    monkeypatch.setattr(kahan, "_compiled", False)
    values = np.arange(float(COMPILED_ABOVE * 2))
    summed = Kahan().extend(values)
    assert summed.total == _looped(0.0, 0.0, values)[0]


def test_a_kernel_that_cannot_run_falls_back_once_and_forever(monkeypatch):
    def broken(total: float, carry: float, values: object) -> tuple[float, float]:
        raise RuntimeError("no compilation here")

    monkeypatch.setattr(kahan, "_compiled", broken)
    values = np.arange(float(COMPILED_ABOVE * 2))
    assert Kahan().extend(values).total == _looped(0.0, 0.0, values)[0]
    assert kahan._compiled is False


def test_the_kernel_is_the_same_recurrence_read_by_the_interpreter_too():
    values = np.arange(3000.0)
    assert kahan._kernel(0.0, 0.0, values.tolist()) == _looped(0.0, 0.0, values)


def test_a_kit_without_numba_falls_back_to_the_loop_and_remembers_it(monkeypatch):
    monkeypatch.setattr(kahan, "_compiled", None)
    monkeypatch.setitem(sys.modules, "numba", None)
    values = np.arange(float(COMPILED_ABOVE * 2))
    assert Kahan().extend(values).total == _looped(0.0, 0.0, values)[0]
    assert kahan._compiled is False


def test_the_running_sums_carry_corrects_the_rounding_a_plain_sum_loses():
    terms = np.array([1.0, 1e-16, 1e-16, 1e-16, 1e-16])
    naive = 0.0
    for x in terms:
        naive += float(x)
    compensated = Kahan()
    for x in terms:
        compensated.add(float(x))
    assert compensated.total > naive
    assert compensated.total == _looped(0.0, 0.0, terms)[0]
