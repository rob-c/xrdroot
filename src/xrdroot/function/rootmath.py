"""Scalar ROOT::Math functions shared by formula evaluation and statistical engines.

The argument orders and numerical recipes are ROOT's. Namespace wrappers,
fit configuration and vector classes stay in PyROOT so these functions need
no interpreter or ROOT-compatible object layer.
"""

from __future__ import annotations

import math

from .. import special_more, special_vavilov
from ..efficiency import regularized_beta
from ..stats import incomplete_gamma, incomplete_gamma_c
from . import bessel, densities, special
from . import distributions as dist
from .legendres import assoc_legendre, legendre, sph_legendre
from .ndtri import ndtri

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
    "bigaussian_pdf",
    "breitwigner_prob",
    "breitwigner_prob_inv",
    "breitwigner_quant",
    "breitwigner_quant_inv",
    "breitwigner_quantile",
    "breitwigner_quantile_c",
    "cauchy_prob",
    "cauchy_prob_inv",
    "cauchy_quant",
    "cauchy_quant_inv",
    "cauchy_quantile",
    "cauchy_quantile_c",
    "chisquared_prob",
    "chisquared_prob_inv",
    "chisquared_quant",
    "crystalball_integral",
    "exponential_prob",
    "exponential_prob_inv",
    "exponential_quant",
    "exponential_quant_inv",
    "fdistribution_prob",
    "fdistribution_quant",
    "gamma_prob",
    "gamma_prob_inv",
    "gamma_quant",
    "gaussian_prob",
    "gaussian_prob_inv",
    "gaussian_quant",
    "gaussian_quant_inv",
    "landau_cdf",
    "landau_cdf_c",
    "landau_quantile",
    "landau_quantile_c",
    "landau_xm1",
    "landau_xm2",
    "lognormal_prob",
    "lognormal_prob_inv",
    "lognormal_quant",
    "lognormal_quant_inv",
    "lognormal_quantile",
    "lognormal_quantile_c",
    "negative_binomial_cdf",
    "negative_binomial_cdf_c",
    "negative_binomial_pdf",
    "normal_prob",
    "normal_prob_inv",
    "normal_quant",
    "normal_quant_inv",
    "tdistribution_prob",
    "tdistribution_quant",
    "uniform_prob",
    "uniform_prob_inv",
    "uniform_quant",
    "uniform_quant_inv",
    "uniform_quantile",
    "uniform_quantile_c",
    "airy_Ai",
    "airy_Ai_deriv",
    "airy_Bi",
    "airy_Bi_deriv",
    "airy_zero_Ai",
    "airy_zero_Ai_deriv",
    "airy_zero_Bi",
    "airy_zero_Bi_deriv",
    "assoc_laguerre",
    "comp_ellint_1",
    "comp_ellint_2",
    "comp_ellint_3",
    "conf_hyperg",
    "cyl_neumann",
    "expint",
    "expint_n",
    "hyperg",
    "laguerre",
    "lambert_W0",
    "lambert_Wm1",
    "riemann_zeta",
    "sph_neumann",
    "ellint_1",
    "ellint_2",
    "ellint_3",
    "conf_hypergU",
    "wigner_3j",
    "wigner_6j",
    "wigner_9j",
]

# -- the Gaussian -------------------------------------------------------------------------------


def gaussian_pdf(x: float, sigma: float = 1.0, x0: float = 0.0) -> float:
    return float(special.gaussian_pdf(x, sigma, x0))


def gaussian_cdf(x: float, sigma: float = 1.0, x0: float = 0.0) -> float:
    return dist.normal_cdf(x, sigma, x0)


def gaussian_cdf_c(x: float, sigma: float = 1.0, x0: float = 0.0) -> float:
    return 0.5 * math.erfc((x - x0) / (sigma * math.sqrt(2.0)))


def gaussian_quantile(z: float, sigma: float) -> float:
    return dist.normal_quantile(z, sigma)


def gaussian_quantile_c(z: float, sigma: float) -> float:
    return -dist.normal_quantile(z, sigma)


normal_pdf, normal_cdf, normal_cdf_c = gaussian_pdf, gaussian_cdf, gaussian_cdf_c
normal_quantile, normal_quantile_c = gaussian_quantile, gaussian_quantile_c

# -- chi-square, gamma, exponential ---------------------------------------------------------------


