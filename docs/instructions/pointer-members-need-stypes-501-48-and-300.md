---
title: "Pointer members need stypes 501, 48 and 300 — and the length is in the title"
kind: "instruction"
summary: "A class with pointer members needs 501 (pointer array), 48 (basic array) and 300 (artificial, skipped); lengths come from the member named in the element title, and the writer's write-side element table is the remaining gap."
tags: [streamer, stype-501, pointer-array, writer, tfoam]
created: "2026-11-28T16:19:23.132Z"
updated: "2026-11-28T16:19:23.132Z"
---
Writing a class with pointer members needs three streamer types the writer only half knows, and they fail in a fixed order, so the next session can walk the list instead of rediscovering it: 501 (array of pointers), 48 (basic array counted by another member), 299/300 (artificial elements that are in the info but not in the bytes). `TFoam` has all three — `fCells`, `fAlpha`/`fMCvect`/`fPrimAcu`/`fRvec`, and `fCellsAct`.

```bash
python -m tools.harvest_infos --root-prefix ~/.local/root-oracle ~/.cache/xrdroot-runs/foam_donor.root > /tmp/foam.json
python -c "import json,collections;d=json.load(open('/tmp/foam.json'))['classes']['TFoam'];print(collections.Counter(e['stype'] for e in d['elements']))"
# Counter({8: 11, 3: 8, 64: 5, 6: 4, 48: 4, 65: 3, 4: 2, 66: 1, 501: 1, 300: 1})
python -m tools.io_matrix --oracle-prefix ~/.local/root-oracle --classes TFoam --out ~/.cache/xrdroot-runs/io-foam
```

```mermaid
flowchart LR
    A["gen_infos.py: KINDS needs 501, 64, 48, 300, 4"] --> B["winfo INFOS entry generated"]
    B --> C["writer _kind_of: 501 number/object array, 48 basic array, 300 skip"]
    C --> D["_text_payload cast must skip pointer-array stypes"]
    D --> E{"writer emits TStreamerInfo"}
    E -->|"needs a class id for TStreamerArtificial"| F["src/xrdroot/streamers.py ELEMENTS is read-side only"]
```

## What each type needs, and the count comes from the title

| stype | meaning | where the length lives |
|---|---|---|
| 501 | array of pointers (`TFoamCell** fCells`) | the member named in the element title: `"[fNCells] Array of ALL cells"` |
| 48 | basic array (`double *fAlpha`) | same: `"[fDim] Internal parameters…"` |
| 300 | artificial (`vector<Long_t> fCellsAct`) | nowhere - the element is in the info, not in the bytes, so it is skipped |

Reading the length out of the title is what makes 48 and 501 general rather than `TFoam`-specific: `re.search(r"\[(\w+)\]", title)` then that member's value in the row.

## Where it stopped, and the next line

With 501, 48, 300 and the cast fix in place, `tools/io_matrix --classes TFoam` moved from `FAIL FAIL` to **`FAIL PASS`** — a ROOT-written `TFoam` reads correctly. Writing then fails with `KeyError: 'TStreamerArtificial'` while emitting the class description: the element-class names the writer can emit are not tabled; `src/xrdroot/streamers.py:122 ELEMENTS` is the **read-side** list. Add the write-side mapping and `TFoam` should complete - and `TLegend`/`TPad`, which have pointer members of the same kinds, with it.
