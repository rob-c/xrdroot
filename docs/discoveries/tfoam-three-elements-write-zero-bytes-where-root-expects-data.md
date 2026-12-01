---
title: "TFoam: three elements write zero bytes where ROOT expects data"
kind: "discovery"
summary: "Per-element byte spans show fCells, fPrimAcu and fRvec writing zero bytes where ROOT expects data, so the TFoam fix belongs in the object's member defaults, not the writer."
tags: [tfoam, writer, streamer, checkbytecount, instrumentation]
created: "2026-11-29T16:58:41.110Z"
updated: "2026-11-29T16:58:41.110Z"
---
The byte deficit in `TFoam::Write` is now a table, not a guess: every one of the 42 elements is walked, and three write **zero** bytes where ROOT expects data — `fCells` (stype 501), `fPrimAcu` (48, counted by `fNoAct`), `fRvec` (48, counted by `fRNmax`) — plus `fMCvect`/`fAlpha` only because `fDim` happens to be set.

```bash
# per-element byte spans, the instrument that produced the table
python - <<'PY'
import xrdroot.writer as W, xrdroot.pyroot as R
orig = W._written_element; spans = []
def wrapped(buf, kind, element, row, used, classname=""):
    before = len(buf.data); orig(buf, kind, element, row, used, classname)
    spans.append((element[1], element[3], len(buf.data) - before))
W._written_element = wrapped
class Rho(R.TFoamIntegrand):
    def Density(self, n, x): return 1.0
f = R.TFile('/tmp/fx4.root', 'RECREATE')
fo = R.TFoam('FoamX'); fo.SetkDim(2); fo.SetRho(Rho()); fo.Initialize(); fo.Write('FoamX')
for name, stype, n in spans: print(f"{n:5d}  {name:12s} stype {stype}")
PY
```

```mermaid
flowchart LR
    A["42 elements walked"] --> B["fCells 0 bytes (stype 501)"]
    A --> C["fPrimAcu 0 bytes (48, fNoAct)"]
    A --> D["fRvec 0 bytes (48, fRNmax)"]
    B --> E["ROOT: read too few bytes"]
    C --> E
    D --> E
```

## The zero-byte elements and their counts

| element | stype | counted by | bytes now | why |
|---|---|---|---|---|
| `fCells` | 501 | `fNCells` | 0 | the row has no `fCells` list, so the pointer loop runs zero times |
| `fPrimAcu` | 48 | `fNoAct` | 0 | `fNoAct` is 0 and the row has no list |
| `fRvec` | 48 | `fRNmax` | 0 | `fRNmax` defaults to 0 here, so the count is zero |
| `fMCvect`, `fAlpha` | 48 | `fDim` | 16 each | correct because `SetkDim(2)` set `fDim` |

So the fix is in `TFoam`, not the writer: give it ROOT's donor defaults — `fRNmax` at least 1, `fNoAct` 0 with an empty `fPrimAcu`, and `fCells` an empty list — so the counts and the buffers agree. The writer already lays every one of these kinds out for other classes.

## Where the numbers stand

`fo.Write` returns 1 and ROOT finds `KEY: TFoam FoamX;1`; the read then fails `CheckByteCount` (82 of 208 as shipped, 97 of 247 with the scalars filled, 216 written once all 42 elements are walked). The gap moved with the member list every time, which is why the per-element table — not the total — is the thing to work from.
