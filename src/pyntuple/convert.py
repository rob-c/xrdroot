"""Columns handed over to the rest of scientific Python, in the shape each wants.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from importlib import import_module as _import_module

_engine = _import_module("pyrntuple.convert")
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    CONVERTERS as CONVERTERS,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    LIBRARIES as LIBRARIES,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    PACKAGES as PACKAGES,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    Jagged as Jagged,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _arrow as _arrow,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _awkward as _awkward,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _jagged as _jagged,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _module as _module,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _numpy as _numpy,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _pandas as _pandas,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _polars as _polars,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _to_arrow as _to_arrow,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _to_awkward as _to_awkward,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _to_pandas as _to_pandas,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _to_torch as _to_torch,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    _torch as _torch,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    arrow_list as arrow_list,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    awkward_list as awkward_list,
)
from pyrntuple.convert import (  # noqa: E402 - after the engine is bound
    convert as convert,
)

__all__ = [
    "CONVERTERS",
    "Jagged",
    "LIBRARIES",
    "PACKAGES",
    "arrow_list",
    "awkward_list",
    "convert",
]

import sys as _sys  # noqa: E402 - after the engine is bound

_sys.modules[__name__] = _engine
