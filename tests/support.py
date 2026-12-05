"""What the tests share that is not a fixture."""

from __future__ import annotations

from typing import Any

import numpy as np

from xrdroot import Jagged, TRandom3


def plain(value: Any) -> Any:
    """Arrays made lists all the way down, so that nested results compare with ``==``.

    NumPy compares element by element, which is what an array is for and not
    what an assertion about a dict holding one wants; this is the same value
    with every array and every run of rows turned into the lists they hold.
    """
    if isinstance(value, (np.ndarray, Jagged)):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(plain(item) for item in value)
    return value


#: The seed ROOT's ``gRandom`` - a ``TRandom3`` - starts from unless told otherwise.
ROOT_SEED = 4357


def root_uniforms(count: int, seed: int = ROOT_SEED) -> np.ndarray:
    """The first ``count`` numbers ROOT's ``gRandom->Rndm()`` gives, to the bit.

    This is what lets a test fill a histogram with the very entries a ROOT
    macro filled one with, and compare the two bit for bit.
    """
    return TRandom3(seed).rndm(count)


def root_rannor(count: int) -> tuple[np.ndarray, np.ndarray]:
    """``count`` pairs from ``TRandom::Rannor(Float_t&, Float_t&)``, as floats.

    The ``Double_t`` pairs rounded to single precision, the way the
    ``Float_t`` overload rounds them.
    """
    a, b = TRandom3(ROOT_SEED).rannor(count)
    return a.astype(np.float32), b.astype(np.float32)


#: ``TObject``'s base as an older ROOT streamed it: version 1, no identifier, and the
#: high byte of ``fBits`` holding ``kIsOnHeap|kNotDeleted`` where ROOT 6.40 holds zero.
_PRIVATE_WORD = b"\x00\x01" + bytes(4) + b"\x03"
#: The same base as ROOT 6.40 writes it: the object's own status bits, and nothing of
#: how it was allocated - ``TObject::Streamer`` masks those two, as a reader sets them.
_PUBLIC_WORD = b"\x00\x01" + bytes(4) + b"\x00"
#: ``TAttMarker``'s record as the donors of the older vintages here wrote it: a count
#: word of ten bytes, version 2, then the colour, the style and the size.
_MARKER_2 = b"\x40\x00\x00\x0a\x00\x02"
#: The same record at ROOT 6.40's version 3, which is a version bump and nothing else.
_MARKER_3 = b"\x40\x00\x00\x0a\x00\x03"
#: A collection's bit word with ``kUseRWLock`` alone, which is how an older ROOT wrote
#: the list of functions of a histogram, and the same word at ROOT 6.40's knowing it
#: owns those functions too - ``TCollection::kIsOwner``, which is ``0x00014000``.
_OWNER_LESS = b"\x00\x01" + bytes(4) + b"\x00\x01\x00\x00"
_OWNER = b"\x00\x01" + bytes(4) + b"\x00\x01\x40\x00"


def as_root_640_writes(payload: bytes) -> bytes:
    """A donor payload as ROOT 6.40 writes the same object, which is what this kit writes.

    Two conventions changed between the vintages the donor files here were written at
    and ROOT 6.40.04, the oracle, and all three were measured against it: ``TObject::Streamer``
    now streams ``fBits & (~kIsOnHeap & ~kNotDeleted)``, so an object's bit word carries
    its own status bits and never how it was allocated; ``TAttMarker`` is described
    as version 3, its members unchanged; and a histogram's list of functions says it
    owns them, ``TCollection::kIsOwner``. ``tests/data/th1f-key-6.40.root``, a file that
    release wrote, agrees with this kit to the byte without any of this.
    """
    older = payload.replace(_PRIVATE_WORD, _PUBLIC_WORD)
    older = older.replace(_OWNER_LESS, _OWNER)
    return older.replace(_MARKER_2, _MARKER_3)
