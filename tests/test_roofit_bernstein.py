"""``RooBernstein``: ROOT 6.40's Bernstein-basis density, its integrals and the curves of it.

Every expected number here was printed by ROOT 6.40.04 through PyROOT, for the
same four coefficients (0.3, 0.7, 0.2, 0.5) on the same ``x`` in [0, 100] with
the same named ranges. ROOT's own ``evaluate`` goes through its vectorised
Bernstein kernel while this recurrence is RooFit's ``MathFuncs`` one, so the two
agree to the last bit or two rather than exactly: the tolerance says so.
"""

from __future__ import annotations

import pathlib
from typing import Any

import numpy as np
import pytest

from xrdroot import open_root
from xrdroot.cli.diff import Tolerance, compare
from xrdroot.roofit import mathsfuncs as mf
from xrdroot.roofit.pdfs.basic import RooBernstein, RooPolynomial
from xrdroot.roofit.pdfs.wrapper import RooWrapperPdf
from xrdroot.roofit.polyfunc import RooPolyFunc
from xrdroot.roofit.rng import RooRandom
from xrdroot.roofit.variables import RooConstVar, RooRealVar
from xrdroot.roofit.workspace import RooWorkspace

#: A workspace ROOT 6.40 wrote: ``x`` in [0, 100] with the range ``left``, a Bernstein basis over
#: ``left``, the ``RooPolyFunc`` ``2x^2 + 5`` and a ``RooWrapperPdf`` of it.
FIXTURE = pathlib.Path(__file__).parent / "data" / "roofit-bernstein.root"

#: ROOT and this differ only in which way the same series is rounded.
REL = 1e-15

#: The value RooFit's recurrence gives before the density divides by it, at ROOT's points.
VALUES = [0.3, 0.35346249999999996, 0.4364234374999999, 0.4628999999999999,
          0.4375, 0.40009999999999996, 0.49123829999999996, 0.5]  # fmt: skip
#: The same points, ten per cent of the way into [0, 100] each time.
POINTS = [0.0, 5.0, 17.5, 30.0, 50.0, 70.0, 99.0, 100.0]


def observed(*, ranges: bool = False) -> tuple[RooRealVar, RooBernstein]:
    """``x`` in [0, 100] with ROOT's own test's ranges, and the density over it."""
    x = RooRealVar("x", "x", 0.0, 0.0, 100.0)
    for name, (low, high) in (
        ("range1", (0.0, 30.0)),
        ("range2", (30.0, 70.0)),
        ("range3", (70.0, 100.0)),
        ("FULL", (0.0, 100.0)),
    ):
        if ranges or name != "FULL":
            x.setRange(name, low, high)
    coefs = [RooRealVar(f"c{i}", "coefficient", value, 0.0, 10.0)
             for i, value in enumerate((0.3, 0.7, 0.2, 0.5))]  # fmt: skip
    return x, RooBernstein("bern", "bernstein PDF", x, coefs)


def test_the_value_is_the_bernstein_series_root_computes() -> None:
    """Degree three, four coefficients, at every point ROOT was asked for."""
    x, bern = observed()
    found = []
    for point in POINTS:
        x.setVal(point)
        found.append(bern.getVal())
    assert found == pytest.approx(VALUES, rel=REL)


def test_a_density_normalised_over_its_range_divides_by_its_integral() -> None:
    """``getVal(x)`` is that value over 42.5, the integral over the whole of ``x``."""
    x, bern = observed()
    for point, value in zip(POINTS, VALUES, strict=True):
        x.setVal(point)
        assert bern.getVal([x]) == pytest.approx(value / 42.5, rel=REL)
        assert bern.getVal() == pytest.approx(value, rel=REL)


