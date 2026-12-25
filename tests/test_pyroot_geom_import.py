"""``TGeoManager::Import``: a GDML file made into a geometry, as ROOT's ``TGDMLParse`` makes it.

The file read here is the shape of ROOT's own ``roottest/root/io/geo``
geometry in miniature: named placements, an element and a mixture of it,
the commoner solids, and placements of all four matrix kinds. What ROOT
says as it reads and closes is compared line for line, since a test of
ROOT's reads the same lines.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from geomsupport import geometry_session  # noqa: F401
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.geom import TGeoHMatrix, TGeoMixture

DOCUMENT = """<?xml version="1.0" encoding="UTF-8" ?>
<gdml>
 <define>
  <position name="posUp" unit="cm" x="0" y="0" z="10"/>
  <rotation name="rX" unit="deg" x="90" y="0" z="0"/>
 </define>
 <materials>
  <element name="argon" formula="Ar" Z="18"><atom value="39.948"/></element>
  <material name="LAr" formula="Ar">
   <D value="1.396" unit="g/cm3"/>
   <fraction n="1.0" ref="argon"/>
  </material>
  <material name="Mix" formula="Mix">
   <D value="2.0" unit="g/cm3"/>
   <fraction n="0.5" ref="LAr"/>
   <fraction n="0.5" ref="argon"/>
  </material>
 </materials>
 <solids>
  <box name="box1" lunit="cm" x="2" y="4" z="6"/>
  <tube name="tube1" lunit="cm" rmax="5" z="3" deltaphi="360"/>
  <tube name="tube2" lunit="cm" rmin="1" rmax="5" z="3" startphi="10" deltaphi="90"/>
  <cone name="cone1" lunit="cm" rmax1="5" rmax2="2" z="3" deltaphi="360"/>
  <cone name="cone2" lunit="cm" rmax1="5" rmax2="2" z="3" startphi="0" deltaphi="90"/>
  <trd name="trd1" lunit="cm" x1="2" x2="4" y1="3" y2="5" z="6"/>
  <sphere name="sphere1" lunit="cm" rmax="4" deltaphi="360" deltatheta="180"/>
  <subtraction name="cut">
   <first ref="box1"/>
   <second ref="tube1"/>
   <positionref ref="posUp"/>
   <rotationref ref="rX"/>
  </subtraction>
  <subtraction name="cut2">
   <first ref="box1"/>
   <second ref="tube1"/>
  </subtraction>
 </solids>
 <structure>
  <volume name="inner"><solidref ref="cut"/><materialref ref="Mix"/></volume>
  <volume name="cutof"><solidref ref="cut2"/><materialref ref="LAr"/></volume>
  <volume name="sphere"><solidref ref="sphere1"/><materialref ref="LAr"/></volume>
  <volume name="cones"><solidref ref="cone1"/><materialref ref="LAr"/></volume>
  <volume name="conesseg"><solidref ref="cone2"/><materialref ref="LAr"/></volume>
  <volume name="trds"><solidref ref="trd1"/><materialref ref="LAr"/></volume>
  <volume name="tubes"><solidref ref="tube2"/><materialref ref="LAr"/></volume>
  <volume name="world">
   <solidref ref="box1"/>
   <materialref ref="LAr"/>
   <physvol>
    <volumeref ref="inner"/>
    <positionref ref="posUp"/>
    <rotationref ref="rX"/>
   </physvol>
   <physvol>
    <volumeref ref="inner"/>
    <position name="at" unit="cm" x="1" y="2" z="3"/>
   </physvol>
   <physvol>
    <volumeref ref="inner"/>
    <rotation name="by" unit="deg" x="0" y="0" z="45"/>
   </physvol>
   <physvol><volumeref ref="inner"/></physvol>
  </volume>
 </structure>
 <setup name="Default"><world ref="world"/></setup>
