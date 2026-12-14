"""A loop whose fills wait until it is done, and go into the histogram as arrays.

ROOT's unfolding tests draw each entry by functions of their own - fifty million entries, in
``testUnfold4.C`` - and no one draw of arrays is that loop. Its fills can still be kept and
added at the end, when nothing in a turn looks at the histogram. These tests hold the two
halves of that: which loops are taken for such, and that what comes out is what the loop
would have made, to the last bit.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime.gathered import STEP, gathered

FUNCTIONS = """
TRandom3 *rnd = 0;
double scale = 2.0;
double *elsewhere = 0;
TH1D *global = 0;
double declared(double x);
double smeared(const double *shape) {
   double f = rnd->Rndm();
   if (f < shape[0]) return rnd->Gaus(shape[1], scale);
   return shape[1] + (double)f;
}
int steps(int n) { return n > 0 ? steps(n - 1) : 0; }
double twice(TRandom *r, double x) {
   return 2 * TMath::Abs(x) + std::sqrt(x * x) + fabs(r->Rndm());
}
double looking(double x) { return x + global->GetEntries(); }
double pointed(double x) { return x + elsewhere[0]; }
double of(TH1 *h) { return 1; }
template <class T> T same(T x) { return x; }
"""
OBJECTS = """
   TH1D *h = new TH1D("h", "h", 10, 0, 10); TH1D *g = new TH1D("g", "g", 10, 0, 10);
   TProfile *p = new TProfile("p", "p", 10, 0, 10); TH1D *many[2] = {h, g};
   double shape[2] = {0.5, 3}; double *cells = h->GetArray(); TRandom3 r(1); double kept = 0;
