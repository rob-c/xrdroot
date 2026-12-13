"""GDML as ROOT 6.40.04 reads and writes it, with the optical surfaces it may have.

``data/geo-every.gdml`` has one of every solid, turned and placed, joined solids, isotopes,
matrices and surfaces. ``data/geo-every.txt`` is what ``data/geo-gdml.C`` printed for it in
ROOT, and ``data/geo-every-root.gdml`` the file ROOT exported it as.
"""

from __future__ import annotations

import pathlib
import re
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from geomsupport import DATA, geometry_session  # noqa: F401
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError

EVERY = str(DATA / "geo-every.gdml")


def _told(path: str, capfd: pytest.CaptureFixture[str]) -> str:
    """What ``geo-gdml.C`` prints of the geometry at ``path``."""
    ROOT.gROOT.ProcessLine(f".L {DATA / 'geo-gdml.C'}")
    capfd.readouterr()
    ROOT.gROOT.ProcessLine(f'geo_gdml("{path}")')
    return capfd.readouterr().out


def test_a_gdml_file_is_read_as_root_reads_it(capfd: pytest.CaptureFixture[str]) -> None:
    """Whole lengths are halved and a placement's angles turn the mother into the volume."""
    assert _told(EVERY, capfd) == (DATA / "geo-every.txt").read_text()


def test_the_gdml_file_root_wrote_is_the_same_geometry(capfd: pytest.CaptureFixture[str]) -> None:
    """Only the solids no volume is of, and the names they were given, are gone from it."""
    def nodes(text: str) -> list[list[str]]:
        placed = [line for line in text.splitlines() if line.startswith("  N ")]
        return [line.replace("|", "").split()[-12:] for line in placed]

    ours = nodes(_told(str(DATA / "geo-every-root.gdml"), capfd))
    roots = nodes((DATA / "geo-every.txt").read_text())
    assert len(ours) == len(roots) == 26
    for mine, theirs in zip(ours, roots, strict=True):
        told = [[float(word) for word in words] for words in (mine, theirs)]
        np.testing.assert_allclose(*told, atol=1e-12)


