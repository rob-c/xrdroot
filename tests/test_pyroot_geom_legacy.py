"""ROOT's first geometry package: ``TGeometry``, ``TNode`` and the ``TBRIK`` family.

``mkgeom.C`` builds a tree of one of each old shape; ROOT
6.40 drew it into ``tgeometry-small-6.40.png`` and wrote it into
``tgeometry-small-6.40.root``. The macro is run here, and the file read
back, and both drawn pixel for pixel as ROOT drew them.
"""

from __future__ import annotations

import shutil
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from geomsupport import DATA, differing, geometry_session  # noqa: F401
from pyrootsupport import expect
from refmachine import ORACLES_MACHINE
from xrdroot import open_root
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.execute import run
from xrdroot.pyroot.geom import legacyread, legacywrite
from xrdroot.pyroot.geom.legacyvis import solids


def leaves(record: Any, at: str = "", seen: dict[int, str] | None = None) -> dict[str, Any]:
    """Everything in a record read from a file, by where it is: each number, text or array, the
    class of each object - and, for an object met before, where that was."""
    seen = {} if seen is None else seen
    if not isinstance(record, (dict, list)):
        return {at: (record.dtype.str, *record) if isinstance(record, np.ndarray) else record}
    if id(record) in seen:  # a node's shape, and its daughters' parent
        return {at: f"the one at {seen[id(record)]}"}
    seen[id(record)] = at
    found: dict[str, Any] = {at: getattr(record, "classname", type(record).__name__)}
    for key, held in record.items() if isinstance(record, dict) else enumerate(record):
        found |= leaves(held, f"{at}.{key}", seen)
    return found


def alike(ours: Any, roots: Any) -> bool:
    """The same leaf, to the bit where ROOT wrote it: a rotation's elements are products of the
    C library's sines and cosines, whose last place is another's elsewhere."""
    if ORACLES_MACHINE or not (isinstance(roots, tuple) and roots[0] == "<f8"):
        return bool(ours == roots)
    return bool(ours[0] == roots[0] and ours[1:] == pytest.approx(roots[1:], abs=1e-15))


def test_the_small_geometry_is_drawn_as_root_drew_it_and_written(tmp_path: Any) -> None:
    run(DATA / "mkgeom.C", use_cache=False)
    assert differing(tmp_path / "tgeometry-small-6.40.png", "tgeometry-small-6.40.png") == 0.0
    with open_root("tgeometry-small-6.40.root") as ours:
        assert ours["small"]["TNamed"]["fTitle"] == "every old shape"


def test_every_class_of_the_old_package_is_written_as_root_writes_it() -> None:
    run(DATA / "oldgeom.C", use_cache=False)
    with open_root("oldgeom.root") as ours, open_root(str(DATA / "oldgeom-6.40.root")) as roots:
        written = ours["geom"]
        found, expected = leaves(written), leaves(roots["geom"])
        assert found.keys() == expected.keys()
        assert [at for at in found if not alike(found[at], expected[at])] == []
        # a node's shape is the one listed, not another like it
        assert written["fNodes"][0]["fShape"] is written["fShapes"][0]


def test_a_geometry_read_from_roots_file_is_written_again_the_same() -> None:
    held = ROOT.TFile(str(DATA / "oldgeom-6.40.root"))
    geometry = held.Get("geom")
    again = ROOT.TFile("again.root", "RECREATE")
    geometry.Write("geom")
    again.Close()
    with open_root("again.root") as ours, open_root(str(DATA / "oldgeom-6.40.root")) as roots:
        assert leaves(ours["geom"]) == leaves(roots["geom"])
    mixture, turned = geometry.GetMaterial("MIX"), geometry.GetRotMatrix("R")
    expect((geometry.GetShape("T").GetMaterial(), mixture), (mixture.GetNmixt(), 2),
           (geometry.GetShape("T1").GetMaterial(), None), (turned.GetType(), 2),
           ((turned.GetTheta(), turned.GetPhi(), turned.GetPsi()), (90.0, 30.0, 90.0)),
           (geometry.GetRotMatrix("Q").GetType(), 1),
           (geometry.GetRotMatrix("Identity").GetType(), 0),
           (geometry.GetNode("N2").GetOption(), "opt"))  # fmt: skip


