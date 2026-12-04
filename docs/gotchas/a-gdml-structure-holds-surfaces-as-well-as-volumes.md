A GDML `<structure>` holds more than volumes: skin, border and surface surfaces sit beside them, describing how light crosses a boundary, and none of them has a `<solidref>`. Reading every child of `<structure>` as a volume therefore refuses a perfectly good file with a message about a missing `solidref`.

## The signal

`visualisation/geom/gdml/testoptical.C` died at `TGeoManager::Import` with
`a <physvol> has no <solidref>` — a sentence about a `<physvol>` for a file whose
`<physvol>`s are all correct.

## Where it came from

`geom/gdml.py::_volumes` looped over the children of `<structure>` and asked each for a
`<solidref>`; `<skinsurface>` and `<bordersurface>` have none. The message named
`<physvol>` because one helper `_named(element, tag)` serves three call sites, so read the
file rather than the sentence.

## What is there now

`_volumes` skips anything whose tag is not `volume`. The file then stops at
`<opticalsurface>`, which is the real remaining gap: `TGeoOpticalSurface` (its `type`,
`model`, `finish` and `value`), `TGeoManager::GetListOfOpticalSurfaces`, the skin and
border lists, and the GDML/ROOT round trip the tutorial checksums. That is a feature, not a
parse fix, and the refusal says so.
