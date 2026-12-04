"""Scalar ROOT::Math functions shared by formula evaluation and statistical engines.

The implementation is the `pymaths` project (`pymaths.rootmath`): the scalar free functions of
ROOT's ``ROOT::Math`` namespaces, on the tails, shapes, distributions and Bessel and Legendre
functions around them.

Each name is read off the project's module and assigned here, so a re-export is
exact - the object a caller here had is the object the project has - and the alias
at the end makes them one module, so a patch made through either name is seen.
"""

from __future__ import annotations

from pymaths import rootmath as _engine
from pymaths.rootmath import (
    Pi as Pi,
)
from pymaths.rootmath import (
    assoc_legendre as assoc_legendre,
)
from pymaths.rootmath import (
    beta as beta,
)
from pymaths.rootmath import (
    beta_cdf as beta_cdf,
)
from pymaths.rootmath import (
    beta_cdf_c as beta_cdf_c,
)
from pymaths.rootmath import (
    beta_pdf as beta_pdf,
)
from pymaths.rootmath import (
    beta_quantile as beta_quantile,
)
from pymaths.rootmath import (
    beta_quantile_c as beta_quantile_c,
)
from pymaths.rootmath import (
    binomial_cdf as binomial_cdf,
)
from pymaths.rootmath import (
    binomial_cdf_c as binomial_cdf_c,
)
from pymaths.rootmath import (
    binomial_pdf as binomial_pdf,
)
from pymaths.rootmath import (
    breitwigner_cdf as breitwigner_cdf,
)
from pymaths.rootmath import (
    breitwigner_cdf_c as breitwigner_cdf_c,
)
from pymaths.rootmath import (
    breitwigner_pdf as breitwigner_pdf,
)
from pymaths.rootmath import (
    cauchy_cdf as cauchy_cdf,
)
from pymaths.rootmath import (
    cauchy_cdf_c as cauchy_cdf_c,
)
from pymaths.rootmath import (
    cauchy_pdf as cauchy_pdf,
)
from pymaths.rootmath import (
    chisquared_cdf as chisquared_cdf,
)
from pymaths.rootmath import (
    chisquared_cdf_c as chisquared_cdf_c,
)
from pymaths.rootmath import (
    chisquared_pdf as chisquared_pdf,
)
from pymaths.rootmath import (
    chisquared_quantile as chisquared_quantile,
)
from pymaths.rootmath import (
    chisquared_quantile_c as chisquared_quantile_c,
)
from pymaths.rootmath import (
    crystalball_cdf as crystalball_cdf,
)
from pymaths.rootmath import (
    crystalball_cdf_c as crystalball_cdf_c,
)
from pymaths.rootmath import (
    crystalball_function as crystalball_function,
)
from pymaths.rootmath import (
    crystalball_pdf as crystalball_pdf,
)
from pymaths.rootmath import (
    cyl_bessel_i as cyl_bessel_i,
)
from pymaths.rootmath import (
    cyl_bessel_j as cyl_bessel_j,
)
from pymaths.rootmath import (
    cyl_bessel_k as cyl_bessel_k,
)
from pymaths.rootmath import (
    erf as erf,
)
from pymaths.rootmath import (
    erfc as erfc,
)
from pymaths.rootmath import (
    exponential_cdf as exponential_cdf,
)
from pymaths.rootmath import (
    exponential_cdf_c as exponential_cdf_c,
)
from pymaths.rootmath import (
    exponential_pdf as exponential_pdf,
)
from pymaths.rootmath import (
    exponential_quantile as exponential_quantile,
)
from pymaths.rootmath import (
    exponential_quantile_c as exponential_quantile_c,
)
from pymaths.rootmath import (
    fdistribution_cdf as fdistribution_cdf,
)
from pymaths.rootmath import (
    fdistribution_cdf_c as fdistribution_cdf_c,
)
from pymaths.rootmath import (
    fdistribution_pdf as fdistribution_pdf,
)
from pymaths.rootmath import (
    fdistribution_quantile as fdistribution_quantile,
)
from pymaths.rootmath import (
    fdistribution_quantile_c as fdistribution_quantile_c,
)
from pymaths.rootmath import (
    gamma_cdf as gamma_cdf,
)
from pymaths.rootmath import (
    gamma_cdf_c as gamma_cdf_c,
)
from pymaths.rootmath import (
    gamma_pdf as gamma_pdf,
)
from pymaths.rootmath import (
    gamma_quantile as gamma_quantile,
)
from pymaths.rootmath import (
    gamma_quantile_c as gamma_quantile_c,
)
from pymaths.rootmath import (
    gaussian_cdf as gaussian_cdf,
)
from pymaths.rootmath import (
    gaussian_cdf_c as gaussian_cdf_c,
)
from pymaths.rootmath import (
    gaussian_pdf as gaussian_pdf,
)
from pymaths.rootmath import (
    gaussian_quantile as gaussian_quantile,
)
from pymaths.rootmath import (
    gaussian_quantile_c as gaussian_quantile_c,
)
from pymaths.rootmath import (
    inc_beta as inc_beta,
)
from pymaths.rootmath import (
    inc_gamma as inc_gamma,
)
from pymaths.rootmath import (
    inc_gamma_c as inc_gamma_c,
)
from pymaths.rootmath import (
    incomplete_gamma as incomplete_gamma,
)
from pymaths.rootmath import (
    incomplete_gamma_c as incomplete_gamma_c,
)
from pymaths.rootmath import (
    landau_pdf as landau_pdf,
)
from pymaths.rootmath import (
    legendre as legendre,
)
from pymaths.rootmath import (
    lgamma as lgamma,
)
from pymaths.rootmath import (
    lognormal_cdf as lognormal_cdf,
)
from pymaths.rootmath import (
    lognormal_cdf_c as lognormal_cdf_c,
)
from pymaths.rootmath import (
    lognormal_pdf as lognormal_pdf,
)
from pymaths.rootmath import (
    normal_cdf as normal_cdf,
)
from pymaths.rootmath import (
    normal_cdf_c as normal_cdf_c,
)
from pymaths.rootmath import (
    normal_pdf as normal_pdf,
)
from pymaths.rootmath import (
    normal_quantile as normal_quantile,
)
from pymaths.rootmath import (
    normal_quantile_c as normal_quantile_c,
)
from pymaths.rootmath import (
    poisson_cdf as poisson_cdf,
)
from pymaths.rootmath import (
    poisson_cdf_c as poisson_cdf_c,
)
from pymaths.rootmath import (
    poisson_pdf as poisson_pdf,
)
from pymaths.rootmath import (
    regularized_beta as regularized_beta,
)
from pymaths.rootmath import (
    sph_bessel as sph_bessel,
)
from pymaths.rootmath import (
    sph_legendre as sph_legendre,
)
from pymaths.rootmath import (
    tdistribution_cdf as tdistribution_cdf,
)
from pymaths.rootmath import (
    tdistribution_cdf_c as tdistribution_cdf_c,
)
from pymaths.rootmath import (
    tdistribution_pdf as tdistribution_pdf,
)
from pymaths.rootmath import (
    tdistribution_quantile as tdistribution_quantile,
)
from pymaths.rootmath import (
    tdistribution_quantile_c as tdistribution_quantile_c,
)
from pymaths.rootmath import (
    tgamma as tgamma,
)
from pymaths.rootmath import (
    uniform_cdf as uniform_cdf,
)
from pymaths.rootmath import (
    uniform_cdf_c as uniform_cdf_c,
)
from pymaths.rootmath import (
    uniform_pdf as uniform_pdf,
)

