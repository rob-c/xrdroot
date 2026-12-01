---
title: "Two crash waves hid the real causes: a 485-tutorials measurement after them"
kind: "discovery"
summary: "The 438-PASS crash run became 485 PASS after fixing the facade's fmin fields and gSystem's factory shape; 149 real FAILs remain, with the tail ranked here."
tags: [tutorials, measurement, pyminuit, gsystem, triage, campaign]
created: "2026-11-30T20:37:00.913Z"
updated: "2026-11-30T20:37:00.913Z"
---
Two crash waves, both from the pyminuit switch and the same day's `systemsession` commit, had hidden the suite's real causes under 273 FAILs: a fresh whole run against `origin/main` at `bc6926a4` (30 Nov, oracle cached, jobs 8) gave **PASS 438 of 1189** — 104 FAILs were the facade's missing `fmin.nfcn`/`has_accurate_covar` (every fit that prints Minuit's summary died) and 76 were `ROOT.gSystem` being a factory function rather than the object. With both fixed (branch `tutor-campaign`, rebased on `db0b063f`) the same run gives **PASS 485, DIFF 159, FAIL 149, UNSUPPORTED 64, SKIP 323, ORACLE-FAIL 5, FLAKY 4**: crashes became classified causes — DIFF rose from 96 to 159 because tutorials that used to die now run to completion and differ honestly.

```mermaid
flowchart TD
    A["run A: PASS 438, FAIL 273<br/>at origin/main bc6926a4"] --> B{"why failing?"}
    B --> C["104: pyminuit facade<br/>fmin.nfcn / has_accurate_covar"]
    B --> D["76: gSystem is a function,<br/>not the object"]
    C --> E["run B with both fixed:<br/>PASS 485, DIFF 159, FAIL 149"]
    D --> E
    E --> F["DIFF 159: Minuit2 stepping<br/>(another session, in flight)"]
    E --> G["FAIL 149: timeouts, string Draw,<br/>the one-name tail"]
```

## The 149 FAILs, grouped (run B, `~/.cache/xrdroot-runs/tutorials-20261130-b`)

| tutorials | cause |
|---|---|
| ~18 | timeouts: df101, df102 ×2, df104, df107, hist102, minuit2FitBench, rs401d… — the speed items |
| 4 | `list indices must be integers` in translated C++ |
| 6 | missing input files (`No such file or directory`) — fixture/working-copy questions |
| 2 | string-valued `TTree::Draw` (hist006 ×2) |
| 1 each | `TH1::AndersonDarlingTest`, `TInterpreter::GetCurrentMacroName`, `RNTupleModel.SetDescription`, `TFileMerger.AddObjectNames`, `TROOT.SaveContext`, `TSelector.GetSelector`, `TMacro.Write`, `TFile::SetCacheFileDir`… |

The 159 DIFFs by area: roofit/roofit 45 and math/fit 25 are Minuit2's stepping and voice (the MnLineSearch port another session is landing now); hist 12 and machine_learning 12 are print/table formatting; io/tree 11 is the byte-exact tree work.

## What this means for the campaign

The suite's number will not reach the committed 564 baseline until the Minuit2 stepping DIFFs close (in flight elsewhere); the campaign's work is the 149-FAIL tail and the roofit-class DIFFs. Both crash fixes are on `origin/tutor-campaign` waiting for a green gate to merge to main — the base `origin/main` itself is red from the same migration (roofit fit result tests, `test_fit_backends` message pins, `gui/three_d.py::_box` NPath).
