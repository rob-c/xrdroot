# A profile local leaves the directory only with a guard

A translated C++ local of a ROOT histogram class runs `_destruct`, which calls
`Booked.SetDirectory(None)`, only when its class name appears in the ROOT
dialect's `guards` frozenset. `TProfile`, `TProfile2D` and `TProfile3D` were
missing from that set, so their locals stayed in `gDirectory` after the block
ended. ROOT's own `hist/hist/test/test_TProfile.cxx`
`TProfile.Chi2TestWithWrongErrors` re-books a `sameDistr` profile, and
`ROOT::TestSupport::CheckDiagsRAII` then reports the unexpected
`Warning in <TROOT::Append>: Replacing existing TH1: sameDistr (Potential memory leak).`

## What to do

- Add a new ROOT histogram or profile class to `guards` in
  `src/xrdroot/pycint/dialect.py` when translated locals must be removed from
  their directory at scope exit.
- List each profile dimension separately: `TProfile` does not cover
  `TProfile2D` or `TProfile3D`.
