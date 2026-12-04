A friend shorter than its tree is not attached at all in this kit, so `alias.branch` never reaches the formula — even though the name table already lists friend names. ROOT warns "FriendElement … has less entries … than its parent Tree" and reads on, leaving the last entry read in place.

## The two halves, both already written

- `formula/select.py::TreeNames` lists every friend's columns as `alias.branch` **and** by the
  bare name when no other friend has it, so `TF.x` would resolve if the friend were there.
- `pyroot/trees/core.py::_befriend` attaches a friend to what is read only when
  `len(friend) >= len(tree)` (or when the parent has no entries of its own), because
  `tree.py::add_friend` refuses unequal lengths.

`tree109_friend.C` has 8460 friend entries against the parent's 10000, so `AddFriend`
prints ROOT's own warning, attaches nothing, and the first `Draw("TF.x")` fails with
"`'TF.x'` is not a branch" — a message about the wrong thing.

## What supporting it needs

A read past a friend's end that yields the **last entry's values**, which is what ROOT's
stale branch buffers amount to. Anything else (zeros, extrapolation, silently dropping the
column) would be plausible-but-wrong physics in a column nobody re-checks, so the refusal
stands until the clamp is implemented where the friend's column is read.

The same shape of decision is recorded in
`decisions/a-refusal-is-told-from-a-crash-by-reading-its-sentence-not-by.md`: fix the cause,
but never replace a refusal with a value that only looks right.
