# A referenced object's split fBits word is followed by its process's index

`TObject::fBits` is the one integer member whose split-branch column is not a
column of plain integers. ROOT's `TStreamerInfo` gives `TObject::fBits` the
streamer type `kBits` (15), and the action `TStreamerInfoActions` runs for it
writes the word - and, when bit 4 (`kIsReferenced`) is set, because a `TRef`
points at the object - two more bytes: the index of the file's
`TProcessID` record for the process that numbered it
(`ConvertBasicType<BitsMarker>`'s write, `HandleReferencedTObject`'s read).
An unreferenced object's word takes four bytes; a referenced one's takes six.

The index is the file's own, not the session's: `TBuffer::WriteProcessID`
answers it, numbering the file's `ProcessID` records as it writes them. The
read folds the same index into the *object* rather than the bits:
`HandleReferencedTObject` resolves `buf.ReadProcessID(pidf)`, registers the
object in that process (`PutObjectWithID`), and folds the process's byte
onto the object's `fUniqueID` - the byte is the index plus
`xrdroot.interp.PID_OFFSET`, which is why a split `fUniqueID` column reads
back `0x1000009` where the file holds `9`, and why the write can take the
index straight back off that byte.

Two consequences a clone has to keep:

- **The clone carries the source's records at the source's own indices**
  (`_carried_records` in `pyroot/trees/copying.py`), before the file it
  writes numbers anything of its own - so the pidf its copied words name, and
  the fPID its copied `TRef` records name, still point at the same process.
  Without it, the session's own process takes index 0 and every copied index
  names another process: the clone's `TRef`s answer `(!NULL!)`
  (roottest/root/io/tree/test-rc).
- **The write builds the six-byte word where the objects are**, not where the
  numbers are packed: the two bytes are no number the leaf's type names, and
  only the layer that knows the processes can find the index
  (`_bits_word` in `pyroot/trees/objects.py`, `BitsRows` in `wcolumns.py`).

## How the gap was found

The kit wrote four-byte words for referenced objects too, so *its own*
reader - which correctly expects six - walked a 36-byte row of nine words as
eight words of garbage phase (`_bit_words`' mixed path), and the clone over
such a file died comparing column lengths (`zip() argument 2 is shorter than
argument 1`, roottest/root/io/tree/create-rc). The oracle's own file for the
same macro holds 54-byte rows: nine objects times six bytes, `struct.pack(">IH", 0x18, 0)`.
