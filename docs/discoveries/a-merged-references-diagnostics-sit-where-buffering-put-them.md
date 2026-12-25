# A merged reference's diagnostics sit wherever buffering put them

When a roottest test checks both of its streams, cmake's driver feeds standard output and
standard error into one file, so the committed `.ref` records each `Error in <…>` line at
whatever place it flushed among the printed lines. Nothing a run can control reproduces that
place: ROOT flushes `cout` when a diagnostic is written, Python's own buffering does not, and
the same macro under xrdroot puts the two in a different order from the file. The content is
right; only the interleaving differs, and the test was being reported as a DIFF for it.

`roottest/root/tree/friend/MissingParentValue.ref` is the case that surfaced it. Its first
four lines are `Processing execMissingParentValue.C…`, the two
`Error in <TTreeFormula::Compile>:  Bad numerical expression : "run2"`/`"event2"` lines, then
the macro's own `The run2 branch is not yet found: 0`; xrdroot prints the `cout` first because
the macro's `printf` had already been written when the index compiled its names.

## The rule

A reference is compared one stream at a time when the test checks both streams and no separate
`.err` file was given (`Test.merged`). `refdiff.custom_diff_merged` splits both texts with the
same predicate — a line starting `Error|Warning|Info|Fatal|SysError|Debug in <` is a
diagnostic, everything else was printed — and compares the two printed subsequences and the
two diagnostic subsequences with `custom_diff`'s own filtering. Two equal subsequences pass;
anything else falls back to `custom_diff` over the whole texts, so the diff a reader sees is
still the line-by-line one they expect.

This keeps the meaning of a `.ref` intact in both directions: a diagnostic that moves among
printed lines passes, while a diagnostic that goes missing, changes, or swaps places with
another diagnostic still differs.

```mermaid
flowchart TD
    ref[".ref (both streams in one file)"] --> split["streams(): printed / diagnosed"]
    out["run output"] --> split2["streams(): printed / diagnosed"]
    split --> cmp1{"printed equal?"}
    split2 --> cmp1
    split --> cmp2{"diagnosed equal?"}
    split2 --> cmp2
    cmp1 --> pass["PASS"]
    cmp2 --> pass
    cmp1 --> fallback["custom_diff over the whole texts (DIFF)"]
    cmp2 --> fallback
```

## Where it lives

| Piece | Path |
|---|---|
| stream split and merged comparison | `tools/rootsuite/refdiff.py` (`streams`, `custom_diff_merged`) |
| which tests are merged | `tools/rootsuite/model.py` (`Test.merged`) |
| the comparison the judge uses | `tools/rootsuite/judge.py` (`_compare`) |
| the merge fed to the driver's own redirection | `tools/rootsuite/plan.py` (`merge=test.merged`) |

`pyroot/core/messages.py` is deliberately untouched: live ROOT 6.40 does flush `cout` before an
`Error`, so the ref's order is stale, and the tolerance belongs in the comparison rather than in
the code that prints.
