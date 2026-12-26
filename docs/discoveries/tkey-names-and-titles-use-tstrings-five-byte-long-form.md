A ROOT key's class, name and title are `TString`s: past 254 bytes a string is written as `0xFF` followed by a big-endian four-byte length, and both `TKey`'s `fKeylen` and the top-directory offset must count those five prefix bytes.

## Writing and walking long keys

`WBuffer.string` already had the long form, but `_keylen` counted one byte per string and `_checked` refused anything over 254 bytes. `_text_size` now gives the real size and `_checked` allows up to the signed 16-bit `fKeylen` limit. `TFile::WalkTKeys` reads keys byte by byte, so its `_key_strings` must decode that four-byte length as big-endian too; its `begin()` returns an iterator that supports C++'s `++it`, `it->field` and Python iteration.
