---
title: "A gaus fill's byte counts only match ROOT when the axis edge and the error function are fused"
kind: "gotcha"
summary: "ROOT's own build fuses `fXmin + (bin-1)*width` and Cephes's Horner steps; without the same fusion a filled TH1F's statistics doubles differ in the last bits and every compressed record's size with them."
tags: [fillrandom, contraction, fma, streamer-info, tree202, oracle]
created: "2026-12-06T14:35:13.572Z"
updated: "2026-12-06T14:35:13.572Z"
---
`TH1::FillRandom` does not draw from a function: it integrates it over every bin of the histogram's axis and places each `Rndm()` on the straight line across the bin it lands in, so a fill's running sums are only ROOT's own if both the bin edges and the integral's error function are computed ROOT's way. On a machine whose C++ compiler contracts (arm64 clang), ROOT's `TAxis::GetBinLowEdge` computes `fXmin + (bin-1)*width` as one fused multiply-add, and Cephes's `erf`/`erfc` — what `ROOT::Math::gaussian_cdf` is, and so `AnalyticalIntegral` for `gaus` — contracts every Horner step. Python's plain `a*b + c` rounds twice, which leaves `fTsumwx` differing from ROOT's in the last bits.

```text
FillRandom("gaus", n)
  bin edges      fXmin + (bin-1)*width   ← one fused multiply-add in ROOT's build
  bin integrals  sqrt(2*pi)*(cdf(b)-cdf(a)); cdf = 0.5*(1+erf(z))  ← fused Horner steps
  running sums   fTsumw, fTsumwx, ...    ← differ in the last bits if either is not fused
```

## Why it matters beyond one histogram

A written `TH1F` key carries those statistics doubles, and a deflate-compressed record's size moves by a byte or two when one of them does. Ten thousand such keys (`io/tree/tree202_benchmarks.C`'s `billw1`) came out 134 bytes from ROOT's file with plain sums and 2 bytes with fused ones — the difference between an honest DIFF and a PASS. `xrdroot.cppstd.contraction` is the seam: `fmuladd` follows `CONTRACTS` (`platform.machine()` in arm64/aarch64), so a machine that does not fuse keeps the plain sums, which is what ROOT computes there.

## How to check it

`tests/test_fillrandom_contraction.py` compares `bin_edges` and `analytic.erf` against an explicitly fused and an explicitly plain Horner, and (skipped where nothing fuses) pins the oracle's own numbers: `TH1F("h","h",1000,-3,3)`, `gRandom` seed 1, 50000 draws from `gaus` → `fTsumw` 50000, mean 4.693837001438147e-05, `GetStdDev` 0.9852804585928453; plain sums give mean 4.6938370013999702e-05. Do not read ROOT's headers to decide which function it calls: `ROOT::Math::erf` is `::erf` or Cephes depending on `USE_CEPHES`. Measure the oracle's own printout instead.
