---
title: "A whole-suite run on a loaded machine reports timeouts that are not real"
kind: "gotcha"
summary: "With load average above ~100 a whole-suite run crawls and reports timeouts that --only probes disprove (rf801 at 300s vs 14s). Quote uptime beside any whole run; re-run a timeout alone before believing it."
tags: [harness, timeouts, load, baseline, measurement]
created: "2026-12-02T22:07:00.269Z"
updated: "2026-12-02T22:07:00.269Z"
---
A whole-suite run of the tutorial harness cannot be trusted as a measure while
the machine's load average is in the high tens or hundreds. On this box (86 user
sessions, load average 137-199 at the time of writing) a run of 861 tutorials
crawls to ~190 tests in 26 minutes and reports **timeouts that are not real**:
`roofit/roofit/rf801_mcstudy.py` and `rf802_mcstudy_addons.py` hit the 300 s cap
here, while the same tutorials finish in 14-60 s in a `--only` probe on the same
commit. The harness has no way to tell a slow box from a slow tutorial, so its
TIMEOUT/FAIL lines mix the two.

## What to do instead

```text
while load is high:            python -m tools.tutorials run ... --only <the tutorials you changed>
                               (minutes, and each verdict is a real one)
when the box is quiet:         the whole run, then `ratchet`
```

Two rules follow. Record the `uptime` load average beside any whole-suite result
that is quoted, so the next reader can weigh its timeouts; and never treat a
TIMEOUT from a loaded run as a regression - re-run that tutorial alone before
believing it. This is the same discipline the campaign already applies to
ROOT's own nondeterminism, applied to the machine.

The practical consequence for the campaign: measured `--only` probes are the
working loop, and the whole-suite run is for the baseline, taken once on a quiet
machine. An iteration that ends with three probes and one honest ledger entry is
worth more than one that ends with a whole run whose timeouts mean nothing.
