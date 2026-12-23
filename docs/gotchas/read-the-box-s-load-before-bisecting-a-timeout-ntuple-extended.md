---
title: "Read the box's load before bisecting a TIMEOUT: ntuple_extended at load 143"
kind: "gotcha"
summary: "ntuple_extended's TIMEOUT was box load 143, not code — read uptime before bisecting durations; a timeout under load is provisional."
tags: [timeouts, box-load, bisect, durations, ntuple-extended, measurement]
created: "2026-12-21T17:18:21.004Z"
updated: "2026-12-21T17:18:21.004Z"
---
`ntuple_extended` moved from a 130-second PASS at the wave-eleven close to TIMEOUT at 300 seconds in every rerun of the twelfth wave's aftermath — solo, at three xrdroot commits, and with the pycxx engine rolled back to its wave-eleven state. None of that was a code regression: the box's load average was **143** (26 users, several ffmpeg jobs), against the 7–27 the campaign's previous measurements ran under, and a 130-second test at 5–10× oversubscription lands past any cap. The bisect cost twenty minutes before `uptime` was read — which is the lesson: **read the load before bisecting a duration**, not after. The "rerun timeouts alone" rule means alone among this session's jobs; it cannot mean alone on a shared box, and at load 143 no duration is a measurement of the code. `ntuple_extended`'s status is therefore provisional: it must be rerun on a quiet box before the wave-twelve residue is frozen, and the floor's duration ratchet for it should be taken from that rerun, not from any run made under this load. The three bisect runs also left the kit's pycxx checked out at an older commit, which the parent restored to `bdda0ad` afterwards — an engine checkout moved for a bisect is part of the measured system and must go back before anything else is run.

## The order to work in

```text
1. uptime  ->  load under ~20: measure; load over ~100: no duration is trustworthy
2. a TIMEOUT at high load is provisional: rerun when quiet, never bisect it
3. after any engine bisect: restore the kit checkout (git -C <kit> checkout <tip>)
```
