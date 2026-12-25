# A GDML file's matter may sit in `<define>`, and ROOT reads it there

A GDML document has four sections a reader might look in for matter — `<define>`, `<materials>`,
`<solids>` and `<structure>` — and `<define>` is where constants, quantities, matrices and
placements live. It is also where Geant4's exporter puts its isotopes, elements and materials,
leaving `<materials/>` empty behind them. ROOT's reader does not care which section holds an
entry: `TGDMLParse::ParseGDML` (`geom/gdml/src/TGDMLParse.cxx:384-385`) keeps a whitelist of the
section *names* and processes each child by its own name, so a `<material>` in `<define>` is read
by `MatProcess` exactly as one in `<materials>` is.

xrdroot's own reader dispatched on the section, so it read no matter at all from a file shaped
that way. `TGeoManager::Import` then failed on the first volume with

    KeyError: 'materials_Air0x7fd78adb5900'

raised where the volume asked `self.media[stated.material]` for a medium nothing had made. That
is ROOT's own `geom/test/no_extrusion.gdml`, the input of `test_boolean_extrusion`, so the test
could not get as far as the overlap check it exists for.

`pygeom` 1.2.1 reads matter wherever the document states it: `Reader.matter(entry)` dispatches on
`isotope`, `element` or `material` and both `define()` and `materials()` call it.

## What reading one such file back answers

Nothing else moves. A `<define>` entry that is not matter — a constant, a quantity, a matrix, a
position or a rotation — is read by the method that owns it, and the media are numbered and the
mixtures built in the order the document gives them, which is the order ROOT's maps have.

Reading the file back, ROOT 6.40.04 answers two media, a `TGeoMixture` named `Mix` of one element
(`AR`, weight 1, density 2, `A` 39.948), eight volumes, nine shapes and a closed geometry. Pinned
in `tests/test_pyroot_geom_import.py` against a document whose matter has been moved from
`<materials>` into `<define>` and whose `<materials>` is left empty.
