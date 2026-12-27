"""``ROOT.RooFit``: the namespace of command arguments, message levels and topics.

``RooFit.Save()``, ``RooFit.LineColor(kRed)``, ``RooFit.Range("signal")`` -
each makes a :class:`~xrdroot.roofit.cmdargs.RooCmdArg` of its name and
arguments, which every method of :mod:`xrdroot.roofit` reads. The
namespace also holds ``RooFit.INFO`` and the other levels, ``RooFit.Fitting``
and the other topics, and ``RooFit.RooConst``.
"""

from __future__ import annotations

from typing import Any

from ...roofit import hs3, messages
from ...roofit.cmdargs import RooCmdArg
from ...roofit.variables import RooConstVar
from . import batch, multiprocess, teststatistics

__all__ = ["RooFit", "COMMANDS"]

#: Every command function of ``RooGlobalFunc.h`` this namespace makes.
COMMANDS = (
    "AddTo",
    "AllBinned",
    "Asimov",
    "Asymmetry",
    "AsymptoticError",
    "AutoBinned",
    "AutoBinning",
    "AutoPrecision",
    "AutoRange",
    "AutoSymBinning",
    "AutoSymRange",
    "AxisLabel",
    "BaseClassName",
    "BatchMode",
    "Binned",
    "Binning",
    "Bins",
    "BootStrapData",
    "ClassName",
    "CloneData",
    "Color",
    "Columns",
    "Components",
    "Conditional",
    "ConditionalObservables",
    "Constrain",
    "Cut",
    "CutRange",
    "DataError",
    "DrawOption",
    "Efficiency",
    "Embedded",
    "EvalBackend",
    "EvalErrorValue",
    "EvalErrorWall",
    "EventRange",
    "ExpectedData",
    "Extended",
    "ExternalConstraints",
    "FillColor",
    "FillStyle",
    "FitGauss",
    "FitModel",
    "FitOptions",
    "FixedPrecision",
    "Format",
    "Frame",
    "FrameBins",
    "FrameRange",
    "GenBinned",
    "GlobalObservables",
    "GlobalObservablesSource",
    "GlobalObservablesTag",
    "Hesse",
    "Import",
    "ImportFromFile",
    "Index",
    "InitialHesse",
    "Integrate",
    "IntegrateBins",
    "IntegratedObservables",
    "IntrinsicBinning",
    "Invisible",
    "Label",
    "LatexStyle",
    "LatexTableStyle",
    "Layout",
    "LineColor",
    "LineStyle",
    "LineWidth",
    "Link",
    "MarkerColor",
    "MarkerSize",
    "MarkerStyle",
    "MaxCalls",
    "Minimizer",
    "Minos",
    "ModularL",
    "MoveToBack",
    "MultiArg",
    "Name",
    "NoRecursion",
    "NormSet",
    "Normalization",
    "NormRange",
    "NumCPU",
    "NumEvents",
    "NumIntConfig",
    "ObjectName",
    "Offset",
    "Optimize",
    "OutputFile",
    "OutputStream",
    "OwnLinked",
    "Parameters",
    "Precision",
    "Prefix",
    "PrintEvalErrors",
    "PrintLevel",
    "ProjWData",
    "Project",
    "ProjectionRange",
    "ProtoData",
    "Range",
    "RecoverFromUndefinedRegions",
    "RecycleConflictNodes",
    "RefreshNorm",
    "Rename",
    "RenameAllNodes",
    "RenameAllVariables",
    "RenameAllVariablesExcept",
    "RenameConflictNodes",
    "RenameVariable",
    "Rescale",
    "Restrict",
    "Save",
    "Scaling",
    "ScanAllCdf",
    "ScanNoCdf",
    "ScanNumCdf",
    "ScanParameters",
    "SelectVars",
    "ShiftToZero",
    "ShowAsymError",
    "ShowConstants",
    "ShowError",
    "ShowName",
    "ShowProgress",
    "ShowUnit",
    "ShowValue",
    "Sibling",
    "Silence",
    "Slice",
    "SplitParam",
    "SplitParamConstrained",
    "SplitRange",
    "StoreAsymError",
    "StoreError",
    "Strategy",
    "SumCoefRange",
    "SumW2Error",
    "SupNormSet",
    "SelectCompSet",
    "SliceCat",
    "TLatexStyle",
    "TagName",
    "Timer",
    "Title",
    "Topic",
    "VLines",
    "VerbatimName",
    "Verbose",
    "VisualizeError",
    "Warnings",
    "Weight",
    "WeightVar",
    "What",
    "XErrorSize",
    "YVar",
    "ZVar",
)


#: Commands whose PyROOT form accepts any number of RooFit objects and collects them.
_VARIADIC = frozenset((
    "ConditionalObservables",
    "Constrain",
    "ExternalConstraints",
    "GlobalObservables",
))


def _command(name: str) -> Any:
    def made(*args: Any, **kwargs: Any) -> RooCmdArg:
        for first in ("var", "what"):  # YVar(var=y, ...), Format(what="NE", ...): PyROOT's names
            if first in kwargs:
                args = (kwargs.pop(first), *args)
        if kwargs:  # FitOptions(Save=True), Format("NE", AutoPrecision=1)...
            from ...roofit.cmdargs import make

            args = args + tuple(make(key, value) for key, value in kwargs.items())
        if name in _VARIADIC and len(args) > 1:
            return RooCmdArg(name, list(args))
        return RooCmdArg(name, *args)

    made.__name__ = made.__qualname__ = name
    made.__doc__ = f"``RooFit::{name}(...)``: the ``{name}`` command argument."
    return made


