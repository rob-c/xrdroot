"""A loop filling a histogram from a random draw, written as the draws at once and one Fill.

Python turning a million times through ``h->Fill(r.Gaus())`` is what a
tutorial's minute goes on. A generator draws ``n`` at once in the stream's
own order, and ``Fill`` of arrays is ROOT's bookkeeping entry by entry, so
the loop is written as those two and comes out the same to the last bit.
Anything the arrays could not keep the same - a second draw, the counter in
the body, another call, a histogram the translator cannot be sure of - is
written as the loop it was.
"""

from __future__ import annotations

import numpy as np
import pytest
from pymaths.contraction import CONTRACTS

import xrdroot.pyroot as ROOT
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import drawing
from xrdroot.pycint.runtime.drawing import last_drawn
from xrdroot.pycxx.runtime import arith

OBJECTS = (
    'TH1F *h = new TH1F("h", "h", 10, 0, 10); TProfile *p = new TProfile("p", "p", 10, 0, 10);'
    ' TH1F *g = new TH1F("g", "g", 10, 0, 10); TRandom3 r(1); Float_t px, py; double qx, qy;'
    " int k = 0;\n"
)


def body(statements: str) -> str:
    source = f"void t() {{\n{OBJECTS}for (int j = 0; j < 1000; j++) {{ {statements} }}\n}}\n"
    text = translate(source, "t.C")
    compile(text, "t.C", "exec")
    return text


@pytest.mark.parametrize(
    ("statements", "fragment"),
    [
        ("float x = r.Gaus(1, 2); h->Fill(x, 3);", "x = f32(r.Gaus(1, 2, n=count_1))"),
        ("h->Fill(gRandom->Rndm());", "h.Fill(ROOT.gRandom.Rndm(n=count_1))"),
        ("double x = r.Exp(2.5); double y = -x * 2 + 1; h->Fill(y, x / 2);", "h.Fill(y, x / 2)"),
        ("h->Fill(r.Integer(10));", "h.Fill(r.Integer(10, n=count_1))"),
        ("h->Fill(r.Integer(10) * 2.0, m);", "h.Fill(r.Integer(10, n=count_1) * 2.0, ROOT.m)"),
        ("double x = r.Gaus(); h->Fill(x / 2);", "h.Fill(x / 2)"),
        ("float x = r.Gaus(); float y = x * x; h->Fill(y);", "y = f32(x * x)"),
        ("h->Fill(r.Gaus() + n);", "h.Fill(r.Gaus(n=count_1) + ROOT.n)"),
        ("double a = 2.0; h->Fill(r.Gaus() + a);", "h.Fill(r.Gaus(n=count_1) + a)"),
        ("double x = r.Gaus(); h->Fill(-x / 2, (x + 1) / 2);", "h.Fill(-x / 2, (x + 1) / 2)"),
        ("double x = r.Gaus(); h->Fill(x); g->Fill(x * x);", "g.Fill(x * x)"),
        ("r.Rannor(px, py); h->Fill(px - 2); g->Fill(py + 2);", "h.Fill(f32(px_2 - 2))"),
        ("r.Rannor(px, py); double z = px * py; g->Fill(z);", "z = f32(px_2 * py_3)"),
        ("gRandom->Rannor(qx, qy); h->Fill(qx, qy);",
         "qx_2, qy_3 = ROOT.gRandom.Rannor(n=count_1)"),
    ],
)
def test_a_fill_loop_of_one_draw_is_written_as_arrays(statements: str, fragment: str) -> None:
    text = body(statements)
    assert "count_1 = len(range(0, 1000))" in text
    assert fragment in text
    assert "for j" not in text


