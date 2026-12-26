"""RANLUX++ engines: Sibidanov's and ROOT's compatibility variants, from pyrandom.

The arithmetic lives in :mod:`pyrandom`; these are the same engine objects under
the module the rest of xrdroot reaches generators through.
"""

from __future__ import annotations

from pyrandom import Ranluxpp

__all__ = ["Ranluxpp"]
