"""A loop that draws until it likes what it drew is written as a search for that draw.

``do { x = r->Exp(t) + r->Gaus(0, s); } while (x <= 0 || x >= 1);`` turns a hundred times an
event in ROOT's unfolding tutorials. Written as a search it gives the same number and leaves
the generator where the loop would; any loop that is more than that is written as it was.
"""

from __future__ import annotations

import pytest

from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime.drawing import redrawn

DECLARED = (
    "TRandom3 r(1), q(2); double x = 0, y = 0.5; double v[2]; float f; int n = 0;"
    " TString s; double z = 0; double *p = &z;\n"
)


def body(loop: str) -> str:
    text = translate(f"void t() {{\n{DECLARED}{loop}\n}}\n", "t.C")
    compile(text, "t.C", "exec")
    return text


@pytest.mark.parametrize(
    ("loop", "written"),
    [
        ("do x = r.Gaus(); while (x < 0);",
         "x = redrawn(r, (('Gaus', ()), ), lambda drawn0: drawn0, lambda x_1: (x_1 < 0))"),
        ("do { x = r.Exp(y) - 2 * r.Rndm(); } while (x <= 0. || x >= y);",
         "lambda x_1: ((x_1 <= 0.0) | (x_1 >= y))"),
        ("do { double w = y * 2; x = -r.Uniform(w, 3); } while (x > -1 && -2 < x);",
         "x = redrawn(r, (('Uniform', (w, 3, )), ), lambda drawn0: -drawn0, "
         "lambda x_1: ((x_1 > -1) & (-2 < x_1)))"),
    ],
)  # fmt: skip
def test_a_rejection_loop_is_written_as_a_search(loop: str, written: str) -> None:
    text = body(loop)
    assert written in text
    assert "while True" not in text


@pytest.mark.parametrize(
    "loop",
    [
        "do { } while (n++ < 3);",
        "do n++; while (n < 3);",
        "do { x += r.Rndm(); } while (x < 3);",
        "do { v[0] = r.Rndm(); } while (v[0] < 0.5);",
        "do { f = r.Rndm(); } while (f < 0.5);",
        "do { *p = r.Rndm(); } while (z < 0.5);",
        "do { m = r.Rndm(); } while (m < 0.5);",
        "do { s = r.Rndm(); } while (s < 0.5);",
        "do { n++; x = r.Rndm(); } while (x < 0.5);",
        "do { double w = r.Rndm(); x = w + r.Rndm(); } while (x < 0.5);",
        "do { double w = x; x = w + r.Rndm(); } while (x < 0.5);",
        "do { x = x / 2 + r.Rndm(); } while (x < 0.5);",
        "do { x = y * 2; } while (x < 0.5);",
        "do { x = r.Rndm() + q.Rndm(); } while (x < 0.5);",
        "do { x = r.Landau(); } while (x < 0.5);",
        "do { x = sqrt(r.Rndm()); } while (x < 0.5);",
        "do { x = r.Rndm(); } while (y < 0.5);",
        "do { x = r.Rndm(); } while (x);",
        "do { x = r.Rndm(); } while (x < 0.5 || n);",
        "do { x = r.Rndm(); } while (x + 1);",
        "do { x = r.Rndm(); } while (x < r.Rndm());",
        "do { x = r.Rndm(); } while (sqrt(x) < 0.5);",
    ],
)
def test_a_loop_that_is_more_than_a_rejection_stays_a_loop(loop: str) -> None:
    assert "redrawn(" not in body(loop)


def test_the_search_gives_what_the_loop_gives_and_leaves_the_stream_there() -> None:
    source = """
    int t() {
       TRandom3 r(7), q(7); double x, y; int same = 0;
       for (int i = 0; i < 300; i++) {
          double tau = 0.01 + 0.0001 * i;
          do { double s = tau / 4; x = r.Exp(tau) + r.Gaus(0, s); } while (x <= 0.1 || x >= 1);
          while (true) { double s = tau / 4; y = q.Exp(tau); y += q.Gaus(0, s);
                         if (!(y <= 0.1 || y >= 1)) break; }
          same += x == y && r.Rndm() == q.Rndm();
       }
       return same;
    }
    """
    assert run_source(source, "t.C") == 300


def test_a_member_is_filled_by_the_search() -> None:
    source = """
    struct Toy { double x = 0; static double kept;
       void go(TRandom *r) { do { x = r->Gaus(); } while (x < 2);
                             do { kept = r->Gaus(); } while (kept > -2); } };
    double Toy::kept = 0;
    int t() { Toy toy; toy.go(gRandom); return toy.x >= 2 && Toy::kept <= -2; }
    """
    assert run_source(source, "t.C") == 1


def test_a_generator_that_is_not_one_of_ours_is_asked_for_each_draw() -> None:
    class Counted:
        turn = 0.0

        def Rndm(self) -> float:
            self.turn += 0.25
            return self.turn

    generator = Counted()
    assert redrawn(generator, (("Rndm", ()),), lambda a: a * 2, lambda x: x < 1.0) == 1.0
    assert generator.turn == 0.5
