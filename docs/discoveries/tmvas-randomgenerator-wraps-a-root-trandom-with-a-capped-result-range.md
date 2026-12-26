# TMVA's RandomGenerator wraps a ROOT TRandom with a capped result range

`TMVA::RandomGenerator<TRandomLike, UIntType, max_val>` adapts a ROOT `TRandom` class to the standard library's random-engine interface: `min()` and `max()` bound the result, `seed()` restarts it, `discard(n)` advances by `n` draws and `operator()()` returns `fRandom.Integer(max())`. The C++ test uses it with `TRandom1`, `TRandom2`, `TRandom3`, `TRandomMixMax`, `TRandomMixMax17` and `TRandomMixMax256`.

## What it needs

- `ROOT.TMVA.RandomGenerator` is a subscriptable wrapper: one template argument names the generator (`"TRandom3"`), the optional second its integer type and the optional third its `max_val`. A narrow integer type truncates `max_val` the way C++'s non-type template argument converts (for `unsigned int`, `kMaxUInt << 2` becomes `4294967292`).
- `ROOT.kMaxUInt` is `2**32 - 1`, as `RtypesCore.h` defines it; scripts use it in the third template argument.
- `discard(n)` calls `Rndm()` `n` times, because each `Integer(max())` draw consumes one `Rndm()`; the discard test compares the following draws with a generator stepped by `operator()()`.