def test_one_shape_and_one_material_are_written_on_their_own() -> None:
    ROOT.TGeometry("g", "g")
    ROOT.TMaterial("iron", "IRON", 55.85, 26, 7.87, 1.76, 16.8)
    box = ROOT.TBRIK("BOX", "BOX", "iron", 1, 2, 3)
    made = ROOT.TFile("alone.root", "RECREATE")
    box.Write()
    ROOT.gGeometry.GetMaterial("iron").Write()
    made.Close()
    with open_root("alone.root") as file:
        assert file["BOX"]["TShape"]["fMaterial"]["fRadLength"] == np.float32(1.76)
        assert file["iron"]["fNumber"] == 0 and file["BOX"]["fDz"] == 3.0


@pytest.mark.parametrize(
    ("kind", "given", "numbers"),
    [
        ("TTUBE", (2, 3), [0, 2, 3, 1]),
        ("TTUBS", (2, 3, 10, 60), [0, 2, 3, 10, 60]),
        ("TCONE", (5, 2), [5, 0, 2, 0, 0]),
        ("TCONE", (5, 2, 4), [5, 0, 2, 0, 4]),
        ("TCONS", (2, 5, 10, 60), [5, 0, 2, 0, 0, 10, 60]),
        ("TCONS", (2, 5, 10, 60, 4), [5, 0, 2, 0, 4, 10, 60]),
        ("TSPHE", (3,), [0, 3, 0, 180, 0, 360]),
    ],
)
def test_the_shorter_constructors_leave_out_the_inside_radius(
    kind: str, given: tuple[float, ...], numbers: list[float]
) -> None:
    ROOT.TGeometry("g", "g")
    assert getattr(ROOT, kind)("S", "S", "void", *given)._values == numbers


def test_a_cut_tube_of_no_normal_keeps_it_and_an_element_past_a_mixtures_last_is_not_kept() -> None:
    assert legacywrite._unit((0, 0, 0)).tolist() == [0.0, 0.0, 0.0]
    ROOT.TGeometry("g", "g")
    water = ROOT.TMixture("W", "WATER", -2)
    water.DefineElement(2, 16, 8, 1)
    expect((water.GetNmixt(), -2), (water._elements, [(0.0, 0.0, 0.0)] * 2))


def test_the_small_geometry_read_from_roots_file_is_drawn_as_root_drew_it(tmp_path: Any) -> None:
    shutil.copy(DATA / "tgeometry-small-6.40.root", tmp_path / "small.root")
    canvas = ROOT.TCanvas("c", "c", 300, 300)
    ROOT.TFile("small.root")
    small = ROOT.gROOT.FindObject("small")
    small.Draw()
    canvas.SaveAs(str(tmp_path / "read.png"))
    assert differing(tmp_path / "read.png", "tgeometry-small-6.40.png") == 0.0
    expect((small.GetTitle(), "every old shape"), (small.GetNode("I").GetShape().GetName(), "SPHE"),
           (small.GetShape("SPHE").GetLineColor(), ROOT.kRed), (ROOT.gGeometry.GetName(), "small"),
           (small.GetRotMatrix("tilt").GetNumber(), 1))  # fmt: skip


def test_a_shape_the_reader_does_not_know_is_refused_saying_which_it_does() -> None:
    with pytest.raises(UnsupportedFeatureError, match="it knows TBRIK"):
        legacyread._shape_class("TOdd")


