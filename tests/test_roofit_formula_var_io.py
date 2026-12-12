"""``RooFormulaVar`` crosses the workspace writer and reader, in a density and alone.

ROOT 6.40.04 wrote ``tests/data/roofit-formulavar.root``: ``x`` in [0, 10], the
formula ``exp(-0.3*x)*(1+0.2*x)``, and a ``RooWrapperPdf`` over it. Every
expected number here was printed by ROOT's own PyROOT for that workspace. The
formula's value is a C library ``exp`` and the wrapper's normalisation ROOT's
own numeric integral, so the two agree to the last bit or two rather than
exactly: the tolerance is ULP-scale and says so.
"""

from __future__ import annotations

import pathlib
from contextlib import contextmanager
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot import open_root
from xrdroot.cli.diff import Tolerance, compare
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.roofit import rng
from xrdroot.roofit.io.build import MAKERS, Builder
from xrdroot.roofit.io.records import record

#: A workspace ROOT 6.40 wrote: one observable, one formula, one wrapped formula.
FIXTURE = pathlib.Path(__file__).parent / "data" / "roofit-formulavar.root"

#: ``exp(-0.3*x)*(1+0.2*x)``, ten per cent of the way along [0, 10] each time.
POINTS = [0.0, 1.0, 2.5, 7.0, 10.0]
#: The formula at those points, as ROOT printed it.
VALUES = [1.0, 0.8889818648180614, 0.708549829111522, 0.29389542780715655,
          0.14936120510359183]  # fmt: skip
#: The wrapper of it, normalised: ROOT's value over its numeric integral, 4.947046928760272.
NORMALISED = [0.2021407951855835, 0.17969950105988583, 0.14322682588521235,
              0.05940825547834588, 0.030191992769517086]  # fmt: skip
#: libm and NumPy round ``exp`` and the quadrature differently; both are 1e-7-accurate.
REL = 1e-12


@pytest.fixture(autouse=True)
def _session(tmp_path: Any, monkeypatch: Any) -> Any:
    monkeypatch.setattr(rng, "_GENERATOR", [])
    with contextmanager(fresh)(tmp_path):
        yield


def written() -> Any:
    """ROOT's own workspace read back: the objects outlive the file, as elsewhere in these tests."""
    with open_root(str(FIXTURE)) as source:
        return source["w"]


def test_a_workspace_root_wrote_reads_its_formula_and_the_variables_it_names() -> None:
    w = written()
    x, form = w.var("x"), w.function("form")
    assert form.expression() == "exp(-0.3*x)*(1+0.2*x)"
    assert [one.GetName() for one in form.actual] == ["x"]
    found = []
    for point in POINTS:
        x.setVal(point)
        found.append(form.getVal())
    assert found == pytest.approx(VALUES, rel=REL)


def test_a_workspace_root_wrote_reads_its_wrapped_formula_back() -> None:
    """The wrapper is not a density of its own until it is normalised: ``getVal`` is the formula."""
    w = written()
    x, wrapped = w.var("x"), w.pdf("wrapform")
    assert wrapped.selfNormalized() is False
    raw, normalised = [], []
    for point in POINTS:
        x.setVal(point)
        raw.append(wrapped.getVal())
        normalised.append(wrapped.getVal([x]))
    assert raw == pytest.approx(VALUES, rel=REL)
    assert normalised == pytest.approx(NORMALISED, rel=REL)


def test_the_formula_integrates_to_roots_own_number_over_the_range() -> None:
    w = written()
    x, form = w.var("x"), w.function("form")
    assert float(form.createIntegral([x]).getVal()) == pytest.approx(4.947046928760272, rel=REL)


def test_a_workspace_root_wrote_is_written_again_as_the_file_root_wrote(tmp_path: Any) -> None:
    """Every record of ROOT's own workspace, written back by xrdroot: none of them differs."""
    filename = tmp_path / "formula.root"
    assert written().writeToFile(str(filename)) is True
    with open_root(str(FIXTURE)) as native, open_root(str(filename)) as made:
        assert list(compare(native, made, Tolerance())) == []


def test_a_formula_made_here_keeps_its_expression_and_its_value_through_a_file(
    tmp_path: Any,
) -> None:
    x = ROOT.RooRealVar("x", "x", 0.5, 0.0, 10.0)
    y = ROOT.RooConstVar("y", "y", 1.5)
    form = ROOT.RooFormulaVar("form", "form", "x*x+2*y", ROOT.RooArgList(x, y))
    wrapped = ROOT.RooWrapperPdf("wrapform", "wrapform", form)
    workspace = ROOT.RooWorkspace("w", "w")
    assert workspace.Import(form) is False
    assert workspace.Import(wrapped, ROOT.RooFit.RecycleConflictNodes()) is False
    before = form.getVal()
    filename = tmp_path / "made.root"
    assert workspace.writeToFile(str(filename)) is True
    with open_root(str(filename)) as source:
        found = source["w"]
    x = found.var("x")
    x.setVal(0.5)
    assert found.function("form").expression() == "x*x+2*y"
    assert found.function("form").getVal() == pytest.approx(before, rel=1e-15)
    assert found.pdf("wrapform").func is found.function("form")


def test_a_formula_written_with_binnings_of_its_own_is_refused_rather_than_flattened() -> None:
    """ROOT's ``_binnings`` makes a formula piecewise flat; reading it without them is a lie."""
    held = record("RooFormulaVar")
    held.m["_binnings"] = {0: record("RooUniformBinning")}
    with pytest.raises(UnsupportedFeatureError, match="RooFormulaVar per-observable binnings"):
        MAKERS["RooFormulaVar"](Builder(), held)
