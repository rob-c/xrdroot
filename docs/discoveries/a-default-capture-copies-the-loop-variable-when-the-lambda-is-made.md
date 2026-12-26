A C++ lambda written `[=]` copies an outer local at the moment the lambda is made. A translated lambda closed over Python's loop variable instead, so every closure in a loop read its final value; ROOT's `TBufferMerger` test, which starts four threads from a loop capturing `i` by value, filled the same tree range repeatedly.

## The fix

`pycxx`'s lambda emitter now walks the body for referenced names when a `[=]` capture is present and binds each outer local or parameter as a Python default argument, snapshotting the value at creation. Explicit `[&x]`/`[x]` captures keep their existing handling. Pinned by `test_a_default_capture_holds_a_loop_variable_from_when_the_lambda_was_made` in pycxx v2.11.46 and `test_a_default_capture_holds_a_loop_variables_value` in xrdroot.

## The symptom

`TBufferMerger.CheckTreeFillResults` expected `523776` but read `654848`: loop values `0, 2, 3, 3` were captured instead of `0, 1, 2, 3`.
