# An interval of a binomial ratio is ROOT's own two ends

`TEfficiency` carries five static methods that hand back one end of a binomial confidence
interval, and ROOT's own gtest asserts each against a published table. They are four
one-line formulas over `ROOT::Math`'s Beta and normal quantiles plus one Neyman construction,
and xrdroot had none of them, so `TFEfficiency.ConfIntervals` failed on ten assertions while
every per-bin `GetEfficiencyErrorUp` agreed with ROOT. The maths now lives in
`src/xrdroot/efficiency.py` as plain functions and `pyroot/core/efficiencies.py` puts ROOT's
names on them; the published tables are the test's oracle, and the nine-digit values were
printed by the ROOT oracle.

## The five ends, and where each one's answer comes from

| Static | Answer |
|---|---|
| `ClopperPearson(total, passed, level, upper)` | a Beta quantile of the counts, with the two ends a quantile cannot reach pinned to 0 and 1 |
| `Normal`, `Wilson`, `AgrestiCoull` | the observed ratio ± a normal quantile times a width, clamped into `[0, 1]` |
| `BetaCentralInterval(level, a, b, upper)` | `(1 ± level)/2` read off the Beta law the two shapes describe |
| `FeldmanCousins(total, passed, level, upper)` | the end of a Neyman construction ordered by likelihood ratio |

A total of zero has no ratio to approximate, so `Normal` and `Wilson` answer the whole
interval `[0, 1]` rather than dividing by zero; a full or an empty count answers 1 or 0
because a Beta quantile of `Beta(0, n)` has no value to give.

## Why Feldman-Cousins is the only one that searches

Every other method is closed-form. Feldman-Cousins instead asks, for each candidate ratio,
which outcomes the data could plausibly have produced: it takes the binomial probabilities of
every outcome, sorts them by likelihood ratio against the observed ratio, and collects the
biggest until they hold the confidence level. The interval's two ends are then the ratios at
which the observed outcome joins and leaves that set, found by bisection to ROOT's own 1e-9.
So ROOT's own ends sit 1e-9 inside `[0, 1]` rather than on them, which is why the test pins
that method to 1e-6 and the others to 1e-6 of an exactly reproduced value.

```mermaid
flowchart TD
    A[candidate ratio rho] --> B[binomial probability of each outcome 0..n]
    B --> C[sort by likelihood ratio, biggest first]
    C --> D[collect until the set holds 1 - alpha]
    D --> E{acceptance set x_low..x_high}
    E -->|observed outcome outside| F[move rho towards 0 or 1]
    E -->|observed outcome inside| G[move rho towards the other end]
    F --> A
    G --> A
```

## What a caller sees

`BetaCentralInterval` with a shape that is not positive has no quantile to read; ROOT prints
`Error in <TEfficiency::BayesianCentral>: Invalid input parameters - return 1` and answers the
whole interval, so ours says the same sentence through `messages.message` and answers the same
number rather than raising where ROOT's C++ could not.

The remaining failure in that gtest, `TFEfficiency.ConsistencyWithTGraph`, is a different
area: it asks the engine for the *shortest* Bayesian interval per bin, which
`pyhist.efficiency` still refuses in a full sentence.
