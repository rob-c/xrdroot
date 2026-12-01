"""Jagged rows - varying-length collections as arrays - as :mod:`pyntuple` keeps them.

The class lives in :mod:`pyntuple`, beneath this library, so that a reader
with nothing else attached has the same rows this one does; this module is
the door to it, and the identity holds:
``xrdroot.tree.Jagged is pyntuple.jagged.Jagged``.
"""

from __future__ import annotations

from pyntuple.jagged import Jagged
from pyntuple.jagged import _bounds as _bounds
from pyntuple.jagged import concatenate as concatenate
from pyntuple.jagged import scattered as scattered
from pyntuple.jagged import take as take

__all__ = ["Jagged", "concatenate", "scattered", "take"]
