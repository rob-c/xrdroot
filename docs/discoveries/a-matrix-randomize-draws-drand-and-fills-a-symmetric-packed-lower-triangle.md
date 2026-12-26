ROOT's `Randomize(alpha, beta, seed)` is a Park–Miller `Drand` stream, not the `gRandom` or `TRandom::Rndm` stream. The seed is taken by reference and the method draws exactly `GetNoElements()` values in storage order. `TMatrixTBase::Randomize` returns the matrix, while `TVectorT::Randomize` returns nothing.

## The layout details

For `TMatrixDSym`, ROOT stores only the packed lower triangle, so `Randomize` consumes `n(n+1)/2` draws in row-major packed order and mirrors them; xrdroot's full symmetric array is filled from that packed order. `TMatrixF` rounds every step to `Float_t` (`Element scale`, `Element shift`, and each stored value), while `TMatrixD` and `TVectorD` stay in `Double_t`. A zero seed draws `alpha` and leaves the seed zero; a negative seed follows ROOT's single `+p` correction even when the result stays negative.

## Where it lives

`src/xrdroot/pyroot/vectors.py` holds `_drand` and `_drawn`; `TVectorD.Randomize` and `TMatrixT.Randomize` call them, and `src/xrdroot/pycint/dialect.py` registers `("Randomize", 3): (2,)` so a translated macro's `seed` is a cell written back. Pinned by `tests/test_pyroot_linalg_matrixkinds.py`, `tests/test_cint_calls.py`, and ROOT's `test/stressFit.cxx`.
