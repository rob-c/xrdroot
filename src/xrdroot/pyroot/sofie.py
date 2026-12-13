"""``TMVA::Experimental::SOFIE``: a trained network turned into C++, and that C++ run here.

A parser reads a model - of ONNX, Keras or PyTorch - into an :class:`RModel`, which writes a
header and a file of weights as ROOT writes them. The header is C++ that xrdroot translates like
any other, so ``#include "Model.hxx"`` gives its ``Session``, whose ``infer`` calls the functions
of this namespace. :class:`RSofieReader` does all of that for a file at once, and
``SofieFunctor`` makes of a session what a data frame can call.
"""

from __future__ import annotations

import enum
import os
import sys
from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np

from ..errors import UnsupportedFeatureError
from ..tmva import sofie as _sofie
from .core.declared import find_class
from .stl import std

__all__ = ["MEMBERS", "RModel", "RSofieReader", "SofieFunctor"]

ETensorType = _sofie.TensorType


class Options(enum.IntFlag):
    """``SOFIE::Options``, by ROOT's names."""

    kDefault = 0x0
    kNoSession = 0x1
    kNoWeightFile = 0x2
    kRootBinaryWeightFile = 0x4
    kGNN = 0x8
    kGNNComponent = 0x10


def _templated(build: Any) -> Any:
    """A function template: ``f["float"](...)``, ``f("float")(...)`` or ``f(...)`` outright.

    Every operator is written for ``float``, so another type is refused by its name.
    """

    class _Template:
        def __getitem__(self, kind: Any) -> Any:
            if _kind(kind) != ETensorType.FLOAT:
                raise UnsupportedFeatureError(
                    f"SOFIE's operators are written for float only, as ROOT's are: {kind} is not "
                    'supported, so ask for the operator with ["float"]'
                )
            return build

        def __call__(self, *args: Any) -> Any:
            return self[args[0]] if len(args) == 1 else build(*args)

    return _Template()


def _kind(kind: Any) -> Any:
    """A tensor type from a C++ name, or a Python type that stands for one."""
    return _sofie.type_of_name(kind if isinstance(kind, str) else getattr(kind, "__name__", ""))


def _gemm(alpha: float, beta: float, turn_a: int, turn_b: int, *names: Any) -> Any:
    """``ROperator_Gemm(alpha, beta, transA, transB, A, B[, C], Y)``."""
    *read, made = (str(name) for name in names)
    return _sofie.Gemm(
        tuple(read), made, alpha=alpha, beta=beta, turned=(bool(turn_a), bool(turn_b))
    )


def _softmax(axis: int, read: Any, made: Any, logarithm: bool = False) -> Any:
    return _sofie.Softmax(int(axis), str(read), str(made), bool(logarithm))


def _numbers(name: str, values: Iterable[Any]) -> Any:
    return std.vector[name](list(values))


class _InitializedTensor:
    """``AddInitializedTensor<T>(name, shape, data)``, or with the type as an argument."""

    def __init__(self, model: Any) -> None:
        self._model = model

    def __getitem__(self, kind: Any) -> Any:
        return lambda name, shape, data: self(name, _kind(kind), shape, data)

    def __call__(self, name: Any, kind: int, shape: Iterable[int], data: Any) -> None:
        self._model.add_initialized(str(name), kind, [int(one) for one in shape], data)


class _TensorData:
    """``GetTensorData<T>(name)``: a weight's values, and none of what is no weight."""

    def __init__(self, model: Any) -> None:
        self._model = model

    def __getitem__(self, kind: Any) -> Any:
        def values(name: Any) -> Any:
            held = self._model.initialized
            found = held[str(name)].data.tolist() if str(name) in held else []
            return _numbers(str(kind), found)

        return values


