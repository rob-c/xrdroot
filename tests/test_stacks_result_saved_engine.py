"""The tail of three small engines: a container's identity, a fit's printed result, and two guards.

``stacks``' two containers - ``TMultiGraph`` and ``THStack`` - are a name, a title and a list, and
four of the list's lines had never run: the refusal of something that is not a graph, ``name``,
``title`` and the repr. The oracle matters for one of them only - ``THStack::GetName`` returns the
``TNamed`` name - and the rest are this engine's own spelling of it.

``fit/result.py``'s ``minuit2_report`` prints what ``Minuit2Minimizer`` itself says of a verbose
fit: four lines, then each parameter. An *invalid* minimum stops before the parameters, because it
has nothing to report of them, and a parameter that was fixed prints ``(fixed)`` with no error.
Those three lines are the module's last, and both are states a real fit reaches.

``function/saved.py`` refuses a compiled function with no samples and says which of two things went
wrong: no values at all (fewer than four, or two ends that do not rise) or values saved at a
histogram's bin centres, which repeat the upper end.

``moments.py``'s last two are the range's per-axis form (``Integral([1, 1], [3, 3])`` passes one
bound per axis rather than one number) and the interpolation below the first bin centre, where ROOT
holds the end bin flat rather than extrapolating: the point is in bin 1 and the fraction along it
is 0.
"""

from __future__ import annotations

import pytest

from xrdroot import moments
from xrdroot.errors import FormatError, UnsupportedFeatureError
from xrdroot.fit.result import FitResult
from xrdroot.function.saved import usable
from xrdroot.hist import Histogram
from xrdroot.stacks import MultiGraph, Stack


def test_a_multigraph_reports_the_name_and_title_the_file_gave_it() -> None:
    """``GetName``/``GetTitle`` are the ``TNamed`` pair ROOT writes into every container."""
    members = {"TNamed": {"fName": "mg", "fTitle": "two graphs"}, "fGraphs": []}
    held = MultiGraph("TMultiGraph", members)
    assert (held.name, held.title) == ("mg", "two graphs")


def test_a_multigraph_prints_its_class_name_and_how_many_it_holds() -> None:
    """ROOT has no such repr - this engine's names the class, and counts what the file listed."""
    held = MultiGraph("TMultiGraph", {"TNamed": {"fName": "mg", "fTitle": ""}, "fGraphs": []})
    assert repr(held) == "<TMultiGraph 'mg' of 0>"


def test_a_stack_refuses_something_that_is_not_a_histogram() -> None:
    """A ``THStack`` holds histograms and nothing else; the refusal names the first stranger."""
    with pytest.raises(FormatError, match="holds 1 things that are not a Histogram, the first"):
        Stack("THStack", {"TNamed": {"fName": "s", "fTitle": ""}, "fHists": [object()]})


def _result(*, valid: bool, fixed: tuple[bool, ...]) -> FitResult:
    return FitResult(
        parameters=[1.5, 2.5],
        errors=[0.25, 0.0],
        covariance=[[0.0625, 0.0], [0.0, 1.0]],
        names=["Constant", "Slope"],
        fcn=3.25,
        ndf=4,
        edm=1e-9,
        nfev=17,
        status=0 if valid else 4,
        valid=valid,
        fixed=fixed,
    )


def test_an_invalid_minimums_report_stops_before_its_parameters() -> None:
    """Minuit2 prints FVAL, Edm and Nfcn at six figures for an unbelievable minimum, then stops."""
    printed = _result(valid=False, fixed=(False, False)).minuit2_report(200, 0.1, 1)
    lines = printed.splitlines()
    assert len(lines) == 5
    assert "Invalid minimum - status = 4" in lines[1]
    assert lines[2].startswith("FVAL  = 3.25")
    assert lines[4] == "Nfcn  = 17"


def test_a_fixed_parameter_prints_without_an_error() -> None:
    """``(fixed)`` instead of ``+/-``: a held parameter has no error for Minuit to fill in."""
    printed = _result(valid=True, fixed=(False, True)).minuit2_report(200, 0.1, 1)
    assert "Slope\t  = 2.5\t (fixed)" in printed
    assert "Constant\t  = 1.5\t +/-  0.25" in printed


def test_a_compiled_function_with_no_samples_is_refused_in_a_full_sentence() -> None:
    """No values at all, or two ends that do not rise, reads as ``holds no saved values``."""
    with pytest.raises(UnsupportedFeatureError, match="holds no saved values"):
        usable(None, "unconverted")
    with pytest.raises(UnsupportedFeatureError, match="holds no saved values"):
        usable([1.0, 2.0, 3.0], "short")


def test_a_compiled_function_saved_at_bin_centres_says_so() -> None:
    """A histogram's fit repeats its upper end, and that repeated pair is the second reason."""
    with pytest.raises(UnsupportedFeatureError, match="saved its values at the bins"):
        usable([1.0, 2.0, 3.0, 3.0], "from_a_fit")


def test_a_two_dimensional_integral_takes_one_bound_per_axis() -> None:
    """``Integral([1, 1], [3, 3])``: a list is one bound per axis, where a number is x's alone."""
    hist = Histogram.book("h", (3, 0.0, 3.0), (3, 0.0, 3.0))
    for x in range(3):
        for y in range(3):
            hist.fill([x + 0.5], [y + 0.5], weight=float(10 * (x + 1) + (y + 1)))
    total, error = moments.integral(hist, [1, 1], [3, 3], False)
    weights = [10 * x + y for x in (1, 2, 3) for y in (1, 2, 3)]
    assert total == pytest.approx(sum(weights))
    #: A weighted fill sums the weights' squares, so ROOT's error is the root of them
    assert error == pytest.approx(sum(weight * weight for weight in weights) ** 0.5)


def test_interpolating_below_the_first_centre_holds_the_edge_bin_flat() -> None:
    """Past the first centre both corners are that bin: the fraction is 0, its content answers."""
    hist = Histogram.book("h", (3, 0.0, 3.0), (3, 0.0, 3.0))
    hist.fill([0.5], [0.5], weight=7.0)
    assert moments.interpolate_grid(hist, (-10.0, -10.0)) == 7.0
