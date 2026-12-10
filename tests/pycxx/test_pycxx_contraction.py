"""A product added in the same expression is one fused multiply-add, as clang contracts it.

Clang's default ``-ffp-contract=on`` fuses ``a * b + c`` written in one expression, and
on arm64 it always does: ROOT 6.40.04's cling there prints the fused results below for
:data:`PROGRAM`, and the separately rounded ones where nothing is fused - a product kept
in a variable first, two constants, a ``float`` product added in ``double``.
"""

from __future__ import annotations

import pytest

from xrdroot.cppstd import contraction
from xrdroot.pycxx import run_source, translate

PROGRAM = r"""
#include <cstdio>
double g(double x) { return x; }
void fmat() {
   double a = g(0.1), b = g(0.3), c = g(-0.03);
   double s1 = a*b + c;
   double p = a*b; double s2 = p + c;
   double s3 = c + a*b;
   double s4 = a*b - 0.03;
   double s5 = 0.1*0.3 + c;
   double s6 = c; s6 += a*b;
   float fa = 0.1f, fb = 0.3f, fc = -0.03f;
   float f1 = fa*fb + fc;
   double d1 = fa*fb + c;
   printf("%a %a %a %a %a %a %a %a\n", s1, s2, s3, s4, s5, s6, (double)f1, d1);
}
"""

#: What ROOT's cling prints on arm64, where the five contracted sums are fused.
FUSED = (
    "0x1.eb851eb851eb8p-60 0x0.0p+0 0x1.eb851eb851eb8p-60 0x1.eb851eb851eb8p-60 0x0.0p+0 "
    "0x1.eb851eb851eb8p-60 0x1.3d70a40000000p-29 0x1.47ae148000000p-30\n"
)
#: The same program where nothing is fused: each product rounded before its sum.
SEPARATE = (
    "0x0.0p+0 0x0.0p+0 0x0.0p+0 0x0.0p+0 0x0.0p+0 0x0.0p+0 0x1.0000000000000p-29 "
    "0x1.47ae148000000p-30\n"
)


@pytest.mark.parametrize(("fuses", "printed"), [(True, FUSED), (False, SEPARATE)])
def test_a_multiply_add_is_fused_where_the_machine_fuses_and_not_where_it_does_not(
    monkeypatch, capsys, fuses: bool, printed: str
) -> None:
    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    run_source(PROGRAM, "fmat.C")
    assert capsys.readouterr().out == printed


def _python(body: str, declarations: str = "double a, b, c, x;") -> str:
    source = f"{declarations}\nvoid f() {{ {body} }}\n"
    return translate(source, "f.C")


def test_each_shape_clang_contracts_is_one_call_with_its_signs() -> None:
    assert "x = fmuladd(a, b, c)" in _python("x = a*b + c;")
    assert "x = fmuladd(-a, b, c)" in _python("x = c - a*b;")
    assert "x = fmuladd(a, b, -c)" in _python("x = a*b - c;")
    assert "x = fmuladd(-a, b, c)" in _python("x = -(a*b) + c;")
    assert "x = fmuladd(a, b, -(c + x))" in _python("x = a*b - (c + x);")
    assert "x = fmuladd(-(a + x), b, c)" in _python("x = c - (a + x)*b;")


def test_the_left_product_is_the_one_fused_when_both_sides_are_products() -> None:
    assert "x = fmuladd(a, b, c * x)" in _python("x = a*b + c*x;")
    assert "x = fmuladd(a, b, -(c * x))" in _python("x = a*b - c*x;")


def test_a_compound_assignment_of_a_product_is_fused_into_the_variable() -> None:
    assert "x = fmuladd(a, b, x)" in _python("x += a*b;")
    assert "x = fmuladd(-a, b, x)" in _python("x -= a*b;")
    assert "x += a" in _python("x += a;")
    assert "x *= a * b" in _python("x *= a*b;")


def test_what_clang_does_not_fuse_is_written_as_it_was() -> None:
    assert "x = 0.1 * 0.3 + c" in _python("x = 0.1*0.3 + c;")
    assert "x = -2.0 * 3.0 + c" in _python("x = -2.0*3.0 + c;")
    assert "x = float(i * j + k)" in _python("x = i*j + k;", "double x; int i, j, k;")
    assert "x = f32(f * g) + a" in _python("x = f*g + a;", "double x, a; float f, g;")
    assert "x = fdiv(a, b) + c" in _python("x = a/b + c;")
    assert "x = (a + b) * c" in _python("x = (a + b)*c;")


def test_a_float_multiply_add_is_fused_in_float() -> None:
    assert "x = fmuladdf(f, g, h)" in _python("x = f*g + h;", "float f, g, h, x;")
    assert "x = fmuladd(f, a, c)" in _python("x = f*a + c;", "double a, c, x; float f;")


def test_a_class_with_its_own_operators_is_multiplied_and_added_by_them() -> None:
    source = (
        "struct V { double v; };\n"
        "V operator*(V p, V q) { return V{p.v * q.v}; }\n"
        "V operator+(V p, V q) { return V{p.v + q.v}; }\n"
        "void f() { V a{2}, b{3}, c{1}; V x = a*b + c; }\n"
    )
    assert "fmuladd" not in translate(source, "f.C")


#: ROOT's test of ``RHistEngine::Convert``, in small: a weight worked out where the index is an
#: integer the translation knows, and again where it is whatever a template's parameter gives.
UNTYPED = r"""
#include <cstdio>
struct Index { unsigned long v; unsigned long get() const { return v; } };
template <class T> double weight(T index) { return 0.1 + index.get() * 0.03; }
void agreeing() {
   int agree = 0;
   for (unsigned long i = 0; i < 20; i++) {
      double filled = 0.1 + i * 0.03;
      if (filled == weight(Index{i})) agree++;
   }
   printf("%d\n", agree);
}
"""


@pytest.mark.parametrize("fuses", [True, False])
def test_a_multiply_add_the_translation_cannot_type_is_fused_as_one_it_can(
    monkeypatch, capsys, fuses: bool
) -> None:
    """Clang knows every operand's type and fuses both sums; fused in one place only, eleven
    hundredths of thirty differ in the last bit and ROOT's own test of its histograms fails."""
    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    run_source(UNTYPED, "agreeing.C")
    assert capsys.readouterr().out == "20\n"


def test_an_untyped_multiply_add_is_one_call_told_the_shape_it_was_written_in() -> None:
    source = "template <class T> double f(T x, double c) {{ return {}; }}\n"
    assert "fmuladd_any(x.get(), 0.03, c)" in translate(source.format("x.get() * 0.03 + c"), "f.C")
    told = translate(source.format("c - x.get() * 0.03"), "f.C")
    assert 'fmuladd_any(x.get(), 0.03, c, "c-a*b")' in told