def chisquared_pdf(x: float, r: float, x0: float = 0.0) -> float:
    """ROOT's own formula, not the gamma density's: at ``x0`` it is infinite for fewer than
    two degrees of freedom, a half for two - where a plotted curve rises off the top."""
    u = x - x0
    if u < 0:
        return 0.0
    if u == 0:
        return 0.5 if r == 2 else (math.inf if r < 2 else 0.0)
    return dist.gamma_pdf(x, r / 2.0, 2.0, x0)


def chisquared_cdf(x: float, r: float, x0: float = 0.0) -> float:
    return incomplete_gamma(0.5 * r, 0.5 * (x - x0))


def chisquared_cdf_c(x: float, r: float, x0: float = 0.0) -> float:
    return incomplete_gamma_c(0.5 * r, 0.5 * (x - x0))


def chisquared_quantile(z: float, r: float) -> float:
    return dist.chi2_quantile(z, r)


def chisquared_quantile_c(z: float, r: float) -> float:
    return dist.chi2_quantile(1.0 - z, r)


def gamma_pdf(x: float, alpha: float, theta: float, x0: float = 0.0) -> float:
    return dist.gamma_pdf(x, alpha, theta, x0)


def gamma_cdf(x: float, alpha: float, theta: float, x0: float = 0.0) -> float:
    return incomplete_gamma(alpha, (x - x0) / theta)


def gamma_cdf_c(x: float, alpha: float, theta: float, x0: float = 0.0) -> float:
    return incomplete_gamma_c(alpha, (x - x0) / theta)


def gamma_quantile(z: float, alpha: float, theta: float) -> float:
    return theta * dist.invert(lambda u: incomplete_gamma(alpha, u), z, 0.0, max(alpha, 1.0))


def gamma_quantile_c(z: float, alpha: float, theta: float) -> float:
    return gamma_quantile(1.0 - z, alpha, theta)


def exponential_pdf(x: float, lamda: float, x0: float = 0.0) -> float:
    return 0.0 if x < x0 else lamda * math.exp(-lamda * (x - x0))


def exponential_cdf(x: float, lamda: float, x0: float = 0.0) -> float:
    return dist.exponential_cdf(x, lamda, x0)


def exponential_cdf_c(x: float, lamda: float, x0: float = 0.0) -> float:
    return 1.0 if x < x0 else math.exp(-lamda * (x - x0))


def exponential_quantile(z: float, lamda: float) -> float:
    return -math.log1p(-z) / lamda


def exponential_quantile_c(z: float, lamda: float) -> float:
    return -math.log(z) / lamda


# -- counts -------------------------------------------------------------------------------------


def poisson_pdf(n: float, mu: float) -> float:
    return dist.poisson_pdf(n, mu)


def poisson_cdf(n: float, mu: float) -> float:
    return dist.poisson_cdf(n, mu)


def poisson_cdf_c(n: float, mu: float) -> float:
    return incomplete_gamma(math.floor(n) + 1.0, mu) if n >= 0 else 1.0


def binomial_pdf(k: float, p: float, n: float) -> float:
    return dist.binomial_pdf(k, p, n)


def binomial_cdf(k: float, p: float, n: float) -> float:
    return dist.binomial_cdf(k, p, n)


def binomial_cdf_c(k: float, p: float, n: float) -> float:
    return 1.0 - dist.binomial_cdf(k, p, n)


# -- the rest -------------------------------------------------------------------------------------


def landau_pdf(x: float, xi: float = 1.0, x0: float = 0.0) -> float:
    return float(special.landau_pdf(x, xi, x0))


def breitwigner_pdf(x: float, gamma: float, x0: float = 0.0) -> float:
    return float(special.breitwigner_pdf(x, gamma, x0))


def breitwigner_cdf(x: float, gamma: float, x0: float = 0.0) -> float:
    return dist.cauchy_cdf(x, gamma / 2.0, x0)


def breitwigner_cdf_c(x: float, gamma: float, x0: float = 0.0) -> float:
    return 1.0 - dist.cauchy_cdf(x, gamma / 2.0, x0)


def cauchy_pdf(x: float, b: float = 1.0, x0: float = 0.0) -> float:
    return dist.cauchy_pdf(x, b, x0)


def cauchy_cdf(x: float, b: float, x0: float = 0.0) -> float:
    return dist.cauchy_cdf(x, b, x0)


def cauchy_cdf_c(x: float, b: float, x0: float = 0.0) -> float:
    return 1.0 - dist.cauchy_cdf(x, b, x0)


def lognormal_pdf(x: float, m: float, s: float, x0: float = 0.0) -> float:
    return dist.lognormal_pdf(x, m, s, x0)