</gdml>
"""


def written(tmp_path: Path, text: str = DOCUMENT, name: str = "geometry.gdml") -> Path:
    path = tmp_path / name
    path.write_text(text)
    return path


def test_importing_a_gdml_file_says_what_root_says_reading_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    geometry = ROOT.TGeoManager.Import(str(written(tmp_path)))
    said = capsys.readouterr().err.splitlines()
    expect((said[0], f"Info in <TGeoManager::Import>: Reading geometry from file: "
                     f"{tmp_path / 'geometry.gdml'}"),
           (said[1], "Info in <TGeoManager::TGeoManager>: Geometry GDMLImport, Geometry "
                     "imported from GDML created"),
           ("Found 5 GDML entities missing explicit units" in said[2], True),
           (said[3], "Info in <TGeoManager::SetTopVolume>: Top volume is world. Master volume "
                     "is world"),
           (said[4], "Info in <TGeoNavigator::BuildCache>: --- Maximum geometry depth set to "
                     "100"),
           (said[-2], "Info in <TGeoManager::CloseGeometry>: 5 nodes/ 8 volume UID's in "
                      "Geometry imported from GDML"),
           (said[-1], "Info in <TGeoManager::CloseGeometry>: ----------------modeler ready"
                      "----------------"),
           (said[-3], "Info in <TGeoManager::CountLevels>: max level = 1, max placements = 4"),
           (geometry.GetTitle(), "Geometry imported from GDML"),
           (geometry.GetTopVolume().GetName(), "world"),
           (geometry.IsClosed(), True))  # fmt: skip


def test_importing_makes_the_geometry_current_as_gcurrent_do_does(tmp_path: Path) -> None:
    geometry = ROOT.TGeoManager.Import(str(written(tmp_path)))
    expect((ROOT.gGeoManager == geometry, True),
           (ROOT.gGeoManager.GetTopVolume().GetName(), "world"),
           (ROOT.gGeoManager.GetListOfVolumes().GetEntries(), 8),
           (ROOT.gGeoManager.GetListOfShapes().GetEntries(), 9))  # fmt: skip


def test_the_setup_names_the_geometry_as_root_names_it(tmp_path: Path) -> None:
    """ROOT names the manager after the file's ``<setup>``, whatever ``Import`` is passed."""
    geometry = ROOT.TGeoManager.Import(str(written(tmp_path)), "dune")
    expect((geometry.GetName(), "Default"), (geometry.GetTitle(), "Geometry imported from GDML"))


def test_every_solid_kind_is_made_as_root_makes_it(tmp_path: Path) -> None:
    ROOT.TGeoManager.Import(str(written(tmp_path)))
    shapes = ROOT.gGeoManager.GetListOfShapes()
    made = {(name := shapes.At(index).GetName()): type(shapes.At(index)).__name__
            for index in range(shapes.GetEntries())}
    expect((made["box1"], "TGeoBBox"), (made["tube1"], "TGeoTube"),
           (made["tube2"], "TGeoTubeSeg"), (made["cone1"], "TGeoCone"),
           (made["cone2"], "TGeoConeSeg"), (made["trd1"], "TGeoTrd2"),
           (made["sphere1"], "TGeoSphere"), (made["cut"], "TGeoCompositeShape"),
           (name, "cut2"))  # fmt: skip


def test_a_subtraction_places_its_second_operand_where_the_file_puts_it(tmp_path: Path) -> None:
    ROOT.TGeoManager.Import(str(written(tmp_path)))
    placed, plain = (ROOT.gGeoManager.GetShape(name).GetBoolNode() for name in ("cut", "cut2"))
    matrix = placed.GetRightMatrix()
    expect((type(placed).__name__, "TGeoSubtraction"),
           ((placed.GetLeftShape().GetName(), placed.GetRightShape().GetName()), ("box1", "tube1")),
           (placed.GetLeftMatrix().IsIdentity(), True),
           (matrix.GetTranslation().tolist(), [0.0, 0.0, 10.0]),
           (matrix.GetRotationMatrix().round(12).tolist(), [1, 0, 0, 0, 0, -1, 0, 1, 0]),
           (plain.GetRightMatrix().IsIdentity(), True))  # fmt: skip


def test_a_material_is_one_element_or_a_mixture_of_parts(tmp_path: Path) -> None:
    """ROOT reads every ``<material>`` stating parts as a mixture, even a single part."""
    ROOT.TGeoManager.Import(str(written(tmp_path)))
    argon = ROOT.gGeoManager.GetMaterial("LAr")
    mixture = ROOT.gGeoManager.GetMaterial("Mix")
    expect((argon.GetA(), 39.948), (argon.GetZ(), 18.0), (argon.GetDensity(), 1.396),
           (isinstance(argon, TGeoMixture), True), (argon.GetNelements(), 1),
           (argon.GetElement(0).GetName(), "AR"), (argon.GetWmixt().tolist(), [1.0]),
           (isinstance(mixture, TGeoMixture), True), (mixture.GetNelements(), 1),
           (mixture.GetDensity(), 2.0), (mixture.GetA(), 39.948))  # fmt: skip


