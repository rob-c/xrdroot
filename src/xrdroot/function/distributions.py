"""The standard distributions ``TMath`` and ``ROOT::Math`` share: densities, tails and quantiles.

The implementation is the `pymaths` project (`pymaths.distributions`): the cdf, pdf and quantile
of every distribution ROOT's ``ROOT::Math`` carries, on the incomplete gamma and Beta functions.

Each name is read off the project's module and assigned here, so a re-export is
exact - the object a caller here had is the object the project has - and the alias
at the end makes them one module, so a patch made through either name is seen.
"""

from __future__ import annotations

from pymaths import distributions as _engine
from pymaths.distributions import (
    beta_cdf as beta_cdf,
)
from pymaths.distributions import (
    beta_pdf as beta_pdf,
)
from pymaths.distributions import (
    beta_quantile as beta_quantile,
)
from pymaths.distributions import (
    binomial_cdf as binomial_cdf,
)
from pymaths.distributions import (
    binomial_pdf as binomial_pdf,
)
from pymaths.distributions import (
    cauchy_cdf as cauchy_cdf,
)
from pymaths.distributions import (
    cauchy_pdf as cauchy_pdf,
)
from pymaths.distributions import (
    chi2_cdf as chi2_cdf,
)
from pymaths.distributions import (
    chi2_quantile as chi2_quantile,
)
from pymaths.distributions import (
    exponential_cdf as exponential_cdf,
)
from pymaths.distributions import (
    f_cdf as f_cdf,
)
from pymaths.distributions import (
    f_pdf as f_pdf,
)
from pymaths.distributions import (
    f_quantile as f_quantile,
)
from pymaths.distributions import (
    gamma_pdf as gamma_pdf,
)
from pymaths.distributions import (
    incomplete_gamma as incomplete_gamma,
)
from pymaths.distributions import (
    incomplete_gamma_c as incomplete_gamma_c,
)
from pymaths.distributions import (
    invert as invert,
)
from pymaths.distributions import (
    lognormal_cdf as lognormal_cdf,
)
from pymaths.distributions import (
    lognormal_pdf as lognormal_pdf,
)
from pymaths.distributions import (
    normal_cdf as normal_cdf,
)
from pymaths.distributions import (
    normal_quantile as normal_quantile,
)
from pymaths.distributions import (
    poisson_cdf as poisson_cdf,
)
from pymaths.distributions import (
    poisson_pdf as poisson_pdf,
)
from pymaths.distributions import (
    regularized_beta as regularized_beta,
)
from pymaths.distributions import (
    student_cdf as student_cdf,
)
from pymaths.distributions import (
    student_pdf as student_pdf,
)
from pymaths.distributions import (
    student_quantile as student_quantile,
)

__all__ = [
    "beta_cdf",
    "beta_pdf",
    "beta_quantile",
    "binomial_cdf",
    "binomial_pdf",
    "cauchy_cdf",
    "cauchy_pdf",
    "chi2_cdf",
    "chi2_quantile",
    "exponential_cdf",
    "f_cdf",
    "f_pdf",
    "f_quantile",
    "gamma_pdf",
    "incomplete_gamma",
    "incomplete_gamma_c",
    "invert",
    "lognormal_cdf",
    "lognormal_pdf",
    "normal_cdf",
    "normal_quantile",
    "poisson_cdf",
    "poisson_pdf",
    "regularized_beta",
    "student_cdf",
    "student_pdf",
    "student_quantile",
]

import sys as _sys

_sys.modules[__name__] = _engine
