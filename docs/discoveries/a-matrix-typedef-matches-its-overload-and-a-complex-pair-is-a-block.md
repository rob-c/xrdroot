ROOT's `TMatrixD` and `TMatrixF` are typedefs of `TMatrixT<double>` and `TMatrixT<float>`, while `ClassName()` reports the template instantiation; a translated overload spelled `TMatrixD`/`TMatrixF` must still match the matrix it names. And `TMatrixDEigen` orders eigenvalues by descending magnitude (positive imaginary part first) and writes a conjugate pair as a 2×2 real block, not two diagonal complex entries.

## Why the overload pick was wrong

`CompareTMatrix(TMatrixD, TMatrixD)` and its `TMatrixF` twin carry declared types the matrices' `ClassName()` never equals, so both calls fell back to the first candidate and the float matrix was checked against double tolerance. `pycxx` now also compares the `__cpp_aliases__` a class carries, and `matrices.py` gives `TMatrixT`/`TMatrixTF`/their symmetric forms their ROOT typedef names. Pinned by `test_a_matrix_typedef_names_its_own_matrix_in_an_overload_set`.

## What `TMatrixDEigen` returns

The 4×4 fixture of ROOT's `testMatrixT.cxx` has magnitudes ordering `1.000021…`, `0.975905…±0.218238…i`, `0.999968…`; `GetEigenValues()` puts the complex pair into `[[re, im], [-im, re]]`. `GetEigenValuesRe`/`Im` keep the vector form. Pinned by `test_a_complex_eigenpair_is_ordered_by_modulus_and_packed_as_a_two_by_two_block` against oracle numbers.