def lognormal_cdf(x: float, m: float, s: float, x0: float = 0.0) -> float:
    return dist.lognormal_cdf(x, m, s, x0)


def lognormal_cdf_c(x: float, m: float, s: float, x0: float = 0.0) -> float:
    return 1.0 - dist.lognormal_cdf(x, m, s, x0)


def tdistribution_pdf(x: float, r: float, x0: float = 0.0) -> float:
    return dist.student_pdf(x - x0, r)


def tdistribution_cdf(x: float, r: float, x0: float = 0.0) -> float:
    return dist.student_cdf(x - x0, r)


def tdistribution_cdf_c(x: float, r: float, x0: float = 0.0) -> float:
    return dist.student_cdf(x0 - x, r)


def tdistribution_quantile(z: float, r: float) -> float:
    return dist.student_quantile(z, r)


def tdistribution_quantile_c(z: float, r: float) -> float:
    return -dist.student_quantile(z, r)


def fdistribution_pdf(x: float, n: float, m: float, x0: float = 0.0) -> float:
    return dist.f_pdf(x - x0, n, m)


def fdistribution_cdf(x: float, n: float, m: float, x0: float = 0.0) -> float:
    return dist.f_cdf(x - x0, n, m)


def fdistribution_cdf_c(x: float, n: float, m: float, x0: float = 0.0) -> float:
    return 1.0 - dist.f_cdf(x - x0, n, m)


def fdistribution_quantile(z: float, n: float, m: float) -> float:
    return dist.f_quantile(z, n, m)


def fdistribution_quantile_c(z: float, n: float, m: float) -> float:
    return dist.f_quantile(1.0 - z, n, m)


def beta_pdf(x: float, a: float, b: float) -> float:
    return dist.beta_pdf(x, a, b)


def beta_cdf(x: float, a: float, b: float) -> float:
    return dist.beta_cdf(x, a, b)


def beta_cdf_c(x: float, a: float, b: float) -> float:
    return 1.0 - dist.beta_cdf(x, a, b)


def beta_quantile(z: float, a: float, b: float) -> float:
    return dist.beta_quantile(z, a, b)


def beta_quantile_c(z: float, a: float, b: float) -> float:
    return dist.beta_quantile(1.0 - z, a, b)


def uniform_pdf(x: float, a: float, b: float, x0: float = 0.0) -> float:
    return 1.0 / (b - a) if a <= x - x0 < b else 0.0


def uniform_cdf(x: float, a: float, b: float, x0: float = 0.0) -> float:
    return min(max((x - x0 - a) / (b - a), 0.0), 1.0)


def uniform_cdf_c(x: float, a: float, b: float, x0: float = 0.0) -> float:
    return 1.0 - uniform_cdf(x, a, b, x0)


def crystalball_function(
    x: float, alpha: float, n: float, sigma: float, mean: float = 0.0
) -> float:
    return float(special.crystalball_function(x, alpha, n, sigma, mean))


def crystalball_pdf(x: float, alpha: float, n: float, sigma: float, mean: float = 0.0) -> float:
    return float(special.crystalball_pdf(x, alpha, n, sigma, mean))


def crystalball_cdf(x: float, alpha: float, n: float, sigma: float, mean: float = 0.0) -> float:
    return float(densities.crystalball_cdf(x, alpha, n, sigma, mean))


def crystalball_cdf_c(x: float, alpha: float, n: float, sigma: float, mean: float = 0.0) -> float:
    return float(densities.crystalball_cdf_c(x, alpha, n, sigma, mean))


def cyl_bessel_j(nu: float, x: float) -> float:
    return float(bessel.cyl_bessel_j(nu, x))


def cyl_bessel_i(nu: float, x: float) -> float:
    return float(bessel.cyl_bessel_i(nu, x))


def cyl_bessel_k(nu: float, x: float) -> float:
    return float(bessel.cyl_bessel_k(nu, x))


def sph_bessel(n: float, x: float) -> float:
    return float(bessel.sph_bessel(n, x))


# -- special functions ------------------------------------------------------------------------


def erf(x: float) -> float:
    return math.erf(x)


def erfc(x: float) -> float:
    return math.erfc(x)


def tgamma(x: float) -> float:
    return math.gamma(x)


def lgamma(x: float) -> float:
    return math.lgamma(x)


def beta(x: float, y: float) -> float:
    return math.exp(math.lgamma(x) + math.lgamma(y) - math.lgamma(x + y))


def inc_gamma(a: float, x: float) -> float:
    return incomplete_gamma(a, x)


