"""The maths facade's own classes: a wrapped function, and a generator of vectors."""

from __future__ import annotations

import pytest


def test_a_plain_function_wrapped_for_root_s_math_integrates() -> None:
    """``WrappedFunction<>(f)``: a ``double f(double)`` as ROOT::Math's function of one number.

    mathmoreIntegration.C wraps a free function this way and hands it to ``Integrator``;
    ``operator()`` is the function itself, as ROOT's wrapper's is.
    """
    from xrdroot.pyroot.core.maths import Integrator, WrappedFunction

    wrapped = WrappedFunction(lambda x: x * x)
    assert wrapped(3.0) == 9.0
    assert wrapped.DoEval(2.0) == 4.0
    assert abs(Integrator(wrapped).Integral(0.0, 3.0) - 9.0) < 1e-9


def test_the_gsl_engine_draws_a_vector_from_a_covariance() -> None:
    """``GSLRandomEngine::GaussianND(dim, mean, cov, out)``: one vector from the covariance.

    GSL builds the draw from the Cholesky factor of the covariance applied to standard
    normals; those come from this kit's ``gRandom`` stream, so a macro that seeds nothing
    still repeats - pdf007_multivarGaus.C fills five histograms from ten thousand draws.
    """
    from xrdroot.pyroot.core.maths import GSLRandomEngine

    engine = GSLRandomEngine()
    engine.Initialize()
    out = [0.0, 0.0, 0.0]
    mean = [1.0, 0.0, 0.0]
    cov = [1.0, 0.0, 0.0, 0.0, 4.0, 0.0, 0.0, 0.0, 0.25]
    engine.GaussianND(3, mean, cov, out)
    assert out[0] != 0.0
    first = list(out)
    engine.GaussianND(3, mean, cov, out)
    assert list(out) != first  # a fresh draw each call
    with pytest.raises(ValueError, match="not positive definite"):
        engine.GaussianND(3, mean, [1.0, 2.0, 0.0, 2.0, 1.0, 0.0, 0.0, 0.0, 1.0], out)
