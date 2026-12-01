---
title: "TFoam writes 97 of 247 bytes because the object carries 5 members"
kind: "discovery"
summary: "TFoam's short stream comes from 5 of 42 members being present; filling the scalars moves 82→97 of an expected 247, leaving the fCells/TObject*/counted-array writer paths."
tags: [tfoam, writer, streamer, checkbytecount]
created: "2026-11-29T16:07:54.275Z"
updated: "2026-11-29T16:07:54.275Z"
---
`TFoam`'s short write comes from the object carrying 5 of its 42 members, not from `winfo`. Filling the missing scalars takes ROOT's read from 82 to 97 bytes of an expected 247 and no further, so the remaining ~150 bytes live in three writer paths: the `TFoamCell**` array, the counted arrays, and the `TObject*` members.

```bash
python -c "
import xrdroot.pyroot as R
from xrdroot import winfo
fo = R.TFoam('FoamX')
print(sorted(getattr(fo,'members',{})))        # ['fAlpha','fDim','fMCvect','fName','fRvec']
print([e[1] for e in winfo.INFOS['TFoam'][2] if e[1] not in fo.members])   # 34 names missing
"
~/.local/root-oracle/bin/root -l -b -q -e 'TFile f("/tmp/fx2.root"); auto *fo=(TFoam*)f.Get("FoamX"); printf("%s\n", fo->GetName());'
# Error in <TBufferFile::CheckByteCount>: object of class TFoam read too few bytes: 97 instead of 247
```

```mermaid
flowchart TD
    A["fo.members has 5 of 42 names"] --> B["writer fills absent members with a typed zero"]
    B --> C["82 bytes of 208"]
    C -->|"add the 22 missing scalars"| D["97 bytes of 247"]
    D --> E["still short: fCells 501, counted arrays 48, TObject* 64"]
```

## What is measured, and what is next

| state | bytes ROOT expects vs reads |
|---|---|
| object as implemented | 82 of 208 |
| all scalars filled | 97 of 247 |

The expected total rises with the member list (208 → 247), so the missing bytes are inside the element writers, not in the name list. Order of attack: `fCells` (stype 501, `TStreamerLoop` with `fNCells`) first, since ROOT expects a length even at zero; then the four `TObject*` members `fMCMonit`/`fHistEdg`/`fHistDbg`/`fHistWt` plus `fPseRan` (stype 64), which each need a class-reference written; then the counted doubles `fMCvect`/`fRvec`/`fAlpha` (stype 48, length `fDim`). Re-check with the `root -e` line above after each, and finish with `tools/io_matrix` both ways.
