# PyQuaf

QUADPACK's adaptive quadrature and Brent's root and minimum finders, ported from
GSL's C a statement at a time — as a standalone Python package with no ROOT and
no dependencies at all.

The reason to carry the port rather than call `scipy.integrate` is that the
digits are the point. `gsl_integration_qags` bisects the subinterval with the
largest error estimate, extrapolates the sequence of totals with Wynn's epsilon
algorithm, and rescales the error the way QUADPACK does; every test and every
sum happens in QUADPACK's order here too, so `integrate` returns the number GSL
returns and an error estimate that means what GSL's means. That matters when the
number is quoted in a physics paper and checked against another implementation.

```python
import pyquaf

value, error, status = pyquaf.integrate(lambda x: 1.0 / (1.0 + x * x), 0.0, 1.0)
assert status == pyquaf.SUCCESS

ok, root = pyquaf.brent_root(lambda x: x * x - 2.0, 0.0, 2.0)      # needs a bracket
found = pyquaf.root_by_scan(lambda x: x - 0.75, 0.0, 2.0)          # needs only a range

m = pyquaf.BrentMinimizer()
m.set_function(lambda x: (x - 3) ** 2, 0.0, 10.0)
m.minimize(100)
m.x_minimum(), m.f_value_minimum()
```

## What is here

| Module | What it is |
|---|---|
| `pyquaf.kronrod` | the 21-point Gauss-Kronrod rule, and QUADPACK's error rescaling |
| `pyquaf.workspace` | the subintervals of an adaptive integral, ordered by error (`qpsrt`, `increase_nrmax`, `large_interval`) |
| `pyquaf.qelg` | Wynn's epsilon algorithm over a converging sequence of totals |
| `pyquaf.qags` | `gsl_integration_qags` itself: the whole adaptive integral, with GSL's status codes |
| `pyquaf.minimize1d` | `MinimStep` + `MinimBrent`, as functions and as `BrentMinimizer` |
| `pyquaf.roots` | Brent's root solver on a bracket |
| `pyquaf.rootfinder` | a grid scan, then Brent on `abs(f)` — for a caller with a range and no bracket |

`root_by_scan` returns a `FoundRoot(ok, root, missing)` rather than printing:
`missing` is a `NotFound(where, low, high, npx)` whose `where` is `"grid"`,
`"interval"` or `"diverged"`. Where a diagnostic goes is the caller's business;
a library returns it.

## Install

```bash
pip install ./pyquaf
```

No dependencies. The tests need pytest:

```bash
cd pyquaf && python -m pytest
```

## What the tests hold it to

Integrals with a closed form — polynomials, `1/(1+x²)` over `[0,1]`, a Gaussian
over the whole line — to the tolerance asked for, with an error estimate that
covers the true error; the statuses, including the refusal of a tolerance that
cannot be reached; a root to `1e-8` from a bracket and from a grid; a minimum to
`1e-8` with and without a starting range; and the epsilon table extrapolating a
geometric sequence to its limit.

## Licence

GPL-3.0-or-later, as GSL and QUADPACK, whose algorithms these are, are.
