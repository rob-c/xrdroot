---
title: "TFoam persistence passes io_matrix, but TKDE regresses — isolate before landing"
kind: "gotcha"
summary: "The pointer-array writer reaches io_matrix TFoam PASS PASS and 66 writer tests but breaks test_pyroot_tkde (524288 bytes vs 90 left); bisect the three pieces against TKDE before landing."
tags: [writer, tkde, stype-501, tfoam, bisect]
created: "2026-11-28T16:43:33.583Z"
updated: "2026-11-28T16:43:33.583Z"
---
The pointer-array writer works and cannot land yet, and the reason is not the new code: **`TKDE` regresses** under the same patch with `asked for 524288 bytes with 90 left`. That is the current frontier, so the next session does not repeat the last two.

```bash
# the working patch, in three independent pieces
# 1. tools/gen_infos.py: KINDS for 501/64 -> TStreamerObjectPointer, 48 -> TStreamerBasicPointer,
#    300 -> TStreamerArtificial, 4 -> TStreamerBasicType, plus element extras
#    (artificial (1,); basic pointer (2, counter_name, counter_type) with the name read
#     from the title: re.search(r"\[(\w+)\]", "[fDim] ..."))
# 2. src/xrdroot/winfo.py: SUBVERSIONS["TStreamerArtificial"] = 1
# 3. src/xrdroot/writer.py: _pointed_array (501), _number_array (48, scoped), skip (300)

PYTHONPATH=$PWD/src pytest -q tests/test_writer_tarray.py tests/test_pyroot_tkde.py     # 111 passed on a clean tree
PYTHONPATH=$PWD/src python -m tools.io_matrix --oracle-prefix ~/.local/root-oracle --classes TFoam --out DIR
```

```mermaid
flowchart LR
    A["three tables filled"] --> B["io_matrix: TFoam PASS PASS (reached twice)"]
    A --> C["tests/test_writer_tarray.py: 66 passed"]
    A --> D["tests/test_pyroot_tkde.py: FAILS - 524288 bytes vs 90 left"]
    D --> E["bisect the three pieces against TKDE before landing"]
```

## What is known about the TKDE failure

| tried | result |
|---|---|
| counted-array branch scoped to `COUNTED_ARRAY_CLASSES = {"TFoam"}` | TKDE still fails |
| that plus removing the `_text_payload` skip for stypes 48/300 | **worse** - two failures |

So the interaction is in one of: the `_kind_of` skip for 300, `_pointed_array`, or the `SUBVERSIONS` entry. Each is independent and small, which is why a per-piece bisect against `tests/test_pyroot_tkde.py` is the whole next step - and it must run **before** `io_matrix`, because a silent read-back regression is the failure this project tolerates least.

## The order that avoids the thrash

1. bisect one piece at a time against `pytest -q tests/test_writer_tarray.py tests/test_pyroot_tkde.py`;
2. with all three in and both files green, `io_matrix --classes TFoam`;
3. only then the full coverage gate and a commit.

Two sessions have now produced the same `PASS PASS` proof and the same TKDE failure, so the remaining work is isolation, not discovery.
