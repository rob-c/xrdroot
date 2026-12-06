---
title: "An oracle rootcling probe links with the system clang, not the env's"
kind: "instruction"
summary: "Oracle dictionary probes: rootcling + env clang++ -c, but link with /usr/bin/clang++ -dynamiclib -undefined dynamic_lookup"
tags: [oracle, rootcling, probe, link, macos]
created: "2026-12-06T04:07:13.754Z"
updated: "2026-12-06T04:07:13.754Z"
---
Building a `rootcling` dictionary probe against the ROOT 6.40 oracle at
`~/.local/root-oracle` works, but the **link step must use the system driver** —
the env's own `clang++` adds `-lto_library` with a conda path the macOS `ld`
rejects (`ld: -lto_library library filename must be 'libLTO.dylib'`). Compile
with the env's `clang++ $(root-config --cflags)`, link with
`/usr/bin/clang++ -dynamiclib -undefined dynamic_lookup dict.o -o libNAME.so`,
and `gSystem->Load("libNAME")` finds it in the session's working directory.

Two smaller traps in the same flow: `gInterpreter->Declare("#include ...")`
inside a macro body runs too late for the macro's own statements (pass the
include as `-e '#include "..."'` before the file argument instead), and
`namespace CMS { class X; }` registers in `DECLARED` under the bare `X`, so a
probe looking for `DECLARED["CMS::X"]` gets a `KeyError` where
`DECLARED["X"]` answers.

## Why it matters

The `io/datamodelevolution` family cannot be measured without a real compiled
dictionary: the test macros `gSystem->Load` it, and the interpreted-ACLiC
route is unavailable. The pattern that worked (round 212's `probe/oracle/`):
copy `DataModelV1.h` + `LinkDef` into a probe directory, `rootcling -f
DataModelV1_dict.cxx -s libDataModelV1_dictcint.so -I. DataModelV1.h
DataModelV1LinkDef.h`, compile, link with the system driver, then run
`root -l -b -q -e '.include .' -e '#include "DataModelV1.h"' probe.C` with
`PATH=$HOME/.local/root-oracle/bin:$PATH`.

```mermaid
flowchart LR
    A[rootcling -f dict.cxx] --> B[env clang++ -c]
    B --> C["/usr/bin/clang++ -dynamiclib<br/>-undefined dynamic_lookup"]
    C --> D[root -b -q -e include probe.C]
    D --> E[gSystem->Load finds it in .]
```
