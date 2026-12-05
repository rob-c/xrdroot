"""The bit word ``TObject::Streamer`` writes, as ROOT 6.40 writes it.

``TObject::Streamer`` masks ``kIsOnHeap`` and ``kNotDeleted`` off before it streams
``fBits``, so what a file or a message holds is an object's own status bits and never
how it was allocated - a reader sets those two by definition. ROOT's ``TH1`` also
carries ``kMustCleanup``, because ``TDirectory::Append`` marks every histogram it is
handed and ROOT hands them all to ``gDirectory``, and its list of functions carries
``TCollection``'s ``kIsOwner`` and ``kUseRWLock``.

The bytes asserted here were measured from the oracle once: a ROOT 6.40.04 ``TH1F``
sends ``0x00000008`` for its own bit word, ``0x00000000`` for each axis's, and
``0x00014000`` for its list of functions, which is the same word a ROOT 6.40 file
holds. ``tests/test_pyroot_net_message.py`` keeps the whole message those words are in.
"""

from __future__ import annotations

import struct

import numpy as np

from xrdroot import Graph, Histogram
from xrdroot.writer import (
    BITS,
    IS_OWNER,
    MUST_CLEANUP,
    PRIVATE_BITS,
    USE_RWLOCK,
    WBuffer,
    _own_bits,
    _payload,
)

#: A ``TObject`` base with ``version`` 1, no identifier, and these bits.
_TOBJECT_ZERO = b"\x00\x01" + b"\x00\x00\x00\x00" + b"\x00\x00\x00\x00"
#: The same base carrying ``kMustCleanup``, which is the word ROOT writes for a histogram.
_TOBJECT_HISTOGRAM = b"\x00\x01" + b"\x00\x00\x00\x00" + b"\x00\x00\x00\x08"
#: The same base carrying the two private bits this writer must never write.
_TOBJECT_PRIVATE = b"\x00\x01" + b"\x00\x00\x00\x00" + struct.pack(">I", PRIVATE_BITS)
#: ``TAttMarker``'s record at ROOT 6.40's version, with colour 1, style 1 and size 1.
_MARKER_640 = b"\x00\x03\x00\x01\x00\x01" + struct.pack(">f", 1.0)


def _histogram() -> Histogram:
    return Histogram.new("h", np.array([0.0, 0.5, 1.0]), np.array([1.0, 2.0]))


def test_a_toobject_streams_an_objects_own_bits_and_not_the_two_private_ones():
    """ROOT masks ``kIsOnHeap`` and ``kNotDeleted`` off; so does this writer."""
    buf = WBuffer()
    buf.tobject(BITS | 0x1)
    assert bytes(buf.data) == b"\x00\x01" + b"\x00\x00\x00\x00" + b"\x00\x00\x00\x01"
    buf = WBuffer()
    buf.tobject(PRIVATE_BITS)
    assert bytes(buf.data) == b"\x00\x01" + b"\x00\x00\x00\x00" + b"\x00\x00\x00\x00"


def test_a_histograms_own_bit_word_is_k_must_cleanup_as_roots_is():
    """The histogram carries the bit ``gDirectory`` sets on it, and nothing else does."""
    payload = _payload(_histogram())[1]
    assert payload.count(_TOBJECT_HISTOGRAM) == 1
    assert payload.count(_TOBJECT_PRIVATE) == 0


def test_a_histograms_axes_carry_no_bits_at_all():
    """The axes are not added to a directory, so ROOT writes a zero bit word for each."""
    payload = _payload(_histogram())[1]
    assert payload.count(_TOBJECT_ZERO) == 5


def test_a_histograms_list_of_functions_is_the_owning_locked_list_roots_is():
    """``fFunctions`` is ``kIsOwner`` and ``kUseRWLock``, which is ``0x00014000``."""
    payload = _payload(_histogram())[1]
    locked = b"\x00\x01" + b"\x00\x00\x00\x00" + struct.pack(">I", IS_OWNER | USE_RWLOCK)
    assert payload.count(locked) == 1


def test_attmarker_is_described_as_version_three_like_root_640():
    """ROOT 6.40 bumped ``TAttMarker`` to version 3, and the record says so."""
    payload = _payload(_histogram())[1]
    assert payload.count(_MARKER_640) == 1


def test_a_graph_streams_no_private_bits_either():
    """Every object the writer lays out loses those two bits, not only histograms."""
    payload = _payload(Graph.new("g", np.array([1.0, 2.0]), np.array([3.0, 4.0])))[1]
    assert payload.count(_TOBJECT_PRIVATE) == 0
    assert payload.count(_TOBJECT_HISTOGRAM) == 0
    assert payload.count(_TOBJECT_ZERO) == 1
    assert _own_bits({"fName": "g"}) == 0
    assert _own_bits({"fNcells": 12}) == MUST_CLEANUP
