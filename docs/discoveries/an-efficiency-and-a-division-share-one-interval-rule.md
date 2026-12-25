# An efficiency and a division share one interval rule

ROOT's `test_TEfficiency.cxx` checks `TEfficiency` and `TGraphAsymmErrors::Divide` against each
other over a thousand random experiments per method and compares the results with `!=`, not a
tolerance. Two paths into the same interval therefore have to agree to the last bit, and three of
the methods it walks through — the shortest Bayesian interval, Feldman-Cousins and mid-P — were
either refused or answered by only one of the two. They are now one function each, called by both,
with the numbers ROOT 6.40.04 printed as the tests' oracle.

## The three methods the engine leaves to its caller

`pyhist`'s `_chosen` refuses the names `feldman-cousins` and `mid-p`, and its `_bayesian` refuses
the shortest interval, because all three need something a hist library should not own: a Brent
minimisation over a Beta quantile, a Neyman construction over the binomial law, and a bisection
over a Beta density. `xrdroot.efficiency` is the layer that has them, and
`pyroot/core/efficiencies.py` now notices which method a `TEfficiency` was given and computes the
ends itself instead of asking the engine:

```mermaid
flowchart TD
    Q["TEfficiency.GetEfficiencyErrorLow(bin)"] --> E{"_errors()"}
    E -->|"Feldman-Cousins or mid-P"| C["_counted_ends(bound)<br/>passed/total for the value"]
    E -->|"SetShortestInterval()"| S["_shortest_ends()<br/>shortest_interval(level, a, b)"]
    E -->|"anything else"| P["the engine's errors(flow=True)"]
    C --> D["value - low, high - value"]
    S --> D
    D --> A["GetEfficiencyErrorLow / Up"]
    G["TGraphAsymmErrors.Divide(h1, h2, 'cl=0.683 fc')"] --> M["divide.METHODS['fc']"]
    M --> F["efficiency.feldman_cousins(total, passed, level, upper)"]
    F --> C
```

Both paths pass `float(total)` and `float(passed)` into the same function, so every digit matches:
ROOT's own test compares `TEfficiency`'s `0.1359693284704438` with `Divide`'s `0.1359693284704438`
for four passes of ten at 68.3% with a flat prior, and both are exactly that.

## The shortest interval is a minimisation, with three closed forms first

ROOT's `BetaShortestInterval` writes the answer out for three shapes before it minimises
anything: a mode at the bottom of the unit interval (`mode == 0`) gives `[0, beta_quantile(level)]`,
one at the top (`mode == 1`) gives `[beta_quantile_c(level), 1]`, and a law with `a == b <= 1` is
symmetric enough that its central interval is already the shortest. Everything else minimises the
interval's own length, `beta_quantile(beta_cdf(lower, a, b) + level, a, b) - lower`, over
`[0, beta_quantile_c(level, a, b)]` with `SetNpx(2)` and `Minimize(100, 1e-10, 1e-10)`. The five
rows the oracle printed for `TEfficiency::Bayesian(total, passed, level, a, b, upper, true)` at
`level = 0.683` are reproduced to 9.2e-10, which is all a 1e-10 stopping rule promises.

## A likelihood ratio has to be summed in logs

The Feldman-Cousins ordering ratio is `(rho/best)**x * ((1-rho)/(1-best))**(n-x)`, and the two
factors multiply to at most one — but each factor on its own leaves the range of a double well
before that. At 4000 passes of 5000 trials and `rho = 0.99` the first factor is `1.2375**4000`,
about `1e852`, and Python answers `OverflowError: (34, 'Result too large')` where C++ multiplies to
an infinity and sorts on. The ratio is now `exp(x*log(rho/best) + (n-x)*log((1-rho)/(1-best)))`,
returning zero below the smallest denormal, which is exactly what the two-factor product said, and
`.local/root-oracle`'s answers for 5000/0, 4000/2000 and 2100/1050 still hold to every printed
digit. `test_TEfficiency`'s thousand experiments per method reach those counts routinely: it draws
`n` from a Breit-Wigner, whose tails are long.

## What the tests pin

`tests/test_pyroot_efficiency_intervals.py` holds the five oracle rows for the shortest interval,
the three for Feldman-Cousins at large `n`, the `TEfficiency`-against-`Divide` agreement case
(copied from `test_TEfficiency.cxx`), the whole interval a non-positive shape is given, and a
translated `.C` program reaching `0.135969 0.147296` the interpreted way.
`tests/test_pyroot_divide.py`'s table of ROOT's own ends gained the `fc` row and lost the test that
asserted a refusal.
