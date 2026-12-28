`TMath::Laplacian` is not the same second difference at every point: ROOT requires at least four samples and uses second-order one-sided differences at both ends, `(4 f[2] + 2 f[0] - 5 f[1] - f[3]) / h^2` and its mirror, so a cubic's endpoints come out exact. The array helpers beside it in `src/xrdroot/pyroot/core/tmaths.py` now match ROOT as well: `NormCross` normalises the cross product and returns its length, `Normal2Plane` normalises the normal of three points, `IsInside` is the even-odd ray test, and `SortItr` writes a sort of two iterators' range into the container behind the index iterator.

## Half-sample mode

`ModeHalfSample` folds duplicate values only when the weights are not all equal; equal weights are ignored as ROOT ignores them, which leaves duplicates in the sorted sample. With distinct weights above three positions, the value with the greatest weight wins; otherwise the sliding half-window search keeps the first of equally narrow windows and, at three remaining values, compares the two gaps rather than averaging first.

## How to tell it worked

`tests/test_pyroot_tmaths.py` and `tests/test_pyroot_session.py` cover the new helpers and the cubic endpoint values. Replaying `math/mathcore/test/testTMath.cxx` now exits 0.
