ROOT's manager-lifetime gtest passes `std::memory_order_acquire` to `atomic::load`, `memory_order_release` to `store` and `memory_order_relaxed` to `fetch_add`. `std::memory_order` is an enumeration with six named enumerators, and each atomic access member takes an optional order argument after its value argument. Python's atomic operations run under a lock, which gives the strongest ordering C++ offers, so xrdroot accepts the order and does not weaken it.

## What xrdroot keeps
- `pycxx.std.threads.memory_order` is an `IntEnum`; `std` re-exports the six `memory_order_*` names.
- `atomic` and the host atomic type accept the optional order on `load`, `store` and `fetch_add`.
- `xrdroot.pycint.runtime.spinning.atomic.load` forwards the order to the translated atomic.
