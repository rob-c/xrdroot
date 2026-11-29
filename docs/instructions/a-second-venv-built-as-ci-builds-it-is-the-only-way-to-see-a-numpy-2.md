# A second venv, built as CI builds it, is the only way to see a NumPy 2 breakage

The dev venv runs **NumPy 1.26.4**, and CI's `test` jobs run `pip install -e ".[dev,zstd]"`, which
resolves **NumPy 2** on Python 3.11-3.13. Code that is correct under 1.26 can be fatal under 2, and
the local gate cannot see it: the two failures that kept CI red for many rounds both pass here.

## What to do

Build a second venv the way CI does, and run the suite in it before believing the gate:

```sh
R=$HOME/.cache/xrdroot-runs/ralph-round-<stamp>
python -m venv "$R/np2"
"$R/np2/bin/pip" install -e ".[dev,zstd]"          # the same line CI's test job runs
"$R/np2/bin/python" -c 'import numpy; print(numpy.__version__)'   # 2.4.6, not 1.26.4
"$R/np2/bin/python" -m pytest -q -p no:cacheprovider -n 4 \
    --ignore=tests/test_tmva_learn_networks.py --ignore=tests/test_pyroot_references.py
```

It costs about two minutes to install and four and a half to run, and it is the only local evidence
about the other half of the CI matrix.

## The two shapes a NumPy 2 venv catches, and the one it does not

- **A removed name.** `np.trapz` was **deleted** in 2.0 and renamed `np.trapezoid`, which does not
  exist in 1.x. `getattr(np, "trapezoid", np.trapz)` is not a fix: the default argument is evaluated
  eagerly, so reading `np.trapz` under 2 raises before the `getattr` can choose.
  `getattr(np, "trapezoid", None) or getattr(np, "trapz")` is, and it is one statement, so the
  coverage gate sees no half-taken branch.
- **A one-element array where a number is wanted.** `float(np.array([2.5]))` was a
  `DeprecationWarning` in 1.25 and is a `TypeError` in 2 (`only 0-dimensional arrays can be converted
  to Python scalars`). Code written for arrays - the normal way to write a `TF1` here, since the same
  code takes thousands of rows at once - answers a one-row input with a one-element array, so the
  point-at-a-time path needs `pyroot.core.funcs.scalar`, which also refuses several values for one
  point instead of truncating to the first.
- **What it does not catch** is a *third-party* wheel built against NumPy 1.x. Mixing the project
  venv's site-packages with a second NumPy on `PYTHONPATH` - a quicker-looking way to do the same
  test - makes `pyarrow` and `awkward` fail with `ImportError: numpy.core.multiarray failed to import`
  and `AttributeError: _ARRAY_API not found`, and leaves eleven `ResourceWarning`s behind for other
  tests' finalisers. Those are the environment, not the code: **install the whole `.[dev,zstd]` set
  into the second venv** rather than borrowing the first venv's.

## What it read

With `numpy 2.4.6`, `pyarrow 26.0.1`, `awkward 2.15.1`, `scipy 1.17.1` and `pandas 3.1.1`:
**14 901 passed, 11 skipped, 46 xfailed, 0 failed** - and the two files the local gate runs apart
(`tests/test_tmva_learn_networks.py`, `tests/test_pyroot_references.py`) are 44 passed in the same
venv.
