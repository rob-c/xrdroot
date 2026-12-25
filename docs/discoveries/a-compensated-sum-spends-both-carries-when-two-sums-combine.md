`KahanSum`'s `+=` and `-=` do **not** add the two carries. ROOT's `Math/Util.h` corrects
the right-hand sum by the carry of *both* sides and keeps only what the addition lost, so
the carries of the pair are spent rather than accumulated. `KahanSum(large) += KahanSum(1)`
answers sum `1e18`, carry `-1`; a second `+= KahanSum(1)` answers sum `1e18 + 2`, carry `0`,
which a "carries add" model gets wrong as `carry = -2`.

## The three lines ROOT writes

```cpp
// operator+= (Math/Util.h:296)
U corrected_arg_sum = other.Sum() - (fCarry[0] + other.Carry());
fSum[0] = fSum[0] + corrected_arg_sum;
fCarry[0] = (fSum[0] - this->Sum()) - corrected_arg_sum;   // Sum() reads the *new* fSum
```

`operator-=` is the same three lines with both signs flipped, which is why
`kahan.py` writes one `_combined(other, add)` with a `sign`. Reading it as
"sums with sums, carries with carries" - what the Python class did - passes
`Result()` and fails every carry assertion: ROOT's `KahanAddSubtractAssignTest`
(`BelowFloatPrecision`, `LargestLargeEnoughCarry`, `SmallestLargeEnoughCarry`,
`ABitTooSmallCarry`, `SubtractWithABitTooSmallCarry`, `XMinusXIsZero`,
`AddMinusXEqualsSubtractX`, `MultipleAccumulators`) is eight tests of exactly that.

## What else the header has that was missing

- **`Add(const Container_t&)`.** A `std::vector` has no arithmetic of its own, so
  `sum.Add(numbers)` was `vector - float`. The container overload walks `inputs[i]`;
  `Add(begin, end)` walks an iterator range; `Add(value)` is the compensated step.
- **`KahanSum(other)`** is the **copy constructor** - a sum is the exact match a `T`
  conversion never wins - and `KahanSum(T initialValue = T{})` is `explicit`. A
  translated `auto compare_sum {sum};` reaches the class as
  `KahanSum['double', 1](sum_)`, so the constructor copies when handed a sum instead of
  storing a sum inside a sum.
- **`operator-()`** negates both the sum and the carry.
- **there is no `operator*` and no `/`.** Their Python versions were an invention that
  would have hidden a real translation error, and ROOT's own tests never use them.
- **`Result()` is `Sum()`**, not `Sum() + Carry()`: the carry is already folded into the
  sum by the next compensation, and ROOT's `Result()` returns `Sum()` verbatim.

## A translated `+=` of an `auto`

`x += y` where `x` has no known type is written as `x = x + y`, so the plain
`operator+`/`operator-` also fold a bare number - the way `operator+=(T)`, which ROOT
does declare, folds it. That keeps `compare_sum += a_bit_too_small_carry` working
without pretending C++'s `KahanSum + double` exists.

## Where it shows

`gtest/math/mathcore/testKahan` went from 6 of 11 to 8 of 11. The three that remain
are `KahanTest.LegacySum`, `.Compensation` and `.VectorisableVsLegacy`, whose
`LegacyKahanSum` is a **class** template with `T fSum[N]` members: pycxx refuses a
member of the template parameter type by name, and only a whole class template
instantiation would write it. `KahanAddSubtractAssignTest` - the eight that test this
arithmetic - all pass.

```mermaid
flowchart LR
    A["self += other"] --> B["corrected = other.Sum - (self.Carry + other.Carry)"]
    B --> C["sum = self.Sum + corrected"]
    C --> D["carry = (sum - self.Sum) - corrected"]
    D --> E["the pair's carries are spent"]
    F["self += 2.0"] --> G["Add(2.0), the compensated step"]
```
