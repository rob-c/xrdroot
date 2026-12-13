"""``TMVA::Experimental::SOFIE`` by ROOT's names: a network written as C++, and that C++ run."""

from __future__ import annotations

import struct

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot import sofie as layer
from xrdroot.tmva import sofie as engine

SOFIE = ROOT.TMVA.Experimental.SOFIE
FLOAT = SOFIE.ETensorType.FLOAT

#: A layer's weights, three of two inputs to each of three outputs, and what it adds.
WEIGHTS = np.array([[1, -2], [0.5, 3], [-1, 1]], dtype=np.float32)
BIAS = np.array([0.5, -1, 0], dtype=np.float32)


def wanted(row) -> list[float]:
    return np.maximum(WEIGHTS @ np.asarray(row, dtype=np.float32) + BIAS, 0).tolist()


@pytest.fixture(autouse=True)
def _here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def small(name: str):
    """A layer and its ReLU, put together as TMVA_SOFIE_RDataFrame's neighbours do."""
    model = SOFIE.RModel(name, "now\n")
    model.AddInputTensorInfo("x", FLOAT, [1, 2])
    model.AddInputTensorName("x")
    model.AddBlasRoutines(["Gemm", "Gemv"])
    model.AddNeededStdLib("cmath")
    gemm = SOFIE.ROperator_Gemm["float"](1.0, 1.0, 0, 1, "x", "w", "b", "h")
    model.AddOperator(gemm)
    model.AddOperator(ROOT.std.unique_ptr["int"](SOFIE.ROperator_Relu("h", "y")))
    model.AddInitializedTensor["float"]("w", [3, 2], WEIGHTS.ravel())
    model.AddInitializedTensor("b", FLOAT, [3], BIAS)
    model.AddOutputTensorNameList(["y"])
    return model


def declared(name: str) -> str:
    """The small network's session, by its name in C++, its files written and included."""
    model = small(f"{name}.onnx")
    model.Generate()
    model.OutputGenerated()
    assert ROOT.gInterpreter.Declare(f'#include "{name}.hxx"')
    return f"TMVA_SOFIE_{name}::Session"


def test_a_generated_header_is_run_like_any_other():
    declared("SofieRun")
    session = ROOT.TMVA_SOFIE_SofieRun.Session("SofieRun.dat")
    assert list(session.infer(np.array([1, 2], dtype=np.float32))) == wanted([1, 2])


def test_a_model_knows_its_tensors():
    model = small("SofieKnown.onnx")
    assert model.CheckIfTensorAlreadyExist("w") and not model.CheckIfTensorAlreadyExist("z")
    assert model.UseSession()
    model.Initialize()
    assert list(model.GetTensorShape("w")) == [3, 2]
    assert model.GetTensorType("w") == FLOAT
    assert list(model.GetInputTensorNames()) == ["x"]
    assert list(model.GetOutputTensorNames()) == ["y"]
    assert model.IsInitializedTensor("w") and not model.IsInitializedTensor("h")
    assert list(model.GetTensorData["float"]("b")) == BIAS.tolist()
    assert list(model.GetTensorData["float"]("h")) == []


def test_a_model_prints_its_tensors_its_summary_and_its_code(capsys):
    model = small("SofieKnown.onnx")
    model.Initialize()
    model.PrintRequiredInputTensors()
    model.PrintInitializedTensors()
    model.PrintIntermediateTensors()
    model.PrintDynamicTensors()
    model.PrintOutputTensors()
    model.PrintSummary()
    model.HeadInitializedTensors("b", 2)
    said = capsys.readouterr().out
    assert "Fully Specified Tensor name: x\ttype: float\tshape: [1,2]" in said
    assert "Summary of model SofieKnown" in said
    assert "data: [\n0.5 ,-1, ...]" in said
    model.Generate()
    model.PrintGenerated()
    assert capsys.readouterr().out == model.ReturnGenerated()


def test_weights_are_kept_in_a_root_file_when_it_is_asked_for():
    model = small("SofieKept.onnx")
    model.Generate(SOFIE.Options.kRootBinaryWeightFile)
    model.OutputGenerated()
    kept = ROOT.TFile.Open("SofieKept.root")
    assert list(kept.Get("SofieKept_weights").Get("tensor_b")) == BIAS.tolist()


