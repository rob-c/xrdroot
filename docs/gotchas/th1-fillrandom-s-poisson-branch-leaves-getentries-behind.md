---
title: "TH1::FillRandom's Poisson branch leaves GetEntries behind"
kind: "gotcha"
summary: "FillRandom from a histogram adds the Poisson counts and the entries it adds to fSumw2, but a removal leaves fEntries alone: at seed 42 ROOT prints GetEntries 993.04865938430987 for a thousand entries."
tags: [fillrandom, th1, statistics, root-oracle, random]
created: "2026-11-28T17:48:33.144Z"
updated: "2026-11-28T17:48:33.144Z"
---
`TH1::FillRandom(TH1*, n)` fills one entry at a time with `TH1::GetRandom` until *more than* ten a bin are asked for; past that every bin takes a `Poisson` count of mean its share times `n`, and single entries are then added - or taken away from a bin that has one - until the total is exactly `n`. An addition raises the bin content and its sum of squares; a removal lowers only the bin content. Neither touches `fEntries`, which stays the sum of the Poisson counts - so `GetEntries()` reports what the counts came to, not `n`.

## What the oracle prints

Five source bins of 10, 20, 30, 40 and 50 over `(0, 1)`, `gRandom->SetSeed(42)`, `h.Sumw2()`, `h.FillRandom(&src, 1000)`:

| what | ROOT 6.40.04 |
|---|---|
| `GetBinContent(1..5)` | 62, 141, 210, 268, 319 |
| sums of squares | 64, 142, 210, 270, 321 |
| `GetEntries()` | **993.04865938430987** |
| `GetBinError(1..5)` | 8, 11.916375287812984, 14.491376746189438, 16.431676725154983, 17.916472867168917 |

At seed 2 the counts come to 956, so 44 entries are *added*: bin contents and sums of squares are then equal (65, 150, 216, 269, 300) and `GetEntries()` is exactly 1000. The rule that fits both runs is the one above - a removal is the only step that leaves the square and `fEntries` behind.

```mermaid
flowchart TD
    A["FillRandom(src, n)"] --> B{"n > 10 * bins ?"}
    B -- no --> C["n draws with GetRandom"]
    B -- yes --> D["a Poisson count per bin: content and square rise"]
    D --> E{"total against n"}
    E -- short --> F["draw and add: content and square rise"]
    E -- over --> G["draw and remove: content falls, square and fEntries stay"]
```

## Why it matters in this repository

`src/xrdroot/fillrandom.py`'s `from_parent` reproduces the quirk on purpose (`squares += counts`, `np.add.at(squares, extra, 1.0)`, `entries` left as the counts' sum), and `tests/test_fillrandom_engine.py` asserts 993.04865938430987 rather than 1000. "Fixing" `GetEntries` to say 1000 would diverge from ROOT.

## The rest of the branch, measured

`GetMean` and `GetStdDev` *are* remade from the bins afterwards (0.6282 and 0.24674837385482384 for the seed-42 fill). The threshold is strictly more than ten a bin: 50 entries over five bins is still one draw at a time, 51 is a Poisson count.

## A name ROOT does not know

`TH1::FillRandom(const char* name)` asks `gROOT->GetFunction(name)`; when that answers nothing ROOT prints `Unknown function: x*x` and leaves the histogram **empty** (measured on 6.40.04). xrdroot reads such a name as a formula over the axis instead - a deliberate divergence, queued in `TODO.md`.
