"""``fit.minuit``'s two ends: Minuit2's own words, and ``Contour``'s three answers.

``minuit_messages`` raises iminuit's print level around a fit and rewrites what Minuit2 says the
way ROOT's message system says it: iminuit's ``W <where> <text>`` becomes
``Warning in <Minuit2>: <where> <text>`` on **standard error**, and a line that is not Minuit2's
passes through to standard output untouched. That was the module's last unexercised block, and it
matters because ROOT's own tests grep stderr for those warnings.

``contour`` is ``Minuit2Minimizer::Contour``: MnContours at the minimum's own error level. It has
three answers, and all three are measured here:

* a valid minimum at a stationary point gives exactly ``npoints`` points - 20 for a parabola whose
  minimum is at (1, 2), the first of them (0, 2) to a rounding;
* an invalid minimum prints ``Error in <Minuit2>: Minuit2Minimizer::Contour Invalid function
  minimum`` and answers ``None``;
* a *valid* minimum against a **limit** prints ``Invalid result from MnContours`` and answers
  ``None``, because the contour runs out of the allowed region and MnContours returns fewer points
  than were asked for. That third case is why the count is checked at all.

Both messages are ROOT's own text, so a test that greps for them is checking ROOT's behaviour
rather than this engine's spelling.
"""

from __future__ import annotations

import contextlib
import io
from typing import Any

import pytest

from xrdroot.fit import minuit as mn

_OPTIONS = {
    "errordef": 1.0,
    "tolerance": 0.1,
    "strategy": 1,
    "errors": None,
    "limits": None,
    "fixed": None,
}


def _parabola(p: Any) -> float:
    """``(a - 1)^2 + (b - 2)^2``: a minimum at (1, 2) that Minuit2 reaches in a few calls."""
    return float((p[0] - 1.0) ** 2 + (p[1] - 2.0) ** 2)


def _fitted(limits: Any = None, calls: int = 200) -> Any:
    options = dict(_OPTIONS, limits=limits)
    started = [0.95, 2.0] if limits is not None else [0.0, 0.0]
    found = mn._configured(_parabola, started, ["a", "b"], options)
    found.migrad(ncall=calls, iterate=1, use_simplex=False)
    return found


def test_minuit2_s_own_warning_becomes_root_s_warning_on_standard_error() -> None:
    """iminuit writes ``W MnStrategy <text>``; ROOT writes ``Warning in <Minuit2>:`` and then it."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        with mn.minuit_messages():
            print("W MnStrategy Reached the maximum number of calls")
    assert "Warning in <Minuit2>: MnStrategy Reached the maximum number of calls" in err.getvalue()
    assert "W MnStrategy" not in out.getvalue()


def test_a_line_that_is_not_minuit2_s_passes_through_to_standard_output() -> None:
    """The level is raised for Minuit2's warnings; anything else printed inside stays as it was."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        with mn.minuit_messages():
            print("a plain line")
    assert out.getvalue().strip() == "a plain line"


def test_a_valid_minimum_answers_the_contour_it_was_asked_for() -> None:
    """20 points around (1, 2) at the minimum's own error level; the first is on the a axis."""
    found = mn.contour(_fitted(), 0, 1, 20)
    assert found is not None
    assert len(found) == 20
    assert found[0] == pytest.approx((0.0, 2.0), abs=1e-6)


def test_an_invalid_minimum_has_no_contour_and_says_so() -> None:
    """A minimum Minuit does not believe has no error level to draw at; ROOT's error names it."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert mn.contour(_fitted(calls=1), 0, 1, 20) is None
    assert "Minuit2Minimizer::Contour Invalid function minimum" in err.getvalue()


def test_a_minimum_against_a_limit_answers_no_contour_rather_than_a_short_one() -> None:
    """MnContours returns fewer points where the contour leaves the allowed region; ROOT refuses."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert mn.contour(_fitted(limits=[(0.9, 1.0), (1.5, 2.5)]), 0, 1, 20) is None
    assert "Invalid result from MnContours" in err.getvalue()


def test_a_stalled_fit_s_own_warnings_reach_standard_error_as_roots() -> None:
    """The engine prints the ``W`` lines itself, and the relay writes them as ROOT does.

    A linear function has no valley, so its descent meets every state Minuit2 has a
    word for - and each word arrives on standard error as ``Warning in <Minuit2>:``
    with the class that said it in front, which is what ROOT's ``CheckDiagsRAII``
    matches on. The level is put back afterwards, so the next fit is quiet.
    """
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        with mn.minuit_messages():
            mn.minimize(lambda p: p[0] + 1.0, [2.0], names=("x",))
    warned = [each for each in err.getvalue().splitlines() if "Minuit2" in each]
    assert warned[0] == (
        "Warning in <Minuit2>: DavidonErrorUpdator delgam < 0 : first derivatives"
        " increasing along search line (details in info log)"
    )
    assert any(each.startswith("Warning in <Minuit2>: VariableMetricBuilder") for each in warned)
    assert mn.core().MnPrint.global_level == 0
