# A RANLUX++ draw is a residue converted back to limbs

`ROOT::Math`'s `RanluxppEngine` and its compatibility engines are one 576-bit linear congruence modulo `2**576 - 2**240 + 1`, held as nine 64-bit limbs and a carry bit. ROOT's own `math/mathcore/test/RanluxppEngine.cxx` pins 220 draws across 22 cases, and reproducing them means reproducing the limb conversion, every luxury and width, and five distinct seeding routines. The arithmetic belongs in `pyrandom`'s `Ranluxpp`, with xrdroot exporting it as `xrdroot.random.Ranluxpp` and wrapping the sixteen classes under `ROOT::Math`.

## What to do

A draw takes 48 (or 24) bits from the current limb state; advancing a block multiplies the residue by `A**luxury` modulo `m` and converts the residue back to limbs and carry, with a synthetic correction term so the high limbs carry correctly. `skip(n)` settles any buffered draws before advancing blocks and the leftover bits. The standard engines add an extra parameter `u`: `kMaxPos` is `9 * 64` when `u` is zero, else `u * width`, with `StdRanlux24` using `u = 23` and `StdRanlux48` `u = 11`.

The seedings differ in width and stream: GSL masks its seed to 32 bits (zero becoming one), Lüscher makes four interleaved states from one bit stream, and the C++ standard path is an LCG (`a = 40014, m = 2147483563`). In the 48-bit standard path the first LCG state must keep all its bits; masking it with `0xFFFFFF` silently breaks every `StdRanlux48` expectation. ROOT's `TRandomEngine` only declares `Rndm()` and a virtual destructor, so xrdroot's base class is the whole interface.

```mermaid
flowchart LR
    Seed[64-bit seed] --> Seeder
    Seeder --> Limbs[nine limbs + carry]
    Limbs --> Draw[draw width bits]
    Draw -->|block spent| Advance[multiply residue by A**luxury mod m]
    Advance --> Limbs
```

`tests/test_pyroot_ranluxpp.py` runs every ROOT case directly and runs a compact GoogleTest source through `xrdroot run`, where the translator resolves each of the sixteen class names.
