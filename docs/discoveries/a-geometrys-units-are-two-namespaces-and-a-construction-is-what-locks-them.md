# A geometry's units are two namespaces, and a construction is what locks them

`TGeoSystemOfUnits.h` and `TGeant4SystemOfUnits.h` are not two names for one set. Each computes
its own constants from four bases — a millimetre, a nanosecond, a megaelectronvolt and Planck's
constant — so `TGeoUnit.cm` is 1 and `TGeant4Unit.cm` is 10, and `TGeoUnit.alpha_rcl2` is
5.7946715103623836e-28 where Geant4's is 5.7946725510486721e-26, a hundredfold, because it is a
square of the system's own length. Both are reproduced by computing them the way the headers do,
never by copying printed numbers, and `current()` in `pyroot/geom/units.py` is the one place the
system in force enters the maths.

## What locks a system, and what only announces one

`TGeoManager::SetDefaultUnits` asked for the system already in force does not announce anything
and does not check the lock: it sets `gGeometryLocked = true` and returns. That is how every
element and every material locks the system — `TGeoElement.cxx:105/122/138` and
`TGeoMaterial.cxx:77/108/150/201/241/283` each end their constructor with
`TGeoManager::SetDefaultUnits(TGeoManager::GetDefaultUnits())`. So a geometry is built in the
system that was in force when its first element appeared, and switching after that is a `Fatal`
at `<TGeoManager>` — not at `<TGeoManager::SetDefaultUnits>`, which is the name of the call ROOT
does *not* use.

`LockDefaultUnits(new_value)` answers the flag it **found** and then assigns the one it is
given, so a second `LockDefaultUnits(False)` on a locked geometry answers `False`: the first one
unlocked it.

## A mixture has two length routes, and the Geant4 one is not unit-safe

`AddElement`→`AverageProperties` is Geant3's: it works the radiation length out itself and scales
by the system's centimetre. `ComputeDerivedQuantities` is Geant4's: `radinv` is a sum of
`atoms × GetfRadTsai() / cm2`, and the comment in `TGeoMaterial.cxx` says the Tsai factor is
already in square centimetres — true only for an element made in TGeo's units. Switch to Geant4's
after the elements exist and the factor is a hundred times TGeant4's `cm2`, so the radiation
length comes out a hundred times too long, 36083.000716 where the same mixture derived entirely
in Geant4's units gives 360.82994245. Both are reproduced; the interaction length is unaffected,
since it never uses that factor.

```mermaid
flowchart TD
    A[an element or a material is made] --> B[SetDefaultUnits GetDefaultUnits]
    B --> C[gGeometryLocked = true]
    C --> D{SetDefaultUnits kG4Units later}
    D -- locked --> E["Fatal in TGeoManager"]
    D -- unlocked --> F["Info Changing system of units"]
    G[ComputeDerivedQuantities] --> H["radinv = sum atoms x Tsai / cm2"]
    H --> I["element made before the switch: Tsai in cm2, divided by 100 in mm2"]
```
