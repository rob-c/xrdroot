`TGeoTessellated` is a solid of flat facets, and its ROOT test asks it for the surface methods a primitive shape has: its signed volume, the nearest facet's normal, and the distances a ray travels inside or outside it. `xrdroot` had only the facet list and the generic mesh-based containment.

## What ROOT answers

`TGeoTessellated::Vertex_t` is the nested vertex type `AddFacet` takes, and it is also `ROOT::Geom::Vertex_t`. `IsDefined()` becomes true only after `CloseShape`, while an unchecked close leaves `IsClosedBody()` false. `Capacity()` sums `a · (b × c) / 6` over each facet's triangle fan. `ComputeNormal` picks the nearest facet, orients its winding normal toward the hint direction, and answers `(1, 0, 0)` when there are no facets. `DistFromInside` and `DistFromOutside` are Möller–Trumbore ray distances over the fan, returning `TGeoShape.Big()` when the ray misses.

## Where it lives

`src/xrdroot/pyroot/geom/polyshapes.py` now has the fan, segment-distance and ray helpers and the five methods, pinned by `tests/test_pyroot_geom_polyshapes.py` and ROOT's `geom/test/test_tessellated.cxx`.