def inc_gamma_c(a: float, x: float) -> float:
    return incomplete_gamma_c(a, x)


def inc_beta(x: float, a: float, b: float) -> float:
    return regularized_beta(x, a, b)


def Pi() -> float:
    return math.pi


# -- ROOT's older names for the same tails ------------------------------------------------
#
# ``ProbFuncMathCore.h`` and ``QuantFuncMathCore.h`` define ``*_prob`` and ``*_quant`` inline as
# one tail of a distribution each, and ``*_prob_inv``/``*_quant_inv`` as the matching quantile.
# They are one line each there and one line each here: a macro that writes ``gaussian_prob`` is
# asking for the *upper* tail (``gaussian_cdf_c``), which reads backwards until you know that
# ROOT's "probability" is the integral from ``x`` to infinity.


def breitwigner_prob(x: float, gamma: float, x0: float = 0.0) -> float:
    """``breitwigner_prob``: ROOT's name for ``breitwigner_cdf_c``."""
    return breitwigner_cdf_c(x, gamma, x0)


def breitwigner_quant(x: float, gamma: float, x0: float = 0.0) -> float:
    """``breitwigner_quant``: ROOT's name for ``breitwigner_cdf``."""
    return breitwigner_cdf(x, gamma, x0)


def breitwigner_quantile(z: float, gamma: float) -> float:
    """``breitwigner_quantile(z, gamma)``: a Cauchy quantile of width ``gamma / 2``."""
    return cauchy_quantile(z, gamma / 2.0)


def breitwigner_quantile_c(z: float, gamma: float) -> float:
    """``breitwigner_quantile_c``: the upper tail of the same Cauchy."""
    return cauchy_quantile_c(z, gamma / 2.0)


def breitwigner_prob_inv(x: float, gamma: float) -> float:
    """``breitwigner_prob_inv``: ROOT's name for ``breitwigner_quantile_c``."""
    return breitwigner_quantile_c(x, gamma)


def breitwigner_quant_inv(x: float, gamma: float) -> float:
    """``breitwigner_quant_inv``: ROOT's name for ``breitwigner_quantile``."""
    return breitwigner_quantile(x, gamma)


def cauchy_prob(x: float, b: float, x0: float = 0.0) -> float:
    """``cauchy_prob``: ROOT's name for ``cauchy_cdf_c``."""
    return cauchy_cdf_c(x, b, x0)


def cauchy_quant(x: float, b: float, x0: float = 0.0) -> float:
    """``cauchy_quant``: ROOT's name for ``cauchy_cdf``."""
    return cauchy_cdf(x, b, x0)


def cauchy_quantile(z: float, b: float) -> float:
    """``cauchy_quantile``: the inverse of the Cauchy, which is ``b * tan(pi (z - 1/2))``."""
    if z <= 0.0:
        return -math.inf
    if z >= 1.0:
        return math.inf
    if z < 0.5:
        return -b / math.tan(math.pi * z)
    return b * math.tan(math.pi * (z - 0.5))


def cauchy_quantile_c(z: float, b: float) -> float:
    """``cauchy_quantile_c``: the upper tail's quantile, ``b / tan(pi z)`` left of the middle."""
    if z <= 0.0:
        return math.inf
    if z >= 1.0:
        return -math.inf
    if z < 0.5:
        return b / math.tan(math.pi * z)
    return b * math.tan(math.pi * (0.5 - z))


def cauchy_prob_inv(x: float, b: float) -> float:
    """``cauchy_prob_inv``: ROOT's name for ``cauchy_quantile_c``."""
    return cauchy_quantile_c(x, b)


def cauchy_quant_inv(x: float, b: float) -> float:
    """``cauchy_quant_inv``: ROOT's name for ``cauchy_quantile``."""
    return cauchy_quantile(x, b)


def chisquared_prob(x: float, r: float, x0: float = 0.0) -> float:
    """``chisquared_prob``: ROOT's name for ``chisquared_cdf_c``."""
    return chisquared_cdf_c(x, r, x0)


def chisquared_quant(x: float, r: float, x0: float = 0.0) -> float:
    """``chisquared_quant``: ROOT's name for ``chisquared_cdf``."""
    return chisquared_cdf(x, r, x0)


def chisquared_prob_inv(x: float, r: float) -> float:
    """``chisquared_prob_inv``: ROOT's name for ``chisquared_quantile_c``."""
    return chisquared_quantile_c(x, r)


def exponential_prob(x: float, lamda: float, x0: float = 0.0) -> float:
    """``exponential_prob``: ROOT's name for ``exponential_cdf_c``."""
    return exponential_cdf_c(x, lamda, x0)


