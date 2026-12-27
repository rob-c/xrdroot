ROOT 6.40 keeps the version-5 formula compiler, and old macros reach it as `ROOT::v5::TFormula` - translated code asks for `ROOT.v5.TFormula`. The modern `ROOT.TFormula` refuses a string literal with `FormulaError: '"' ... is not part of any formula TFormula reads`, so `src/xrdroot/pyroot/core/v5formula.py` supplies a separate legacy class. Numeric legacy formulas are delegated to the modern `TFormula`; string formulas are rewritten from their Python-shaped AST, with `strstr` as a numeric containment test and `==`/`!=` on literals.

## Where it shows

A legacy formula's `GetNdim()` is at least one for a plain constant or string, and counts variables `x`, `y`, `z`, `t` as dimensions 1 to 4. A compile error resets its dimension to 0. `"text" + 2` prints `Error in <ROOT::v5::TFormula::Compile>: "+" requires two numerical operands.` and evaluates to the numeric operand, while `"text" * 2` evaluates to 0. `ROOT.v5` is exported from `pyroot/core/rootns.py`.

## How to tell it worked

`tests/test_pyroot_v5formula.py` covers every line and branch of `v5formula.py`. Replaying `roottest/root/hist/formula/runstring.C` and `roottest/root/treeformula/parse/testString.C` matches their `.ref` files through `refdiff.custom_diff_merged`.