#: A number on its own in an attribute's value.
NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:e-?\d+)?(?=[\s\"])")


def test_a_geometry_is_exported_as_the_gdml_file_root_exports_it(tmp_path: pathlib.Path) -> None:
    """Tag for tag and name for name. Its angles are found from rotations ROOT multiplies out
    with the machine's fused arithmetic, so the last digits of one may differ."""
    ROOT.TGeoManager.Import(EVERY)
    ROOT.gGeoManager.Export(str(tmp_path / "out.gdml"))
    ours = (tmp_path / "out.gdml").read_text()
    roots = (DATA / "geo-every-root.gdml").read_text()
    assert NUMBER.sub("#", ours) == NUMBER.sub("#", roots)
    told = [[float(word) for word in NUMBER.findall(text)] for text in (ours, roots)]
    np.testing.assert_allclose(*told, rtol=1e-12, atol=1e-12)


def test_export_says_what_root_says_writing_a_file(capfd: pytest.CaptureFixture[str]) -> None:
    ROOT.TGeoManager.Import(EVERY)
    capfd.readouterr()
    ROOT.gGeoManager.Export("out.gdml")
    said = [line.split(">: ", 1)[1] for line in capfd.readouterr().err.splitlines()]
    assert said[1:4] == ["Geant4 compatibility mode set",
                         "Potentially slow with incremental suffix naming convention set",
                         "Extracting materials"]  # fmt: skip
    assert "4 materials added" in said and "25 volumes added" in said
    assert sum("failed to comply with NCNAME" in line for line in said) == 5
    assert sum("Probably more names are going to be changed" in line for line in said) == 1
    assert said[-1] == "File out.gdml saved"


def test_the_digits_exported_are_those_asked_for(tmp_path: pathlib.Path) -> None:
    ROOT.TGeoManager.Import(EVERY)
    ROOT.TGeoManager.SetExportPrecision(4)
    ROOT.gGeoManager.Export(str(tmp_path / "out.gdml"))
    assert '<atom unit="g/mole" value="1.008"/>' in (tmp_path / "out.gdml").read_text()


def _world(*matrices: Any, shape: Any = None) -> Any:
    """A world with a box placed by each matrix, or with one volume of ``shape``."""
    manager = ROOT.TGeoManager("made", "by hand")
    medium = ROOT.TGeoMedium("Air", 1, ROOT.TGeoMaterial("Air", 14.0, 7.0, 0.0012))
    world = manager.MakeBox("WORLD", medium, 100.0, 100.0, 100.0)
    manager.SetTopVolume(world)
    held = ROOT.TGeoVolume("IN", shape or ROOT.TGeoBBox("IN", 1, 2, 3), medium)
    for at, matrix in enumerate(matrices or (None,)):
        world.AddNode(held, at, matrix)
    return manager


def test_a_reflection_is_exported_as_a_scale_and_is_one_again_read_back() -> None:
    """One across an axis as ROOT has it. Of a reflection that is turned too, ROOT writes only a
    turn, so that its file is of another geometry; here the mirroring is written as well."""
    across, turned = ROOT.TGeoHMatrix("a"), ROOT.TGeoHMatrix("t")
    across.ReflectX(True)
    turned.ReflectZ(True)
    turned.RotateX(30.0)
    turned.RotateZ(20.0)
    _world(across, turned).Export("out.gdml")
    written = pathlib.Path("out.gdml").read_text()
    assert '<scale name="IN_0inWORLDscl" x="-1" y="1" z="1"/>' in written
    assert '<rotation name="IN_0' not in written
    back = ROOT.TGeoManager.Import("out.gdml").GetTopVolume()
    for node, matrix in zip(back.GetNodes(), (across, turned), strict=True):
        np.testing.assert_allclose(node.GetMatrix().GetRotationMatrix(),
                                   matrix.GetRotationMatrix(), atol=1e-14)  # fmt: skip


def test_a_turn_by_a_right_angle_about_y_is_exported_by_its_other_two_at_once() -> None:
    matrix = ROOT.TGeoHMatrix("m")
    matrix.RotateX(25.0)
    matrix.RotateY(90.0)
    _world(matrix).Export("out.gdml")
    back = ROOT.TGeoManager.Import("out.gdml").GetTopVolume().GetNode(0).GetMatrix()
    np.testing.assert_allclose(back.GetRotationMatrix(), matrix.GetRotationMatrix(), atol=1e-14)


def test_a_polycone_with_a_gap_is_given_the_plane_geant4_needs(
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Two planes at one place, of radii with nothing in common, whichever is the wider."""
    cone = ROOT.TGeoPcon("steps", 0, 360, 6)
    for at, plane in enumerate([(0, 3, 4), (1, 3, 4), (1, 1, 2), (2, 1, 2), (2, 5, 6), (3, 5, 6)]):
        cone.DefineSection(at, *plane)
    _world(shape=cone).Export("out.gdml")
    written = pathlib.Path("out.gdml").read_text()
    planes = re.findall(r'<zplane z="(\d)" rmin="(\d)" rmax="(\d)"', written)
    assert ["".join(plane) for plane in planes] == ["034", "134", "123", "112", "212", "225", "256",
                                                    "356"]  # fmt: skip
    assert capfd.readouterr().err.count("One plane was added to steps solid") == 2


def test_a_material_of_no_protons_is_given_one_and_only_a_vacuum_is_not_told_of(
    capfd: pytest.CaptureFixture[str],
) -> None:
    manager = _world()
    ROOT.TGeoMaterial("Vacuum", 0, 0, 0)
    ROOT.TGeoMaterial("Nothing", 0, 0, 0)
    manager.Export("out.gdml")
    written = pathlib.Path("out.gdml").read_text()
    assert written.count('Z="1"') == 2
    said = capfd.readouterr().err
    assert "Z in Nothing material can't be < 1" in said and "Z in Vacuum" not in said


def test_a_solid_is_written_once_and_one_gdml_has_not_is_refused_inside_a_join() -> None:
    box = ROOT.TGeoBBox("b", 1, 1, 1)
    _world(shape=ROOT.TGeoCompositeShape("twice", ROOT.TGeoUnion(box, box))).Export("out.gdml")
    written = pathlib.Path("out.gdml").read_text()
    assert written.count("<box") == 2 and '<second ref="b"/>' in written
    odd = ROOT.TGeoCompositeShape("odd", ROOT.TGeoUnion(box, ROOT.TGeoArb8("eight", 1)))
    with pytest.raises(UnsupportedFeatureError, match="no solid for ROOT's TGeoArb8"):
        _world(shape=odd).Export("out.gdml")


def test_only_the_surfaces_of_what_is_written_are_written() -> None:
    manager = _world()
    medium = manager.GetMedium("Air")
    inside = manager.GetVolume("IN")
    outside = ROOT.TGeoVolume("OUT", ROOT.TGeoBBox("O", 1, 1, 1), medium)
    node = manager.GetTopVolume().GetNode(0)
    for name in ("used", "unused"):
        manager.AddOpticalSurface(ROOT.TGeoOpticalSurface(name))
    used = manager.GetOpticalSurface("used")
    manager.AddSkinSurface(ROOT.TGeoSkinSurface("skin", "used", used, inside))
    manager.AddSkinSurface(ROOT.TGeoSkinSurface("lost", "unused", used, outside))
    manager.AddBorderSurface(ROOT.TGeoBorderSurface("gone", "unused", used, node, None))
    manager.Export("out.gdml")
    written = pathlib.Path("out.gdml").read_text()
    assert 'skinsurface name="skin"' in written and 'name="used" model="glisur"' in written
    assert not any(name in written for name in ("lost", "gone", "unused"))


def test_a_join_is_still_told_as_the_expression_it_was_made_with() -> None:
    ROOT.TGeoManager("g", "joined")
    ROOT.TGeoBBox("a", 1, 1, 1)
    assert ROOT.TGeoCompositeShape("one", "a+a").GetExpression() == "a+a"
    assert ROOT.TGeoVolume("none").GetIconName() == ""


def test_a_geometry_read_into_one_that_has_the_material_uses_it() -> None:
    """Twice the same material in a file, by its short name, is one material and one medium."""
    iron = '<material name="Iron0x2" Z="26"><D value="7.8"/><atom value="55.8"/></material>'
    again = SMALL.replace('<material name="Two">', f'{iron}<material name="Two">')
    pathlib.Path("small.gdml").write_text(again)
    manager = ROOT.TGeoManager.Import("small.gdml")
    names = [material.GetName() for material in manager.GetListOfMaterials()]
    assert names == ["Iron", "Vacuum", "Stuff", "Two"] == [
        medium.GetName() for medium in manager.GetListOfMedia()]  # fmt: skip


# -- what a file may be wrong in -------------------------------------------------------------


@pytest.mark.parametrize(("old", "new", "refused"), [
    ('<physvolref ref="pq"/>', '<physvolref ref="nobody"/>', "border surface 'bord' is between"),
    ('<physvol name="pa"><volumeref ref="asm"/>', '<physvol name="pa"><volumeref ref="late"/>',
     "places the volume 'late', which the file does not define before it"),
    ('<composite n="1" ref="Oxy"/>', '<composite n="1" ref="enough"/>',
     "part 'enough', which the file defines as no element before it"),
])  # fmt: skip
def test_what_a_file_never_defines_is_refused_by_name(old: str, new: str, refused: str) -> None:
    text = pathlib.Path(EVERY).read_text()
    assert old in text
    pathlib.Path("wrong.gdml").write_text(text.replace(old, new))
    with pytest.raises(ValueError, match=refused):
        ROOT.TGeoManager.Import("wrong.gdml")


SMALL = """<gdml><define><position name="o" x="1" y="0" z="0" unit="cm"/></define><materials>
<material name="Iron" Z="26"><D value="7.8"/><atom value="55.8"/></material>
<material name="Vacuum" Z="1"><D value="1e-25"/><atom value="1"/></material>
<material name="Stuff" Z="7"><D value="1"/><atom value="14"/></material>
<material name="Two"><D value="2"/><composite n="2" ref="Stuff"/><composite n="1" ref="Iron"/>
</material></materials>
<solids><box name="b" x="2" y="2" z="2" lunit="cm"/></solids><structure>
<volume name="v"><materialref ref="Two"/><solidref ref="b"/></volume>
<assembly name="a"><physvol><volumeref ref="v"/><positionref ref="o"/><scale name="s" x="1"
 y="-1" z="1"/></physvol></assembly></structure><setup name=""><world ref="a"/></setup></gdml>"""


def test_a_material_of_atoms_may_be_counted_as_an_element_and_a_vacuum_has_no_protons() -> None:
    """``<composite>`` counts atoms of one, by the table's element of its name if there is one."""
    pathlib.Path("small.gdml").write_text(SMALL)
    manager = ROOT.TGeoManager.Import("small.gdml")
    two = manager.GetMaterial("Two")
    expect((manager.GetName(), "GDMLImport"), (manager.GetMaterial("Vacuum").GetZ(), 0.0),
           ([two.GetElement(at).GetName() for at in range(2)], ["FE", "Stuff"]),
           (manager.GetTopVolume().GetNode(0).GetMatrix().IsReflection(), True))  # fmt: skip


# -- the classes themselves --------------------------------------------------------------------


def test_a_surfaces_words_and_numbers_are_the_ones_root_has() -> None:
    surface = ROOT.TGeoOpticalSurface
    expect((surface.StringToType("dielectric_LUT"), 2), (surface.StringToType("3"), 4),
           (surface.StringToType("4"), 5), (surface.StringToType("0"), 0),
           (surface.StringToType("nonsense"), surface.kTx_ray),
           (surface.TypeToString(surface.kTdielectric_LUTDAVIS), "unhandled surface type"),
           (surface.StringToModel("unified"), 1), (surface.StringToModel("2"), 2),
           (surface.StringToModel("odd"), surface.kMdichroic),
           (surface.ModelToString(3), "unhandled model type"),
           (surface.StringToFinish("etchedtioair"), surface.StringToFinish("18")),
           (surface.FinishToString(30), "unhandled model finish"))  # fmt: skip


def test_an_optical_surface_keeps_what_it_is_made_with_and_what_it_is_set_to() -> None:
    polished, rough = ROOT.TGeoOpticalSurface("p", 0, 0, 1, 0.5), ROOT.TGeoOpticalSurface("r", 1)
    expect(((polished.GetPolish(), polished.GetSigmaAlpha()), (0.5, 0.0)),
           ((rough.GetPolish(), rough.GetSigmaAlpha()), (0.0, 1.0)))
    for what, value in (("Type", 5), ("Model", 2), ("Finish", 7), ("Value", 0.25), ("Polish", 0.1),
                        ("SigmaAlpha", 0.2)):  # fmt: skip
        getattr(rough, f"Set{what}")(value)
        assert getattr(rough, f"Get{what}")() == value


def test_a_property_is_the_name_of_a_matrix_or_a_constant_of_the_geometry(
    capfd: pytest.CaptureFixture[str],
) -> None:
    manager = ROOT.TGeoManager("g", "properties")
    matrix = ROOT.TGDMLMatrix("INDEX", 2, 2)
    matrix.Set(1, 0, 1.5)
    manager.AddGDMLMatrix(matrix)
    assert manager.AddProperty("YIELD", 8.0) and not manager.AddProperty("YIELD", 9.0)
    material = ROOT.TGeoMaterial("scintillator", 12, 6, 1)
    assert material.AddProperty("RINDEX", "INDEX") and not material.AddProperty("RINDEX", "X")
    assert material.AddConstProperty("LIGHT", "YIELD")
    assert not material.AddConstProperty("LIGHT", "X")
    missing = ROOT.std.vector("bool")(1)
    expect((material.GetProperty("RINDEX") is matrix, True), (material.GetProperty("NONE"), None),
           (material.GetProperty(0) is matrix, True), (material.GetPropertyRef("RINDEX"), "INDEX"),
           (material.GetPropertyRef("NONE"), ""), (material.GetConstPropertyRef(0), "YIELD"),
           (material.GetConstProperty("LIGHT"), 8.0), (material.GetConstProperty("NONE"), 0.0),
           ((material.GetNproperties(), material.GetNconstProperties()), (1, 1)),
           (missing[0], False))  # fmt: skip
    said = capfd.readouterr().err
    assert "Property RINDEX already added to material scintillator" in said
    assert "Constant property LIGHT already added to material scintillator" in said
    assert 'Property "YIELD" already exists with value 8' in said


def test_whether_there_is_such_a_property_is_put_where_a_macro_asks(
    capfd: pytest.CaptureFixture[str], tmp_path: pathlib.Path,
) -> None:
    (tmp_path / "ask.C").write_text("""void ask() {
      auto g = new TGeoManager("g", "g"); g->AddProperty("b", 2); g->AddProperty("a", 1);
      auto m = new TGeoMaterial("m", 12, 6, 1); m->AddConstProperty("p", "a");
      Bool_t wrong = kFALSE; TString name;
      m->GetConstProperty("none", &wrong); printf("%d ", wrong);
      printf("%g ", m->GetConstProperty("p", &wrong)); printf("%d ", wrong);
      g->GetProperty("none", &wrong); printf("%d ", wrong);
      printf("%g ", g->GetProperty(1, name, &wrong)); printf("%s %d ", name.Data(), wrong);
      g->GetProperty(5, name, &wrong); printf("%s %d %d\\n", name.Data(), wrong,
                                              g->GetNproperties()); }""")
    ROOT.gROOT.ProcessLine(f".x {tmp_path / 'ask.C'}")
    assert capfd.readouterr().out == "1 1 0 1 2 b 0 b 1 2\n"


def test_a_matrix_prints_its_numbers_until_it_has_text(capfd: pytest.CaptureFixture[str]) -> None:
    matrix = ROOT.TGDMLMatrix("M", 1, 2)
    matrix.Set(0, 1, 2.5)
    matrix.Print()
    matrix.SetMatrixAsString("0 2.5")
    matrix.Print()
    assert matrix.GetMatrixAsString() == "0 2.5" and matrix.Get(0, 1) == 2.5
    title = "*** matrix: M                    coldim = 2  rows = 1\n"
    assert capfd.readouterr().out == f"{title}          0     2.5\n{title}   0 2.5\n"


def test_a_constant_of_a_surface_is_printed_with_what_it_is(
    capfd: pytest.CaptureFixture[str],
) -> None:
    ROOT.TGeoManager("g", "g").AddProperty("HALF", 0.5)
    surface = ROOT.TGeoOpticalSurface("s")
    surface.AddConstProperty("SHARE", "HALF")
    surface.Print()
    assert capfd.readouterr().out.endswith("   constant: SHARE ref: HALF value: 0.5\n")


def test_a_surface_of_nothing_says_so_and_one_is_added_to_a_geometry_once(
    capfd: pytest.CaptureFixture[str],
) -> None:
    manager = ROOT.TGeoManager("g", "surfaces")
    skin, border = ROOT.TGeoSkinSurface("skin"), ROOT.TGeoBorderSurface("border")
    for _twice in range(2):
        manager.AddSkinSurface(skin)
        manager.AddBorderSurface(border)
    skin.Print()
    border.Print()
    expect((manager.GetSkinSurface("skin") is skin, True), (skin.GetSurface(), None),
           (manager.GetBorderSurface("border") is border, True), (border.GetSurface(), None),
           (manager.GetListOfBorderSurfaces().GetEntries(), 1))  # fmt: skip
    said = capfd.readouterr().err
    assert "Surface skin already added to manager" in said
    assert "Skin surface skin: volume not set" in said
    assert "Border surface border: nodes not set" in said


def test_a_joined_solid_has_the_box_root_gives_it(capfd: pytest.CaptureFixture[str]) -> None:
    """Of an overlap where there is one; of a name alone, that shape's."""
    ROOT.TGeoManager("g", "joined")
    box, ball = ROOT.TGeoBBox("box", 1, 2, 3), ROOT.TGeoSphere("ball", 0, 1)
    away = ROOT.TGeoTranslation("away", 9, 0, 0)
    away.RegisterYourself()
    node = ROOT.TGeoIntersection(box, ball, None, away)
    apart = ROOT.TGeoCompositeShape("apart", node)
    alone = ROOT.TGeoCompositeShape("alone", "box")
    cut = ROOT.TGeoCompositeShape("cut", "(box+ball:away)-ball")
    expect((apart.GetDX(), 0.0), (apart.GetBoolNode() is node, True),
           (node.GetBooleanOperator(), ROOT.TGeoBoolNode.kGeoIntersection),
           ((alone.GetDX(), alone.GetDZ(), alone.GetBoolNode()), (1.0, 3.0, None)),
           (cut.GetBoolNode().GetLeftShape().GetBoolNode().GetRightMatrix() is away, True),
           (round(cut.GetDX(), 12), 5.5), (ROOT.TGeoCompositeShape("", "").mesh().faces, []),
           (len(alone.mesh().faces), 6),
           (len(cut.mesh().faces), 6 + 2 * len(ball.mesh().faces)))  # fmt: skip
    with pytest.raises(NotImplementedError):
        ROOT.TGeoBoolNode(box, ball).joined()


def test_an_assembly_is_as_big_as_what_is_in_it() -> None:
    manager = _world()
    group = ROOT.TGeoVolumeAssembly("group")
    shape = group.GetShape()
    shapes = manager.GetListOfShapes().GetEntries()
    expect((shape.GetName(), "TGeoShapeAssembly"), (shape.GetDX(), 0.0), (shape.IsAssembly(), True),
           (manager.GetVolume("IN").GetShape().IsAssembly(), False))  # fmt: skip
    group.AddNode(manager.GetVolume("IN"), 1, ROOT.TGeoTranslation(5, 0, 0))
    group.AddNode(manager.GetVolume("IN"), 2, ROOT.TGeoTranslation(-2, 1, 0))
    expect(((shape.GetDX(), shape.GetDY(), shape.GetDZ()), (4.5, 2.5, 3.0)),
           (list(shape.GetOrigin()), [1.5, 0.5, 0.0]),
           (manager.GetListOfShapes().GetEntries(), shapes))  # fmt: skip


@pytest.mark.parametrize(("start", "turn", "box"), [
    (0, 360, (4.944272, 4.944272, 0, 0)), (30, 100, (3.064178, 1.905853, 0.4533632, 2.155853)),
    (-45, 90, (1.848154, 2.863684, 2.201707, 0)),
    (200, 170, (4.056641, 2.454548, 0.1261259, -1.728219)),
])  # fmt: skip
def test_a_polygons_box_is_that_of_the_circle_about_it(
    start: float, turn: float, box: tuple[float, ...]
) -> None:
    shape = ROOT.TGeoPgon(start, turn, 5, 2)
    shape.DefineSection(0, -1, 0.5, 2)
    shape.DefineSection(1, 3, 1, 4)
    found = (shape.GetDX(), shape.GetDY(), *shape.GetOrigin()[:2], shape.GetDZ())
    assert found == pytest.approx((*box, 2), rel=1e-6, abs=1e-12)
