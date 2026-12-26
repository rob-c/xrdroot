# A threaded object starts with 64 slots and maps Python thread objects

`ROOT::TThreadedObject<T>` starts with `fgMaxSlots` (64) slots, or with the count `ROOT::TNumSlots{n}` names, and creates each slot's object lazily. `GetAtSlot`, `SetAtSlot`, `GetAtSlotUnchecked` and `GetAtSlotRaw` read or replace a slot by index; an out-of-range `GetAtSlot` or `SetAtSlot` prints ROOT's warning and does nothing.

## What it needs

- `ROOT.TNumSlots(fVal)` is a struct whose `fVal` is the slot count, and `TThreadedObject<T>::fgMaxSlots` is reachable both as `ROOT.TThreadedObject.fgMaxSlots[T]` and through a constructed `TThreadedObject[T]`.
- `Get()` grows the slot list by one when a new thread asks and all slots are already mapped; `GetNSlots()` counts them.
- The thread map is keyed by the Python `threading.current_thread()` object, not `threading.get_ident()`: fast workers may finish before the next starts and the OS reuses the ID, collapsing four distinct workers into one slot. ROOT's `GrowSlots` test expects the fourth worker to grow the list from three slots to four.
- An arithmetic `T` such as `int` holds a `Cell`, so `*tto.Get() = 1` and `*tto.Merge(sum_ints)` use the same dereference and store rules as any other pointer; `Merge(mergeFunction)` passes the first slot and the list of all slots to the function and returns the first slot.
