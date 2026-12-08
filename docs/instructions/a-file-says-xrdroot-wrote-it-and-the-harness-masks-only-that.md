---
title: "A file xrdroot writes names xrdroot, and the tutorial harness masks that name only"
kind: "instruction"
summary: "Use xrdroot.winfo.WRITER for every writer identity (the RNTuple header, installed through pyrntuple's use_writer seam); the tutorial harness masks that name and the header size its length moves, nothing else."
tags: [rntuple, writer, pyrntuple, tutorials, harness, comparison]
created: "2026-12-08T13:11:19.373Z"
updated: "2026-12-08T13:11:19.373Z"
---
A file xrdroot writes says xrdroot wrote it — one constant, `xrdroot.winfo.WRITER`, holding `"xrdroot <release>"` — and the only place in the format that names a program is the RNTuple header, so that is where the constant is installed; the tutorial harness masks that name and the one size its length moves, and nothing else.

## Where the name is written

`src/xrdroot/winfo.py` holds `WRITER = f"xrdroot {_release()}"`; `_release()` reads `importlib.metadata.version("xrdroot")` and answers `"unknown"` from a source tree that was never installed. The TFile header's `fVersion` (`WRITER_VERSION = 60806`) is **not** a name: ROOT picks a file's layout by that number, so it stays the vintage `winfo`'s descriptions were harvested from.

The RNTuple writer is the `pyrntuple` engine, which knows nothing of ROOT. Its `WRITER` defaults to `"pyrntuple"`, and the ROOT-facing wrapper installs this library's name once, beside the compressor and the anchor's streamer description it already wires:

```python
# src/xrdroot/rntuple/__init__.py
INFOS.setdefault("ROOT::RNTuple", writer.ANCHOR_INFO)
writer.use_compression(compress)
writer.use_writer(WRITER)
```

`WritableRNTuple._finish` writes `self._schema.writer`, so a name installed after a writer was made still reaches the header it writes at close.

## What the harness compensates, and only that

`tools/tutorials/compare.py` takes a `Writers(ours=WRITER, theirs="ROOT v" + oracle.version)`, built by `Harness._writers()`. `normalise` replaces either name with `<writer>`, so a line printing it compares equal. Two sizes can move and no others:

- **The header's size**, by up to `2 * abs(shift)` bytes, where `shift` is how much longer ROOT's name is. The header is the block holding the name, and being compressed its stored size moves by a little more than the name's length: `ntpl005_introspection.C` printed `Header size: 159 B` under ROOT and `149 B` when xrdroot called itself `"xrdroot"`.
- **Nothing else.** A footer holds no name; field, entry and column counts are not sizes of that block.

With `"xrdroot 0.1.0"` (13 bytes) against ROOT's `"ROOT v6.40.04"` (13) the shift is zero and no number is allowed to move, which is why the header now measures 159 B on both sides and the tutorial passes with no compensation at all.

```mermaid
flowchart LR
    A["winfo.WRITER = 'xrdroot 0.1.0'"] --> B["rntuple/__init__: use_writer"]
    B --> C["pyrntuple.writer.WRITER"]
    C --> D["RNTuple header payload"]
    D --> E["stdout: writer name, header size"]
    E --> F["Writers.mask: name becomes <writer>"]
    F --> G["_a_writer_apart: header size within 2*shift"]
```

## Checking it

```bash
export PYTHONPATH=$PWD/src:$PWD/pyrandom/src:$PWD/pyquaf/src:$PWD/pyformula/src:$PWD/pycppstd/src:$PWD/pycxx/src:$PWD/pymaths/src:$PWD/pyspectrum/src:$PWD/pygeom/src:$PWD/pyrntuple/src
python -m pytest -q tests/test_writer_identity.py tests/test_tutorial_harness.py -k "writer or header"
python -m tools.tutorials run --tutorials /Users/rcurrie/src/.xrdroot-scratch/rootsrc/tutorials --jobs 1 \
    --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out /tmp/ntpl005 --only io/ntuple/ntpl005_introspection.C
```

`tests/test_rntuple_write.py::test_the_header_names_the_program_that_wrote_the_file_and_not_root` writes a file uncompressed and asserts `WRITER` is in its bytes with no `ROOT v6` beside it; `test_a_line_that_differs_in_anything_but_the_writer_is_still_a_difference` is the guard that the harness masks the name and no other field.
