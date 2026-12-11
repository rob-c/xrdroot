"""Compatibility alias to standalone ``pytmva.pdf``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.pdf import (
    PDF as PDF,
)
from pytmva.pdf import (
    PDFSettings as PDFSettings,
)
from pytmva.pdf import (
    pdf_from_xml as pdf_from_xml,
)
from pytmva.pdf import (
    settings as settings,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["PDF", "PDFSettings", "pdf_from_xml", "settings"]

_sys.modules[__name__] = _importlib.import_module("pytmva.pdf")