class RModel:
    """``SOFIE::RModel``: a network's operators and tensors, which it writes as a header."""

    def __init__(self, name: Any = "", parsed: Any = "", model: Any = None) -> None:
        self._model = _sofie.Model(str(name), str(parsed)) if model is None else model
        self.AddInitializedTensor = _InitializedTensor(self._model)
        self.GetTensorData = _TensorData(self._model)

    # making it

    def AddInputTensorInfo(self, name: Any, kind: int, shape: Iterable[Any]) -> None:
        self._model.add_input(str(name), kind, list(shape))

    def AddInputTensorName(self, name: Any) -> None:
        self._model.add_input_name(str(name))

    def AddOutputTensorNameList(self, names: Iterable[Any]) -> None:
        self._model.set_outputs([str(name) for name in names])

    def AddOperator(self, operator: Any, order_execution: int = -1) -> None:
        """The next operator, or the one to be run at a place. A ``unique_ptr`` gives up its own."""
        held = operator if isinstance(operator, _sofie.Operator) else operator.release()
        self._model.add_operator(held, int(order_execution))

    def AddNeededStdLib(self, name: Any) -> None:
        self._model.need_header(str(name))

    def AddBlasRoutines(self, names: Iterable[Any]) -> None:
        self._model.need_routines([str(name) for name in names])

    # what it knows

    def CheckIfTensorAlreadyExist(self, name: Any) -> bool:
        return bool(self._model.has(str(name)))

    def GetTensorShape(self, name: Any) -> Any:
        return _numbers("size_t", self._model.shape(_sofie.clean_name(str(name))))

    def GetTensorType(self, name: Any) -> Any:
        return self._model.kind(_sofie.clean_name(str(name)))

    def GetInputTensorNames(self) -> Any:
        return std.vector["std::string"](list(self._model.input_names))

    def GetOutputTensorNames(self) -> Any:
        return std.vector["std::string"](list(self._model.output_names))

    def IsInitializedTensor(self, name: Any) -> bool:
        return _sofie.clean_name(str(name)) in self._model.initialized

    def UseSession(self) -> bool:
        return bool(self._model.use_session)

    def Initialize(self, batchSize: int = -1, verbose: bool = False) -> None:
        self._model.initialize(int(batchSize), bool(verbose))

    # writing it

    def Generate(
        self, options: int = 0, batchSize: int = -1, pos: int = 0, verbose: bool = False
    ) -> None:
        """``Generate``: the header's text, for a batch size if the model leaves it open.

        ``pos`` is where the weights of a file of several begin, which no model written here has.
        """
        if pos:
            raise UnsupportedFeatureError(
                f"a model's weights begin where their file does, and Generate was given {pos} "
                "as the place they begin: write each model to a header of its own"
            )
        self._model.generate(int(options), int(batchSize), bool(verbose))

    def OutputGenerated(self, filename: Any = "", append: bool = False) -> None:
        """The header and, beside it, the weights, as text or as vectors in a ROOT file."""
        _sofie.weights.output(self._model, str(filename), bool(append), _write_vectors)

    def ReturnGenerated(self) -> str:
        return str(self._model.code)

    # printing it

    def PrintGenerated(self) -> None:
        sys.stdout.write(self._model.code)

    def PrintRequiredInputTensors(self) -> None:
        sys.stdout.write(self._model.describe_inputs())

    def PrintInitializedTensors(self) -> None:
        sys.stdout.write(self._model.describe_initialized())

    def PrintIntermediateTensors(self) -> None:
        sys.stdout.write(self._model.describe_intermediate())

    def PrintDynamicTensors(self) -> None:
        sys.stdout.write(self._model.describe_dynamic())

    def PrintOutputTensors(self) -> None:
        sys.stdout.write(self._model.describe_outputs())

    def PrintSummary(self) -> None:
        sys.stdout.write(self._model.describe_summary())

    def HeadInitializedTensors(self, name: Any, n_print: int = 50) -> None:
        sys.stdout.write(self._model.head(_sofie.clean_name(str(name)), int(n_print)))


def _write_vectors(path: str, folder: str, tensors: dict[str, Any]) -> None:
    """The weights as ``std::vector<float>`` s in a directory of a ROOT file, which is added to."""
    from .core.files import TFile

    target = TFile.Open(path, "UPDATE")
    directory = target.mkdir(folder, "", True)
    for name, values in tensors.items():
        directory.WriteObjectAny(_numbers("float", values), "std::vector<float>", name)
    target.Close()


class RModelParser_ONNX:
    """``SOFIE::RModelParser_ONNX``: models read from ONNX files."""

    def __init__(self) -> None:
        self._parser = _sofie.Parser()

    def Parse(self, filename: Any, verbose: bool = False) -> RModel:
        return RModel(model=self._parser.parse(str(filename), bool(verbose)))

    def CheckModel(self, filename: Any, verbose: bool = False) -> bool:
        return bool(self._parser.check(str(filename), bool(verbose)))

    def GetRegisteredOperators(self) -> Any:
        return std.vector["std::string"](self._parser.registered())

    def IsRegisteredOperator(self, name: Any) -> bool:
        return str(name) in self._parser.registered()


