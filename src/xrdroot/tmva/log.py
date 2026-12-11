"""Compatibility alias to standalone ``pytmva.log``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.log import (
    CONFIG as CONFIG,
)
from pytmva.log import (
    DEBUG as DEBUG,
)
from pytmva.log import (
    ERROR as ERROR,
)
from pytmva.log import (
    FATAL as FATAL,
)
from pytmva.log import (
    HEADER as HEADER,
)
from pytmva.log import (
    INFO as INFO,
)
from pytmva.log import (
    VERBOSE as VERBOSE,
)
from pytmva.log import (
    WARNING as WARNING,
)
from pytmva.log import (
    Config as Config,
)
from pytmva.log import (
    Logger as Logger,
)
from pytmva.log import (
    TMVAError as TMVAError,
)
from pytmva.log import (
    color as color,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = [
    "CONFIG",
    "Config",
    "DEBUG",
    "ERROR",
    "FATAL",
    "HEADER",
    "INFO",
    "Logger",
    "TMVAError",
    "VERBOSE",
    "WARNING",
    "color",
]

_sys.modules[__name__] = _importlib.import_module("pytmva.log")
