---
title: "A program's using-namespace directives leak into the next"
kind: "gotcha"
summary: "A macro's using namespace leaked into every later lookup — ROOT::RVec through Experimental, std::string in frames — until run_program restored the host's looked-in namespaces."
tags: [pycint, using-namespace, host, rvec, std-string, order-dependent-tests, xdist]
created: "2026-12-24T02:48:55.981Z"
updated: "2026-12-24T02:48:55.981Z"
---
A macro's `using namespace ROOT::Experimental;` used to tell the interpreter's host to look in Experimental *for ever after*: the next macro's `ROOT::RVec` resolved through it and hit Experimental's refusal, a frame's `Define` of `std::string("a")` or `ROOT::RVec<float>(2, 41.)` broke, and StandardHypoTestInvDemo.C — whose own two usings, RooFit and RooStats, reorder its lookups — found the wrong `SetParameter`. In C++ a using-directive is over with its translation unit, and so it is here now: `run_source` and `run_program` snapshot the host's looked-in namespaces and restore them once the program has run.

```mermaid
flowchart LR
    A["macro: using namespace<br/>ROOT::Experimental;"] --> B["host.use('Experimental')<br/>looks there first"]
    B --> C["the macro runs ✓<br/>its own names resolve"]
    C -->|before the fix| D["the NEXT macro / frame:<br/>ROOT::RVec → Experimental →<br/>'is not supported'"]
    C -->|after the fix| E["restore the looked-in<br/>namespaces → as they were"]
```

## How it showed up

- The suite's own tests caught it first, by accident: `test_a_macro_using_root_7s_namespace_still_finds_what_another_it_uses_has` leaves the usings installed, and any test file that later defines an `RVec` column in the same worker failed with `ROOT has ROOT::RVec; xrdroot.pyroot does not yet`. Adding one new test file (the mirror's) was enough to shuffle xdist's distribution and put the two in one worker.
- The bisect trail: deselecting the macro test alone made the failures go; reproducing needed `cint.run` of a macro with the two usings followed by a frame Define of `ROOT::RVec<float>(2, 41.)`.

## What to check when a name "does not yet" exist

`RootProxy.looked_in()` answers the namespaces in force; anything but the defaults there means a program left them. The interactive prompt keeps its usings - cling's session does too - and only whole programs and macros have them restored.
