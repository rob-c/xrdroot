"""``TMath``'s probabilities, quantiles and integrals named in a formula.

The numbers are what ROOT 6.40.04 prints, ``%.15g``, of ``TF1("f", expression, 0, 5).Eval(1.3)``.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT

#: Each expression, and ROOT's value of it at 1.3.
ROOTS = {
    "TMath::PoissonI(2,x)": 0.230289365113741,
    "TMath::Poisson(x,3)": 0.177996128363922,
    "TMath::Gamma(2,x)": 0.373176876021771,
    "TMath::Prob(x,3)": 0.729133076271248,
    "TMath::ChisquareQuantile(0.3,x)": 0.291045521502155,
    "TMath::NormQuantile(0.3)": -0.524400512708041,
    "TMath::BetaIncomplete(0.3,x,2)": 0.399292358009299,
    "TMath::Beta(x,2)": 0.334448160535117,
    "TMath::BinomialI(0.3,5,2)": 0.47178,
    "TMath::CauchyDist(x,1,2)": 0.155652756080093,
    "TMath::Freq(x)": 0.90319951541439,
    "TMath::ErfInverse(0.3)": 0.272462714726754,
    "TMath::ErfcInverse(0.3)": 0.732869077959217,
    "TMath::KolmogorovProb(x)": 0.0680922218446434,
    "TMath::Factorial(3)": 6,
    "TMath::LandauI(x)": 0.492673605623204,
    "TMath::StudentQuantile(0.3,4)": -0.568649057768658,
    "TMath::FloorNint(x)": 1,
    "TMath::CeilNint(x)": 2,
    "TMath::Even(3)": 0,
    "TMath::Odd(3)": 1,
}


@pytest.mark.parametrize("expression", ROOTS)
def test_a_formula_names_any_function_of_tmath(expression):
    """To twelve digits: several are series ROOT sums its own way."""
    assert ROOT.TF1("f", expression, 0, 5).Eval(1.3) == pytest.approx(ROOTS[expression], rel=1e-12)


def test_a_trees_expression_names_them_too():
    tree = ROOT.TNtuple("t", "t", "x:n")
    for chi2 in (1.3, 2.6):
        tree.Fill(chi2, 3)
    assert tree.Draw("TMath::Prob(x, n)", "", "goff") == 2
    found = [tree.GetV1()[i] for i in range(2)]
    assert found == pytest.approx([ROOT.TMath.Prob(x, 3) for x in (1.3, 2.6)], rel=1e-6)


def test_a_function_that_is_given_too_few_arguments_is_refused():
    with pytest.raises(Exception, match="takes 2"):
        ROOT.TF1("f", "TMath::Prob(x)", 0, 5).Eval(1.0)
