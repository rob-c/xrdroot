"""The special functions a fit is written in, the way ROOT's C++ computes them.

The implementation is the `pymaths` project (`pymaths.shapes`): the Landau, Gaussian, Breit-
Wigner, Crystal Ball and Chebyshev shapes ROOT's ``TMath`` and ``ROOT::Math`` name.

Each name is read off the project's module and assigned here, so a re-export is
exact - the object a caller here had is the object the project has - and the alias
at the end makes them one module, so a patch made through either name is seen.
"""

from __future__ import annotations

from pymaths import shapes as _engine
from pymaths.shapes import (
    GAUS_CUT as GAUS_CUT,
)
from pymaths.shapes import (
    GAUS_ZERO_WIDTH as GAUS_ZERO_WIDTH,
)
from pymaths.shapes import (
    LANDAU_A1 as LANDAU_A1,
)
from pymaths.shapes import (
    LANDAU_A2 as LANDAU_A2,
)
from pymaths.shapes import (
    LANDAU_EDGES as LANDAU_EDGES,
)
from pymaths.shapes import (
    LANDAU_P as LANDAU_P,
)
from pymaths.shapes import (
    LANDAU_Q as LANDAU_Q,
)
from pymaths.shapes import (
    SQRT_TWO_PI as SQRT_TWO_PI,
)
from pymaths.shapes import (
    _erf as _erf,
)
from pymaths.shapes import (
    _horner as _horner,
)
from pymaths.shapes import (
    _landau_left as _landau_left,
)
from pymaths.shapes import (
    _landau_right as _landau_right,
)
from pymaths.shapes import (
    _ratio as _ratio,
)
from pymaths.shapes import (
    bigaussian_pdf as bigaussian_pdf,
)
from pymaths.shapes import (
    breit_wigner as breit_wigner,
)
from pymaths.shapes import (
    breitwigner_pdf as breitwigner_pdf,
)
from pymaths.shapes import (
    chebyshev as chebyshev,
)
from pymaths.shapes import (
    crystalball_function as crystalball_function,
)
from pymaths.shapes import (
    crystalball_pdf as crystalball_pdf,
)
from pymaths.shapes import (
    gaus as gaus,
)
from pymaths.shapes import (
    gaussian_pdf as gaussian_pdf,
)
from pymaths.shapes import (
    landau as landau,
)
from pymaths.shapes import (
    landau_pdf as landau_pdf,
)

__all__ = [
    "GAUS_CUT",
    "GAUS_ZERO_WIDTH",
    "LANDAU_A1",
    "LANDAU_A2",
    "LANDAU_EDGES",
    "LANDAU_P",
    "LANDAU_Q",
    "SQRT_TWO_PI",
    "bigaussian_pdf",
    "breit_wigner",
    "breitwigner_pdf",
    "chebyshev",
    "crystalball_function",
    "crystalball_pdf",
    "gaus",
    "gaussian_pdf",
    "landau",
    "landau_pdf",
]

import sys as _sys

_sys.modules[__name__] = _engine