class PyKeras:
    """``SOFIE::PyKeras``: models read from the files Keras saves, by Keras itself."""

    @staticmethod
    def Parse(filename: Any, batch_size: int = 1) -> RModel:
        return RModel(model=_sofie.parse_keras(str(filename), int(batch_size)))


class PyTorch:
    """``SOFIE::PyTorch``: models read from the files TorchScript saves, by PyTorch itself."""

    @staticmethod
    def Parse(filename: Any, inputShapes: Any, inputDTypes: Any = None) -> RModel:
        shapes = [[int(one) for one in shape] for shape in inputShapes]
        kinds = None if inputDTypes is None else [int(one) for one in inputDTypes]
        return RModel(model=_sofie.parse_pytorch(str(filename), shapes, kinds))


class _GraphModel:
    """What ``RModel_GNN`` and ``RModel_GraphIndependent`` both do: be read, and be written."""

    _parse: Any

    def __init__(self, model: Any) -> None:
        self._model = model

    @classmethod
    def ParseFromMemory(cls, graph_module: Any, graph_data: Any, filename: str) -> _GraphModel:
        """A network of DeepMind's ``graph_nets``, for graphs no larger than ``graph_data``."""
        return cls(cls._parse(graph_module, graph_data, str(filename)))

    def Generate(self) -> None:
        """The header's text, and - already here - the file of weights."""
        self._model.generate()

    def OutputGenerated(self, filename: Any = "", append: bool = False) -> None:
        self._model.output(str(filename), bool(append))

    def ReturnGenerated(self) -> str:
        return str(self._model.code)

    def PrintGenerated(self) -> None:
        sys.stdout.write(self._model.code)

    def AddNeededStdLib(self, name: Any) -> None:
        self._model.need_header(str(name))

    def AddBlasRoutines(self, names: Iterable[Any]) -> None:
        self._model.need_routines([str(name) for name in names])


class RModel_GNN(_GraphModel):
    """``SOFIE::RModel_GNN``: a ``GraphNetwork``, whose nodes are told what their edges sum to."""

    _parse = staticmethod(_sofie.parse_network)

    @classmethod
    def ParseFromMemory(
        cls, graph_module: Any, graph_data: Any, filename: str = "gnn_network"
    ) -> _GraphModel:
        return super().ParseFromMemory(graph_module, graph_data, filename)


class RModel_GraphIndependent(_GraphModel):
    """``SOFIE::RModel_GraphIndependent``: nodes, edges and the whole each for themselves."""

    _parse = staticmethod(_sofie.parse_independent)

    @classmethod
    def ParseFromMemory(
        cls, graph_module: Any, graph_data: Any, filename: str = "graph_independent_network"
    ) -> _GraphModel:
        return super().ParseFromMemory(graph_module, graph_data, filename)


def _copy(*args: Any) -> Any:
    """``Copy(graph)``, a graph of its own, or ``Copy(to, from, size)`` of so many numbers."""
    return _sofie.copied(*args) if len(args) == 1 else _sofie.running.copy(*args)


_SOFIE = "TMVA::Experimental::SOFIE::"
#: The kinds of file :class:`RSofieReader` knows by their names, in the order it looks for them.
_FILES = (
    (".onnx", "ONNX"), (".h5", "Keras"), (".keras", "Keras"), (".pt", "PyTorch"), (".root", "ROOT"),
)  # fmt: skip


def _braced(shapes: Sequence[Sequence[int]]) -> str:
    """Shapes as ROOT writes them into the code it runs: ``{{ 2, 32}}``."""
    return "{" + ", ".join("{ " + ", ".join(map(str, one)) + "}" for one in shapes) + "}"


