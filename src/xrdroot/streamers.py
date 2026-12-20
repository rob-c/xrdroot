"""``TStreamerInfo`` reader and reconciler backed by standalone ``pyrootfile.streamers``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrootfile.errors import use_error_types as _use_error_types
from pyrootfile.streamers import (
    FULL,
    LAST_SOURCE,
    Described,
    Member,
    read_element,
    read_info,
    read_infos,
    read_layouts,
    read_rules,
    read_streamers,
    reconcile,
)

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "FULL",
    "LAST_SOURCE",
    "Described",
    "Member",
    "read_element",
    "read_info",
    "read_infos",
    "read_layouts",
    "read_rules",
    "read_streamers",
    "reconcile",
]

_sys.modules[__name__] = _importlib.import_module("pyrootfile.streamers")
