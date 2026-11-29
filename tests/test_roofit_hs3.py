"""HS3: a workspace as JSON, written by the tool ROOT's own interface names."""

from __future__ import annotations

import json

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.roofit.hs3 import (
    JSONIO,
    Exporter,
    ExportKeys,
    Importer,
    ImportExpression,
    RooJSONFactoryWSTool,
)


def _workspace():
    workspace = ROOT.RooWorkspace("w", "w")
    for expression in ("x[0,10]", "mu[5]", "sigma[1]", "c[-0.5,-2,-0.1]"):
        workspace.factory(expression)
    workspace.factory("Gaussian::g(x,mu,sigma)")
    workspace.factory("Exponential::e(x,c)")
    return workspace


def test_a_workspace_goes_out_as_json_and_comes_back_as_objects():
    """The document keeps the observables, their ranges and the distributions over them."""
    text = RooJSONFactoryWSTool(_workspace()).exportJSONtoString()
    document = json.loads(text)
    assert document["metadata"]["hs3_version"]
    assert document["distributions"]["g"] == {
        "type": "gaussian_dist",
        "x": {"name": "x"},
        "mean": {"name": "mu"},
        "sigma": {"name": "sigma"},
    }
    assert document["domains"]["x"]["axes"][0] == {"name": "x", "min": 0.0, "max": 10.0}
    assert document["parameter_points"]["default_values"]["mu"] == 5.0

    back = ROOT.RooWorkspace("back", "back")
    RooJSONFactoryWSTool(back).importJSONfromString(text)
    assert [pdf.GetName() for pdf in back.allPdfs()] == ["g", "e"]
    assert back.obj("mu").getVal() == 5.0
    assert back.obj("g").sigma.GetName() == "sigma"
    assert json.loads(RooJSONFactoryWSTool(back).exportJSONtoString()) == document


def test_a_file_is_written_and_read_the_same_way(tmp_path):
    path = tmp_path / "workspace.json"
    tool = RooJSONFactoryWSTool(_workspace())
    tool.exportJSON(path)
    assert json.loads(path.read_text())["distributions"]["g"]["type"] == "gaussian_dist"
    other = ROOT.RooWorkspace("other", "other")
    RooJSONFactoryWSTool(other).importJSON(path)
    assert other.obj("e") is not None


def test_an_unbounded_variable_is_written_as_null_rather_than_infinity():
    """JSON has no infinity, so a range ROOT leaves open is written as the absence of a bound."""
    workspace = ROOT.RooWorkspace("w", "w")
    workspace.factory("x[0,10]")
    workspace.factory("mu[5]")
    workspace.factory("sigma[1]")
    workspace.factory("Gaussian::g(x,mu,sigma)")
    axis = json.loads(RooJSONFactoryWSTool(workspace).exportJSONtoString())["domains"]["sigma"]
    assert axis["axes"][0]["min"] is None
    assert axis["axes"][0]["max"] is None


def test_a_coefficient_list_and_a_uniform_pdf_survive_the_round_trip():
    workspace = ROOT.RooWorkspace("w", "w")
    for expression in ("x[0,1]", "a[0.5]", "b[-0.2]"):
        workspace.factory(expression)
    workspace.factory("Polynomial::p(x,{a,b})")
    workspace.factory("Chebychev::c(x,{a,b})")
    workspace.factory("Uniform::u(x)")
    text = RooJSONFactoryWSTool(workspace).exportJSONtoString()
    back = ROOT.RooWorkspace("back", "back")
    RooJSONFactoryWSTool(back).importJSONfromString(text)
    assert back.obj("p").coefs[0].GetName() == "a"
    assert back.obj("u").xs[0].GetName() == "x"


def test_a_pdf_this_tool_does_not_know_is_refused_in_a_sentence():
    workspace = ROOT.RooWorkspace("w", "w")
    workspace.factory("x[0,10]")
    workspace.factory("Poisson::pois(x,mu[2])")
    with pytest.raises(UnsupportedFeatureError, match="does not know how to write a RooPoisson"):
        RooJSONFactoryWSTool(workspace).exportJSONtoString()


def test_a_type_the_document_names_but_this_tool_cannot_build_is_refused():
    with pytest.raises(UnsupportedFeatureError, match="not one of"):
        RooJSONFactoryWSTool(ROOT.RooWorkspace("w", "w")).importJSONfromString(
            json.dumps({"distributions": {"g": {"type": "argus_dist"}}})
        )


