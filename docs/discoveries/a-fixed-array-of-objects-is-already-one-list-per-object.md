A split `TClonesArray`'s fixed-array member of a class reaches `rebuild._objects` as a Python list of one record list per object, not as a flat numeric column, even though ROOT names the branch `p[2]`. Cutting every column at the bracket width split each object's list of two `Particle` records into one list of two lists, so each element became a plain list and `p[i].print()` failed. Only non-list columns are cut at the branch name's width now.

## Where it shows

`roottest/root/tree/array/objArrayTest2` writes `AllReconstructions` with a split `TClonesArray r` of `Reconstruction`, whose `Particle p[2]` is also split. The replay exits zero and prints each reconstruction's six particles, and `tests/test_pyroot_clones_split.py` covers the same round trip.
