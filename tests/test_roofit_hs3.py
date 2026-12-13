"""HS3: a workspace as JSON, written by the tool ROOT's own interface names.

The documents are ROOT 6.40.04's for the same workspaces. The tool itself is ``pyroofit``'s,
which tests it against ninety-five more of ROOT's; here is what ROOT's names make of it.
"""

from __future__ import annotations

import json

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.plugins import require
from xrdroot.roofit.hs3 import (
    JSONIO,
    Exporter,
    ExportKeys,
    Importer,
    ImportExpression,
    RooJSONFactoryWSTool,
)

ELEMENTS = (
    *("x[0,10]", "mu[5]", "sigma[1]", "c[-0.5,-2,-0.1]"),
    *("Gaussian::g(x,mu,sigma)", "Exponential::e(x,c)"),
)


def _workspace(*expressions):
    workspace = ROOT.RooWorkspace("w", "w")
    for expression in expressions or ELEMENTS:
        workspace.factory(expression)
    return workspace


def _document(workspace):
    return json.loads(RooJSONFactoryWSTool(workspace).exportJSONtoString())


def _axis(name, low=None, high=None):
    return {"name": name, "min": low, "max": high, "nbins": 100}


def test_a_workspace_goes_out_as_json_and_comes_back_as_objects():
    """The document keeps the observables, their ranges and the distributions over them."""
    text = RooJSONFactoryWSTool(_workspace()).exportJSONtoString()
    document = json.loads(text)
    root = {"name": "ROOT", "version": ROOT.gROOT.GetVersion()}
    assert document["metadata"] == {"hs3_version": "0.2", "packages": [root]}
    assert document["distributions"] == [
        {"name": "e", "type": "exponential_dist", "x": "x", "c": "c_exponential_inverted"},
        {"name": "g", "type": "gaussian_dist", "x": "x", "mean": "mu", "sigma": "sigma"},
    ]
    assert document["functions"] == [
        {"name": "c_exponential_inverted", "type": "generic", "expression": "-c"}
    ]
    axes = [_axis("c", -2.0, -0.1), _axis("mu"), _axis("sigma"), _axis("x", 0.0, 10.0)]
    domain = {"name": "default_domain", "type": "product_domain", "axes": axes}
    assert document["domains"] == [domain]
    assert document["parameter_points"] == [
        {
            "name": "default_values",
            "parameters": [
                {"name": "c", "value": -0.5},
                {"name": "x", "value": 5.0},
                {"name": "mu", "value": 5.0, "const": True},
                {"name": "sigma", "value": 1.0, "const": True},
            ],
        }
    ]

    back = ROOT.RooWorkspace("back", "back")
    RooJSONFactoryWSTool(back).importJSONfromString(text)
    assert [pdf.GetName() for pdf in back.allPdfs()] == ["e", "g"]
    assert back.obj("mu").getVal() == 5.0
    assert back.obj("g").sigma.GetName() == "sigma"
    assert RooJSONFactoryWSTool(back).exportJSONtoString() == text


def test_a_file_is_written_and_read_the_same_way(tmp_path):
    path = tmp_path / "workspace.json"
    assert ROOT.RooJSONFactoryWSTool(_workspace()).exportJSON(str(path))
    assert json.loads(path.read_text()) == _document(_workspace())
    other = ROOT.RooWorkspace("other", "other")
    assert ROOT.RooJSONFactoryWSTool(other).importJSON(str(path))
    assert other.obj("e") is not None


def test_an_unbounded_variable_is_written_as_null_rather_than_infinity():
    """JSON has no infinity, so a range ROOT leaves open is written as the absence of a bound."""
    workspace = _workspace("x[0,10]", "mu[5]", "sigma[1]", "Gaussian::g(x,mu,sigma)")
    axes = {axis["name"]: axis for axis in _document(workspace)["domains"][0]["axes"]}
    assert axes["sigma"]["min"] is None
    assert axes["sigma"]["max"] is None