def test_an_import_needs_a_workspace_to_import_into():
    with pytest.raises(UnsupportedFeatureError, match="no workspace was given to import"):
        RooJSONFactoryWSTool().importJSONfromString("{}")
    with pytest.raises(UnsupportedFeatureError, match="no workspace was given to export"):
        RooJSONFactoryWSTool().exportJSONtoString()


def test_the_tool_says_which_objects_it_could_write():
    with pytest.raises(UnsupportedFeatureError, match="RooGaussian"):
        RooJSONFactoryWSTool(_workspace()).error("something else")


def test_sorted_output_and_a_configured_version():
    tool = RooJSONFactoryWSTool(_workspace())
    tool.config().sort = True
    assert tool.config().timestamps is False
    assert tool.config().version
    assert next(iter(json.loads(tool.exportJSONtoString()))) == "distributions"
    tree = tool.createNewJSONTree()
    assert type(tree.rootnode()).__name__ == "JSONNode"
    assert isinstance(tool.jsonio(), JSONIO)


def test_cleaning_a_workspace_needs_one_that_can_drop_what_it_holds():
    """Emptying is the workspace's own work: a tool refuses rather than pretend it happened."""
    with pytest.raises(UnsupportedFeatureError, match="cannot drop the objects it holds"):
        RooJSONFactoryWSTool(_workspace()).cleanWS()
    with pytest.raises(UnsupportedFeatureError, match="no workspace was given to clean"):
        RooJSONFactoryWSTool().cleanWS()


class _Droppable:
    """A workspace that can drop what it holds, which RooWorkspace itself cannot."""

    def __init__(self) -> None:
        self.vars = ["x"]
        self.pdfs = ["g"]
        self.dropped: list[str] = []

    def allPdfs(self) -> list[str]:
        return self.pdfs

    def allVars(self) -> list[str]:
        return self.vars

    def remove(self, one: str) -> None:
        self.dropped.append(one)


def test_cleaning_drops_every_object_a_workspace_holds():
    workspace = _Droppable()
    RooJSONFactoryWSTool(workspace).cleanWS()
    assert sorted(workspace.dropped) == ["g", "x"]


def test_the_jsonio_registry_keeps_exporters_and_importers_by_key():
    registry = JSONIO()
    registry.registerExport(Exporter(), "gaussian_dist")
    registry.registerImport(Importer())
    assert "gaussian_dist" in registry.exporters
    assert "" in registry.importers
    assert registry.Exporter is Exporter and registry.Importer is Importer
    assert registry.ExportKeys is ExportKeys and registry.ImportExpression is ImportExpression


def test_a_base_exporter_and_importer_refuse_rather_than_pretend():
    with pytest.raises(UnsupportedFeatureError, match="writes nothing"):
        Exporter().exportObject({}, object())
    node: dict[str, object] = {}
    assert Exporter().autoExportDependants(node, _workspace().obj("g")) is True
    assert node["dependants"] == {"name": "g"}
    with pytest.raises(UnsupportedFeatureError, match="builds no PDF"):
        Importer().importPdf({}, None)


def test_an_importer_reads_an_argument_by_the_name_the_document_holds():
    workspace = _workspace()
    assert Importer().importArg({"name": "mu"}, workspace).GetName() == "mu"
    assert Importer().importFunction({"name": "mu"}, workspace).GetName() == "mu"
    assert Importer().importArg("mu", workspace).GetName() == "mu"
    with pytest.raises(UnsupportedFeatureError, match="does not hold"):
        Importer().importArg({"name": "nowhere"}, workspace)


def test_the_two_small_namespaces_hold_what_they_are_given():
    assert list(ExportKeys("n", ["a"])) == ["a"]
    assert list(ImportExpression("gaussian_dist", ["x"])) == ["x"]


def test_the_nested_helpers_describe_what_they_are():
    config = RooJSONFactoryWSTool.Config()
    assert (config.sort, config.timestamps) == (False, False)
    combined = RooJSONFactoryWSTool.CombinedData("d", ["a", "b"])
    assert (combined.name, combined.entries) == ("d", ["a", "b"])
    error = RooJSONFactoryWSTool.DependencyMissingError("child", "parent", "RooGaussian")
    assert (error.child, error.parent, error.classname) == ("child", "parent", "RooGaussian")
    assert "parent needs child" in str(error)
