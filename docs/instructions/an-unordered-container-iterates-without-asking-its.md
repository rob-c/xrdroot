# An unordered container iterates without asking its elements to order themselves

`std::set<T>` promises element order, so its iteration is sorted and C++ refuses to compile
one whose `T` has no `operator<` — a `std::set<std::vector<TH1F>>` is not a C++ type, because
`TH1F` has no `<`. `std::unordered_set<T>` promises nothing about order, and the very same
element kind *is* a C++ type there: its iteration may not ask for a `<` at all. ROOT's own
`cpp11Containers` test relies on exactly that — `unordered_set<vector<TH1F>>` iterated so its
elements can be copied out and sorted *by the names of the histograms inside them*.

The kit's unordered spellings keep the sorted iteration they always had when the elements
order themselves — a number, a string, a `TObject`-derived class all carry a `<` — and fall
back to the order their own hash table keeps when they do not, which is the only order left
that C++ would accept. The question is asked of the element's kind once: a `<` is one any
class in the kind's MRO before `object` wrote. An `RVec` stays unorderable in both worlds,
because its `==` answers the elementwise array NumPy makes of two, not a predicate a hash or
a sort can agree with.

The elements of a hashed container must also *hash*, which C++ gets from the test's own
`std::hash` specialisation and the kit supplies generically: each container hashes the same
read its `==` compares — a sequence its items' own hashes, a pair its two members, a map its
pairs without an order, a set its elements — so two containers `==` says are equal always
hash the same. That law is all a Python `set` needs to hold them, and it is what lets
`unordered_set<vector<TH1F>>` be built from a braced list at all.
