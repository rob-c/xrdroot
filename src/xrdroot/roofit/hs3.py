"""HS3: a ``RooWorkspace`` written as JSON, and read back as one.

ROOT 6.40's HS3 interface is a JSON document with sections - ``distributions`` for the
density functions, ``domains`` for the observables, ``parameter_points`` for the values -
and one tool that walks a workspace into it and back out again. That is what this is:
``RooJSONFactoryWSTool(ws).exportJSONtoString()`` writes the document a reader can keep,
and ``importJSONfromString`` rebuilds the objects from one, so a workspace crosses a
process boundary as text the way ROOT's own ``hs3`` tools let it.
"""

from __future__ import annotations

import json
import math
import typing as _typing
from pathlib import Path
from typing import Any

from ..errors import UnsupportedFeatureError
from .detail import JSONTree
from .pdfs.basic import RooChebychev, RooExponential, RooGaussian, RooPolynomial, RooUniform
from .variables import RooRealVar

__all__ = ["JSONIO", "RooJSONFactoryWSTool"]

#: The HS3 document version this tool writes, as ROOT's own header names it.
HS3_VERSION = "0.1"

#: Each PDF this tool writes: its HS3 type name and the arguments that type takes, in ROOT's
#: order. A class that is not here cannot be exported, and the tool says which one and why.
TYPES = {
    "RooGaussian": ("gaussian_dist", ("x", "mean", "sigma")),
    "RooExponential": ("exponential_dist", ("x", "c")),
    "RooPolynomial": ("polynomial_dist", ("x", "coefList")),
    "RooChebychev": ("chebychev_dist", ("x", "coefList")),
    "RooUniform": ("uniform_dist", ("x",)),
}

#: The builders an imported document uses, by the HS3 type name it carries.
BUILDERS = {
    "gaussian_dist": RooGaussian,
    "exponential_dist": RooExponential,
    "polynomial_dist": RooPolynomial,
    "chebychev_dist": RooChebychev,
    "uniform_dist": RooUniform,
}


class ExportKeys:
    """``RooFit::JSONIO::ExportKeys``: the keys a container's entries are written under."""

    def __init__(self, name: str = "", keys: Any = ()) -> None:
        self.name = str(name)
        self.keys = list(keys)

    def __iter__(self) -> Any:
        return iter(self.keys)


class ImportExpression:
    """``RooFit::JSONIO::ImportExpression``: how one HS3 type is built from a document's node."""

    def __init__(self, type_name: str = "", args: Any = ()) -> None:
        self.type_name = str(type_name)
        self.args = list(args)

    def __iter__(self) -> Any:
        return iter(self.args)


class Exporter:
    """``RooFit::JSONIO::Exporter``: one class's writer, keyed by the type name it exports."""

    key = ""

    def exportObject(self, node: Any, obj: Any) -> bool:
        """Write ``obj`` into ``node``; a base exporter has nothing to write and says so."""
        raise UnsupportedFeatureError(
            f"the plain JSONIO exporter writes nothing; give it a class's own exporter keyed "
            f"by one of {sorted(TYPES)}"
        )

    def autoExportDependants(self, node: Any, obj: Any) -> bool:
        """Whether the objects ``obj`` depends on are written too - they are, by the tool."""
        node["dependants"] = {"name": str(getattr(obj, "GetName", lambda: "")())}
        return True


class Importer:
    """``RooFit::JSONIO::Importer``: one HS3 type's reader - the type name is its ``key``."""

    key = ""

    def importPdf(self, node: Any, workspace: Any) -> Any:
        """A PDF from its node, or a sentence naming the type this importer does not know."""
        raise UnsupportedFeatureError(
            f"the plain JSONIO importer builds no PDF; an importer answers one HS3 type, "
            f"one of {sorted(BUILDERS)}"
        )

    def importFunction(self, node: Any, workspace: Any) -> Any:
        """A function from its node: by name, since this importer builds no objects of its own."""
        return self.importArg(node, workspace)

    def importArg(self, node: Any, workspace: Any) -> Any:
        """An argument by name from the workspace it is being built in."""
        name = str(node.get("name", "")) if isinstance(node, dict) else str(node)
        found = workspace.obj(name)
        if found is None:
            raise UnsupportedFeatureError(
                f"the document names {name!r}, which this workspace does not hold; import the "
                f"domains and parameter points before the objects made from them"
            )
        return found


