---
title: "The component contract catches a test file the tree lost"
kind: "gotcha"
summary: "`tools/components.py check` fails when a declared test-support file is missing from the tree; recover it from an off-branch commit and prove it passes before deleting the declaration."
tags: [testing, components, writer, git]
created: "2026-11-29T01:06:57.377Z"
updated: "2026-11-29T01:06:57.377Z"
---
`pyproject.toml` declared `tests/test_writer_reference_objects_engine.py` as test support, and the file was not in the tree at all — not deleted in this branch, never in it: it exists only in an off-branch commit. `tools/components.py check` fails on exactly that ("Declared test support … does not exist"), so the contract is what notices. The six tests were recoverable from the other commit and all pass on this tree.

```text
pyproject.toml [tool.xrdroot.components.tests].support
        |  declares
        v
tests/test_writer_reference_objects_engine.py  --(absent from HEAD)-->  components.py check FAILS
        ^
        |  git show <sha>:<path>  (the blob lives in an off-branch commit)
        |
commit 83d933c3 "tests: a layered graph and a TRefArray round-trip"
```

## What to do when the contract names a file the tree lacks

```bash
git log --all --oneline -- tests/test_writer_reference_objects_engine.py   # find a commit that has it
git show <sha>:tests/test_writer_reference_objects_engine.py > tests/test_writer_reference_objects_engine.py
python -m pytest -q tests/test_writer_reference_objects_engine.py          # prove it still applies
```

If the tests pass, restore the file: the declaration was right and the *tree* lost it. If they fail, the commit depended on code that never landed, and the declaration has to go instead — do not leave the contract and the tree disagreeing.

## Why this is worth checking first

The file's subject was three writer layouts (`vector<TArrayD>`, `vector<TAttFill>`, `vector<TAttLine>`) and `TRefArray::Streamer`, proven by round trips. Coverage stayed at 100 % without it, because other tests reach the same lines — which is exactly why its absence went unnoticed for a while. A passing coverage gate says the lines ran, not that the round trip was checked.
