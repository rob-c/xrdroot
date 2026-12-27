"""A histogram's axis shaped by its entries: ROOT's buffer, and ``TH1::ExtendAxis``.

The numbers are ROOT 6.40's, printed by the oracle for the same fills.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot import extending
from xrdroot.pyroot.core import histgrowth


@pytest.fixture(autouse=True)
def _session(tmp_path) -> Iterator[None]:
    yield from fresh(tmp_path)


def _state(h):
    axis = h.GetXaxis()
    return (h.GetEntries(), round(h.GetMean(), 5), round(axis.GetXmin(), 6),
            round(axis.GetXmax(), 6), axis.GetNbins())  # fmt: skip


def test_a_histogram_of_no_range_buffers_its_entries_and_bins_them_when_read():
    g = ROOT.TH1F("g", "g", 100, 0, 0)
    assert (g.Fill(1.0), g.Fill(2.0), g.Fill(3.0, 2.0)) == (-2, -2, -2)
    assert "_xrd" not in g.__dict__  # put aside while the entries wait
    assert _state(g) == (3.0, 2.25, 0.8, 3.2, 100)
    g.Fill(10.0)  # the bins are made again from the buffer, which goes on
    assert (g.GetEntries(), g.GetMean(), g.GetBinContent(101)) == (4.0, 2.25, 1.0)
    assert g.GetXaxis().GetXmax() == pytest.approx(3.2)


def test_many_entries_at_once_shape_an_axis_as_they_do_one_at_a_time():
    """``FillN`` into a histogram of no range, weighted or not, fills its buffer first."""
    values = np.array([i % 7 - 0.5 * (i % 3) for i in range(1005)])
    each, weighted, plain = (ROOT.TH1F(name, "", 10, 0, 0) for name in ("each", "w", "p"))
    for value in values:
        each.Fill(value, 2.0)
    weighted.FillN(1005, values, np.full(1005, 2.0))
    plain.FillN(1005, values, None)
    assert _state(weighted) == _state(each)
    assert list(weighted.GetArray()) == list(each.GetArray())
    assert _state(plain) == _state(each)
    assert plain.GetSumOfWeights() == 1005.0


def test_a_full_buffer_is_binned_for_good_and_an_axis_that_may_grow_doubles(capsys):
    h = ROOT.TH1F("h", "h", 10, 0, 0)
    h.SetCanExtend(ROOT.TH1.kAllAxes)
    for i in range(1005):
        h.Fill(i % 7 - 0.5 * (i % 3))
    assert _state(h) == (1005.0, 2.49403, -1.07, 6.07, 10)
    h.Fill(40.0)
    h.Fill(-30.0)
    assert _state(h) == (1007.0, 2.49901, -58.19, 56.05, 10)
    assert (h.GetBinContent(3), h.GetSumOfWeights()) == (1.0, 1007.0)
    assert "ExtendAxis" not in capsys.readouterr().err


def test_a_buffer_the_default_size_makes_holds_that_many_entries_and_says_so():
    """ROOT's numbers, asked of the oracle: a buffer of a thousand entries is 2001 cells,
    and a histogram asked about it - ``GetBufferLength`` - has taken nothing in yet."""
    assert ROOT.TH1D.GetDefaultBufferSize() == 1000
    h = ROOT.TH1D("a", "a", 10, 0.0, -1.0)
    assert (h.GetBufferSize(), h.GetBufferLength()) == (2001, 0)
    assert bool(h.GetBuffer())  # ROOT's pointer, true from the moment the buffer is made
    h.Fill(1.0)
    h.Fill(2.0)
    assert (h.GetBufferLength(), h.GetEntries(), len(h.GetBuffer())) == (2, 2.0, 2)


def test_the_default_buffer_size_is_read_back_and_a_bound_of_no_entries_means_none():
    ROOT.TH1D.SetDefaultBufferSize(400)
    assert ROOT.TH1D.GetDefaultBufferSize() == 400
    assert ROOT.TH1D("b", "b", 10, 0.0, -1.0).GetBufferSize() == 801
    ROOT.TH1D.SetDefaultBufferSize(0)
    assert ROOT.TH1D.GetDefaultBufferSize() == 0
    bare = ROOT.TH1D("c", "c", 10, 0.0, -1.0)
    assert (bare.GetBuffer(), bare.GetBufferSize(), bare.GetBufferLength()) == (None, 0, 0)
    ROOT.TH1D.SetDefaultBufferSize(-5)  # ROOT keeps nothing of a size below zero
    assert ROOT.TH1D.GetDefaultBufferSize() == 0


def test_setting_the_default_buffer_changes_the_list_extending_holds_now(monkeypatch):
    """The default is read from ``extending`` at call time, not from an import-time binding."""
    monkeypatch.setattr(extending, "DEFAULT_BUFFER", [3])
    ROOT.TH1D.SetDefaultBufferSize(400)
    assert extending.DEFAULT_BUFFER == [400]
    assert ROOT.TH1D.GetDefaultBufferSize() == 400


def test_a_buffer_of_fewer_than_a_hundred_entries_is_made_a_hundred_of():
    """``SetBuffer`` raises a small size to a hundred, as ROOT's own does: 20 is 201 cells."""
    h = ROOT.TH1D("d", "d", 10, 0.0, -1.0)
    h.SetBuffer(20)
    assert (h.GetBufferSize(), bool(h.GetBuffer())) == (201, True)
    h.SetBuffer(0)
    assert (h.GetBufferSize(), h.GetBuffer()) == (0, None)


