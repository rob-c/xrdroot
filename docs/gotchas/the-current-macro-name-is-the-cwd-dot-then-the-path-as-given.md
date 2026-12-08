---
title: "The current macro name is the CWD, then \"./\", then the path as given"
kind: "gotcha"
summary: "GetCurrentMacroName is getcwd()+\"/./\"+the path as given (absolute stays as it stands, nullptr at the prompt); push it in run, _executed and run_program, never in run_source, and TROOT.SaveContext is a no-op that writes nothing."
tags: [pycint, interpreter, tutorials, cling, demos, geodemo]
created: "2026-12-08T19:53:49.560Z"
updated: "2026-12-08T19:53:49.560Z"
---
`gInterpreter->GetCurrentMacroName()` must answer with the path cling records for the macro being run, and ROOT records `getcwd()/./who.C` for `root -b -q who.C`: the working directory, then `./`, then the path exactly as it was given. An absolute path is recorded as it stands, never resolved. At the prompt and under `-e` there is no macro and ROOT answers `nullptr`.

`tutorials/demos.C` is the macro that needs this: `gSystem->GetDirName(gInterpreter->GetCurrentMacroName())` followed by `gROOT->SetMacroPath(...)` puts the tutorials directory on the macro path, and `DirName` of a `.../.` path is `.../.`, which ROOT's own `roottest/root/aclic/misc/runrelpath.C` then strips (`path.EndsWith("/.")`).

## How it is built here

`pycint.execute` keeps `MACROS`, cling's `fMacroNameStack`, and pushes with the `running()` context manager. pyroot reads it through the `interpreter.current_macro` provider, so `TInterpreter.GetCurrentMacroName` works with the translator absent (answering `None`, which is the nullptr of a prompt).

```mermaid
flowchart TD
    A["xrdroot run who.C"] -->|run_program pushes| S["MACROS = ['/cwd/./who.C']"]
    B["gROOT->ProcessLine('.x inner.C')"] -->|_executed pushes| T["MACROS = [outer, inner]"]
    T -->|inner returns, popped| S
    C["gROOT.SaveContext()"] --> D["no-op: root -b -q writes no file and prints nothing"]
```

## Push points, and why not run_source

`run()` (`.x` from Python), `_executed()` (`.x` through `ProcessLine`) and `run_program()` (the file a program is started from). Not `run_source`: `TInterpreter.Declare` and `LoadText` go through it with a name like `<Declare>`, and ROOT answers `nullptr` during those. `.L` is not pushed either - `printf '%s' gInterpreter->GetCurrentMacroName()` after a `.L who.C` at the ROOT prompt prints `(null)`.

`run_program` pushes only the first file: pycxx loads every file up front and then starts the program from the first, so the macro whose function runs is the first one. Nothing in ROOT's tutorials or tests passes more than one file to it together with a call to this method.