class _Job:
    """One file to be read: the code ROOT would have run for it, said when it is asked to be."""

    def __init__(self, path: str, shapes: list[list[int]], verbose: int) -> None:
        self.path, self.shapes, self.verbose = path, shapes, verbose
        found = [(path.find(suffix), kind) for suffix, kind in _FILES if suffix in path]
        if not found:
            raise RuntimeError("Input file is not an ONNX or Keras or PyTorch file")
        end, self.kind = found[0]
        self.name = path[path.rfind("/") + 1 : end]
        self.header, self.weights = (f"{self.name}_fromRSofieR.{one}" for one in ("hxx", "dat"))
        self.batch = max(shapes[0][0], 1) if shapes and shapes[0] else 1
        self.say(f"input model type is {self.kind}")
        self.say(f"Parsing SOFIE model {self.name} of type {path[end + 1 :]}")

    def say(self, text: str) -> None:
        if self.verbose:
            sys.stdout.write(f"{text}\n")

    def _steps(self, dot: str, quote: str, end: str) -> str:
        """The lines that write the header and print the model, in C++ or in Python."""
        kind = f"{_SOFIE}Options::kDefault".replace("::", dot)
        root = "ROOT." if dot == "." else ""
        lines = [
            f"model.Generate({root}{kind},{self.batch}, 0, {self.verbose})",
            f"model.OutputGenerated({quote}{self.header}{quote})",
        ]
        if self.verbose:
            what = ("RequiredInputTensors", "IntermediateTensors", "OutputTensors")
            lines += [f"model.Print{one}()" for one in what]
        if self.verbose > 1:
            lines.append("model.PrintGenerated()")
        return "".join(f"{line}{end}\n" for line in lines)

    def python(self) -> str:
        """What ROOT hands to a Python of its own to read a Keras file."""
        first = self.shapes[0][0] if self.shapes and self.shapes[0] else 1
        start = f"import ROOT\nmodel = ROOT.{_SOFIE.replace('::', '.')}PyKeras.Parse("
        return f"{start}'{self.path}',{first})\n{self._steps('.', chr(39), '')}"

    def cpp(self) -> str:
        """What ROOT hands to its interpreter to read any other file."""
        if self.kind == "ONNX":
            told = ",true" if self.verbose == 2 else ""
            start = f"{_SOFIE}RModelParser_ONNX parser ; \n"
            call = f'parser.Parse("{self.path}"{told})'
        else:
            start, call = "", f'{_SOFIE}PyTorch::Parse("{self.path}", {_braced(self.shapes)})'
        count = "int nInputs = model.GetInputTensorNames().size();\nreturn nInputs;\n}\n"
        return (
            f"{{\n{start}{_SOFIE}RModel model = {call}; \n{self._steps('::', chr(34), ';')}{count}"
        )

    def parsed(self) -> RModel:
        """The model of the file."""
        if self.kind == "ONNX":
            return RModelParser_ONNX().Parse(self.path, self.verbose == 2)
        if self.kind == "Keras":
            return PyKeras.Parse(self.path, self.batch)
        if self.kind == "ROOT":
            raise UnsupportedFeatureError(
                "RSofieReader reads a model from an ONNX, Keras or PyTorch file here: an RModel "
                "that was streamed into a ROOT file is not read, so give it the file the model "
                "was made from"
            )
        if not self.shapes:
            raise RuntimeError(
                "RSofieReader: cannot use SOFIE with PyTorch since the input tensor shape is "
                "missing and is needed by the PyTorch parser"
            )
        return PyTorch.Parse(self.path, self.shapes)

    def written(self) -> int:
        """Read the model, write its header and its weights; how many inputs it has."""
        self.say(f"generating the code with batch size = {self.batch} ...")
        if self.kind == "Keras":
            code = f'"""\n{self.python()}"""'
            self.say(f"executing python3 -c ......\n{code}")
        else:
            self.say(f"...ParserCode being executed...:\n{self.cpp()}")
        model = self.parsed()
        model.Generate(0, self.batch, 0, bool(self.verbose))
        model.OutputGenerated(self.header)
        if self.verbose:
            model.PrintRequiredInputTensors()
            model.PrintIntermediateTensors()
            model.PrintOutputTensors()
        if self.verbose > 1:
            model.PrintGenerated()
        return len(model.GetInputTensorNames())