class JSONIO:
    """``RooFit::JSONIO``: the registry of exporters and importers, and the two base classes."""

    def __init__(self) -> None:
        self.Exporter = Exporter
        self.Importer = Importer
        self.ExportKeys = ExportKeys
        self.ImportExpression = ImportExpression
        self.exporters: dict[str, Any] = {}
        self.importers: dict[str, Any] = {}

    def registerExport(self, exporter: Any, key: str = "") -> None:
        """One class's writer, under the HS3 type name it exports."""
        self.exporters[str(key) or str(exporter)] = exporter

    def registerImport(self, importer: Any) -> None:
        """One HS3 type's reader, under the ``key`` it answers to."""
        self.importers[str(getattr(importer, "key", ""))] = importer


class RooJSONFactoryWSTool:
    """``RooJSONFactoryWSTool``: a workspace out to an HS3 document, and back in again."""

    classname = "RooJSONFactoryWSTool"

    class Config:
        """The tool's switches: whether the document carries a timestamp, and if it sorts."""

        def __init__(self) -> None:
            #: ROOT's own default: a document is a copy of the workspace, not a log of one.
            self.timestamps = False
            self.sort = False
            self.version = HS3_VERSION

    class CombinedData:
        """A dataset a document carries under several keys at once."""

        def __init__(self, name: str = "", entries: Any = ()) -> None:
            self.name = str(name)
            self.entries = list(entries)

    class DependencyMissingError(Exception):
        """An object the document names that the workspace has not got."""

        def __init__(self, child: str = "", parent: str = "", classname: str = "") -> None:
            self.child = str(child)
            self.parent = str(parent)
            self.classname = str(classname)
            super().__init__(f"{self.parent} needs {self.child}, which is not there")

    def __init__(self, workspace: Any = None) -> None:
        self.ws = workspace
        self._config = RooJSONFactoryWSTool.Config()
        self._jsonio = JSONIO()
        self.tree: JSONTree | None = None

    def config(self) -> RooJSONFactoryWSTool.Config:
        return self._config

    def jsonio(self) -> JSONIO:
        """The exporter and importer registry this tool writes and reads through."""
        return self._jsonio

    def error(self, message: str) -> _typing.NoReturn:
        """A message the tool refuses with, said as a full sentence like every other refusal."""
        raise UnsupportedFeatureError(
            f"{message}; write the objects this tool knows ({sorted(TYPES)}) or the document "
            f"will not be readable back"
        )

    def createNewJSONTree(self) -> JSONTree:
        """An empty document, ready to be filled a node at a time."""
        self.tree = JSONTree()
        return self.tree

    def exportJSONtoString(self) -> str:
        """The whole workspace as HS3 JSON text, indented the way ROOT writes its own."""
        return json.dumps(self._document(), indent=2, sort_keys=bool(self._config.sort))

    def exportJSON(self, filename: Any) -> None:
        """Write that text to a file, which is what a macro's ``exportJSON("ws.json")`` means."""
        Path(str(filename)).write_text(self.exportJSONtoString() + "\n", encoding="utf-8")

    def importJSONfromString(self, text: Any) -> None:
        """Build this tool's workspace's objects from HS3 JSON text."""
        if self.ws is None:
            self.error("no workspace was given to import into")
        document = json.loads(str(text))
        self._make_domains(document)
        self._make_parameter_points(document)
        self._make_distributions(document)

    def importJSON(self, filename: Any) -> None:
        """Read a file of that JSON and build the objects it describes."""
        self.importJSONfromString(Path(str(filename)).read_text(encoding="utf-8"))

    def cleanWS(self) -> None:
        """Empty the workspace, so an import into it starts from nothing.

        A workspace is emptied by dropping what it holds, which only it can do: one that cannot
        is refused here rather than left looking empty.
        """
        if self.ws is None:
            self.error("no workspace was given to clean")
        if not hasattr(self.ws, "remove"):
            raise UnsupportedFeatureError(
                "this workspace cannot drop the objects it holds, so it cannot be emptied; "
                "import into a new RooWorkspace instead"
            )
        for collection in (self.ws.allPdfs(), self.ws.allVars()):
            for one in list(collection):
                self.ws.remove(one)

    def _document(self) -> dict[str, Any]:
        if self.ws is None:
            self.error("no workspace was given to export")
        document: dict[str, Any] = {
            "metadata": {"hs3_version": HS3_VERSION},
            "distributions": {},
            "domains": {},
            "parameter_points": {"default_values": {}},
        }
        for var in self.ws.allVars():
            document["domains"][var.GetName()] = {
                "axes": [{"name": var.GetName(), "min": _min_of(var), "max": _max_of(var)}]
            }
            document["parameter_points"]["default_values"][var.GetName()] = _value_of(var)
        for pdf in self.ws.allPdfs():
            document["distributions"][pdf.GetName()] = self._exported(pdf)
        return document

    def _exported(self, pdf: Any) -> dict[str, Any]:
        kind = type(pdf).__name__
        if kind not in TYPES:
            self.error(f"this tool does not know how to write a {kind}")
        type_name, arguments = TYPES[kind]
        return {"type": type_name, **{one: _reference(pdf, kind, one) for one in arguments}}

    def _make_domains(self, document: dict[str, Any]) -> None:
        for name, domain in document.get("domains", {}).items():
            for axis in domain.get("axes", []):
                self._variable(name, axis.get("min", 0.0), axis.get("max", 1.0))

    def _make_parameter_points(self, document: dict[str, Any]) -> None:
        points = document.get("parameter_points", {}).get("default_values", {})
        for name, value in points.items():
            self._variable(name).setVal(float(value))

    def _make_distributions(self, document: dict[str, Any]) -> None:
        for name, written in document.get("distributions", {}).items():
            builder = BUILDERS.get(str(written.get("type", "")))
            if builder is None:
                self.error(f"the document names {written.get('type')!r}, which is not one of "
                           f"{sorted(BUILDERS)}")  # fmt: skip
            made = builder(name, name, *self._arguments(builder, written))
            self.ws.Import(made)

    def _arguments(self, builder: Any, written: dict[str, Any]) -> list[Any]:
        type_name = TYPES[builder.__name__][0]
        arguments: list[Any] = []
        for argument in TYPES[builder.__name__][1]:
            node = written.get(argument) or {}
            if type_name == "uniform_dist":
                arguments.append(self._collection(node))
            elif argument == "coefList":
                arguments.append(self._collection(node))
            else:
                arguments.append(self.ws.obj(str(node.get("name", ""))))
        return arguments

    def _collection(self, node: Any) -> Any:
        items = node if isinstance(node, list) else [node]
        return [self.ws.obj(str(item.get("name", ""))) for item in items]

    def _variable(self, name: str, low: float | None = None,
                  high: float | None = None) -> Any:  # fmt: skip
        found = self.ws.obj(name)
        if found is not None:
            return found
        made = (RooRealVar(name, name) if low is None or high is None
                else RooRealVar(name, name, float(low), float(high)))  # fmt: skip
        self.ws.Import(made)
        return made


def _value_of(var: Any) -> float:
    return float(var.getVal())


def _reference(pdf: Any, kind: str, argument: str) -> Any:
    """One argument of a PDF as the document names it: a list for a collection, else one name."""
    if kind == "RooUniform":
        #: A uniform PDF keeps its observables as a list named ``xs``, not ``x``.
        return [{"name": one.GetName()} for one in pdf.xs]
    if argument == "coefList":
        return [{"name": one.GetName()} for one in pdf.coefs]
    return {"name": getattr(pdf, argument).GetName()}


def _min_of(var: Any) -> float | None:
    """ROOT's lower bound, or ``None`` where it is infinite and JSON has no number for it."""
    low = float(var.getMin())
    return low if math.isfinite(low) else None


def _max_of(var: Any) -> float | None:
    high = float(var.getMax())
    return high if math.isfinite(high) else None
