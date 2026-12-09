"""Compatibility shim backed by standalone ``pyroofit.messages``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.messages import (
    DEBUG,
    ERROR,
    FATAL,
    INFO,
    LEVELS,
    PROGRESS,
    SERVICE,
    TOPICS,
    WARNING,
    RooMsgService,
    StreamConfig,
    log,
    log_plain,
    service,
)

__all__ = [
    "DEBUG",
    "ERROR",
    "FATAL",
    "INFO",
    "LEVELS",
    "PROGRESS",
    "RooMsgService",
    "SERVICE",
    "StreamConfig",
    "TOPICS",
    "WARNING",
    "log",
    "log_plain",
    "service",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.messages")
