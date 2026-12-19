"""``GetFilterNames``: every filter's name on the way to a node, and every one at the head.

ROOT names a filter a macro gave no name ``Unnamed Filter``, and the head of a graph - the
frame a macro made before any ``Define`` - lists the filters of every branch of it, in the
order they were made (``RLoopManager::GetFilterNames``). Measured on ROOT 6.40.04.
"""

from __future__ import annotations

import xrdroot.pyroot as ROOT


def _value() -> int:
    return 1


def _positive(value: Any) -> bool:  # noqa: F821 - the annotation is never read
    return value > 0


def test_a_nodes_filter_names_are_its_chains_with_roots_own_name_for_an_unnamed_one():
    frame = ROOT.RDataFrame(1)
    node = (
        frame.Define("a", _value)
        .Define("b", _value)
        .Filter("a>0")
        .Range(30)
        .Filter(_positive, ["a"])
        .Define("d", _value)
        .Range(30)
        .Filter("a>0", "filt_a_jit")
        .Filter(_positive, ["a"], "filt_a")
        .Filter("a>0")
        .Filter(_positive, ["a"])
    )
    assert list(node.GetFilterNames()) == [
        "Unnamed Filter",
        "Unnamed Filter",
        "filt_a_jit",
        "filt_a",
        "Unnamed Filter",
        "Unnamed Filter",
    ]


def test_the_head_of_a_graph_lists_every_branchs_filters_in_the_order_they_were_made():
    frame = ROOT.RDataFrame(1)
    # The nodes are held, as ROOT's own test holds them: a filter the graph has let go of
    # is no filter of the graph's any more.
    by_a = frame.Define("a", _value)
    first = by_a.Filter("a>0").Filter(_positive, ["a"]).Filter("a>0", "filt_a_jit")
    by_d = frame.Define("d", _value)
    second = by_d.Filter("d>0").Filter(_positive, ["d"]).Filter("d>0", "filt_d_jit")
    assert list(first.GetFilterNames()) == ["Unnamed Filter", "Unnamed Filter", "filt_a_jit"]
    assert list(second.GetFilterNames()) == ["Unnamed Filter", "Unnamed Filter", "filt_d_jit"]
    assert list(frame.GetFilterNames()) == [
        "Unnamed Filter",
        "Unnamed Filter",
        "filt_a_jit",
        "Unnamed Filter",
        "Unnamed Filter",
        "filt_d_jit",
    ]


def test_a_graph_with_no_filter_names_none():
    frame = ROOT.RDataFrame(1)
    frame.Define("a", _value).Range(30)
    assert list(frame.GetFilterNames()) == []
