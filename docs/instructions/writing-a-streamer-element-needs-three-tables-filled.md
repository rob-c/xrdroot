---
title: "Writing a streamer element needs three tables filled, not one"
kind: "instruction"
summary: "A pointer-bearing class needs three tables: gen_infos KINDS (501/64/48/300/4), winfo SUBVERSIONS for TStreamerArtificial, and element extras with the counter name read from the title."
tags: [streamer, writer, gen-infos, tfoam, subversions]
created: "2026-11-28T16:26:26.891Z"
updated: "2026-11-28T16:26:26.891Z"
---
The write side of a streamer element is three tables, and `TFoam` needed entries in all three before it could be written: the kind name in the generator, the sub-version in `winfo.SUBVERSIONS`, and the element's **extras**. Miss one and the failure moves one line at a time — `KeyError: 501` in the generator, then `KeyError: 'TStreamerArtificial'` in `SUBVERSIONS`, then `IndexError: tuple index out of range` in `_element_record` from empty extras.

```bash
python -m tools.harvest_infos --root-prefix ~/.local/root-oracle foam_donor.root > /tmp/foam.json
python /Users/rcurrie/.cache/xrdroot-runs/gen_infos.py /tmp/foam.json TFoam >> src/xrdroot/winfo.py
PYTHONPATH=$PWD/src python -m tools.io_matrix --oracle-prefix ~/.local/root-oracle --classes TFoam --out DIR
```

```mermaid
flowchart LR
    A["gen_infos KINDS[stype]"] -->|KeyError 501| B["add 501, 64, 48, 300, 4"]
    B --> C["winfo.SUBVERSIONS[kind]"]
    C -->|KeyError TStreamerArtificial| D["add 'TStreamerArtificial': 1"]
    D --> E["_element_record reads extras"]
    E -->|IndexError tuple index| F["extras: artificial (1,), BasicPointer (2, counter, type)"]
    F --> G["io_matrix PASS PASS"]
```

## The three entries, and where each comes from

| table | entry | derived from |
|---|---|---|
| `tools/gen_infos.py` `KINDS` | `501/64 → TStreamerObjectPointer`, `48 → TStreamerBasicPointer`, `300 → TStreamerArtificial`, `4 → TStreamerBasicType` | the donor's `stype` values |
| `src/xrdroot/winfo.py` `SUBVERSIONS` | `"TStreamerArtificial": 1` | the class version ROOT's own header has |
| `element()` extras | artificial `(1,)`; basic pointer `(2, counter_name, counter_type)` | **the counter name is in the element title**: `re.search(r"\[(\w+)\]", title)` on `"[fDim] Internal parameters…"` |

`SUBVERSIONS["TStreamerBasicPointer"]` was already there; the *extras* were not, which is why the failure came after the artificial error was fixed rather than with it.

## What the proof cost, and what stopped it landing

With all three tables filled, `tools/io_matrix --classes TFoam` reported **`TFoam PASS PASS True`** and a direct write produced a 5390-byte file. It was reverted because two unrelated tests regressed under the same patch (`TMatrixD` read `an array of 32 bytes does not fit in the record`; a `TVectorD` read returned `-3.1e231` for `1.0`): the `_text_payload` and `_pointer_count` edits were not scoped to the pointer-array path. Scope them, and the feature lands with `pytest tests/test_writer_tarray.py` at 66 passed.
