"""How many times the geometry has changed, so that what is worked out from it is done again.

The navigator goes about a copy of the geometry laid out for going about it. Whatever may
move a volume - a daughter added, a matrix in use changed, a solid replaced - counts one
change here, and a copy made at an earlier count is made anew when it is next wanted.
"""

from __future__ import annotations

__all__ = ["changed", "changes"]

_COUNT = [0]


def changed() -> None:
    """Something a navigator depends on is not what it was."""
    _COUNT[0] += 1


def changes() -> int:
    return _COUNT[0]