@pytest.mark.parametrize(
    "statements",
    [
        "double x = r.Gaus(); double y = r.Gaus(); h->Fill(x, y);",
        "h->Fill(r.Gaus(j));",
        "double x = r.Gaus(); h->Fill(TMath::Abs(x));",
        "h->Fill(3);",
        "double x = r.Gaus(); h->Fill(2);",
        "int k = r.Integer(10); h->Fill(k);",
        "double x = r.Gaus(); if (x > 0) h->Fill(x);",
        "double x = r.Gaus(); p->Fill(x, x);",
        "double x = r.Gaus(); k->Fill(x);",
        "double x = r.Gaus(); h->Fill((int)x);",
        "double x = r.Gaus(); h->Fill(x); h->Fill(x);",
        "double x = r.Gaus(r.Rndm()); h->Fill(x);",
        'double x = r.Gaus(); h->Fill("a", x);',
        "h->Fill(r.Integer(10) * 2);",
        "h->Fill(r.Gaus() / 2);",
        "h->Fill(r.Gaus() / n);",
        "double x; x = r.Gaus(); h->Fill(x);",
        "h->Fill(rng->Gaus());",
        "h->Fill(rr[0].Gaus());",
        "double x = r.Gaus(); h->Fill(x); h->Fill(x * x);",
        "r.Rannor(px, py); h->Fill(px); h->Fill(py);",
        "r.Rannor(px, px); h->Fill(px);",
        "r.Rannor(px, py); double z = r.Gaus(); h->Fill(px + z);",
        "r.Rannor(px, py); h->Fill(j);",
        "r.Rannor(px, py); h->Fill(3);",
        "r.Rannor(px, k); h->Fill(px);",
        "r.Rannor(px, py); k++;",
        "k = r.Integer(10);",
        "qx = r.Gaus(qx);",
        "qx = r.Gaus(j, 1);",
        "qx = r.Gaus(r.Rndm());",
        "qx += r.Gaus();",
        "qx = k;",
        "qx = sqrt(2.0);",
        "qx = h->GetRandom();",
        "unknown = r.Gaus();",
        "h->Fill(1), qx = r.Gaus();",
    ],
)
def test_a_loop_the_arrays_would_not_keep_the_same_stays_a_loop(statements: str) -> None:
    """Two draws, the counter, another call, no draw or one unused, an integral temporary,
    a test, a profile, an unknown receiver, a cast, two fills, a draw inside a draw,
    a label, integer arithmetic on a draw, a division the emitter could not see is
    floating, a temporary declared without its value, a generator of no known type or not
    named plainly, one
    histogram filled twice, ``Rannor`` into one variable twice, with a second draw, with
    the counter or nothing of the pair filled, into an integer, or beside another
    statement; and of the loops that keep a draw, one into an integer, of what the last
    turn drew, of the counter, of another draw, added up, or of no generator's draw."""
    text = body(statements)
    assert "for j in range(0, 1000):" in text
    assert "n=" not in text


MACRO = """
void t() {
   TH2I h("h", "h", 50, 0, 100, 4, 0, 4);
   TRandom3 r(4357);
   for (int b = 0; b < 3; b++)
      for (int j = 0; j < %d; j++) { float x = r.Gaus(40 + b * 8, 10 + b); h.Fill(x, b, %s); }
   printf("%%.17g %%.17g %%.17g %%.17g %%d\\n", h.GetEntries(), h.GetMean(), h.GetRMS(),
          h.GetSumOfWeights(), h.GetBinContent(20, 2));
}
"""


@pytest.mark.parametrize("turns", [0, 5, 2000])
def test_the_arrays_fill_what_the_loop_would_to_the_last_bit(
    capsys: pytest.CaptureFixture[str], turns: int
) -> None:
    """The same macro with the histogram's own entries in the weight (``1.5 + 0 * n`` is 1.5)
    stays a loop: the bins, the entries and the moments are its, printed to the digit."""
    run_source(MACRO % (turns, "1.5"), "t.C", root=ROOT)
    run_source(MACRO % (turns, "1.5 + 0 * h.GetEntries()"), "t.C", root=ROOT)
    arrays, loop = capsys.readouterr().out.splitlines()
    assert arrays == loop
    assert arrays.startswith(f"{3 * turns} ")


PAIRED = """
void t() {
   TH1F h("h", "h", 40, -5, 5);
   TH1D g("g", "g", 40, -5, 5);
   TRandom3 r(4357);
   Float_t px, py;
   for (int j = 0; j < %d; j++) { r.Rannor(px, py); h.Fill(px - 2); g.Fill(py + 2, %s); }
   printf("%%.17g %%.17g %%.17g %%.17g %%.17g %%.17g\\n", h.GetMean(), h.GetRMS(), g.GetMean(),
          g.GetRMS(), px, py);
}
"""


@pytest.mark.parametrize("turns", [0, 3, 500])
def test_the_pair_drawn_at_once_fills_what_the_loop_would_and_is_left_as_it_was(
    capsys: pytest.CaptureFixture[str], turns: int
) -> None:
    """Both histograms' moments to the digit, and ``px``, ``py`` the last pair - or, for no
    turns, what they were."""
    run_source(PAIRED % (turns, "1.0"), "t.C", root=ROOT)
    run_source(PAIRED % (turns, "1.0 + 0 * j"), "t.C", root=ROOT)
    arrays, loop = capsys.readouterr().out.splitlines()
    assert arrays == loop
    if not turns:
        assert arrays.endswith(" 0 0")


