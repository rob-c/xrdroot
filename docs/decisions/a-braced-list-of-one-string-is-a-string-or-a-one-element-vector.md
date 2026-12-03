A braced list of one string in a C++ call is ambiguous in a way the translator cannot resolve: `Sum<double>({"x"})` initialises a `std::string` from it, while `Filter(cut, {"m"})` initialises a `std::vector<std::string>` of one. Guessing either way breaks the other, and both spellings are in ROOT's own tutorials. It has been tried three times; the correct fix needs the callee's parameter types, which the translator does not have.

## The two cases, both real

| C++ | what `{"x"}` is | what it must be in Python |
|---|---|---|
| `dd.Sum<double>({"x"})` (df022_useKahan.C) | `std::string` | the string `'x'` |
| `df.Filter(cut, {"m"})` (tests, ROOT's docs) | `std::vector<std::string>` | a list of one name |

## What was tried

1. **Iteration 28** — the frame accepting a one-name list. Reverted: `Sum(["x"])` from *Python* must
   still be refused, because a Python list is not a C++ `std::string`, and
   `test_ways_of_making_a_frame_that_are_not_are_refused` pins that.
2. **Iteration 44** — the translator emitting the string itself when a braced list holds exactly
   one string (`emit_expr._init_list`). It fixed df022's refusal and BROKE
   `Filter(cut, {"m"})`: pyroot reads a bare second argument as a filter's *name*, so the lambda's
   own body was re-parsed as the cut and the frame reported "Filter reads 'low', 'high'".
   Reverted the same hour.

## What would actually settle it

The parameter's type at the call site. The translator would need a signature for the callee -
`RDataFrame::Sum(std::string)`, `RDataFrame::Filter(..., std::vector<std::string>)` - from the
dialect, the way `OUT_PARAMETERS` already supplies reference parameters. Until then the list stays
a list, and df022's `Sum<double>({"x"})` is refused with a sentence that says so.
