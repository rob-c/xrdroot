"""A pad added to an animated GIF: what ``Print("name.gif+")`` and its longer endings do.

Each picture printed to a name ending ``.gif+`` is one more frame at the end of ``name.gif``,
which is made by the first. What follows the ``+`` says how long the frame is shown, in
hundredths of a second, and on the last frame whether the whole is shown again:

=================  =====================  =========================
the name's ending  this frame is shown    and the animation
=================  =====================  =========================
``.gif+``          for no time            plays once
``.gif+NN``        NN hundredths          plays once
``.gif++``         for no time            repeats for ever
``.gif++NN``       NN hundredths          repeats NN times
``.gif++NN++``     NN hundredths          repeats for ever
``.gif+NN++RR``    NN hundredths          repeats RR times
=================  =====================  =========================

A frame is added to the bytes already there rather than the file being made again of all its
frames, which an animation of hundreds would be slow at and which would pick the colours of
each frame afresh every time.
"""

from __future__ import annotations

import io
import re
import struct
from pathlib import Path
from typing import Any, NamedTuple

from ..core.messages import message

__all__ = ["Asked", "asked", "append"]

#: Each ending ROOT reads after ``.gif+``, and what its numbers are: the delay and the
#: repeats, as ``WriteImage`` takes them - 0 repeats being for ever.
ENDINGS = (
    (re.compile(r"(?P<delay>\d*)$"), False),
    (re.compile(r"\+(?P<delay>\d*)$"), True),
    (re.compile(r"\+(?P<delay>\d+)(?P<repeats>)\+\+$"), True),
    (re.compile(r"(?P<delay>\d+)\+\+(?P<repeats>\d+)$"), True),
)
#: The bytes a GIF starts with before its colours: its signature and its screen.
HEAD = 13
#: A graphic control block, which says how long the frame after it is shown.
CONTROL = 8
#: The block that says how often an animation is repeated, up to the number of times.
LOOP = b"\x21\xff\x0bNETSCAPE2.0\x03\x01"


class Asked(NamedTuple):
    """The file a name ending in ``.gif+`` adds to, how long the frame is shown, in
    hundredths of a second, and how often the whole is repeated - ``None`` for never again."""

    name: str
    delay: int
    repeats: int | None


def asked(filename: str) -> Asked | None:
    """What a name asks for, when it asks for a frame of an animation; ``None`` for any other,
    and for an ending ROOT does not read, which is said in ROOT's words."""
    name, plus, ending = filename.partition(".gif+")
    if not plus:
        return None
    for pattern, looping in ENDINGS:
        found = pattern.match(ending)
        if found is not None:
            delay = int(found["delay"] or 0)
            given = found.groupdict().get("repeats")
            repeats = delay if given is None else int(given or 0)
            return Asked(f"{name}.gif", delay, repeats if looping else None)
    message("Error", "TASImage::WriteImage", "gif suffix %s not yet supported", ending)
    return Asked("", 0, None)


def append(picture: Any, wanted: Asked) -> None:
    """``picture``, a Pillow image, as one more frame at the end of the file asked for."""
    path = Path(wanted.name)
    head, frame = _frame(picture, wanted.delay)
    held = path.read_bytes()[:-1] if path.exists() else head
    if wanted.repeats is not None and LOOP not in held:
        at = HEAD + _table_size(held[10])
        held = held[:at] + LOOP + struct.pack("<H", wanted.repeats) + b"\0" + held[at:]
    path.write_bytes(held + frame + b";")


def _table_size(flags: int) -> int:
    """How many bytes of colours follow the block these flags are of."""
    return 3 << ((flags & 7) + 1) if flags & 0x80 else 0


def _frame(picture: Any, delay: int) -> tuple[bytes, bytes]:
    """A new GIF's head, with no colours of its own, and the frame carrying its own colours:
    Pillow's GIF of the one picture, its table moved from the file's head to the frame."""
    written = io.BytesIO()
    picture.convert("RGB").quantize(256).save(written, format="GIF")
    made = written.getvalue()
    flags = made[10]
    colours = made[HEAD : HEAD + _table_size(flags)]
    body = made[made.index(b",", HEAD + len(colours)) : -1]
    control = b"\x21\xf9\x04\0" + struct.pack("<H", delay) + b"\0\0"
    placed = control + body[:9] + bytes([0x80 | (flags & 7)]) + colours + body[10:]
    return b"GIF89a" + made[6:10] + bytes([flags & 0x70, 0, 0]), placed
