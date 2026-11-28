---
title: "A file ROOT reads may still be one xrdroot cannot"
kind: "gotcha"
summary: "TFoam was written by xrdroot and read by ROOT while xrdroot itself refused it: stype 501 must be TStreamerLoop with its counter named, and io_matrix alone does not prove the xrdroot-to-xrdroot round trip."
tags: [persistence, tstreamerloop, tfoam, io-matrix, reader]
created: "2026-11-28T22:23:54.461Z"
updated: "2026-11-28T22:23:54.461Z"
---
A class can be written by xrdroot, read perfectly by ROOT, and still be **unreadable by xrdroot itself** — that was `TFoam` until the element kind for stype 501 was corrected. `fCells` is `TFoamCell**` with `fNCells` counting it, and the description must call that a **`TStreamerLoop`**, carrying the counter's name and class; calling it `TStreamerObjectPointer` drops the counter, and the reader then refuses with *"fCells, which is counted by a member written after it"*.

```bash
python -c "import xrdroot, xrdroot.pyroot as R
with xrdroot.create('/tmp/t.root') as h:
    f = R.TFoam('FoamX'); f.SetkDim(2); f.SetnCells(50); h['FoamX'] = f
with xrdroot.open_root('/tmp/t.root') as h: print(sorted(h['FoamX'])[:4])"
# before: UnsupportedFeatureError ... counted by a member written after it
# after:  ['TObject', 'fAlpha', 'fCells', 'fCellsAct']
```

```mermaid
flowchart LR
    A["element stype 501 (TStreamerLoop)"] --> B{"kind string in INFOS"}
    B -->|"TStreamerObjectPointer"| C["no count name emitted"]
    C --> D["reader: counted by a member written after it"]
    B -->|"TStreamerLoop"| E["extras (2, 'fNCells', 'int') written"]
    E --> F["write and read back both work"]
```

## Why ROOT's own reader hid the bug

ROOT reconstructs a `TStreamerInfo` from its **dictionaries** when a file's description is incomplete, so a missing counter never bothered it. xrdroot reads the description out of the file and has nothing to fall back on — which makes "ROOT can read it" a weak test on its own.

## The rule

For stype 501 the generator must emit the loop's three extras, with the counter's name taken from the element title (`"[fNCells] Array of ALL cells"`), and the kind string must be `TStreamerLoop` so `writer._element_record` writes them. `tools/io_matrix` proves the ROOT side; the round trip **within xrdroot** needs its own test — `test_a_foam_reads_back_into_xrdroot_as_well_as_into_root`.
