---
title: "A bench step is a slice, and the picture under a collection cut is swept"
kind: "architecture"
summary: "Keep every bench job step a slice: use Slices (SELECT = 1M entries, a quarter of the tree), Sweeping for a picture under a per-element cut, and never fill the outline inside a paint step."
tags: [bench, steps, slices, painting, sweeping, memory]
created: "2026-12-04T12:53:38.319Z"
updated: "2026-12-04T12:53:38.319Z"
---
A bench job's step must be a slice of entries, and the one picture no read can fill is a picture under a cut over a collection: `_kept.Sweeping` paints it a slice at a time, `Workbench._painting_steps` runs that sweep as the first steps of an explore, and `_outline_steps` then paints the shape the cut removed, because that shape's axis is only known once the bars are booked.

## The pieces that make a step a slice

- `_kept.Slices` — one selection worked out a slice of entries at a time; `Held.sliced` gives one,
  and a per-element cut keeps only its fill count (see the gotcha about cuts over collections).
  Its slice is `_kept.SELECT` (a million), capped at a quarter of the tree by `_slice_of`, because
  a selection is one formula over values already in memory: the walk a page does for its entry
  numbers is 0.5 s in 73 slices and was 1.6 s in 363 chunks of a read's size.
- `_kept.Painting.feed` — a read's chunk binned into the histogram the engine already booked.
- `_kept.Sweeping` — the selection *and* the drawn expression read a slice at a time and the kept
  elements fed to the same `Filling`; the last slice is exactly `TTree::Draw`'s picture, because it
  is the same plan, the same booking from the same first fills and the same `TH1::Fill` in the same
  order. Check any change to it against `TTree::Draw` bin for bin, and against `sumw2`.
- `Workbench._rows_page` — a generator: eight columns a step, and the page just read kept by
  `_page_key` so the same page again is a lookup. A page of a hundred rows is 81 baskets opened and
  decoded whatever it holds, which is 0.4 s on `data_D.1lep.root` and cannot be sliced down.
- `Workbench._before` — the outline behind the bars, kept by `expression + axis + tree`
  (`_before_kept`): filling one is a pass over the whole column, and a face asks for it at every
  tenth of a job.

## The trap

`_bars_of` must not compute the outline while a job is filling the picture: `drawn.axes[0]` is
provisional until the booking, so the outline would be filled on the wrong axis *and* a pass over
130 million values would land inside one step. It is painted by `_outline_steps` after the bars and
cached then.

```mermaid
flowchart LR
  job[job step] --> slices[Slices: 1M entries]
  slices --> mask[per-entry mask, kept]
  slices --> fills[fill count, kept]
  job --> sweep[Sweeping: selection + expression]
  sweep --> painting[Painting: the engine's Filling]
  painting --> bars[bars at every step]
  bars --> tiles[tiles, one fit a step]
  painting --> outline[_outline_steps: the shape the cut removed]
```
