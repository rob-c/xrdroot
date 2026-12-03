"""``TMath``'s densities and distribution functions, element by element, as a formula calls them.

The implementation is the `pymaths` project (`pymaths.densities`): the binomial, Poisson,
multinomial and Chebyshev-Bessel densities.

Each name is read off the project's module and assigned here, so a re-export is
exact - the object a caller here had is the object the project has - and the alias
at the end makes them one module, so a patch made through either name is seen.
"""

from __future__ import annotations

from pymaths import densities as _engine
from pymaths.densities import (
    _crystalball as _crystalball,
)
from pymaths.densities import (
    _crystalball_left as _crystalball_left,
)
from pymaths.densities import (
    _each as _each,
)
from pymaths.densities import (
    _erf as _erf,
)
from pymaths.densities import (
    _power_tail as _power_tail,
)
from pymaths.densities import (
    beta_dist as beta_dist,
)
from pymaths.densities import (
    beta_dist_i as beta_dist_i,
)
from pymaths.densities import (
    breit_wigner_relativistic as breit_wigner_relativistic,
)
from pymaths.densities import (
    crystalball_cdf as crystalball_cdf,
)
from pymaths.densities import (
    crystalball_cdf_c as crystalball_cdf_c,
)
from pymaths.densities import (
    f_dist as f_dist,
)
from pymaths.densities import (
    f_dist_i as f_dist_i,
)
from pymaths.densities import (
    gamma_dist as gamma_dist,
)
from pymaths.densities import (
    laplace_dist as laplace_dist,
)
from pymaths.densities import (
    laplace_dist_i as laplace_dist_i,
)
from pymaths.densities import (
    log_normal as log_normal,
)
from pymaths.densities import (
    student as student,
)
from pymaths.densities import (
    student_i as student_i,
)

__all__ = [
    "beta_dist",
    "beta_dist_i",
    "breit_wigner_relativistic",
    "crystalball_cdf",
    "crystalball_cdf_c",
    "f_dist",
    "f_dist_i",
    "gamma_dist",
    "laplace_dist",
    "laplace_dist_i",
    "log_normal",
    "student",
    "student_i",
]

import sys as _sys

_sys.modules[__name__] = _engine
