"""Corners of C++'s grammar tutorials use: aliases, qualified members, statements at the top."""

from __future__ import annotations

import pytest

from cintfake import fake
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source


def test_a_namespace_alias_names_the_namespace_it_stands_for(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    namespace ROOT { namespace Demo { struct Map { int n = 3; }; } }
    namespace Top = ROOT::Demo;
    void t() {
      namespace D = ROOT::Demo;
      D::Map *m = new D::Map; Top::Map k;
      printf("%d %d\\n", m->n, k.n);
    }
    """
    text = translate(source, "t.C")
    assert "m = heap_object(Map())" in text and "k = Map()" in text
    run_source(source, "t.C", root=fake())
    assert capsys.readouterr().out == "3 3\n"


def test_a_type_alias_names_the_class_whose_members_it_reaches() -> None:
    text = translate("""void t() { using generator = std::mt19937; typedef TH1F H; typedef TH1F *P;
      double d = generator::max(); H::Class(); P::Class(); }""", "t.C")  # fmt: skip
    assert "d = ROOT.std.mt19937.max()" in text
    assert "ROOT.TH1F.Class()" in text and "ROOT.P.Class()" in text


def test_an_alias_of_a_template_this_kit_cannot_name_keeps_its_name() -> None:
    """``Arch`` is ``ROOT::Math::SMatrix<double, 3, 3>``, an instance of a template this kit cannot
    name: the member is looked up on the name as written, so the dialect refuses
    ``ROOT.Math.SMatrix`` by name rather than a member being read off a class whose arguments the
    alias was the only record of."""
    text = translate(
        "using Arch = ROOT::Math::SMatrix<double, 3, 3>;"
        "void t() { double d = Arch::kRows; (void)d; }",
        "t.C",
    )
    assert "d = ROOT.Arch.kRows" in text


def test_a_class_and_the_function_of_its_name_are_both_there(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    struct Show { enum { kOne = 1 }; int n = Show::kOne; };
    void Show() { struct Show s; printf("%d\\n", s.n); }
    """
    text = translate(source, "Show.C")
    assert "class Show:" in text and "def Show_function():" in text
    run_source(source, "Show.C", root=fake())
    assert capsys.readouterr().out == "1\n"


def test_a_member_named_through_its_class_is_the_member() -> None:
    text = translate("void t() { h[0]->TF1::GetXaxis()->SetTitle(\"x\"); }", "t.C")
    assert "ROOT.h[0].GetXaxis().SetTitle('x')" in text


def test_an_unnamed_template_value_parameter_chooses_overloads_and_is_passed_nothing() -> None:
    source = """template <typename V, std::enable_if_t<IsContainer<V>::value, int> = 0>
    int count(const V &v) { return v.size(); }"""
    assert "def count(v):" in translate(source, "t.C")
    assert "def g():" in translate("template <int> void g() {}", "t.C")


def test_a_method_called_outside_any_function_runs_as_the_module_loads() -> None:
    source = "RooMsgService::instance().setGlobalKillBelow(RooFit::WARNING);\nKnown;\nvoid t() {}\n"
    text = translate(source, "t.C")
    assert "\nROOT.RooMsgService.instance().setGlobalKillBelow(ROOT.RooFit.WARNING)\n" in text


def test_a_chrono_duration_and_a_range_cast_take_template_arguments() -> None:
    source = """void t() {
      std::this_thread::sleep_for(std::chrono::duration<double, std::nano>(500));
      for (auto *v : dynamic_range_cast<FlexibleInterpVar *>(ws->allFunctions())) {}
    }"""
    text = translate(source, "t.C")
    assert "this_thread.sleep_for(chrono.duration['double', 'std::nano'](500))" in text
    assert "dynamic_range_cast['FlexibleInterpVar*']" in text


def test_a_label_no_goto_jumps_to_is_passed_over() -> None:
    text = translate("void t() { int n = 1;\n file: n = 2;\n { done: } }", "t.C")
    assert "    n = 2\n" in text and "file" not in text.split("def t", 1)[1]
