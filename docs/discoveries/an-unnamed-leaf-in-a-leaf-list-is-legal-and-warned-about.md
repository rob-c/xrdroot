# An unnamed leaf in a leaf list is legal, and ROOT warns about it

`Branch("nhitshcal", &n, "nhitshcal/I::/F")` looks like a typo and is accepted anyway: a leaf list
is a colon-separated list of leaves and a part with no name before its type letter is a leaf with
no name. ROOT keeps the branch, keeps the list as the branch's title, and warns once per unnamed
leaf — the warning is the only sign the macro wrote something odd, and it names the leaf by its
**position** in the list, counting from zero.

## What ROOT does

`roottest/root/tree/branches/runnoname.C` is the whole test:

```c++
int _nHits = 99;
TTree *t = new TTree("T","test tree");
t->Branch("nhitshcal", &_nHits, "nhitshcal/I::/F");
t->Print();
```

`noname.ref` is two warnings and a `Print` whose branch line is `nhitshcal : nhitshcal/I::/F`:

```
Warning in <TBranch::TBranch>: No name was given to the leaf number '1' in the leaflist of the branch 'nhitshcal'.
Warning in <TBranch::TBranch>: No name was given to the leaf number '2' in the leaflist of the branch 'nhitshcal'.
```

Two warnings for `::`, so the two colons make **one** unnamed part between them and the `F` of
`/F` is the second: three leaves, of which the first and the last are the ones without a name.
The branch's title stays the list the macro wrote, not the leaves' own spellings.

## What this costs a wrapper

Our leaf-list regular expression demanded a name, so the parse raised before any of this could
happen; the name group is optional now and a run of colons collapses to one unnamed leaf. A store
slot has to be reachable by *some* name, so an unnamed leaf is stored under `<branch>._<number>`,
which is where a read of that leaf's column finds it — the leaf's own title is still what the
macro wrote.

ROOT then reads the three leaves out of the memory the macro gave it, one after another, so two of
them come from past the end of a single `int`. That is a read of memory the macro never owned;
here every leaf of a list longer than its address reads the first value instead, so a fill of such
a branch stays inside the array it was handed.

What still differs is `Print`'s byte counts for a branch that has not been written: ROOT has
already streamed the branch and its leaves, and reports `Total = 981 bytes` and
`Total  Size= 676 bytes` for records we do not write until `Write`. Those two lines are the only
difference left in `noname`, and they are ROOT's own object layout rather than this behaviour.
