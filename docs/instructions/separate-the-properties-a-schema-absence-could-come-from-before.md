---
title: "Separate the properties a schema absence could come from before writing its rule"
kind: "instruction"
summary: "A schema absence can come from transience, pointerness, or unstreamability - measure which before writing the reach rule"
tags: [measurement, transient, streamer-info, scope-creep]
created: "2026-12-06T04:07:46.471Z"
updated: "2026-12-06T04:07:46.471Z"
---
Round 212's four `LHCb::Node` warnings looked like a reach rule for pointer
containers — "`TStreamerInfo::Build` never lays out a `vector<Node*>`'s element
class" — and a first fix gated the reach walk on pointer arguments. The gate
was wrong: it broke the describe of any class holding a *persistent* pointer
container, and the cms-00 rows passed exactly as well without it. The schema
absence the oracle measured came from the members being marked `///<!` —
transient — not from the pointer.

## What the absence could come from

```text
a schema absence could come from:
  transience      - the member is //!          -> the reach skips it (the real law)
  pointerness     - the member is T*           -> unmeasured; no rule written
  unstreamability - the class has no streamer -> the element stays, kAny
  never written   - no object of the class     -> nothing to infer
```

The `ltrack.` probe file carried no `LHCb::Node` because `m_nothing` and
`m_nodes` are both transient; a *persistent* `vector<Node*>` was never
measured, so no rule about it was written. The reverted guard cost twenty
minutes; committing it would have cost a regression row in the io kind.

## What to do

Before inferring a rule from a schema absence, read the member's declaration
and ask which of its properties the absence could come from, then write a
probe that varies one property while holding the rest.
