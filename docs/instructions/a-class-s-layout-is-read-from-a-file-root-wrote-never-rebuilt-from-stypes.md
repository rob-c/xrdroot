---
title: "A class's layout is read from a file ROOT wrote, never rebuilt from stypes"
kind: "instruction"
summary: "Harvest a layout for the writer with pyrootfile's read_layouts on a donor ROOT wrote: it gives each element's class, room and extras. tools/harvest_infos lacks all three, and guessing them (300 as TStreamerArtificial) made files ROOT stopped reading."
tags: [streamer, writer, winfo, tfoam, donor]
created: "2026-11-28T16:26:26.891Z"
updated: "2026-12-10T04:10:00.000Z"
---
A layout in `pyrootfile.winfo.INFOS` is what the writer repeats in every file's
`StreamerInfo` record, and ROOT reads an object by the layout *the file* gives. So an
element that is wrong there is not a cosmetic fault: ROOT builds the class's description up
to the first element it cannot make, and reads every object of the class only that far.

`TFoam` was first harvested with `tools/harvest_infos`, which asks ROOT's
`TStreamerInfo` accessors and prints each element's `stype`, name, title and type name. It
does not print the element's own class, the room it takes, or what the subclass adds - and
those were filled in by rule: `300` as a `TStreamerArtificial`, a size of nought, a counter's
class guessed from the member's type. ROOT's own file says otherwise:

| member | guessed | what ROOT 6.40.04 wrote |
|---|---|---|
| `fCellsAct` | `TStreamerArtificial`, `300`, size 0, `(1,)` | `TStreamerSTL`, `500`, size 24, `(1, 4)` |
| `fPrimAcu` | `(2, 'fNoAct', 'double')`, size 0 | `(2, 'fNoAct', 'TFoam')`, size 8 |
| `fCells` | `(2, 'fNCells', 'int')`, size 0 | `(2, 'fNCells', 'TFoam')`, size 8 |

xrdroot read its own files back, because its reader goes by name and type. ROOT printed
`cannot create object of class TStreamerArtificial` and stopped at `fMaxWtRej`.

## Do this instead

Have ROOT write a donor, and read the layout out of the donor's own `StreamerInfo`:

```python
from pyrootfile import open_file

with open_file("foam-6.40.root") as donor:
    (checksum, version, elements), = donor.layouts()["TFoam"]
```

Each element is the tuple `INFOS` holds, whole. Put the donor and the macro that wrote it
in the engine's `tests/data`, and pin the table to it:

```python
assert donor.layouts()[name] == [INFOS[name]]
assert checksum(name, INFOS[name][2]) == INFOS[name][0]
```

That is a change to `rob-c/pyrootfile` and a new tag, pinned in `pyproject.toml`.

## Then prove the bytes, both ways

A layout says how a class is described, not what its streamer writes. Three things about
`TFoam` were only found by comparing bytes with a file ROOT wrote:

- a counted array (`double *fAlpha; //[fDim]`) is written behind one byte that says whether
  it is there, and that byte is nought for a null pointer **whatever the counter says** - a
  foam written before `Initialize` has a dimension and no arrays;
- a streamer loop (`TFoamCell **fCells; //[fNCells]`) is one record, version 10, holding the
  slots - and nothing at all when the array is null;
- the record round an STL member carries `TStreamerInfo`'s class version, which is 10 in
  ROOT 6.40 and was 9 in the ROOT that wrote `tformula.root` and `tgme.root`. The writer
  still gives 9 (`writer.STL_VERSION`), because those two donors' tests hold it to their
  bytes; moving it to 10 means donors of the same objects written by ROOT 6.40.

So a new class is done when a test writes it here and compares the key's payload with the
donor's, byte for byte (`handle.key(name).payload(handle._source)`), and when ROOT reads the
file xrdroot wrote without printing anything:

```bash
~/.local/root-oracle/bin/root -b -q -l -e 'TFile f("mine.root"); f.Get("FoamX")->Print();'
```

`tests/test_pyroot_foam.py` does the first for a foam that was never built, and names the
one byte that differs. Have ROOT read its own donor too before calling a complaint a
defect here: a foam never built is one ROOT cannot read back quietly even from the file
it wrote (`fNCells` is 50 and `fCells` a record of nothing), so the same fourteen lines
for the copy written here are ROOT's own behaviour, and a built foam is the one that must
read with nothing printed.
