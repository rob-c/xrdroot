"""``TSpectrumTransform``'s ``Transform``, ``FilterZonal`` and ``Enhance``, as ROOT does them.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import transform as _engine
from pyspectrum.transform import (
    COS as COS,
)
from pyspectrum.transform import (
    COS_MIXED as COS_MIXED,
)
from pyspectrum.transform import (
    COS_WALSH as COS_WALSH,
)
from pyspectrum.transform import (
    FORWARD as FORWARD,
)
from pyspectrum.transform import (
    FOURIER as FOURIER,
)
from pyspectrum.transform import (
    FOURIER_MIXED as FOURIER_MIXED,
)
from pyspectrum.transform import (
    HAAR as HAAR,
)
from pyspectrum.transform import (
    HARTLEY as HARTLEY,
)
from pyspectrum.transform import (
    INVERSE as INVERSE,
)
from pyspectrum.transform import (
    PI as PI,
)
from pyspectrum.transform import (
    PLAIN_MIXED as PLAIN_MIXED,
)
from pyspectrum.transform import (
    SIN as SIN,
)
from pyspectrum.transform import (
    SIN_HAAR as SIN_HAAR,
)
from pyspectrum.transform import (
    SQRT2 as SQRT2,
)
from pyspectrum.transform import (
    WALSH as WALSH,
)
from pyspectrum.transform import (
    Settings as Settings,
)
from pyspectrum.transform import (
    _begin as _begin,
)
from pyspectrum.transform import (
    _coefficients as _coefficients,
)
from pyspectrum.transform import (
    _grown as _grown,
)
from pyspectrum.transform import (
    _load_coefficients as _load_coefficients,
)
from pyspectrum.transform import (
    _mirror_back as _mirror_back,
)
from pyspectrum.transform import (
    _mixed_forward as _mixed_forward,
)
from pyspectrum.transform import (
    _mixed_inverse as _mixed_inverse,
)
from pyspectrum.transform import (
    _modified as _modified,
)
from pyspectrum.transform import (
    _reweighted as _reweighted,
)
from pyspectrum.transform import (
    _sum as _sum,
)
from pyspectrum.transform import (
    bit_reverse as bit_reverse,
)
from pyspectrum.transform import (
    bit_reverse_haar as bit_reverse_haar,
)
from pyspectrum.transform import (
    correct_cos as correct_cos,
)
from pyspectrum.transform import (
    correct_sin as correct_sin,
)
from pyspectrum.transform import (
    cos_forward as cos_forward,
)
from pyspectrum.transform import (
    cos_inverse as cos_inverse,
)
from pyspectrum.transform import (
    dataclass as dataclass,
)
from pyspectrum.transform import (
    deal as deal,
)
from pyspectrum.transform import (
    enhance as enhance,
)
from pyspectrum.transform import (
    filter_zonal as filter_zonal,
)
from pyspectrum.transform import (
    forward as forward,
)
from pyspectrum.transform import (
    fourier as fourier,
)
from pyspectrum.transform import (
    gather as gather,
)
from pyspectrum.transform import (
    general_exe as general_exe,
)
from pyspectrum.transform import (
    general_inv as general_inv,
)
from pyspectrum.transform import (
    haar as haar,
)
from pyspectrum.transform import (
    inverse as inverse,
)
from pyspectrum.transform import (
    load_mirrored as load_mirrored,
)
from pyspectrum.transform import (
    power2 as power2,
)
from pyspectrum.transform import (
    sin_forward as sin_forward,
)
from pyspectrum.transform import (
    sin_inverse as sin_inverse,
)
from pyspectrum.transform import (
    source_length as source_length,
)
from pyspectrum.transform import (
    transform as transform,
)
from pyspectrum.transform import (
    undeal as undeal,
)
from pyspectrum.transform import (
    unfold_cos as unfold_cos,
)
from pyspectrum.transform import (
    unfold_sin as unfold_sin,
)
from pyspectrum.transform import (
    walsh as walsh,
)
from pyspectrum.transform import (
    workspace_length as workspace_length,
)

__all__ = [
    "COS",
    "COS_MIXED",
    "COS_WALSH",
    "FORWARD",
    "FOURIER",
    "FOURIER_MIXED",
    "HAAR",
    "HARTLEY",
    "INVERSE",
    "PI",
    "PLAIN_MIXED",
    "SIN",
    "SIN_HAAR",
    "SQRT2",
    "Settings",
    "WALSH",
    "bit_reverse",
    "bit_reverse_haar",
    "correct_cos",
    "correct_sin",
    "cos_forward",
    "cos_inverse",
    "dataclass",
    "deal",
    "enhance",
    "filter_zonal",
    "forward",
    "fourier",
    "gather",
    "general_exe",
    "general_inv",
    "haar",
    "inverse",
    "load_mirrored",
    "power2",
    "sin_forward",
    "sin_inverse",
    "source_length",
    "transform",
    "undeal",
    "unfold_cos",
    "unfold_sin",
    "walsh",
    "workspace_length",
]

import sys as _sys

_sys.modules[__name__] = _engine
