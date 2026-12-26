A `TList` option belongs to the link, not to the object: `Add(obj, opt)` leaves the object's own name alone, and the option is what ROOT writes in `TBufferJSON`'s `opt` array.

## Links and options

ROOT adds an object without an option as a plain `TObjLink` and with any option - the empty string included - as a `TObjOptLink`. `TList.Add` records `None` for a plain add and the option string otherwise, `FirstLink`/`LastLink`/`Next`/`Prev` hand back the matching link class per entry, and a link reached through `Find` keeps the same distinction. `TBufferJSON` writes `null` or the quoted option for each entry, and reading a collection's `opt` array restores `Add` for `null` and `link(item, option)` for a string; a JSON without an `opt` array reads plain links.

The other collections' `Add(obj, opt)` overloads ignore the option word too (`TObjArray` and `THashTable` discard it in their headers), so no collection renames the object it adds. The old code renamed the added object through a shared `_named_by` helper and stored `TList` options in a dict shadowed by an instance attribute; `TObjOptLink` was also still a plumbing stub, so the real class could never appear.
