---
title: "A cut over a collection keeps no mask of the entries, so a page must walk it"
kind: "gotcha"
summary: "A cut on a jagged branch answers per element; Held.mask returns None for it, so counting, paging and the status bar must use Slices or they become whole-tree passes."
tags: [bench, cuts, jagged, memory, paging]
created: "2026-12-04T10:27:46.640Z"
updated: "2026-12-04T10:27:46.640Z"
---
`lep_pt > 25000` on an ATLAS ntuple is true of some of an entry's leptons and not of others, so `Held.mask` refuses it (a mask is one bool per entry) and everything that used to ask the mask for a number fell back to `counted()`, one `TTree::Draw` of the whole tree: 8.5 s for the status bar, 16 s for a cut row, 845 s for a page of 100 rows on `data_D.1lep.root`.

```text
cutting ──> Slices(step: 1M entries, at most a quarter of the tree) ──> Mask (per-entry cut) ──> Held.keep_mask
                                        └─> fills count (per-element) ──> Held.keep_count
check() / status() / cut_rows() / keeping ──> the kept mask or count   (reads nothing)
paging ──> _walking (Slices, a slice a step) ──> entry numbers ──> TTreeViewer.passing_at
exploring / fitting ──> _kept.Sweeping (a slice of entries a step) ──> the bars ──> the tiles
```

## What to do instead

- `Held.sliced(viewer, text)` returns a `Slices`: the selection worked out `_kept.SELECT` entries at a time - a million, and never more than a quarter of the tree - from the kept columns or from the tree, keeping a `Mask` of the entries for a per-entry cut and only a fill count for a per-element one.
- `Workbench.cutting` steps one `Slices`; `Held.keep_mask`/`keep_count` keep what it found, so `keeping`, `check()`, `status()` and `cut_rows()` afterwards read nothing.
- `Workbench._walking`/`_rows_page` walk the cut's own branch a slice at a time to find a page's entry numbers, then `TTreeViewer.passing_at` reads only those rows.
- `Formula.per_element` says whether a cut loops *before* anything is evaluated — evaluating a 72.8-million-entry column to discover the answer is per element is a pass for nothing.
- A *picture* under such a cut is `_kept.Sweeping`: the selection and the drawn expression read a slice of entries at a time, the elements it keeps binned into the histogram the engine booked. `Workbench._painting_steps` runs it as the first steps of an explore (and `_outline_steps` then paints the shape behind the bars), so a tile is never fitted to a picture that is not up.

## What is still whole-tree

A picture the fill cannot honour is still the engine's `Draw`: a selection that weighs each entry by its own value, a scatter or a profile of two expressions, and a selection whose values are neither a mask nor a formula a slice can be worked out from. On `data_D.1lep.root` that is 21 s of a single step. `_values.read` also still widens a whole column to float64 for a two-expression picture.
