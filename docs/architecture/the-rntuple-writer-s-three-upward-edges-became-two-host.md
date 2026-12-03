---
title: "The RNTuple writer's three upward edges became two host-installed seams and a sink protocol"
kind: "architecture"
summary: "How the RNTuple writer became pyrntuple's writing half: streamer data and a compressor slot installed by the host, the sink a protocol, Jagged internal"
tags: [pyrntuple, rntuple, seams, engines, writer, compression]
created: "2026-12-02T12:30:11.995Z"
updated: "2026-12-02T12:30:11.995Z"
---
The RNTuple writer is the one engine so far that could not be cut free by
rewiring imports alone: a `WritableRNTuple` writes *into* a host file, asks it
where each payload went, and squeezes its pages with the algorithm and level
the file names. `src/xrdroot/rntuple/writer.py` therefore became a wrapper
over `pyrntuple.writer`, and the three upward edges it had became two seams
plus one protocol, all installed by the host's `xrdroot/rntuple/__init__.py`
at import.

```text
xrdroot/rntuple/__init__.py   (the host, where the registry lives)
    INFOS.setdefault("ROOT::RNTuple", writer.ANCHOR_INFO)   streamer data
    writer.use_compression(compress)                       the page squeezer
                    │ one module object, seen through both names
                    ▼
pyrntuple.writer    (the engine: takes a sink, calls the installed slot)
    packed = _compressor(raw, algorithm, level)   never an xrdroot import
```

## What moved and what the host keeps

- `ANCHOR_INFO` — the `ROOT::RNTuple` streamer description — is format data
  and lives in the engine; the *registration* into `INFOS` (a 5,900-line host
  registry) is the host's one line.
- `compress` — the page squeezer — is a module slot with a full-sentence
  refusal when a bare writer is asked to compress; the host installs
  `xrdroot.compression.compress` through the aliasing, so the slot is the
  same object through either name.
- `Jagged` came from `xrdroot.tree`, which re-exports `pyntuple.jagged`'s
  class — and `pyntuple` is itself now a wrapper over `pyrntuple`, so the
  writer's `from ..tree import Jagged` became a plain internal
  `from .jagged import Jagged`: one project owns the whole format, reader,
  writer and the rows type the wider library's tree I/O shares.
- The file sink stays a protocol: the engine's `WritableRNTuple` holds the
  host `WritableFile` it is given and asks `self._file._put(...)` for
  offsets and `self._file._file._algorithm`/`._level` for the compression
  choice — the "pass a callable in / pass the object in" seam, not an import.

`pyntuple` itself did not move: `src/pyntuple/` is a wrapper package over
`pyrntuple`, keeping every deep import (`from pyntuple.schema import …`)
working through the same module-aliasing, with `pyrntuple/src/pyrntuple/`
holding the reader verbatim plus the writer.
