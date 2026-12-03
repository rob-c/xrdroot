# A tree reader value hands back the container it was declared for

ROOT types `TTreeReaderValue<T>::Get` by the template argument, so what a reader hands a
macro is the container the macro named — a `TTreeReaderValue<std::list<double>>` hands
out a `list<double>` — and an overload set picking by C++ type, ROOT's own `IsSame`
among them, finds the list it was called with. Ask the declared type before the
branch's own classname: this writer's branch records spell a sequence's leaf the
`vector` way whatever the container is, so a reader that asked the branch first would
hand a `vector<double>` to a macro that declared a list, and the macro's `list`
overload would never be picked.

The same rule dresses what the branch already made: a leaf that says `vector<double>`
hands a value already dressed as one, and the reader rebuilds it as the declared
container from its items — the declared type wins, the branch's spelling is the
fallback, and a reader named for no container of this session keeps the value itself.