def test_a_coefficient_list_and_a_uniform_pdf_survive_the_round_trip():
    workspace = ROOT.RooWorkspace("w", "w")
    for expression in ("x[0,1]", "a[0.5]", "b[-0.2]"):
        workspace.factory(expression)
    workspace.factory("Polynomial::p(x,{a,b})")
    workspace.factory("Chebychev::c(x,{a,b})")
    workspace.factory("Uniform::u(x)")
    text = RooJSONFactoryWSTool(workspace).exportJSONtoString()
    assert json.loads(text)["distributions"] == [
        {"name": "c", "type": "chebychev_dist", "x": "x", "coefficients": ["a", "b"]},
        {"name": "p", "type": "polynomial_dist", "x": "x", "coefficients": [1.0, "a", "b"]},
        {"name": "u", "type": "uniform_dist", "x": ["x"]},
    ]
    back = ROOT.RooWorkspace("back", "back")
    RooJSONFactoryWSTool(back).importJSONfromString(text)
    assert back.obj("p").coefs[0].GetName() == "a"
    assert back.obj("u").xs[0].GetName() == "x"


def test_a_pdf_this_tool_does_not_know_is_refused_in_a_sentence():
    """ROOT leaves it out of the document, and says so on the error stream alone."""
    workspace = _workspace("x[0,10]", "BreitWigner::bw(x,m[1],g[2])")
    with pytest.raises(UnsupportedFeatureError, match="know how to write a RooBreitWigner"):
        RooJSONFactoryWSTool(workspace).exportJSONtoString()


def test_a_type_the_document_names_but_this_tool_cannot_build_is_refused():
    document = {
        "metadata": {"hs3_version": "0.2"},
        "distributions": [{"name": "g", "type": "breitwigner_dist"}],
    }
    with pytest.raises(RuntimeError, match="no handling for type 'breitwigner_dist' implemented"):
        RooJSONFactoryWSTool(_workspace("x[0,1]")).importJSONfromString(json.dumps(document))


def test_a_tool_is_made_for_a_workspace():
    with pytest.raises(TypeError, match="argument"):
        RooJSONFactoryWSTool()


def test_the_tool_raises_what_it_is_told_is_wrong():
    with pytest.raises(RuntimeError, match="something else"):
        RooJSONFactoryWSTool.error("something else")


def test_every_tool_shares_one_configuration_and_makes_trees():
    config = RooJSONFactoryWSTool.config()
    assert config is RooJSONFactoryWSTool(_workspace()).config()
    assert config.allowExportInvalidNames is True
    assert config.allowSanitizeNames is True
    assert config.importNoDomainParametersAsRooConstVars is True
    tree = RooJSONFactoryWSTool.createNewJSONTree()
    assert type(tree.rootnode()).__name__ == "JSONNode"


def test_cleaning_a_workspace_makes_another_of_what_its_models_are_made_of():
    workspace = _workspace()
    workspace.factory("unused[3]")
    made = RooJSONFactoryWSTool.cleanWS(workspace)
    assert [pdf.GetName() for pdf in made.allPdfs()] == ["g", "e"]
    assert made.obj("mu").getVal() == 5.0
    assert not made.obj("unused")
    assert workspace.obj("unused").getVal() == 3.0


class _OfATest(Importer):
    """An importer of this test's own, which its name alone takes away again."""


def _importer_counts():
    return {key: len(some) for key, some in JSONIO.importers().items() if len(some)}


def test_the_jsonio_namespace_has_the_classes_one_is_written_from():
    names = ROOT.RooFit.JSONIO
    assert names is JSONIO
    assert (names.Exporter, names.Importer) == (Exporter, Importer)
    assert (names.ExportKeys, names.ImportExpression) == (ExportKeys, ImportExpression)


def test_the_jsonio_registry_keeps_importers_by_key():
    known = _importer_counts()
    assert JSONIO.registerImporter("of_a_test", _OfATest())
    assert _importer_counts() == {**known, "of_a_test": 1}
    assert JSONIO.removeImporters("_OfATest") == 1
    assert _importer_counts() == known


def test_the_helper_classes_describe_what_they_are():
    combined = RooJSONFactoryWSTool.CombinedData()
    assert (combined.name, dict(combined.components)) == ("", {})
    error = RooJSONFactoryWSTool.DependencyMissingError("parent", "child", "RooGaussian")
    assert (error.parent(), error.child(), error.classname()) == ("parent", "child", "RooGaussian")
    assert str(error) == "object 'parent' is missing dependency 'child' of type 'RooGaussian'"


def test_the_release_a_document_is_written_by_is_the_sessions():
    assert require("root.release", "default")() == ROOT.gROOT.GetVersion()