def test_operators_of_other_types_and_weights_begun_elsewhere_are_refused():
    with pytest.raises(UnsupportedFeatureError, match="written for float only"):
        SOFIE.ROperator_Tanh["double"]
    with pytest.raises(UnsupportedFeatureError, match="given 12"):
        small("SofieAt.onnx").Generate(0, -1, 12)


def test_every_operator_is_made_by_its_name():
    assert SOFIE.ROperator_Sigmoid("float")("a", "b").outputs == ("b",)
    assert SOFIE.ROperator_Tanh("a", "b").inputs == ("a",)
    assert SOFIE.ROperator_Softmax(-1, "a", "b").axis == -1


def test_shapes_and_types_are_told_by_roots_helpers():
    assert SOFIE.ConvertShapeToLength([2, 3]) == 6
    assert SOFIE.ConvertShapeToString([2, 3]) == "{ 2 , 3 }"
    assert SOFIE.ConvertStringToType("float") == FLOAT
    assert SOFIE.ConvertTypeToString(FLOAT) == "float"


# the files


def _field(number: int, value) -> bytes:
    """A protocol buffer's field of at most 127 bytes: a small number, a float, text or bytes."""
    if isinstance(value, float):
        return bytes([number << 3 | 5]) + struct.pack("<f", value)
    if isinstance(value, int):
        return bytes([number << 3, value])
    data = value.encode() if isinstance(value, str) else value
    assert len(data) < 128
    return bytes([number << 3 | 2, len(data)]) + data


def _message(*fields) -> bytes:
    return b"".join(_field(number, value) for number, value in fields)


def onnx(path: str, inputs: str = "x") -> str:
    """The small network, and nodes that use up more inputs, as an ONNX file."""

    def given(name: str) -> bytes:
        shape = _message(*((1, _message((1, size))) for size in (1, 2)))
        return _message((1, name), (2, _message((1, _message((1, 1), (2, shape))))))

    def tensor(name: str, values) -> bytes:
        sizes = [(1, size) for size in values.shape]
        return _message(*sizes, (2, 1), (8, name), (9, values.tobytes()))

    turned = _message((1, "transB"), (3, 1))
    gemm = [(1, name) for name in ("x", "w", "b")]
    nodes = [_message(*gemm, (2, "h"), (4, "Gemm"), (5, turned)),
             _message((1, "h"), (2, "y"), (4, "Relu"))]  # fmt: skip
    graph = b"".join(
        [*(_field(1, one) for one in nodes), _field(5, tensor("w", WEIGHTS)),
         _field(5, tensor("b", BIAS)), *(_field(11, given(name)) for name in inputs),
         _field(12, _message((1, "y")))]
    )  # fmt: skip
    size = bytes([7 << 3 | 2, len(graph) & 127 | 128, len(graph) >> 7])
    with open(path, "wb") as out:
        out.write(size + graph)
    return path


def test_an_onnx_file_is_parsed_without_the_onnx_package():
    parser = SOFIE.RModelParser_ONNX()
    path = onnx("SofieParsed.onnx")
    assert parser.CheckModel(path)
    assert parser.IsRegisteredOperator("Gemm") and not parser.IsRegisteredOperator("Loop")
    assert "Relu" in list(parser.GetRegisteredOperators())
    assert list(parser.Parse(path).GetInputTensorNames()) == ["x"]


def test_a_reader_makes_a_files_session_and_answers_rows_and_tensors(capsys):
    reader = ROOT.TMVA.Experimental.RSofieReader(onnx("SofieRead.onnx"), [], 2)
    said = capsys.readouterr().out
    assert "Parsing SOFIE model SofieRead of type onnx" in said
    assert 'parser.Parse("SofieRead.onnx",true)' in said
    assert "Creating Inference function for model SofieRead" in said
    assert list(reader.Compute([1, 2])) == wanted([1, 2])
    table = ROOT.TMVA.Experimental.RTensor["float"](np.array([[1, 2], [3, -1]], np.float32))
    assert reader.Compute(table).array.tolist() == [wanted([1, 2]), wanted([3, -1])]
    with pytest.raises(RuntimeError, match="model requires 1"):
        reader.Compute([1, 2], [3, 4])


