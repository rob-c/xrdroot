# ROOT::Math's SVector and SMatrix are Math's, not ROOT's

A macro writes `ROOT::Math::SMatrix<double, 2, 5>` and a `typedef` of it in a header is enough to
make a translation name `Math.SMatrix`. `ROOT.Math` is the module
`src/xrdroot/pyroot/core/rmath.py`, and the vectors and matrices live in
`src/xrdroot/pyroot/linalg/smatrix.py` - reachable as `ROOT.SMatrix` but **not** through `Math`,
so the typedef line of `roottest/root/io/datamodelevolution/cms-00/DataModelV1.h` died with
`AttributeError: module 'xrdroot.pyroot.core.rmath' has no attribute 'SMatrix'`.

## What to do

`rmath` re-exports `linalg.smatrix`'s `__all__`, the way it already re-exports `.genvector`'s:
that module is this namespace in C++ (`ROOT::Math::SVector`, `ROOT::Math::Dot`,
`ROOT::Math::MatRepStd`). `from ..linalg.smatrix import *` at the top of `rmath` is safe even
though `linalg/__init__.py` imports `..core.messages` - a submodule import does not need the
parent's `__init__` to be finished - and `pyroot/core/fits.py` already imports `..linalg.matrices`
the same way.

The `__all__` of `rmath` is built from names whose `__module__` is its own, so the imported
classes have to be added by name (`+ list(_linear)`); otherwise `from ROOT.Math import *` would
keep leaving them out.

## What it looked like

Before, `hasattr(ROOT.Math, "SMatrix")` was `False` while `hasattr(ROOT, "SMatrix")` was `True` -
a name that only worked for code that wrote it unqualified. After, both are true, and the four
`cms-00` tests reach their next wall (the writer's layout of an `SMatrix` member).
