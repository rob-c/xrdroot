---
title: "kBypassStreamer is set by default and does not make a class that streams itself member-wise"
kind: "gotcha"
summary: "TClonesArray::kBypassStreamer is on in ROOT by default and only bites for a class whose streamer info can be written member by member; TParticle streams itself, so a whole array of them is written one object after another however the bit reads."
tags: [tclonesarray, bypassstreamer, tparticle, streaming, root-parity]
created: "2026-12-04T20:42:00.000Z"
updated: "2026-12-04T20:42:00.000Z"
---

`TClonesArray::kBypassStreamer` is `BIT(12)` and ROOT's own header calls it the default:
`CanBypassStreamer()` is just `TestBit(kBypassStreamer)`, and a fresh `TClonesArray("TParticle")`
already answers `true`. Whether the bit changes a single byte depends on the class, not on the
bit: `TClonesArray::Streamer` writes member-wise only for a class whose
`TClass::CanIgnoreTObjectStreamer()` is true. `TParticle` writes its own `Streamer`, so its
array is always written one object after another with the bit clear - which is what ROOT reads
such an array back by.

```text
BypassStreamer(kTRUE)   sets kBypassStreamer          (ROOT's default anyway)
Streamer of the array   member-wise iff the class can ignore TObject's streamer
TParticle               cannot: bytes are the streamed form, fBits = 0
TLine                   can:     bytes are the member-wise form, fBits = 0x1000
```

## What to do

- Write the bit as the form actually chosen, never as the flag the caller set: a member-wise
  array whose `fBits` say otherwise is a file ROOT misreads.
- Mark the classes that stream themselves (`SELF_STREAMED` in `src/xrdroot/wobjects.py`) and
  write those one object at a time whatever was asked for.
