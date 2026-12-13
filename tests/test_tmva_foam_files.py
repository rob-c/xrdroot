"""The file a PDE-Foam is kept in: ``TMVA::PDEFoam`` objects, as ROOT streams and reads them."""

from __future__ import annotations

import numpy as np

import xrdroot
import xrdroot.pyroot as ROOT
from tmvafitsupport import REGRESSION, regression_loader
from tmvasupport import classify, session, weights
from xrdroot.pyroot.tmvafoams import write_foams
from xrdroot.tmva.foam import Density, Foam
from xrdroot.tmva.methods.pdefoamio import pdefoam_columns

__all__ = ["session"]

FOAM = ROOT.TMVA.Types.kPDEFoam
#: A foam small enough to be quick, whose cells are cut however few events they hold.
SMALL = "!H:!V:nActiveCells=12:nSampl=60:nBin=5:VolFrac=0.5:Nmin=0"
#: The bits ROOT writes of an object a ``TRef`` points at: ``kIsReferenced | kMustCleanup``.
REFERENCED = 24


def _stored(name: str, method: str = "PDEFoam"):
    """The class of the foam ``name``, and its members, as the file holds them."""
    with xrdroot.open_root(weights(method).replace(".xml", "_foams.root")) as file:
        assert file.classnames()["ProcessID0"] == "TProcessID"
        return file.classnames()[name], file[name]


def test_a_discriminant_foam_is_written_as_the_object_tmva_streams(session):
    classify([(FOAM, "PDEFoam", SMALL)])
    classname, foam = _stored("DiscrFoam")
    assert (classname, foam["fClass"]) == ("TMVA::PDEFoamDiscriminant", 0)
    held = foam["TMVA::PDEFoam"]
    assert (held["fName"], held["fDim"], held["fNSampl"], held["fNBin"]) == ("DiscrFoam", 4, 60, 5)
    assert held["fNCells"] == held["fLastCe"] + 1 == len(held["fCells"])
    assert held["fNoAct"] == sum(cell["fStatus"] for cell in held["fCells"])
    assert [str(entry["fString"]) for entry in held["fVariableNames"]] == [
        "var1", "var2", "var3", "var4"
    ]  # fmt: skip
    assert held["fVolFrac"] == np.float32(1 / 15)  # which the option VolFrac=0.5 is not told to


def test_the_cells_of_a_written_foam_name_their_parents_and_daughters_by_reference(session):
    classify([(FOAM, "PDEFoam", SMALL)])
    cells = _stored("DiscrFoam")[1]["TMVA::PDEFoam"]["fCells"]
    numbers = [cell["TObject"]["fUniqueID"] for cell in cells]
    assert len(cells) == 23
    assert np.diff(numbers).tolist() == [1] * (len(cells) - 1)
    assert {cell["TObject"]["fBits"] for cell in cells} == {REFERENCED}
    root, first = cells[0], cells[1]
    assert root["fParent"]["TObject"]["fUniqueID"] == 0
    assert root["fDaught0"]["TObject"]["fUniqueID"] == numbers[1]
    assert first["fParent"]["TObject"]["fUniqueID"] == numbers[0]
    assert root["fElement"] is None  # only a cell that is not cut holds anything


def test_the_edges_of_the_cell_explored_last_go_with_a_foam(session):
    classify([(FOAM, "PDEFoam", SMALL)])
    held = _stored("DiscrFoam")[1]["TMVA::PDEFoam"]
    assert [edge.name for edge in held["fHistEdg"]] == [
        f"DiscrFoam_HistEdge_{axis}" for axis in range(4)
    ]
    assert {edge.entries for edge in held["fHistEdg"]} == {60.0}
    assert np.array_equal(held["fRvec"], held["fAlpha"])


def test_separate_foams_of_signal_and_background_are_foams_of_events(session):
    classify([(FOAM, "PDEFoam", f"{SMALL}:SigBgSeparate")])
    for name in ("SignalFoam", "BgFoam"):
        classname, foam = _stored(name)
        assert (classname, list(foam)) == ("TMVA::PDEFoamEvent", ["TMVA::PDEFoam"])


def test_a_regression_s_foam_is_a_foam_of_targets(session):
    classify([(FOAM, "PDEFoam", SMALL)], options=REGRESSION, data=regression_loader())
    classname, foam = _stored("MonoTargetRegressionFoam")
    assert (classname, foam["fTarget"]) == ("TMVA::PDEFoamTarget", 0)


def test_a_foam_of_one_cell_has_nothing_for_a_reference_to_point_at(tmp_path):
    options = {"nActiveCells": 1, "nSampl": 20, "nBin": 2, "Nmin": 0, "MaxDepth": 0}
    points = np.linspace(0.1, 0.9, 9)[:, None]
    density = Density(points, np.ones(9), np.array([0.5]), "event")
    foam = Foam("Lone", np.zeros(1), np.ones(1), density, options)
    foam.grow()
    write_foams(str(tmp_path / "lone.root"), [foam])
    with xrdroot.open_root(tmp_path / "lone.root") as file:
        held = file["Lone"]["TMVA::PDEFoam"]
    assert held["fCells"][0]["TObject"]["fUniqueID"] == 0
    columns = pdefoam_columns(held)
    assert (columns["parent"], columns["status"]) == ([-1], [1])