#: ROOT's own ``geom/test/material_name_collision.gdml``: names unique in the XML by a
#: ``0x`` address, and an element whose ``name`` is not the symbol a mixture is read by.
COLLIDING = """<?xml version="1.0"?>
<gdml>
  <materials>
    <element Z="26" formula="FE" name="Iron0xaaa"><atom unit="g/mole" value="55.845"/></element>
    <element Z="28" formula="NI" name="Nickel0xbbb"><atom unit="g/mole" value="58.693"/></element>
    <material name="Iron0xccc" state="solid">
      <D unit="g/cm3" value="7.87"/><fraction n="1" ref="Iron0xaaa"/>
    </material>
    <material name="Alloy0xddd" state="solid">
      <D unit="g/cm3" value="8.2"/>
      <fraction n="0.5" ref="Iron0xaaa"/><fraction n="0.5" ref="Nickel0xbbb"/>
    </material>
  </materials>
  <solids>
    <box lunit="mm" name="world0x1a" x="1000" y="1000" z="1000"/>
    <box lunit="mm" name="cube0x1b" x="100" y="100" z="100"/>
  </solids>
  <structure>
    <volume name="ironVol0x2a"><materialref ref="Iron0xccc"/><solidref ref="cube0x1b"/></volume>
    <volume name="World0x2c"><materialref ref="Alloy0xddd"/><solidref ref="world0x1a"/>
      <physvol name="ironPV"><volumeref ref="ironVol0x2a"/></physvol></volume>
  </structure>
  <setup name="Default" version="1.0"><world ref="World0x2c"/></setup>
</gdml>
"""


def test_a_hexadecimal_address_in_a_name_is_dropped_as_root_drops_it(tmp_path: Path) -> None:
    """A GDML name's ``0x`` tail is unique in the XML only; ROOT registers the head."""
    ROOT.TGeoManager.Import(str(written(tmp_path, COLLIDING, "collision.gdml")))
    manager = ROOT.gGeoManager
    expect(([volume.GetName() for volume in manager.GetListOfVolumes()], ["ironVol", "World"]),
           ([shape.GetName() for shape in manager.GetListOfShapes()], ["world", "cube"]),
           ([medium.GetName() for medium in manager.GetListOfMedia()], ["Iron", "Alloy"]),
           ([material.GetName() for material in manager.GetListOfMaterials()],
            ["Iron", "Alloy"]),
           (manager.GetTopVolume().GetName(), "World"),
           (manager.GetTopVolume().GetNode(0).GetName(), "ironPV"))  # fmt: skip


def test_an_element_is_named_by_its_formula_and_titled_by_its_name(tmp_path: Path) -> None:
    """``<element formula="FE" name="Iron0xaaa">`` reads as element ``FE``: ROOT keys its
    table of elements on the symbol, and the one it has there is titled with its own name."""
    ROOT.TGeoManager.Import(str(written(tmp_path, COLLIDING, "collision.gdml")))
    iron = ROOT.gGeoManager.GetMaterial("Iron")
    alloy = ROOT.gGeoManager.GetMaterial("Alloy")
    expect((iron.IsMixture(), True), (iron.GetNelements(), 1),
           (iron.GetElement(0).GetName(), "FE"), (iron.GetElement(0).GetTitle(), "IRON"),
           (iron.GetWmixt().tolist(), [1.0]),
           ([alloy.GetElement(index).GetName() for index in range(2)], ["FE", "NI"]),
           (alloy.GetWmixt().tolist(), [0.5, 0.5]), (alloy.GetElement(2), None))  # fmt: skip


def test_a_placement_is_the_place_and_the_turn_the_file_states(tmp_path: Path) -> None:
    ROOT.TGeoManager.Import(str(written(tmp_path)))
    world = ROOT.gGeoManager.GetTopVolume()
    turns = [world.GetNode(at).GetMatrix().GetRotationMatrix().round(9).tolist() for at in (0, 2)]
    half = 0.707106781
    expect(({type(node.GetMatrix()) for node in world.GetNodes()}, {TGeoHMatrix}),
           (turns[0], [1, 0, 0, 0, 0, 1, 0, -1, 0]),
           (turns[1], [half, half, 0, -half, half, 0, 0, 0, 1]),
           (world.GetNode(3).GetMatrix().IsIdentity(), True),
           (world.GetNode(1).GetMatrix().GetTranslation().tolist(), [1.0, 2.0, 3.0]),
           (tuple(world.GetNode(0).GetMatrix().GetTranslation()), (0.0, 0.0, 10.0)))  # fmt: skip