def exponential_quant(x: float, lamda: float, x0: float = 0.0) -> float:
    """``exponential_quant``: ROOT's name for ``exponential_cdf``."""
    return exponential_cdf(x, lamda, x0)


def exponential_prob_inv(x: float, lamda: float) -> float:
    """``exponential_prob_inv``: ROOT's name for ``exponential_quantile_c``."""
    return exponential_quantile_c(x, lamda)


def exponential_quant_inv(x: float, lamda: float) -> float:
    """``exponential_quant_inv``: ROOT's name for ``exponential_quantile``."""
    return exponential_quantile(x, lamda)


def fdistribution_prob(x: float, n: float, m: float, x0: float = 0.0) -> float:
    """``fdistribution_prob``: ROOT's name for ``fdistribution_cdf_c``."""
    return fdistribution_cdf_c(x, n, m, x0)


def fdistribution_quant(x: float, n: float, m: float, x0: float = 0.0) -> float:
    """``fdistribution_quant``: ROOT's name for ``fdistribution_cdf``."""
    return fdistribution_cdf(x, n, m, x0)


def gamma_prob(x: float, alpha: float, theta: float, x0: float = 0.0) -> float:
    """``gamma_prob``: ROOT's name for ``gamma_cdf_c``."""
    return gamma_cdf_c(x, alpha, theta, x0)


def gamma_quant(x: float, alpha: float, theta: float, x0: float = 0.0) -> float:
    """``gamma_quant``: ROOT's name for ``gamma_cdf``."""
    return gamma_cdf(x, alpha, theta, x0)


def gamma_prob_inv(x: float, alpha: float, theta: float) -> float:
    """``gamma_prob_inv``: ROOT's name for ``gamma_quantile_c``."""
    return gamma_quantile_c(x, alpha, theta)


def gaussian_prob(x: float, sigma: float = 1.0, x0: float = 0.0) -> float:
    """``gaussian_prob``: ROOT's name for ``gaussian_cdf_c``."""
    return gaussian_cdf_c(x, sigma, x0)


def gaussian_quant(x: float, sigma: float = 1.0, x0: float = 0.0) -> float:
    """``gaussian_quant``: ROOT's name for ``gaussian_cdf``."""
    return gaussian_cdf(x, sigma, x0)


def gaussian_prob_inv(x: float, sigma: float = 1.0) -> float:
    """``gaussian_prob_inv``: ROOT's name for ``gaussian_quantile_c``."""
    return gaussian_quantile_c(x, sigma)


def gaussian_quant_inv(x: float, sigma: float = 1.0) -> float:
    """``gaussian_quant_inv``: ROOT's name for ``gaussian_quantile``."""
    return gaussian_quantile(x, sigma)


def lognormal_prob(x: float, m: float, s: float, x0: float = 0.0) -> float:
    """``lognormal_prob``: ROOT's name for ``lognormal_cdf_c``."""
    return lognormal_cdf_c(x, m, s, x0)


def lognormal_quant(x: float, m: float, s: float, x0: float = 0.0) -> float:
    """``lognormal_quant``: ROOT's name for ``lognormal_cdf``."""
    return lognormal_cdf(x, m, s, x0)


def lognormal_quantile(z: float, m: float, s: float) -> float:
    """``lognormal_quantile``: ``exp(s * ndtri(z) + m)``, ROOT's own substitution."""
    return math.exp(s * ndtri(z) + m)


def lognormal_quantile_c(z: float, m: float, s: float) -> float:
    """``lognormal_quantile_c``: the same with the sign of ``s`` turned round."""
    return math.exp(-s * ndtri(z) + m)


def lognormal_prob_inv(x: float, m: float, s: float) -> float:
    """``lognormal_prob_inv``: ROOT's name for ``lognormal_quantile_c``."""
    return lognormal_quantile_c(x, m, s)


def lognormal_quant_inv(x: float, m: float, s: float) -> float:
    """``lognormal_quant_inv``: ROOT's name for ``lognormal_quantile``."""
    return lognormal_quantile(x, m, s)


def normal_prob(x: float, sigma: float = 1.0, x0: float = 0.0) -> float:
    """``normal_prob``: ROOT's name for ``normal_cdf_c``."""
    return normal_cdf_c(x, sigma, x0)


def normal_quant(x: float, sigma: float = 1.0, x0: float = 0.0) -> float:
    """``normal_quant``: ROOT's name for ``normal_cdf``."""
    return normal_cdf(x, sigma, x0)


