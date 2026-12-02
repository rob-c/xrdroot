---
title: "ROOT's float precision is context-dependent, not one model"
kind: "discovery"
summary: "Two probes of ROOT's interpreter disagree on float precision: a literal product-and-sum keeps double, a runtime sum rounds per operation. Neither model fits alone, so per-operation stays."
tags: [pycxx, float, precision, cling, tree201, measurement]
created: "2026-12-02T11:19:28.222Z"
updated: "2026-12-02T11:35:50.612Z"
---
ROOT's interpreter does **not** use one precision for `float` arithmetic: two
probes of the same interpreter, run the same way, answer differently, and a
change built on either model alone breaks the other's tests. This records both
measurements and what they rule out, so the next attempt starts from the data
rather than from a plausible story about "how cling evaluates C++".

## Measurement one: a product then a sum keeps double

`/tmp/t107/i25/floatmodel.C`, with `px`, `py` initialised from **literals**:

```text
Float_t pz = px*px + py*py;   2.4312436580657959   the doubles' exact sum, rounded once
Float_t a  = px*px;           2.431243896484375    rounded at the store, then on
Float_t b  = a + py*py;
```

That reads as "double intermediates, rounded at the store" — and modelling it
that way (no per-operation `f32`, narrowing only at float stores) made every
one of a 25000-draw `pz = px*px + py*py` sequence match ROOT byte for byte
(from 5970 differing to 0) and turned tree201's `hprof` column exact.

## Measurement two: a plain sum is rounded per operation

`/tmp/t107/i25/rt2.C`, with the values coming from a generator and a unary
product rather than a bare literal:

```text
double e = a + b;   ROOT prints 16777216   (a = 16777216f, b = 1f)
```

16777216 is the *float* sum: in double the answer is 16777217. So here ROOT
rounded after the single operation, exactly as compiled C++ would — and the
"double intermediates" model answers 16777217, which is wrong.

## What this rules out, and the state of the code

Both models are falsified: neither reproduces both probes, so cling's excess
precision is operation- and context-dependent (a literal-initialised
expression it can fold, versus a runtime one it emits machine code for), and
the two pinned tests in `tests/test_cint_semantics.py` and
`tests/test_ttree_reader_mutation.py` are measurements of the second case,
while the fill-loop statistics are the first.

The translator therefore keeps the per-operation model it had — the one the
pinned tests measure — and the excursion that removed it was reverted whole
rather than landed on half the evidence. What is still open, and what the next
attempt should measure first: which contexts cling keeps double for. A probe
that varies one thing at a time (literal versus read value; one operation
versus two) and prints every intermediate is the way in, and any change has to
keep `tests/test_cint_semantics.py`'s `16777216` and the pz sequence both
true at once.
