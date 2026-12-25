# A GDML file's matter may sit anywhere in it, and ROOT reads it there

A GDML document has sections — `<define>` for constants, quantities, matrices and placements,
`<materials>` for matter, `<solids>`, `<structure>`, `<setup>` — and it is natural to read matter
out of the section named for it. ROOT does not. `TGDMLParse::ParseGDML`
(`geom/gdml/src/TGDMLParse.cxx:384-385`) keeps a whitelist of section *names* (`gdml`, `define`,
`element`, `materials`, `solids`), recurses through them, and processes every child it meets by
the child's own name. So an `<isotope>`, `<element>` or `<material>` is read wherever it sits.

Geant4's exporter leans on that. It writes its matter as children of `<gdml>` itself, between an
empty `<define>` and an empty `<materials/>`:

```xml
<gdml ...>
  <define>
    <position name="CS_1inTOPpos" x="0" y="0" z="0" unit="cm"/>
  </define>
    <isotope N="14" Z="7" name="Nitrogen140x7fd78af69c80">…</isotope>
    <element name="Nitrogen0x7fd78b011ec0">…</element>
    <material name="materials_Air0x7fd78adb5900" state="gas">…</material>
  <materials/>
  <solids>…</solids>
```

That is ROOT's own `geom/test/no_extrusion.gdml`, the input of `test_boolean_extrusion`. Our
reader dispatched on the section, so it read **nothing** from it — zero isotopes, zero elements,
zero materials — and `TGeoManager::Import` then failed on the first volume with

    KeyError: 'materials_Air0x7fd78adb5900'

raised where the volume asked `self.media[stated.material]` for a medium nothing had made.

`pygeom` 1.2.1 read matter inside `<define>`; 1.2.2 dispatches on the document's own children
too. `Reader.matter(entry)` is the one place that knows `isotope`, `element` and `material`, and
the document walk, `define()` and `materials()` all call it, so all three placements are read.

## What reading one such file back answers

The real file now answers ten isotopes, four elements and one material, and every volume of it
refers to that material. For the document in `tests/test_pyroot_geom_import.py`, whose matter is
moved into `<define>` in one case and left under `<gdml>` in the other, ROOT 6.40.04 answers the
same things either way: two media, a `TGeoMixture` named `Mix` of one element (`AR`, weight 1,
density 2, `A` 39.948), eight volumes, nine shapes and a closed geometry. Both spellings are
pinned there.
