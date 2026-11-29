---
title: "Diff the live prompt against ROOT's own cling"
kind: "instruction"
summary: "Run `xrdroot root` and `~/.local/root-oracle/bin/root -l -b` on the same input file and diff: the live prompt's gaps (a `delete p` without `;`, ProcessLine's answer, a string literal's type, `#if` blocks across lines) show up nowhere else."
tags: [pycint, interactive, cling, prompt, oracle]
created: "2026-11-27T01:34:13.127Z"
updated: "2026-11-27T01:34:13.127Z"
---
Cling compiles each input in a function of its own and keeps one translation unit for the session, so a live prompt differs from a file in ways a file never shows: a statement the user left without `;` runs, `ProcessLine` answers the line's *value*, and what an expression is gets printed with the type cling gave it. Exercising `xrdroot root` against `~/.local/root-oracle/bin/root -l -b`, line for line, is how these were found.

```text
 typed                         ROOT 6.40 prints                  the fix
 delete p                      runs (no error)                    complete the statement's `;`
 gROOT->ProcessLine("1+1")     (int) 2  then  (long) 2            return the value, typed long
 "hi"                          (const char[3]) "hi"               a literal is an array
 enum E{kB=7}; kB              (E) (kB) : (unsigned int) 7        an enumerator names itself
 cout << 1 << endl             (std::basic_ostream<...> &) @0x…   the class its typedef stands for
 #if 0 / … / #endif (3 lines)  nothing inside is compiled         hold the block, run it whole
```

## Where it lives

`pycint/interactive/unit.py` decides what an input *is*: `_statement` (a statement to run, completing a bodiless one), `_conditional` (a `#if` block kept verbatim), `_literal_type` and `_enumerator` (the two lines cling prints instead of the general one), and `Outcome.text`, which the two echo sites prefer. `pycint/interactive/values.py` formats the value - `_stream_of`, `_text_array`, `_reference` - and `pycint/execute.py` answers what `ProcessLine` hands back.

## What is deliberately looser than cling

- `p.method()` on a pointer, and `in->Get("h")->GetEntries()` on a `TObject *`, run here where cling refuses the static type (ROOT's answer to the first is `error: member reference type 'TFile *' is a pointer; did you mean to use '->'?`).
- An error says `ROOT_prompt_N:1:1: error: …`; cling says `input_line_N:2:3: …` plus the source line and a caret, because it counts its own wrapper function's line.
- `.ls` lists the session's variables where ROOT lists its macro table; `std::vector::size()` echoes `(int)` where ROOT says `(unsigned long)`.

`.reset` is refused with ROOT's own words, and `.rawInput 0`/`.rawInput 1` are silent as ROOT's are - a bare `.rawInput` toggles and says which way, as ROOT's does.
