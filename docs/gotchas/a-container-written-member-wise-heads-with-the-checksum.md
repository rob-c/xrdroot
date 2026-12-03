# A container written member-wise heads with the checksum of the class its items are

`TBufferFile::WriteVersionMemberWise` writes the version of the content class with the
member-wise bit, and for a class that has no class version of its own - a `std::pair`, a
`std::complex`, a macro's class - it writes a **zero** where the version would be and
then the **checksum of that class**, because that checksum is what the reader looks the
class up by:

```cpp
if (version <= 0) {
   if (cl->GetClassVersion() != 0) {
      UInt_t checksum = 0;
      frombuf(this->fBufCur, &checksum);
      TStreamerInfo *vinfo = (TStreamerInfo*)cl->FindStreamerInfo(checksum);
```

This kit's pair column once wrote a one where the zero is - "the pair carries a version
of its own" - and the 6.40 oracle would read such a branch of `vector<pair<int,double>>`
and not a branch of `map<int,double>`: the version it could not match left it reading the
count from the wrong place. The oracle reads its own files the checksum way, and its own
head carries `0xc2f43e1a`, which is exactly the checksum of `pair<int,double>` the kit's
`wclasses.checksum` computes from the pair's two members - so the head is now written
that way, and the class the items are of is described in the file too, because
`FindStreamerInfo` searches the file's own records.

The one pair whose checksum the oracle computes differently is `pair<Long64_t,double>`:
190822226 against this kit's 2320983866 from the same members, by a rule over the
members libc++'s pair has that has not been reproduced. Both readers read by the
checksum being the *same* in the head and in the file's record - which one computation
of the members makes it - so the kit's value is written in both places and both read.

*Found while landing the branch of a map, round 201; the oracle's `SetBranchAddress` of an
STL branch is broken in its own interpreted mode for either file, which is why the
verification goes through `TTreeReaderValue`.*
