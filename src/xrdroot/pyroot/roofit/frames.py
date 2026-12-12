"""What RooFit's frame writer asks for: the bytes of a thing of ROOT's that a frame draws."""

from __future__ import annotations

from typing import Any

from ...writer import embedded_payload
from ..graphics.padfile import drawn_entry

#: Where a pave is in the pad, which ``TPave`` works out from its corners when it is first
#: painted - so a pave written before that, as ``fInit`` says, has nought for each.
FRACTIONS = ("fX1NDC", "fY1NDC", "fX2NDC", "fY2NDC")


def drawn_record(obj: Any) -> tuple[str, bytes, tuple[str, ...]]:
    """A histogram, a graph, a pave or a shape as it stands inside another record: its class,
    its bytes, and the classes the file is to describe for it."""
    made = drawn_entry(obj)
    if getattr(made, "members", {}).get("fInit") == 0:
        made.members.update(dict.fromkeys(FRACTIONS, 0.0))
    return embedded_payload(made)
