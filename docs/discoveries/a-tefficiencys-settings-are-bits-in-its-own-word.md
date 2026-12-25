# A TEfficiency's settings are bits in its own saved word

`TEfficiency` keeps the four things that change how its numbers are read — the posterior's
mode, the shortest interval, a prior per bin, weighted counts — in the object's own `fBits`,
at bits 15 to 18, and every `GetEfficiency` and `GetEfficiencyError*` reads them from there.
A wrapper that stores such a setting anywhere else sets nothing: the interval is unchanged
and the answer to "is this set" is unchanged with it.

## What ROOT does

`TEfficiency.h` in 6.40 declares the five bits and the four setters:

| Bit | Name | Set by |
|---|---|---|
| `BIT(14)` | `kIsBayesian` | `SetStatisticOption` with a Bayesian method |
| `BIT(15)` | `kPosteriorMode` | `SetPosteriorMode(on)`, `SetPosteriorAverage(!on)` |
| `BIT(16)` | `kShortestInterval` | `SetShortestInterval(on)`, `SetCentralInterval(!on)` |
| `BIT(17)` | `kUseBinPrior` | `SetBetaBinParameters(bin, alpha, beta)` |
| `BIT(18)` | `kUseWeights` | `SetUseWeightedEvents(on)`, and a weighted fill |

`SetPosteriorMode(on)` sets **two** bits at once — `SetBit(kPosteriorMode, on)` followed by
`SetShortestInterval(on)` — so asking for the mode also asks for the shortest interval, and
the only way back to a central interval is `SetCentralInterval()` or
`SetShortestInterval(false)`.

The four `Uses*` answers are not the bits alone. Each also asks `kIsBayesian`, so
`SetPosteriorMode()` under `kFCP` leaves `UsesPosteriorMode()` false: a frequentist method
has no posterior to quote a mode of. `UsesPosteriorAverage()` and `UsesCentralInterval()` are
the negations of the other two, so they answer true for every frequentist object.

## What this costs a wrapper

The engine kept the same bit numbers, and its interval and value code already branched on
them, so the ROOT-facing half only had to write the word both sides read. Two stores exist:
the wrapper's own `_bits` (what `TObject::TestBit` answers from) and the engine's
`members["TNamed"]["fBits"]` (what the intervals read). Writing one and not the other gives
an object that says it quotes the posterior's mode while returning the posterior's mean.

`kShortestInterval` is the one setting this reader cannot honour: ROOT finds the shortest
Bayesian interval by inverting the Beta quantile over a scan of the level, and the engine
refuses it by name rather than quoting the central interval instead. That refusal is the
correct behaviour — silently answering the central interval would report a number ROOT never
gives.
