# An overlap check samples the surface a shape is drawn at

ROOT's `TGeoChecker` decides that two placed shapes overlap by sampling each one's
drawn surface and asking whether a sample of one lands inside the other — never by
intersecting the solids — so its answers are exactly as good as the tessellation is,
and xrdroot's `CheckOverlaps` now reproduces that sampling rather than approximating
it. The arithmetic lives in pygeom 1.3.0 (`pygeom/inside.py`: `inside`, `depth`,
`sampled`) because it is geometry and knows no ROOT name; `pyroot/geom/checks.py`
is ROOT's face on it, `TGeoChecker` and `TGeoOverlap`.

## What ROOT samples, and why the vertices are not enough

`TGeoChecker::GetMeshPoints` is the lookup; `BuildMeshPointsCache`
(`geom/geomchecker/src/TGeoChecker.cxx:1530-1560`) is what fills a shape's list: the shape's own mesh points through
`SetPoints`/`GetMeshNumbers`, and then `GetPointsOnSegments(nMeshPoints, points)` —
`TGeoBBox.cxx:702` — which spreads `nmesh` more points along the shape's edges, an
equal share on every edge, each at `1/(share + 1)` of the way from that edge's first
end, with the remainder given to the last edge. `fNmeshPoints` is 1000
(`TVirtualGeoChecker.h`), and `TGeoManager.SetNmeshPoints` moves it. Sampling only the
vertices cannot see a one-centimetre overlap between two boxes whose faces cross: no
vertex of either is inside the other. The edge samples are what catch it, and they are
why `pygeom.sampled(mesh, npoints)` reproduces ROOT's fill order rather than inventing
one.

## A candidate with a composite, a tessellation or an assembly is dropped unasked

`TGeoChecker::ComputeOverlap` opens with

```cpp
if (m1.fNPoints <= 0 || m2.fNPoints <= 0) return kFALSE;
```

(`:1100-1135`). A composite, a tessellated shape and an assembly have no mesh points of
their own, so a candidate with one of those on either side yields no answer at all.
That is the whole reason `geom/test/no_extrusion.gdml` — a union mother with a
polycone daughter — answers zero overlaps in ROOT, and xrdroot's `_meshed` guard is
the same rule. Without it the union's mesh produces a false positive.

## Even with edge samples a flush overlap hides, in ROOT and here

Two boxes flush in two axes and overlapping only in the third share no sample: every
point of one lies on or outside the other's surface, and every point of the other
likewise. ROOT answers zero and so does xrdroot — parity, not a bug to chase. The
tolerance a caller gives is what discards answers nearer than it.

## The two `Safety` rules are different, and must not share a signer

`TGeoShape::Safety(point, in)` (`TGeoBBox.cxx:1096-1117`) trusts the caller's flag: it
answers the distance, negated when the caller's belief turns out wrong. A composite is
not a shape in that sense. `TGeoCompositeShape::Safety` is `TGeoBoolNode`'s rule
(`geom/geom/src/TGeoBoolNode.cxx`, `TGeoUnion::Safety` at `:837-856`,
`TGeoSubtraction::Safety` at `:1148`): each part is asked `Contains` in the part's own
frame, then `Safety` with **that part's** answer as its flag, and the two answers are
combined by the operator — `Min` for a union's overlap, the branch's own answer when
only one part holds the point, `Min` of the two for a subtraction's wall. A point on
the side the caller did not name yields exactly `0.0`, never a negative number. Our
`TGeoBoolNode.safety(sides, inside)` is that rule, one override per operator; the
scalar shapes' `_signed` is the other and stays where it is.

```mermaid
flowchart TD
    A["TGeoChecker.CheckOverlaps(node, ovlp)"] --> B["every daughter, and the mother"]
    B --> C{"composite, tessellated or assembly?"}
    C -->|yes| D["no mesh points: dropped"]
    C -->|no| E["sampled(mesh, fNmeshPoints)"]
    E --> F["sample A against B, and B against A"]
    F --> G{"another's point inside this one?"}
    G -->|no| H["no overlap"]
    G -->|yes| I["Safety at that point, in the nested frame"]
    I --> J{"deeper than ovlp?"}
    J -->|no| H
    J -->|yes| K["TGeoOverlap, at most 100 points"]
    K --> L["SortOverlaps: Compare, kind then depth"]
```

## Ordering, naming and the marker's two counts

`TGeoManager::SortOverlaps` is nothing but `fOverlaps->Sort()`
(`TGeoManager.cxx:2547-2550`), and `TGeoOverlap::Compare`
(`geom/geomchecker/src/TGeoOverlap.cxx:96-113`) orders by kind first — overlaps before extrusions — and then by depth, deepest first. So
`TObjArray.Sort` has to sort by `Compare`; xrdroot's goes through `cmp_to_key` because
Python cannot sort by an arbitrary three-way method otherwise. A record's name is empty
until the sort finishes, then `ov00000`, `ov00001`, … in that order. `ComputeOverlap`
stops recording at a hundred points, and `TPolyMarker3D`'s `GetN` reports ROOT's
*doubled buffer capacity* where `Size` reports the points recorded — 32 and 26 for a
twenty-six-point overlap, so it is `GetN` that must not be read as a count.

## What this costs

A check is as exact as the tessellation and no more; a curved surface answers within its
facet's sagitta, which is why a caller passes the tolerance it can live with. On
`no_extrusion.gdml` the whole check of five candidates takes about 6 ms and answers
zero overlaps, as the oracle does.
