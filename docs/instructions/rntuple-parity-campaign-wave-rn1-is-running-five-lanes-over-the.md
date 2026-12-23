---
title: "RNTuple parity campaign: wave RN1 is running, five lanes over the 24-front residue"
kind: "instruction"
summary: "RNTuple campaign wave RN1 launched: five lanes over 24 fronts, floor 27, oracle-byte gates; harvest order recorded."
tags: [rntuple, campaign, wave-rn1, lanes, harvest, floor]
created: "2026-12-21T17:22:00.466Z"
updated: "2026-12-21T17:22:00.466Z"
---
The RNTuple parity campaign opened with wave RN1 on 2026-12-21, launched as workflow run `rntuple-wave-rn1-mxxjl5wl-6nhtt5`: five lanes over the 24 non-PASS fronts of `gtest/tree/ntuple` and `gtest/tree/ntupleutil`, in the shared worktree `/tmp/xr-gtree` (branch `fix/gtree`) with hard file ownership and a patch-file protocol for cross-owned files. The floor is frozen at 27 PASS ids (`/tmp/gtree-probe/floor-rn1.txt`); the residue roster with case counts is `/tmp/gtree-probe/residue-rn1.txt`; the wave brief with the environment, discipline and ownership table is `/tmp/gtree-probe/BRIEF-RN.md`; lane reports land in `/tmp/gtree-probe/reports/rn-{r1..r5}.md`.

Lane assignments: **r1** the byte-format core (ntuple_endian, ntuple_packing, ntuple_compat — the only lane allowed a pyrntuple clone, as sibling `pyrntuple-r1`); **r2** model extension and evolution (modelext, evolution_type, evolution_shape, emulated, multi_column — owns model.py, reader.py, pages.py); **r3** class-typed fields and SoA (rfield_class, rfield_streamer, rfield_vector, ntuple_soa — owns the two fields.py and columns.py, builds on the streamer-info record of commit 9e45634); **r4** writer/merger/storage (ntuple_merger at 38 cases the biggest single flip, storage, minifile, largefile2 — owns writer.py and rntuple/__init__.py); **r5** descriptors and inspection (attributes, show, type_name, types, bulk, ntupleutil exporter and inspector at 25 cases — owns descriptor.py, reading.py, views.py). `ntuple_extended` is assigned to nobody this wave: its TIMEOUT is a box-load artifact (load 114–143 at measurement time) and the parent reruns it on a quiet box.

The wave's method gate, carried in every brief: byte-level fixes are judged against the ROOT 6.40.04 oracle's own output (dump the oracle's bytes, match exactly, hold in a golden test), on the pattern of the streamer-info record that closed `ntuple_serialize` 27/27.

## At harvest (the wave loop's order)

```text
1. zombie check: ps aux | rg 'xrdroot run'    2. read all five reports + run results
3. poll the worktree and branches - NEVER trust a NULL lane summary
4. land patch-file leavings under the three-gate rule (apply-check, own tests, neighbour PASS)
5. smoke-import every merge resolution; run the merged files' tests
6. rerun the ntuple subset; floor check: 27 ids must all still PASS (durations only if load < 20)
7. rerun ntuple_extended alone on a quiet box - its TIMEOUT verdict is provisional
8. roster the residue again; next wave
```
