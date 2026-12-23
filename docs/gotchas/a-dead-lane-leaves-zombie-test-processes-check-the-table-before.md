---
title: "A dead lane leaves zombie test processes — check the table before rerunning"
kind: "gotcha"
summary: "A lane killed at budget leaves its spawned test processes running forever — check `ps aux | rg 'xrdroot run'` before blaming a slow rerun on the box; wave 7's zombies starved two full measurements for four hours."
tags: [campaign, zombie-processes, liveness, starvation, measurement, budget-kill, load-average]
created: "2026-12-20T15:04:20.373Z"
updated: "2026-12-20T15:04:20.373Z"
---
A lane that hits its time budget is killed — but its *children* are not. Wave
7's perf lane died with three verification processes still grinding
(`xrdroot run BulkApiMultiple.cxx`, `ntuple_extended.cxx`, `gh20033.cxx`),
each at 100% CPU from 06:07 until found at 10:30. They cost three cores for
four and a half hours, and they starved two full-suite reruns to death: the
run that normally takes 8–13 minutes hit a 35-minute job cap, then a 45-minute
one, with near-zero CPU on its own processes — the signature of a box
oversubscribed by something else. The third attempt completed only after the
zombies were killed.

```text
the signature, and the check
rerun starved:  liveness cpu ≈ 0 on N processes, wall-clock racing the cap
the check:      ps aux | rg 'xrdroot run'   (any lane's work dir, e.g. /tmp/b7r/)
                — hours of CPU time on a lane whose agent died long ago
the kill:       kill -9 <pids>              (the lane is gone; nothing owns them)
after:          reruns take their usual time again
```

## The rule

Before blaming a slow rerun on the box or on a wave's regression, look for
the previous wave's leftovers: an agent's budget kills the agent, not the
processes it spawned — a lane verifying a heavy test at cutoff leaves that
test running forever. The check belongs in every wake-turn's measurement
step: `ps aux | rg 'xrdroot run'` before `rootsuite run`, and anything with
hours of CPU whose lane is dead gets killed. The converse also holds: the
box may be loaded by other users for real (this box's Exodus and Finder at
load 27) — the process table tells the two apart, and only the campaign's own
zombies are yours to kill.
