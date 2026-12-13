"""``RooNDKeysPdf``: the adaptive kernel estimate in more than one dimension."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT


@pytest.fixture
def cloud():
    rng = np.random.default_rng(11)
    x = ROOT.RooRealVar("x", "x", -4.0, 4.0)
    y = ROOT.RooRealVar("y", "y", -4.0, 4.0)
    data = ROOT.RooDataSet("d", "d", {x, y})
    data.add_columns({"x": rng.normal(0, 1, 200), "y": rng.normal(0, 1, 200)})
    return x, y, data


def _at(x, y, where):
    for one, value in zip((x, y), where, strict=True):
        one.setVal(value)


def test_the_estimate_is_largest_where_the_events_are(cloud):
    x, y, data = cloud
    estimate = ROOT.RooNDKeysPdf("k", "k", [x, y], data, "")
    _at(x, y, (0.0, 0.0))
    centre = estimate.getVal()
    _at(x, y, (3.9, 3.9))
    edge = estimate.getVal()
    assert centre > 0.0
    assert edge < centre / 100.0
    assert "2 dimension" in repr(estimate)


def test_the_estimate_is_the_kernels_sum_and_its_integral_the_events(cloud):
    x, y, data = cloud
    estimate = ROOT.RooNDKeysPdf("k", "k", [x, y], data)
    _at(x, y, (0.3, -0.2))
    assert estimate.createIntegral({x, y}).getVal() == pytest.approx(200.0, rel=1e-12)
    density = estimate.getVal(ROOT.RooArgSet(x, y))
    assert density == pytest.approx(estimate.getVal() / 200.0, rel=1e-12)


def test_mirroring_keeps_an_estimate_from_falling_off_at_the_edges():
    x = ROOT.RooRealVar("x", "x", 0.0, 1.0)
    data = ROOT.RooDataSet("d", "d", {x})
    data.add_columns({"x": np.linspace(0.01, 0.99, 50)})
    plain = ROOT.RooNDKeysPdf("k", "k", ROOT.RooArgList(x), data, "")
    mirrored = ROOT.RooNDKeysPdf("km", "km", ROOT.RooArgList(x), data, "m")
    x.setVal(0.0)
    assert mirrored.getVal() == pytest.approx(2.0 * plain.getVal(), rel=1e-9)


def test_rho_is_a_number_a_vector_or_variables(cloud):
    x, y, data = cloud
    _at(x, y, (0.3, -0.2))
    each = ROOT.TVectorD(2)
    each[0] = each[1] = 0.5
    varying = ROOT.RooArgList(ROOT.RooRealVar("rx", "", 0.5), ROOT.RooRealVar("ry", "", 0.5))
    one = ROOT.RooNDKeysPdf("a", "a", ROOT.RooArgList(x, y), data, "a", 0.5)
    value = one.getVal()
    for rho in (each, varying):
        other = ROOT.RooNDKeysPdf("b", "b", ROOT.RooArgList(x, y), data, rho, "a")
        assert other.getVal() == pytest.approx(value, rel=1e-12)
    weights = one.getWeights(0)
    assert (weights.GetNrows(), weights.GetNcols()) == (200, 3)


def test_a_histogram_is_estimated_too():
    x, y = ROOT.RooRealVar("x", "x", 0.0, 4.0), ROOT.RooRealVar("y", "y", 0.0, 4.0)
    h = ROOT.TH2F("ndkeys_h", "", 4, 0.0, 4.0, 4, 0.0, 4.0)
    h.Fill(1.5, 2.5, 3.0)
    h.Fill(2.5, 1.5, 2.0)
    estimate = ROOT.RooNDKeysPdf("k", "k", ROOT.RooArgList(x, y), h, "")
    assert estimate.createIntegral({x, y}).getVal() == pytest.approx(5.0, rel=0.05)


def test_an_estimate_with_no_observables_says_so(cloud):
    _, _, data = cloud
    with pytest.raises(ValueError, match="at least one observable"):
        ROOT.RooNDKeysPdf("k", "k", [], data)


def test_a_kernel_estimates_integral_is_in_closed_form_and_announced_nowhere(cloud, capsys):
    """ROOT knows the integral over all the observables, so neither a plot's copy of it nor a
    histogram of one says a word, where a Gaussian whose mean is a function does say one."""
    from xrdroot.roofit import integration

    x, y, data = cloud
    estimate = ROOT.RooNDKeysPdf("k", "k", [x, y], data)
    capsys.readouterr()
    integration.announce(estimate, frozenset({"x", "y"}))
    integration.announce(estimate, frozenset({"x", "y"}), normalising=True)
    assert capsys.readouterr().out == ""