def test_a_readers_answers_are_a_vector_for_each_entry_of_a_frame():
    reader = ROOT.TMVA.Experimental.RSofieReader(onnx("SofieFrame.onnx"))
    compute = ROOT.TMVA.Experimental.Compute[2, "float"](reader)
    frame = ROOT.RDataFrame(3).Define("a", "float(rdfentry_)").Define("b", "float(1)")
    found = frame.Define("y", compute, ["a", "b"]).AsNumpy(["y"])["y"]
    assert [list(one) for one in found] == [wanted([at, 1]) for at in range(3)]


def test_a_reader_of_nothing_answers_nothing_and_one_of_too_many_inputs_is_refused():
    assert list(ROOT.TMVA.Experimental.RSofieReader().Compute([1])) == []
    with pytest.raises(RuntimeError, match="> 3 inputs"):
        ROOT.TMVA.Experimental.RSofieReader(onnx("SofieMany.onnx", "xpqr"))


def test_a_file_whose_code_does_not_compile_is_refused_by_its_header(monkeypatch):
    monkeypatch.setattr(type(ROOT.gInterpreter), "Declare", lambda self, code: False)
    with pytest.raises(RuntimeError, match="SofieBad_fromRSofieR"):
        ROOT.TMVA.Experimental.RSofieReader(onnx("SofieBad.onnx"))


def test_a_reader_gives_each_kind_of_file_to_its_parser(monkeypatch, capsys):
    asked = []

    def parsed(*given):
        asked.append(given)
        name = given[0].partition(".")[0]
        return engine.Parser().parse(onnx(f"{name}.onnx"))

    monkeypatch.setattr(engine, "parse_keras", parsed)
    monkeypatch.setattr(engine, "parse_pytorch", parsed)
    ROOT.TMVA.Experimental.RSofieReader("SofieK.keras", [[4, 2]], 1)
    assert "PyKeras.Parse('SofieK.keras',4)" in capsys.readouterr().out
    ROOT.TMVA.Experimental.RSofieReader("SofieT.pt", [[1, 2]], 1)
    assert 'PyTorch::Parse("SofieT.pt", {{ 1, 2}})' in capsys.readouterr().out
    SOFIE.PyTorch.Parse("SofieT.pt", [[1, 2]], [FLOAT])
    assert asked == [
        ("SofieK.keras", 4), ("SofieT.pt", [[1, 2]], None), ("SofieT.pt", [[1, 2]], [1]),
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("path", "error", "why"),
    [
        ("net.txt", RuntimeError, "not an ONNX or Keras or PyTorch file"),
        ("net.root", UnsupportedFeatureError, "streamed into a ROOT file is not read"),
        ("net.pt", RuntimeError, "input tensor shape is missing"),
    ],
)
def test_files_a_reader_cannot_read_are_refused(path, error, why):
    with pytest.raises(error, match=why):
        ROOT.TMVA.Experimental.RSofieReader(path)


# sessions in a frame


def test_a_functor_runs_a_session_on_a_frames_columns(capsys):
    name = declared("SofieFunctor")
    columns = [np.array([1, 3], np.float32), np.array([2, -1], np.float32)]
    first = [wanted([1, 2])[0], wanted([3, -1])[0]]
    functor = ROOT.TMVA.Experimental.SofieFunctor[2, name](0)
    assert [functor(0, *row) for row in zip(*columns, strict=True)] == first
    given = ROOT.TMVA.Experimental.SofieFunctor[2, ROOT.TMVA_SOFIE_SofieFunctor.Session]
    assert given(2, "SofieFunctor.dat")(1, 1.0, 2.0) == first[0]
    ROOT.gInterpreter.ProcessLine(
        f'TMVA::Experimental::SofieFunctor<2,{name}> f(0); printf("%g\\n", f(0, 1.f, 2.f));'
    )
    assert capsys.readouterr().out == f"{first[0]:g}\n"


def test_a_functor_of_a_session_nothing_declares_is_refused():
    with pytest.raises(UnsupportedFeatureError, match="no code run so far declares"):
        ROOT.TMVA.Experimental.SofieFunctor[2, "TMVA_SOFIE_Nowhere::Session"]


def test_the_names_a_generated_header_uses_are_all_there():
    assert set(layer.MEMBERS) >= {"Gemm_Call", "Fill", "Copy", "Relu", "ReadTensorFromStream"}
