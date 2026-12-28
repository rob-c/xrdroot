# `ROOT::Math::Random` is indexed by its engine

`ROOT::Math::Random<Engine>` is a template, so xrdroot spells it `ROOT.Math.Random["Engine"]` rather than a bare class. The spellings the math tests use (`MersenneTwisterEngine`, the `MixMaxEngine<...>` family and `GSLRngMT`) map onto the generators `xrdroot.random` already carries, keeping each engine's default seed (`4357` for `TRandom3`, `1` for the MixMax engines) and delegating every draw.

## What this fixes

- `ROOT.Math.Random["MersenneTwisterEngine"](seed)` draws the same uniform and Gaussian sequence as `xrdroot.random.TRandom3(seed)`.
- `ROOT.Math.Random["MixMaxEngine<256, 2>"](seed)` draws the same sequence as `EngineRandom("MixMax256_2", seed)`, and `["GSLRngMT"]` uses `TRandom3`.
- `operator()` is the next uniform draw and `LogNormal(zeta, sigma)` is `exp(Gaus(zeta, sigma))`.
- Naming the template without an engine, or an engine xrdroot does not carry, raises `UnsupportedFeatureError` with the alternatives.
