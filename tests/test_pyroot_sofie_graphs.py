"""SOFIE's graph networks by ROOT's names: read from a module, written as C++, and that C++ run.

The modules here have what ROOT looks at in one of DeepMind's ``graph_nets``, and weights of a
formula. The numbers are what ROOT 6.40.04 answered for the same modules and the same graph.
"""

from __future__ import annotations

from itertools import pairwise
from types import SimpleNamespace as Having

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint.execute import run_source

Experimental = ROOT.TMVA.Experimental
SOFIE = Experimental.SOFIE

#: Single precision, summed by whichever BLAS NumPy was built with, in its own order.
SINGLE_REL = 2e-5


class Shape(tuple):
    def as_list(self):
        return list(self)


class Weight:
    def __init__(self, name, shape) -> None:
        self.name, self.shape = name, Shape(shape)
        steps = np.arange(np.prod(shape)) * 7 % 11 - 4
        self.data = (steps / np.float32(9)).astype(np.float32).reshape(shape)

    def numpy(self):
        return self.data


def named(name: str):
    def function():
        """Nothing but its name is looked at."""

    function.__name__ = function.__qualname__ = name
    return function


class MLP:
    _activation, _activate_final = named("relu"), True

    def __init__(self, name, *widths) -> None:
        self.variables = []
        for at, (read, made) in enumerate(pairwise(widths)):
            for kind, shape in (("b", [made]), ("w", [read, made])):
                self.variables.append(Weight(f"{name}/linear_{at}/{kind}:0", shape))


class LayerNorm:
    _axis, _eps = (-1,), 1e-5

    def __init__(self, name, size) -> None:
        self.offset, self.scale = (
            Weight(f"{name}/norm/{one}:0", [size]) for one in ("offset", "scale")
        )
        self.variables = [self.offset, self.scale]


class Sequential:
    def __init__(self, *layers) -> None:
        self._layers = layers
        self.variables = [one for layer in layers for one in layer.variables]


def normed(name, *widths):
    return Sequential(MLP(name, *widths), LayerNorm(name, widths[-1]))


def summed() -> Having:
    return Having(_reducer=named("unsorted_segment_sum"))


def network() -> Having:
    return Having(
        _edge_block=Having(_edge_model=normed("edge", 10, 5, 3)),
        _node_block=Having(
            _node_model=normed("node", 7, 4, 3), _received_edges_aggregator=summed()
        ),
        _global_block=Having(
            _global_model=normed("whole", 7, 3), _nodes_aggregator=summed(),
            _edges_aggregator=summed(),
        ),
    )  # fmt: skip


def parts() -> Having:
    return Having(
        _edge_model=Having(_model=MLP("edge", 3, 4)), _node_model=named("identity"),
        _global_model=Having(_model=MLP("whole", 1, 2)),
    )  # fmt: skip


#: The largest graph the networks are made for: four nodes and five edges.
LARGEST = {
    "nodes": np.zeros((4, 3), np.float32), "edges": np.zeros((5, 3), np.float32),
    "globals": np.zeros(1, np.float32), "senders": [0] * 5, "receivers": [0] * 5,
}  # fmt: skip


def graph():
    """Three nodes and four edges, fewer than there may be."""
    made = SOFIE.GNN_Data()
    made.node_data = Experimental.AsRTensor(np.float32([[1, -2, 0.5], [0.5, 3, -1], [2, 1, 0]]))
    made.edge_data = Experimental.AsRTensor(
        np.float32([[1, 2, 3], [0, -1, 2], [0.25, 0, 1], [3, 1, -1]])
    )
    made.global_data = Experimental.AsRTensor(np.float32([0.5]))
    made.edge_index = Experimental.AsRTensor(np.int32([[0, 1, 1, 2], [1, 0, 2, 0]]))
    return made


@pytest.fixture(autouse=True)
def _here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def inferred(kind, module, name: str):
    """What the network makes of the graph, by the code written of it."""
    model = kind.ParseFromMemory(module, LARGEST, filename=name)
    model.Generate()
    model.OutputGenerated()
    assert ROOT.gInterpreter.Declare(f'#include "{name}.hxx"')
    data = SOFIE.Copy(graph())
    getattr(ROOT, f"TMVA_SOFIE_{name}").Session().infer(data)
    return data


