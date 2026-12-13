"""Compatibility shim backed by standalone ``pyroofit.hs3``.

The package stays itself, rather than standing for the engine's: its modules would otherwise be
looked for in the engine's directory, and be loaded a second time under these names.
"""

from __future__ import annotations

from pyroofit.hs3 import (
    JSONIO,
    DependencyMissingError,
    Exporter,
    ExportKeys,
    Importer,
    ImportExpression,
    RooJSONFactoryWSTool,
)

__all__ = [
    "DependencyMissingError",
    "ExportKeys",
    "Exporter",
    "ImportExpression",
    "Importer",
    "JSONIO",
    "RooJSONFactoryWSTool",
]