def test_nodes_are_made_inside_the_node_cd_to_last() -> None:
    ROOT.TGeometry("g", "g")
    ROOT.TBRIK("BOX", "BOX", "void", 10, 10, 10)
    ROOT.TTUBE("TUBE", "TUBE", "void", 1, 2, 3, 0.5)
    top = ROOT.TNode("TOP", "TOP", "BOX")
    kid = ROOT.TNode("KID", "KID", "TUBE", 1, 2, 3)
    kid.cd()
    grandchild = ROOT.TNode("GRAND", "GRAND", ROOT.gGeometry.GetShape("TUBE"))
    grandchild.SetPosition(0, 0, 5)
    expect((kid.GetParent(), top), (top.GetListOfNodes(), [kid]), (grandchild.GetParent(), kid),
           (top.GetNode("GRAND"), grandchild), (top.GetNode("NONE"), None),
           ((kid.GetX(), kid.GetY(), kid.GetZ()), (1.0, 2.0, 3.0)), (grandchild.GetZ(), 5.0),
           (ROOT.gGeometry.GetListOfNodes().GetEntries(), 1),
           (kid.GetMatrix().GetName(), "Identity"),
           (ROOT.gGeometry.FindObject("GRAND"), grandchild), (ROOT.gGeometry.FindObject("x"), None),
           (ROOT.TUBE.GetAspectRatio(), 0.5))  # fmt: skip


def test_a_node_of_a_shape_that_is_not_there_says_so(capsys: pytest.CaptureFixture[str]) -> None:
    ROOT.TNode("N", "N", "NOSHAPE")
    assert capsys.readouterr().out == "Error Referenced shape does not exist: NOSHAPE\n"


def tree() -> Any:
    """A node with a daughter and a granddaughter, all boxes."""
    ROOT.TGeometry("g", "g")
    ROOT.TBRIK("B", "B", "void", 1, 1, 1)
    top = ROOT.TNode("A", "A", "B")
    ROOT.TNode("B1", "B1", "B", 5, 0, 0).cd()
    ROOT.TNode("C1", "C1", "B", 0, 5, 0)
    return top


@pytest.mark.parametrize(
    ("code", "drawn"),
    [(1, ["A", "B1", "C1"]), (0, ["B1", "C1"]), (-1, []), (-2, ["A"]), (-3, ["C1"]),
     (-4, ["B1"]), (2, ["B1", "C1"]), (3, ["A", "B1", "C1"]), (7, ["A", "B1", "C1"])],
)  # fmt: skip
def test_each_visibility_code_shows_what_root_s_says(code: int, drawn: list[str]) -> None:
    top = tree()
    top.SetVisibility(code)
    assert [solid.name for solid in solids(top)] == drawn


def test_a_hidden_shape_hides_its_nodes_and_an_exploded_view_spreads_them() -> None:
    top = tree()
    ROOT.gGeometry.SetBomb(2.0)
    far = solids(top)[1].mesh.extent()[0][0]
    ROOT.gGeometry.GetShape("B").SetVisibility(0)
    expect((far, 9.0), (ROOT.gGeometry.GetBomb(), 2.0), (solids(top), []))


def test_rotation_matrices_are_made_from_angles_or_nine_numbers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    ROOT.TGeometry("g", "g")
    angles = ROOT.TRotMatrix("a", "a", 90, 0, 90, 90, 0, 0)
    mirror = ROOT.TRotMatrix("m", "m", np.array([1.0, 0, 0, 0, -1, 0, 0, 0, 1]))
    ROOT.TRotMatrix("e", "e", 10.0, 20.0, 30.0)
    small = 6.123233995736766e-17  # the cosine of ninety degrees, kept as it comes out
    expect((list(angles.GetMatrix()), [1, 0, small, small, 1, small, 0, 0, 1]),
           (mirror.IsReflection(), True),
           (capsys.readouterr().out,
            "ERROR: This form of TRotMatrix constructor not implemented yet\n"),
           (ROOT.gGeometry.GetListOfMatrices().GetEntries(), 3))  # fmt: skip


def test_materials_and_mixtures_are_listed_with_the_geometry() -> None:
    ROOT.TGeometry("g", "g")
    iron = ROOT.TMaterial("mat1", "IRON", 55.85, 26, 7.87)
    mylar = ROOT.TMixture("mix", "MYLAR", 2)
    mylar.DefineElement(0, 12.01, 6, 0.5)
    expect(((iron.GetA(), iron.GetZ(), iron.GetDensity(), iron.GetNumber()),
           (55.85, 26.0, 7.87, 0)),
           (mylar.GetNmixt(), 2), (ROOT.gGeometry.GetMaterial("mix"), mylar))  # fmt: skip
