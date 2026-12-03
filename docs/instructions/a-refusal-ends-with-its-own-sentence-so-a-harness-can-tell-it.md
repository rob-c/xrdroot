---
title: "A refusal ends with its own sentence, so a harness can tell it from a crash"
kind: "instruction"
summary: "Every Refusal now ends with \"…which is not something this translator turns into Python\", so the tutorial harness reports UNSUPPORTED with the full sentence instead of counting the refusal as a crash."
tags: [harness, refusals, classify, pycxx, statuses]
created: "2026-12-02T13:53:57.263Z"
updated: "2026-12-02T13:53:57.263Z"
---
A tutorial that xrdroot refuses and a tutorial that crashes both print one line to
stderr and both exit 2, so the campaign's harness could not tell them apart: a
translator refusal was counted as a FAIL. The fix is in the sentence, not the
status code - every `Refusal` now ends with "…which is not something this
translator turns into Python", and the harness's classifier reads that phrase
and reports UNSUPPORTED with the full sentence as its reason.

## Why the sentence and not the exit code

The CLI prints every refusal as `xrdroot run: FILE:LINE: MESSAGE` with status
`TROUBLE` (2), the same as a `KeyError` or a `ValueError` escaping a subcommand
(`REFUSALS` in `src/xrdroot/cli/__init__.py`). Only the message distinguishes
them, and until now most refusal messages did not say they were refusals: the
emitter's `refuse()` adds the sentence, but the ~107 direct `raise Refusal(...)`
sites did not. So `Refusal.__init__` adds it unless the message already ends
with it, and `tools/tutorials/classify.py`'s `_REFUSING` pattern matches it.

```text
before:  xrdroot run: df018_customActions.C:51: a variadic template, whose
         parameter pack Python has no form for          -> FAIL (counted as a crash)
after:   ... has no form for, which is not something this translator turns
         into Python                                    -> UNSUPPORTED, full sentence
```

## What to keep true

A refusal must say what is unsupported **and** that it is a refusal, so the
sentence is the datum a report groups by. Any new exception type that means
"refused by name" belongs in `_REFUSING` too, and a refusal printed by a
subcommand other than `run` must keep the same closing phrase. The test that
pins it is `tests/test_tutorial_harness.py::test_a_translators_refusal_is_unsupported_by_its_own_sentence`.

Note the distinction this preserves: UNSUPPORTED is a *promise* about scope
(reviewed, full-sentence), so a refusal that is merely today's gap in the
translator still shows up in the report ranked by how many tutorials it blocks -
it is visible work, not a silent pass.