"""


def body(statements: str) -> str:
    """What a loop of ``statements`` is translated to."""
    loop = f"for (int j = 0; j < 9; j++) {{ {statements} }}"
    text = translate(f"{FUNCTIONS}void t() {{\n{OBJECTS}{loop}\n}}\n", "t.C")
    compile(text, "t.C", "exec")
    return text[text.index("def t(") :]


@pytest.mark.parametrize(
    "statements",
    [
        "h->Fill(j);",
        "double x = smeared(shape); h->Fill(x);",
        "h->Fill(smeared(shape), 1.0 / (j + 1));",
        "h->Fill(twice(&r, j));",
        "h->Fill(twice(gRandom, j));",
        "h->Fill((&r)->Rndm());",
        "h->Fill(steps(j));",
        "auto x = r.Gaus(); if (x < 0) continue; h->Fill(x);",
        "if (j > 5) { h->Fill(j); break; } else h->Fill(std::max(j, 3));",
        "double a, b; gRandom->Rannor(a, b); while (a < 0) a += 1; h->Fill(a * b);",
        "kept += r.Rndm(); h->Fill(kept);",
        "h->Fill((int)r.Uniform(0, 5)); for (int i = 0; i < 3; i++) kept++;",
    ],
)
def test_fills_nothing_looks_at_are_kept_until_the_loop_is_done(statements: str) -> None:
    text = body(statements)
    assert "with gathered(h) as h_fills:\n        for j in range(0, 9):" in text
    assert "h_fills.Fill(" in text
    assert " h.Fill(" not in text


@pytest.mark.parametrize(
    "statements",
    [
        "h->Fill(h->GetEntries());",
        "h->Fill(j); if (h->GetEntries() > 5) break;",
        "h->Fill(j); h->Draw();",
        "h->Fill(j); g->Fill(j);",
        "h->Fill(j); h->Fill(j, 2);",
        "h->Fill(j); cout << j;",
        "h->Fill(j); printf(\"%d\", j);",
        "h->Fill(looking(j));",
        "h->Fill(pointed(j));",
        "h->Fill(of(h));",
        "h->Fill(twice(many[0], j));",
        "{ double cells = 1; } h->Fill(cells[j]);",
        "h->Fill(std::unknown(j));",
        "h->Fill(declared(j));",
        "h->Fill(same(j));",
        "h->Fill(same<double>(j));",
        "h->Fill(cells[j]);",
        "TH1 *one = h; h->Fill(j);",
        "auto one = h; h->Fill(j);",
        "h->Fill(*(double *)one);",
        "h->Fill((Long64_t)h);",
        "p->Fill(j, j);",
        "many[0]->Fill(j);",
        "h->Fill();",
        "unknown->Fill(j);",
        "h->Fill(j); rng->Gaus();",
        "h->Fill(j); r.SetSeed(j);",
        "h->Fill(j); [&]() { h->Draw(); }();",
        "for (int i = 0; i < 3; i++) h->Fill(i);",
        "kept += j;",
    ],
)
def test_a_loop_that_may_look_at_the_histogram_is_written_as_it_is(statements: str) -> None:
    """One that asks it something, draws it, fills another or in another way, prints, or calls
    what does one of those, is not known to do none of them, or may read the bins through a
    pointer; and one that fills no histogram known to be one by itself."""
    text = body(statements)
    outer = text[: text.index("for j in range(0, 9):")].rstrip().splitlines()[-1]
    assert "gathered" not in outer


MACRO = """
TRandom3 *rnd = 0;
double smeared(double at) { return rnd->Rndm() < 0.3 ? rnd->Uniform(-5, 105) : rnd->Gaus(at, 9); }
void t() {
   %(made)s
   rnd = new TRandom3(4357);
   for (int j = 0; j < %(turns)d; j++) { %(looked)s double x = smeared(40); h->Fill(%(given)s); }
   double s[11] = {0};
   h->GetStats(s);
   for (int i = 0; i < 11; i++) printf("%%.17g ", s[i]);
   for (int i = 0; i < h->GetNcells(); i++)
      printf("%%.17g %%.17g ", h->GetBinContent(i), h->GetBinError(i));
   printf("%%.17g\\n", h->GetEntries());
}
"""


@pytest.mark.parametrize(
    ("made", "given"),
    [
        ('TH1D *h = new TH1D("h", "", 20, 0, 100);', "x"),
        ('TH1F *h = new TH1F("h", "", 20, 0, 100);', "x, 0.1 * (j % 7)"),
        ('TH2D *h = new TH2D("h", "", 3, 0, 3, 10, 0, 100); h->Sumw2();', "j % 3, x"),
        ('TH2I *h = new TH2I("h", "", 3, 0, 3, 10, 0, 100);', "j % 3, x, 1.5"),
        ('TH1 *h = new TProfile("h", "", 20, 0, 100);', "x, 2"),
        ('TH1D *h = new TH1D("h", "", 4, 0, 4);', 'j % 2 ? "odd" : "even", x'),
    ],
)
@pytest.mark.parametrize("turns", [0, 1, 700])
def test_the_kept_fills_make_what_each_alone_would_to_the_last_bit(
    capsys: pytest.CaptureFixture[str], made: str, given: str, turns: int
) -> None:
    """The same macro looking at the histogram on every turn is the loop: the bins, their
    errors and the moments are its, printed to the digit - a profile's and labels' too, which
    are filled one by one."""
    for looked in ("", "if (h->GetEntries() < 0) break;"):
        source = MACRO % {"made": made, "given": given, "turns": turns, "looked": looked}
        assert ("gathered(h)" in translate(source, "t.C")) is (not looked)
        run_source(source, "t.C", root=ROOT)
    kept, loop = capsys.readouterr().out.splitlines()
    assert kept == loop
    assert kept.endswith(f" {turns}")


def test_no_more_than_a_step_of_fills_is_kept_at_once() -> None:
    histogram = ROOT.TH1D("stepped", "", 4, 0, 4)
    with gathered(histogram) as fills:
        for _ in range(STEP - 1):
            fills.Fill(1.5)
        assert histogram.GetEntries() == 0
        fills.Fill(1.5)
        assert histogram.GetEntries() == STEP
        fills.Fill(2.5)
    assert histogram.GetEntries() == STEP + 1
    assert histogram.GetBinContent(3) == 1


def test_the_fills_made_before_a_loop_fails_are_in_the_histogram() -> None:
    histogram = ROOT.TH1D("failed", "", 4, 0, 4)
    with pytest.raises(ZeroDivisionError), gathered(histogram) as fills:
        fills.Fill(1.5)
        raise ZeroDivisionError
    assert histogram.GetEntries() == 1


def test_a_histogram_that_is_not_there_is_met_where_the_loop_fills_it() -> None:
    """A null pointer is no mistake until something is filled through it."""
    with gathered(None) as fills:
        assert fills is None