def test_rannor_draws_n_pairs_at_once_in_the_streams_order() -> None:
    one, many = ROOT.TRandom3(7), ROOT.TRandom3(7)
    pairs = [one.Rannor() for _ in range(4)]
    first, second = many.Rannor(n=4)
    assert (first.tolist(), second.tolist()) == ([a for a, _ in pairs], [b for _, b in pairs])


def test_a_single_precision_store_rounds_an_array_elementwise() -> None:
    assert arith.f32(0.1) == float(np.float32(0.1))
    stored = arith.f32(np.array([0.1, 1e-45, 3.0]))
    assert stored.dtype == np.float64
    assert stored.tolist() == [float(np.float32(0.1)), float(np.float32(1e-45)), 3.0]


def test_rndm_draws_n_at_once_in_the_streams_order() -> None:
    one, many = ROOT.TRandom3(7), ROOT.TRandom3(7)
    assert [one.Rndm() for _ in range(5)] == many.Rndm(n=5).tolist()
    assert isinstance(one.Rndm(1), float)


def test_a_fill_loop_over_a_tseq_into_an_ntuple_is_written_as_arrays(tmp_path) -> None:
    """mt_fillNtuples: ``for (auto i : ROOT::TSeqI(n)) ntuple.Fill(rndm.Gaus());`` is the
    stream's next ``n`` Gaussians, one column of the ntuple - the entries the loop would make."""
    source = (
        "void fill(TNtuple &nt, TRandom3 &r, UInt_t n) {\n"
        "  for (auto i : ROOT::TSeqI(n)) nt.Fill(r.Gaus());\n"
        "  for (auto i : ROOT::TSeqI(2, 4)) nt.Fill(r.Gaus());\n"
        "  for (auto i : ROOT::TSeqI(n)) nt.Fill(i);\n"
        "  for (auto [a, b] : pairs) nt.Fill(r.Gaus());\n"
        "}\n"
    )
    text = translate(source, "t.C")
    assert "count_1 = len(range(n))" in text and "nt.Fill(r.Gaus(n=count_1))" in text
    assert "count_2 = len(range(2, 4))" in text
    assert "for i in ROOT.TSeqI(n):" in text or "for i in iterate(ROOT.TSeqI(n)):" in text
    nt = ROOT.TNtuple("nt", "nt", "r")
    run_source(source.replace("pairs", "ROOT::TSeqI(0)").replace("[a, b]", "a") +
               "void t() {}\n", "t.C", ())
    loop = ROOT.TNtuple("loop", "loop", "r")
    r, s = ROOT.TRandom3(1), ROOT.TRandom3(1)
    for _ in range(5):
        loop.Fill(r.Gaus())
    nt.Fill(s.Gaus(n=5))
    assert nt.Draw("r", "", "goff") == loop.Draw("r", "", "goff") == 5
    assert list(nt.GetV1()) == list(loop.GetV1())


def test_an_ntuple_takes_a_column_for_each_variable_at_once() -> None:
    nt = ROOT.TNtuple("cols", "cols", "x:y")
    assert nt.Fill(np.array([1.0, 2.0]), np.array([3.0, 4.0])) == 16
    nt.Fill(5.0, 6.0)
    assert nt.Draw("x:y", "", "goff") == 3
    assert (list(nt.GetV1()), list(nt.GetV2())) == ([1.0, 2.0, 5.0], [3.0, 4.0, 6.0])
    with pytest.raises(ValueError, match="different lengths"):
        nt.Fill(np.array([1.0]), np.array([1.0, 2.0]))


def test_an_empty_copy_of_an_ntuple_takes_entries_and_columns_in_turn() -> None:
    nt = ROOT.TNtuple("first", "first", "x:y")
    nt.Fill(1.0, 2.0)
    copy = nt.CloneTree(0)
    copy.Fill(3.0, 4.0)
    copy.Fill(np.array([5.0, 7.0]), np.array([6.0, 8.0]))
    copy.Fill(9.0, 10.0)
    assert copy.Draw("x:y", "", "goff") == 4
    assert (list(copy.GetV1()), list(copy.GetV2())) == ([3.0, 5.0, 7.0, 9.0], [4.0, 6.0, 8.0, 10.0])


