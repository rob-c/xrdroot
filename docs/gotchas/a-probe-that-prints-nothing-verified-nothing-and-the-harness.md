---
title: "A probe that prints nothing verified nothing — run_source's file-stem rule and the honest probe harness"
kind: "gotcha"
summary: "run_source calls the function named like the file's stem (silent no-op otherwise) and probe C++ must be raw strings; /tmp/stdlib-probe/harness.py is the honest probe; subagent script files take bare `const meta`."
tags: [pycxx, probing, harness, subagents, workflow, pytest]
created: "2026-12-19T00:12:45.363Z"
updated: "2026-12-19T00:12:45.363Z"
---
Probing what the translator really does with a C++ construct needs the source translated AND run — and two traps made this session's first probes lie. The engine's `pycxx.run_source(source, "x.C")` calls the function named like the file's stem: `run_source(src, "cxx11_string.C")` whose function is `f()` calls nothing and returns quietly, so a probe that prints "RUNS" without the expected output has verified nothing — call the function directly, as `/tmp/stdlib-probe/harness.py` does. And probe sources must be raw Python strings: `"%d\n"` in an ordinary string becomes a literal newline inside the C++ literal and the preprocessor refuses with `'"' is not a character C++ source is written with`.

```text
probe(name, source, want)            /tmp/stdlib-probe/
  ├─ translate(source, name+".C")      ├─ harness.py   ← the honest probe
  ├─ exec module + call p()            ├─ stdlib16.js  ← the 16-area fan-out script
  └─ stdout == want ?                  └─ reports/     ← one markdown per area
       works | refused | fails | wrong      scratch/    ← files the probes make
```

`/tmp/stdlib-probe/harness.py` holds the two functions the sixteen area workers used: `probe(name, source, want=None, entry="p")` — translates through `xrdroot.pycint.translate`, executes the module, calls `p()`, compares stdout with libc++'s expected answer, and classifies `works | refused | fails | wrong` — and `report(area, rows)`, which writes `/tmp/stdlib-probe/reports/<area>.md` with every fails/wrong row standing alone as a failing case. Run it with `PYTHONPATH=/tmp/xr-stdlib/src:/tmp/pycxx-wt/src:/tmp/xr-engines` and the xrdroot venv's python, where `/tmp/xr-stdlib` is a worktree of `origin/main` and `/tmp/pycxx-wt` the engine's `ios-base-state` branch.

## The subagent script-file format

`subagent({workflow: "./file.js"})` scripts are statement bodies: `export const meta` is rejected ("'import' and 'export' may only appear at the top level") — declare `const meta` bare. The inline `args` form caps at 16 KiB, so a sixteen-brief fan-out belongs in a file (`/tmp/stdlib-probe/stdlib16.js`, validated with `subagent({action: "validate", workflow: ...})` before launch). A full pytest of the engine hangs when started through `busybox_job`'s PTY (idle CPU within seconds); the same command in a plain bash call finishes in ~140 s.
