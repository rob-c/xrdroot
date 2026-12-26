ROOT writes a `std::array<T,N>` under the class name `array<T,N>` with one member `__elems_` of length N, and xrdroot now writes the same record and reads the array the requested pointer names.
## Writing the record

`payload_of` recognises an xrdroot `std::array` class by its `_is_std_array` flag and builds a `Catalogue` holding a synthetic `Declaration('array<T,N>', 1, foreign=True, fields=(Field('__elems_', T, '', (N,)),))`; `plain_value` converts the elements through `_plain`, so an array of `TObject *` produces `Record`s and the payload matches ROOT byte for byte. A numeric array follows the same route.

## Reading it back

`interp._key_container` must not treat `array<T,N>` as a `vector<T>` (the container factory answers one for both): ROOT's record begins with a byte count and checksum, not a container count. The key is read as a record of its class, and `requested_object` rebuilds it through `_asked_std_array`, which restores the element pointer's star from the record's own `_classname` (the translated `Cell` ctype loses it) and fills a `std.array` instance with `converted`.