class RSofieReader:
    """``RSofieReader(path, shapes, verbose)``: a model's file, read, written as C++ and run."""

    def __init__(self, path: Any = None, inputShapes: Any = (), verbose: int = 0) -> None:
        self._session: Any = None
        self._inputs = 0
        if path is not None:
            self.Load(path, inputShapes, verbose)

    def Load(self, path: Any, inputShapes: Any = (), verbose: int = 0) -> None:
        """``Load``: the model of a file, whose code is kept beside as ``<name>_fromRSofieR``."""
        job = _Job(str(path), [[int(one) for one in shape] for shape in inputShapes], int(verbose))
        self._inputs = job.written()
        job.say("Model Header file is generated!")
        if self._inputs > 3:
            raise RuntimeError("RSofieReader does not yet support model with > 3 inputs")
        job.say(f"compile generated code from file {job.header}")
        job.say(f"Creating Inference function for model {job.name}")
        self._session = _session(job)

    def Compute(self, *given: Any) -> Any:
        """The model's answer for a vector an input - or for each row of an ``RTensor``."""
        if self._session is None:
            return _numbers("float", [])
        table = getattr(given[0], "array", None) if len(given) == 1 else None
        if table is not None:
            return type(given[0])(np.asfortranarray(self._answer(table)))
        if len(given) != self._inputs:
            raise RuntimeError(f"Wrong number of inputs - model requires {self._inputs}")
        arrays = [np.asarray(list(one), dtype=np.float32) for one in given]
        return self._session.infer(*arrays)

    def _answer(self, table: Any) -> Any:
        """Each row's answers, for ``TMVA::Experimental::Compute`` as much as for a tensor."""
        rows = np.ascontiguousarray(table, dtype=np.float32)
        return np.array([list(self._session.infer(row)) for row in rows], dtype=np.float32)


def _session(job: _Job) -> Any:
    """The session of the code just written, declared to the interpreter as ROOT declares it."""
    from .. import pyroot as ROOT

    path = os.path.abspath(job.header)
    if not ROOT.gInterpreter.Declare(f'#include "{path}"'):
        raise RuntimeError(
            "RSofieReader: error compiling inference code and creating session class\n"
            f'#include "{job.header}"'
        )
    return getattr(ROOT, f"TMVA_SOFIE_{job.name}").Session(job.weights)


class _SofieFunctor:
    """``SofieFunctor<N, Session>(nslots, weights)``: a session a slot, as a frame calls them."""

    def __getitem__(self, given: Any) -> Any:
        count, named = given
        session = find_class(named) if isinstance(named, str) else named
        if session is None:
            raise UnsupportedFeatureError(
                f"SofieFunctor was asked for a session of {named}, which no code run so far "
                "declares: include the header that SOFIE wrote for the model first"
            )
        return lambda nslots=0, weights="": _sofie.running.Functor(
            int(count), session, int(nslots), str(weights)
        )


SofieFunctor = _SofieFunctor()

#: ``SOFIE``'s functions and classes: those a program calls, and those the generated code does.
MEMBERS: dict[str, Any] = {
    "ConvertShapeToLength": lambda shape: _sofie.length([int(one) for one in shape]),
    "ConvertShapeToString": lambda shape: _sofie.described([int(one) for one in shape]),
    "ConvertStringToType": lambda name: _sofie.type_of_name(str(name)),
    "ConvertTypeToString": lambda kind: _sofie.type_name(int(kind)),
    "Concatenate": _sofie.concatenated,
    "Copy": _copy,
    "ETensorType": ETensorType,
    "Fill": _sofie.running.fill,
    "GNN_Data": _sofie.GraphData,
    "Gemm_Call": _sofie.running.gemm_call,
    "MemoryResult": _sofie.running.MemoryPlan,
    "Options": Options,
    "OrganizeMemory": _sofie.running.organize_memory,
    "PyKeras": PyKeras,
    "PyTorch": PyTorch,
    "RModel": RModel,
    "RModelParser_ONNX": RModelParser_ONNX,
    "RModel_GNN": RModel_GNN,
    "RModel_GraphIndependent": RModel_GraphIndependent,
    "ROperator_Gemm": _templated(_gemm),
    "ROperator_Relu": _templated(lambda read, made: _sofie.Relu(str(read), str(made))),
    "ROperator_Sigmoid": _templated(lambda read, made: _sofie.Sigmoid(str(read), str(made))),
    "ROperator_Softmax": _softmax,
    "ROperator_Tanh": _templated(lambda read, made: _sofie.Tanh(str(read), str(made))),
    "ReadTensorFromStream": _sofie.running.read_tensor,
    "Relu": _sofie.running.relu,
    "SingleDim": _sofie.running.SingleDim,
    "TensorDims": _sofie.running.TensorDims,
    "TensorLifeInfo": _sofie.running.TensorLife,
    "makeDims": _sofie.running.make_dims,
}
