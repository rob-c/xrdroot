---
title: "A URL has two doors, so a write refusal belongs in TFile.__init__"
kind: "gotcha"
summary: "Refuse writing modes to a URL in TFile.__init__, not only in TWebFile: TFile(url, \"RECREATE\") bypassed TWebFile and opened a writable xrdclient file over HTTP."
tags: [pyroot, tfile, twebfile, http, refusal]
created: "2026-12-04T19:20:36.753Z"
updated: "2026-12-04T19:20:36.753Z"
---
`TFile.Open(url, option)` routes an `http`/`https` URL to `TWebFile`, but the plain `TFile(url, option)` constructor does not — it went `_open` → `_write_file` → the writer → `xrdclient`, so `TFile("http://…", "RECREATE")` opened a writable file and attempted a PUT at close, while `TFile.Open` with the same option was correctly refused. Any refusal that only lives in `TWebFile.__init__` therefore covers one door of two.

```mermaid
flowchart LR
  A["TFile(url, 'RECREATE')"] --> B["TFile.__init__<br/>_write_mode / _refused_write<br/>(the refusal)"]
  C["TFile.Open(url, 'RECREATE')"] --> D["TWebFile.__init__<br/>_write_mode / _refused_write"]
  B --> E["UnsupportedFeatureError,<br/>one sentence"]
  D --> E
  E -.-> F["writer.create / update<br/>never reached"]
```

## What to do

- Refuse a writing mode in `TFile.__init__` as soon as `is_remote(name)` holds, before `self._option` is turned into `MODES`' spelling, so `NEW` is quoted back as the caller wrote it.
- Keep the sentence in one helper (`_write_mode`, `_refused_write` in `src/xrdroot/pyroot/core/files.py`) and have both the constructor and `TWebFile.__init__` raise it, so the two doors cannot drift apart.
- ROOT itself answers with a zombie and `please use TFile::Open to access remote files`; xrdroot raises `UnsupportedFeatureError` instead, which is one sentence a script can act on.

## How this is checked

`tests/test_pyroot_webfile.py::test_the_tfile_constructor_refuses_to_write_a_url_as_root_does` and `::test_a_writing_mode_over_http_is_refused_in_a_full_sentence` parametrise RECREATE/UPDATE/CREATE/NEW through `TFile`, `TFile.Open` and `TWebFile` against a loopback server; `::test_the_tfile_constructor_still_reads_a_url_whole` proves READ over HTTP still works through the constructor.
