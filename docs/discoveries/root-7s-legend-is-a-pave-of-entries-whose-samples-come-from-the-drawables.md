---
title: "ROOT 7's legend is a pave of entries whose samples come from the drawables"
kind: "discovery"
summary: "RLegend is an RPave with REntry children, RCustomDrawable samples, and SaveAs draws it with matplotlib because there is no browser."
tags: [rcanvas, rlegend, root7, saveas, matplotlib]
created: "2026-12-04T17:45:00.000Z"
updated: "2026-12-04T17:45:00.000Z"
---

`RLegend` is not a separate drawing machine: ROOT 6.40 makes it a subclass of `RPave`, so its
corner, offsets, width, height, border, fill and text attributes are a pave's, and the legend's own
work is the entries and the title above them. Its two nested names are `RLegend::REntry` - a label,
four on/off parts (`line`, `fill`, `marker`, `error`) and the drawable the sample stands for - and
`RLegend::RCustomDrawable`, which is an entry's sample when no drawable is behind it.
`AddEntry(drawable, label, option)` names a drawable the pad already holds and returns nothing, while
`AddEntry(label, option)` makes the custom drawable, appends the entry and hands the sample back to be
styled. The option letters only turn parts on; a part is turned off afterwards through the entry's own
setter. A sample's colours and widths are read from the drawable's own `line`, `fill` and `marker`
groups where it has them, and from a fresh default group where it does not.

```mermaid
graph TD
  P[RPave: corner, offsets, width, height, border, fill, text] --> L[RLegend: title, entries]
  L --> E1[REntry: label, line, fill, marker, error]
  E1 --> D[the drawable the pad holds]
  L --> E2[REntry: label, parts]
  E2 --> C[RCustomDrawable: line, fill, marker]
```

`RCanvas::SaveAs` is the other half of the story. ROOT makes the picture in a headless web browser,
which xrdroot does not drive, so the canvas is drawn with matplotlib instead (`pyroot/rcanvas/paint.py`)
and written in the format the suffix names. Everything ROOT 7 places by a fraction of the pad is drawn -
paves, legends, lines, boxes, text, markers, frame titles, `RAxisDrawable` - and what it cannot draw is
named once in a warning: a ROOT 6 object, which `TObjectDrawable` would hand to ROOT's own painters, and
a frame's axes. A tutorial whose whole blocker was a refusal therefore stops failing without its picture
matching ROOT's: `visualisation/rcanvas/df104.py` now runs to the end in 220 s and reports DIFF (the
fit's `Edm` digits, and 0.74 image similarity because its seven `TObjectDrawable` histograms are left
out), where the baseline had it UNSUPPORTED.

`RPadBase` has two shapes of `Draw`, and ROOT tells them apart by the argument: `Draw<T>(args...)`
makes a new drawable of the type in the brackets, while `Draw(drawable)` puts a drawable already in
hand on the pad as it is, through the `shared_ptr<RDrawable>` overload. Only a ROOT 6 object goes
through `GetDrawable(what)` into a `TObjectDrawable`. So `canvas.Draw(legend)` must add the legend
itself: wrapping it in a `TObjectDrawable` leaves the pad holding something the painter cannot draw,
which `SaveAs` then names in its warning instead of drawing a legend.

## What to do

- A drawable handed to `Draw(drawable)` is the pad's primitive itself - `pads._made` returns it - and
  only a ROOT 6 object is wrapped in a `TObjectDrawable`.
- Adding an ROOT 7 primitive means adding a drawer to `paint.DRAWERS`, the more particular class first,
  and naming in `paint.paint`'s warning whatever it deliberately leaves out.
- `tests/test_pyroot_rcanvas_legend.py` reads the written PNG back as a mask - a red border column at
  each side of the box, and one band of ink per line of writing - rather than trusting that a file was
  written; do the same for any new primitive.
- The harness gate runs `pytest --cov=$(dirname NEW_FILE)` for every added source file, so a new module
  inside a package measures that whole package: the changed test files must cover its neighbours too.
