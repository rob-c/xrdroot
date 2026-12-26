# A RooFit formula learns `ROOT::Math` functions from pymaths

`RooFormula` compiles C++ expressions with ROOT's formula parser, so a call such as
`ROOT::Math::gaussian_pdf(x, sigma, mean)` has to resolve when the same expression is
evaluated at one point or over a whole column. `xrdroot.formula.functions` registers every
lower-case function in `pymaths.rootmath.__all__` under `ROOT::Math::<name>`. The arity is read
from `inspect.signature` and the function is wrapped in `np.vectorize(..., otypes=[np.float64])`
inside `np.errstate(all="ignore")`, matching the scalar calls ROOT's compiled formula makes.
Uppercase names such as `Pi` stay constants and are not registered as functions.

## Why the list lives in the formula layer

The scalar maths already exists in `pymaths.rootmath`; duplicating a hand-written table in the
formula layer would drift from it and make every new `ROOT::Math` helper need two edits. Reading
`__all__` at import time keeps the formula registry and the maths engine in step, as the
existing `TMath::` and `std::` entries already do.
