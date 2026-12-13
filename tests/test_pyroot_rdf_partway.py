"""``RResultPtr::OnPartialResult``: a result looked at while the event loop fills it."""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.execute import run_source

#: A macro and, below, what ROOT 6.40.04 prints running it.
MACRO = r"""
void partway() {
   ROOT::RDataFrame d(8);
   auto df = d.Define("x", "double(rdfentry_)");
   auto h = df.Histo1D<double>({"h", "t", 8, 0., 8.}, "x");
   h.OnPartialResult(h.kOnce, [](TH1D &h_) { printf("once %g\n", h_.GetEntries()); });
   h.OnPartialResult(3, [](TH1D &h_) {
      printf("hist %s %g %g\n", h_.GetName(), h_.GetEntries(), h_.GetMean());
   });
   auto c = df.Filter("x > 2").Count().OnPartialResultSlot(
      2, [](unsigned int slot, ULong64_t n) { printf("count %u %llu\n", slot, n); });
   auto m = df.Max("x");
   double last = 0;
   m.OnPartialResult(4, [&last](double v) { last = v; printf("max %g\n", v); });
   auto t = df.Take<double>("x");
   t.OnPartialResult(4, [&](std::vector<double> &v) {
      printf("take %zu %g\n", v.size(), v.back());
   });
   printf("%g %llu %g\n", h->GetEntries(), *c, last);
}
"""

ROOTS = """once 0
count 0 0
hist h 3 1
count 0 1
max 3
take 4 3
hist h 6 2.5
count 0 3
count 0 5
max 7
take 8 7
8 5 7
"""


def test_a_macro_looks_at_its_results_when_root_does(capfd: Any) -> None:
    run_source(MACRO, "partway.C")
    assert capfd.readouterr().out == ROOTS


def test_a_callback_is_given_the_kind_of_object_the_result_is() -> None:
    seen: list[Any] = []
    result = ROOT.RDataFrame(4).Define("x", "rdfentry_").Histo1D(("h", "", 4, 0, 4), "x")
    assert result.OnPartialResult(2, seen.append) is result
    assert not seen and result.GetEntries() == 4
    assert [(type(made).__name__, made.GetEntries()) for made in seen] == [("TH1D", 2), ("TH1D", 4)]


def test_a_null_pointer_and_a_result_with_nothing_partway_are_refused() -> None:
    with pytest.raises(RuntimeError, match="null RResultPtr"):
        ROOT.RDF.RResultPtr().OnPartialResult(1, print)
    spread = ROOT.RDataFrame(4).Define("x", "rdfentry_").StdDev("x")
    with pytest.raises(UnsupportedFeatureError, match="StdDev does not support callbacks"):
        spread.OnPartialResultSlot(1, print)
