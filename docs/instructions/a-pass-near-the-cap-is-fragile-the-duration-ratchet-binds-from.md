---
title: "A PASS near the cap is fragile — the duration ratchet binds from here"
kind: "instruction"
summary: "Once every test passes under the cap, the heaviest PASSes (216-281 s of 300) are the fragile ones — every wave brief names them, every lane reruns its heavy tests, and the floor check reads seconds, not just ids."
tags: [perf, ratchet, durations, 300s-cap, fragile-pass, watermark, campaign]
created: "2026-12-20T19:58:50.592Z"
updated: "2026-12-20T19:58:50.592Z"
---
The campaign's timeouts are gone — every one of the 136 tests now finishes —
and that victory inverted the risk: the suite's newest PASSes are also its
heaviest, sitting at 216 s, 127 s and 281 s against the 300 s cap that
must never be raised. A PASS within 20% of the cap is a fragile PASS: any
wave's fix that costs 20% on those paths — a new diagnostic, a fuller model,
one more walk of a descriptor — silently converts a PASS back into a
TIMEOUT, which the status ratchet cannot see coming.

```text
the fragility check, every wave
jq -r '.tests[] | select(.status=="PASS") | "\(.seconds // 0) \(.id)"' RUN/results.json \
  | sort -rn | head -8        # the heaviest PASSes, against the cap
240 s and up                   # a fix costing 25% of runtime costs the suite this PASS
```

## The instruction

From the wave that first passes everything under the cap onward, the
duration ratchet is the binding one: every wave brief names the heaviest
PASSes and their runtimes, every lane reruns the heavy tests its files
touch, and the wake-turn's floor check compares durations, not just ids.
The `comm` check catches a test that flipped status; only the seconds
column catches one sliding toward the cap. The 300 s limit is absolute —
the fix is always to make the code faster, never the cap higher.
