"""A ``TF1``'s code that does something each time it is called is called as ROOT calls it."""

from __future__ import annotations

import functools

import numpy as np
import pytest

from xrdroot import cint
from xrdroot.pyroot.core.effects import has_effects

COUNTED = 0
REMEMBERED = np.zeros(2)


def _counting(x):
    global COUNTED
    COUNTED += 1
    return x * x


def _through_another(x, p):
    return _counting(x[0])


def _remembering(x, p):
    REMEMBERED[0] = x[0]
    return x[0]


def _recursive(x, p):
    return x[0] if p is None else _recursive(x, None)


def _printing(x, p):
    print(x[0])
    return x[0]


def _plain(x, p):
    own = np.zeros(1)
    own[0] = p[0]
    return own[0] * x[0]


class _Holder:
    hits = 0

    def __call__(self, x, p):
        self.hits += 1
        return x[0]

    def method(self, x, p):
        return x[0]


def _closed_over():
    calls = 0

    def counting(x, p):
        nonlocal calls
        calls += 1
        return x[0]

    def within(x, p):
        def inner():
            print(x[0])

        return inner()

    def unready(x, p):
        return later

    if calls:
        later = 1
    return counting, within, unready


@pytest.mark.parametrize("fn", [
    _counting, _through_another, _remembering, _printing, _Holder(), *_closed_over()[:2],
    functools.partial(_Holder.__call__, _Holder()),
])  # fmt: skip
def test_code_that_does_something_each_call_is_told(fn):
    assert has_effects(fn)


@pytest.mark.parametrize("fn", [
    _plain, _recursive, _Holder().method, _closed_over()[2], np.sin, abs, lambda x: x[0],
])  # fmt: skip
def test_code_that_only_answers_is_told(fn):
    assert not has_effects(fn)


#: What ROOT 6.40.04 prints, the repeated lines as a count of them.
MACRO = r"""
int n = 0; double last = 0;
struct Counter { int hits = 0; double at(double *x, double *p) { hits++; return x[0]; } };
double inner(double x) { n++; last = x; return x * x; }
double square(double *x, double *p) { return inner(x[0]); }
double says(double *x, double *p) { printf("%d;", x[0] > 5); return x[0]; }
void effects() {
   TF1 one("one", square, 0, 1, 0), two("two", says, 0, 1, 0);
   one.Integral(0, 1); printf("%d %g\n", n, last);
   two.Integral(0, 1); printf("\n");
   Counter counter;
   TF1 three("three", &counter, &Counter::at, 0, 1, 0);
   three.Integral(0, 1); printf("%d\n", counter.hits);
}
"""


def test_an_integral_calls_a_macro_s_function_at_each_point_in_root_s_order(tmp_path, capsys):
    """The last of QUADPACK's 21 points is the Kronrod node at 0.294, above the centre."""
    path = tmp_path / "effects.C"
    path.write_text(MACRO)
    cint.run(str(path))
    assert capsys.readouterr().out == f"21 0.647196\n{'0;' * 21}\n21\n"