def test_a_graph_network_answers_what_roots_answers():
    data = inferred(SOFIE.RModel_GNN, network(), "GraphNet")
    assert np.asarray(data.edge_data) == pytest.approx(np.array([
        [-1.0459454, -0.0106793055, -0.0754068], [-0.13019769, 0.8047035, -0.032549422],
        [-1.0660963, 0.040269103, -0.053386293], [-1.0364609, 0.24844863, 0.008598082],
    ]), rel=SINGLE_REL)  # fmt: skip
    assert np.asarray(data.node_data) == pytest.approx(np.array([
        [-0.13018923, 0.8047162, -0.032547306], [-0.9683072, 0.36246583, 0.02956539],
        [-0.68723786, 0.6188289, 0.04475241],
    ]), rel=SINGLE_REL)  # fmt: skip
    # one number at first, and three once the network is done with them
    assert data.global_data.GetData() == pytest.approx(
        [-0.559445, -0.11114647, -0.23052087], rel=SINGLE_REL
    )


def test_independent_parts_answer_what_roots_answer_and_leave_the_rest():
    data = inferred(SOFIE.RModel_GraphIndependent, parts(), "GraphParts")
    assert np.asarray(data.edge_data) == pytest.approx(np.array([
        [0, 1.5555556, 0.8888889, 0.22222224], [0, 1.4444445, 0, 0],
        [0, 0.86111116, 0, 0.3888889], [0, 0.6666667, 0.11111113, 3.2222223],
    ]), rel=SINGLE_REL)  # fmt: skip
    assert np.asarray(data.node_data).tolist() == np.asarray(graph().node_data).tolist()
    assert data.global_data.GetData().tolist() == [0, 0.5]


def test_a_graph_model_is_shown_and_told_of_headers_as_any_other(capsys):
    model = SOFIE.RModel_GraphIndependent.ParseFromMemory(parts(), LARGEST)
    model.AddNeededStdLib("vector")
    model.AddBlasRoutines(["Gemv"])
    model.Generate()
    code = model.ReturnGenerated()
    assert "namespace TMVA_SOFIE_graph_independent_network" in code
    model.PrintGenerated()
    assert capsys.readouterr().out == code
    named_so = SOFIE.RModel_GNN.ParseFromMemory(network(), LARGEST)
    named_so.Generate()
    assert "namespace TMVA_SOFIE_gnn_network" in named_so.ReturnGenerated()


def test_copy_is_of_a_graph_or_of_so_many_numbers():
    numbers = np.zeros(3, np.float32)
    SOFIE.Copy(numbers, np.float32([1, 2, 3]), 2)
    assert numbers.tolist() == [1, 2, 0]
    first = graph()
    SOFIE.Copy(first).node_data.GetData()[0] = 7
    assert first.node_data(0, 0) == 1


def test_a_macro_reads_and_joins_the_tables_of_a_graph(capsys):
    run_source(
        """
        using namespace TMVA::Experimental;
        using namespace TMVA::Experimental::SOFIE;
        void run() {
           std::vector<float> n{1, 2, 3, 4};
           GNN_Data g;
           g.node_data = RTensor<float>(n.data(), {2, 2});
           g.edge_data = RTensor<float>({1, 2});
           g.global_data = RTensor<float>({1, 1});
           g.edge_index = RTensor<int>({2, 1});
           std::vector<int> r{1};
           std::copy(r.begin(), r.end(), g.edge_index.GetData() + 1);
           auto both = Concatenate(g, g, 1);
           std::cout << both.node_data << " " << both.edge_index << " "
                     << TMath::Mean(both.node_data.begin(), both.node_data.end()) << std::endl;
        }
        """,
        "run.C",
    )
    assert capsys.readouterr().out == "{ { 1, 2, 1, 2 } { 3, 4, 3, 4 } } { { 0 } { 1 } } 2.5\n"
