"""Compatibility shim backed by standalone ``pyroofit.pdfs.lagrangian``.

The package stays itself, rather than standing for the engine's: its modules would otherwise be
looked for in the engine's directory, and be loaded a second time under these names.
"""

from __future__ import annotations

from pyroofit.pdfs.lagrangian import (
    RooLagrangianMorphFunc,
)

__all__ = [
    "RooLagrangianMorphFunc",
]
