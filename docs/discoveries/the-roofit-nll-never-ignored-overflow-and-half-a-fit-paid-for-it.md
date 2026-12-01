---
title: "The RooFit NLL never ignored overflow, and half a fit paid for it"
kind: "discovery"
summary: "The RooFit NLL's guards ignored divide and invalid but never over - every overflowing probe formed a RuntimeWarning nobody read, half a binned fit's CPU. Landed in 42f85627: 8.0 ms to 3.4-4.0 ms, values identical."
tags: [performance, roofit, errstate, fits, profile]
created: "2026-12-01T09:21:04.805Z"
updated: "2026-12-01T09:21:04.805Z"
---
The RooFit fit's errstate hoist landed (`42f85627`), and it found something bigger than the 248 guard pairs: **the NLL's per-evaluation guards ignored `divide` and `invalid` but never `over`**, so every overflowing probe on a binned fit formed and wrote a `RuntimeWarning` that nothing read. Under today's load the binned 100k Gaussian measured **8.0 ms without the change and 3.4-4.0 ms with**, interleaved A/B/A/B by CPU time, values identical to the last digit — half the fit's CPU was warning machinery.

```bash
cd ~/.cache/xrdroot-runs/bench-fit && sed 's/perf_counter/process_time/g' pdffit.py > pdffit_cpu.py
for round in 1 2; do
    python pdffit_cpu.py xrdroot 2>/dev/null | grep "binned=True n=100000"   # with: 4.0, 3.4 ms
    git -C ~/.cache/xrdroot-runs/wt-mf stash -q
    python pdffit_cpu.py xrdroot 2>/dev/null | grep "binned=True n=100000"   # without: 8.0, 8.1 ms
    git -C ~/.cache/xrdroot-runs/wt-mf stash pop -q
done
```

```mermaid
flowchart TD
    A["NLL guard: errstate(divide, invalid) - never over"] --> B["overflowing probes form RuntimeWarnings"]
    B --> C["each one formatted and written to a discarded stderr"]
    C --> D["half a binned fit's CPU under load"]
    E["quiet_arithmetic around MIGRAD/HESSE/MINOS in RooMinimizer"] --> F["all=ignore holds for the whole run"]
    F --> G["warnings never form: 8.0 to 3.4-4.0 ms"]
end
```

## What to carry to the next fit session

The same rule as the histogram fit's hoist (`a653abc5`), now proven twice: **one `errstate` around the whole run, guards as null contexts beneath it** — and check *which* categories a guard ignores before assuming it is complete; `over` was the missing one here. The remaining gap on the binned path (3.4 ms vs ROOT's 0.2) is the batched NLL's per-call numpy work — the compiled-FCN session's target, with the per-call guard pairs already gone. The fit family is at its known 12 (one fewer than 13: another agent's commit repaired one), zero mine-only by FAILED-name diff against the previous list.
