"""The statistical tails and the special functions GSL adds: two modules, nothing else needed.

:mod:`~pymaths.tails` is the chi-square tail ROOT's ``TMath::Prob`` computes, its quantile
(the AS 91 algorithm), the Kolmogorov distribution to the precision ``TMath::KolmogorovProb``
works to, the incomplete gamma functions they are built on, and the running-median smoother
that CERN-ROOT's spectrum code leans on.

:mod:`~pymaths.special` is what GSL gives ROOT's ``libMathMore``: the complete and incomplete
elliptic integrals, the exponential integral, Riemann's zeta and Lambert's W - each computed
here from its own definition rather than from a library, and each checked against the number
ROOT prints for it.

    >>> from pymaths import prob, chisquare_quantile, riemann_zeta
    >>> round(prob(3.841458820694124, 1), 3)          # the 95 % point of a chi-square
    0.05
    >>> round(riemann_zeta(2), 9)
    1.644934067

Everything is a Python ``float`` or a NumPy array of them; there is no state, no global and no
dependency past NumPy.

## The names

``prob`` and ``chisquare_quantile`` are ROOT's spellings of two standard functions - the
chi-square survival function and its inverse - so they are kept and documented here rather
than renamed: a reader coming from ROOT looks for them. ``chisquare_prob`` aliases ``prob``
for a reader coming from anywhere else.
"""

from __future__ import annotations

from . import (
    bessel as bessel,
)
from . import (
    beta as beta,
)
from . import (
    densities as densities,
)
from . import (
    distributions as distributions,
)
from . import (
    legendres as legendres,
)
from . import (
    rootmath as rootmath,
)
from . import (
    shapes as shapes,
)
from . import (
    special as special,
)
from . import (
    tails as tails,
)
from .beta import beta_quantile as beta_quantile
from .beta import regularized_beta as regularized_beta
from .special import (
    comp_ellint_1 as comp_ellint_1,
)
from .special import (
    comp_ellint_2 as comp_ellint_2,
)
from .special import (
    ellint_1 as ellint_1,
)
from .special import (
    ellint_2 as ellint_2,
)
from .special import (
    expint as expint,
)
from .special import (
    lambert_W0 as lambert_W0,
)
from .special import (
    riemann_zeta as riemann_zeta,
)
from .tails import (
    chisquare_quantile as chisquare_quantile,
)
from .tails import (
    incomplete_gamma as incomplete_gamma,
)
from .tails import (
    incomplete_gamma_c as incomplete_gamma_c,
)
from .tails import (
    kolmogorov_prob as kolmogorov_prob,
)
from .tails import (
    log_gamma as log_gamma,
)
from .tails import (
    nint as nint,
)
from .tails import (
    prob as prob,
)
from .tails import (
    smooth_array as smooth_array,
)

#: ``prob`` under the name the function is known by outside ROOT: the chi-square tail, ``P(X > x)``.
chisquare_prob = prob

__all__ = [
    "bessel",
    "beta",
    "beta_quantile",
    "chisquare_prob",
    "chisquare_quantile",
    "comp_ellint_1",
    "comp_ellint_2",
    "densities",
    "distributions",
    "ellint_1",
    "ellint_2",
    "expint",
    "incomplete_gamma",
    "incomplete_gamma_c",
    "kolmogorov_prob",
    "lambert_W0",
    "legendres",
    "log_gamma",
    "nint",
    "prob",
    "regularized_beta",
    "riemann_zeta",
    "rootmath",
    "shapes",
    "smooth_array",
    "special",
    "tails",
]