def test_the_analytic_integral_over_each_named_range_is_roots() -> None:
    """``range1``, ``range2`` and ``range3`` add to the whole, as ROOT's do."""
    x, bern = observed(ranges=True)
    expected = {"range1": 12.31425, "range2": 17.419999999999998,
                "range3": 12.765750000000006, "FULL": 42.50000000000001}  # fmt: skip
    found = {name: float(bern.createIntegral(x, Range=name).getVal()) for name in expected}
    assert found == pytest.approx(expected, rel=REL)
    assert found["range1"] + found["range2"] + found["range3"] == pytest.approx(
        found["FULL"], rel=REL
    )
    assert float(bern.createIntegral(x).getVal()) == pytest.approx(42.50000000000001, rel=REL)


def test_the_basis_is_mapped_from_the_reference_range_it_was_given() -> None:
    """With the basis over [10, 40], ``x`` at 10 is the first coefficient and 40 the last."""
    x, bern = observed()
    x.setRange("left", 10.0, 40.0)
    bern.selectNormalizationRange("left", True)
    x.setVal(10.0)
    assert bern.getVal() == pytest.approx(0.3, rel=REL)
    x.setVal(40.0)
    assert bern.getVal() == pytest.approx(0.5, rel=REL)
    # ROOT's own integral over [10, 40] of a basis over [10, 40]: the mean coefficient times 30.
    assert float(bern.createIntegral(x, Range="left").getVal()) == pytest.approx(
        12.750000000000002, rel=REL
    )


def test_selecting_a_reference_range_without_force_leaves_the_basis_alone() -> None:
    """ROOT 6.40's own guard: an unset range is only ever set by ``force=True``."""
    x, bern = observed()
    x.setRange("left", 10.0, 40.0)
    x.setVal(10.0)
    bern.selectNormalizationRange("left")
    assert bern.getVal() == pytest.approx(0.39470000000000005, rel=REL)  # still [0, 100]'s
    bern.selectNormalizationRange(None)
    bern.selectNormalizationRange("left", True)
    bern.selectNormalizationRange("range2")  # a range that is set is replaced without force
    x.setVal(30.0)
    assert bern.getVal() == pytest.approx(0.3, rel=REL)  # the first coefficient of [30, 70]
    x.setVal(70.0)
    assert bern.getVal() == pytest.approx(0.5, rel=REL)
    assert float(bern.createIntegral(x, Range="range2").getVal()) == pytest.approx(17.0, rel=REL)


def test_a_bernstein_without_coefficients_has_no_value() -> None:
    """No coefficients is no polynomial: ROOT's ``bernstein`` answers a NaN."""
    x, _ = observed()
    assert np.isnan(RooBernstein("none", "none", x, []).getVal())


def test_the_factory_makes_a_bernstein_by_its_class_name() -> None:
    """``RooBernstein::bern(x[...], {c0[...], ...})``: the basis is the object's own list."""
    w = RooWorkspace("w")
    w.factory("RooBernstein::bern(x[0,100], {c0[0.3,0,10], c1[0.7,0,10], c2[0.2,0,10],"
               " c3[0.5,0,10]})")  # fmt: skip
    bern, x = w.pdf("bern"), w.var("x")
    x.setVal(50.0)
    assert bern.getVal([x]) == pytest.approx(0.010294117647058822, rel=REL)
    assert [one.GetName() for one in bern.getParameters([x])] == ["c0", "c1", "c2", "c3"]


def test_a_curve_of_the_density_is_the_density_normalised() -> None:
    """``plotOn`` draws value over integral: ROOT's curve ``bern_Norm[x]``, 2.5% of the way in."""
    x, bern = observed()
    frame = x.frame()
    bern.plotOn(frame)
    curve = frame.getObject(0)
    assert curve.GetName() == "bern_Norm[x]"
    assert (curve.Eval(25.0), curve.Eval(75.0)) == pytest.approx(
        (0.010772058823529409, 0.009374999999999998), rel=1e-9
    )


