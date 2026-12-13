"""SOFIE's engine, the standalone ``pytmva.sofie``: models parsed, written as C++ and run."""

from __future__ import annotations

from pytmva.sofie import running as running
from pytmva.sofie import weights as weights
from pytmva.sofie.gemm import Gemm as Gemm
from pytmva.sofie.graphdata import GraphData as GraphData
from pytmva.sofie.graphdata import concatenated as concatenated
from pytmva.sofie.graphdata import copied as copied
from pytmva.sofie.graphs import parse_independent as parse_independent
from pytmva.sofie.graphs import parse_network as parse_network
from pytmva.sofie.keras import parse as parse_keras
from pytmva.sofie.model import Model as Model
from pytmva.sofie.model import Options as Options
from pytmva.sofie.onnx import Parser as Parser
from pytmva.sofie.operators import Operator as Operator
from pytmva.sofie.operators import Relu as Relu
from pytmva.sofie.operators import Sigmoid as Sigmoid
from pytmva.sofie.operators import Softmax as Softmax
from pytmva.sofie.operators import Tanh as Tanh
from pytmva.sofie.pytorch import parse as parse_pytorch
from pytmva.sofie.shapes import TensorType as TensorType
from pytmva.sofie.shapes import clean_name as clean_name
from pytmva.sofie.shapes import described as described
from pytmva.sofie.shapes import length as length
from pytmva.sofie.shapes import type_name as type_name
from pytmva.sofie.shapes import type_of_name as type_of_name

from . import Factory as _wired  # noqa: F401 - the refusals are xrdroot's from here on

__all__ = [
    "Gemm", "GraphData", "Model", "Operator", "Options", "Parser", "Relu", "Sigmoid", "Softmax",
    "Tanh", "TensorType", "clean_name", "concatenated", "copied", "described", "length",
    "parse_independent", "parse_keras", "parse_network", "parse_pytorch", "running", "type_name",
    "type_of_name", "weights",
]  # fmt: skip
