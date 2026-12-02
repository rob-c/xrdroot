---
title: "Dash refuses one component as both an Input and an Output of one callback"
kind: "gotcha"
summary: "A Dash component cannot be an Input and an Output of one callback, so the workbench cut box writes a `scratch` store instead; and a POST to `/_dash-update-component` must carry `outputs` or a single-output callback answers 500."
tags: [dash, gui, workbench, callbacks, store, smoke-test]
created: "2026-12-01T21:31:50.171Z"
updated: "2026-12-01T21:31:50.171Z"
---
The workbench's cut box is both a thing the user types into (an Input) and a thing the server clears once the cut is kept (an Output), and Dash will not have one component in both roles of the same callback: the wiring is a circular dependency, and because the check lives in the browser's renderer the server still starts, so the symptom is a callback that silently never fires. The page carries two stores instead — `scratch` for the box's text and `selection` for the joined live cut — which is also what makes a cut switched off redraw the plot and the grid.

```mermaid
flowchart LR
  box["cut box (debounced)"] -->|Input| typed["_typed: scratch store"]
  typed -->|Input| edited["cut list callback"]
  edited -->|Output| sel["selection store"]
  sel -->|Input| plot["plot callback"]
  sel -->|Input| grid["grid callback"]
```

## The two-store chain

`cut` (the box) is an Input of a callback whose only job is to copy the text into `scratch`. The cut list's callback reads `scratch`, gives it to the viewer's scratch, and writes `selection` = `viewer.cut`. The plot and the grid take `selection` as an Input, so a cut typed in the box and a kept cut switched off both reach them, and no component writes what it reads. Clearing the box after a cut is kept still works: the list's callback writes `cut` back to `""`, which fires the copy, which writes `scratch`, which re-runs the list once more and then stops because nothing changed.

## Driving a page over POST

A smoke test posts to `/_dash-update-component` with `output` (the key from `/_dash-dependencies`: `a.prop` for one output, `..a.prop...b.prop..` for several), `inputs`, `state` if any, `changedPropIds`, and **`outputs`** — an object for one output, a list for several. The server reads `body["outputs"]` as the callback's output spec, so leaving it out answers 500 `InvalidCallbackReturnValue: ... wildcard multi-output` even for a callback with a single output.
