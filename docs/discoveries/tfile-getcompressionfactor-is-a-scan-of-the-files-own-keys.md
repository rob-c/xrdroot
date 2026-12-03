---
title: "TFile::GetCompressionFactor is a scan of the file's own keys"
kind: "discovery"
summary: "TFile::GetCompressionFactor scans the file's key headers (uncomp/comp from fBEGIN), so ROOT-written files answer exactly what ROOT's oracle answers; the value moves as the session writes."
tags: [tfile, compression, tree202, benchmarks, oracle]
created: "2026-12-01T16:40:52.576Z"
updated: "2026-12-01T16:40:52.576Z"
---
`TFile::GetCompressionFactor` is not a session counter: ROOT scans the file's own bytes from `fBEGIN`, key header by key header (`idcur += nbytes`), charging every key its `nbytes` to `comp` and its `keylen + objlen` to `uncomp`, and answers `uncomp / comp` — with the file's front matter (`fBEGIN` bytes) in both sides, and `objlen == 0` charged as `nbytes − keylen`. The implementation (`record_sizes` in `file.py`, which `pyroot/core/files.py` asks) does the same walk, in single precision as ROOT's `Float_t` sums are, so a file ROOT wrote gets ROOT's own answer to five decimals (oracle 1.30224 / 1.30293 on two probe files; our method: identical). A file being written keeps the same sums record by record as it puts them out, so it counts what is still gathered in memory too, as ROOT's open file counts every key it has written.

```text
 front matter (fBEGIN bytes)      key 1            key 2         ...
┌─────────────────────────┬───────────────┬───────────────┬─────
│  counts in BOTH comp     │ nbytes   ───► comp            │
│  and uncomp              │ keylen+objlen ► uncomp         │
└─────────────────────────┴───────────────┴───────────────┴─────
 answer = uncomp / comp      (a zero record stops, a negative one skips)
```

## What the walk guards, and what it cannot hit

A missing or no-longer-ROOT file answers 1.0; a zero-length record stops the walk and a negative one is skipped — ROOT's own guards for corrupted files and gap records. The tail can never be short: `at < size − 100` guarantees a hundred bytes remain, so the short-read guard ROOT needs (its `fEND` can be stale mid-session) is unreachable here and was dropped rather than covered.

## What moves the value, and what it cannot promise

The value changes as the session writes more — baskets flush during Fill, and the oracle itself reported 1.0872 pre-Close and 1.30224 post-Close for the same file, because Close adds the key lists. On a file made here it will differ from ROOT's for the same data because the compressed sizes differ, so a tutorial printing byte counts (tree202_benchmarks) lands at an honest DIFF, not a PASS.

The pins in `tests/test_pyroot_files.py::test_the_compression_factor_is_roots_scan_of_the_keys_on_file` are ROOT 6.40.04's answers for two committed donors (`compressed-settings-6.40.root` → 5.96281, `chain.1.root` → 3.16342) — regenerate them if a donor ever changes.
