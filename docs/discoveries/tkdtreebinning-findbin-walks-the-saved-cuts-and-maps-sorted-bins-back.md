# TKDTreeBinning's FindBin walks the tree's saved cuts

`TKDTreeBinning::FindBin` does not search the bin boxes: ROOT sends the point down the
k-d tree from the root, taking the left child when the coordinate is below the cut and
the right child otherwise. A point exactly on a cut also visits the left child in ROOT's
stack walk, but the right branch is popped and finished first, so the right-hand leaf
wins. `FindBin` therefore keeps the internal node cuts from the construction walk and
follows the same path in time proportional to the tree depth, never rebuilding a split
for every query.

The terminal nodes are numbered in sorted node order, which is the original bin order.
Sorting bins by density (or a one-dimensional edge sort) permutes the boxes, so the
original bin index must be translated through the permutation; keeping a current
position table for each original leaf gives the sorted bin number without searching the
edges. `GetBinCenter` is just the midpoint of the box's two edges, and `GetTree` reports
the number of non-terminal nodes so `GetNNodes() + 1` equals the number of leaves.

## Why the cuts cannot be replaced by edge containment

Two neighbouring boxes share an edge, and a point on that edge could satisfy both
boxes' closed interval tests; picking the right-hand bin by interval containment is
easy to get wrong when several cuts coincide, while following ROOT's tree comparison
reproduces the leaf ROOT chooses.