def test_a_bernstein_density_generates_inside_its_range_and_fits_its_coefficients_back() -> None:
    """ROOT's own fit of the same 2000 events: the coefficients and the likelihood, to 1e-9."""
    x, bern = observed()
    RooRandom.randomGenerator().SetSeed(4357)
    data = bern.generate(x, 2000)
    values = np.asarray(data.column("x"))
    assert (len(values), values.min() >= 0.0, values.max() <= 100.0) == (2000, True, True)
    result = bern.fitTo(data, PrintLevel=-1, Save=True)
    assert result.status() == 1  # ROOT's own status for this fit
    expected = [0.3332733801860638, 0.6392462742533533, 0.24603851742015959,
                0.49170909677837493]  # fmt: skip
    assert [one.getVal() for one in bern.coefs] == pytest.approx(expected, rel=1e-9)
    assert result.minNll() == pytest.approx(9206.368441437246, rel=1e-12)


def test_bernstein_and_its_integral_agree_with_root_at_every_degree() -> None:
    """``MathFuncs::bernstein``'s branches: no coefficient, one, two, and the general degree."""
    assert np.isnan(float(mf.bernstein([], np.float64(3.0), 0.0, 1.0)))
    assert float(mf.bernstein([0.5], np.float64(0.75), 0.0, 100.0)) == 0.5
    assert [float(mf.bernstein([0.5, 1.5], np.float64(v), 0.0, 100.0))
            for v in (0.0, 10.0, 40.0, 65.0, 90.0, 100.0)] == pytest.approx(
        [0.5, 0.6, 0.9, 1.15, 1.4, 1.5], rel=REL)
    assert [float(mf.bernstein([0.5, 1.5, 2.5], np.float64(v), 0.0, 100.0))
            for v in (0.0, 10.0, 40.0, 65.0, 90.0, 100.0)] == pytest.approx(
        [0.5, 0.7, 1.3, 1.8, 2.3, 2.5], rel=REL)
    assert mf.bernstein([0.3, 0.7, 0.2, 0.5], np.array([0.0, 50.0]), 0.0, 100.0
                        ) == pytest.approx([0.3, 0.4375], rel=REL)  # fmt: skip


def test_the_bernstein_integral_is_roots_at_every_degree() -> None:
    """The power-basis sum ROOT integrates with, one coefficient at a time."""
    assert float(mf.bernstein_integral(40.0, 90.0, 0.0, 100.0, [])) == 0.0
    assert [float(mf.bernstein_integral(40.0, 90.0, 0.0, 100.0, coefs))
            for coefs in ([0.5], [0.5, 1.5], [0.5, 1.5, 2.5])] == pytest.approx(
        [25.0, 57.50000000000001, 89.99999999999999], rel=REL)


def test_a_binomial_coefficient_refuses_a_pair_that_has_none() -> None:
    """``binomial``: the short half multiplied out, and ROOT's NaN for an impossible pair."""
    assert (mf.binomial(4, 2), mf.binomial(5, 0), mf.binomial(3, 3), mf.binomial(9, 2)) == (
        6.0, 1.0, 1.0, 36.0)
    assert np.isnan(mf.binomial(2, 5)) and np.isnan(mf.binomial(-1, 0))


def test_the_densities_inputs_are_the_variable_and_the_coefficients() -> None:
    """``Print`` and the integral's routes to a closed form read the same proxies."""
    _, bern = observed()
    assert [one.GetName() for one in bern.servers()] == ["x", "c0", "c1", "c2", "c3"]
    assert bern.dependents() == frozenset({"x", "c0", "c1", "c2", "c3"})
    assert bern.analytic_names(frozenset({"x", "c0"}), None) == frozenset({"x"})
    assert bern.integral_code(frozenset({"x"})) == 1


def written() -> Any:
    """ROOT's own workspace read back: the objects outlive the file, as elsewhere in these tests."""
    with open_root(str(FIXTURE)) as source:
        return source["w"]


