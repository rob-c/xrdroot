---
title: "The dialect runs with the program, not only with the translation"
kind: "discovery"
summary: "pycxx's overload dispatch consults the dialect ContextVar at RUN time; a translated ROOT program must run inside ROOT's dialect (Dialect.session), or a TString handed to a const char* overload is refused."
tags: [pycxx, dialect, overloads, tstring, roostats, cint]
created: "2026-12-24T06:41:04.461Z"
updated: "2026-12-24T06:41:04.461Z"
---
A dialect's `string_classes` promise — ROOT's `TString` converts to `const char *` as C++ converts it — is consulted by pycxx's overload dispatcher AT RUN TIME (`_fits` in `pycxx/std/objects.py` asks `active().string_classes`), but the dialect is a ContextVar that pycxx's `using()` resets when translation ends. So `SetParameter("ResultFileName", optHTInv.resultFileName)` in `StandardHypoTestInvDemo.C` — a `TString` against four overloads — was refused with `TypeError: No overload of SetParameter accepts these arguments` even after the v2.11.4 `_fits` fix, because by the time the translated program called the overload set the active dialect was the default CXX one.

## What happens

`pycxx.dialect._ACTIVE` is a `ContextVar` defaulting to the plain-C++ dialect. `Dialect.session` is a hook — a factory for a context manager that pycxx's executor wraps the translation, the exec and the entry call in — and xrdroot's ROOT dialect never set it, so every runtime consult of `active()` outside a translation window saw no string classes.

## What to do

xrdroot's ROOT dialect (`src/xrdroot/pycint/dialect.py`) now sets `session=_session`, returning `pycxx.dialect.using(ROOT)`, so the dialect that translated a program stays active while the program runs. Every xrdroot exec site of translated Python runs inside it: pycxx's executors and `library/loading.py` already used `chosen.session()`; `pycint/interactive/unit.py` (the prompt's header and statement execs) and `pycint/execute.py`'s argument prelude wrap in `using(session_dialect())` themselves. A call into a translated function from OUTSIDE these paths — a pyroot callback — still runs in the default dialect; route such calls back through ProcessLine or a session entry point.

```mermaid
flowchart LR
    T["translate: using(ROOT) active"] --> E["exec + entry call: Dialect.session keeps ROOT active"]
    E --> D["Overloaded dispatch: _fits asks active().string_classes"]
    D -->|"TString fits const char*"| P["the overload ROOT picks is picked"]
    E -.->|"outside a session"| X["active() is CXX: string classes gone, call refused"]
```

## Tests

`tests/test_cint_calls.py::test_a_tstring_argument_is_dispatched_by_the_dialect_a_program_runs_in` — the real pyroot `TString` (NOT cintfake's, which subclasses `str` and so fits `const char *` before the string-class consult runs) against a user overload set. The tutorial `roofit/roostats/StandardHypoTestInvDemo.C` went from FAIL to PASS on this fix alone.
