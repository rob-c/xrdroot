"""What the writer lays out for a layered graph and for the reference classes, and reads back.

Three arms of ``writer.py`` had never run, and each is a *layout* rather than a feature: a
``vector<TArrayD>`` (a ``TGraphMultiErrors``'s errors per layer), a ``vector<TAttFill>`` and a
``vector<TAttLine>`` (one fill and one line per layer, written **member over member** - every
layer's colour before every layer's style, which is how ROOT writes a container of attribute
objects), and ``TRefArray::Streamer``.

Each is proved by a **round trip** through a file this test writes and re-opens: the value read back
has to be the value written, or the layout is wrong in a way a reader that agrees would hide.
The multi-errors graph is built by ``Graph.from_layers``, which is how a drawable carries two layers
of y errors, and the read-back is asserted field by field - the layers' arrays, the fills and the
lines, and the points themselves.

``TRefArray`` goes through ``Record``, the writer's own way of laying out a class ROOT describes
itself: its members are the ones ``read_trefarray`` gives back, so the round trip also proves the
writer's byte layout and the reader's agree - the array's identifiers survive in order, with the
lower bound and the process number beside them. The same ``Record`` inside a ``TList`` exercises the
list arm, where a hand-written layout (``BY_HAND``) is written per element with no record round it.
"""

from __future__ import annotations

import pathlib

import numpy as np
import pytest

import xrdroot
from xrdroot.graph import Graph
from xrdroot.writer import Record

#: Two layers of y errors, each layer its own low and high array - the shape a ``TGraphMultiErrors``
#: keeps and the reason ``vector<TArrayD>`` exists in its layout.
LAYERS = [([0.1, 0.1], [0.2, 0.2]), ([0.05, 0.05], [0.1, 0.1])]


def _layered() -> Graph:
    """A graph of two points with two layers of y errors, which carries a ``vector<TArrayD>``."""
    return Graph.from_layers("m", [1.0, 2.0], [3.0, 4.0], layers=LAYERS)


def test_a_layered_graph_keeps_a_vector_of_arrays_per_layer(tmp_path: pathlib.Path) -> None:
    """``fEyL``/``fEyH`` are a ``vector<TArrayD>``: one array per layer, a count then values."""
    made = tmp_path / "layered.root"
    with xrdroot.create(str(made)) as out:
        out.write("m", _layered())
    with xrdroot.open_root(str(made)) as back:
        graph = back["m"]
        assert [np.asarray(layer).tolist() for layer in graph.members["fEyL"]] == [
            [0.1, 0.1],
            [0.05, 0.05],
        ]
        assert [np.asarray(layer).tolist() for layer in graph.members["fEyH"]] == [
            [0.2, 0.2],
            [0.1, 0.1],
        ]
        assert graph.x.tolist() == [1.0, 2.0]
        assert graph.y.tolist() == [3.0, 4.0]


def test_a_layered_graph_keeps_a_fill_and_a_line_for_each_layer(tmp_path: pathlib.Path) -> None:
    """``vector<TAttFill>``/``vector<TAttLine>`` are written member over member, read back so."""
    made = tmp_path / "att.root"
    with xrdroot.create(str(made)) as out:
        out.write("m", _layered())
    with xrdroot.open_root(str(made)) as back:
        graph = back["m"]
        assert graph.members["fAttFill"] == [
            {"fFillColor": 0, "fFillStyle": 1001},
            {"fFillColor": 0, "fFillStyle": 1001},
        ]
        assert graph.members["fAttLine"] == [
            {"fLineColor": 1, "fLineStyle": 1, "fLineWidth": 1},
            {"fLineColor": 1, "fLineStyle": 1, "fLineWidth": 1},
        ]


def _refarray() -> Record:
    """A ``TRefArray`` of two identifiers, with the members ``read_trefarray`` gives back."""
    return Record(
        "TRefArray",
        {
            "TObject": {"fUniqueID": 3, "fBits": 0},
            "fName": "refs",
            "fLowerBound": 1,
            "pidf": 0,
            "fUIDs": [101, 202],
        },
    )


def test_a_trefarray_round_trips_through_its_own_streamer(tmp_path: pathlib.Path) -> None:
    """The identifiers, the lower bound and the process number come back as they went in."""
    made = tmp_path / "refs.root"
    with xrdroot.create(str(made)) as out:
        out.write("refs", _refarray())
    with xrdroot.open_root(str(made)) as back:
        assert back["refs"] == {
            "TObject": {"fUniqueID": 3, "fBits": 0},
            "fName": "refs",
            "fLowerBound": 1,
            "fPID": 0,
            "fUIDs": [101, 202],
        }


def test_a_trefarray_of_no_slots_round_trips_as_an_empty_list(tmp_path: pathlib.Path) -> None:
    """``fUIDs`` of nothing is a count of 0 and no values, which the reader answers as ``[]``."""
    empty = Record(
        "TRefArray",
        {"TObject": {"fUniqueID": 0, "fBits": 0}, "fName": "", "fUIDs": []},
    )
    made = tmp_path / "empty.root"
    with xrdroot.create(str(made)) as out:
        out.write("empty", empty)
    with xrdroot.open_root(str(made)) as back:
        assert back["empty"]["fUIDs"] == []
        assert back["empty"]["fLowerBound"] == 0


def test_a_list_holding_a_reference_array_writes_it_with_no_record_round_it(
    tmp_path: pathlib.Path,
) -> None:
    """A list's element that has its own streamer is written by hand - the ``BY_HAND`` arm."""
    made = tmp_path / "list.root"
    with xrdroot.create(str(made)) as out:
        out.write("l", Record("TList", [_refarray()], name="l"))
    with xrdroot.open_root(str(made)) as back:
        held = back["l"]
        assert len(held) == 1
        assert held[0]["fUIDs"] == [101, 202]
        assert held[0]["fName"] == "refs"


@pytest.mark.parametrize("layers", [1, 3])
def test_a_graph_of_any_number_of_layers_round_trips(tmp_path: pathlib.Path, layers: int) -> None:
    """One layer and three layers are the two ends the count's own word has to carry."""
    made = tmp_path / f"layers{layers}.root"
    many = [([0.1] * 2, [0.2] * 2)] * layers
    with xrdroot.create(str(made)) as out:
        out.write("m", Graph.from_layers("m", [1.0, 2.0], [3.0, 4.0], layers=many))
    with xrdroot.open_root(str(made)) as back:
        graph = back["m"]
        assert len(graph.members["fEyL"]) == layers
        assert len(graph.members["fAttFill"]) == layers
