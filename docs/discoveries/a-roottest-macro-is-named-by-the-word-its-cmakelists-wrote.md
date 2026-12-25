---
title: "A roottest macro is named by the word its CMakeLists wrote"
kind: "discovery"
summary: "ctest hands root.exe the macro word CMake wrote, so ROOT prints `Processing runConst.C...`; a runner that resolves it to a path differs from every reference on that line."
tags: [rootsuite, roottest, ctest, harness]
created: "2026-12-25T13:46:24.395Z"
updated: "2026-12-25T13:46:24.395Z"
---
ctest runs a roottest macro test in the test's own directory and hands `root.exe` the macro word exactly as `CMakeLists.txt` wrote it, so ROOT's first line of output is `Processing runConst.C...` and not a path. The suite runner used to resolve the macro to its absolute path, which made every macro test's stdout differ from its committed reference on that one line; `tools/rootsuite/roottestmacros._called` now passes the word on as written.

## How to tell the two apart

A DIFF whose only difference is `Processing /private/var/…/runConst.C...` versus `Processing runConst.C...` is the runner, not the test: `rootsrc-6.40/roottest/cling/const/good.output` and `good1.output` both open with the bare word. The reference files were made by the ROOT CI, which is ctest, so they always record what the `CMakeLists.txt` spelled.

The `<build>/…` arm is a different case and keeps its expansion: that word names a file the build tree copied in, which the source tree has no counterpart for.
