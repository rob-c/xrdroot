"""What an object the caller holds whole has to answer, for a name to walk into it.

An expression may name a member of an object it does not read column by column -
``evt.fNtrack``, ``fH.GetXaxis().GetXmax()`` - and where those members come from
is the caller's business: the engine only asks whether a name is one, and how
many dimensions it has. A caller passes any object that has these four, which is
what makes this a protocol and not a base class.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol

__all__ = ["Whole"]


class Whole(Protocol):
    """The members of the objects a caller's columns hold whole."""

    #: How many dimensions each member has, by the name it is written by.
    dims: Mapping[str, int]

    def member(self, parts: Sequence[str]) -> str | None:
        """The member ``parts`` spells, if the objects have one."""

    def owner(self, parts: Sequence[str]) -> str | None:
        """The object ``parts`` leads into, whether or not it has the last name."""

    def tested(self, parts: Sequence[str]) -> str | None:
        """The column a bit test of an object is read from, if the call is one."""