__all__ = [
    "Pi",
    "assoc_legendre",
    "beta",
    "beta_cdf",
    "beta_cdf_c",
    "beta_pdf",
    "beta_quantile",
    "beta_quantile_c",
    "binomial_cdf",
    "binomial_cdf_c",
    "binomial_pdf",
    "breitwigner_cdf",
    "breitwigner_cdf_c",
    "breitwigner_pdf",
    "cauchy_cdf",
    "cauchy_cdf_c",
    "cauchy_pdf",
    "chisquared_cdf",
    "chisquared_cdf_c",
    "chisquared_pdf",
    "chisquared_quantile",
    "chisquared_quantile_c",
    "crystalball_cdf",
    "crystalball_cdf_c",
    "crystalball_function",
    "crystalball_pdf",
    "cyl_bessel_i",
    "cyl_bessel_j",
    "cyl_bessel_k",
    "erf",
    "erfc",
    "exponential_cdf",
    "exponential_cdf_c",
    "exponential_pdf",
    "exponential_quantile",
    "exponential_quantile_c",
    "fdistribution_cdf",
    "fdistribution_cdf_c",
    "fdistribution_pdf",
    "fdistribution_quantile",
    "fdistribution_quantile_c",
    "gamma_cdf",
    "gamma_cdf_c",
    "gamma_pdf",
    "gamma_quantile",
    "gamma_quantile_c",
    "gaussian_cdf",
    "gaussian_cdf_c",
    "gaussian_pdf",
    "gaussian_quantile",
    "gaussian_quantile_c",
    "inc_beta",
    "inc_gamma",
    "inc_gamma_c",
    "incomplete_gamma",
    "incomplete_gamma_c",
    "landau_pdf",
    "legendre",
    "lgamma",
    "lognormal_cdf",
    "lognormal_cdf_c",
    "lognormal_pdf",
    "normal_cdf",
    "normal_cdf_c",
    "normal_pdf",
    "normal_quantile",
    "normal_quantile_c",
    "poisson_cdf",
    "poisson_cdf_c",
    "poisson_pdf",
    "regularized_beta",
    "sph_bessel",
    "sph_legendre",
    "tdistribution_cdf",
    "tdistribution_cdf_c",
    "tdistribution_pdf",
    "tdistribution_quantile",
    "tdistribution_quantile_c",
    "tgamma",
    "uniform_cdf",
    "uniform_cdf_c",
    "uniform_pdf",
]

import sys as _sys

_sys.modules[__name__] = _engine
