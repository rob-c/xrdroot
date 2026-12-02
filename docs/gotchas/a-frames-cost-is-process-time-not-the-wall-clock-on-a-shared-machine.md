---
title: "A frame's cost is the process's CPU time, not the wall clock, on a shared machine"
kind: "gotcha"
summary: "Time the workbench's painter with time.process_time and take the median of many frames: on a machine running several agents the wall clock reported 216 ms for a frame whose own CPU cost is 22 ms."
tags: [gui, qt, painting, performance, timing]
created: "2026-12-02T21:50:00.000Z"
updated: "2026-12-02T21:50:00.000Z"
---

`render_image` of a 30x30 `LEGO2` at 900x600 was reported at 215.8 ms a frame, which reads as a
painter four times over its 33 ms budget. It was the machine: `uptime` said a load average of 82,
and the same call, timed by `time.process_time()` over twenty frames, costs 27.9 ms of the
process's own CPU, with a median of 22 ms of wall time when the machine has a moment. Every
conclusion drawn from one wall-clock sample was wrong, including a hunt for a slow `QPainter` path
that does not exist.

## What to do

- Time a frame with `time.process_time()`, which counts only this process: another agent's load
  cannot inflate it. Report the median over twenty or more frames, and the load average beside it.
- Keep one wall-clock figure as well - what a hand feels - and read it as an upper bound.
- Before blaming a change, time the *parts* the same way: wrapping `plot3d.paint`, `_lego` and
  `_box` with `process_time` showed where the frame's 22 ms actually is, which one wall-clock
  sample could not.
- Do not raise a timeout or rewrite a painter on the strength of a load-inflated sample.
  `AGENTS.md` says the same thing about timeouts: rerun alone before calling one a regression.

```mermaid
flowchart LR
    A["one perf_counter sample: 216 ms"] --> B{"load average?"}
    B -->|"82"| C["time.process_time, 20 frames"]
    C --> D["median 27.9 ms CPU: inside the 33 ms budget"]
    B -->|"under 1"| E["the wall figure is the frame's"]
```