#: ``RooFit::EvalBackend``'s backends, by name, and the number ``value()`` gives each.
BACKENDS = {"legacy": 0, "cpu": 1, "cuda": 2, "codegen": 3, "codegen_no_grad": 4}


class _Name(str):
    """A command's name, which an ``EvalBackend``'s ``name()`` calls for its backend's."""

    backend = ""

    def __call__(self) -> str:
        return self.backend


class EvalBackend(RooCmdArg):
    """``RooFit::EvalBackend("cpu")``, or ``EvalBackend::Cpu()``: the command saying how a
    likelihood is evaluated. Every backend evaluates the same numbers here."""

    class Value:
        """``EvalBackend::Value``: the backends as the enum's members, by their names."""

        Legacy = "legacy"
        Cpu = "cpu"
        Cuda = "cuda"
        Codegen = "codegen"
        CodegenNoGrad = "codegen_no_grad"

    def __init__(self, backend: Any = "cpu") -> None:
        if isinstance(backend, EvalBackend):
            text = backend._backend
        elif isinstance(backend, int) and not isinstance(backend, bool):
            text = next((name for name, value in BACKENDS.items() if value == backend), "")
        else:
            text = str(backend).lower()
        if text not in BACKENDS:
            raise ValueError(f"'{backend}' is not one of RooFit's backends: {', '.join(BACKENDS)}")
        super().__init__("EvalBackend", text)
        self.name = _Name("EvalBackend")
        self.name.backend = text
        self._backend: str = text

    def value(self, index: int = -1, default: Any = None) -> Any:
        """``value()``: the backend's number; ``value(i)`` the command's ``i``-th value."""
        return BACKENDS[self._backend] if index < 0 else super().value(index, default)

    @staticmethod
    def Legacy() -> EvalBackend:
        return EvalBackend("legacy")

    @staticmethod
    def Cpu() -> EvalBackend:
        return EvalBackend("cpu")

    @staticmethod
    def Cuda() -> EvalBackend:
        return EvalBackend("cuda")

    @staticmethod
    def Codegen() -> EvalBackend:
        return EvalBackend("codegen")

    @staticmethod
    def CodegenNoGrad() -> EvalBackend:
        return EvalBackend("codegen_no_grad")

    @staticmethod
    def defaultValue() -> int:
        return _BackendValue("cpu")


class _BackendValue(int, EvalBackend):
    """``EvalBackend::defaultValue()``: ROOT's enum value, usable both as its number and
    as the command a C++ variable declared ``EvalBackend backend = ...`` is implicitly
    made into."""

    def __new__(cls, backend: str) -> _BackendValue:
        return int.__new__(cls, BACKENDS[backend])

    def __init__(self, backend: str) -> None:
        EvalBackend.__init__(self, backend)

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, str):
            return self._backend == other.lower()
        return int.__eq__(self, other)

    def __ne__(self, other: Any) -> bool:
        return not self.__eq__(other)

    __hash__ = int.__hash__


class _Namespace:
    """``RooFit``: a namespace, as C++ has one."""

    def __init__(self) -> None:
        for name in COMMANDS:
            setattr(self, name, _command(name))
        self.EvalBackend = EvalBackend
        for number, name in messages.LEVELS.items():
            setattr(self, name, number)
        for name, bit in messages.TOPICS.items():
            setattr(self, name, bit)
        #: ``RooFit::Detail``: the JSON document RooFit's own writers build, and the
        #: normalisation-set template a compiled model is made with.
        self.Detail = batch.Detail
        #: ``RooFit::Evaluator``: a compiled model evaluated over a batch of columns.
        self.Evaluator = batch.Evaluator
        #: ``RooFit::BatchModeDataHelpers``: a dataset's columns as spans by variable name.
        self.BatchModeDataHelpers = batch.BatchModeDataHelpers
        #: ``RooFit::JSONIO``: the exporters and importers an HS3 document is written through.
        self.JSONIO = hs3.JSONIO
        #: ``RooFit::MultiProcess``: the multiprocess configuration ROOT's tests set.
        self.MultiProcess = multiprocess.MultiProcess
        #: ``RooFit::TestStatistics``: the likelihood wrappers a minimiser can drive.
        self.TestStatistics = teststatistics.TestStatistics
        self.NumIntegration = messages.TOPICS["NumericIntegration"]
        self.Raw, self.Relative, self.NumEvent, self.RelativeExpected = 0, 1, 2, 3

    @staticmethod
    def RooConst(value: float) -> RooConstVar:
        """``RooFit::RooConst``: a constant, named after its value."""
        from ...roofit.pdfs.basic import ref

        return ref(float(value))  # type: ignore[no-any-return]

    @staticmethod
    def bindFunction(*args: Any) -> Any:
        """``RooFit::bindFunction``: a function of numbers, or a ``TF1``, as a RooFit function."""
        from ...roofit.bindings import bind_function

        return bind_function(*args)

    @staticmethod
    def bindPdf(*args: Any) -> Any:
        """``RooFit::bindPdf``: a function of numbers, or a ``TF1``, as a RooFit density."""
        from ...roofit.bindings import bind_pdf

        return bind_pdf(*args)

    @property
    def ModelConfig(self) -> Any:
        """``RooFit::ModelConfig``: RooFit's own since ROOT 6.30, and RooStats' by that name."""
        from ...roostats.modelconfig import ModelConfig

        return ModelConfig

    def __repr__(self) -> str:
        return "<namespace RooFit>"


#: ``ROOT.RooFit``.
RooFit = _Namespace()