def normal_prob_inv(x: float, sigma: float = 1.0) -> float:
    """``normal_prob_inv``: ROOT's name for ``normal_quantile_c``."""
    return normal_quantile_c(x, sigma)


def normal_quant_inv(x: float, sigma: float = 1.0) -> float:
    """``normal_quant_inv``: ROOT's name for ``normal_quantile``."""
    return normal_quantile(x, sigma)


def tdistribution_prob(x: float, r: float, x0: float = 0.0) -> float:
    """``tdistribution_prob``: ROOT's name for ``tdistribution_cdf_c``."""
    return tdistribution_cdf_c(x, r, x0)


def tdistribution_quant(x: float, r: float, x0: float = 0.0) -> float:
    """``tdistribution_quant``: ROOT's name for ``tdistribution_cdf``."""
    return tdistribution_cdf(x, r, x0)


def uniform_prob(x: float, a: float, b: float, x0: float = 0.0) -> float:
    """``uniform_prob``: ROOT's name for ``uniform_cdf_c``."""
    return uniform_cdf_c(x, a, b, x0)


def uniform_quant(x: float, a: float, b: float, x0: float = 0.0) -> float:
    """``uniform_quant``: ROOT's name for ``uniform_cdf``."""
    return uniform_cdf(x, a, b, x0)


def uniform_quantile(z: float, a: float, b: float) -> float:
    """``uniform_quantile``: ``b z + a (1 - z)``, ROOT's linear form."""
    return b * z + a * (1.0 - z)


def uniform_quantile_c(z: float, a: float, b: float) -> float:
    """``uniform_quantile_c``: the same with the two ends exchanged."""
    return a * z + b * (1.0 - z)


def uniform_prob_inv(x: float, a: float, b: float) -> float:
    """``uniform_prob_inv``: ROOT's name for ``uniform_quantile_c``."""
    return uniform_quantile_c(x, a, b)


def uniform_quant_inv(x: float, a: float, b: float) -> float:
    """``uniform_quant_inv``: ROOT's name for ``uniform_quantile``."""
    return uniform_quantile(x, a, b)


# -- the Landau family and the two remaining densities ------------------------------------


def landau_cdf(x: float, xi: float = 1.0, x0: float = 0.0) -> float:
    """``landau_cdf``: the Landau lower tail, which is ``TMath::LandauI`` scaled."""
    return special_vavilov.landau_cdf(x, xi, x0)


def landau_cdf_c(x: float, xi: float = 1.0, x0: float = 0.0) -> float:
    """``landau_cdf_c``: the upper tail, one less the lower."""
    return special_vavilov.landau_cdf_c(x, xi, x0)


def landau_quantile(z: float, xi: float = 1.0) -> float:
    """``landau_quantile``: CERNLIB's ``ranlan`` table and its two closed forms."""
    return special_vavilov.landau_quantile(z, xi)


def landau_quantile_c(z: float, xi: float = 1.0) -> float:
    """``landau_quantile_c``: the lower tail's quantile at ``1 - z``."""
    return special_vavilov.landau_quantile_c(z, xi)


def landau_xm1(x: float, xi: float = 1.0, x0: float = 0.0) -> float:
    """``landau_xm1``: the first moment of the Landau density, CERNLIB's ``XM1LAN``."""
    return special_vavilov.landau_xm1(x, xi, x0)


def landau_xm2(x: float, xi: float = 1.0, x0: float = 0.0) -> float:
    """``landau_xm2``: the second moment, CERNLIB's ``XM2LAN``."""
    return special_vavilov.landau_xm2(x, xi, x0)


def negative_binomial_pdf(k: int, p: float, n: float) -> float:
    """``negative_binomial_pdf``: ROOT's gamma-function form of the density."""
    if n < 0.0 or p < 0.0 or p > 1.0:
        return 0.0
    coefficient = lgamma(k + n) - lgamma(k + 1.0) - lgamma(n)
    return math.exp(coefficient + n * math.log(p) + k * math.log1p(-p))


def negative_binomial_cdf(k: int, p: float, n: float) -> float:
    """``negative_binomial_cdf``: the incomplete beta at ``p``, as ROOT relates the two."""
    if n < 0.0 or p < 0.0 or p > 1.0:
        return 0.0
    return beta_cdf(p, n, k + 1.0)


def negative_binomial_cdf_c(k: int, p: float, n: float) -> float:
    """``negative_binomial_cdf_c``: the same relation's upper tail."""
    if n < 0.0 or p < 0.0 or p > 1.0:
        return 0.0
    return beta_cdf_c(p, n, k + 1.0)


