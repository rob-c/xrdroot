# ROOT accepts an old checksum as a legacy one, and then says nothing

A file ROOT 5.34 wrote records a class's checksum by an algorithm ROOT 6 corrected, so the number beside the elements is not the one `TStreamerInfo::GetCheckSum` derives from those same elements. `TClass::MatchLegacyCheckSum` treats such a number as matching the class in memory, and the member-wise read actions are then built in silence. A file ROOT 6 wrote ties the number the elements describe, and a class whose version survived a layout change is reported there.

## How the gate is written

`interp._older_checksum(name, on_file, mine)` recomputes `pyrootfile.wclasses.checksum` from the file's **own** elements and answers true when it does not give the file's own recorded number. `interp._divergence`'s report then says nothing, while `reconcile` still answers the in-memory layout, so the record is still read member-wise and the `TBufferFile::CheckByteCount` line that follows is untouched.

The measurement that pinned it: `mixedBase_53410_v1.root` records legacy numbers for `ParticleImpl`, `ParticleImplVec`, `GenParticle`, `CompositeRefCandidateT`, `TTree`, `TNamed`, `TAttLine`, `TAttFill`, `TAttMarker`, `TBranchElement`, `TBranch`, `TLeafElement`, `TLeaf` and `TLimit`, while `Particle`, `Holder`, `LeafCandidate` and `TObject` match. Every ROOT 6 file in the corpus reproduces its own numbers, except `TSeqCollection`, whose recomputation this kit gets wrong for a class that declares one base and no members — a separate open question that the gate never reaches, because a class only in ROOT's libraries is never a class this kit reads an object of.

```mermaid
flowchart LR
    A[file layout at our version] --> B{checksum(name, elements)<br/>== the file's own number?}
    B -- yes --> C[ROOT 6 wrote it: report the divergence]
    B -- no --> D[ROOT 5 wrote it: MatchLegacyCheckSum, say nothing]
```

## What it closed

`roottest/root/meta/evolution/mixedBase_53410_v1` and `_v2` now match their `.ref` byte for byte, and `mixedBase_merge1` keeps its block, which is what its own reference has.
