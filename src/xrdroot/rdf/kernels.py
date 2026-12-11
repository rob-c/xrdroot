"""Compatibility alias to standalone ``pyrdf.engine.kernels``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.kernels import _table as _table
from pyrdf.engine.kernels import (
    arg_extreme as arg_extreme,
)
from pyrdf.engine.kernels import (
    argsorted as argsorted,
)
from pyrdf.engine.kernels import (
    cartesian as cartesian,
)
from pyrdf.engine.kernels import (
    combinations as combinations,
)
from pyrdf.engine.kernels import (
    compact as compact,
)
from pyrdf.engine.kernels import (
    concatenated as concatenated,
)
from pyrdf.engine.kernels import (
    counting as counting,
)
from pyrdf.engine.kernels import (
    delta_phi as delta_phi,
)
from pyrdf.engine.kernels import (
    dropped as dropped,
)
from pyrdf.engine.kernels import (
    first_n as first_n,
)
from pyrdf.engine.kernels import (
    invariant_mass as invariant_mass,
)
from pyrdf.engine.kernels import (
    masked as masked,
)
from pyrdf.engine.kernels import (
    means as means,
)
from pyrdf.engine.kernels import (
    nonzero as nonzero,
)
from pyrdf.engine.kernels import (
    offsets_of as offsets_of,
)
from pyrdf.engine.kernels import (
    pair_masses as pair_masses,
)
from pyrdf.engine.kernels import (
    positions as positions,
)
from pyrdf.engine.kernels import (
    reduced as reduced,
)
from pyrdf.engine.kernels import (
    reversed_index as reversed_index,
)
from pyrdf.engine.kernels import (
    rows_of as rows_of,
)
from pyrdf.engine.kernels import (
    summed as summed,
)
from pyrdf.engine.kernels import (
    taken as taken,
)
from pyrdf.engine.kernels import (
    variances as variances,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = [
    "arg_extreme",
    "argsorted",
    "cartesian",
    "combinations",
    "compact",
    "concatenated",
    "counting",
    "delta_phi",
    "dropped",
    "first_n",
    "invariant_mass",
    "masked",
    "means",
    "nonzero",
    "offsets_of",
    "pair_masses",
    "positions",
    "reduced",
    "reversed_index",
    "rows_of",
    "summed",
    "taken",
    "variances",
]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.kernels")
