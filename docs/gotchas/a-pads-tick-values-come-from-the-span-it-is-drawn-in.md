---
title: "A pad's tick values must come from the span the picture is drawn in"
kind: "gotcha"
summary: "Take tick values from plotparts.y_range (cells, profile, points, else bars), never from bench.axes.y_range, which reads bar heights alone and silently gives (0, 1) for any 2-D picture."
tags: [gui, qt, painting, axes, workbench]
created: "2026-12-02T20:38:05.089Z"
updated: "2026-12-02T20:38:05.089Z"
---
A painter that draws several kinds of picture has two different ideas of a vertical span, and using the wrong one is silent: `bench.axes.y_range` reads bar heights only, so for a heat map, a surface or a profile it returns `(0.0, 1.0)` while `scales_for` maps the axis over the cells' rows. The axis then labels 0.0 to 1.0 through a map that starts at the first row, which stacks the whole scale into the bottom few pixels of the frame instead of raising anything.

## The rule

A tick's *values* and its *positions* must come from one function. In the workbench's pad that is `qtbench.plotparts.y_range(plot)` — cells' rows, then a profile's means and errors, then a sample's ranges, then the bars' heights — because it is what `scales_for` builds the y scale from. `bench.axes.y_range` stays the last case of that function and is never called for a tick directly.

The same shape of bug hid a `Profile`: `plotparts.x_range` had no case for one, so `PROF` was drawn in the unit interval and its means were squeezed against the left edge. Every kind of picture needs its own case in both span functions before its painter is written.

```mermaid
flowchart TD
    A["PlotData: cells? profile? points? bars?"] --> B["plotparts.x_range / y_range"]
    B --> C["scales_for -> axes.Scale"]
    C --> D["paint_x_axis / paint_y_axis: ticks"]
    C --> E["the mouse: pixel to value"]
    F["bench.axes.y_range (bar heights only)"] -.->|"never for a tick"| D
```

## Testing it

The failure is easy to miss: `where()` and `scales_for` agree whatever the span is, so a test that asks where a value lands still passes. Ask instead whether a labelled row exists where the value is — a heat map's third row, or the top row of the frame — as `test_the_vertical_axis_of_a_heat_map_is_ticked_in_its_own_rows` does, and check it fails when the old call is patched back in.
