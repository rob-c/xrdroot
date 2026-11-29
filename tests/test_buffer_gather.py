"""``xrdroot.buffer.gather``: the runs of a basket, assembled by whichever shape is cheapest.

Every ``vector<T>`` branch read goes through this, so it has three paths - one slice for a run
or a chain of them that abuts, an index for runs spread thinly, a byte mask for runs packed
densely - and each has to give exactly the bytes the plain Python reference gives.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot.buffer import gather


def _reference(data: bytes, starts: list[int], lengths: list[int]) -> bytes:
    out = bytearray()
    for start, length in zip(starts, lengths, strict=True):
        out += data[start : start + length]
    return bytes(out)


@pytest.mark.parametrize(
    ("starts", "lengths"),
    [
        ([0], [4]),
        ([0, 4, 8], [4, 4, 4]),
        ([0, 8, 16], [4, 4, 4]),
        ([0, 4, 12, 16], [4, 4, 4, 4]),
        ([0, 1, 2, 3], [2, 2, 2, 2]),
        ([12, 0, 4], [4, 4, 4]),
        ([31], [1]),
        ([0, 4], [0, 0]),
        ([2, 7, 11], [2, 2, 2]),
    ],
)
def test_gather_returns_the_runs_a_python_loop_would(starts: list[int], lengths: list[int]) -> None:
    data = bytes(range(64))
    assert gather(data, starts, lengths) == _reference(data, starts, lengths)


def test_gather_of_nothing_is_nothing() -> None:
    assert gather(b"abcdef", [], []) == b""
    assert gather(b"abcdef", [0, 2], [0, 0]) == b""


def test_gather_takes_numpy_arrays_as_readily_as_lists() -> None:
    data = bytes(range(32))
    starts, lengths = np.array([4, 8, 20]), np.array([4, 4, 4])
    assert gather(data, starts, lengths) == data[4:8] + data[8:12] + data[20:24]


def test_gather_of_one_contiguous_chain_is_the_slice_itself() -> None:
    """The whole-basket case: the runs abut, so the answer is one slice of the basket."""
    data = bytes(range(256))
    starts = list(range(0, 256, 8))
    assert gather(data, starts, [8] * len(starts)) == data


def test_gather_of_dense_runs_takes_the_byte_mask_that_costs_a_byte_per_byte() -> None:
    """In order, apart, and more than half the basket asked for: the mask beats an index."""
    data = bytes(range(10))
    assert gather(data, [0, 4], [3, 3]) == data[0:3] + data[4:7]
    assert gather(data, [1, 5], [2, 2]) == data[1:3] + data[5:7]


def test_gather_of_a_basket_read_in_full_is_the_whole_basket() -> None:
    """What a ``vector<int>`` branch hands back for a basket of four-byte values."""
    payload = bytes(range(200))
    assert gather(payload, [0], [200]) == payload
