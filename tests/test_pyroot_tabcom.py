"""TTabCom: ROOT's prompt completer, against the class names xrdroot exposes."""

from __future__ import annotations

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.pycint.runtime import array, text_into
from xrdroot.pyroot.core import tabcom
from xrdroot.pyroot.core.system import gSystem


def _complete(prefix: str) -> list[str]:
    """The class names TTabCom::Hook writes for ``prefix``, as a list."""
    completed = array("char", 128)
    text_into(completed, prefix)
    output = ROOT.std.ostringstream()
    ROOT.TTabCom().Hook(completed, Cell(len(prefix), "int"), output)
    return output.str().splitlines()


def test_tabcom_hook_writes_sorted_unique_class_names_for_the_prefix() -> None:
    names = _complete("TObj")
    assert names == [
        "TObjArray",
        "TObjArrayIter",
        "TObjString",
        "TObject",
        "TObjectDrawable",
        "TObjectRefSpy",
        "TObjectSpy",
        "TObjectTable",
    ]
    assert "TObjLink" not in names
    assert "TObjOptLink" not in names


def test_tabcom_hook_drops_an_alias_that_names_the_same_class() -> None:
    names = _complete("TH1")
    assert names == ["TH1", "TH1C", "TH1D", "TH1F", "TH1I", "TH1L", "TH1S"]


def test_tabcom_hook_lists_a_class_registered_by_a_loaded_root_library(
    monkeypatch,
) -> None:
    monkeypatch.setattr(gSystem, "GetLibraries", lambda *args, **kwargs: "libCore libGed")
    assert "TH1Editor" in _complete("TH1")


def test_tabcom_hook_leaves_out_a_class_of_an_unloaded_root_library(
    monkeypatch,
) -> None:
    monkeypatch.setattr(gSystem, "GetLibraries", lambda *args, **kwargs: "libCore")
    assert "TH1Editor" not in _complete("TH1")
    assert tabcom.gTabCom is None
