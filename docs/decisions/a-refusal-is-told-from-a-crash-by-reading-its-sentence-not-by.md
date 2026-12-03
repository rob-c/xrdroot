---
title: "A refusal is told from a crash by reading its sentence"
kind: "decision"
summary: "A refusal and a crash look alike to the harness; both fixes tried (marker on every refusal, Sum taking a list) broke deliberate pins and were reverted - read the refusal's sentence by running the tutorial instead."
tags: [harness, refusals, statuses, rdf, pycxx]
created: "2026-12-02T14:23:03.724Z"
updated: "2026-12-02T14:23:03.724Z"
---
The tutorial harness's 80 FAILs in run G split in two, and telling them apart
took running them by hand: many are the **translator refusing a construct**
(e.g. "a variadic template, whose parameter pack Python has no form for"),
which the harness counts as a crash because a refusal and a crash both print
one stderr line and exit 2.

```text
tutorial → `xrdroot run FILE`
             ├─ traceback on stderr, exit 1   → the harness reads the exception
             ├─ one line on stderr, exit 2    → a CLI refusal: Refusal, KeyError, ...
             └─ nothing, timeout              → timeout
```

## What was tried and why it was reverted

Two changes were made and both contradicted pins that exist on purpose:

1. `Refusal.__init__` appending "…which is not something this translator turns
   into Python" to every message. `tests/test_pycint_interactive.py::test_a_refusal_with_nowhere_is_placed_at_the_prompt`
   pins the prompt's exact text, and the sentence reads badly after a fragment
   ("no place to say, which is not something…").
2. `RDFDataFrame.Sum` accepting a one-name list, so `Sum<double>({"x"})` would
   work. `tests/test_rdf_frame.py::test_ways_of_making_a_frame_that_are_not_are_refused`
   pins `Sum(["x"])` as a refusal - a Python list is not a C++ `std::string`,
   and the right place to build the string is the translator (an `InitList` of
   one string literal where a string is expected), not the frame.

Both were reverted with `git checkout` before any commit.

## What to do instead

- To triage the detail-less FAILs, run the tutorial directly and read stderr:
  `python -m xrdroot run <file>` prints the refusal's sentence and its C++ line.
  Eight such runs in one iteration found the whole group.
- A refusal that is genuinely out of scope belongs in the tutorial harness's
  scope labels or as an `UnsupportedFeatureError` with a full sentence; a refusal
  that is merely today's gap stays a FAIL, because UNSUPPORTED is a reviewed
  promise and the report ranks FAILs by reason anyway.
- If a marker is ever wanted, put it where CLIs already distinguish causes (a
  distinct exit status per exception family), and change the pins in the same
  commit with the reason written down.
