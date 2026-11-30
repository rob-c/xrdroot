---
title: "ACLiC against the ROOT oracle needs the conda compiler toolchain"
kind: "gotcha"
summary: "ACLiC against the ROOT oracle needs conda's clangxx_osx-arm64 on PATH (host CLT has no C++ headers); micromamba install fixes it."
tags: [oracle, aclic, root, compiler, macos, micromamba]
created: "2026-11-30T19:55:33.888Z"
updated: "2026-11-30T19:55:33.888Z"
---
ACLiC against the ROOT oracle (`~/.local/root-oracle`) fails twice over: the host compiler has no C++ headers, and ROOT's ACLiC hardcodes a conda compiler name that is not installed. The fix is one micromamba install.

```text
root macro.C+  ──calls──▶  arm64-apple-darwin20.0.0-clang++   (baked into root-config)
                                   │
                                   ├─ host /usr/bin/clang++?  ✗ 'cstddef' not found
                                   │   (CommandLineTools has no C++ headers)
                                   └─ conda clangxx_osx-arm64 ✓ PATH=/tmp/xx-clang/bin
```

## What happens

- This machine's CommandLineTools has no C++ headers at all:
  `/Library/Developer/CommandLineTools/usr/include/c++/v1` does not exist, so
  even `echo '#include <cstddef>' | clang++ -x c++ -` fails with
  `fatal error: 'cstddef' file not found`. Symlinking the conda triple name
  at the host clang++ only reproduces that error inside ACLiC.
- ROOT's ACLiC invokes `arm64-apple-darwin20.0.0-clang++` (baked in by
  root-config at conda build time), which is not on PATH.

## What to do

Install the conda toolchain and put it first on PATH for the ROOT run:

```bash
/Users/rcurrie/.local/root-oracle-tools/bin/micromamba create \
    -p /tmp/xx-clang -c conda-forge --override-channels -y clangxx_osx-arm64
PATH=/tmp/xx-clang/bin:$PATH ~/.local/root-oracle/bin/root -b -q 'macro.C+(...)'
```

That makes `root macro.C+` work — a compiled TFoam timing macro built and
ran this way (53 ms build, 0.25 µs/event, the ROOT reference numbers in the
PyFoam README).

## Neighbouring facts from the same exercise

- A heredoc-fed Python script (`python - <<EOF`) cannot use multiprocessing
  spawn on macOS: the child re-runs a `<stdin>` main that does not exist.
  Write a real file with an `if __name__ == "__main__":` guard.
- The oracle's `TFoam.h` offers
  `SetRhoInt(Double_t (*)(Int_t, Double_t*))` for compiled-mode integrands;
  a `TFoamIntegrand` subclass only dispatches through cling when the macro
  is interpreted.
