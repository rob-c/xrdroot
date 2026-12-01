# PyRandom

CERN-ROOT's `TRandom` family — the Mersenne Twister as ROOT seeds it, Ranlux24
and its luxury levels, L'Ecuyer's combined Tausworthe, and every distribution
`TRandom` offers — as a standalone, NumPy-backed Python package. No ROOT, no
C++, no compiled dependency.

A physics result is quoted with the generator and the seed that made it, so
"the same distribution" is not enough: the same seed has to give the same
events, in the same order, wherever the analysis is rerun. That is what this
package is for. The algorithms are ROOT's algorithms and the constants are
ROOT's constants, so a stream here is the stream ROOT gives, to the bit:
MT19937's words, ROOT's seeding of them, its acceptance-complement Gaussian,
its Landau quantile table, its three roads to a Poisson count.

```python
import pyrandom

r = pyrandom.MersenneTwister(4357)      # MT19937 at ROOT's default seed
r.random(3)                             # three uniforms in ]0, 1[
r.gaus(10.0, 2.0, n=1_000_000)          # a million normals, a million calls' worth
r.poisson(4.5, n=1_000)                 # a thousand counts
```

Everything is an array at a time. `n` numbers are what `n` one-number calls
would give, made with NumPy; the rejection algorithms follow the draws their
one-at-a-time counterparts take, exactly, so mixing `r.gaus(n=5)` with
`r.gaus()` never desynchronises the stream from ROOT's.

## What is here

| Generator | Class | What it is |
|---|---|---|
| `TRandom3` | `MersenneTwister` | MT19937, ROOT's seeding, a zero word drawn again |
| `TRandom2` | `Tausworthe` | L'Ecuyer's combined Tausworthe, three words of state |
| `TRandom1` | `Ranlux` | Ranlux24 with ROOT's luxury levels and seed table |
| `TRandom` | `Random` | the linear congruence ROOT's base class uses, period 2**31 |

`Random` is the base every other one is built on: it carries the draws, holds
them ahead, and implements the distributions once — `uniform`, `gaus`,
`normal_pair`, `exp`, `integer`, `breit_wigner`, `landau`, `circle`, `sphere`,
`binomial`, `poisson`, `poisson_float`, and `from_distribution` for sampling a
histogram's bins. `pyrandom.gauss`, `pyrandom.poisson`, `pyrandom.landau`,
`pyrandom.histogram` and `pyrandom.chain` are the pieces of it that are worth
reading on their own.

`pyrandom.libm` is the C library's `exp`, `log`, `sin`, `pow` and the rest on
arrays: each is tried once at import against the C library's on a few thousand
arguments and used as NumPy's ufunc only where it agrees on every one. Where it
does not — NumPy has AVX-512 implementations of its own that differ in the last
place — the C library is called element by element. A number that is ROOT's
only most of the time is not ROOT's.

## Install

```bash
pip install ./pyrandom          # from a checkout
pip install -e ./pyrandom       # to work on it
```

NumPy is the only dependency. The tests need pytest:

```bash
cd pyrandom && python -m pytest
```

## Exactness

`tests/test_generators.py` holds the generators to three things: MT19937's
first five words for three seeds, which NumPy's own legacy generator and
go-hep's `rrand` agree on; the draws of `n` numbers against `n` one-number
calls, in every mixture; and the state round-trip — `state`, `set_state`,
`get_seed` and pickling, which report the generator where the draws handed out
left it and not where the ones made ahead did.

ROOT itself is the oracle in the package this came from (`xrdroot`), where the
same tests run against a real ROOT 6.40.04 install.

## Licence

GPL-3.0-or-later, as ROOT's own sources it is derived from are.
