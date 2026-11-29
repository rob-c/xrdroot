---
title: "A projection and a profile read the same letters in opposite directions"
kind: "gotcha"
summary: "Project3D('yx') keeps the letters reversed (first axis is y) while Project3DProfile('yx') gives an x-by-y grid, and the profile is named <hist>_p<letters>, titled \"<title> profile <letters> projection\"."
tags: [th3, projection, profile, root-oracle, naming]
created: "2026-11-28T18:43:35.188Z"
updated: "2026-11-28T18:43:35.188Z"
---
`TH3::Project3D("yx")` and `TH3::Project3DProfile("yx")` read the same two letters in **opposite** directions, and they name their results differently. Both were measured on the 6.40 oracle with one cube (`TH3D("cube", "a cube", 2, 0, 2, 3, 0, 3, 2, 0, 2)`).

## The two directions

- `Project3D("yx")` keeps the letters in the order ROOT's `DoProjection` documents - "the other way round" - so the result's **first** axis is y and its second is x: two axes of three bins and two, and the sum over z at (y, x).
- `Project3DProfile("yx")` profiles **along z** on an x-by-y grid: its axes are two of x and three of y, and the contents are the mean of z in each cell. The profile needs the letters reversed from what `_letters` answers, which is why `reshaping.projection_profile` calls `kept.reverse()`.

```mermaid
flowchart TD
    A["cube: x 2 bins, y 3 bins, z 2 bins"] --> B["Project3D('yx')"]
    A --> C["Project3DProfile('yx')"]
    B --> D["TH2D named cube_yx: axis0 = y (3), axis1 = x (2)"]
    C --> E["TProfile2D named cube_pyx: axis0 = x (2), axis1 = y (3), contents = mean of z"]
```

## Names and titles

- `Project3DProfile` names the profile `<histogram>_p<letters>` and titles it `<title> profile <letters> projection`: `cube_pyx`, `a cube profile yx projection`. An explicit name (`Project3DProfile("yx", "mine")`) replaces the name and leaves the title.
- A labelled axis keeps its labels: the profile's and the projection's axes carry the source axes' `SetBinLabel` names, in the axis each belongs to.

## The numbers that say which is which

For the cube holding four entries in cell (x bin 1, y bin 1, z bin 1), one in (x 2, y 1, z 1) and one in (x 1, y 2, z 2):

| what | ROOT |
|---|---|
| `Project3DProfile("yx")` contents | `[[0.5, 1.5, 0], [0.5, 0, 0]]` |
| its entries | 6 in all, 4 in the first cell |
| `Project3DProfile("zx")` contents | `[[0.5, 1.5], [0.5, 0]]`, 4 entries |

## Where this repository landed

`reshaping.projection_profile` answered `<histogram>_pf` with the histogram's own title, and the `TH3` wrapper appended the letters after `_pf` - two characters off ROOT's name and a whole title off. Both are ROOT's spelling now (`pyroot/core/histops.py` passes `_p<letters>`), and `tests/test_reshaping_profiles_engine.py` pins the two directions, the names, the titles and the labels.
