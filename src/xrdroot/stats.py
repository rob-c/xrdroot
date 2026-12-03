"""The probabilities ROOT's tests hand back: ``TMath::Prob`` and ``TMath::KolmogorovProb``.

The tails are the `pymaths` project's (`pymaths.tails`): ROOT's ``TMath::Prob``, its chi-square
quantile, CERNLIB's Kolmogorov sum and the incomplete gamma they rest on.

Every name is read off the project's module and assigned here, so the object a caller
here had is the object the project has; the alias at the end makes them one module.
"""

from __future__ import annotations

from pymaths import tails as _engine
from pymaths.tails import (
    AS91 as AS91,
)
from pymaths.tails import (
    BIG as BIG,
)
from pymaths.tails import (
    BIGINV as BIGINV,
)
from pymaths.tails import (
    DENOMINATOR as DENOMINATOR,
)
from pymaths.tails import (
    LS2PI as LS2PI,
)
from pymaths.tails import (
    MACHEP as MACHEP,
)
from pymaths.tails import (
    MAXLGM as MAXLGM,
)
from pymaths.tails import (
    MAXLOG as MAXLOG,
)
from pymaths.tails import (
    NUMERATOR as NUMERATOR,
)
from pymaths.tails import (
    ROOT_TWO_PI as ROOT_TWO_PI,
)
from pymaths.tails import (
    STIRLING as STIRLING,
)
from pymaths.tails import (
    TERMS as TERMS,
)
from pymaths.tails import (
    THETA as THETA,
)
from pymaths.tails import (
    _as91_guess as _as91_guess,
)
from pymaths.tails import (
    _as91_high as _as91_high,
)
from pymaths.tails import (
    _as91_start as _as91_start,
)
from pymaths.tails import (
    _as91_step as _as91_step,
)
from pymaths.tails import (
    _continued_fraction as _continued_fraction,
)
from pymaths.tails import (
    _ends_of_three as _ends_of_three,
)
from pymaths.tails import (
    _flat_tops as _flat_tops,
)
from pymaths.tails import (
    _hanned as _hanned,
)
from pymaths.tails import (
    _log_gamma_small as _log_gamma_small,
)
from pymaths.tails import (
    _median as _median,
)
from pymaths.tails import (
    _monic as _monic,
)
from pymaths.tails import (
    _nested as _nested,
)
from pymaths.tails import (
    _poly as _poly,
)
from pymaths.tails import (
    _polynomial as _polynomial,
)
from pymaths.tails import (
    _prefactor as _prefactor,
)
from pymaths.tails import (
    _rounded_off as _rounded_off,
)
from pymaths.tails import (
    _running_medians as _running_medians,
)
from pymaths.tails import (
    _smoothed_once as _smoothed_once,
)
from pymaths.tails import (
    _wilson_hilferty as _wilson_hilferty,
)
from pymaths.tails import (
    chisquare_quantile as chisquare_quantile,
)
from pymaths.tails import (
    incomplete_gamma as incomplete_gamma,
)
from pymaths.tails import (
    incomplete_gamma_c as incomplete_gamma_c,
)
from pymaths.tails import (
    kolmogorov_prob as kolmogorov_prob,
)
from pymaths.tails import (
    log_gamma as log_gamma,
)
from pymaths.tails import (
    nint as nint,
)
from pymaths.tails import (
    prob as prob,
)
from pymaths.tails import (
    smooth_array as smooth_array,
)

__all__ = [
    "AS91",
    "BIG",
    "BIGINV",
    "DENOMINATOR",
    "LS2PI",
    "MACHEP",
    "MAXLGM",
    "MAXLOG",
    "NUMERATOR",
    "ROOT_TWO_PI",
    "STIRLING",
    "TERMS",
    "THETA",
    "chisquare_quantile",
    "incomplete_gamma",
    "incomplete_gamma_c",
    "kolmogorov_prob",
    "log_gamma",
    "nint",
    "prob",
    "smooth_array",
]

import sys as _sys

_sys.modules[__name__] = _engine
