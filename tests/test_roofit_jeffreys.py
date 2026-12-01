"""``RooJeffreysPrior``: the Jeffreys prior of a pdf, held to the answers rs302 validates.

The Poisson mean is the one case the analytic prior is known for - ``1/sqrt(mu)``, the curve
the tutorial overlays on the plot - so the class is checked against arithmetic, and its
clone's widened ranges and the one-parameter integrator choice against what ROOT's own
implementation documents: the ranges grow by a tenth of their span, and one parameter is
normalised with the adaptive Gauss-Kronrod integrator.
"""

from __future__ import annotations

import pytest

from xrdroot.roofit.collections import RooArgSet
from xrdroot.roofit.pdfs.basic import RooUniform
from xrdroot.roofit.pdfs.extend import RooExtendPdf
from xrdroot.roofit.pdfs.jeffreys import WIDENED_BY, RooJeffreysPrior
from xrdroot.roofit.variables import RooRealVar


#: The Poisson mean over one unit of x, as rs302 builds with the workspace factory.
def poisson() -> tuple[RooJeffreysPrior, RooRealVar]:
    x = RooRealVar("x", "x", 0.0, 1.0)
    mu = RooRealVar("mu", "mu", 100.0, 1.0, 200.0)
    extended = RooExtendPdf("p", "p", RooUniform("u", "u", x), mu)
    return (RooJeffreysPrior("jeffreys", "jeffreys", extended, RooArgSet(mu),
                             RooArgSet(x)),
            mu)


def test_the_poisson_means_prior_is_one_over_the_square_root_of_mu() -> None:
    """``1/sqrt(mu)`` at 100 and at 25, as the tutorial's own overlay says."""
    prior, mu = poisson()
    # The Asimov fit's covariance lands within a per-cent of mu, the inverse within one of
    # 1/mu: the fifth figure moves, so the check is one in a thousand.
    assert prior.getVal() == pytest.approx(0.1, rel=1e-3)
    mu.setVal(25.0)
    assert prior.getVal() == pytest.approx(0.2, rel=1e-3)


def test_the_clone_is_made_once_and_its_parameters_ranges_are_widened() -> None:
    """A tenth of the span at each end, so a fit near a limit still converges."""
    prior, mu = poisson()
    assert prior._cloned is None  # type: ignore[attr-defined]  # nothing is cloned before a value
    prior.getVal()
    _pdf, variables = prior._cloned  # type: ignore[attr-defined]
    clone = variables.find("mu")
    assert clone is not None
    assert (clone.getMin(), clone.getMax()) == pytest.approx(
        (1.0 - WIDENED_BY * 199.0, 200.0 + WIDENED_BY * 199.0)
    )
    first = prior._cloned  # type: ignore[attr-defined]
    mu.setVal(25.0)
    prior.getVal()
    assert prior._cloned is first  # the clone is reused, not rebuilt


def test_one_parameter_is_normalised_with_the_adaptive_gauss_kronrod_integrator() -> None:
    prior, _mu = poisson()
    config = prior.specialIntegratorConfig()
    assert config is not None
    assert config.method1D().getLabel() == "RooAdaptiveGaussKronrodIntegrator1D"


def test_more_than_one_parameter_leaves_the_integrator_choice_alone() -> None:
    x = RooRealVar("x", "x", 0.0, 1.0)
    mu = RooRealVar("mu", "mu", 100.0, 1.0, 200.0)
    sigma = RooRealVar("sigma", "sigma", 1.0, 1.0, 5.0)
    p = RooExtendPdf("p", "p", RooUniform("u", "u", x), mu)
    prior = RooJeffreysPrior("jeffreys", "jeffreys", p, RooArgSet(mu, sigma), RooArgSet(x))
    assert prior.specialIntegratorConfig() is None
    assert [one.GetName() for one in prior.paramList()] == ["mu", "sigma"]
    assert [one.GetName() for one in prior.lowList()] == ["x"]
