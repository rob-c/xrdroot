"""The one column a frame hides: ROOT's own ``tdfDummy_``, which no listing names.

ROOT makes ``tdfDummy_`` for itself and hides it from ``GetColumnNames`` and
``GetDefinedColumnNames``. Measured on ROOT 6.40.04: exactly that name is hidden, and a
column that merely begins with it - ``tdfDummy``, ``tdfDummyX``, ``xtdfDummy_`` - is not.
"""

from __future__ import annotations

import xrdroot.pyroot as ROOT


def _value() -> int:
    return 1


def test_a_column_called_tdfdummy_is_no_column_of_a_frames_listings():
    frame = ROOT.RDataFrame(1).Define("a", _value).Define("b", _value).Define("tdfDummy_", _value)
    assert frame.GetColumnNames() == ["a", "b"]
    assert sorted(frame.GetDefinedColumnNames()) == ["a", "b"]


def test_a_column_that_only_begins_with_tdfdummy_is_listed_as_any_other():
    frame = ROOT.RDataFrame(1).Define("tdfDummy", _value).Define("xtdfDummy_", _value)
    assert frame.GetColumnNames() == ["tdfDummy", "xtdfDummy_"]
