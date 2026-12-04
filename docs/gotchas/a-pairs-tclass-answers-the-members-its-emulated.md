# A pair's TClass answers the members its emulated description gives it, and the missing two draws shift every later number

`TClass("pair<int,double>")` answered *no* data members — no `[mem]` lines in a dump, and
nothing for a generator to fill. The generator of `datamodelevolution` walks
`GetListOfDataMembers()` and draws one random number per basic member, so the pair drew
**zero** where ROOT drew two (`first` an `Integer(30)+1`, `second` an `Rndm()`), and every
number after it — the size of the next `vector<double>`, every element of it, the whole rest
of the file — came out shifted against the `.ref`. A dump that matches to the byte and then
stops matching is a *stream* divergence: count the draws the missing members should have
made before suspecting the values.

The fix is the description ROOT's own dictionary gives a pair: `first` and `second` under
their argument spellings (`_pair_fields` off the name, from `wdeclared.parse_type`), and the
offsets from the one table both sides of a member offset read — `Pair._cxx_offsets_` on the
class every pair value is (`first` at 0, `second` at 8, as a `pair<int,double>` is laid out;
the number is a *key* shared with `byte_offset`, which reads the member by name, not a width
any spelling computes). The plain `cppstd.objects.Pair` and the made
`cppstd.containers._Pair` both carry it — a pair value is of either class depending on
whether it stands alone or inside a container.

Two more answers the same test needed, both oracle-measured on `TClass`:

- `GetBaseClass(own name)` answers the class itself — a class is-a itself
  (`TNamed->GetBaseClass("TNamed")` is a class on the 6.40 oracle) — which is what
  `getConcreteClasses`'s walk over the classes that may fill a pointer of a type finds: the
  type among them. Answering `None` shrank the walk's modulo (`genInt(cls.size()+1)`) and
  the *same* draw picked a different class.
- `GetActualClass` of a declared instance answers the class the object really is — the
  `ClassB` in a `ClassA*` is a `ClassB` to the dumper — not the class it was asked of.
