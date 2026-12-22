# ROOT files used by the tests

Forty-five small ROOT files, taken unchanged from the [go-hep](https://github.com/go-hep/hep)
project's `groot/testdata`, and used here to check that `xrdclient.root` reads what
ROOT wrote. They are here rather than generated because the only honest test
of a reader is bytes somebody else's writer produced. The writer this library
grew later is gated on the same foreign bytes the other way round: what it
writes must round-trip the histograms and graphs read from these files, its
streamer descriptions must equal theirs member by member, and its LZ4
checksums must match ones ROOT itself computed (in `dirs-6.14.00.root`).
The layouts it writes trees with were harvested the same way — from
`small-flat-tree.root`, and from `leaves.root` for the three leaf classes no
6.08 donor here happens to contain — rather than typed out from the sources.

| File | What it is there for |
| --- | --- |
| `simple.root` | one tree, an int, a float and a string |
| `small-flat-tree.root` | every numeric width, fixed-size arrays and variable-length ones |
| `leaves.root` | the same again with the leaf classes at the edges, including the `Double32_t` and `Float16_t` packings |
| `padding.root` | branches holding several leaves each, where the entry record has holes in it |
| `tntuple.root` | a `TNtuple`, which is a tree with another record wrapped round it |
| `dirs-6.14.00.root` | nested directories, and a histogram filled without weights - by `FillRandom("gaus", 5)` from `gRandom` at its first seed - whose errors are the root of its counts |
| `embedded-std-vector.root` | a `std::vector` member split out of a C++ class, read as rows |
| `pod-advanced.root` | a branch written in two baskets, so that a range crossing the boundary is read from both |
| `std-map-split1.root` | an object split into sub-branches, five kinds of `std::map` among them |
| `std-containers-split00.root` | forty columns of every STL container ROOT will write, unsplit |
| `small-evnt-tree-fullsplit.root` | a C++ class split all the way down: members, arrays, slices, strings and vectors |
| `small-evnt-tree-nosplit.root` | the same class and the same hundred events written whole, one object per entry |
| `std-map-split0.root` | the same maps as `std-map-split1.root`, written whole rather than split |
| `tlv-split99.root` | a `TLorentzVector`, which inherits `TObject` and streams itself |
| `small-flat-tree.root-6.40.txt` | not a ROOT file: what ROOT 6.40.04's `TTree::Print()` and `Show(3)` print for `small-flat-tree.root`, captured from ROOT itself |
| `spectrum-transform-6.40.txt` | not a ROOT file: what ROOT 6.40.04's `TSpectrumTransform` writes for every transform, direction and degree, and its `FilterZonal` and `Enhance`, as hex floats from `printf("%a")` |
| `spectrum2-transform-6.40.txt` | the same for `TSpectrum2Transform` over a 4 by 8 spectrum |
| `spectrum-6.40.txt` | not a ROOT file: `TSpectrum` and `TSpectrum2` - background, smoothing, deconvolution, unfolding, peak searches - as ROOT 6.40.04 printed them (`%.17g`) for the spectra `tests/spectrumcases.py` builds |
| `tlv-split00.root` | the same ten of them in a `TBranchObject`, which names its class every entry |
| `tbase.root` | two classes deriving from one base, one of them redeclaring a member of it |
| `rvec.root` | forty-odd `ROOT::VecOps::RVec` branches, the vector an `RDataFrame` writes |
| `tdatime.root` | `TDatime`, in a key and in a branch, which streams itself and no record |
| `string-example.root` | a `std::string` standing on its own in a key |
| `std-bitset.root` | `std::bitset<8>`, on its own and in a vector |
| `g4-like.root` | a tree written by ROOT 4, whose baskets are inside the branch rather than out in the file |
| `stdvec-bool-fullsplit-6.10.08.root` | `std::vector<bool>`, which is a byte per element and not a bit |
| `graphs.root` | a graph, one with error bars and one whose bars differ each side |
| `tclonesarray-no-streamerbypass.root` | a `TClonesArray`, which names the one class it holds at the front |
| `tclonesarray-with-streamerbypass.root` | the same array written field by field, read back a field at a time |
| `gauss-h1.root` | one-dimensional histograms, evenly binned and with every edge written out |
| `gauss-h2.root` | two-dimensional histograms, for the order the bins are written in |
| `streamers.root` | objects held by pointer, arrays of them, and the class names written in front |
| `tconfidence-level.root` | a `TObjArray` member, a class of no members at all, and a `vector<pair<double,double>>` |
| `tformula.root` | `TF1`s of a formula and of C++ code, the ROOT 6.24 `TFormula` with its parameter names in a map, a `vector<TF1*>`, and a function's `fSave` samples |
| `tformula-v14.root` | the same functions written by ROOT 6.34, whose `TFormula` is version 14 and carries `fNumber` |
| `embedded-tbox.root` | a `TH1F` ROOT filled with `FillRandom("gaus", 5)` from `gRandom` at its first seed, with a `TBox` among its functions |
| `tgme.root` | a `TGraphMultiErrors` whose containers are written field by field, and a `TMultiGraph` fitted with `pol1`, whose `fSave` is ROOT's own evaluation of it |
| `th2poly_drawn.root` | two `TH2Poly` written by `th2poly_drawn.C`: one of plain bins with titled axes, one whose first bin is two polygons, with weights and limits |
| `chain.1.root`, `chain.2.root` | one tree of whole objects written as two files, read as one chain |
| `chain.flat.1.root`, `chain.flat.2.root` | thirty-five columns in two files of five entries, each value the negative of its entry across both |
| `join1.root`, `join2.root`, `join3.root` | three trees of ten entries each, read as friends of one another |
| `join4.root` | one tree of eleven entries and one sharing column names with the three above: a friend refused, and a name two friends share |
| `tefficiency.root` | `TEfficiency` in one, two and three dimensions, saved with ROOT's defaults |
| `tprofile.root` | a `TProfile` and a `TProfile2D`, whose bins are means |
| `tcanvas.root` | a `TCanvas` of one pad drawing a graph `"alp"`, saved undrawn: the canvas's own streamer, the option kept beside each primitive, and the donor of the `TPad` layout the crafted canvases are written with |
| `uproot-issue-227b.root` | a `TProfile3D`, and so a `TH3D`: the donor of the three-dimensional layouts |
| `object-branches-6.40.root` | five entries of every kind of object branch the writer writes - a `std::vector<float>`, a macro's class split with packed floats, a GenVector four-vector split and a vector of them split as a collection, a `TLorentzVector` with its `TObject` ignored, a `TH1F` and a `TH2F` whole, a `TClonesArray` of lines written member by member - made by ROOT 6.40.04 from `object_branches.C`, and the donor of the `TClonesArray`, `TLine` and GenVector layouts |
| `object_branches.C` | not a ROOT file: the macro ROOT ran to write `object-branches-6.40.root` |
| `vector-of-class-6.40.root` | a `std::vector` of a class a macro declares, both ways ROOT writes one - split, as a count leaf and a leaf per member, and whole, as one leaf of the container's own type whose entries hold every member's values across all the items; made by ROOT 6.40.04 from `vector_of_class.C`, and the donor of the member-wise container layout a file describes only the item class for |
| `vector_of_class.C` | not a ROOT file: the macro ROOT ran to write `vector-of-class-6.40.root` |
| `collection-keys-6.40.root` | seven standard containers written as a file's **keys** - a `vector<double>`, a `vector<int>`, an empty `vector<int>`, a `list<int>`, a `deque<int>`, a `set<int>` and a `map<string,int>` - whose payload is a count and then the items with no byte count or version; made by ROOT 6.40.04 from `collection_keys.C` |
| `collection_keys.C` | not a ROOT file: the macro ROOT ran to write `collection-keys-6.40.root` |
| `vector_of_class.h` | not a ROOT file: the class that macro writes, and the `#pragma link` lines `rootcling` needs before ROOT can branch a container of one |
| `sparse-6.40.root` | a `THnSparse` of each of the six content types over three axes - one with weights and one with a range on an axis - and a `THn` of each, filled with twenty points by ROOT 6.40.04 from `sparse_donor.C`: the donor of `THnBase`, `THnSparse`, `THnSparseArrayChunk`, the `THnT` classes and their `TNDArrayT`s, and of ROOT's bin numbers, rounding and sums the engine is held to |
| `sparse_donor.C` | not a ROOT file: the macro ROOT ran to write `sparse-6.40.root` |
| `foam-6.40.root` | a `TFoam` of six cells that ROOT 6.40.04 built, sampled five events from and wrote: its `TFoamCell`s in the loop `fNCells` counts, its `TFoamMaxwt`, the edge histograms and its `TRandom3` |
| `foam-unbuilt-6.40.root` | a `TFoam` ROOT 6.40.04 wrote before `Initialize`: settings and no arrays, which is what a foam written here is held to, to the byte |
| `foam_donor.C` | not a ROOT file: the macro ROOT ran to write the two foams |
| `foam_report.C`, `foam-report-6.40.txt` | not ROOT files: a macro that builds, samples and finalizes a foam, and what ROOT 6.40.04 printed for it |
| `vector-6.40.root` | a `TVectorD` of three elements, written by ROOT 6.40.04 with `TVectorD v(3); v[0] = 1.5; v[1] = 2.5; v[2] = -0.5; v.Write("v");` |
| `parallel-canvas-6.40.root` | a `TCanvas` of two pads written by ROOT 6.40.04 from `parallel_canvas.C`: parallel coordinates of a twelve-entry tree with a range on one axis in the first, a `TH3D` drawn `lego1` in the second - the donor of `TPad`, `TVirtualPad`, `TAttPad`, `TAttCanvas`, `TFrame`, `TWbox`, the `TParallelCoord` classes and `TEntryList` with its blocks |
| `parallel_canvas.C` | not a ROOT file: the macro ROOT ran to write `parallel-canvas-6.40.root` |
| `friends-6.40.root` | a tree with no branches, one filled with none, and a tree with four friends - one in its own file, two given by the name of theirs and one given as a tree - made by ROOT 6.40.04 from `friends_donor.C`: the donor of the `TFriendElement` layout and of how a tree's `fFriends` is streamed |
| `friends_donor.C` | not a ROOT file: the macro ROOT ran to write `friends-6.40.root` |
| `map-branches-6.40.root` | one branch of every associative container and complex sequence this kit writes, both ways ROOT writes one, made by ROOT 6.40.04 through the dictionary `map_branches.h` carries the commands for - the donor of the split map's branch fields and the whole column's member-wise head |
| `map_branches.C` | not a ROOT file: the macro ROOT ran to write `map-branches-6.40.root` |
| `map_branches.h` | not a ROOT file: the `#pragma link` lines `rootcling` needs before ROOT can branch a map or a sequence of complexes |
| `hf-example-6.40.root` | HistFactory's example input, made by ROOT 6.40.04's `makeExample.C`: `data`, `signal`, two backgrounds and a relative statistical error histogram, two bins each |
| `hf-measurement-6.40.root` | the `channel1` output file ROOT 6.40.04's `hf001_example.C` writes from it: the `meas` key - a `RooStats::HistFactory::Measurement` streamed with its nested classes, the donor of the measurement writer's bytes and checksums - beside the channel's histograms and the workspace |
| `hypotestinv-6.21.root` | ROOT 6.21's `roofit/roostats/test/testHypoTestInvResult_1.root`: one `RooStats::HypoTestInverterResult` of six scanned values, a `HypoTestResult` at each and the sampling distributions behind them - the layouts of RooStats' result classes, and the toys its expected limits are worked out from |
| `labels-6.40.root` | ROOT 6.40.04's `TH1D("lab")` of three bins with bins 1 and 3 named `A` and `C`: how an axis streams its `fLabels` - the named bins as `TObjString`s whose `fUniqueID` is the bin number, and no list at all for an axis nobody labelled |
| `hf-allkinds-6.40.root` | a measurement of every kind of piece - two channels, extra data, overall, histogram, shape and normalisation systematics and factors, statistical errors with and without a histogram, preprocess functions, Asimov datasets, parameter values and the four systematic maps - written whole by ROOT 6.40.04 with `WriteTObject`: how ROOT streams a base class, a string and a map inside a vector written member-wise |

No file here holds a `TEntryList`, `TEventList`, `THnSparse` or `THStack`,
or a tree that records its friends, and none can be made without ROOT. The tests for those make their files as they run: `tests/crafted.py`
writes the classes member by member from the layouts their C++ headers
declare, beside the description of ROOT's own classes `gauss-h1.root` carries,
and `test_root_friends.py` writes a tree and then its record again with a
`TFriendElement` list in it. Those check a layout is read faithfully, not that
the layout is ROOT's; nothing made that way is kept here. The same goes for
canvases: `tcanvas.root` is the only one here, a single pad, so
`tests/canvases.py` writes nested pads and the drawing classes - text,
lines, paves, stats boxes, legends, colours - from `tcanvas.root`'s `TPad`
and the members their headers declare, and `TCanvas` in the order its own
streamer writes it.

`cutg-selection-6.40.root` and `cutg-selection-6.40.json` are the one pair here
that a count was printed for rather than read out of: the tree - four thousand
entries of two floats on a grid of exact binary fractions, and a three-element
array beside them - was written by xrdroot, and ROOT 6.40.04 read *those bytes*
and printed the entry counts of fourteen selections naming one or two `TCutG`s,
its `Scan`, and the extremes of three leaves under an entry list. The tests hold
xrdroot to them, so a graphical cut's polygon is compared with ROOT's rather
than with a second copy of the same code; the tree is a fixture and the numbers
are ROOT's. The file also carries the one alias those cuts are written with, so
that a `VarX` spelled in an alias is counted the way ROOT counts it, and the one
cut written on a whole array (`SetVarX("vs")`), whose draw has a row per element
the polygon kept: 2960 rows over 1280 entries, as ROOT counted them.

`uproot-issue-227b.root` is the one exception to where these came from: ROOT
6.22 wrote it for uproot's issue 227, and it is taken unchanged from
[scikit-hep-testdata](https://github.com/scikit-hep/scikit-hep-testdata), the
only place a `TProfile3D` ROOT wrote was to be had.

`tefficiency.root` and `tprofile.root` were made by go-hep's
`riofs/gendata/gen-teff.go` and `gen-tprofile.go`, ROOT macros filling from
`gRandom` at its default seed; `tests/support.py` draws the same numbers, so
the tests fill the same histograms again and compare them with ROOT's bit for
bit.

go-hep is BSD-3-Clause; the licence is in `LICENSE.go-hep` next to these
files, and it is the whole of what is required to redistribute them.
scikit-hep-testdata is BSD-3-Clause too; its licence is in
`rntuple/LICENSE.scikit-hep-testdata`.

## Written by ROOT 6.40

`tclonesarray-split.root` and `tclonesarray-split-baskets.root` were written
by ROOT 6.40.04 from `tclonesarray_split.C`, the macro beside them, run
interpreted (`root -b -q tclonesarray_split.C`): a `TClonesArray` of a class
split into members, one of them a `Double32_t` with a range, one an array and
one a `TString`, and a branch `n` whose baskets ROOT was told, with
`TBranch::SetFile`, to write to the second file. They are here because no
file anywhere else in this corpus splits a collection of objects, which the
ALICE files ROOT's event-display tutorials download do throughout.

`split-objects-6.40.root` was written the same way from `split_objects.C`:
objects of classes the macro declares, split as `TTree::Branch` splits them -
two at split level 99 of a class on a base on `TObject`, holding a `TString`,
fixed arrays, object members with bases of their own and a `TClonesArray` of a
class with a base, a fixed array and a `TString`; and one at split level 2
holding a `TVector3` written whole and two `TClonesArray`s, the objects of one
naming objects of the other through a `TRefArray`, so their `fBits` carry the
index of the process that numbered them. `split-objects-6.40.txt` is what ROOT
printed meanwhile: `Show` of the first tree and `Print` of the second while
each was being filled. They are the donor of the split writer's branches
(`xrdroot.wsplit`) and of the `TRefArray` and `TProcessID` layouts.

`tail-basket.root` was written the same way from `tail_basket.C`: a branch
that flushed three baskets and was then written, with `WriteTObject` rather
than `TTree::Write`, while its fourth was still being filled, so that basket
is kept inside the branch record after the three out in the file - as ALICE's
ESD trees keep theirs. It is the only file here that holds a basket that way.

`tgeometry-small-6.40.root` and `tgeometry-small-6.40.png` were made by ROOT
6.40.04 from `mkgeom.C`, the macro beside them, run interpreted:
a `TGeometry` of the old geometry package holding one of each shape its
reader makes again - a box, both trapezoids, both general trapezoids, the
four tubes and a sphere - placed as a tree of `TNode`s, two of them turned by
a `TRotMatrix`, one hiding itself and showing its daughters, written to the
file and drawn into the picture. The file is the only one here written by a
class's own hand-made streamer rather than from its layout, and the picture
is what `xrdroot.pyroot` draws of the same tree pixel for pixel.
`oldgeom-6.40.root` is ROOT 6.40.04's `TGeometry` of every class of that package -
two kinds of material, three of matrix, all seventeen shapes, and nodes given a
matrix and not - written by `oldgeom.C` beside it. Both the macro run here and the
file read and written again must give every member of it back, to the last bit.
`tgeo-rootgeom-6.40.png` is ROOT 6.40.04's picture of its own tutorial
`visualisation/geom/rootgeom.C`, drawn in batch into a 700 by 500 canvas: the
`TGeo` wireframe in the pad's perspective the geometry painter is held to.

`uproot-issue-172.root` is from go-hep's `groot/testdata/uproot`, which took
it from scikit-hep-testdata: `RVec`s written by ROOT 6.20, whose type names an
`RAdoptAllocator`.

## ROOT's tutorials

The files under `tutorials/` are the ones ROOT's own tutorials ship beside
their macros, taken unchanged from ROOT's `tutorials` directory, or that they download. Each is
here because it once would not open, and each is a writer this corpus had
nothing else from.

| File | What it is there for |
| --- | --- |
| `mlpHiggs.root` | two trees ROOT 3.04 wrote, `TTree` version 9: doubles for counters and a weight, read by the file's own description of the class (`legacy/mlp`) |
| `stock.root` | ten trees ROOT 4.00 wrote, `TTree` version 11, compressed with the pre-2005 algorithm, an object split into members (`math/quadp`) |
| `gallery.root` | seven `TASImage`s, which stream themselves as PNGs (`gallery.root`, beside the tutorials) |
| `fitpanel_playback.root` | a `TRecorder` the file does not describe, read by its declaration, and the trees of GUI events it replays; downloaded by `math/fit/fitpanel_playback.C` |
| `brahms.root` | the BRAHMS detector as a `TGeoManager`, whose mixtures write a null `fNatoms` as a zero marker and nothing else; downloaded by `visualisation/geom/geomBrahms.C` from root.cern/files |

ROOT is LGPL-2.1-or-later; its licence notice and the text of the LGPL are
in `tutorials/LICENSE.root`.

## RNTuple

The twenty-three files under `rntuple/` are RNTuples ROOT wrote, taken
unchanged from go-hep's `groot/testdata/rntuple`, which took them in turn from
[scikit-hep-testdata](https://github.com/scikit-hep/scikit-hep-testdata); the
macros that made them are in that project's `dev/make-root/`, and the values
the tests assert are the ones those macros filled. The name of each ends in the
version of the binary format it was written to. Every one of them is also read
here field for field against uproot's reader, outside the suite, with no
differences but the shape of an empty struct.

| File | What it is there for |
| --- | --- |
| `test_int_float_rntuple_v1-0-0-0.root` | two numbers per entry, and the donor of the anchor's streamer information |
| `test_int_5e4_rntuple_v1-0-0-0.root` | fifty thousand entries in one page |
| `test_split_3e4_rntuple_v1-0-0-0.root` | the split encodings, signed and unsigned, and a vector |
| `test_1jag_int_float_rntuple_v1-0-0-0.root` | vectors whose length changes every entry |
| `test_bit_rntuple_v1-0-0-0.root` | booleans, a bit to an entry |
| `test_atomic_bitset_rntuple_v1-0-0-0.root` | a `std::atomic`, which wraps its value, and a `std::bitset<42>` |
| `test_float_types_rntuple_v1-0-0-0.root` | `Real32Trunc` at four widths and `Real32Quant` at seven |
| `test_nested_structs_rntuple_v1-0-0-0.root` | a struct in a struct in a struct, with a vector at the bottom |
| `test_class_inheritance_rntuple_v1-0-0-1.root` | classes with one base and with two, which RNTuple keeps as `:_0` and `:_1` |
| `test_int_vfloat_tlv_vtlv_rntuple_v1-0-0-0.root` | a record, and a vector of them |
| `test_stl_containers_rntuple_v1-0-0-0.root` | strings, vectors of vectors, arrays, tuples, pairs and variants, alone and in vectors |
| `test_emptystruct_invalidvar_rntuple_v1-0-0-0.root` | a struct with nothing in it, and a variant that holds nothing |
| `test_extension_columns_rntuple_v1-0-0-0.root` | fields added after 200 and 400 entries, in the footer's schema extension |
| `test_multiple_representations_rntuple_v1-0-0-0.root` | one field written as `Real32` and as `Real16`, a different one live per cluster |
| `test_index_multicluster_rntuple_v1-0-0-0.root` | vectors over three clusters, whose offsets restart in each |
| `test_multiple_cluster_groups_rntuple_v1-0-0-0.root` | twelve clusters in three groups, each with a page list of its own |
| `test_int_multicluster_rntuple_v1-0-0-0.root` | a hundred million entries in 191 pages, reached without reading them all |
| `ntpl001_staff_rntuple_v1-0-0-0.root` | ROOT's own staff tutorial: numbers and strings |
| `ntpl001_staff_rntuple_v1-0-1-0.root` | the same in the newer format, whose footer ends with a list of attribute sets |
| `rntviewer-testfile-uncomp-single-rntuple-v1-0-0-0.root` | written uncompressed, so in the plain encodings |
| `rntviewer-testfile-multiple-rntuples-v1-0-0-0.root` | two RNTuples in one file |
| `Run2012BC_DoubleMuParked_Muons_1000evts_rntuple_v1-0-0-0.root` | a thousand events of CMS dimuon data: projected fields over an untyped collection, and a cardinality |
| `cmsopendata2015_ttbar_19980_NANOAOD_RNTupleImporter_rntuple_v1-0-0-1.root` | a CMS NanoAOD of 969 fields, which is what an analysis is actually handed |

scikit-hep-testdata is BSD-3-Clause too; its licence is in
`rntuple/LICENSE.scikit-hep-testdata`.

## Arrays counted by a member, and histograms of polygons

`counted-members-6.40.root` is a tree of objects whose classes hold arrays counted by
another of their members, split as `TTree::Branch` splits them. ROOT 6.40.04 wrote it
from `counted_members.C`, which says how; `tests/test_pyroot_trees_counted_members.py` holds the split
writer's branches to it. `th2poly.root` has a `TH2Poly` and a `TProfile2Poly` ROOT
6.40.04 wrote, which `tests/test_pyroot_th2poly_file.py` reads.

## ROOT tutorial macros

`cint/` holds eight of ROOT's own tutorial macros, copied unchanged from ROOT
6.40.04's `tutorials/` (with the data file one of them reads), laid out under
the same directories. They are what `xrdroot.cint` is tested end to end on:
translated into Python and run against a small fake ROOT, because the only
honest test of a translator is C++ somebody else wrote. ROOT is LGPL-2.1; its
licence notice is `cint/LICENSE.root` and the licence itself
`cint/LGPL2_1.txt`.

| File | What it is there for |
| --- | --- |
| `math/permute.C` | `printf` of `char` arithmetic, `do`/`while`, a `for` whose step is a `printf`, references bound to array elements |
| `math/ChebyshevPol.C` | `TF1`s built in a loop, `TString::Format`, a ternary giving a `TString` |
| `math/Legendre.C` | an array of pointers to `TF1`, each built with `new` |
| `hist/hist000_TH1_first.C` | a `std::unique_ptr<TFile>`, a histogram on the stack, a range-for over a `std::array` |
| `hist/hist001_TH1_fillrandom.C` | a histogram filled by `FillRandom`, written with `WriteObject(&h, ...)` |
| `visualisation/graphs/gr001_simple.C` | arrays filled in a loop, `sin`, `std::ifstream` read with `>>` |
| `visualisation/graphs/data_basic.txt` | the numbers `gr001_simple.C` reads |
| `visualisation/geom/rootgeom.C` | a `TGeo` geometry of boxes, tube segments and a `TGeoArb8`, placed by translations, GEANT3 rotations and `TGeoCombiTrans`, drawn - run against the real `xrdroot.pyroot`, whose picture of it is held to ROOT's `tgeo-rootgeom-6.40.png` |
| `lego2z-root-6.40.png` | ROOT 6.40.04's own `LEGO2Z` of a 10x10 histogram of `1 + 0.5x + 0.25y` at 700x500: the three-dimensional floor `tests/test_canvas_lego_against_root.py` holds xrdroot to (SSIM 0.815 measured, pixel equality not yet) |


## Nested vector baskets

CERN ROOT 6.40.04 wrote `nested-vectors-6.40.root` with a compiled rootcling
dictionary for `struct TwoInts { int a, b; };` and its vector types. The tree
`t` has one entry and three branches at split level zero. `vv` holds
`{{1,2},{3,4}}`, `vvv` holds `{{{1,2},{3,4}},{{5,6},{7,8}}}` and `vvti`
holds a vector containing one vector of two `TwoInts` records, `{1,2}` and
`{3,4}`. The tests compare the uncompressed basket payloads byte for byte.

## Split four-vectors

CERN ROOT 6.40.04 wrote `lorentz-clones-6.40.root` with a tree `t` and
a split `TClonesArray("TLorentzVector")` branch `ca`. The single entry
holds two vectors with components `(1,2,3,42.42)` and `(4,5,6,84.84)`.
The tests compare all five uncompressed baskets, including the embedded
`TVector3` records.

`streamed-event-6.40.root` was produced by ROOT 6.40.04 using
`roottest/root/ntuple/streamerfield/write_event.cxx` and the dictionary
generated from `Event_v2.hxx` and `Event_v2_LinkDef.h`. The version 3
reader checks the dynamic class of the owned object, a changed member
order, a new default and a read rule on the base class.