def test_a_histogram_of_a_range_buffers_the_entries_set_buffer_asks_it_to():
    h = ROOT.TH1D("e", "e", 10, 0.0, 10.0)
    h.SetBuffer(200)
    assert (h.GetBufferSize(), h.GetBufferLength()) == (401, 0)
    h.Fill(2.0)
    h.Fill(3.0)
    assert (h.GetBufferLength(), h.GetEntries()) == (2, 2.0)
    h.Fill(4.0)  # a read binned the first two, so this one bins them all again
    assert (h.GetBufferLength(), h.GetEntries(), h.GetBinContent(3)) == (3, 3.0, 1.0)
    assert h.GetXaxis().GetXmax() == 10.0  # a range it was booked with is not found again


def test_a_buffer_set_again_bins_what_it_held_and_keeps_the_new_size():
    h = ROOT.TH1D("f", "f", 10, 0.0, -1.0)
    h.Fill(1.0)
    h.Fill(2.0)
    h.SetBuffer(150)
    assert (h.GetBufferSize(), h.GetBufferLength(), h.GetEntries()) == (301, 0, 2.0)
    assert h.GetBinContent(h.FindBin(1.0)) == 1.0


def test_a_histogram_of_a_range_with_no_buffer_asked_for_keeps_none():
    """``SetBuffer(0)`` on a histogram booked with its range leaves nothing to buffer with."""
    h = ROOT.TH1D("g", "g", 10, 0.0, 1.0)
    h.SetBuffer(0)
    assert (h.GetBuffer(), h.GetBufferSize(), "_growth" in h.__dict__) == (None, 0, False)
    h.Fill(0.5)
    assert (h.GetEntries(), h.GetBinContent(6)) == (1.0, 1.0)


def test_a_buffer_of_more_axes_than_one_is_refused():
    from xrdroot.errors import UnsupportedFeatureError

    plane = ROOT.TH2D("plane", "plane", 4, 0, 1, 4, 0, 1)
    with pytest.raises(UnsupportedFeatureError, match="only a one-dimensional histogram"):
        plane.SetBuffer(200)


def test_a_ranged_axis_that_may_grow_takes_its_squares_of_weights_along():
    e = ROOT.TH1F("e", "e", 4, 0, 4)
    e.Sumw2()
    e.SetCanExtend(ROOT.TH1.kXaxis)
    e.SetCanExtend(ROOT.TH1.kXaxis)  # once is enough to grow
    e.Fill(-1)
    e.Fill(1, 3)
    e.Fill(9)
    axis = e.GetXaxis()
    assert (axis.GetXmin(), axis.GetXmax(), e.GetBinContent(1), e.GetBinError(3)) == (
        -4.0, 12.0, 1.0, 0.0)
    assert (e.GetEntries(), e.GetMean()) == (3.0, pytest.approx(2.2))
    assert e.GetBinError(2) == pytest.approx(3.0)


def test_a_full_buffer_read_just_before_is_binned_from_what_it_holds(monkeypatch):
    monkeypatch.setattr(extending, "DEFAULT_BUFFER", [3])
    monkeypatch.setattr(extending, "MIN_BUFFER", 3)  # ROOT makes a smaller buffer a hundred
    h = ROOT.TH1D("h", "h", 10, 0, 0)
    for x in (1.0, 2.0, 3.0):
        h.Fill(x)
    assert h.GetEntries() == 3.0  # read: binned, the buffer kept
    h.Fill(2.5)  # full: binned again from the buffer, let go, and this one filled
    assert (h.GetEntries(), h.GetMean()) == (4.0, pytest.approx(2.125))
    assert h.__dict__["_growth"].buffer is None
    h.Fill(2.0)
    assert h.GetEntries() == 5.0


def test_what_falls_off_an_axis_before_it_grows_is_lost_with_root_s_warning(capsys):
    h = ROOT.TH1F("lost", "lost", 4, 0, 4)
    h.Fill(-1)
    h.Fill(9)
    h.Fill(1)
    h.SetCanExtend(ROOT.TH1.kXaxis)
    h.Fill(5)
    assert "Warning in <TH1F::ExtendAxis>: Histogram lost has underflow or overflow" in (
        capsys.readouterr().err
    )
    assert (h.GetXaxis().GetXmax(), h.GetBinContent(0), h.GetBinContent(5)) == (8.0, 0.0, 0.0)


