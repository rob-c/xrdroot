# Minuit2's warnings travel one level, and the relay reads them off standard output

ROOT's tests read Minuit2's own diagnostics. `hist/testTFractionFitter` wraps its fit
in a `CheckDiagsRAII` that requires seven warnings - `DavidonErrorUpdator`,
`VariableMetricBuilder`'s four, `MnPosDef`'s two - and the fit fails without them
even when every number it answers is ROOT's. Getting them there took three pieces,
and the shape of each was decided by reading how ROOT itself prints:

1. **`MnPrint::Impl` in ROOT's build calls `::Warning("Minuit2", ...)`** - the message
   system, which writes `Warning in <Minuit2>: <text>` on standard error. The
   `<text>` is the *class that made the message* followed by its parts, because
   `MnPrint` streams its prefix first and `StreamArgs` puts a space before each
   argument: `VariableMetricBuilder Matrix not pos.def, gdel = 0.00143622 > 0`.
2. **The engine prints the same line on standard output** as `W <where> <text>`,
   gated by one class attribute - `pyminuit2.MnPrint.global_level`, warnings being
   level one. Nothing is printed at the zero a session starts in.
3. **`xrdroot.fit.minuit`'s relay** (`minuit_messages`) raises that level for the
   length of a fit, collects standard output, and rewrites each `W` line into ROOT's
   own `Warning in <Minuit2>: ...` on standard error - which is what
   `CheckDiagsRAII` reads.

The piece that was missing until 2026-12 was not the relay but the level: the
`pyminuit.core` facade answered `MnPrint` with a *stub of its own*, so the relay
raised a level nobody read and the engine stayed quiet. **A print level must be one
object from the engine to the wrapper** - `pyminuit.core.MnPrint` *is*
`pyminuit2.MnPrint` now, which is the whole of that fix.

## Two porting traps the messages exposed

- **`DavidonErrorUpdator`'s `delgam < 0` block warns and CONTINUES.** Only
  `delgam == 0` and `gvg <= 0` return the matrix unchanged; a negative `delgam` is
  said aloud and the rank-two update runs anyway - which is why a descent that runs
  through this warning is bit for bit the one that never printed it, and why porting
  the block with an early return (the natural reading of a guard) would have moved
  every trace after it.
- **The builder asks `gdel > 0`, not `gdel <= 0`.** The two spellings agree on every
  number and disagree on NaN, and the library's spelling lets a not-a-number slope
  fall through to the line search - where the EDM built from a NaN gradient is what
  stops the fit, with its own message. A port written the "safe" way around ends
  such a fit one branch earlier and prints nothing.

## Where the seven come from

The fraction fit produces all seven in one descent, because its kinked likelihood
walks through every state the builder has a word for - a not-positive-definite
metric, a `MnPosDef` mend of two diagonals, a line search with nothing to find, and
an EDM above what was asked when the calls ran out. The messages are transcribed
from the `.cxx` files, and the fit that produces them is the same one whose every
function call round 195 proved bit for bit - so the warnings fire at the same
points of the same descent, which is why the test passes.

The engine's own tests pin each message at its kernel (`tests/test_pyminuit2_printing.py`):
a linear function for the states a zero Hessian walks into, a saddle for `MnPosDef`'s
per-element report and the call limit, and direct kernel calls for the states no
small fit reaches - a NaN region, a matrix the mend cannot fix (which the library's
own comment calls defensive), and the machine-accuracy verdict, where a stalled EDM
below the last bit of a huge function value is *not* a failure.
