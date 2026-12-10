"""The type a ``Min``, a ``Max`` and a ``Sum`` are of, as a PyROOT script is given them.

ROOT's results are a ``double`` unless the booking names a type, whatever the column
holds. What is asserted is what ROOT 6.40.04 gives.
"""

from __future__ import annotations

import numpy as np

import xrdroot
import xrdroot.pyroot as ROOT


def _numbers(tmp_path) -> str:
    path = tmp_path / "numbers.root"
    with xrdroot.create(path) as out:
        out["t"] = {"i": np.arange(5, dtype=np.int32) * 3, "x": np.arange(5.0)}
    return str(path)


def test_a_min_a_max_and_a_sum_are_doubles_unless_the_booking_names_a_type(tmp_path):
    """ROOT's ``Max("i")`` is an ``RResultPtr<double>`` whatever ``i`` holds, ``Max<int>``
    an ``int``, and ``Sum<double>`` of an ``int`` column a ``double``; a ``Count`` and a
    ``Take`` are what they were."""
    frame = ROOT.RDataFrame("t", _numbers(tmp_path))
    untyped = [frame.Min("i").GetValue(), frame.Max("i").GetValue(), frame.Sum("i").GetValue()]
    assert untyped == [0.0, 12.0, 30.0] and all(type(each) is float for each in untyped)
    typed = [frame.Max["int"]("i").GetValue(), frame.Sum["Long64_t"]("i").GetValue()]
    assert typed == [12, 30] and all(type(each) is int for each in typed)
    real = frame.Sum["double"]("i").GetValue()
    assert (real, type(real)) == (30.0, float)
    assert type(frame.Sum["ROOT::RVec<float>"]("i").GetValue()) is float  # of its elements
    assert type(frame.Max("x").GetValue()) is float
    assert type(frame.Count().GetValue()) is int