def test_a_cloned_ntuple_accepts_rows_before_and_after_a_column_fill() -> None:
    source = ROOT.TNtupleD("cloned_columns", "cloned_columns", "x:y")
    clone = source.CloneTree(0)
    assert clone.Fill(1.0, 2.0) == 16
    assert clone.Fill(np.array([3.0, 5.0]), np.array([4.0, 6.0])) == 32
    assert clone.Fill(7.0, 8.0) == 16
    assert clone.Draw("x:y", "", "goff") == 4
    assert list(clone.GetV1()) == [1, 3, 5, 7]
    assert list(clone.GetV2()) == [2, 4, 6, 8]


#: Each loop draws as many numbers as ROOT's and leaves the last of them: what ROOT 6.40.04
#: prints for it on arm64 is :data:`LAST_DRAWN`.
LAST = """
void t() {
   TRandom *a = new TRandom3(7), *b = new TRandom2(9), *c = new TRandomMixMax(3);
   double x = -1, y = -1; float z; int i, n = 3000000;
   for (i = 0; i < n; i++) { x = a->Gaus(0, 1); }
   printf("%d %.17g %.17g\\n", i, x, a->Rndm());
   for (i = 0; i < n; i++) x = b->Poisson(10);
   printf("%.17g %.17g\\n", x, b->Rndm());
   for (i = 0; i < 1000; i++) z = c->Rndm(i);
   printf("%.17g %.17g\\n", z, c->Rndm());
   for (i = 0; i < n; i += 2) { a->Rannor(x, y); }
   printf("%d %.17g %.17g %.17g\\n", i, x, y, a->Rndm());
   for (i = 0; i < 0; i++) x = a->Exp(1);
   for (i = 0; i < 100; i++) x = a->Gaus(x, 1);
   printf("%.17g\\n", x);
   TF1 *f = new TF1("f", "gaus", -4, 4); f->SetParameters(1, 0, 1); gRandom = b;
   for (i = 0; i < n; i++) x = f->GetRandom();
   printf("%.17g %.17g\\n", x, b->Rndm());
}
"""
LAST_DRAWN = """\
3000000 -0.1145058092661202 0.87288390402682126
20 0.76469883299432695
0.053602039813995361 0.65117752333056411
3000000 1.0412441581615803 3.0123627329403022 0.54145583254285157
-8.7454279500290344
0.620807569219887 0.17109709186479449
"""


def test_a_loop_that_keeps_the_last_of_its_draws_draws_them_at_once(
    capsys: pytest.CaptureFixture[str],
) -> None:
    made = translate(LAST, "t.C")
    assert made.count("last_drawn(") == 5 and "Rannor(n=count" in made
    held = ROOT.gRandom
    try:
        run_source(LAST, "t.C", root=ROOT)
    finally:
        ROOT.gRandom = held
    ours, roots = (text.split() for text in (capsys.readouterr().out, LAST_DRAWN))
    if CONTRACTS:
        assert ours == roots
    # elsewhere a product is rounded before its sum is, an ulp or a few in each number drawn,
    # which the hundred draws of the fifth line, each about the last, add up
    assert [float(one) for one in ours] == pytest.approx([float(one) for one in roots], rel=1e-12)


def test_what_draws_one_number_at_a_time_is_asked_for_each(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``TUnuran`` has no draw of many, and neither has a generator of a macro's own."""
    taken = iter(range(10))
    assert last_drawn(lambda: next(taken), 4) == 3
    monkeypatch.setattr(drawing, "BATCH", 3)
    one, many = ROOT.TRandom3(5), ROOT.TRandom3(5)
    assert last_drawn(many.Uniform, 8, 2.0) == [one.Uniform(2.0) for _ in range(8)][-1]
    assert one.Rndm() == many.Rndm()


def test_a_loop_of_a_unuran_samples_is_the_last_of_them() -> None:
    loop = "for (int i = 0; i < 9; i++)"
    made = translate(f"void t() {{ TUnuran u; double x; {loop} x = u.Sample(); }}")
    assert "x = last_drawn(u.Sample, count_1)" in made
    single = translate(f"void t() {{ float x; {loop} x = gRandom->Exp(2); }}")
    assert "x = f32(last_drawn(ROOT.gRandom.Exp, count_1, 2))" in single