def test_a_solid_kind_the_reader_does_not_build_is_refused_by_name(tmp_path: Path) -> None:
    document = DOCUMENT.replace(
        '<box name="box1" lunit="cm" x="2" y="4" z="6"/>',
        '<box name="box1" lunit="cm" x="2" y="4" z="6"/>\n'
        '  <ellipsoid name="ell1" lunit="cm" ax="2" by="3" cz="4"/>',
    ).replace('<solidref ref="sphere1"/>', '<solidref ref="ell1"/>')
    with pytest.raises(UnsupportedFeatureError, match="<ellipsoid>, which xrdroot's GDML"):
        ROOT.TGeoManager.Import(str(written(tmp_path, document)))


def test_a_mixtures_part_the_file_never_defines_is_refused_by_name(tmp_path: Path) -> None:
    document = DOCUMENT.replace('<fraction n="0.5" ref="argon"/>',
                                '<fraction n="0.5" ref="nothing"/>')
    with pytest.raises(ValueError, match="part 'nothing', which the file defines as neither"):
        ROOT.TGeoManager.Import(str(written(tmp_path, document)))


def test_the_world_volume_is_one_the_file_defines(tmp_path: Path) -> None:
    document = DOCUMENT.replace('<world ref="world"/>', '<world ref="nowhere"/>')
    with pytest.raises(ValueError, match="names the volume 'nowhere'"):
        ROOT.TGeoManager.Import(str(written(tmp_path, document)))


def test_a_file_that_is_neither_gdml_nor_a_root_file_is_refused_by_name(tmp_path: Path) -> None:
    path = tmp_path / "geometry.geo"
    path.write_text(DOCUMENT)
    with pytest.raises(UnsupportedFeatureError, match="neither a GDML document nor a ROOT"):
        ROOT.TGeoManager.Import(str(path))


def matter_moved_out(text: str, into: str = "<materials/>") -> str:
    """The document with its isotopes, elements and materials taken out of ``<materials>`` and
    put where ``into`` is, leaving an empty ``<materials/>`` in their place.

    ROOT's reader dispatches on each element's own name as it walks the document - ``<define>``,
    ``<materials>`` and ``<gdml>`` itself are all just places it finds them in - so a file that
    states its matter somewhere else is the same file to it.
    """
    opening, closing = "<materials>", "</materials>"
    start, end = text.index(opening) + len(opening), text.index(closing)
    emptied = text[: start - len(opening)] + "<materials/>" + text[end + len(closing) :]
    return emptied.replace(into, text[start:end] + into, 1)


def matter_stated_in_define(text: str = DOCUMENT) -> str:
    return matter_moved_out(text, "</define>")


def matter_stated_under_gdml(text: str = DOCUMENT) -> str:
    """The shape Geant4's exporter writes: the matter between ``</define>`` and
    ``<materials/>``, the way ROOT's own ``geom/test/no_extrusion.gdml`` has it."""
    return matter_moved_out(text)


@pytest.mark.parametrize(
    "document",
    [matter_stated_in_define(), matter_stated_under_gdml()],
    ids=["in-define", "under-gdml"],
)
def test_matter_stated_anywhere_in_the_file_is_read_as_though_it_sat_in_materials(
    tmp_path: Path, document: str,
) -> None:  # fmt: skip
    """ROOT 6.40.04 reads this document's matter out of wherever it sits and answers two media, a
    mixture ``Mix`` of one element, eight volumes and a closed geometry - pinned here."""
    geometry = ROOT.TGeoManager.Import(str(written(tmp_path, document)))
    world, mix = geometry.GetTopVolume(), geometry.GetMaterial("Mix")
    expect((world.GetMedium().GetMaterial().GetName(), "LAr"),
           (geometry.GetListOfMedia().GetSize(), 2),
           (type(mix).__name__, "TGeoMixture"), (mix.GetNelements(), 1),
           (mix.GetElement(0).GetName(), "AR"), (mix.GetWmixt().tolist(), [1.0]),
           (mix.GetDensity(), 2.0), (mix.GetA(), 39.948),
           (geometry.GetMaterial("LAr").GetDensity(), 1.396),
           (geometry.GetListOfVolumes().GetEntries(), 8),
           (geometry.GetListOfShapes().GetEntries(), 9),
           (geometry.IsClosed(), True))  # fmt: skip
