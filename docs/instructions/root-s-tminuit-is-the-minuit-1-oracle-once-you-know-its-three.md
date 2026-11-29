---
title: "ROOT's TMinuit is the Minuit-1 oracle, once you know its three out-parameter calls"
kind: "instruction"
summary: "ROOT 6.40's TMinuit runs from the oracle's Python with three non-obvious out-parameter calls, and its own numbers for a line, a parabola and a bounded minimum are what Minuit 1 is pinned to."
tags: [tminuit, minuit1, oracle, pyminuit, ctypes, reference-numbers]
created: "2026-11-29T21:42:19.616Z"
updated: "2026-11-29T21:42:19.616Z"
---
ROOT 6.40's `TMinuit` **is** callable from the oracle's Python, so the Minuit-1 oracle needs no compiler and no dictionary — but only if you know three call shapes that C++'s references hide: the FCN's `f` arrives as a `ctypes`-style object to assign (`.value = …`), `mnparm` needs the `ierflg` out-parameter as a 7th argument, and `GetParameter`/`mnstat` write through out-parameters rather than returning.

```text
  probe (oracle python)                  pyminuit (this repository)
  ROOT.TMinuit(2)                        pyminuit.TMinuit(2)
    SetFCN(fcn)  f.value = ...             SetFCN(fcn)  f(u) or f(npar, gin, u, flag)
    mnparm(0,'a',0,.1,0,0,ier)  7 args     mnparm(0,'a',0,.1,0,0)   -> int code
    Migrad()  (capital M)                  Migrad()  and  migrad()
    mnhess()                               mnhess()  and  hesse()
    GetParameter(0, v, e)  out-params      GetParameter(0)  -> float
    mnstat(a,b,c,d,e,s)    out-params      mnstat()  -> 6-tuple
        |                                      |
        +-------- same numbers, to 1e-8 --------+
```

## The three calls, measured

```python
import ctypes, ROOT
D, I = ctypes.c_double, ctypes.c_int
def fcn(npar, gin, f, u, flag): f.value = (u[0] - 2.0) ** 2 + (u[1] + 1.0) ** 2   # by reference
m = ROOT.TMinuit(2); m.SetFCN(fcn)
ier = I(0)
m.mnparm(0, 'a', 0.0, 0.1, 0.0, 0.0, ier)        # 7 arguments: ierflg is the reference
m.Migrad()                                       # capital M; there is no `migrad`
m.mnhess()
v, e = D(), D(); m.GetParameter(0, v, e)         # (value, error) as out-parameters
a, b, c, d, e2, s = D(), D(), D(), I(), I(), I(); m.mnstat(a, b, c, d, e2, s)
```

`mnstat()` and `GetParameter(i)` with one argument raise `TypeError: takes at least N arguments`, `GetErrors()` returns a list, and `mnemat()` returns a matrix object you index as `mnemat()[i][j]`.

## The reference numbers, from the 6.40.04 oracle

| problem | ROOT's `TMinuit` |
|---|---|
| 5-point line, σ = 1 | `a = 1.0200000000001914 ± 0.7745966690309144`, `b = 2.010000000000094 ± 0.31622776593215024`, `fmin = 0.05099999999999997`, `edm = 1.65e-24`, `errdef = 1.0` |
| `(a−2)² + (b+1)²` from `(0,0)` | `a = 1.9999999997202242 ± 1.0000000000001505`, `b = −0.9999999998601121 ± 1.0000000000000315`, `fmin = 9.78e-20` |
| `(a−3.5)²`, `a ∈ [−5, 1]` | `a = 0.9999999999861964`, `fmin = 6.250000000069018`, **`istat = 3`** |

The line fit's errors are the analytic least-squares ones (`1/√Σ(x−x̄)² = 0.3162`, `0.7746`), so closed form and ROOT agree — which is what makes them a double-check rather than one opinion. `istat = 3` is Minuit 1's "a parameter stopped on its limit" and must be reported, not left at 0.

## What `dir()` also settles

`dir(ROOT.TMinuit)` lists `Migrad` (capitalised), `mnmigr`, `mnhess`, `mnmnos`, `mnsimp`, `mnscan`, `mnimpr`, `mnseek`, `mnset`, `mncler`, `mncont`, `mnemat`, `mnerrs`, `mnpout`, `mnstat`, `Command`, `Clear`, `DefineParameter`, `Release`, `GetNumFreePars`. A Python re-implementation offering only `migrad()`/`hesse()`/`minos()` is not Minuit 1's interface, however right its numbers are.
