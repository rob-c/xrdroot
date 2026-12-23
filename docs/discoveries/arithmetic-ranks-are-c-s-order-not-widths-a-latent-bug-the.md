---
title: "Arithmetic ranks are C++'s order, not widths — a latent bug the deduce feature exposed"
kind: "discovery"
summary: "The deduced-returns patch exposed a latent pycxx bug at the merge gate: arithmetic ranks built from width collide (ull ≡ ulong on LP64), answering the wrong type — C++ ranks by promotion order, fixed in ab38cf7 with the int-promotion floor and the can-represent rule restored."
tags: [pycxx, arithmetic-result, usual-conversions, promotion-rank, latent-bug, merge-gate, platform]
created: "2026-12-20T20:55:32.226Z"
updated: "2026-12-20T20:55:32.226Z"
---
Lane f2's deduced-returns patch landed green on its own kit and failed two of
its own tests at the parent's full-suite gate — and the failure was a
genuine, latent engine bug the new feature had merely exposed: pycxx's usual
arithmetic conversions ranked integer types by WIDTH, so on LP64
`unsigned long long` and `unsigned long` both ranked 65 and the table's
iteration order answered `unsigned long long + int` as `unsigned long`.
C++ ranks by promotion ORDER — `long long` outranks `long` even where both
are 64 bits — and the width-derived table was wrong the whole time; no
earlier test ever asked for the spelling of that sum's result.

```text
how the bug hid, and what found it
RANKS = {name: bits + unsigned_bonus}     collides wherever widths collide
11 waves of tests never asked "what type is ull + int?"
the deduced-returns feature asked exactly that (a lambda's return type)
   -> __cxx_returns__ == 'unsigned long'   where C++ says 'unsigned long long'
the patch's own tests failed AT THE MERGE GATE — the lane's kit was green
```

## The fix and its rules

The rank is C++'s promotion order now (a fixed name sequence), with the
standard's two extra rules restored alongside: narrow operands promote to
`int` before the conversions, and a signed winner that cannot hold the
other operand's unsigned values gives way to its own unsigned counterpart
(`unsigned int + long` on ILP32 is `unsigned long`). The order table is
platform-independent, so `platform.activate()` no longer rebuilds it — one
less table to keep live across a switch. And a spelling an operand was
written with (`std::size_t`, a header's `ULong64_t`) is kept, because C++
answers with the operand's own type (pycxx `ab38cf7`, engine suite 1038).

## The lesson for the wave loop

A patch's own green kit is not the gate — the merged tree is; and when a
freshly-landed feature's tests fail at the gate, suspect the LATENT bug the
feature exposed before suspecting the patch. Eleven waves of a wrong
arithmetic table cost nothing until one test asked the question it answered
wrongly; the merge gate is where such questions finally get asked.
