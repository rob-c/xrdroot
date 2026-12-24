---
title: "A mirror of the remote files makes a tutorial's verdict the code's"
kind: "discovery"
summary: "XRDROOT_REMOTE_MIRROR copies each remote dataset file whole on first open and reads the disk ever after, so network tutorials stop timing out on the link's mood."
tags: [tutorials, network, df102, df105, df106, mirror, transport, timeouts]
created: "2026-12-24T01:38:19.907Z"
updated: "2026-12-24T01:38:19.907Z"
---
A tutorial that opens its dataset files over a network spends its whole 300-second allowance on round trips, not on work: opening one file of the ATLAS reduced dataset cost 17 seconds of handshakes and eight small reads, and df105 opens thirty-five of them, so its verdict said what the link did, not what the code did. The fix is a mirror: `XRDROOT_REMOTE_MIRROR` names a directory, a remote file is copied there whole on its first opening (under its host and path, atomically, capped at four gibibytes a file), and every opening after that reads the disk. The tutorials harness sets it beside its own oracle-output cache, which is the same snapshot semantics; nothing runs differently without the variable, a copy that cannot be made still reads remotely, and `stream()`/`vector()` degrade to local-file behaviour on a mirrored handle because a plain file has no `readv`.

```mermaid
flowchart LR
    A["open_root(root://host//eos/f.root)"] --> B{"mirror on?<br/>(XRDROOT_REMOTE_MIRROR)"}
    B -- no --> C["xrdclient open_url<br/>≈2-17 s handshake<br/>+ a read per record"]
    B -- "yes, copy present" --> D["open the local copy<br/>≈0 s"]
    B -- "yes, absent" --> E["open remote, stream to a .tmp,<br/>rename it whole, read the copy"]
    C --> F["the tree's windows, streams and<br/>baskets read as they did"]
    E --> D
```

## What it changed

- df102 (the 2.2 GB nanoaod dimuon file) 300 s-marginal → **30 s PASS**; df105's twins and the NanoAOD analyses read their datasets locally and their verdicts stopped depending on the time of day. Warming the mirror once with a script that opens every dataset URL took ten minutes for 3 GB, after which full runs never touch the network.
- The mirror is a *snapshot*: delete `~/.cache/xrdroot-tutorials/mirror` to take a fresh one. It is keyed by host and path alone, so a file that changes on the server keeps serving the old bytes until the directory is cleared — the same trust the oracle output cache asks for, and only in a run that asked for a mirror.

## What to watch

- The mirror writes `<mirror>/<host>/<path>` and one `<name>.<pid>.tmp` at a time; a reader that comes mid-copy finds either no file or all of one, and a failed copy unlinks its `.tmp` and hands back the remote handle.
- `MIRROR_LIMIT` is 1&nbsp;GiB×4: bigger files read remotely as before rather than downloading something a tutorial reads sparsely.
