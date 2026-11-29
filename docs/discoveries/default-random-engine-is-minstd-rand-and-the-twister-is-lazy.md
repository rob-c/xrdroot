---
title: "`default_random_engine` is `minstd_rand`, and the twister is lazy"
kind: "discovery"
summary: "libc++'s `default_random_engine` is `minstd_rand` (48271), and `mt19937` must twist lazily or it diverges at draw 625; both were wrong here, and distributions are libc++'s own algorithms, not `g() % range`."
tags: [random, cppstd, libc, mt19937, distributions]
created: "2026-11-27T00:11:04.334Z"
updated: "2026-11-27T00:11:04.334Z"
---
`std::default_random_engine` is **`minstd_rand`** in libc++ (the 48271 linear congruential), not `minstd_rand0` (16807) — and `mt19937` must be twisted **one word at a time**, as libc++'s `operator()` does, or the numbers diverge from the 625th draw on. Those two were wrong here, and both are the kind of wrong a short test cannot see.

```text
default_random_engine   libc++: typedef minstd_rand      first word 48271
                        minstd_rand0                       first word 16807
mt19937                 block twist: right for 624 draws, wrong from #625
                        lazy twist (libc++): right everywhere
```

## Where it bites

- `std::shuffle` with no engine draws its swaps from `default_random_engine`, so a wrong engine reorders every shuffled vector differently from ROOT's run.
- A block twist is a *different engine*: after the first 624 words, a word of a block reads words the same block has already replaced, so only libc++'s lazy order (twist `x[i]`, temper it, return it) is the same sequence. The standard's own check value is draw 10000 (`4123659995` from seed 5489) — a test that only checks the first few words passes on both.
- `mt19937_64` has its own parameters (312 words, shift 156, `0xB5026F5AA96619E9`, seeding constant `6364136223846793005`), and `ranlux48_base`'s 48-bit words are seeded from **two** 32-bit draws each, not one.
- Distributions are libc++'s algorithms, read from `<__random/*distribution.h>`: `uniform_int_distribution` through `__independent_bits_engine` (not `g() % range`), Marsaglia–Tsang's gamma with libc++'s draw order, Poisson's two branches at a mean of ten, and `student_t` drawing the normal **before** the gamma. `tests/cppstd/test_cppstd_pure_random_engines.py` pins each against clang++'s numbers, one engine seeded 42, three draws.
- `uniform_int_distribution`'s piece engine computes the engine's range **in the engine's own width**, so a 32-bit engine's `2**32` is 0 (the whole word) there. Miss that overflow and a range like `(0, 2**31)` loops forever.
