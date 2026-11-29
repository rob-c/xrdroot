# A container written as a file's key is its length and then its items - and nothing else

`TFile::WriteObject(&v, "vecint")` of a `std::vector<int>` puts a key in the file with an
**empty title**, the class `vector<int>`, and the bytes

```
00 00 00 03 | 00 00 00 00 00 00 00 0a 00 00 00 14
count = 3   | the three items, 0, 10 and 20
```

That is a count and then the items - **no byte count and no version word**, which an *entry* of a
**branch** of the same container carries (`interp._whole_container`'s
`40 00 00 30 | 40 0a | 00 00 | <checksum> | <count>`). Reading a key with the branch's layout
therefore desynchronises on the first item, and writing one with it writes sixteen bytes ROOT does
not.

Measured on ROOT 6.40.04 (`tests/data/collection_keys.C`, and the file it writes is
`tests/data/collection-keys-6.40.root`):

| container | key's class | payload |
|---|---|---|
| `std::vector<double>` of 1.5, 2.5 | `vector<double>` | `00000002` then two doubles |
| `std::vector<int>` of 7 | `vector<int>` | `00000001 00000007` |
| an empty `std::vector<int>` | `vector<int>` | `00000000` |
| `std::list<int>` of -1, -2 | `list<int>` | `00000002 ffffffff fffffffe` |
| `std::deque<int>` of 3 | `deque<int>` | `00000001 00000003` |
| `std::set<int>` of 4 then 2 | `set<int>` | `00000002 00000002 00000004` - **sorted** |
| `std::map<std::string,int>` of `k`→9 | `map<string,int>` | `00000001 01 6b 00000009` |

A `std::string` item is a **one-byte length** and then its characters, and a number is its own width
big-endian. A `std::set` is written in its **sorted** order, not the order it was filled.

**A container of anything else is not writable without a dictionary.** ROOT refuses
`WriteObject` of a `std::vector<std::pair<int,double> >` outright - *"an instance of an stl
collection and does not have a compiled CollectionProxy"* - and the roottest supplies one
(`libgen-build`) when it wants a `list<complex<double>>` written. So a reader may refuse such a key
by name, and this kit's writer does, in a full sentence, rather than crashing on `GetTitle`.

```mermaid
graph LR
    A[WriteObject &v named] --> B{is a standard container?}
    B -- no --> C[the object's own path: GetTitle, ClassName, streamer]
    B -- yes --> D{are the items numbers or strings?}
    D -- yes --> E[key: empty title, class = the container's own name, payload = count + items]
    D -- no --> F[UnsupportedFeatureError naming the collection and what to do instead]
```

## Rerun

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q tests/test_root_collection_keys.py
~/.local/root-oracle/bin/root -l -b -q tests/data/collection_keys.C   # remakes the fixture
```