def bigaussian_pdf(
    x: float,
    y: float,
    sigmax: float = 1.0,
    sigmay: float = 1.0,
    rho: float = 0.0,
    x0: float = 0.0,
    y0: float = 0.0,
) -> float:
    """``bigaussian_pdf``: the two-dimensional Gaussian of the given widths and correlation."""
    u, v = (x - x0) / sigmax, (y - y0) / sigmay
    c = 1.0 - rho * rho
    z = u * u - 2.0 * rho * u * v + v * v
    return 1.0 / (2 * math.pi * sigmax * sigmay * math.sqrt(c)) * math.exp(-z / (2.0 * c))


def crystalball_integral(x: float, alpha: float, n: float, sigma: float, x0: float = 0.0) -> float:
    """``crystalball_integral``: ROOT's closed form of the Crystal Ball's integral.

    Left of the power-law tail the integral is the analytic primitive of ``(B - z)**-n``; right
    of it, the Gaussian's own ``erf`` term times the constant ROOT normalises with. ``n`` near
    one needs the logarithmic primitive, which ROOT selects by comparing ``n`` with one, and a
    zero ``alpha`` is where ROOT prints an error and answers nothing - the value it returns.
    """
    if sigma == 0.0:
        return 0.0
    if alpha == 0.0:
        return 0.0
    z = (x - x0) / sigma
    if alpha < 0.0:
        z = -z
    magnitude = abs(alpha)
    if z > -magnitude:
        return sigma * _upper_gaussian(z) * math.sqrt(2 * math.pi)
    edge = (n / magnitude) * math.exp(-0.5 * alpha * alpha)
    gaussian = math.sqrt(math.pi / 2.0) * (1.0 + erf(magnitude / math.sqrt(2.0)))
    return sigma * (gaussian + _crystalball_tail(z, alpha, n, magnitude, edge))


def _crystalball_tail(z: float, alpha: float, n: float, magnitude: float, edge: float) -> float:
    """The power-law side of the integral, in ROOT's two forms."""
    r = n / magnitude
    base = r - magnitude
    if abs(n - 1.0) < 1.0e-5:
        log_base, log_r = math.log(base - z), math.log(r)
        return float(
            edge
            * r ** (n - 1.0)
            * (log_base - log_r + 0.5 * (1.0 - n) * (log_base * log_base - log_r * log_r))
        )
    return float(edge * (1.0 - (r / (base - z)) ** (n - 1.0)) / (n - 1.0))


def _upper_gaussian(z: float) -> float:
    """``gaussian_cdf_c(z, 1)``: the chance a unit normal exceeds ``z``, ROOT's erfc form."""
    scaled = z / math.sqrt(2.0)
    upper = 0.5 * erfc(scaled) if scaled > 1.0 else 0.5 * (1.0 - erf(scaled))
    return float(upper)


# -- the MathMore special functions -----------------------------------------------------------
#
# ROOT's ``SpecFuncMathMore.h`` forwards each of these to GSL; the algorithms live in
# ``xrdroot.special_more`` and are pinned against the oracle there. This block is the name.


def airy_Ai(x: float) -> float:
    """``airy_Ai``: the Airy function ``Ai(x)``."""
    return special_more.airy_Ai(x)


def airy_Bi(x: float) -> float:
    """``airy_Bi``: the Airy function ``Bi(x)``."""
    return special_more.airy_Bi(x)


def airy_Ai_deriv(x: float) -> float:
    """``airy_Ai_deriv``: ``Ai'(x)``."""
    return special_more.airy_Ai_deriv(x)


def airy_Bi_deriv(x: float) -> float:
    """``airy_Bi_deriv``: ``Bi'(x)``."""
    return special_more.airy_Bi_deriv(x)


def airy_zero_Ai(n: int) -> float:
    """``airy_zero_Ai``: the ``n``-th zero of ``Ai``."""
    return special_more.airy_zero_Ai(n)


def airy_zero_Bi(n: int) -> float:
    """``airy_zero_Bi``: the ``n``-th zero of ``Bi``."""
    return special_more.airy_zero_Bi(n)


def airy_zero_Ai_deriv(n: int) -> float:
    """``airy_zero_Ai_deriv``: the ``n``-th zero of ``Ai'``."""
    return special_more.airy_zero_Ai_deriv(n)


def airy_zero_Bi_deriv(n: int) -> float:
    """``airy_zero_Bi_deriv``: the ``n``-th zero of ``Bi'``."""
    return special_more.airy_zero_Bi_deriv(n)


