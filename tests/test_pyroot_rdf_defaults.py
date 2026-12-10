"""The default columns of ``RDataFrame(tree, file, {"b"})``, taken where ROOT takes them.

ROOT fills in the frame's default columns wherever a list of names is empty: ``Filter(f,
{}, "name")`` as ``Filter(f)``, a histogram with any of its columns left out or empty,
and - when a template names a type more than there are axes - the weight too. ``Sum`` may
start at a value, and ``Min``, ``Max`` and ``Sum`` are a ``double`` unless the booking
names a type. What the macro prints is what ROOT 6.40.04 prints for it.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pycint.execute import run_source

#: A tree of five numbers and a vector; filters, definitions and loops given ``{}`` for
#: their columns; sums that start at a value; default columns that are too few; histograms,
#: a profile and graphs with columns left out; and the type each ``Min``, ``Max`` and
#: ``Sum`` is of.
MACRO = r"""
template <typename F> void tried(F f) {
   try { f(); } catch (const std::exception &e) { std::cout << e.what() << std::endl; }
}

void defaults() {
   {
      TFile f("defaults.root", "RECREATE");
      TTree t("t", "t");
      double b, w;
      int v1, v2, v3;
      std::vector<double> dv;
      t.Branch("b", &b);
      t.Branch("v1", &v1);
      t.Branch("v2", &v2);
      t.Branch("v3", &v3);
      t.Branch("w", &w);
      t.Branch("dv", &dv);
      for (int i = 0; i < 20; ++i) {
         b = i * 0.1; v1 = i % 4; v2 = i % 3; v3 = i % 2; w = 1. + i * 0.5;
         dv.clear();
         dv.push_back(i);
         dv.push_back(i + 0.5);
         t.Fill();
      }
      t.Write();
   }
   ROOT::RDataFrame df("t", "defaults.root", {"b"});
   auto cut = [](double b) { return b < 1.0; };
   std::cout << *df.Filter(cut, {}, "named").Count() << " " << *df.Filter(cut).Count() << " "
             << *df.Define("twice", [](double b) { return 2 * b; }, {}).Sum<double>("twice")
             << std::endl;
   double seen = 0;
   df.Foreach([&seen](double b) { seen += b; }, {});
   std::cout << seen << " " << *df.Min() << " " << *df.Max() << " " << *df.Sum() << std::endl;
   std::cout << *df.Sum<double>("b", 1.) << " " << *df.Sum<int>("v1", 1) << " "
             << *df.Sum<std::vector<double>>("dv", 1.) << " " << *df.Sum<double>("", 2.)
             << std::endl;
   tried([&] { df.Histo2D(TH2D("h", "h", 8, 0., 4., 8, 0., 4.)); });
   tried([] { ROOT::RDataFrame("t", "defaults.root").Min(); });

   ROOT::RDataFrame d2("t", "defaults.root", {"v1", "v2", "w"});
   TH2D m2{"h2", "h2", 8u, 0., 4., 8u, 0., 4.};
   auto show = [](ROOT::RDF::RResultPtr<TH2D> h) {
      std::cout << h->GetMean(1) << " " << h->GetMean(2) << " " << h->GetSumOfWeights()
                << std::endl; };
   show(d2.Histo2D(m2));
   show(d2.Histo2D(m2, "v2"));
   show(d2.Histo2D(m2, "v2", "v1"));
   show(d2.Histo2D<int, int>(m2));
   show(d2.Histo2D(m2, "v1", "", "w"));
   show(d2.Histo2D<int, int, double>(m2));
   TH1D m1{"h1", "h1", 8, 0., 4.};
   std::cout << d2.Histo1D(m1, "", "w")->GetSumOfWeights() << " "
             << d2.Histo1D<int, int>(m1)->GetSumOfWeights() << " "
             << d2.Profile1D<int, int, double>(TProfile("p", "p", 8, 0., 4.))->GetMean(2) << " "
             << d2.Graph("v2")->GetMean(1) << " " << d2.Graph("v2", "v1")->GetMean(1) << std::endl;

   ROOT::RDataFrame big(5);
   auto wide = big.Define("i", [](ULong64_t e) { return int(e) * 100000000; }, {"rdfentry_"});
   std::cout << *wide.Max("i") << " " << *wide.Max<int>("i") << " " << *wide.Sum("i") << " "
             << *wide.Sum<int>("i") << " " << *wide.Min("i") << std::endl;
}
"""

#: What ROOT 6.40.04 prints for it.
PRINTED = """\
10 10 38
19 0 1.9 19
20 31 391 21
2 column names are required but none were provided and the default list has size 1
1 column name is required but none were provided and the default list has size 0
1.5 0.95 20
1.5 0.95 20
0.95 1.5 20
1.5 0.95 20
1.6087 0.965217 115
1.6087 0.965217 115
19 19 0.965217 1.5 0.95
4e+08 400000000 1e+09 1000000000 0
"""


def test_a_macro_is_given_the_default_columns_where_root_gives_them(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run_source(MACRO, "defaults.C")
    assert capsys.readouterr().out == PRINTED


def _numbers(tmp_path) -> str:
    path = tmp_path / "numbers.root"
    with xrdroot.create(path) as out:
        out["t"] = {"i": np.arange(5, dtype=np.int32) * 3, "x": np.arange(5.0)}
    return str(path)


def test_a_min_a_max_and_a_sum_are_doubles_unless_the_booking_names_a_type(tmp_path):
    """ROOT's ``Max("i")`` is an ``RResultPtr<double>`` whatever ``i`` holds, ``Max<int>``
    an ``int``, and ``Sum<double>`` of an ``int`` column a ``double``; a ``Count`` and a
    ``Take`` are what they were."""
    frame = ROOT.RDataFrame("t", _numbers(tmp_path))
    untyped = [frame.Min("i").GetValue(), frame.Max("i").GetValue(), frame.Sum("i").GetValue()]
    assert untyped == [0.0, 12.0, 30.0] and all(type(each) is float for each in untyped)
    typed = [frame.Max["int"]("i").GetValue(), frame.Sum["Long64_t"]("i").GetValue()]
    assert typed == [12, 30] and all(type(each) is int for each in typed)
    real = frame.Sum["double"]("i").GetValue()
    assert (real, type(real)) == (30.0, float)
    assert type(frame.Sum["ROOT::RVec<float>"]("i").GetValue()) is float  # of its elements
    assert type(frame.Max("x").GetValue()) is float
    assert type(frame.Count().GetValue()) is int


def test_a_histogram_method_given_one_type_too_many_is_weighted_by_a_default_column(tmp_path):
    """``Histo1D<int, double>(model)``: the second type is the weight's, and with no column
    named both are default columns. A column named, or as many types as axes, is as it was."""
    frame = ROOT.RDataFrame("t", _numbers(tmp_path), ["i", "x"])
    model = ("h", "h", 5, 0.0, 15.0)
    weighted = frame.Histo1D["int", "double"](model).GetValue()
    assert [weighted.GetBinContent(at) for at in range(1, 6)] == [0.0, 1.0, 2.0, 3.0, 4.0]
    unbooked = frame.Histo1D["int", "double"]().GetValue()  # no model: its own bins
    assert (unbooked.GetEntries(), unbooked.GetSumOfWeights(), unbooked.GetMean()) == (5, 10, 9)
    plain = frame.Histo1D["int"](model).GetValue()
    assert [plain.GetBinContent(at) for at in range(1, 6)] == [1.0] * 5
    named = frame.Histo1D["double", "int"](model, "x", "i").GetValue()
    assert named.GetSumOfWeights() == 30.0  # 0, 1, 2 ... each weighted by three times itself


def test_default_columns_that_are_too_few_are_refused_in_roots_words(tmp_path):
    frame = ROOT.RDataFrame("t", _numbers(tmp_path), ["i"])
    with pytest.raises(RuntimeError) as two:
        frame.Graph()
    assert str(two.value) == (
        "2 column names are required but none were provided and the default list has size 1"
    )
    with pytest.raises(RuntimeError) as one:
        ROOT.RDataFrame("t", _numbers(tmp_path)).Sum()
    assert str(one.value) == (
        "1 column name is required but none were provided and the default list has size 0"
    )
