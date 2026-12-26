`TBufferJSON::ToJSON(..., kStoreInfNaN)` writes a `Float_t` infinity or NaN as the strings `"inff"`, `"-inff"` and `"nanf"`; `FromJSON` must accept those strings for a float member as the numbers they name, while a `Float64` uses `"inf"`, `"-inf"` and `"nan"`.

## The reader side of the flag

`_converted_number` casts the JSON value with `member.kind(...)`, and NumPy's `np.float32("inff")` raises rather than accepting ROOT's C++ float-literal spelling. `_number_value` maps the six strings ROOT writes - both widths and both signs, plus NaN - to `math.inf`, `-math.inf` and `math.nan`, and leaves ordinary numbers and strings alone; a compressed `$arr` of floats uses the same mapping element by element.