def assoc_laguerre(n: int, m: int, x: float) -> float:
    """``assoc_laguerre``: ``L_n**m(x)``."""
    return special_more.assoc_laguerre(n, m, x)


def laguerre(n: int, x: float) -> float:
    """``laguerre``: ``L_n(x)``."""
    return special_more.laguerre(n, x)


def comp_ellint_1(k: float) -> float:
    """``comp_ellint_1``: the complete elliptic integral ``K(k)``."""
    return special_more.comp_ellint_1(k)


def comp_ellint_2(k: float) -> float:
    """``comp_ellint_2``: the complete elliptic integral ``E(k)``."""
    return special_more.comp_ellint_2(k)


def comp_ellint_3(n: float, k: float) -> float:
    """``comp_ellint_3``: the complete integral of the third kind, ``Pi(n, k)``."""
    return special_more.comp_ellint_3(n, k)


def conf_hyperg(a: float, c: float, x: float) -> float:
    """``conf_hyperg``: the confluent hypergeometric ``M(a, c, x)``."""
    return special_more.conf_hyperg(a, c, x)


def hyperg(a: float, b: float, c: float, x: float) -> float:
    """``hyperg``: the hypergeometric ``2F1(a, b, c, x)``."""
    return special_more.hyperg(a, b, c, x)


def cyl_neumann(nu: float, x: float) -> float:
    """``cyl_neumann``: ``Y_nu(x)`` for a whole or half order."""
    return special_more.cyl_neumann(nu, x)


def sph_neumann(n: int, x: float) -> float:
    """``sph_neumann``: the spherical ``y_n(x)``."""
    return special_more.sph_neumann(n, x)


def expint(x: float) -> float:
    """``expint``: ROOT's ``Ei(x)``, the exponential integral."""
    return special_more.expint(x)


def expint_n(n: int, x: float) -> float:
    """``expint_n``: ``E_n(x)``, the exponential integral of order ``n``."""
    return special_more.expint_n(n, x)


def lambert_W0(x: float) -> float:
    """``lambert_W0``: the principal branch of Lambert's ``W``."""
    return special_more.lambert_W0(x)


def lambert_Wm1(x: float) -> float:
    """``lambert_Wm1``: Lambert's ``W`` on the branch below ``-1``."""
    return special_more.lambert_Wm1(x)


def riemann_zeta(s: float) -> float:
    """``riemann_zeta``: the Riemann zeta function."""
    return special_more.riemann_zeta(s)


def ellint_1(k: float, phi: float) -> float:
    """``ellint_1(k, phi)``: ``F(phi, k)`` - ROOT's modulus-first argument order."""
    return special_more.ellint_1(k, phi)


def ellint_2(k: float, phi: float) -> float:
    """``ellint_2(k, phi)``: ``E(phi, k)``, modulus first."""
    return special_more.ellint_2(k, phi)


def ellint_3(n: float, k: float, phi: float) -> float:
    """``ellint_3(n, k, phi)``: ``Pi(phi, n, k)``, characteristic first."""
    return special_more.ellint_3(n, k, phi)


def conf_hypergU(a: float, b: float, z: float) -> float:
    """``conf_hypergU``: Kummer's confluent hypergeometric function of the second kind."""
    return special_more.conf_hypergU(a, b, z)


def wigner_3j(
    two_ja: int, two_jb: int, two_jc: int, two_ma: int, two_mb: int, two_mc: int
) -> float:
    """``wigner_3j``: the Wigner symbol, every argument twice ``j`` as GSL takes it."""
    return special_more.wigner_3j(two_ja, two_jb, two_jc, two_ma, two_mb, two_mc)


def wigner_6j(
    two_j1: int, two_j2: int, two_j3: int, two_j4: int, two_j5: int, two_j6: int
) -> float:
    """``wigner_6j``: Racah's symbol, every argument twice ``j``."""
    return special_more.wigner_6j(two_j1, two_j2, two_j3, two_j4, two_j5, two_j6)


def wigner_9j(
    two_ja: int,
    two_jb: int,
    two_jc: int,
    two_jd: int,
    two_je: int,
    two_jf: int,
    two_jg: int,
    two_jh: int,
    two_ji: int,
) -> float:
    """``wigner_9j``: the nine-symbol, every argument twice ``j``."""
    return special_more.wigner_9j(
        two_ja, two_jb, two_jc, two_jd, two_je, two_jf, two_jg, two_jh, two_ji
    )