def test_a_nan_stops_an_axis_growing_and_an_axis_of_edges_or_labels_does_not_grow():
    h = ROOT.TH1F("nan", "nan", 4, 0, 4)
    h.SetCanExtend(ROOT.TH1.kXaxis)
    h.Fill(math.nan)
    assert not h.GetXaxis().CanExtend()
    edges = ROOT.TH1F("edges", "edges", 2, np.array([0.0, 1.0, 3.0]))
    edges.SetCanExtend(ROOT.TH1.kXaxis)
    edges.Fill(7)
    assert (edges.GetXaxis().GetXmax(), edges.GetBinContent(3)) == (3.0, 1.0)
    labels = ROOT.TH1F("labels", "labels", 2, 0, 2)
    labels.Fill("a", 1)
    labels.SetCanExtend(ROOT.TH1.kXaxis)
    labels.Fill(7)
    assert labels.GetXaxis().GetXmax() == 2.0
    labels.Fill("b", 1)  # a label passes the buffer and the growing by
    labels.FillN(2, np.array([0.5, 1.5]), None)  # and so do many entries at once


def test_an_axis_grows_only_where_doubling_can_reach():
    assert histgrowth.new_limits(1.0, 1.0, 5.0) is None
    assert histgrowth.new_limits(0.0, 1.0, 1e300) is None
    assert histgrowth.new_limits(0.0, 1.0, -3.0) == (-3.0, 1.0)


def test_a_buffer_of_entries_of_no_value_gives_the_axis_no_range():
    h = ROOT.TH1F("inf", "inf", 10, 0, 0)
    h.Fill(math.inf)
    assert h.GetEntries() == 1.0
    assert h.__dict__.get("_auto_axes") == {0}


def test_a_histogram_without_its_bins_has_no_buffer_to_give_them():
    h = ROOT.TH1F("bare", "bare", 10, 0, 0)
    del h.__dict__["_xrd"]
    with pytest.raises(AttributeError, match="'TH1F' object has no attribute '_xrd'"):
        _ = h._xrd
    ranged = ROOT.TH1F("ranged", "ranged", 10, 0, 1)
    with pytest.raises(AttributeError, match="no attribute 'fNothing'"):
        _ = ranged.fNothing
    two = ROOT.TH2F("two", "two", 2, 0, 2, 2, 0, 2)
    two.SetCanExtend(ROOT.TH1.kAllAxes)
    assert "_growth" not in two.__dict__  # one axis is all this grows


def test_a_histogram_of_two_axes_of_no_range_is_still_refused_a_number():
    from xrdroot.errors import UnsupportedFeatureError

    h = ROOT.TH2F("plane", "plane", 10, 0, 0, 10, 0, 1)
    with pytest.raises(UnsupportedFeatureError, match="kept here only for a histogram of one"):
        h.Fill(1.0, 0.5)


def test_buffer_empty_bins_what_waits_and_a_positive_action_lets_the_buffer_go():
    h = ROOT.TH1F("empty", "", 100, 0, 0)
    h.Fill(-999)
    h.Fill(0)
    assert h.BufferEmpty(1) == 2
    assert (h.GetEntries(), h.GetEffectiveEntries()) == (2.0, 2.0)
    assert h.GetBuffer() is None
    assert h.BufferEmpty(1) == 0


def test_buffer_empty_without_a_positive_action_keeps_the_buffer_marked_filled():
    h = ROOT.TH1D("keep", "", 10, 0, 0)
    h.SetBuffer(200)
    h.Fill(1.0)
    h.Fill(2.0)
    assert h.BufferEmpty() == 2
    assert (h.GetBufferLength(), h.GetEntries()) == (2, 2.0)
    assert h.BufferEmpty() == 0
    assert h.BufferEmpty(1) == 2
    assert h.GetBuffer() is None


def test_buffer_empty_of_a_histogram_with_nothing_to_empty_is_zero():
    none = ROOT.TH1D("gone", "", 4, 0, 1)
    none.SetBuffer(0)
    assert none.BufferEmpty() == 0
    unreachable = ROOT.TH1F("unreachable", "", 10, 0, 0)
    unreachable.SetBuffer(0)
    assert unreachable.BufferEmpty(1) == 0


def test_buffer_empty_of_an_untouched_buffer_lets_it_go_only_for_a_positive_action():
    h = ROOT.TH1F("blank", "", 10, 0, 0)
    assert h.BufferEmpty() == 0
    assert h.GetBuffer() is not None
    assert h.BufferEmpty(1) == 0
    assert h.GetBuffer() is None
