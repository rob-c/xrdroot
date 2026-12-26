A directory's `GetSeekDir()` and `GetSeekParent()` answer from the key that names it and the record that names its immediate parent; a nested directory's parent is its parent directory's key seek, as ROOT 6.40 writes it.

## Writing and reading the pair

`WritableDirectory` keeps its own key seek and its immediate parent's record seek, but `_make_subdirectory` passed the file's seek instead of `self._seek`, so every nested directory named the file as its parent. `TDirectoryFile._seeks()` returns the writable pair while writing and scans the mother's keys for the matching key's `seek_key`/`seek_pdir` when reading; `GetSeekDir()` and `GetSeekParent()` answer `0` when no writer or key is at hand.

A `TMemFile`'s top key is class `TMemFile` with the file's name and an empty title, not a `TFile` key labelled `"<file>"`; `create()` takes `classname` so the memory file's writer labels its own key correctly. The old 6.14 fixture stored the file's own seek as a nested directory's parent; ROOT 6.40 stores the immediate parent's key seek, so the layout test checks that relation rather than the old number.
