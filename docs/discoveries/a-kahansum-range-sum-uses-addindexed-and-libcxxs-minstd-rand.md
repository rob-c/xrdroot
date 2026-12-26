ROOT's `KahanSum::Add` over an iterator or container walks with a running index and calls `AddIndexed(value, index)` (`Math/Util.h:250`), even though this implementation keeps one accumulator. Making `testKahan.cxx` agree also needed libc++'s `std::default_random_engine`: it is `minstd_rand` (`48271 * x mod 2**31-1`, not libstdc++'s `minstd_rand0` with `16807`), and `generate_canonical` divides by the engine's own span `max() - min() + 1` after subtracting `min()` from each word rather than by `2**32`.

## What follows for the wrapper

- `KahanSum.AddIndexed(input, index)` exists and is the entry point `Add` uses for ranges and containers; `pycxx v2.11.48` carries the libc++ engine and canonical-span changes plus iterator `deref`/`__value_copy__` fixes.
- `KahanSum` is in the dialect's `TEMPLATES`, so a translated `KahanSum<double, 4>::Accumulate(...)` puts the arguments on the class subscript: `ROOT.Math.KahanSum['double', 4].Accumulate(...)`.
- With the oracle-pinned sequence (seed 12345 draws `595905495`; `uniform_real_distribution(0., 1.)` gives `0.7255846763628813`), `testKahan.cxx` passes all 11 cases.