def test_a_workspace_root_wrote_reads_its_bernstein_back_at_root_s_own_points() -> None:
    """The basis range ``left``, then the values and the integral ROOT printed for them."""
    w = written()
    x, bern = w.var("x"), w.pdf("bern")
    assert bern._reference == "left"
    for point, value, normalised in (
        (10.0, 0.3, 0.0006090225563909774),
        (20.0, 0.462962962962963, 0.0009398496240601504),
        (50.0, 1.1296296296296295, 0.0022932330827067668),
        (90.0, 16.53703703703703, 0.03357142857142856),
    ):
        x.setVal(point)
        assert bern.getVal() == pytest.approx(value, rel=1e-14)
        assert bern.getVal([x]) == pytest.approx(normalised, rel=1e-14)
    assert float(bern.createIntegral(x, Range="left").getVal()) == pytest.approx(
        12.750000000000002, rel=1e-14
    )


def test_a_workspace_root_wrote_reads_its_wrapped_density_back() -> None:
    """``wrap`` over ``poly``: the values, and the integral the wrapper divides them by."""
    w = written()
    x, wrapped = w.var("x"), w.pdf("wrap")
    assert wrapped.selfNormalized() is False
    for point, value, normalised in (
        (20.0, 805.0, 0.0012065950537097179),
        (50.0, 5005.0, 0.007501873594803897),
    ):
        x.setVal(point)
        assert wrapped.getVal() == pytest.approx(value, rel=1e-14)
        assert wrapped.getVal([x]) == pytest.approx(normalised, rel=1e-14)


def test_a_workspace_root_wrote_reads_its_polynomial_back_term_by_term() -> None:
    """``poly`` as ROOT writes it, and its value at 2: nothing was folded away on the way in."""
    w = written()
    x, polynomial = w.var("x"), w.obj("poly")
    assert polynomial.asString() == "2 * (pow(x,2))+5"
    x.setVal(2.0)
    assert polynomial.getVal() == pytest.approx(13.0, rel=1e-14)


def test_a_workspace_root_wrote_is_written_again_as_the_file_root_wrote(tmp_path: Any) -> None:
    """Every record of ROOT's own workspace, written back by xrdroot: none of them differs."""
    filename = tmp_path / "bernstein.root"
    assert written().writeToFile(str(filename)) is True
    with open_root(str(FIXTURE)) as native, open_root(str(filename)) as made:
        assert list(compare(native, made, Tolerance())) == []


def test_a_workspace_made_here_of_these_classes_reads_back_its_own_values(tmp_path: Any) -> None:
    """A model with no named basis range and an already-normalised wrapper, round-tripped."""
    x = RooRealVar("x", "x", 0.5, 0.0, 10.0)
    coefs = [RooRealVar(f"c{i}", "coefficient", value, 0.0, 10.0)
             for i, value in enumerate((1.0, 2.0, 3.0))]  # fmt: skip
    bern = RooBernstein("bern", "bernstein", x, coefs)
    coefficients = [RooConstVar("a1", "a1", 0.4), RooConstVar("a2", "a2", 0.6)]
    polynomial = RooPolynomial("poly", "polynomial", x, coefficients)
    wrapped = RooWrapperPdf("wrap", "wrapped", polynomial, True)
    curve = RooPolyFunc("curve", "curve", [x])
    curve.addTerm(2.5, x, 2)
    curve.addTerm(-1.0)
    workspace = RooWorkspace("w", "w")
    for one in (bern, wrapped, curve):
        workspace.Import(one)
    before = (bern.getVal([x]), wrapped.getVal([x]), curve.getVal(), curve.asString())
    filename = tmp_path / "made.root"
    assert workspace.writeToFile(str(filename)) is True
    with open_root(str(filename)) as source:
        found = source["w"]
    x = found.var("x")
    x.setVal(0.5)
    assert found.pdf("bern")._reference is None
    after = (found.pdf("bern").getVal([x]), found.pdf("wrap").getVal([x]),
             found.obj("curve").getVal(), found.obj("curve").asString())  # fmt: skip
    assert after[:3] == pytest.approx(before[:3], rel=1e-15)
    assert found.pdf("wrap").selfNormalized() is True
    assert after[3] == before[3]
