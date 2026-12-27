# A process-wide mutable default must be read from its module at call time

`extending.DEFAULT_BUFFER` is a one-element list that `TH1::SetDefaultBufferSize` changes
and that `histgrowth`, `hists` and `Extending` read. `histgrowth` imported the list at
module import; when a test monkeypatched `extending.DEFAULT_BUFFER` before `histgrowth` was
first imported, that module kept the stale list and a later `SetDefaultBufferSize` changed
a different object from the one `GetDefaultBufferSize` read.

## What to do

- Import `DEFAULT_BUFFER` inside `set_default_buffer`, so the call reads the list the
  module holds now.
- The autouse `_fresh_histogram_buffer` conftest fixture resets the default to a thousand
  at both ends of every test, since ROOT's buffer size is process-wide session state.
