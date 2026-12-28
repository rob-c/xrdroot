---
title: "root"
kind: "architecture"
summary: "`xrdroot` opens a ROOT file and reads its trees in Python — over `root://`, `https://`, WebDAV, `s3://` or a local path, with no ROOT and no C++ anywhere in the way."
tags: [architecture, docs]
created: "2026-11-23T14:08:15.000Z"
updated: "2026-11-23T14:08:15.000Z"
---
# ROOT files

`xrdroot` opens a ROOT file and reads its trees in Python — over `root://`,
`https://`, WebDAV, `s3://` or a local path, with no ROOT and no C++ anywhere
in the way. What it reads comes back as NumPy arrays, and
[goes on](#into-pandas-awkward-arrow-and-polars) to pandas, Awkward, Arrow,
Polars and `hist` in one call. It [writes new files](#writing) too, and
histograms and graphs [draw themselves](#drawing), onto matplotlib axes or into
plain characters. The functions fits are made with [evaluate](#functions) over whole
arrays. [`RDataFrame`](#rdataframe) is ROOT's declarative analysis over
all of it: lazy, in one pass, a batch of entries at a time.

```python
import xrdroot

with xrdroot.open_root("root://eos.example.org//store/events.root") as f:
    tree = f["Events"]
    print(len(tree), tree.keys())
    pt = tree["Muon_pt"].array(0, 10_000)
```

Nothing is downloaded. A tree is a set of *baskets* — compressed blocks of
consecutive entries, one branch at a time — and asking for entries 0 to 10 000
of one branch reads the baskets that hold them and nothing else. That is what
makes it reasonable to walk a hundred-gigabyte file from a laptop: the bytes
that cross the wire are the ones asked for.

## Opening

```python
xrdroot.open_root("/local/path/f.root")  # a path
xrdroot.open_root("davs://dav.example.org/store/f.root")  # any scheme this library speaks
xrdroot.open_root(open("f.root", "rb"))  # an open file, left open
```

A file is a mapping from name to object:

```python
f.keys()  # ['Events', 'metadata']
f.classnames()  # {'Events': 'TTree', 'metadata': 'TH1F'}
f.trees()  # ['Events']
f.tree()  # the only tree, or a KeyError naming the ones there are
f["dir/sub/Events"]  # directories nest, with a path
f["Events;1"]  # an older cycle, when a file kept several
```

`classnames()` is the first thing to try when something will not open: it says
what a name is without reading any of it.

A name that is not a tree is read too, when the file describes the class it
holds — which is the usual case for a C++ class somebody wrote, and for most of
ROOT's own kit as well:

```python
f["tlv"]  # {'TObject': {...}, 'fP': {'fX': 10.0, ...}, 'fE': 40.0}
f["FileSummaryRecord"]  # a std::string key is a str
f["written"]  # a TDatime is a datetime.datetime
f["h1d"]  # a histogram is a Histogram, and a graph a Graph
```

Objects held by pointer are followed, whether the class promises they are there
or writes the name of the class in front of them; a `TList`, `TObjArray`,
`TClonesArray` or `TArray` member is read the way it streams itself rather than
by the members it declares — a `TClonesArray` names the one class it holds at
the front, and a slot never filled comes back as `None` rather than shifting
the rest along; and a container of objects is read one object after another, or
a field at a time when it was written that way — every object's first member,
then every object's second — which is how ROOT writes a container of plain C++
objects and a `TClonesArray` asked to bypass its streamer. A `vector` of pairs
comes back as the list of tuples it is. A class
inside an entry that this reader cannot walk — one the file does not describe,
or one that streams itself some way of its own — comes back as the name of its
class, because the length written in front of it says how to step over it
without touching anything else.

The bytes have to account for themselves: a class that streams itself in some
way of its own leaves the object a different length than the layout says, and
that is refused by name rather than read into a plausible wrong answer.

## Histograms

A `TH1`, `TH2` or `TH3` of any bin type comes back as a `Histogram`: bins,
edges and what is in them, counted the way Python counts.

```python
h = f["h1d"]
h.name, h.title, h.shape  # ('h1d', 'h1d', (10,))
h.values()  # array([  6.6,  72.6, 543.4, ...])
h.errors()  # the same shape, from the sums of squared weights
h.variances(), h.counts()  # squared errors, and the effective number of fills
h.edges()  # 11 edges for 10 bins
h.axes[0].centers()  # where a point would be drawn
h.sum(), h.entries  # 11000.0, 10004.0
len(h), len(h.axes[0])  # 10, 10
```

`values()[0]` is the first bin of the axis, not the underflow. ROOT keeps two
extra bins per axis for what fell off each end, and `values(flow=True)` gives
them back at the ends where ROOT keeps them — so `sum(flow=True)` is everything
that was ever filled and `sum()` is what landed on the axis.

Everything is a NumPy array shaped the way the axes are, x first:
`values()[ix, iy]` is the bin ROOT calls `GetBinContent(ix+1, iy+1)`, and a
three-dimensional one takes a third index.

A histogram filled with weights keeps the sum of their squares, and that is
where `errors()` comes from; one filled without them keeps no such sum, and
then the error on a count of *n* is its square root, which is what ROOT itself
would give. An unevenly binned axis keeps every edge and those are given back
exactly; an evenly binned one keeps none, and they are worked out from the ends.

Every member the histogram was written with is still there under `h.members`,
under the name of the class that declared it, so nothing is hidden by being
tidied away.

A `Histogram` speaks the plotting protocol that `hist`, `boost-histogram` and
`mplhep` share — `kind`, `values()`, `variances()`, `counts()` and `axes`, each
axis a sequence of `(low, high)` bins — so any of those takes one as it stands,
and two methods hand it over outright:

```python
import mplhep

mplhep.histplot(f["h1d"])  # drawn straight from the file
f["h1d"].to_hist()  # a hist.Hist, with Weight storage when it was weighted
values, edges = f["h1d"].to_numpy()  # as numpy.histogram would give them
f["h1d"].density()  # divided by bin width and total, integrating to one
```

A histogram writes its bins out as a text table, and every other name a ROOT file:

```python
h.SaveAs("bins.csv")  # or .tsv, a tab between the columns, or .txt, a space
h.SaveAs("bins.tsv", "title")  # a header line naming the four columns
h.SaveAs("bins.C")  # the macro that remakes it, which running draws it again
```

The lines are per **cell**, so a histogram of 100 bins writes 102 of them - the underflow and
overflow cells at the two ends - each the cell's low and high edge, its content and, only when
the histogram keeps squared weights to answer one with, its error. `title` writes the header
with the file's own delimiter and names the y axis where that axis has a title. A `.C` or `.cc`
name is the macro `TH1::SavePrimitive` writes, which is ROOT's own text line for line - the
constructor, a `SetBinContent` per non-empty cell, the entries, the look ROOT's defaults leave
out, and a `Draw` - and any other name is the ROOT file every `TObject::SaveAs` writes.

### Profiles

A `TProfile`, `TProfile2D` or `TProfile3D` comes back as a `Profile`, which is
a `Histogram` whose bins hold the mean of something rather than a count. The
file keeps no means: it keeps the sum of `w*y` per bin, the sum of `w*y*y`,
and the sum of the weights, and a profile read as a plain histogram would plot
the first of those and be wrong without looking wrong. So `values()` divides
them out:

```python
p = f["p1d"]
p.kind  # 'MEAN', in the plotting protocol's words
p.values()  # the mean in each bin, zero in an empty one
p.bin_entries()  # the sum of the weights in each - GetBinEntries
p.counts()  # the effective number of entries, (sum w)**2 / sum w**2
p.errors()  # the error on each mean, by the profile's own error option
p.errors(error_mode="s")  # or another: '', 's', 'i' or 'g', as SetErrorOption
p.spread()  # the standard deviation of what went into each bin
p.to_hist()  # a hist.Hist of Mean storage, WeightedMean when it was weighted
```

The error is ROOT's `GetBinError`, whichever of the four the profile was saved
with (`p.error_mode`): the error on the mean, the spread, the spread with a
floor of `1/sqrt(12)` for identical integers, or one over the root of the
weights. `variances()` is its square. `sum()` and `density()` refuse, since
a sum of means is not a thing; `sums()` has what the file stored.
`p.add(other, c)` is `TProfile::Add`: every sum `other` keeps, `c` times its
sums of `w*y` and `|c|` times the rest, so `p.add(other)` is the two merged -
what `hadd` and a macro doing its work by hand both rely on. Only a profile
binned alike is added; the rest of a histogram's arithmetic is refused.

### Efficiencies

A `TEfficiency` comes back as an `Efficiency`: the two histograms it was
filled into, and the efficiency and its confidence interval worked out from
them the way ROOT works them out — which is to say, not stored in the file at
all.

```python
eff = f["trigger"]
eff.passed, eff.total  # the two Histograms
eff.values()  # passed / total, zero where nothing was tried
eff.intervals()  # (low, high): by fStatisticOption, at fConfLevel
eff.intervals(level=0.95, method="wilson")
eff.errors()  # (below, above): the error bars, distance to each end
eff.method, eff.level  # ('clopper-pearson', 0.682689492137)
```

The methods are ROOT's: `clopper-pearson` (the default, and exact), `normal`,
`wilson`, `agresti-coull`, `feldman-cousins`, `mid-p`, and the Bayesian
`jeffreys`, `uniform` and `bayesian` — including the shortest Beta interval and
per-bin Beta priors and weight/posterior/interval bits stored in `TEfficiency`'s
status word. For a Bayesian method `values()` is the posterior's mean, or its
mode when the object says so. None of them can leave [0, 1], which is the
point: dividing two histograms and propagating their errors gives an interval
past one with no width at zero.

The Beta quantile the exact and Bayesian intervals need is worked out here in
plain Python, since SciPy is not a dependency; it agrees with gonum's to about
one part in 10^13.

### Sparse histograms

A `THnSparse` of any content type comes back as a `SparseHistogram`: its axes,
and the bins something fell into, since in ten dimensions the grid would not
fit in any machine.

```python
hn = f["hn"]
hn.axes, hn.shape  # one Axis per dimension, and their bin counts
hn.coordinates()  # one row per filled bin, a column per axis
hn.values(), hn.variances()  # what is in each, in the same order
hn.to_dense()  # the grid, for one small enough to have one
```

Coordinates count from zero the way a `Histogram` does, so `-1` is an
underflow and `len(axis)` an overflow. `to_dense(flow=True)` keeps the flow
bins, and a grid of more than ten million cells is refused.

`ROOT.THnSparseD` - and `C`, `S`, `I`, `L` and `F` - is ROOT's class over
that engine, and `ROOT.THnD` and its kin the dense `THn`, every cell kept.
Both fill, number and round their bins as ROOT 6.40 does: a sparse
histogram's bins in the order they were first filled, each content cast to
its array's type, the sums along each axis fused as ROOT's compiler fuses
them. A projection onto one, two or three axes is the `TH1D`, `TH2D` or
`TH3D` ROOT makes - its name, title, binning, entries and errors - and
`Write` puts either in a file as ROOT writes it.

```python
hs = ROOT.THnSparseD("hs", "title;x;y;z", 3, bins, xmin, xmax)
hs.Fill(x)  # or hs.Fill(x0, x1, x2[, w])
coord = array("int", 3)
hs.GetBinContent(i, coord)  # bin i's content, its coordinates into coord
hs.GetAxis(1).SetRange(2, 4)  # what a projection and an integral keep
h3 = hs.Projection(0, 1, 2)  # a TH3D; Projection(y, x) is a TH2D, y first
hn = hs.ProjectionND(2, dims)  # a THnSparseD of two of the axes
THnIter(hs, True).Next(coord)  # the bins in range, one at a time
hs.Divide(passed, every, 1.0, 1.0, "B")  # also Add, RebinnedAdd, Multiply, Merge and Scale
```

A `TH2Poly` and a `TKDTreeBinning` are there too, for bins that are not a
grid: a poly's bins are the polygons a program adds, and a k-d binning is
the leaves of ROOT's own tree over a data set, each leaf a box and the count of
the points in it - the two together are ROOT's data-driven binning with no empty
bin. The bins are the tree's leaves, so `GetNBins` answers the tree and can
exceed the number asked for: the bucket is `size // bins`, and 50 points over
7 bins make eight leaves.

```python
poly = TH2Poly("pt", "pt", 0.0, 200.0, 0.0, 5.0)
poly.AddBin(0.0, 0.0, 10.0, 5.0)  # x1, y1, x2, y2 - or a TGraph's polygon
poly.GetNumberOfBins(), poly.GetNcells()  # the bins, then the nine regions
poly.GetXaxis().GetNbins()  # 100: the grid it is drawn on, not its bins
poly.FindBin(5.0, 2.0)  # the bin there, or the region it fell in: -1 to -9
poly.SetFloat()  # a bin added outside the axes widens them, as ROOT's float bins do

bins = TKDTreeBinning(points.size, 2, points, 1000)
bins.GetBinContent(0)  # the points of that leaf
bins.GetBinsMinEdges(), bins.GetBinsMaxEdges()  # each leaf's box
bins.GetBinMinDensity(), bins.GetBinMaxDensity()  # the emptiest and the densest
bins.SortBinsByDensity()  # by density, each box moving with its count
one_dim.SortOneDimBinEdges()  # one dimension is sorted along its axis instead
```

`THistRange` walks a histogram's bins the way ROOT's does - the global bin
numbers the axes' *current* ranges cover, x fastest, so `SetRange` narrows
what it visits; its four kinds are `TBinIterator`'s, `kHistRange` first.

## Building and filling histograms

A histogram is also something to fill and compute with, the way ROOT's `TH1`
is. Book one, fill it an array at a time, and ask it what ROOT would be asked:

```python
from xrdroot import Efficiency, Histogram, Profile

h = Histogram.book("pt", (100, 0.0, 200.0), title="p_{T};p_{T} [GeV];events")
h.fill(pt)  # arrays or numbers
h.fill(pt, weight=w)  # the sums of squares start at the first weight not one
h.mean(), h.std(), h.mean_error(), h.effective_entries
h.integral(), h.integral(1, 10, width=True), h.integral_error()

h2 = Histogram.book("map", (50, -2.5, 2.5), [0, 10, 20, 50, 100], kind="F")
h2.fill(eta, pt)
h2.projection_x(), h2.profile_x(), h2.rebin(5, 2)

p = Profile.book("pz", (100, -4, 4), value_range=(0, 20), error_option="s")
p.fill(px, pz)  # the coordinates, then the value averaged

eff = Efficiency.book("trigger", (20, 0, 100))
eff.fill(fired, pt)  # whether each entry passed, then where it is
```

| ROOT | xrdroot |
| --- | --- |
| `TH1D h("h", "t", 100, 0, 1)` | `Histogram.book("h", (100, 0, 1), title="t")` |
| `TH1F`, `TH1I`, `TH1S`, `TH1C` | `Histogram.book(..., kind="F")`, `"I"`, `"S"`, `"C"` |
| `TH1D h("h", "", n, xbins)` | `Histogram.book("h", xbins)` — edges as a list or array |
| `TH2D h("h", "", 10, 0, 1, 20, 0, 2)` | `Histogram.book("h", (10, 0, 1), (20, 0, 2))` |
| `TProfile p("p", "", 100, -4, 4, 0, 20, "s")` | `Profile.book("p", (100, -4, 4), value_range=(0, 20), error_option="s")` |
| `TEfficiency e("e", "", 20, 0, 100)` | `Efficiency.book("e", (20, 0, 100))` |
| `TEfficiency(passed, total)` | `Efficiency.from_histograms(passed, total)` |
| `h->Fill(x)`, `h->Fill(x, w)` | `h.fill(x)`, `h.fill(x, weight=w)` — arrays or numbers |
| `p->Fill(x, y, w)` | `p.fill(x, y, weight=w)` |
| `e->Fill(passed, x)`, `FillWeighted` | `e.fill(passed, x)`, `e.fill(passed, x, weight=w)` |
| `GetEntries`, `GetEffectiveEntries` | `h.entries`, `h.effective_entries` |
| `GetMean(1)`, `GetStdDev(2)` | `h.mean(0)`, `h.std(1)` — axes from zero |
| `GetMeanError`, `GetStdDevError` | `h.mean_error()`, `h.std_error()` |
| `GetSkewness`, `GetKurtosis` | `h.skewness()`, `h.kurtosis()`, and their `_error()`s |
| `Integral()`, `Integral(a, b, "width")` | `h.integral()`, `h.integral(a, b, width=True)` |
| `IntegralAndError` | `h.integral_error(...)` |
| `FindBin(x, y)`, `Interpolate(x)` | `h.find_bin(x, y)`, `h.interpolate(x)` — vectorised |
| `GetMaximum`, `GetMaximumBin` | `h.maximum()`, `h.argmax()` — an index into `values()` |
| `h->Add(h2)`, `h->Add(h2, c)` | `h.add(h2)`, `h.add(h2, c)`, or `h + h2`, `h - h2`, `h += h2` |
| `h->Scale(c)`, `h->Scale(c, "width")` | `h.scale(c)`, `h.scale(c, width=True)`, or `h * c`, `h / c` |
| `h->Multiply(h2)`, `h->Divide(h2)` | `h.multiply(h2)`, `h.divide(h2)`, or `h * h2`, `h / h2` |
| `h->Divide(pass, total, 1, 1, "B")` | `passed.divide(total, binomial=True)` |
| `h->Scale(1 / h->Integral())` | `h.normalized()`, `h.normalized(width=True)` for a density |
| `hadd`, `TH1::Merge` | `Histogram.merge([h1, h2, ...])`, `sum([h1, h2])`, `Profile.merge` |
| `h->Reset()`, `h->Clone("c")` | `h.reset()`, `h.copy("c")` |
| `h->Rebin(4)`, `h->Rebin(n, "", xbins)` | `h.rebin(4)`, `h.rebin(xbins)` |
| `h2->Rebin2D(2, 5)` | `h2.rebin(2, 5)` |
| `h2->ProjectionX("", 1, 5)` | `h2.projection_x(y_range=(1, 5))` |
| `h3->Project3D("yx")`, `Project3D("x")` | `h3.projection("xy")`, `h3.projection("x")` |
| `h2->ProfileX()`, `ProfileY()` | `h2.profile_x()`, `h2.profile_y()` |
| `TGraphErrors(h)`, `e->CreateGraph()` | `Graph.from_histogram(h)`, `Graph.from_histogram(e)` |
| `h->FillRandom("gaus", n)`, `FillRandom(f, n, rng)` | `h.fill_random("gaus", n)`, `h.fill_random(f, n, rng=rng)` |
| `h->FillRandom(h2, n)` | `h.fill_random(h2, n)` |
| `h->Fit("gaus")` and the rest | `h.fit("gaus")` — see [Fitting](#fitting) |

The numbers are ROOT's, to the bit: the suite runs go-hep's ROOT macros for
`tefficiency.root` and `tprofile.root` again, drawing `gRandom`'s very numbers,
and what comes out matches every bin, square of weights, running sum and entry
count ROOT wrote. That is because the bookkeeping is ROOT's. An entry off the
end of an axis goes to its flow bin — the upper edge of the last bin to the
overflow, and a NaN too, since ROOT's `FindBin` asks `!(x < xmax)` — and
counts towards `entries` but not towards the moments, which is ROOT's default
of leaving the flow out of the statistics. The mean and spread are made from
the running sums the fills added to, and only when those are gone — a
histogram whose bins were set by hand, or whose sums an operation rebuilt —
from the bin centres. Every running total is added in the order ROOT would
have met the entries, rather than pairwise as NumPy would. Integer storage
saturates at ROOT's limits and takes a weight's whole part, and a `TH1F` adds
in single precision.

Filling and ROOT's other in-place methods — `add`, `scale`, `multiply`,
`divide`, `reset` — change the histogram they are called on, as ROOT's do;
the operators, `copy`, `normalized`, `rebin` and the projections make a new
one. The members stay the whole of a histogram's state throughout: filling
changes the arrays and the sums they hold, so what is written is exactly what
was computed. The arithmetic propagates errors as ROOT does and refuses two
histograms binned differently, by name; it refuses profiles too, whose bins
are means — `Profile.merge` adds profiles up as `hadd` does. Rebinning onto
new edges refuses an edge the old axis does not have, since merging bins can
never split one. `projection("xy")` keeps the axes in the order named, which
is the reverse of ROOT's `Project3D` letters.

A range set on an axis - `h.axes[0].set_range(2, 4)`, ROOT's `TAxis::SetRange`,
which `h.axes[0].range` reads back - is kept to as ROOT keeps to it. The
running sums of the histogram are then those of the bins in range
(`TH1::GetStats`). A projection bins an axis it keeps over that axis's range
alone and fills nothing outside it (`original=True` keeps the whole axis,
ROOT's option `o`), and sums an axis over its range unless `ranges` names the
bins; `flow=(False, True)` leaves the underflow out of what is summed, ROOT's
`NUF`, and `errors=True` keeps the squared errors, its `e`. A label stays with
its bin when an axis is cut to a range - ROOT numbers the labels again from the
first, which misnames the bins.

### Comparing two histograms

ROOT's two tests of whether two histograms show the same thing are here as
ROOT's code has them, down to the order the sums are added in:

```python
data.chi2_test(mc, "UW")  # the p-value: a count against a weighted histogram
data.chi2_test(mc, "UW CHI2/NDF")  # or the chi-square over its degrees of freedom
found = data.chi2_test_full(mc, "UW")  # Chi2TestX: chi2, ndf, igood, p, residuals
data.kolmogorov_test(mc)  # the probability that the shapes agree
data.kolmogorov_test(mc, "M"), data.kolmogorov_test(mc, "UON")
xrdroot.stats.prob(chi2, ndf), xrdroot.stats.kolmogorov_prob(z)
```

| ROOT | xrdroot |
| --- | --- |
| `h1->Chi2Test(h2, "UU")` | `h1.chi2_test(h2)` — `"UU"`, `"UW"`, `"WW"`, `"NORM"`, `"UF"`, `"OF"`, `"P"` |
| `h1->Chi2Test(h2, "CHI2")`, `"CHI2/NDF"` | `h1.chi2_test(h2, "CHI2")`, `"CHI2/NDF"` |
| `h1->Chi2TestX(h2, chi2, ndf, igood, "UW", res)` | `h1.chi2_test_full(h2, "UW")` — a named tuple, `residuals` an array |
| `h1->KolmogorovTest(h2, "UON")` | `h1.kolmogorov_test(h2, "UON")` — `"U"`, `"O"`, `"N"`, `"M"`, `"D"`, `"X"` |
| `TMath::Prob(chi2, ndf)` | `xrdroot.stats.prob(chi2, ndf)` |
| `TMath::KolmogorovProb(z)` | `xrdroot.stats.kolmogorov_prob(z)` |
| `ROOT::Math::inc_gamma(a, x)`, `inc_gamma_c` | `xrdroot.stats.incomplete_gamma(a, x)`, `incomplete_gamma_c` |
| `TH1::SmoothArray(n, xx, ntimes)` | `xrdroot.stats.smooth_array(xx, ntimes)` |
| `TMath::KNNDensity(obs, queries, out, k, dmin)` | `ROOT.TMath.KNNDensity(obs, queries, out, k, dmin)` — `out` written through the span it is given |

The chi-square is Gagunashvili's, as ROOT's is: `"UU"` for two counts —
the default — `"UW"` for a count against a weighted histogram, the count
first, and `"WW"` for two weighted ones, with an option naming none of them
letting the histograms' own sums say which. A bin empty in both is skipped
and takes a degree of freedom with it; where the weighted comparison would
divide zero by zero, ROOT adds an entry to the count and to its total, for
the rest of the bins too, and so does this. The test on `tutorials/math/chi2test.C`
gives ROOT's documented 21.09 with a p-value of 0.33. `TMath::Prob` is the
incomplete gamma function of Cephes that ROOT's MathCore carries, and
`TMath::KolmogorovProb` CERNLIB's `PROBKL` as ROOT translated it; neither needs
SciPy.

Where ROOT prints an error and returns zero — histograms binned differently,
an empty one, errors of zero on both sides — this refuses with the reason,
since a zero is a p-value and would be read as one. Profiles are refused.
ROOT's warnings, for a test of counts asked of weighted histograms, are
Python's `RuntimeWarning`. Option `"X"` of the Kolmogorov test is ROOT's
procedure — pseudo-experiments drawn from the histogram of more entries, the
fraction straying further than the data — and ROOT's draws: each
pseudo-experiment is `FillRandom` from that histogram, a Poisson count per
bin corrected entry by entry past ten entries a bin and `GetRandom` for each
entry below, taken from `gRandom` unless `rng=` gives another generator. So
it moves `gRandom` on, as ROOT's does, and `rng=TRandom3(seed)` repeats. An axis
range set with `SetRange` is not applied: every bin on the axis is compared.

### Indexing and slicing

A histogram is indexed the way [UHI](https://uhi.readthedocs.io/en/latest/indexing.html)
says, as `hist` and `boost-histogram` are — and their `bh.loc`, `bh.rebin`,
`bh.underflow` and `bh.overflow` work here too:

```python
from xrdroot import loc, overflow, rebin, underflow

h[3], h[-1]  # a bin's content, counted from zero
h[underflow], h[overflow], h[loc(1.5)], h[loc(1.5) + 1]
h[2:8], h[loc(0.5) : loc(2.0)]  # a new histogram: what is cut away goes to the flow
h[::rebin(2)], h[2:8:rebin(3)]  # bins merged, those left over to the overflow
h[::sum], h[0:len:sum]  # a number: flow and all, or only the axis
h2[:, sum], h2[{1: sum}], h2[3, :]  # an axis summed away, or one bin of it
h[5] = 7.0; h[...] = values  # SetBinContent, flow too when two longer
```

| ROOT | xrdroot |
| --- | --- |
| `h->GetBinContent(i + 1)` | `h[i]` |
| `h->GetBinContent(0)`, `(nbins + 1)` | `h[underflow]`, `h[overflow]` |
| `h->GetBinContent(h->FindBin(x))` | `h[loc(x)]` |
| `h->SetBinContent(i + 1, v)` | `h[i] = v` |
| `h->Rebin(2)` | `h[::rebin(2)]` |
| `h2->ProjectionX()`, `ProjectionX("", 1, ny)` | `h2[:, sum]`, `h2[:, 0:len:sum]` |
| `h->Integral(0, nbins + 1)`, `Integral()` | `h[::sum]`, `h[0:len:sum]` |

The bookkeeping is ROOT's wherever ROOT has the same operation. An axis
summed away is ROOT's projection with that range, keeping its rules for what
the result's running sums and entries are. A cut or a rebinning is `Rebin`
with bins falling into the flow: the entries stay, since every fill is still
in some bin, and the running sums stay while nothing moved into the flow and
are made from the bins once anything did. Setting bins is `SetBinContent`
bin by bin — one more entry each, the running sums made from the bins, the
squares of the weights left alone. A profile is cut and rebinned by its sums,
so its means come out right, and a bin of it is its mean; summing its bins,
or setting one, is refused.

### A histogram as a distribution

```python
h.cumulative()  # GetCumulative: every bin up to each one
h.cumulative(forward=False, suffix="_eff")  # from each one to the end
h.quantiles([0.25, 0.5, 0.75])  # GetQuantiles
h.smooth(2)  # Smooth: 353QH twice, done two times over, in place
h.sumw2(), h.sumw2(False)  # start or stop keeping the squares of the weights
```

| ROOT | xrdroot |
| --- | --- |
| `h->GetCumulative()`, `GetCumulative(kFALSE, "_eff")` | `h.cumulative()`, `h.cumulative(False, "_eff")` |
| `h->GetQuantiles(n, xq, p)` | `xq = h.quantiles(p)` |
| `h->GetQuantiles(nbins + 1, xq)` | `xq = h.quantiles()` |
| `h->Smooth(ntimes)` | `h.smooth(ntimes)` |
| `h->Sumw2()`, `h->Sumw2(kFALSE)` | `h.sumw2()`, `h.sumw2(False)` |

A cumulative of two or three axes is every bin below and to the left of each,
by the inclusion and exclusion ROOT 6.42 uses, each neighbour read back as it
was stored, so a `TH1F`'s rounds as ROOT's does. A quantile inside a bin is
on the straight line across it, and at a probability the distribution reaches
exactly it is ROOT's choice: past any empty bins at zero, the middle of an
empty stretch elsewhere. Smoothing is HBOOK's `hsmoof` as ROOT translated it —
running medians of three, five and three, a quadratic over the plateaus they
leave, a running mean, and all of it again on what was left over — and it
changes the contents only, as ROOT's does: the errors, the running sums and
the entries still describe what was filled.

### A density estimated from the data

```python
# ROOT's own constructor: n_ev, the data, the weights, the box, the options, rho
kde = TKDE(4, [1.0, 2.0, 2.5, 5.0], 0.0, 20.0,
           "KernelType:Gaussian;Iteration:Adaptive;Mirror:noMirror;Binning:RelaxedBinning", 1)
kde.GetValue(2.0)  # the estimated density there: 0.28922 for this sample
kde.SetMirror(kde.kMirrorBoth)  # reflect at the box's edges rather than dropping the mass
kde.SetUseBinsNEvents(10_000)  # past this many events, grid the data and walk the grid
```

A `TKDE` is ROOT's kernel density estimate: a point's value is a kernel summed
over the data, its bandwidth either one number for all of them (the dense form)
or each point's own from the distance to its *k*-th neighbour (the adaptive
default `SetIteration` picks). `SetMirror` says which edges the sample is
reflected into before the sum, which is what keeps a density near a box's edge
from losing the mass outside it. Gridding the data and walking the grid instead
of the data is what a large sample wants, and `SetUseBinsNEvents` turns it on by
itself past *n* events. `SetNBins`, `SetRange` and `SetBinning` say what the box
and the grid are; `GetValue` and `GetError` say what was estimated.

## Random numbers

A macro that generates anything — a toy study, a smearing, a histogram filled
from `gRandom` — can only be checked against what it produced with the
generator it was written for. `xrdroot.random` is ROOT's generators, to the
bit: the same seed gives the same `Rndm()` values in the same order, and every
distribution follows ROOT's own algorithm with ROOT's constants, so it takes
the same draws and returns the same numbers. Every call takes `n` for an array
of that many — exactly the numbers `n` calls in ROOT would give, leaving the
generator exactly where they would — and without it gives one.

```python
from xrdroot import gRandom, TRandom3

r = TRandom3(4357)                  # gRandom's own seed
r.rndm(5)                           # five gRandom->Rndm()
smeared = r.gaus(pt, 0.02 * pt)     # one Gaus(pt[i], 0.02*pt[i]) per entry
counts = r.poisson(3.2, n=10_000)
x, y = r.rannor(1000)
```

| ROOT | xrdroot |
| --- | --- |
| `gRandom` | `xrdroot.gRandom`, a `TRandom3` at seed 4357 |
| `TRandom3 r(seed)`, `TRandom2`, `TRandom1(seed, lux)`, `TRandom` | `TRandom3(seed)`, `TRandom2(seed)`, `TRandom1(seed, lux)`, `TRandom(seed)` in `xrdroot.random` |
| `r.Rndm()`, `r.RndmArray(n, a)` | `r.rndm()`, `r.rndm(n)` |
| `Uniform(x1)`, `Uniform(x1, x2)` | `r.uniform(x1)`, `r.uniform(x1, x2)` |
| `Gaus(mean, sigma)` | `r.gaus(mean, sigma)` |
| `Rannor(a, b)` | `a, b = r.rannor()` — the `Float_t` overload's are `np.float32(a)` |
| `Exp(tau)`, `Integer(imax)` | `r.exp(tau)`, `r.integer(imax)` |
| `Poisson(mean)`, `PoissonD(mean)` | `r.poisson(mean)`, `r.poisson_d(mean)` |
| `Binomial(ntot, prob)` | `r.binomial(ntot, prob)` |
| `Landau(mean, sigma)`, `BreitWigner(mean, gamma)` | `r.landau(mean, sigma)`, `r.breit_wigner(mean, gamma)` |
| `Circle(x, y, r)`, `Sphere(x, y, z, r)` | `x, y = r.circle(radius)`, `x, y, z = r.sphere(radius)` |
| `h->GetRandom(rng)` | `rng.from_distribution(h.values(), h.axes[0])` |
| `f->GetRandom()`, `f->GetRandom(xmin, xmax)` | `f.get_random()`, `f.get_random(n, range=(xmin, xmax))` |
| `h->FillRandom("gaus", n)` | `h.fill_random("gaus", n)` — from `gRandom` unless `rng=` |
| `SetSeed(s)`, `GetSeed()` | `r.set_seed(s)`, `r.get_seed()` |
| the object written to a file | `r.state` — ROOT's data members by name — and `r.set_state(...)`, or pickle it |

Parameters can be arrays: `r.gaus(means, sigmas)` draws one number for each.
The ones that decide how many draws a number takes — Poisson's mean,
Binomial's `ntot` and `prob`, Landau's `sigma` — are one number for the whole
call, since ROOT's algorithm for a mean of 3 and one for a mean of 300 take
their draws differently.

**How exact.** `TRandom3` is the Mersenne Twister; its words are NumPy's
legacy `MT19937`'s, which knows nothing of ROOT, the first few for three seeds
are the ones go-hep's `rrand` pins, and filling histograms from it at seed
4357 reproduces, bin for bin and bit for bit, the files ROOT macros wrote in
the test data (`tefficiency.root`, `tprofile.root` — `Rndm` and `Rannor`).
All four generators are held draw for draw, over thousands of draws taken in
every mixture of one at a time and arrays, to ROOT's C++ transcribed a
statement at a time — `TRandom1` at every luxury level, down to its ring of
24 floats and its carry. The distributions are ROOT's code with ROOT's
arithmetic in ROOT's order; `Gaus`, `Exp`, `Rannor` and `Poisson` reproduce
go-hep's pinned numbers, which come from its own transcription of the same
C++. `log`, `exp`, `sin`, `cos` and `tan` are the C library's, which is what
ROOT calls: NumPy's are used only after they have been seen to agree with it
exactly on this machine, and `LnGamma` is the C library's `lgamma` rather than
Python's own, which differs from it in the last place about half the time.
No ROOT-made numbers for `Gaus`, `Poisson` or `Landau` were to hand, so those
rest on the transcription rather than on ROOT's output.

**How fast.** Everything is an array at a time. `TRandom3` makes words with
NumPy's compiled twister from ROOT's state: ten million draws take about
0.2 s. `TRandom2` steps a few thousand streams side by side, each started
further on by a jump matrix (about 0.6 s for ten million); `TRandom1` runs
RANLUX as the LCG it is on 576-bit numbers, one big-integer multiplication per
24 numbers (about 0.4 s for a million). The rejection algorithms — `Gaus`,
`Poisson`, `Sphere` — work out, for every draw, what the number starting there
would be and where the next would start, then follow those links from the
first draw by pointer doubling, so they take exactly ROOT's draws without a
Python loop per draw: a million `Gaus` in about 0.5 s, a million
`Poisson(100)` in about 1 s. `Poisson` below a mean of 25 multiplies draws
until the product crosses `exp(-mean)`, about mean + 1 draws a count, and
every product is formed in ROOT's order before it is believed, so it costs
about 0.2 µs per draw it uses: a million `Poisson(3)` in about 1 s,
`Poisson(24)` in about 5 s. One number at a time goes through ROOT's loop
written out in Python instead — a couple of microseconds for a `Gaus`.
Draws are made ahead and held; `state`, `get_seed` and pickling report the
generator after exactly the draws handed out.

**Seeds.** A seed is ROOT's: an unsigned 32-bit number to a constructor, an
unsigned 64-bit one to `set_seed`, cut to 32 bits where ROOT's member is a
`UInt_t`. A seed of 0 asks ROOT for an unrepeatable stream, taken from a UUID
— `TRandom3` fills its state from a `TRandom2` seeded that way and throws the
first ten draws away — and that is what it does here, from a random UUID; it
is a valid stream but never the same twice, and never ROOT's. `get_seed`
answers what ROOT's `GetSeed` does, which for `TRandom3` is the next word of
state: 4357 only until the first draw. `TRandom1()` with no seed takes the
next of ROOT's table of 215 seeds, as ROOT's default constructor does.

`f.get_random(n)` is `TF1::GetRandom`: the cumulative integral at `fNpx`
points over the function's range — of `log10(x)` when the range starts above
zero and spans more than `fNpx` times itself — a parabola fitted to it in each
interval from the integral over the interval and over its first half, the
interval found with `TMath::BinarySearch` and the parabola solved, one
`Rndm()` a number. `range=(xmin, xmax)` is the second `GetRandom`, drawing
`Uniform(pmin, pmax)` between the table entries either side and drawing again
until a number lands inside, one `Rndm()` a try. `h.fill_random(source, n)`
is `TH1::FillRandom`: from a function, its integral over each bin of the
histogram's axis range summed into a table, and each entry placed on the
straight line across the bin its `Rndm()` falls in; from a histogram,
`GetRandom` for each entry, or past ten entries a bin a Poisson count per bin
and single entries added or taken away until there are exactly `n`, the sums
then made again from the bins, as `ResetStats` makes them. `"gaus"` and the
other names are `gROOT`'s standard functions, over `(-1, 1)` with the
parameters `InitStandardFunctions` gives them. Both are ROOT's loops,
statement for statement, and are held draw for draw to them written out one
number at a time; `dirs-6.14.00.root` and `embedded-tbox.root` hold
histograms ROOT filled with `h->FillRandom("gaus", 5)` straight after
starting, which filled here from `TRandom3()` are the same doubles —
contents, entries and running sums. The two sums ROOT's own compiler contracts
are contracted here too, where this machine's clang contracts them
(`xrdroot.cppstd.contraction`): the edge `fXmin + (bin-1)*width` an integral is
taken over, and every Horner step of Cephes's error function, are one fused
multiply-add each. That is what makes the running sums ROOT's to the last bit —
where they are not, a written `TH1F` key's statistics doubles differ in their
last bits and the record's compressed size with them. The integrals are `TF1::Integral`'s: in
closed form for `gaus`, `gausn`, `expo`, `landau`, `landaun` and `polN`, as
ROOT's `AnalyticalIntegral` has them — Cephes's error function and CERNLIB's
`DISLAN`, operation for operation — and numerically otherwise, where ROOT's
adaptive GSL integrator and this one agree to their tolerance rather than to
the bit. ROOT's `FillRandom(h, n, rng)` takes the entries it adds from
`gRandom` whatever it was given; here they come from `rng`, which is the same
thing whenever `rng` is `gRandom`. Filling at random is for one axis:
`TH2::FillRandom` integrates a `TF2` over every cell adaptively, and is not
here.

`from_distribution(contents, axis, n)` is `TH1::GetRandom`: the cumulative
integral summed in bin order, the bin found as `TMath::BinarySearch` finds it,
and the number placed on a straight line within it, with an even axis's edges
worked out from its ends the way `TAxis` does. `width=True` is ROOT's
`"width"` option; a histogram with nothing in it gives 0 and draws nothing,
and one with a negative bin is refused, where ROOT would draw from a NaN
integral.

ROOT's newer generators are `TRandom` over an engine, and theirs are ROOT's
numbers too: `TRandomMixMax`, `TRandomMixMax17`, `TRandomMixMax256`,
`TRandomMT64`, `TRandomRanlux48`, and `TRandomGen` of any engine ROOT builds
them from, as in `ROOT.TRandomGen["ROOT::Math::MixMaxEngine<256,4>"]()`.
`TRandomRanluxpp` is not here.

`ROOT::Math::Random<Engine>` is the same generators behind the MathCore front:
`ROOT.Math.Random["MersenneTwisterEngine"]()`, `"MixMaxEngine<256, 2>"`, or
`"GSLRngMT"` gives an engine with ROOT's default seed and the `TRandom`
distributions, plus `operator()` and `LogNormal(zeta, sigma)`.

### Events from a density: FOAM

`TFoam` is S. Jadach's self-adapting cellular generator, on the `pyfoam`
engine: the unit hypercube divided into cells where the density varies most,
and events made from them. With ROOT's `TRandom3` in the same state the cells,
the events and the two banners are ROOT's — `foam_kanwa.C` prints here what it
prints there.

```python
class Camel(ROOT.TFoamIntegrand):
    def Density(self, ndim, x):
        return x[0] * x[0] * x[1]

foam = ROOT.TFoam("FoamX")
foam.SetkDim(2)
foam.SetnCells(500)
foam.SetRho(Camel())                    # or SetRhoInt(function) from a macro
foam.SetPseRan(ROOT.TRandom3(4357))
foam.Initialize()
point = np.zeros(2)
for _ in range(1000):
    foam.MakeEvent()
    foam.GetMCvect(point)
integral, error = foam.GetIntegMC()
```

| | |
| --- | --- |
| settings | `SetkDim`, `SetnCells`, `SetnSampl`, `SetnBin`, `SetEvPerBin`, `SetOptDrive`, `SetOptRej`, `SetMaxWtRej`, `SetChat`, `SetRho`, `SetRhoInt`, `SetPseRan` |
| building and sampling | `Initialize()` and the older `Initialize(random, integrand)`, `MakeEvent`, `GetMCvect`, `GetMCwt`, `MCgenerate`, `GetnCalls`, `GetPrimary`, `GetTotDim`, `GetVersion`, `GetRho`, `GetPseRan`, `LinkCells` |
| what it amounted to | `Finalize(IntNorm, Errel)`, `GetIntegMC(result, error)`, `GetIntNorm(norm, error)`, `GetWtParams(eps, aveWt, wtMax, sigma)` |

Each getter that fills references in C++ fills them here — a translated macro's
`Double_t`s, or a `ctypes.c_double` — and hands the same numbers back. The
banners leave `cout` at eight significant digits, as ROOT's leave it, and the
weight monitor behind `Finalize` and `GetWtParams` is ROOT's `TFoamMaxwt`, its
two fused multiply-adds included where this machine's clang fuses them. A foam
is a `TObject` and no `TNamed`: `GetName()` is `"TFoam"`, which is the key a
bare `Write()` makes.

`Write` lays the foam out as ROOT does, whole: its settings and sums, every
cell, the weight monitor, the exploration histograms and the `TRandom3` it
draws from. ROOT reads the file and goes on with the same events, and a foam
ROOT wrote goes on here: `SetRho` gives it its density again and `MakeEvent`
makes the next event. `CheckAll` looks for faults in the cells. A generator
other than `TRandom3` is not written, and `ResetRho`, `ResetPseRan`,
`GetnEffev`, `SetInhiDiv`, `SetXdivPRD`, `PrintCells` and `RootPlot2dim` are
not here.

### The least of a quadratic: `TGondzioSolver`, `TMehrotraSolver`

`TQpProbDens(nx, my, mz)` states a quadratic programme — `nx` unknowns under
`my` equations and `mz` bounded rows, each unknown with bounds or without — and
`MakeData`, `MakeVariables` and `MakeResiduals` make what a solver's `Solve`
takes:

```python
qp = ROOT.TQpProbDens(nx, my, mz)
data = qp.MakeData(c, Q, xlo, ixlo, xup, ixup, A, b, C, clo, iclo, cup, icup)
variables, residuals = qp.MakeVariables(data), qp.MakeResiduals(data)
if ROOT.TGondzioSolver(qp, data).Solve(data, variables, residuals) == 0:
    print(list(variables.fX))
```

The searches are `pymaths.quadprog`'s, step for step ROOT's: the same number
of iterations, and on arm64 the same doubles. The sparse formulation,
`TQpProbSparse`, is not here, and `MakeLinSys` and `MakeRandomData` are
refused.

### Limits on a small signal: `TFeldmanCousins`, `TRolke`, `TLimit`

ROOT's three classical limit calculators, on the engine in `pymaths.limits`:

```python
import ctypes, ROOT

f = ROOT.TFeldmanCousins(0.9)             # the unified interval, 10 seen over 3 expected
f.CalculateUpperLimit(10, 3), f.GetLowerLimit()        # 13.505, 2.635

t = ROOT.TRolke(0.95)                     # a profile likelihood: a sideband, an efficiency
t.SetPoissonBkgGaussEff(10, 3, 0.9, 2.5, 0.05)
low, high = ctypes.c_double(), ctypes.c_double()
t.GetLimits(low, high)                    # with GetSensitivity, GetLimitsQuantile, ...

level = ROOT.TLimit.ComputeLimit(signal, background, data, 50000)   # histograms or numbers
level.CLs(), level.GetExpectedCLs_b()
```

`TRolke` has ROOT's seven models and their accuracy. `TLimit` makes its
pseudo-experiments from the draws ROOT makes them from, in the same order, so
for the same seed CLs is ROOT's; it takes each bin's own error (`stat`) and the
named systematics of a `TLimitDataSource`. The generator has to be one of ROOT's
own: one whose `Rndm` a script has overridden is refused. Where experiments share
one statistic, `GetAverageCLs` and `GetAverageCLsb` sum their weights in the order
they were made, which ROOT's sort does not keep, so those two can differ from
ROOT's after the fourth digit.

### Detector smearing undone: `TUnfold`, `TSVDUnfold`

`TUnfoldDensity` finds the distribution that, passed through a detector's response,
gives the one measured, by a regularised least-squares fit:

```python
unfold = ROOT.TUnfoldDensity(response, ROOT.TUnfold.kHistMapOutputHoriz,
                             ROOT.TUnfold.kRegModeCurvature)
unfold.SetInput(data)
unfold.ScanLcurve(30, 0.0, 0.0)          # the strength at the corner of the L-curve
truth = unfold.GetOutput("truth")        # a TH1 with its errors
errors = unfold.GetEmatrixTotal("errors")
```

`TUnfold`, `TUnfoldSys` (backgrounds, correlated and uncorrelated systematic errors),
`TUnfoldDensity` (`ScanTau`, the choice of regularisation and of density) and
`TUnfoldIterativeEM` are there, with `TUnfoldBinning` for distributions in several
variables mapped on one axis, and `TUnfoldBinningXML` to read and write its schemes.
`TSVDUnfold` is the singular-value method, with its toys' covariance matrices. They
are written from the methods' descriptions rather than from ROOT's sources, whose
licence is another; the tutorials of `analysis/unfold` are compared with ROOT's runs.

### Events from a density: UNU.RAN and `DistSampler`

`TUnuran` makes random numbers of a distribution given by its density, by
whichever of UNU.RAN's methods is named. UNU.RAN itself is not used: the
methods are written from their published descriptions.

```python
dist = ROOT.TUnuranContDist(ROOT.TF1("f", "exp(-0.5*x*x)", -5, 5))
dist.SetDomain(0, 5)
unuran = ROOT.TUnuran(ROOT.gRandom)
if unuran.Init(dist, "method=arou"):
    numbers = [unuran.Sample() for _ in range(1000)]
```

| Distribution | Methods |
| --- | --- |
| `TUnuranContDist` (one variable) | `tdr` (the default), `arou`, `nrou`; `hinv` and `ninv` with a cumulative distribution |
| `TUnuranMultiContDist` (several) | `vnrou` (the default), `hitro` |
| `TUnuranDiscrDist` (integers) | `dari` (the default of a function), `dgt` (of a vector), `dau` |
| `TUnuranEmpDist` (a sample) | `empk` (the default), `empl`; `hist` for a histogram, `vempk` for several variables |
| UNU.RAN's strings, `"normal(3,0.75); domain=(0,inf)"` | the methods of one variable or of integers |

`InitPoisson`, `InitBinomial` and `ReInitDiscrDist` are there as well, and the
settings `c`, `max_sqhratio`, `max_intervals`, `max_segments`, `thinning`,
`burnin`, `smoothing` and `varcor`. UNU.RAN's other methods (`pinv`, `srou`,
`tabl`, `gibbs` ...) are refused by name, with those that make numbers of the
same distribution. The numbers are distributed as ROOT's are, but mostly are
not the same ones; `GetInfo` is shorter than UNU.RAN's.

`ROOT::Math::Factory::CreateDistSampler("Unuran")` and `("Foam")` give the two
generators one interface: `SetFunction`, `SetRange`, `Init`, then `Sample`,
`Sample1D`, `SampleBin`, or `Generate` into an array, a `ROOT::Fit::UnBinData`
or a `ROOT::Fit::BinData`. In two or more variables ROOT 6.40's binned
`Generate` leaves bins out and puts others beyond the range; every bin is
there once here.

## Graphs

A `TGraph`, `TGraphErrors`, `TGraphAsymmErrors` or `TGraphMultiErrors` comes
back as a `Graph`, which is a sequence of points:

```python
g = f["tge"]
len(g), g[0]  # 4, (1.0, 2.0)
for x, y in g:
    ...
g.x, g.y  # NumPy arrays, one value per point
g.points()  # [(1.0, 2.0), (2.0, 4.0), ...]
below, above = g.yerr  # the bars either side, or None if none were kept
```

`xerr` and `yerr` are always a pair, low side first, so the same code reads a
graph whose bars are symmetric and one whose are not — a graph that kept one
array for both sides gives that array twice. A `TGraph` proper kept none, and
both are `None`.

A `TGraphMultiErrors` keeps its y errors in layers — statistical and
systematic, say — and `g.layers` is those pairs of bars in the order they were
added. Asking such a graph for `yerr` raises rather than picking a layer or
summing them for you, because how to combine them is physics, not format. For
every other graph `layers` is simply `(yerr,)`, or `()` when none were kept.

A graph works out what ROOT's `TGraph` does from its points:

```python
g.eval(x)  # Eval: straight lines between points, and past the ends along them
g.integral(), g.integral(0, 5)  # the area of the polygon the points make
g.sort()  # in increasing x, error bars and all, in place
g.mean(), g.rms(1)  # GetMean(1), GetRMS(2): of the points, unweighted
```

`eval` walks the points in the order they were added, as ROOT's `Eval`
does without `SetBit(kIsSortedX)`: past an end it extrapolates along the two
points that walk found last, which for points out of order are not always the
two nearest. Sorting keeps points at the same `x` in the order they had, where
ROOT's comparison leaves them to its C++ library.

A graph writes its points out as text, and reads a text file back, which is
what a spreadsheet wants:

```python
g.SaveAs("points.csv")  # or .tsv, a tab between the columns, or .txt, a space
back = ROOT.TGraphErrors("points.csv", "")  # the points, and the bars a line has
```

The columns are ROOT's: a graph keeping no bars writes the two of each point,
one with a bar either way writes the point and its two, and an asymmetric one
writes the two sides it has. `"errors"`, `"asymmerrors"` and `"noerrors"` say
which to write whatever the class is, `"asroot"` (or `"native"`) puts the point
before its bars as ROOT's own files have them, and `"title"` writes the header
line naming the columns, the point's own columns holding the axes' titles. A
name that is no text format is a ROOT file, as every `TObject::SaveAs` writes.
Reading one back takes the columns the extension names, skips a line of fewer
than two numbers - a header - and leaves a column a line does not have at zero,
which is how ROOT reads a file it wrote.

### Species told apart by weights: `TSPlot`

`TSPlot` gives every event of a tree a weight for each species, from densities
that are columns of the tree too, so that a histogram with those weights is of
one species alone:

```python
splot = ROOT.TSPlot(0, 3, 5420, 2, tree)         # control and discriminating variables, events, species
splot.SetTreeSelection("Mes:dE:F:MesSignal:dESignal:FSignal:MesBackground:dEBackground:FBackground")
splot.SetInitialNumbersOfSpecies([500, 5000])
splot.MakeSPlot()                                # the fits: "Q" quietly, "VV" with Minuit's print-out
splot.GetSWeightsHist(-1, 0, 2).Draw("e")        # F for the first species, by the fit without F
```

The fits are Minuit's own, step for step, so the numbers they print are ROOT's.
For a `RooDataSet` and a RooFit model there is `RooStats.SPlot`.

### Several at once

A `TMultiGraph` comes back as a `MultiGraph`, which is the sequence of the
graphs it holds, and a `THStack` as a `Stack`, the sequence of its histograms,
each in the order they were added; the frame they were drawn in is under
`.members` with everything else. Writing a stack preserves its drawing
options and axis limits. File merging adds histograms with matching names,
appends new ones and combines multidimensional histogram bins by coordinate.

```python
[g.classname for g in f["mg"]]  # ['TGraph', 'TGraphErrors', 'TGraphAsymmErrors']
sum(h.values() for h in f["stack"])  # what the stack's top edge is
```

Every one of these classes — a histogram, profile, efficiency, sparse
histogram, graph, multigraph, stack or entry list — met *inside* another
object comes back as that class too, the same as it would standing in a key of
its own: the graphs of a `MultiGraph` are `Graph`s, and the two histograms of
an `Efficiency` are `Histogram`s.

## Functions

ROOT's `TF1`, `TF2` and `TF3` — and the `TFormula` inside each — come back
as a `Function`: a formula, a value for each of its parameters, a range for
each of its variables and, once fitted, what the fit left behind. It is
built by hand the way `TF1`'s constructor builds one, read from a file on
its own or among the fits a histogram or graph carries, and evaluated over
whole arrays at once:

```python
from xrdroot import Function

f = Function("peak", "gaus(0) + pol1(3)", range=(0, 10), parameters=[40, 5, 0.5, 2, 0.1])
f(5.0), f(np.linspace(0, 10, 101))  # a number for a number, an array for an array
f.parameter_names  # ('p0', 'p1', 'p2', 'p3', 'p4')
f.gradient(xs)  # (n, npar): exact for sums, products, powers, exp, log, ...
f.integral(0, 10), f.maximum(), f.x_at(20.0), f.derivative(5.0)

with xrdroot.open_root("fitted.root") as file:
    fit = file["h_mass"].functions[0]  # the TF1 ROOT's Fit left on the histogram
    fit.parameters, fit.parameter_errors, fit.fit_result["chi2"]

decay = Function.from_callable("decay", lambda x, p: p[0] * np.exp(-x / p[1]), 2)
```

| ROOT | xrdroot |
| --- | --- |
| `TF1 f("f", "[0]*exp(-x/[tau])", 0, 10)` | `Function("f", "[0]*exp(-x/[tau])", range=(0, 10))` |
| `TF2 f("f", "x*y", 0, 1, 0, 2)` | `Function("f", "x*y", range=((0, 1), (0, 2)))` |
| `TF1 f("f", cppfunction, 0, 10, 2)` | `Function.from_callable("f", fn, 2, range=(0, 10))` — `fn(x, params)`; through `ROOT.TF1`, a `fn` of plain arithmetic is handed every point at once, `x[0]` an array, and one that tests a point is called a point at a time |
| `f->Eval(x)`, `f->EvalPar(x, p)` | `f(x)`, `f.evaluate(x, p)` — arrays, `(n,)` or `(n, dimensions)` |
| `f->SetParameters(...)`, `SetParameter("mean", v)` | `f.set_parameters(...)`, `f.set_parameters(mean=v)`, `f.parameters = [...]` |
| `GetParName(i)`, `SetParNames(...)` | `f.parameter_names`, `f.parameter_names = (...)` |
| `GetParErrors()`, `SetParLimits(i, a, b)` | `f.parameter_errors`, `f.set_limits(i, a, b)`, `f.parameter_limits` |
| `FixParameter(i, v)`, `ReleaseParameter(i)` | `f.fix(i, v)`, `f.release(i)`, `f.fixed` |
| `GetChisquare()`, `GetNDF()`, `GetNumberFitPoints()` | `f.fit_result` — `chi2`, `ndf`, `npfits`, `parameters`, `errors` |
| `GradientPar(x, grad)` | `f.gradient(x)` — every parameter at once |
| `Integral(a, b)` | `f.integral(a, b)` — either end may be infinite |
| `Derivative(x)` | `f.derivative(x)` |
| `GetMaximum()`, `GetMaximumX()`, `GetMinimum()`, `GetMinimumX()` | `f.maximum()`, `f.maximum_x()`, `f.minimum()`, `f.minimum_x()` |
| `GetX(y)` | `f.x_at(y)` |
| `SetNormalized(true)` | `f.normalized = True` |
| `Clone("g")` | `f.copy("g")` |
| `h->GetListOfFunctions()`, `h->Fit(f)` leaving `f` on `h` | `h.functions`, `h.attach(f)` — and a graph's the same |
| `GetNumber()` | `f.number` — 100 for `gaus`, 300 + N for `polN`; `f.predefined` names the shape |
| `GetRandom()`, `GetRandom(xmin, xmax)` | `f.get_random(n)`, `f.get_random(n, range=(xmin, xmax))` |

The language is ROOT 6's: `x`, `y` and `z` — or `x[0]`, `x[1]`, `x[2]` —
parameters by number `[0]` or by name `[mean]`, `^` and `**` for a power,
`TMath`, `<cmath>` and the `ROOT::Math` densities, the constants `pi`, `e`,
`ln10`, `sqrt2`, `infinity` and the rest, and ROOT's predefined shapes with
the parameter meaning and names ROOT gives them: `gaus` and the normalised
`gausn`, `xygaus`, `xyzgaus` and `bigaus`, `expo` and `xyexpo`, `landau` and
`landaun`, `crystalball` and `crystalballn`, `breitwigner`, `pol0` to `polN`
and `cheb0` to `cheb10`. A shape takes where its parameters start,
`gaus(3)`, its variable, `pol1(y, 0)`, or its parameters' names,
`pol1(x, [A], [B])`. The shapes are written out as ROOT writes them —
`gaus` becomes `[Constant]*exp(-0.5*((x-[Mean])/[Sigma])*((x-[Mean])/[Sigma]))`,
exactly the text ROOT keeps in the file — and the densities are ROOT's own,
operation for operation: CERNLIB's rational approximation of the Landau,
the Crystal Ball's two sides and its `n > 1` normalisation, Clenshaw's sum
for a Chebyshev series.

The gradient is exact wherever the formula is built from arithmetic and the
elementary functions, which covers the polynomials, `gaus`, `expo` and any
sum or product of them; where it calls something with no derivative written
down, such as `TMath::Landau`, the parameters inside that call are
differentiated as `TF1::GradientPar` does it — two central differences of
steps `h` and `h/2`, combined, with `h` a hundredth of the parameter's error
— and only those. Integrals of `gaus`, `expo`, `landau` and `polN`
are ROOT's closed forms, and of anything else adaptive 21-point Gauss-Kronrod
to `TF1::Integral`'s tolerance of `1e-12`; over two or three variables each
axis is integrated the same way, the last one innermost, which is what ROOT's
`AdaptiveIntegratorMultiDim` does and what a peak narrower than the range
asked for needs: a `TF2`'s `Integral(-40, 40, -40, 40)` of a Gaussian of sigma
one has to divide until it finds the peak, where a fixed product rule of 48
nodes a side returns 821 of the 1,000 under it. Extrema and `x_at` are
`BrentMinimizer1D`'s scan of `fNpx` points and Brent's search inside the
bracket; the derivative is `RichardsonDerivator`'s, with a step of a
thousandth of the range. A normalised function is divided by its integral,
kept up to date as its parameters change.

`ROOT.Math.Integrator` is ROOT's own choice of rules — CERNLIB's `Gauss`,
`GaussLegendre`, and GSL's `Adaptive`, `AdaptiveSingular` (the default) and
`NonAdaptive` — and `IntegratorMultiDim` the adaptive cubature or GSL's
`VEGAS`, `MISER` and `PLAIN` on GSL's own random stream, so an integral, its
error and its count of evaluations are the ones ROOT prints. `GoFTest` and
`TH1::AndersonDarlingTest` give ROOT's Anderson–Darling and Kolmogorov–Smirnov
statistics and probabilities.

A `TF1` of C++ code — a function pointer, a convolution, a normalised sum —
cannot bring its code into the file, and ROOT writes the function sampled
over its range instead. Such a function reads back as those samples, and is
the straight line between the two either side of a point, zero outside the
range, as `TF1::GetSave` makes it; a function made here from Python code is
written the same way, and reads back — here or in ROOT — the same way. The
checks are ROOT's own numbers: `tgme.root`'s `pol1` fit saved a hundred and
one evaluations of itself, and the formula evaluated here gives every one of
them to a part in 10^12.

What is written is a `TF1` of either kind, alone or in a histogram's or
graph's list of functions, in the layouts ROOT 6.24 wrote into `tgme.root`
and `tformula.root`; a `TF1` ROOT wrote is written back byte for byte, but
for the one boolean ROOT left uninitialised and so wrote as `0x99`. What
is refused, by name: writing a `TF2` or `TF3`, which no file here describes
for a writer to copy; evaluating a formula that calls what this does not
know, or a physical constant whose value ROOT has changed between releases;
evaluating a function of code that saved nothing, or saved its samples at
the bins of the histogram it was fitted to; and a `TF1NormSum` or
`TF1Convolution` on its own, which comes back as its members. A `TF1` from
ROOT 5, which was a `TFormula` rather than holding one, comes back as its
members too, so the histogram it hangs off still reads.

### Splines

ROOT's `TSpline3` and `TSpline5` are here — and their knots and coefficients are
ROOT's own rather than a curve that happens to fit them, because to ROOT a spline
*is* that table of polynomials: `GetCoeff` hands it out, `SaveAs` writes it into a C
function a macro runs, and `Draw` samples it. Both are built as ROOT builds one, and
both take ROOT's four end conditions:

```python
import numpy as np
import xrdroot.pyroot as ROOT

ys = 3.0 + np.exp(-0.5 * ((np.arange(11) - 5.0) / 1.5) ** 2)
xs = np.array([0.0, 0.4, 1.4, 2.5, 3.7, 4.6, 5.5, 6.8, 8.0, 9.1, 10.0])
spline = ROOT.TSpline3("trend", 0, 10, ys, 11)          # eleven knots across 0 .. 10
uneven = ROOT.TSpline3("trend", xs, ys, len(xs))        # a knot at every abscissa
pinned = ROOT.TSpline3("trend", 0, 10, ys, 11, "b1", 2.0, 0.0)  # slope 2 at the left
spline.Eval(3.5), spline.Derivative(3.5), spline.FindX(3.5)
spline.GetNp(), spline.GetXmin(), spline.GetXmax(), spline.GetDelta()
x, y, b, c, d = (np.zeros(1) for _ in range(5))
spline.GetCoeff(0, x, y, b, c, d)   # the knot, its value, and the cubic's three terms
spline.Draw("PC")                   # the curve, and ROOT's P: a marker at every knot
spline.SaveAs("trend.C")            # double trend(double x) { ... }, ROOT's own text
```

| ROOT | xrdroot |
| --- | --- |
| `TSpline3 s("s", xmin, xmax, y, n, opt, valbeg, valend)` | `ROOT.TSpline3("s", xmin, xmax, y, n, opt, valbeg, valend)` — the knots at `xmin + i*fDelta` |
| `TSpline3 s("s", x, y, n, opt, valbeg, valend)` | `ROOT.TSpline3("s", x, y, n, opt, valbeg, valend)` — searched, not divided |
| `TSpline3 s("s", &graph, opt, valbeg, valend)`, `TSpline3 s(&hist, opt, ...)` | `ROOT.TSpline3("s", graph, ...)`, `ROOT.TSpline3(hist, ...)` — a knot per point, per bin centre |
| `TSpline3 s("s", xmin, xmax, &tf1, n, ...)` | `ROOT.TSpline3("s", xmin, xmax, function, n, ...)` — the function at every knot |
| `"b1"`, `"e1"`, `"b2"`, `"e2"`, and no option at all | the same letters, with the first or second derivative they prescribe; no letters is ROOT's not-a-knot cubic and its natural quintic |
| `Eval(x)`, `Derivative(x)`, `FindX(x)` | `spline.Eval(x)`, `spline.Derivative(x)`, `spline.FindX(x)` — outside the knots the end polynomial is extrapolated, as ROOT does |
| `GetNp()`, `GetXmin()`, `GetXmax()`, `GetDelta()` | `spline.GetNp()`, `.GetXmin()`, `.GetXmax()`, `.GetDelta()` — `-1` for a table of abscissas |
| `GetKnot(i, x, y)`, `GetCoeff(i, x, y, b, c, d)` | the same calls, into one-element arrays |
| `SetPoint(i, x, y)`, `SetPointCoeff(i, b, c, d)` | the same, for the spline a macro builds from a saved table |
| `SaveAs("name.C")` | `spline.SaveAs("name.C")` — the function ROOT writes, folded and rounded as ROOT folds and rounds it |
| `Draw("P")`, `Draw("same")`, `Draw("C")` | `spline.Draw(option)` — the sampled curve, `P` marking the knots, on the current pad |
| `TSpline5 s("s", xmin, xmax, y, n, opt, b1, e1, b2, e2)` | `ROOT.TSpline5(...)` — the quintic, with the double and triple knots its letters add |

What is shared is shared: both orders are one table of knots, one `FindX`, one `SaveAs`
and one `Draw`, and only the polynomial between two knots and its `BuildCoeff` differ.
The arithmetic is `xrdroot.spline`, beneath the ROOT namespace, with both `BuildCoeff`s
transcribed term for term in ROOT's own order — which is why the numbers are ROOT's:
against ROOT 6.40.04, eighteen knot sets (even and uneven, two to forty knots, every
end condition, and knots from a graph, a histogram and a `TF1`) agree in every value and
slope to a part in 10^13, in every `FindX`, and in every coefficient to a part in 10^12
or 10^-13 absolute. The one place they are not bit for bit is where ROOT's own build
fuses multiply and add: compiled with `-ffp-contract=off` the same C++ reproduces this
table exactly, and with `-ffp-contract=fast` it reproduces ROOT's, so what is left
between them is the compiler's rounding and not the transcription.

A spline can also be *fitted*, which is what the workbench's spline tile does. Its value
is linear in the heights of its knots, so fitting those heights to binned data is one
weighted linear least-squares solve — exact, with no minimiser — and the design matrix is
built from the spline itself, end conditions included:

```python
from xrdroot.spline import fit_spline, knot_positions

knots = knot_positions(centres, 12)                 # twelve knots among the bins
fit = fit_spline(centres, contents, errors, knots)  # heights, covariance, chi2, ndf
fit.heights, fit.covariance, fit.chi2, fit.ndf
fit_spline(centres, contents, errors, knot_positions(centres, 12), kind=5)  # quintic
```

As many knots as bins is the line through every point: it is answered with `ndf` 0 and
`chi2` 0 rather than refused, and more knots than bins is refused in a sentence, since
there would be no bin left to place a knot on. `knot_positions` stands `n` knots evenly
among the bins inside the regions given, their ends included.

## Fitting

`h.fit(model, option)` is `TH1::Fit`, and `g.fit(...)` `TGraph::Fit`, step for
step: the same points taken from the histogram or the graph, the same
starting values for a built-in shape, the same chi-square or likelihood,
MIGRAD set up as ROOT sets it up, a polynomial solved exactly rather than
iterated, and the fitted function left on what was fitted with what ROOT's
`TF1` records. Minuit comes from [iminuit](https://scikit-hep.org/iminuit/),
which is Minuit2's C++: `pip install xrdroot[fit]`. Without it the fits that
are linear in their parameters still work, and the rest refuse, naming the
extra.

```python
r = h.fit("gaus")  # h->Fit("gaus"): prints ROOT's lines unless "Q"
r = h.fit("gaus", "L R")  # a likelihood fit, in the function's range
r = h.fit(f, "S", range=(0, 5), parameters=[100, 2.5, 0.5], fixed={"Mean": 2.5})
r.parameters, r.errors, r.covariance, r.correlation, r.chi2, r.ndf, r.prob
r.parameter("Sigma"), r.error(2), r.minos, r.status, r.valid, r.edm, r.nfev
print(r.summary())  # FitResult::Print, word for word
h.functions[0]  # the fitted TF1, as ROOT hangs it on the histogram

g.fit("pol1")  # a TGraphErrors: its errors; with x errors, the effective variance
mg.fit("pol1", "F")  # a TMultiGraph, all of its graphs at once
p.fit("pol1"), h2.fit("xygaus")  # a TProfile's means; a TH2 with a TF2
h.fit(lambda x, p: p[0] * np.exp(-x / p[1]), npar=2, parameters=[100, 2])

from xrdroot.fit import minimize, unbinned

minimize(lambda p: (p[0] - 1) ** 2 + (p[1] - 2) ** 2, [0, 0], minos=True)  # Minuit itself
unbinned(x, "gaus", parameters=[1, 0, 1], range=(-5, 5))  # an unbinned likelihood
```

| ROOT | xrdroot |
| --- | --- |
| `h->Fit("gaus")` | `h.fit("gaus")` |
| `h->Fit("gaus", "L R")`, `h->Fit(f, "Q", "", 0, 5)` | `h.fit("gaus", "L R")`, `h.fit(f, "Q", (0, 5))` |
| `TFitResultPtr r = h->Fit(f, "S")` | `r = h.fit(f, "S")` — a `FitResult`, whatever the options |
| `r->Parameter(0)`, `r->ParError(0)` | `r.parameter(0)`, `r.error(0)` — or by name |
| `r->LowerError(0)`, `r->UpperError(0)` | `r.lower_error(0)`, `r.upper_error(0)` — Minos's, with `"E"` |
| `r->Chi2()`, `r->Ndf()`, `r->Prob()`, `r->MinFcnValue()` | `r.chi2`, `r.ndf`, `r.prob`, `r.fcn` |
| `r->GetCovarianceMatrix()`, `GetCorrelationMatrix()` | `r.covariance`, `r.correlation` |
| `r->Status()`, `r->IsValid()`, `r->Edm()`, `r->NCalls()` | `r.status`, `r.valid`, `r.edm`, `r.nfev` |
| `r->Print("V")` | `print(r.summary(covariance=True))` |
| `int(h->Fit(...))` | `int(r)` — the status |
| `f->SetParameters(...)`, `SetParLimits`, `FixParameter` before a fit | `parameters=`, `limits=`, `fixed=`, or the `Function`'s own methods |
| `f->GetChisquare()`, `GetNDF()`, `GetNumberFitPoints()` | `f.fit_result` |
| `gr->Fit("pol1")`, `mg->Fit("pol1", "F")` | `gr.fit("pol1")`, `mg.fit("pol1", "F")` |
| `ROOT::Math::Minimizer` with an FCN | `xrdroot.fit.minimize(fcn, x0, ...)` |
| `TMinuit`, `gMinuit`, `TVirtualFitter::Fitter` | `ROOT.TMinuit`, `ROOT.gMinuit`, `ROOT.TVirtualFitter.Fitter` — the older Minuit, step for step and with its printout |
| `TVirtualFitter::SetDefaultFitter("Minuit")` | the same: fits from then on are the older Minuit's, print its table and are left in `gMinuit` |
| `TTree::UnbinnedFit`, `Fitter::LikelihoodFit` on `UnBinData` | `xrdroot.fit.unbinned(data, model, ...)` |
| `ROOT::Math::GeneticMinimizer` | `ROOT.Math.GeneticMinimizer`, or `Factory.CreateMinimizer("Genetic")` |
| a class deriving from `ROOT::Math::IMultiGenFunction` or `IParamFunction` | a Python class deriving from `ROOT.Math.IMultiGenFunction` or `.IParamFunction`, overriding `DoEval` or `DoEvalPar` |

The options are ROOT's letters, read as `FitOptionsMake` reads them — any
order, either case, a word such as `WIDTH` or `MULTI` taken out before its
letters count:

| Option | What it does | Here |
| --- | --- | --- |
| (none) | Neyman chi-square over the bins with entries, errors from the bins | as ROOT |
| `L` | Poisson likelihood with Baker and Cousins's constant, empty bins in; `chi2` is twice the minimum | as ROOT |
| `WL` | the weighted likelihood: errors corrected by the Hessian of the weights squared | as ROOT; plain `L`, with ROOT's warning, for a histogram without `Sumw2` |
| `L MULTI` | the multinomial likelihood: not extended, so the normalisation is to be held | as ROOT |
| `P`, `PW` | Pearson's chi-square, the expected errors — over the bins' weights for `PW` | as ROOT |
| `W`, `WW` | every error one — the empty bins in too for `WW` — and scaled by `sqrt(chi2/ndf)` after | as ROOT |
| `I` | the function's average over each bin | a 21-point Gauss-Kronrod rule per bin (10-point Gauss per axis in more), where ROOT's adaptive integrator agrees to 1e-9 |
| `WIDTH`, `NORMWIDTH` | the function times the bin's width, or its width over the narrowest | as ROOT |
| `R` | the function's range | as ROOT: only the bins whose centres are inside |
| `B` | the parameters and limits given, no guess for a built-in shape | as ROOT |
| `E` | HESSE and MINOS after MIGRAD | as ROOT; not for `WL`, as ROOT has it |
| `M` | look for a better minimum | MIGRAD run again from where it stopped: Minuit2 has no `IMPROVE` |
| `G` | the function's gradient | Minuit's numerical one, as without `G`; it takes the fit off the linear fitter, as in ROOT |
| `F` | Minuit, even for a `polN` | as ROOT |
| `S`, `C`, `SERIAL`, `MULTITHREAD` | a result object; no chi-square for a linear fit; how to run | nothing to do: the result is always an object, the chi-square always there |
| `Q`, `V`, `VV`, `VVV` | quiet, or the covariance too | as ROOT |
| `N`, `0`, `+` | not stored; stored but not drawn (`kNotDraw`); added rather than replacing | as ROOT |
| `U` | the FCN set on `TVirtualFitter` | there is none, so an ordinary fit, which is what ROOT does without one |
| `EX0`, `ROB` (graphs) | no x errors; the robust linear fit | `EX0` as ROOT; `ROB` refused by name |

**What a fit is.** For a histogram the points are its bins inside the axis
range — x outermost, then y — at their centres, or their edges for `I` and
`WIDTH`; a range, given or the function's with `R`, keeps the bins whose
centres are inside it. A bin of no error is left out of a chi-square unless
`WW` or `P`, and given an error of one in a likelihood. For a graph its error
bars decide, as `GetDataType` decides: no errors — fitted with errors of one,
scaled after; errors in y; errors in x as well, and then the effective
variance, `ey^2 + (ex f'(x))^2` with `f'` Richardson's derivative at ROOT's
step; or asymmetric errors, the lower where the function is below the point
and the upper where it is above. A multigraph takes the most elaborate kind
of any of its graphs, which leaves a plain `TGraph` in it with no points to
give, as in ROOT. Every term is capped at `DBL_MAX / n`, and the terms are
added in order.

**Where it starts.** A `gaus` or `landau` starts at the points' weighted mean
and RMS and a height halfway between the largest value and a Gaussian's of
that area — and its width is bounded to `[0, 10 RMS]`, which stays on the
fitted function, as in ROOT; an `expo` at the line through the logarithms of
its two ends. An `xygaus`, `bigaus` or `xylandau` starts where ROOT 6.40's
`Init2DGaus` starts it, number for number: the points' mean and RMS along each
axis, the bound `[0, 10 RMS]` on each width — which stays on the function, as in
ROOT — and a height that is the *product* of two one-variable heights, which is a
height squared, and along x nought besides, because the points of a `TH2` come
row by row and the finest step from one point's x to the next is nought. On
40,000 entries that is a start of millions of counts, and it fails as ROOT's
fails: a likelihood fit of any of the three walks away from the minimum to a
constant of minus twenty-five million and reports no covariance at all, and three
of ROOT's nine chi-square fits of them wander too. `TH2::Fit` keeps that start,
because ROOT's own output has to replay. A fit that is meant to converge is begun
from `xrdroot.fit.guesses.peak_seed_2d`, which takes ROOT's means and spreads,
the width along each axis as the finest step that is not nought — a cell's width
— and a height of one peak, the average of the tallest cell with the height a
Gaussian of the points' area and widths has, `wx*wy*N/(2 pi sigma_x sigma_y)`; it
builds no object, and the caller sets its six numbers on the function and fits
with `B`, which tells the fit to keep the start it was given.

```python
from xrdroot.fit.guesses import peak_seed_2d

seed = peak_seed_2d(x, y, counts)  # the fit's own points, as arrays
f = ROOT.TF2("f", "bigaus", xlow, xhigh, ylow, yhigh)
f.SetParameters(*(seed[at] for at in ("constant", "mean_x", "sigma_x", "mean_y", "sigma_y", "rho")))
h.Fit(f, "QSLB")  # B: these parameters, not ROOT's guesses
```

`tests/data/two-variable-fits.json`, written by `tests/data/two_variable_fits.C`,
holds ROOT's own start for all eighteen cases, ROOT's fit from it and ROOT's fit
from the peak seed with `B`; `tests/test_fit_two_variables.py` holds this engine
to all three — the same seed to a part in 10^12, no valid fit where ROOT has
none, and every number of the fit from the peak seed. The same file holds ROOT's
`TF2::Integral` on a peak a hundred times narrower than its box, a tilted peak
and a polynomial, which the integral below is held to.

Every parameter is then set
up from the function: fixed where `FixParameter` marked it, bounded where it
has limits, and its first step its error if it has one, a tenth of its range
if bounded, 30% of its value otherwise. MIGRAD runs once, with ROOT's
tolerance of 0.01 and strategy 1, no SIMPLEX first, an error definition of
one for a chi-square and a half for a likelihood; the status is
`Minuit2Minimizer::ExamineMinimum`'s. A fit of a name ROOT keeps in
`gROOT` — `"gaus"`, `"pol1"`, `"expo"`, `"landau"`, `"xygaus"` — starts from
that function as ROOT makes it, over `(-1, 1)` with its standard parameters,
which is why `"R"` with one of those names fits over `(-1, 1)`, as in ROOT.
Any other formula is fitted over the object's own range from its
`parameters=`, or zeros.

**Linear least squares.** A function linear in its parameters, fitted by a
chi-square without an option that needs Minuit and without x errors, is
solved exactly, as `TLinearFitter` solves a `polN`: the parameters, the
covariance and the chi-square to rounding, with a fixed parameter's term
moved to the other side. Whether it is linear is asked of the function
itself, by evaluating it, so `"[0]*sin(x) + [1]"` is solved exactly too,
where ROOT would give it to Minuit; the minimum is the one Minuit converges
to.

**What is recorded.** The function fitted — the one given, or ROOT's standard
one for a name — is left with the fitted parameters, their errors in
`fParErrors`, and `fChisquare`, `fNDF` and `fNpfits`; unless `N`, a copy of it
is put in the histogram's or graph's functions, replacing every function
there unless `+`, with its range set to the one drawn — the fit's range, or
the histogram's axis range, or a graph's frame — and sampled into `fSave`
over it as `TF1::Save` samples it: at the bin centres for a histogram over
more than `fNpx` times its lower end, at `fNpx + 1` points otherwise. A file
written with it is one ROOT reads as fitted. A `TF2` fitted to a `TH2` is
recorded the same way, but a histogram holding one cannot yet be written,
since no `TF2` layout is to hand to write it by.

**A function of your own.** ROOT's tools are handed an interface, not a
function: a macro derives a class from `ROOT::Math::IMultiGenFunction` (or
`IParamFunction` for one carrying parameters) and overrides `DoEval` — or
`DoEvalPar`, `Parameters`, `SetParameters` and `NPar`. A translated macro
derives from `ROOT.Math.IMultiGenFunction` and everything below it is ROOT's
own: `operator()` in terms of `DoEval`, `Gradient` in terms of `DoDerivative`,
`ParameterGradient` in terms of `DoParameterDerivative`, the `Par_i` names,
and the zero derivative ROOT answers when a function gives none. Every name
ROOT's `IFunctionfwd.h` and `IParamFunctionfwd.h` define is there —
`IMultiGenFunction`, `IGenFunction`, `IGradFunction`, `IMultiGradFunction`,
`IParamFunction`, `IParamMultiFunction`, `IParamGradFunction`,
`IParamMultiGradFunction` and the templated classes behind them, which take a
backend type they then ignore, as everything here is a double. `Functor`,
`Functor1D`, `GradFunctor` and `GradFunctor1D` are these interfaces too, so
`Minimizer` and `Fitter` take a Python function and a translated class alike,
and use the gradient of either only when it has one.

**A genetic search.** `ROOT::Math::GeneticMinimizer` is TMVA's genetic
algorithm — `GeneticAlgorithm`, `GeneticPopulation` and `GeneticRange`, draw
for draw, over the same `TRandom3` stream — for a function whose derivative is
noise or one with several minima a gradient search would miss. A coordinate
needs a range (`SetVariable` invents one fifty steps either side of the value,
as ROOT does), the least point found is `MinValue` and `X`, and there is no
error to give: `ProvidesError` is false and `Errors` is empty. Its settings are
ROOT's `GeneticMinimizerParameters` — three hundred points, a hundred
generations, a step moved by `0.95` as generations improve or not — and
`SetRandomSeed` makes a search repeatable; with ROOT's default seed of zero
each run draws its own, as ROOT's does.

**How close to ROOT.** `tgme.root`'s multigraph was fitted by ROOT 6.24 with
`mg->Fit("pol1", "FQ")`: three graphs, one without errors, one with
symmetric errors in x and y, one asymmetric in y. The chi-square here at
ROOT's parameters is ROOT's to the last bit, and refitted, the parameters
are ROOT's to a part in 10^10, the chi-square to 10^-15 and the errors to
10^-6: Minuit2, from ROOT's own starting point - `gROOT`'s `pol1` at its
standard parameters of one - took ROOT's steps. ROOT from 6.38 starts a
straight line through errors in x from an unweighted least-squares line
(`InitPolynom`); this starts it where 6.24 did, since that is the ROOT the
file came from. The linear fits are the normal equations' answer, to 10^-12.
ROOT's own documented numbers come out: `stress.cxx`'s integral of a fitted
triple Gaussian over `[-8, 6]` from `FillRandom` at seed 65539, 1923.74578
to within its tolerance of 10 (it is 0.9 off), PyROOT's fit of a Python
Gaussian to `FillRandom("gaus", 200000)` with its 96 degrees of freedom, and
the Minuit example `Ifit.C` that PyROOT's tests check, four parameters and
four errors to two decimal places. Where the fit is Minuit's and no ROOT
answer is to hand, the minimum is checked on a grid of the parameters by
brute force, and against the exact linear solution. A `TEfficiency::Fit`,
ROOT's binomial likelihood of an efficiency, is not here.

## Drawing

ROOT draws on a `TCanvas`; one saved in a file draws as it was (see
[Canvases](#canvases)). Everything else draws through the libraries Python
already draws with — matplotlib, plotly and bokeh — or in plain characters, and everything drawn has the
same `plot()`:

```python
ax = f["h_pt"].plot()  # ROOT's default: HIST, or E once it keeps Sumw2
f["h_pt_mc"].plot(option="HIST SAME", color="kRed+1", label="MC")
ax.figure.savefig("pt.pdf")

fig = f["h2"].plot(backend="plotly", option="LEGO2Z")  # turn it round in a notebook
xrdroot.plot.set_backend("bokeh")  # from now on, unless a call says otherwise
print(f["h_pt"].plot(backend="text"))  # a terminal, a log, a CI transcript
```

`obj.plot(ax=None, backend=None, option="", **style)` is the same on a
histogram, profile, efficiency, graph (plain, with errors, asymmetric or in
layers), multigraph, stack and function, and `xrdroot.plot.plot(obj, ...)`
is the same again. What comes back is the backend's own object — matplotlib
`Axes`, a plotly `Figure`, a bokeh `figure`, a `str` — so styling, saving
and laying out carry on with the library's own calls, and `ax=` draws onto
one you already have. Only the text backend needs nothing installed;
`pip install xrdroot[plot]`, `[plotly]`, `[bokeh]` and `[hep]` (mplhep)
bring the others, and one that is missing is refused with the command that
installs it.

What is drawn does not change with the backend. The object becomes a
picture first — its layers of steps, points, bands, curves and shaded
cells, and the frame round them (`xrdroot.plot.picture(obj, option)` shows
it) — and every backend draws that picture. The look is ROOT's, read off
the object: `fLineColor`, `fFillStyle`, `fMarkerStyle` and the rest,
through ROOT's own colour table (indices 0–50, the pretty palette, the
Petroff sets and the colour wheel, `kRed+1` and all, to the bit) and its
markers; a fit hung on a histogram or graph is drawn over it in its red, as
ROOT draws it, unless the fit was made with option `0`.

### Options

Options are ROOT's, in any case and run together as ROOT takes them
(`"E1SAME"`, `"colz"`). One this does not draw is refused by name with why,
and so is one that means nothing for the object — `COLZ` on a 1-D
histogram — rather than being quietly ignored.

| ROOT | What it draws | Here |
| --- | --- | --- |
| *(none)*, 1-D | `HIST`, or `E` once `Sumw2` is kept; a profile `E` | same, with fits drawn |
| *(none)*, 2-D | `COL` | `COLZ`: the colours need their scale |
| *(none)*, graph | `ALP`, or the graph's `fOption` | same |
| *(none)*, efficiency | `AP`, or `COLZ` in 2-D | same |
| *(none)*, TF1 / TF2 | a line / `CONT3` lines | same, at `fNpx` (and `fNpy`) points |
| `HIST` | the outline, and no fits | steps |
| `E`, `E0`, `E1` | error bars; `E0` for empty bins too, `E1` with ticks | same; `X0` drops the x bars |
| `E2` | error boxes | filled boxes and markers |
| `E3`, `E4` | a band through the bars' ends, `E4` smoothed | same |
| `P`, `*`, `L`, `C` | markers, stars, a line, a smooth line | same |
| `B` | bars | same |
| `TEXT`, `TEXTnn` | the values, at `nn` degrees | same |
| `COL`, `COLZ` | shaded cells, with the scale | same; empty cells unpainted |
| `BOX` | a box per cell, as big as its content | same |
| `CONT`, `CONT0`–`CONT4` | filled bands; `CONT1`–`3` lines | same, `levels=` of them |
| `LEGO`, `SURF` (and their numbers) | 3-D blocks, a surface | matplotlib 3-D axes, plotly surfaces; bokeh refuses |
| 3-D histogram, `BOX`, `ISO` | boxes, iso-surfaces | plotly markers, isosurfaces; the others refuse |
| `A`, `2`, `3`, `4`, `X`, `Z` (graphs) | axes, error boxes, bands, no bars, no ticks | same |
| `SAME` | onto the current pad | onto what that backend last drew on |
| `NORM` | scaled to a sum of one | same; refused for a profile's means |
| `FUNC` | the fits alone | same |
| `NOSTACK`, `NOSTACKB` (stacks) | overlaid, side by side | same |
| `PLC`, `PMC`, `PFC` | colours from the palette | same, spread across it |
| `LOGX`, `LOGY`, `LOGZ` | not options: set on the pad | `logx=True`, `logy=True`, `logz=True` |
| `SCAT`, `ARR`, `PIE`, `POL`, `CYL`, `SPH`, `PSR`, `CANDLE`, `VIOLIN`, `TRI`, `SPEC`, `GL…`, `E5`, `E6`, `HBAR`, `PADS` | — | refused, each with why |

### Style keywords

`color`, `linewidth`, `linestyle`, `fill`, `alpha`, `hatch`, `marker`,
`markersize`, `markercolor` and `label` restyle the marks — a colour may be
ROOT's (`2`, `"kAzure-3"`) or any the backend knows, a marker ROOT's style
number (`20`) or a shape; `title`, `xlabel`, `ylabel`, `zlabel`, `logx`,
`logy`, `logz`, `xlim`, `ylim`, `legend` and `grid` set the frame;
`palette` shades a grid (`"bird"`, ROOT's default, `"viridis"`, or a colour
map of the backend's), and `levels` counts contours. Any other keyword is
the backend's own and is handed to its call for the first layer, so
`zorder=3` reaches matplotlib and `opacity=0.5` plotly.

### Ratios, comparisons and stacks

```python
upper, lower = xrdroot.plot.ratio(data, mc, labels=["data", "MC"])  # TRatioPlot
fig = xrdroot.plot.ratio(h, h.functions[0], "diffsig", backend="plotly")  # pulls
ax = xrdroot.plot.compare([h_2016, h_2017, h_2018], norm=True)
ax = xrdroot.plot.stack([ttbar, wjets, qcd], ["tt", "W+jets", "QCD"])
data.plot(ax=ax, option="E SAME", label="data")
```

`ratio` is `TRatioPlot`: the two above, their ratio below on a shared x
axis about a dashed line — `divsym` (the default) with the errors of both as
`TH1::Divide` gives them, `pois` with the interval on a ratio of two counts
as `TGraphAsymmErrors::Divide` gives it, `diff` and `diffsig`. Against a
function it is the residuals or the pulls of a fit. matplotlib gives back
the two axes, plotly one figure of two rows, bokeh a column of two figures.
`compare` overlays several things in colours told apart — ROOT's ten
Petroff colours unless told — with a legend; `stack` piles histograms as
`THStack` does, each filled, the first at the bottom, and takes a stack's
options (`NOSTACK`, `NOSTACKB`). A `THStack` read from a file draws itself
the same way.

### Styles and labels

```python
ax = h.plot(style="ROOT")  # built in: ROOT's ticks, frame and axis titles
upper, lower = xrdroot.plot.ratio(data, mc, style="CMS")  # mplhep's
xrdroot.plot.label(upper, "CMS", "Preliminary", lumi=138, energy=13)
xrdroot.plot.use_style("ATLAS")  # every matplotlib plot from now on
```

`style="ROOT"` needs nothing installed and styles plotly and bokeh too;
`"CMS"`, `"ATLAS"`, `"LHCb"`, `"ALICE"` and the rest are mplhep's, for
matplotlib, and refused with the install command when mplhep is not there.
`label` writes the experiment in bold, its text after it, and the
luminosity and energy on the right, on whichever backend drew the plot.

### Notebooks

Left at the end of a Jupyter cell, a histogram, graph, profile, efficiency,
stack or function shows as its picture — a small SVG, drawn on a figure
pyplot never hears of so it is not shown twice, or plotly's HTML when
plotly is the backend set. Showing never fails a cell: whatever goes wrong
falls back to the picture in characters, and then to the `repr`. A tree, a
chain, an RNTuple and a directory show as a table of their branches, files,
fields or keys — names, types, entries, classes and cycles — made from
what was read when they were opened, without reading a basket.

### Characters

`text()` is the plainest picture of all, and needs nothing:

```python
print(f["h1d"].text())  # one line per bin: its edges, a bar and the value
print(f["h2d"].text())  # a shaded grid, y upward
print(f["tge"].text())  # a grid of stars with the axis ends labelled
```

A 3-D histogram has no honest flat picture in characters or in
matplotlib, and says to slice `values()` down or draw it with plotly.

## Canvases

A `TCanvas` saved in a file reads as a `Canvas`, and draws the way it looked
in ROOT: a matplotlib figure the canvas's size, one axes per pad, and in each
the things the pad drew, each with the option it was drawn with.

```python
c = f["c1"]
c.width, c.height, c.title  # fCw and fCh, in pixels
[pad.name for pad in c.pads]  # the pads inside it, which may hold pads of their own
[(type(obj).__name__, option) for obj, option in c.primitives]  # what it drew, and how
c.save("c1.png")  # or .pdf, .svg - whatever matplotlib writes
fig = c.plot()  # the figure itself, to keep styling
```

**What is read.** The canvas — its size, its window and its flags, which
`TCanvas::Streamer` writes in an order of its own that no file describes —
and the pad under it: where each pad sits (`fXlowNDC`, `fWNDC`...), its
margins, its range in the units of its axes (`fX1` to `fY2`) and the frame's
as last drawn (`fUxmin` to `fUymax`), `fLogx`/`fLogy`/`fLogz`,
`fGridx`/`fGridy`, `fTickx`/`fTicky`, its fill and border. A pad's list of
primitives keeps the option beside each entry — `"hist same"`, `"ap"`,
`"colz"` — as `Pad.primitives`, a list of `(object, option)`; the list
itself, anywhere in any file, is a `list` that carries them as `.options`.
Histograms, profiles, graphs, stacks, multigraphs and functions come back as
the classes they always are. The drawing classes — `TFrame`, `TPave`,
`TPaveText`, `TPavesText`, `TPaveLabel`, `TPaveStats`, `TPaletteAxis`,
`TLegend` and `TLegendEntry`, `TText`, `TLatex`, `TLine`, `TArrow`, `TBox`,
`TWbox`, `TEllipse`, `TArc`, `TCrown`, `TMarker`, `TPolyLine`, `TPolyMarker`,
`TGaxis` and `TColor` — come back as a
`Primitive`: the class, and its members by name however deep in its bases
ROOT keeps them (`text["fTextSize"]`). The colours a canvas saved with it,
its `ListOfColors` and palette, are used to draw it and kept out of
`primitives`.

**What is drawn**, and by what option. The data — histograms, profiles,
graphs, multigraphs, stacks and functions — is drawn as [Drawing](#drawing)
draws it: the option the pad kept, read the same way, the same attributes
read off the object, the same layers, onto the pad's axes. What a pad adds:

| Class | Drawn as |
| --- | --- |
| data | onto the pad's frame, whose range, scales and titles are the pad's; each graph of a multigraph by the option it was added with, and the multigraph's fits over them; in the colours and palette the canvas saved, when it saved any |
| `COL`, `COLZ` | a two-dimensional histogram's bins as `PaintColorLevels` shades them: each a box of whole pixels in the palette's colour for its level, of `gStyle`'s twenty or those `SetContour` asked for or gave, from the histogram's minimum to its maximum, in logarithms on a pad drawn `SetLogz`; a bin nothing was filled in is left bare. With `Z`, the scale beside the frame as `TPaletteAxis` paints it, the levels as boxes and their axis — where a saved `TPaletteAxis` was, along the bottom if that is wider than it is tall, and with `CJUST` each level labelled where it starts |
| `TEXT` | each bin's content at its middle, in `gStyle`'s text font at two hundredths of the pad for each unit of the marker's size; over a one-dimensional histogram's bin and on end, unless `TEXTnn` says an angle |
| stats box | a saved `TPaveStats` with the lines it was saved with, a name on the left and its value on the right; a histogram saved without one, not drawn `SAME` nor told `kNoStats`, gets `gStyle`'s — its name, entries, mean and standard deviation (`SetOptStat(1111)`). Its lines are `PaintStat`'s to the space: along each axis of two or three, a profile's of what it averages as well, errors for a digit of 2, and what lies round a two-dimensional histogram in its eight places |
| title | the `title` pave a drawn pad saved; one saved undrawn gets its histogram's or graph's title at the top, as `gStyle` puts it |
| `TText`, `TLatex` | at `fX`, `fY` in the axes' units or, `SetNDC`, the pad's fractions; `TLatex`'s `#` mathematics laid out as `TLatex` lays it out — Greek letters and symbols from the Symbol font, `^{}` and `_{}`, `#sqrt` and `#sqrt[n]`, `#frac`, `#splitline`, `#sum` and `#int` with their limits, `#bar` and the other accents drawn as lines, `#left` and `#right` brackets grown to fit, `#it`, `#bf`, `#font`, `#color`, `#scale`, `#kern`, `#lower` — and a string whose braces do not match drawn as nothing, as ROOT draws it |
| `TLine`, `TArrow`, `TBox`, `TEllipse`, `TArc`, `TCrown`, `TMarker`, `TPolyLine`, `TPolyMarker` | as their attributes say; an arrow's head by its `fOption` (`"|>"`, `"<|>"`, `"->-"`...), an ellipse's or a crown's slice by `fPhimin` and `fPhimax`, a polyline filled when drawn `f`, a box outlined only when it is hollow |
| `TGaxis` | as `TGaxis::PaintAxis` draws one, and a frame's axes too: a line graduated from `fWmin` to `fWmax` in round steps as `fNdiv` asks (`THLimitsFinder`'s), logarithmically for `G` in `fChopt`, its ticks on the side `+` or `-` names and its labels opposite (or with them, `=`; none, `U`), a common `×10^n` where the labels would be long, its title at its far end |
| `TPave`, `TPaveText`, `TPaveLabel`, `TLegend` | the box, its border and shadow (on the sides `fOption` names), and its lines stacked in it, or its entries in `fNColumns` columns as wide as their widest labels, each a symbol — `l` line, `p` marker, `f` fill, `e` error bar, `h` a header of its own row — drawn in the style of the thing it stands for |
| `LEGO`, `SURF` | a two-dimensional histogram as `THistPainter::PaintLego` and `PaintSurface` draw it: seen from the pad's `fTheta` and `fPhi` through `TView3D`, its blocks or its mesh drawn front to back with the lines behind them hidden (`TPainter3dAlgorithms`' moving screen), the box's back walls lined at the z axis's divisions, and its three axes along the box's nearer edges. `SURF1` to `SURF7` and `LEGO1` to `LEGO4` fill the faces as ROOT does, by height in the palette's colours, in the fill colour, or lit by a lamp (`SURF4`), with `Z` for the scale, `FB` and `BB` without the box's front or back, `0` without empty blocks, `SAME`, and a `TCutG` by name in square brackets; on logarithmic axes too |
| three dimensions | a `TH3` drawn `LEGO` or `BOX` as `PaintH3BoxRaster` draws it, a box in each bin as big as the cube root of its share of the highest, hidden lines hidden by the raster screen; drawn `ISO`, the surface where its contents cross their mean, lit as `PaintH3Iso` lights it and filled in 28 shades of its fill colour - found through tetrahedra where ROOT uses its own marching cubes, so its triangles differ a little |
| `CONT`, `CONT4` | the levels filled in their colours: what each level's joined segments go round, one over another, or each band of heights between the bins' centres |
| `CONT1`, `CONT2`, `CONT3` | contour lines as `PaintContour` finds them, cell by cell of the bins' centres at `gStyle`'s twenty levels: each level in its palette colour, its line style, or all in the histogram's own line |

Colours are ROOT's by index, from the table [Drawing](#drawing) uses —
ROOT's own, `kOrange` to `kPink` and all — and a canvas saved with its
colours draws in those. Line styles, marker styles and sizes, fill styles (hollow, solid, the 3000s as
hatches, the 4000s as transparency), fonts (family, italic, bold) and
alignment are ROOT's numbers translated; a size is in pixels for a font of
precision 3 and a fraction of the pad's shorter side otherwise, the figure
drawn at 100 dots to the inch so that one of ROOT's pixels is one of its.
Text left at size 0 in a pave or a legend is sized to fit, as ROOT sizes it.

**How it is drawn**, to be ROOT's picture pixel for pixel where it can. ROOT
draws a canvas saved as a PNG in batch through `TImageDump`, and so does
this, onto matplotlib's Agg: every point is rounded to a whole pixel as
`TImageDump` rounds it, and every line is set pixel by pixel as `TASImage`
sets it — straight runs as runs, slopes by Bresenham's walk, wide lines with
a square brush, dashes a quarter of `TStyle`'s lengths — rather than
stroked. A marker is `TImageDump`'s shape for its style, at its size in whole
pixels. Text is placed as FreeType places it for ROOT: unhinted, at
`TTF`'s size of the pad's shorter side times 0.93376, aligned by the glyphs'
advances and ascents. Saved as a PDF or an SVG, the same lines are stroked.

**Fonts.** ROOT's fonts 4x are TeX Gyre Heros, a Helvetica; 1x to 3x and 13x
FreeSerif, a Times; 8x to 11x FreeMono, a Courier; 12x and 15x its Symbol.
None of them is shipped here, and none is needed: each is the first
TrueType face installed of a list with the same widths - for 4x `TeX Gyre
Heros`, `Nimbus Sans`, `Helvetica`, `Arial`, `Liberation Sans`, `FreeSans`,
then `DejaVu Sans`, which matplotlib always has; the Times and Courier lists
are alike. Helvetica's widths are the ones the picture is laid out to; with
`DejaVu Sans`, which is wider, text is wider and what is sized to fit is
smaller. Greek letters and symbols come from a `Symbol` font when one is
installed (macOS has one with ROOT's advances), else from matplotlib's own
`STIX`.

**What is left out**, with a warning naming every one: a class the file
does not describe, or does but this does not draw — a `TButton`,
anything of a GUI — a three-dimensional histogram, and a function that
cannot be evaluated here. An option ROOT takes that is not drawn here
(`SCAT`, `*H`, the `[]` of an asymmetric graph) is drawn as the object would
be without it; each is said in the warning. `LEGO` and `SURF` are drawn
in three dimensions, and so is a three-dimensional histogram drawn `LEGO`,
`BOX` or `ISO`; one drawn with no option, a scatter of points in ROOT, is not. Writing a canvas is not supported; reading one never
stands in the way of writing what it drew.

`xrdroot.canvas.render(obj, path)` saves a `Canvas`, a `Pad`, or the members
of either as a dictionary, which is what a tool handed any object reaches for.

## A ROOT you can import

`import xrdroot.pyroot as ROOT` is ROOT's own Python namespace - the one a
PyROOT script is written against - over this library. Its classes have
ROOT's names, take ROOT's arguments in ROOT's order with ROOT's defaults, and
print what ROOT prints; underneath, each keeps the xrdroot object it stands
for in `._xrd`, so a `TH1F` is a `Histogram`, a `TGraph` a `Graph`, a `TF1`
a `Function`, and everything written, fitted or drawn is done by the rest of
the library.

```python
import xrdroot.pyroot as ROOT

f = ROOT.TFile("hsimple.root", "RECREATE", "Demo ROOT file with histograms")
hpx = ROOT.TH1F("hpx", "This is the px distribution", 100, -4, 4)
hprof = ROOT.TProfile("hprof", "Profile of pz versus px", 100, -4, 4, 0, 20)
for i in range(25000):
    px, py = ROOT.gRandom.Rannor()              # or Rannor(a, b) into ctypes doubles
    hpx.Fill(px)
    hprof.Fill(px, px * px + py * py)
r = hpx.Fit("gaus", "S")                         # prints ROOT's fit summary
print(r.Parameter(2), hpx.GetFunction("gaus").GetChisquare())
f.Write()                                        # every histogram booked since the file opened
f.ls()
f.Close()
```

**Where things are kept.** As in ROOT, a histogram made while a file is
open is kept in that file's directory - `gDirectory` - and `Write()` writes
what the directory holds; made with no file open, it is kept in `gROOT`,
where `gROOT.FindObject("hpx")` finds it. One made with a name already kept
there replaces it, with ROOT's `Replacing existing TH1F: hpx (Potential
memory leak)` on standard error; `SetDirectory(ROOT.nullptr)` keeps it
nowhere, and `TH1.AddDirectory(False)` stops the keeping altogether. A
`ROOT.Experimental.DisableObjectAutoRegistration()` stops a newly booked
histogram joining the current directory until `EnableObjectAutoRegistration()`
turns ROOT 6.40's default back on; `THLimitsFinder.OptimizeLimits` exposes the
axis limits finder `BufferEmpty(action)` uses to give an unranged axis its bins.
`TF1` goes into `gROOT.GetListOfFunctions()`, so `FillRandom("myfunc")` and
`Fit("myfunc")` find it by name. `TFile.Get` hands back ROOT's classes - a
`TH1F` read is a `TH1F` - and keeps a histogram or tree it read, so a second
`Get` is the same object; `f.hpx` is `f.Get("hpx")`, as in PyROOT.
`TFile("x.root", "READ" | "RECREATE" | "UPDATE" | "NEW")` reads with
`open_root`, writes with `create` and adds with `update`, any URL they take,
and a file that will not open is a zombie with ROOT's error, `TFile.Open`
handing back `None`.

**What prints.** `Print` and `ls` print what ROOT prints for the common
cases - `TH1.Print Name  = h, Entries= 1, Total sum= 1` and its bins with
`"all"`, a graph's `x[0]=1, y[0]=2`, `TFile**`/`TFile*` and each `KEY:` line
with `[current cycle]` and `[backup cycle]`, the `Formula based function:`
of a `TF1`, a `TLorentzVector`'s `(x,y,z,t)=(...)`, `TStopwatch`'s `Real
time 0:00:01, CP time 0.990` - and each was checked against ROOT 6.40. ROOT's
messages go to standard error as `Warning in <TROOT::Append>: ...`,
`gErrorIgnoreLevel` obeyed.

**Numbers ROOT's way.** `gRandom` is `xrdroot.random.gRandom`, so the same
seed gives ROOT's draws, and `FillRandom` and `GetRandom` take theirs from it
as ROOT does. Statistics honour an axis's range as ROOT's do - after
`GetXaxis().SetRangeUser(a, b)`, `GetMean`, `GetStats` and `Integral` are of
the bins in it - and `UnZoom`, like ROOT's, needs a pad. A projection is of
the bins selected, too: `TH2::ProjectionX`/`Y`, `TH3::Project3D` and
`TH3::ProjectionX`/`Y`/`Z` keep an axis over its range and sum one over its
range, with ROOT's `e`, `o`, `NUF` and `NOF`, and their bins, entries and sums
were checked against ROOT 6.40.04 with and without ranges and weights.
`delete h` takes a histogram out of its directory, as `TH1::~TH1` does, so the
next one booked under its name replaces nothing and draws no warning. `TMath` is the whole of ROOT's
commonly used set (`Prob`, `Gaus`, `Landau`, `Poisson`, `BinomialI`,
`StudentQuantile` by Hill's algorithm as ROOT's, `KolmogorovTest`, `Median`,
`RMS` with ROOT's `n - 1`, `Sort`, `BinarySearch`, `Nint` rounding halves to
even...) and `ROOT.Math` MathCore's distributions (`normal_cdf`,
`chisquared_cdf_c`, `tdistribution_quantile`, `gamma_pdf`, `poisson_cdf`,
`beta_quantile`...), all checked against what ROOT 6.40 answers. Every
`ROOT.Math` function, the Legendre polynomials among them, may be written in
a formula too, as C++ lets ROOT's be: `TF1("f", "ROOT::Math::normal_pdf(x,
[0], [1])", -5, 5)`. A histogram filled by label is one of categories, as in
ROOT: a new label takes the next free bin, a full axis doubles, and
`LabelsDeflate` and `LabelsOption("a")` trim and sort it. Its axis is drawn with the names
flat, aslant or on end, as `LabelsOption("h")`, `"v"`, `"u"` or `"d"` says; `TEXT` writes
numbers in `gStyle.SetPaintTextFormat`'s format, and a y title of offset 0 clears the labels.

| What | ROOT's names here |
| --- | --- |
| objects | `TObject` (`GetName`, `ClassName`, `IsA().GetName()`, `InheritsFrom`, `Clone`, `Copy`, `Draw`, `DrawClone`, `Print`, `ls`, `Write`, `SaveAs`, bits), `TNamed`, `TClass`, the `TAttLine`/`TAttFill`/`TAttMarker`/`TAttText` setters and getters - kept in the xrdroot object's own members - and every `EColor`, style, palette and `kTRUE`/`kFALSE` as ints, so `kRed + 2` is 634 |
| the session | `gROOT` (`SetBatch`, `IsBatch`, `GetListOfFiles`/`Canvases`/`Functions`/`Styles`, `FindObject`, `GetFunction`, `SetStyle`, `ProcessLine` and `gInterpreter.Declare` through `xrdroot.pycint`, `Reset`, `GetVersion` as `6.40.04`, `GetTutorialDir` from `$ROOT_TUTORIAL_DIR`, `GetDataDir` as `$ROOTSYS` or `.`), `gDirectory`, `TDirectory.TContext`, `gSystem` (`Load` and `AddIncludePath` succeed and do nothing; `Getenv`, `Setenv`, `Exec`, `AccessPathName` - true when the path is **not** there, as ROOT's is - `mkdir`, `Which`, `BaseName`, `DirName`, `ProcessEvents`, `Sleep`...), `ROOT.ROOT.EnableImplicitMT`, `TSeqI`, `Float_t`/`Int_t` and the other number types as casts, `TDataType.GetType(typeid(T))` over `EDataType`'s codes, which are also the bare `kInt_t`, `kBool_t` and their kin, `Info`/`Warning`/`Error`, `SetOwnership`, `nullptr` |
| ROOT's own utilities | `ROOT.TMetaUtils.GetCppName(out, text)` - a name made of the letters ROOT spells each character C++ would not take as, so `+` is `pL` and `<` `lE` - `GetRealPath(path)`, `ROOT.FoundationUtils.GetCurrentDir()` (the working directory with the separator on the end), `gCling` (null, there being no cling here - `gInterpreter` is the interpreter), POSIX's `symlink` from `<unistd.h>`, and `ROOT/StringUtils.hxx`'s `Split(text, delims[, skipEmpty])`, `Join(sep, strings)` and `Round(value, error[, cutoff[, delim]])` - the last printing a value and its uncertainty to the error's significant digits, `110.0#pm0.2` and `(1#pm2)*1e3` - with `CanConvertEnvValueToBool`/`ConvertEnvValueToBool` for an environment variable read as a flag |
| text and time | `TString` (a string that changes in place: `ReplaceAll`, `Append`, `ToLower`, `Contains`, `Tokenize`, `Form`, `TString.Format`...), `Form` and `Printf` with `printf`'s formats, `TStopwatch`, `TBenchmark`/`gBenchmark`, `TDatime`, `TUUID` (made from the time, or at random by `UUIDv4`), `TEnv` (`gEnv`, and a named one reading `$ROOTENV_USER_PATH`'s or the home directory's file, then the working directory's, with `SaveLevel`) |
| files | `TFile`, `TMemFile` (a file written in memory, `GetSize`, `CopyTo`, and read back from its bytes), `TDirectoryFile` (`Get`, `d["name"]` - kept in `_cached_items` once found - `GetListOfKeys`, `GetKey`, `mkdir`, `cd`, `GetDirectory`, `Write`, `WriteObject`, `ls`, `Close`, a context manager), `TKey` (`GetName`, `GetClassName`, `GetCycle`, `ReadObj`), `gFile` (the file of the directory last gone into, null once it closes); `TNamed`, `TObjString`, a bare `TObject` and a `TList` of them are written and read back; `RCompressionSetting` and `ROOT::CompressionSettings`, and `TBranch::SetCompressionSettings` for one branch's baskets |
| web files | `TWebFile` - what `TFile.Open` hands back for an `http` or `https` URL, and `TWebFile(url)` itself - a ROOT file read over HTTP a range at a time, several ranges in one request where the server answers them in parts and one at a time otherwise, the whole file kept in memory (up to ROOT's 500 MB `fgMaxFullCacheSize`) where a server ignores `Range`, with `GetSize`, `IsOpen`, `Seek`, `ReadBuffer`, `ReadBuffers`, `SetProxy`/`GetProxy` and the `NOPROXY` option, and every writing mode - `RECREATE`, `UPDATE`, `CREATE`, `NEW` - refused in a sentence that says why, by `TFile`, `TFile.Open` and `TWebFile` alike; `TCurlFile` (the libcurl-backed subclass, with `TCurlFile`'s diagnostics and `Cp`), and `ROOT.Internal.RRawFileCurl`, `RCurlConnection`, `RS3Credentials` and `EHTTPCredentialsType`, whose S3 credentials from `S3_ACCESS_KEY`/`S3_SECRET_KEY`/`S3_REGION` sign HTTP requests with AWS SigV4 |
| histograms | `TH1`/`TH2`/`TH3` in `C`, `S`, `I`, `L`, `F` and `D` (arguments by position or by name, `nbinsx=`...), `TProfile`, `TProfile2D`, `TProfile3D`: `Fill`, `FillN`, `Get`/`SetBinContent` and `Error` by global or per-axis bin, `GetBin`, `FindBin`, `GetMean`, `GetStdDev`, `GetRMS`, `GetEntries`, `Integral`, `IntegralAndError`, `GetMaximum`/`MaximumBin`, `SetMaximum`/`Minimum`, `Scale`, `Add`, `Multiply`, `Divide`, `Rebin`, `ProjectionX`/`Y`, `ProfileX`/`Y`, `Project3D`, `GetCumulative`, `Fit`, `GetFunction`, `FillRandom`, `GetRandom`, `KolmogorovTest`, `Chi2Test`, `Smooth`, `Sumw2`, `Reset`, `SetStats`, `Print`, `Interpolate` (between bin centres along each axis); `TAxis` (`SetTitle`, `SetRange`, `SetRangeUser`, `SetBinLabel`, `GetBinCenter`...); `THStack` (`GetMinimum`/`GetMaximum` of the stacked sum or, with `"nostack"`, of each, `"e"` reaching out by the errors); `SetBins`, `Rebin2D`, `Rebin3D`; `TProfile2Poly`; UHI's `values()`, `variances()`, `h[...]` (below) |
| graphs | `TGraph`, `TGraphErrors`, `TGraphAsymmErrors` (`SetPoint` past the end grows it, `GetPoint`, `GetX`, `SetPointError`, `Eval`, `Fit`, `GetHistogram` - ROOT's frame, a tenth wider than the points), `TMultiGraph` |
| functions and fits | `TF1`, `TF2`, `TF3`, `TFormula` - from a formula, or from a Python `fn(x, p)` as PyROOT calls it - with `SetParameters`, `SetParNames`, `SetParLimits`, `FixParameter`, `Eval`, `Integral`, `Derivative`, `GetMaximumX`, `GetX`, `GetRandom`, `Moment`; `TFitResultPtr` and `TFitResult` (`Parameter`, `ParError`, `Chi2`, `Ndf`, `Prob`, `GetCovarianceMatrix`, `Print`); `TVirtualFitter.GetFitter().GetConfidenceIntervals`, the latest fit's band; `IntegralError`; `TEfficiency`; `TF2`/`TF3`'s `Save` and `GetSave` (the function sampled on a grid and interpolated linearly) |
| mathematics | `TMath`, `ROOT.Math` (its distributions, `MinimizerOptions`, and GenVector's `PtEtaPhiMVector`, `PxPyPzEVector`, `XYZVector`... kept in their own coordinates and printed as `operator<<` prints them, with `VectorUtil`), `TVector2`, `TVector3`, `TRotation`, `TLorentzVector`, `TRandom`, `TRandom1`, `TRandom2`, `TRandom3`; `ROOT::Minuit2`'s own interface - `FCNBase`, `FCNGradientBase`, `MnUserParameters`, `MnMigrad`, `MnSimplex`, `MnMinimize`, `MnScan`, `MnHesse`, `MnMinos`, `MnContours`, `FunctionMinimum`, `VariableMetricMinimizer`... - driving Minuit2's C++ as iminuit binds it, so the calls and values are ROOT's |
| particles | `TDatabasePDG` (`Instance`, `GetParticle` by code or by name, `AddParticle`, `AddAntiParticle` with ROOT's warnings, `ParticleList`, `Print`) over ROOT 6.40.04's own `etc/pdg_table.txt`, committed beside this module as `pdg_table.tsv` and read once - the names, codes, masses, widths, charges, classes, tracking codes and decay channels, the antiparticle's channels the charge conjugate of its own, so what a pion weighs is answered without ROOT installed; `TParticlePDG` (`Mass`, `Width`, `Lifetime`, `Charge`, `Stable`, `ParticleClass`, `TrackingCode`, `AntiParticle`/`SetAntiParticle`, `NDecayChannels`, `DecayChannel`, `AddDecayChannel`, `Print` and `PrintDecayChannel`, line for line ROOT's) and `TDecayChannel`; `TParticle` - both of ROOT's constructors and its copy, `GetPdgCode`/`SetPdgCode`, `GetPDG`, `GetMass`, `GetCalcMass`, `GetName`/`GetTitle` (the PDG's, or `XXX` for a code the table has not got), mothers and daughters, `Px`/`Py`/`Pz`/`Energy`/`P`/`Pt`/`Eta`/`Y`/`Phi`/`Theta`/`Ek`/`R`/`Rho`, `PhiX`/`PhiY`/`PhiZ` and `ThetaX`/`ThetaY`/`ThetaZ`, `Vx`/`Vy`/`Vz`/`T`, `Momentum`, `ProductionVertex`, `SetPolarisation`/`GetPolarisation`, `Print` - written and read with ROOT's own description of the class, so a `TClonesArray` of them in a tree is ROOT's file, whole or split - a split one is a branch per member, `particles.fMother[2]` among them, each object contributing the two numbers its `fLen` says, which `Branch(name, clones)` writes and the split level 0 instead writes whole, as ROOT does; `TParticle::Phi()` gives `TLorentzVector::Phi()`'s angle, where ROOT's own adds a full turn to a negative one, and `PhiZ()` is ROOT's `[0, 2 pi)` form; and `TGenPhaseSpace` (`SetDecay` with its constant or `"Fermi"` weight, `Generate`, `GetDecay`, `GetNt`, `GetWtMax`), GENBOD drawing from `gRandom` in ROOT's order so one seed gives ROOT's events and weights; `TPythia8` (the `pythia` extra) - Pythia 8 itself, as its authors publish it for Python, configured by `ReadString`, `ReadConfigFile` and `Initialize` and read by `ImportParticles` into a `TClonesArray` of `TParticle` numbered as ROOT numbers them, `EventListing`, `PrintStatistics` and the rest its own listings: a seed gives ROOT's events when both have the same Pythia, which for ROOT 6.40.04 is 8.312; and `TGenerator`, the base a generator of a macro's own has |
| containers | `TList`, `TObjArray`, `THashList`, `THashTable`, `TIter` - each with a Python list's `append`, `extend`, `remove`, `count`, `+` and `*`, and the ordered ones `insert`, `pop`, `reverse`, `sort`, `index` and `[i]`/`[i:j:k]` to read, assign and delete - `TObjString` (compared, measured and shown as its string); `Write` puts a collection under one key with `TObject::kSingleKey` and each object under its own without; `TRef`, `TRefArray` and `TProcessID` (an object numbered by its process when a reference is made to it, found again by `GetObject` - in memory, or read from a file beside the reference, ROOT's `ProcessID` records written and read both ways; `SetAction` with a command; `TTree::BranchRef` is refused); `TBits` (grown, searched, combined and shifted as ROOT's, `operator<<` and all); `TParameter<T>` of a `double`, `float`, `int`, `long`, `Long64_t` or `bool` (`ROOT.TParameter["double"]("lumi", 3.5)`: written, read, and merged by its `SetMergeMode`); `TVectorT[float]`, which is `TVectorD`; `TArray`s and `TVectorD` raise `IndexError` past their ends. A range over a collection gives each object the static type C++'s does, so `bcl->Class()` in `for (auto bcl : *list)` is `TObject::Class()` as ROOT has it, and `ROOT::Detail`'s `TRangeStaticCast<T>`/`TRangeDynCast<T>` - indexed by the class's name - say a type of their own, as `ROOT::RangeStaticCast<T *>`/`RangeDynCast<T *>` do for any range, a C array of pointers included |

**UHI, as PyROOT has it.** ROOT's histograms speak the
[Unified Histogram Interface](https://uhi.readthedocs.io) the way ROOT 6.40's
own pythonizations do, with ROOT's tags from `ROOT.uhi`, so `mplhep`, `hist`
and UHI's writers take them as they are:

```python
from ROOT.uhi import loc, overflow, rebin, underflow

h[3], h[loc(1.5)], h[underflow], h[len]  # one bin's GetBinContent; len is the overflow
h[2:8], h[::rebin(2)]                     # a new TH1D of the same name
h[::sum], h[0:len:sum]                    # Integral(0, nbins + 1), Integral(1, nbins)
h2[:, ROOT.uhi.sum], h3[::sum, :, :]     # ProjectionX(), Project3D("zy")
h[...] = counts                           # inside the flow; with two more, the flow too
h.values(), h.values(writable=True)       # the bins themselves: read-only, or not
h.kind, h.axes, h.variances(), h.counts()
json.dumps(h, default=uhi.io.json.default); ROOT.TH1D(ir); ROOT.TH1D._from_uhi_(ir)
```

A slice is ROOT's `ROOT::Internal::Slice`: what it leaves out is gathered
into the new histogram's first and last bins, not each axis's own flow, and
its statistics are made again from the bins (`ResetStats`). Two things are
better than ROOT's: a slice cuts the squares of the weights, and a profile's
weights, with its bins, where ROOT keeps stale ones; and a profile's
`variances()` and `counts()` are the variance of each bin's mean and its
effective entries, where ROOT's are not. Iterating gives every bin, the flow
too. A histogram of bytes, or a profile, gives its values as a copy and
refuses `writable=True`. A profile is written to UHI as a weighted mean but
not read back from one, and a `TProfile2Poly`, seen through the 100 by 100
grid every `TH2Poly` lays over its range, is neither sliced, set nor written.
`xrdroot.Histogram`'s own indexing, above, is UHI's standard one.

The namespace is put together from `xrdroot.pyroot.SUBMODULES`: this core,
the trees (`TTree`, `TChain`, `RDataFrame`...), the STL stand-ins, RDF and
the graphics, each a part of the kit that may or may not be installed. A
name ROOT has and none of them does is refused by name - `ROOT has
TGraphSmooth; xrdroot.pyroot does not yet` - so a script says exactly what it
missed.

## Canvases you draw on

`xrdroot.pyroot` is ROOT's own Python namespace, and its graphics are ROOT's
in batch mode: a macro makes a `TCanvas`, divides it, draws into its pads and
saves it, and the picture is drawn by the same code that draws a canvas read
from a file ([Canvases](#canvases)).

```python
import xrdroot.pyroot as ROOT

c = ROOT.TCanvas("c1", "Two views", 800, 400)
c.Divide(2, 1)
c.cd(1)
h.Draw("E1")                        # any object with an ._xrd draws as what it wraps
ROOT.gPad.SetLogy()
legend = ROOT.TLegend(0.6, 0.7, 0.88, 0.88)
legend.AddEntry(h, "data", "lep")
legend.Draw()
c.cd(2)
ROOT.TLatex().DrawLatexNDC(0.2, 0.8, "#sqrt{s} = 13 TeV")
ROOT.gStyle.SetOptStat("nemr")
c.SaveAs("views.png")               # .pdf .svg .eps .ps .jpg .gif too
c.Print("book.pdf[")                # a book of pages, as ROOT makes one
c.Print("book.pdf")
c.Print("book.pdf]")
```

**How a live pad is drawn.** A `TPad` keeps what a saved one holds - its
members by ROOT's names (`fXlowNDC`, `fLeftMargin`, `fLogy`, `fGridx`...) and
its primitives, each with the option it was drawn with - and when it is saved
it becomes the `Canvas` and `Pad` a file would have given: data as the
histogram, graph or function it wraps (`._xrd`), every drawing class as a
`Primitive` of its members. What ROOT adds when it paints a pad is made then,
from `gStyle`, the way `THistPainter` makes it: the `TFrame`; the `title`
pave at `TitleX`/`TitleY` by `TitleAlign`; the `TPaletteAxis` of a histogram
drawn with a `Z`, named `palette` and first in its `GetListOfFunctions()`,
whose label, title and tick settings are the histogram's z axis's; and a
`TPaveStats` after each histogram shown with its statistics, and each fitted
graph with `SetOptFit`, of the lines `PaintStat` writes
(`"Entries = 1000   "`), at `StatX`/`StatY`, `StatFontSize` tall per line -
two for a digit of 2 - and 1.8 times as wide for a fit. `Update()` makes them
at once, so `gPad.GetPrimitive("stats")` or
`GetListOfFunctions().FindObject("palette")` finds the box to move, and a box
moved keeps its place; the stats box keeps the options and formats it was
made with too. The colours a session makes and a palette
other than `kBird` go with the canvas as the colour tables a saved one
carries.

**Drawing.** `Draw` on anything - through the hook the core module's
`TObject.Draw` calls - puts it on the current pad, `gPad`, making ROOT's
default canvas `c1` (700 by 500) when there is none. Data drawn without
`SAME` clears the pad first, as `TH1::Draw` does: a histogram, function,
stack or efficiency always, a graph or multigraph when drawn with `A`; a
graph drawn alone draws its own axes. The frame is the first histogram's, or
a graph's drawn `A`, with an axis's `SetRangeUser` (its `fFirst`/`fLast`)
and `SetMinimum`/`SetMaximum` respected; `GetUxmin()` and the rest give it,
in powers of ten on a logarithmic axis as ROOT does. `DrawFrame` draws an
empty `hframe`, `Range` sets a pad's coordinates for what is drawn with no
frame, and `BuildLegend` makes a legend of what the pad draws.

**Sizes.** A canvas's window is the size it is made - `(w, h)`,
`(x, y, w, h)`, a form number, or `gStyle`'s `CanvasDefW` by `CanvasDefH` -
and its picture, as in ROOT's batch mode, is that less the window's
decoration: 4 pixels narrower and 28 shorter, so 700 by 500 saves as 696 by
472. A negative width asks for the picture itself to be that size.

**Pictures without a window.** `TWebCanvas` is ROOT's canvas drawn in a web
browser, and the browser window itself is refused in a full sentence;
`CreateWebCanvas` gives a canvas like any other, as it is in batch. Its batch
API is here, and produces pictures with the renderer `SaveAs` uses —
`TWebCanvas.ProduceImage(c, "x.png")` writes the bytes `c.SaveAs("x.png")`
writes, and its `width` and `height` ask for those many pixels instead of the
pad's size. `ProduceImages([c1, c2], "all.pdf")` writes a pad a page, and in a
picture format a numbered file each — `pad0.png`, `pad1.png`, or where the name
says `%d` or `%03d`, there; `BatchImageMode(n)` collects the pictures
`ProduceImage` is asked for and produces them together — announced then, as ROOT
announces them — as soon as the batch fills, or when a size no bigger than what
it holds is set, which is what `BatchImageMode(0)` flushes with, and
`BatchImageMode()` with no argument answers the size in force, which ROOT's own
cannot be asked for. `CreateCanvasJSON`
and `StoreCanvasJSON` write the canvas as ROOT's `TBufferJSON` writes a
snapshot: the wrapper `TCanvasWebSnapshot` round the pad's members in the order
ROOT streams them, the objects drawn listed in `fPrimitives` by class, name and
title at the kind ROOT sends a client that can paint the class, a pad `Divide`
made nested as the `TPadWebSnapshot` it is, and no painting commands anywhere —
the picture here is the renderer's, not a list of commands a browser replays —
at each of ROOT's four compact levels.
`SetCustomScripts`, `AddCustomClass`, `AddFont` and `IsReadOnly` keep what a
browser would be told and let in, and `AddFont`'s id is ROOT's own — the tens
digit the next of its TrueType range, the units the precision, so the first font
loaded is 232 — its text then drawn from the TrueType file (one of ROOT's own
`fonts` directory from the same face installed here, if there is no ROOT), with ROOT's errors
for a file that is not there, is empty or is not a `.ttf` or `.woff2`, and a
refusal in a sentence for the precision 0 ROOT answers with a bare index. A
font is read from wherever the name points, so the ROOT data `GetDataDir`
names — `$ROOTSYS` — is where ROOT's own `fonts/trebuc.ttf` and its kin are
found; an xrdroot with no `$ROOTSYS` has no such directory, and a macro that
loads those fonts says so as ROOT does when they are missing.

| What | ROOT's names here |
| --- | --- |
| canvases and pads | `TCanvas`, `TPad`, `gPad`: `cd`, `Divide`, `Draw`, `Clear`, `Close`, `Update`, `Modified`, `Paint`, `SetLogx`/`y`/`z`, `SetGrid`, `SetGridx`/`y`, `SetTicks`, `SetTickx`/`y`, `SetLeftMargin` and the other three, `SetMargin`, `SetFillColor`, `SetFrameFillColor` and the frame's line and border, `SetBorderMode`/`Size`, `Range`, `GetRange`, `GetUxmin`/`Uxmax`/`Uymin`/`Uymax`, `RangeAxis`, `XtoAbsPixel`, `XtoPixel`, `UtoAbsPixel`, `UtoPixel`, `AbsPixeltoX`, `PixeltoX` and the same of `Y` and `V`, `GetFrame`, `DrawFrame`, `BuildLegend`, `GetListOfPrimitives`, `FindObject`, `GetPrimitive`, `GetPad`, `GetMother`, `GetCanvas`, `SaveAs`, `Print`, `ls`, `Write` - the pad and what it draws as ROOT writes them, parallel coordinates with their entry list, so ROOT reads the file back and draws it; a canvas's `GetWw`/`Wh`, `GetWindowWidth`/`Height`, `SetCanvasSize`, `SetWindowSize` |
| pictures | `TImage`, `TASImage`, `TAttImage`, `TImagePalette`, `gHistImagePalette`, `gWebImagePalette`, `TImageDump`: `TImage::Create`, `Open`, `ReadImage` and `WriteImage` (PNG, JPEG, GIF and animated GIF, XPM, BMP, TIFF), `SetImage` of numbers and a palette, `FromPad`, `Draw` (`N`, `X`, `Z`, `T x,y,#tint`), `Zoom`, `Scale`, `Tile`, `Crop`, `Pad`, `Flip`, `Mirror`, `Merge` in the ways libAfterImage names, `HSV`, `Gray`, `Gradient`, `Bevel`, `Vectorize`, `FillRectangle`, `DrawLine`, `DrawRectangle`, `DrawBox`, `PutPixel`, `DrawText` from a font's file, `GetArgbArray` (the pixels themselves), `GetRgbaArray`, `GetArray`, `GetVecArray`; every pixel as ROOT has it. A colour is read by name too, which ROOT does only where there is an X11 display; polygons, curves, spans and blurs are refused |
| styles | `TStyle`, `gStyle`: a `Set` and `Get` for every field of ROOT's - `SetOptStat` (digits or `"nemruoisk"`), `SetOptFit`, `SetOptTitle`, `SetStatX`..., `SetTitleX`..., `SetTitleFontSize`, `SetLabelSize(size, "xyz")` and every per-axis field, `SetPadTickX`, `SetPalette(number or kBird, kRainBow...)` or colours of one's own; `set_style("Plain")` for `gROOT->SetStyle` - `Modern`, `Plain`, `Classic`, `Default`, `Bold`, `Video`, `Pub`, `ATLAS`, `BELLE2` |
| colours | `TColor(index, r, g, b)`, `TColor.GetColor(r, g, b)` or `("#rrggbb")` (an existing colour when there is one), `GetFreeColorIndex` (1179 at the start, as in ROOT), `CreateGradientColorTable`, `GetColorBright`/`Dark`/`Transparent`; `DefinedColors` (whether colours have been defined since it was last asked, counted as ROOT counts them: `1` makes it say yes always, `-1` counts afresh - a canvas written here carries the colours made whatever it says); the palettes `kDeepSea` to `kCividis` by name |
| text | `TText`, `TLatex`, `TMathText` (TeX's mathematics, `\frac` and all, set as ROOT's `mathtext` sets it): `DrawText`, `DrawLatex`, `DrawLatexNDC`, `DrawMathText`, `SetNDC`, `SetTextAlign`/`Size`/`Font`/`Angle`/`Color` |
| paves and legends | `TPave`, `TPaveText` (`AddText`, `AddLine`, `GetLine`, `SetAllWith`), `TPaveLabel` (`DrawPaveLabel`), `TPaveStats`, `TLegend` (`AddEntry(obj or name, label, "lpfe")`, `SetHeader`, `SetNColumns`, `SetBorderSize`, `SetMargin`), `TLegendEntry` |
| shapes | `TLine`, `TArrow`, `TBox`, `TWbox`, `TEllipse`, `TArc`, `TCrown`, `TMarker`, `TPolyLine`, `TPolyMarker`, `TGaxis`, and their `DrawLine`, `DrawBox`, `DrawArrow`, `DrawEllipse`, `DrawArc`, `DrawMarker`, `DrawPolyLine`, `DrawAxis` |
| the web canvas | `TWebCanvas`: `ProduceImage`, `ProduceImages`, `BatchImageMode`/`SetBatchImageMode`, `CreatePadJSON`, `CreateCanvasJSON`, `StoreCanvasJSON`, `ProduceJSON`, `IsCustomScripts`/`SetCustomScripts`/`GetCustomScripts`, `AddCustomClass`/`IsCustomClass`, `AddFont`, `IsReadOnly`/`SetReadOnly` - the browser window itself is refused, saying what to use instead |

Every drawing class takes its attributes from `gStyle` when it is made, as
ROOT 6's do - text in font 62, fills in colour 19 - and has the
`TAttLine`, `TAttFill`, `TAttMarker` and `TAttText` methods of its C++ class
and a `Set`/`Get` for each coordinate. A name ROOT has that is not here is
refused by name, `ROOT has TGraphSmooth; xrdroot.pyroot does not yet`.

`xrdroot.pyroot.graphics.compare_images(a, b)` says how alike two pictures
are - files or arrays - as their structural similarity, 1 for the same
picture: scikit-image's when it is installed, else the same formula in
NumPy.

## Geometry

A detector geometry is built as ROOT builds one - a `TGeoManager`, its
materials and media, shapes made into volumes, and volumes placed in
volumes by translations and rotations - and drawn in a pad as ROOT draws
one in batch: a wireframe of every visible volume in the pad's perspective,
each in its volume's line colour, style and width. The picture is pixel for
pixel ROOT 6.40's for its `rootgeom.C` tutorial, and for a tree of the
older `TGeometry` package's shapes, drawn from a macro or read back from
the file ROOT wrote it to.

```python
import xrdroot.pyroot as ROOT

geom = ROOT.TGeoManager("simple1", "Simple geometry")
vacuum = ROOT.TGeoMedium("Vacuum", 1, ROOT.TGeoMaterial("Vacuum", 0, 0, 0))
aluminium = ROOT.TGeoMedium("Al", 2, ROOT.TGeoMaterial("Al", 26.98, 13, 2.7))
top = geom.MakeBox("TOP", vacuum, 270, 270, 120)
geom.SetTopVolume(top)
bar = geom.MakeTubs("bar", aluminium, 5, 15, 5, 90, 270)
bar.SetLineColor(ROOT.kRed)
top.AddNode(bar, 1, ROOT.TGeoCombiTrans(10, 0, 0, ROOT.TGeoRotation("r", 90, 0, 0)))
geom.CloseGeometry()                 # counts nodes and levels, on standard error, as ROOT does
top.Draw()
ROOT.gPad.SaveAs("geometry.png")
```

**What is here.** Every `TGeo` solid ROOT tutorials build - boxes,
trapezoids, `TGeoArb8`, parallelepipeds, tubes and cones and their segments,
cut tubes, spheres, tori, elliptic tubes, paraboloids, hyperboloids,
polycones and polygons, extruded polygons, tessellated solids (from
Wavefront `.obj` files too) and Boolean composites, which are drawn as their
components are; `TGeoTranslation`, `TGeoRotation` (Euler's angles or
GEANT3's, and back), `TGeoCombiTrans`, `TGeoHMatrix`; `TGeoVolume`,
`TGeoVolumeAssembly`, `TGeoNode`, `TGeoIterator` and iterator plugins;
`InspectShape`, which prints any solid's numbers, and GEANT3's solids with a
size below zero, which `CloseGeometry` fits to the volume they are put in; the
visible depth and the visualisation options (`SetVisLevel`,
`SetVisOption`, `SetTopVisible`, `VisibleDaughters`); and the old package's
`TGeometry`, `TNode` with its seven visibility codes and `SetBomb`'s
exploded view, `TBRIK` and its kin, `TMaterial`, `TMixture`, `TRotMatrix`,
written to a file and read back as ROOT does both. A pad's 3-D
view - `TView::CreateView`, `SetRange`, `RotateView`, `Front`/`Top`/`Side`
- is shared with `TPolyLine3D` and `TPolyMarker3D`.

**Elements, radionuclides and what decays.** `gGeoManager->GetElementTable()` is
ROOT's `TGeoElementTable`: the 113 elements, and the 3,162 nuclides of ROOT's
own `RadioNuclides.txt`, found by name, number or ENDF code. A `TGeoMaterial`'s
radiation and interaction lengths are worked out as ROOT works them out, and a
`TGeoMixture` takes elements by weight or by number of atoms. A `TGeoElementRN`
decays through its `TGeoDecayChannel`s, `TGeoElemIter` walks its chains, and
`FillMaterialEvolution` and `DecayMaterial` give what a material becomes, from
the `TGeoBatemanSol` of each chain, which draws as a function of time.

**Geometries read from files.** `TGeoManager::Import("detector.root")`, or
`f.Get("name")` on its key, builds the geometry the file holds, each node where
its matrix - or, for a division, its pattern and slice - puts it, each volume
with the colours, line and visibility the file gave it, and each material with
its transparency. A division's pattern is its class (`TGeoPatternCylPhi` and the
rest), as ROOT's is. `DefaultColors` is ROOT 6.40's `TGeoColorScheme`: a volume
coloured by the kind of material its name says, else by its atomic number,
gases made see-through, in natural, flashy or high-contrast colours, with a
program's own hooks asked first. Drawing picks the visible depth as ROOT's
painter does: the deepest at which no more than `SetMaxVisNodes` (10000)
nodes are painted, until `SetVisLevel` fixes one.

**Geometries written to files.** `Export("detector.root")` writes the geometry as
ROOT does, member for member: elements and isotopes, materials, media, every
solid above, matrices, volumes with how often each is placed and which of its
daughters overlap, optical surfaces and the tables they refer to - and, for
the option `"v"` (the default), each volume's `TGeoVoxelFinder`, its daughters
sliced along each axis. One that was read is written as it was read. A volume
divided by a pattern, and the solids there is no class for (`TGeoHalfSpace`,
`TGeoScaledShape`), are refused by name. A tessellated solid's corners are
`ROOT::Geom::Vertex_t`, with a vector's arithmetic. A composite's expression
is read as ROOT's is: `+`, `-` and `*` are done in the order they are written.

**The OpenGL viewer.** `vol->Draw("ogl")`, or `gPad->GetViewer3D("ogl")`,
gives the pad a `TGLSAViewer`: "ROOT's GL viewer", with ROOT's File, Camera
and Help menus, drawing with plotly in Qt's web engine. It turns, zooms and
moves with the mouse, and takes ROOT's keys (`r` filled, `t` outlined, `w`
wireframe, `e` dark or light, `+`/`-`, the arrows, `Home`). A program sets
what ROOT's does - `SetStyle(TGLRnrCtx::kWireFrame)`,
`SetCurrentCamera(TGLViewer::kCameraOrthoXOY)` and the other ten cameras,
`CurrentCamera().RotateRad(...)`, `UseLightColorSet`, `SetClearColor`,
`SetGuideState`, a clip plane or box through `GetClipSet()`,
`GetAutoRotator()->Start()`, the lamps of `GetLightSet()`, which are kept but
do not change how the page is lit - and saves what it shows with `SavePicture`
(PNG, JPEG, SVG, WebP; GIF with Pillow) at the GL area's size, as ROOT does.
In batch nothing opens; a picture is drawn off the screen.
`TStructViewer` is recorded, not drawn: it keeps the object, the colours and the links it is
given, and refuses the sizes in memory ROOT's boxes are drawn by.

```python
geom = ROOT.TGeoManager.Import("aleph.root")
geom.DefaultColors()
geom.GetVolume("ALEF").Draw("ogl")
viewer = ROOT.gPad.GetViewer3D()
viewer.SetCurrentCamera(ROOT.TGLViewer.kCameraOrthoXOY)
viewer.SavePicture("aleph.png")
```

Beyond ROOT's viewer: a click picks a piece and names its path, volume, shape
and material; the panel beside the picture - ROOT's editor's place - hides the
piece picked or everything else, pulls the detector apart, makes it
see-through, chooses how deep to show it, clips it with a plane across any axis
or a box out of its middle, and sets it turning. From a program these are
`Pick(path)`, `HidePicked`, `IsolatePicked`, `ShowAll`, `SetExplode`,
`SetOpacity` and `SetVisLevel`; `GetSelected()` is the node picked, and
`Connect("Clicked(TObject*)", f)` hears each pick.

In the browser, a geometry opens as ROOT's does - materials, media,
transformations, the master and top volumes with checkboxes, the top node -
and the checkboxes hide and show volumes in every viewer showing them. The
*Execute Plugin* line `new TGLSAViewer(gClient->GetRoot(), 0);` makes an
*OpenGL* tab, which follows the tree: a volume double-clicked is shown, one
clicked is picked, and a piece picked in the viewer is the entry highlighted.
A pad's 3-D view in the browser's canvas tab turns as the mouse drags it, as
ROOT's does.

The viewer draws with WebGL rather than ROOT's OpenGL, so its pictures are
ROOT's in what they show - the same pieces, colours, transparencies and
cameras - but not pixel for pixel: see-through volumes blend differently, and
ROOT's orthographic cameras clip the scene where this one shows it whole.

**A scene to turn round.** `xrdroot.geom.backends` hands the same solids to
plotly (`to_plotly`, a figure of shaded meshes for a notebook or an HTML
page) or to pyvista (`to_pyvista`, rendered off-screen; `save(..., "x.png")`
takes a screenshot with hidden surfaces hidden). Neither is needed for a
pad's picture; both are the `geom` extra, `pip install xrdroot[geom]`, and
asking for one that is not installed says so.

**GDML.** `TGeoManager::Import` reads a `.gdml` file and `Export` writes one as
ROOT's `TGDMLParse` and `TGDMLWrite` do: the same names, numbers and order, every
solid of the list above but the twisted trapezoid, the eight-cornered solid and
the tessellated one, joined solids, isotopes, matrices, and the optical surfaces
(`TGeoOpticalSurface`, `TGeoSkinSurface`, `TGeoBorderSurface`, `TGDMLMatrix`). Two
things are done as the file says where ROOT does not: a `<D>` density is read in
the unit it states, and a placement both turned and mirrored is written with its
`<scale>`, which ROOT leaves out.

**Navigation.** `TGeoNavigator` says which node a point is in (`FindNode`,
`InitTrack`), where a ray goes from there (`FindNextBoundary`,
`FindNextBoundaryAndStep`) and how far a point may move and meet nothing
(`Safety`), and goes about the tree by path (`cd`, `CdUp`, `CdDown`, `GetPath`);
`TGeoManager` has the same methods, which are its navigator's. Nodes declared to
overlap (`AddNodeOverlap`) and assemblies are searched in ROOT's order, with its
tolerances and its rounding, so every path, step and point is ROOT's to the last
bit. A closed geometry made multi-threaded by `SetMaxThreads(n)` gives the calling
thread an `AddNavigator()` of its own: `GetCurrentNavigator()` returns that
thread's navigator (or the single shared guide before then), `GetListOfNavigators()`
returns its `TGeoNavigatorArray` once it has asked for one, and `SetCurrentNavigator(i)`
selects one of its navigators. `TGeoPhysicalNode::Align` moves one placed volume and no
other like it, and a
`TGeoParallelWorld` puts the nodes named to it before whatever they have been
moved into:

```python
node = geom.MakePhysicalNode("/TOP_1/chip_3")
node.Align(ROOT.TGeoTranslation(0, -125, 4))
world = geom.CreateParallelWorld("sensors")
world.AddNode("/TOP_1/chip_3")
geom.SetUseParallelWorldNav(True)          # closes the parallel world
top.RandomRays(100000, 0, 0, -30, "sensor")
world.PrintDetectedOverlaps()
```

`RandomRays` draws where rays cross the volume named, or every volume the pad
shows. Points and rays are followed in boxes (`TGeoBBox`) and assemblies; a
geometry with any other shape can be gone about by path, and have nodes aligned,
but a point or a ray in it is refused rather than answered nearly right.

**Units and overlap checking.** `TGeoUnit` and `TGeant4Unit` follow ROOT's unit
locking (locking whichever system a construction first observed), and GDML
`<material>` / `<element>` definitions are read wherever they appear in a GDML
document. `TGeoManager::CheckOverlaps` and `TGeoChecker` / `TGeoOverlap` detect
daughter overlaps and extrusions by sampling the surfaces shapes are drawn at, and
report the thread count they use, following `GetThreadPoolSize()` and making the
geometry multi-threaded when more than one worker is in the pool.

**What is refused.** Points and rays in volumes that are not
boxes, divided volumes or stretched placements, the normals of surfaces
(`FindNormal`), a parallel world searched by a tree of boxes
(`SetAccelerationMode(kBVH)`) and `TGeoVolume::Divide` are refused by name, as is
writing a geometry with physical nodes or a parallel world to a ROOT file. The
widgets that exist only to be clicked - `TControlBar`
and `TSlider` - are refused too; a `TButton` is drawn, as a picture shows
it.

## More of ROOT's classes

**Polar graphs, polygons and cuts.** `TGraphPolar` is drawn on its
`TGraphPolargram` - circles, spokes and labels in degrees, radians or grads
- as ROOT draws it; `TH2Poly` has bins of any polygon (`AddBin`,
`Honeycomb`, filled by point or by name, drawn `COL` with its palette's
range, read back from a file, its `GetBins` each a `TH2PolyBin`); `TCutG` says which points are inside it as ROOT's crossing test
does, cuts what is drawn with `[cutname]`, and stands for that region when its
name is written in a selection; `TExec` runs its line of C++
each time its pad is painted - what it paints with `PaintText` put where it
stands among the pad's primitives - and `TPavesText` is the stacked pave.

**Pictures of many variables.** `tree.Draw("x:y:z:u", "", "para")` makes a
`TParallelCoord` - an upright `TParallelCoordVar` axis a variable, coloured
along its length by how many entries cross it with its bar histogram beside it,
and a line an entry across them - drawn as `TParallelCoord::Paint` paints it.
`TParallelCoordRange`s on the axes make a `TParallelCoordSelect`, whose
entries are drawn again in its colour. Option `candle` puts every variable on one
scale with its box plot - quartiles, median, whiskers to the extremes, a circle at
the mean - in place of the lines. The horizontal layout and logarithmic axes are
refused. `TSpider(tree, "a:b:c", selection, "average")`
divides its canvas a pad an entry, a polygon across a spoke a variable over the
average's, or arcs with `segment`.
`TGraphStruct` lays its `TGraphNode`s and `TGraphEdge`s out in layers as graphviz does, which
ROOT asks for it and is not needed here: the layers, and the order along each, are graphviz's,
and so is every place but where another is as good. `DumpAsDotFile` writes the graph for
graphviz itself. `Draw("a:b:c:d:e", "", "gl5d")` keeps the
five variables in a `TGL5DDataSet`, which only OpenGL draws: its pad is empty,
as ROOT's is in batch. A colour made see-through with `TColor::SetAlpha` darkens
where its lines cross as `TASImage` lays one over another.

**Matrices by element and by promise.** A ROOT macro can fill a matrix with a
class of its own: `class FillMatrix : public TElementPosActionD` writes
`void Operation(Double_t &element) const` and reads `fI` and `fJ`, and
`m.Apply(f)` runs it over every element in row order, as `TMatrixTBase::Apply`
does - a symmetric matrix over its upper triangle, mirrored. `TElementActionT`
and `TElementPosActionT` are both here with their `D` and `F` typedefs, and
`TVectorT.Apply` takes them too. A `TMatrixTLazy` is a promise: a class of the
macro's gives the matrix's bounds and a `FillIn` that writes it, and
`TMatrixD m = THaarMatrixD(order)` forces the promise into `m`, as does
`m = promise(...)`, which writes into the matrix `m` already is.
`THaarMatrixD`/`THaarMatrixF` are ROOT's Haar matrix, whose columns are
orthogonal and of unit length. `TMatrixF` and `TMatrixFSym` keep their
elements as `Float_t`, which is what ROOT's `TMatrixT<Float_t>` does, so
what is written into them is rounded to 32 bits; `TMatrixT<float>` is
`TMatrixF`. `GetSub`, `SetSub`, `RowNorm` and `ColNorm` are the rest of
`TMatrixTBase`'s members the macros use.

**A run's own statistics.** `TStatistic` is ROOT's running mean and variance:
`Fill(val, w)` keeps the second moment as `TStatistic::Fill` updates it, so
`GetMean()`, `GetVar()`, `GetRMS()`, `GetMeanErr()`, `GetNeff()`, `GetMin()` and
`GetMax()` answer what ROOT answers - one fill being one entry whatever its
weight, and a spread of `-1` for nothing filled - `Merge` pools two of them, or a
`TList` of them, as though one pass had filled both, and `Print` prints ROOT's
line, `OBJ: TStatistic ... Mean = 3.005 +- 0.01145 ...`.

**XML.** `TXMLEngine` makes, walks, changes, reads and writes documents as
ROOT's does: nodes, attributes and namespaces by pointer, `nullptr` being
`None`, and a document written byte for byte as `SaveDoc` lays one out.

**FITS files.** `TFITSHDU` opens one unit of a FITS file - by number, by
`EXTNAME`, with a CFITSIO row filter, `"f.fits[1][DATAMAX > 2e-15]"` - read
with NumPy alone: its header records, an image's pixels (as a `TMatrixD`, a
`TImage`, a histogram or rows of a `TVectorD`) and a binary or ASCII table's
columns, fixed-length and variable-length arrays included. `Print` prints
what ROOT's prints, character for character. A table of bit columns
(`TFORM` `X`) and CFITSIO's column and binning filters are refused.

**ROOT 7's histograms.** `ROOT.Experimental.RHist['int']` (or `'double'`,
or `RBinWithError`) and the `RHistEngine` under it fill along
`RRegularAxis`, `RVariableBinAxis` and `RCategoricalAxis` axes - each one
also an `RAxisVariant`, together an `RAxes` - as `ROOT::Experimental` does,
with the same exceptions and their messages. `RBinIndex`, `RBinIndexRange`
and `RBinIndexMultiDimRange` walk the bins, underflow and overflow
included; `RHistStats` keeps the statistics of every fill (`RWeight` for a
weighted one) and is tainted when a bin is set by hand; `RSliceSpec` slices,
rebins and sums axes away; `RHistAutoAxisFiller` buffers fills until it can
choose its axis, and `RHistConcurrentFiller` with its fill contexts fills from
several threads. An attempt to write one to a file is refused as ROOT's
`Streamer` refuses it. `Experimental.Hist.ConvertToTH1D` (and `I`, `L`...)
makes the `TH1` of a histogram, and `RDataFrame.Hist` books one on a frame.

**ROOT 7's RNTuple classes.** `RNTupleModel::Create()` and `MakeField<T>`,
`RNTupleWriter::Recreate` and `Append`, `RNTupleParallelWriter` with its
fill contexts (staged clusters too) and `CommitCluster`, `RNTupleReader`
with `LoadEntry`, views, collection views, `PrintInfo()`, its storage details
and its metrics (`EnableMetrics`, `GetMetrics().GetCounter(name)`), and
`Show(i)` as ROOT prints them, `CreateActiveEntryToken`, and
`RNTupleProcessor` chains and joins - all over the RNTuple reader and writer
below. A field holds a number, a `std::string`, a `std::vector`, a set or a
map, or a class - held as an object of the class a macro declared, as
`MakeField<T>` hands it out, else as a record of its members, its base classes
records of their own (`:_0`) - or a `std::vector` of such a class; a float is kept in fewer bits
(`SetHalfPrecision`, `SetTruncated`, `SetQuantized`) on its own field or, by
walking a field's subfields (`for (auto &f : *field)`), on a vector's items.
A framework fills as `ntpl014_framework` does: `GetToken(name)` gives an
`RFieldToken`, `CreateRawPtrWriteEntry()` an entry whose fields are bound to
its own values, `BindRawPtr(token, &value)`, and `FillNoFlush(entry, status)`
fills it, its `RNTupleFillStatus` saying when the cluster is full for the
caller to `FlushColumns()` and `FlushCluster()`.
Pages are compressed with the setting's own algorithm - ROOT's default 505 is
zstd, byte for byte ROOT's pages, where the zstd extra or Python 3.14 is there -
and a cluster's pages are written end to end, as ROOT commits them. The
metrics count what ROOT's page source reads for the same fields; the times
are this reading's own.

`ROOT.Experimental.RNTupleImporter.Create(file, tree, out)`
copies a tree into an RNTuple as ROOT's importer lays it out: each branch of
one number a field, and the arrays a leaf counts gathered into untyped
collections, projected back to their names as `RVec`s, the count leaf as an
`RNTupleCardinality`. Use `Create(chain, out)` to import a live `TChain`.
The importer preserves inherited records and vectors of records. Numeric
`std::tuple` branches can be written split or unsplit. Their reflected
members are `_0`, `_1` and so on. The importer also maps the `first` and
`second` members of a pair to the numbered RNTuple fields.
Fixed integer arrays retain their element counts. A `/B` leaf preserves every
byte of a character buffer, including embedded zeros. Fixed-width numeric
leaf lists can mix scalar and array members. A translated struct with matching
member names keeps each leaf's type and byte offset through `TChain.Merge`,
including 64-bit integers alongside floating-point values. When a named struct repeats a leaf
name from another branch, use the qualified name, such as `track.id`.
A C++ expression passed to `RDataFrame.Filter` or `Define` can use the
qualified name directly. Leaf lists become anonymous records. Read a member with
`reader.GetView["int"]("point.x")`. For dots in the branch names themselves,
use `importer.SetConvertDotsInBranchNames(True)` to replace them with underscores.

To reuse a record instance, bind `view = reader.GetView("hit", target)`.
Each `view(i)` fills and returns the same object. An optional third argument
names the expected field type and is checked when the view is created.
A collection view's `GetCollectionRange(entry)` gives the indices accepted by
its member views, including after empty entries.

`chain.BuildIndex("event")` uses a tree index when file key ranges overlap
or arrive out of order. A scan keeps rows with no matching friend entry
and leaves their friend cells blank. `Merge` rebuilds gaps in stored indices
by default. Use `noindex` to omit the index, `dropindex` to discard an
incomplete index or `AsIsIndex` to concatenate only the stored indices.

For ordinary chain traversal,
inspect each element of `chain.GetListOfFiles()` after `LoadTree` or `Draw`.
`GetEntries()` reports its entry count and `GetLoadResult()` returns 0 for
success, -3 for a missing file or -4 for a missing tree. Missing inputs
contribute zero rows and traversal continues with the next tree.

A chain's `ls()` lists its files without opening them. `Print()` prints each
tree's branches and file sizes. `Reset()` closes the inputs and clears the
file list, entry selection and branch addresses so the chain can be reused.
For trees without branches, `SetEntries(n)` sets the row count directly.

The importer checks every input, including empty trees. It handles strings,
numeric vectors, vectors of records and split or unsplit records containing
numbers, strings, numeric vectors and nested records. Each record retains
its stored class version and checksum. Both `LoadEntry` and record views
apply matching LinkDef read assignments for the stored version. The importer
refuses recursive records and records without a unique stored layout.

An unnamed chain supplies its first tree's name to the importer.
`SetNTupleName("group/events")` writes into a subdirectory. An existing
key there is protected against overwriting. `SetFieldModifier(callback)`
visits individual plain fields before writing, so a callback can call
`field.SetHalfPrecision()` for selected floating-point fields.

Use `model.AddField(ROOT.RStreamerField("hit", "Hit"))` to store a declared
class as a single object record per entry. A dictionary can select this
representation for all occurrences of a class, including nested members,
with `#pragma link C++ options = rntupleStreamerMode(true) class Hit+;`.
The RNTuple footer carries the streamer layouts, including dynamic classes
reached through owning pointers. On read, load the current class dictionary
before opening the file. The reader uses the stored member order and applies
the dictionary’s schema evolution rules. After loading the dictionary,
`ROOT.RDF.FromRNTuple("events", "events.root").Take["Hit"]("hit")` also
reconstructs the declared class. An entry callback taking `const auto &`
uses the stored class name to find that dictionary.

For an atomic scalar, `count = model.MakeField["std::atomic<int>"]("count")`
returns a mutable object. Use `count.store(3)` before `writer.Fill()` and
`reader.GetView("count")(0).load()` to read the first value. Loading a new
entry also updates an existing pointer to the field.

An RNTuple model accepts `std::pair` and `std::tuple` fields, including
nested products and vectors of pairs. Assign Python tuples in field order
through the default entry. For example, a field made with
`model.MakeField["std::pair<int,std::string>"]("tag")` accepts
`model.GetDefaultEntry()["tag"] = (42, "charm")` before `Fill()`.

```python
chain = ROOT.TChain("events")
chain.Add("run*.root")
ROOT.Experimental.RNTupleImporter.Create(chain, "combined.root").Import()
df = ROOT.RDF.FromRNTuple("events", "combined.root")
total = df.Sum("track.pt").GetValue()
```

The dotted name reads just that member. For overloaded translated functions,
RDataFrame uses column types to select a unique exact scalar prototype before
converting values to Python.

A model's `SetDescription` is what the RNTuple says it is. Attribute
sets keep values that hold for ranges of entries: a writer's
`CreateAttributeSet(model, name)`, then `BeginRange()` and
`CommitRange(range)` around the fills; a reader's `OpenAttributeSet(name)`,
whose `GetAttributes(entry)` and `LoadEntry(n)` give each range's values back,
and `GetDescriptor().GetAttrSetIterable()` lists them. They are written as
ROOT writes them, an RNTuple of their own the main one's footer links, which
ROOT reads back.

**ROOT 7's file.** `ROOT.Experimental.RFile` opens a file to read (`Open`),
to add to (`Update`) or anew (`Recreate`). `Put("a/b/name", obj)` writes an
object at a path, making the directories on the way, and refuses to write
over one unless `Overwrite` asks; `Get<T>(path)` reads it back, detached
from any directory, or gives nothing when there is no `T` there;
`ListKeys(basePath, flags)` walks the keys depth first as `RKeyInfo`s with
their path, class and cycle. The file writes itself out as its scope ends,
or at the end of a `with` block.

**ROOT 7's graphics.** `RCanvas`, its pads, frames and `Divide`, the
primitives `Draw<T>` puts on them - `RLine`, `RBox`, `RText`, `RMarker`,
`RPave`, `RPaveText`, `RLegend`, `RFrameTitle`, `RAxisDrawable`,
`TObjectDrawable` - with their attribute groups (`RAttrLine`, `RAttrText`,
`RAttrAxis`...), `RColor`, pad lengths (`0.1_normal - 5_px`) and `RStyle`
sheets. A legend is a pave with a `title` and its entries: `AddEntry(drawable,
label, option)` names a drawable the pad holds and takes the sample's
attributes from it, `AddEntry(label, option)` makes an `RLegendCustomDrawable`
for a sample set up by hand, and the option letters - `l`, `f`, `m`, `e` - say
which parts of the sample an entry shows; `GetEntry` and `NumEntries` read the
entries back. ROOT shows these in a web browser; run in batch there is none, so
`Show` and `Update` show nothing, as in ROOT's batch mode, and `SaveAs` - which
ROOT renders through a headless browser - draws the canvas with matplotlib
instead and writes the image its suffix names (PNG, JPEG, SVG, PDF, EPS, PS),
with a warning naming what it leaves out: the axes of a frame with no ROOT 6
object on it, and a font to be fetched. A `TObjectDrawable`'s histogram, graph,
function or legend is drawn by ROOT 6's painters, inside its pad's frame, on
the frame's own axes when `drawAxes` is set and they have a range.
`gEnv`, ROOT's resources from `.rootrc` files, is there for the settings macros
read and set.

**Windows, buttons and menus.** ROOT's GUI classes - `TGMainFrame`, `TGTextButton`, `TGListBox`, `TGNumberEntry`, `TGPopupMenu` and the rest of them, with their bases, member functions and enumerators - are made and told things as ROOT makes them in batch mode, where no window is opened either: a frame keeps its size, options and children, a button its text less the mark of its key, a list its lines and the one selected, a slider its range. Each is where ROOT puts it and as big: the layout managers (`TGVerticalLayout`, `TGHorizontalLayout`, `TGMatrixLayout`, `TGRowLayout`, `TGTableLayout`, `TGXYLayout`, `TGTileLayout` and its two) are worked out as ROOT works them out, with batch mode's letters of five pixels, and `TGFrame::Print` lists the numbers ROOT lists. A class whose own parts are not made here (`TGTextView`, `TGMdiMainFrame`, the dialogues) refuses that list by name. An image's `GetPixmap` and `GetMask` are 0, as with no window system they are ROOT's, and `TGPicturePool` shares the pictures made of them; one of ROOT's own icons is the null pointer. What only a screen could answer is refused in a sentence - a recorded session played back (`TRecorder::Replay`) - and so is the older Eve's event display (`TEveManager::Create`), which ROOT stops at in batch mode as well. `gEve` is the null pointer. `TClass::GetMenuList` and `MakeCustomMenuList` give the items of a class's context menu, which a macro may add to with `TClassMenuItem`. `TPyDispatcher` makes a Python function a slot, and `TQObjSender` sends the signals of a class that is no `TQObject`.

**Web windows.** `ROOT::RWebWindow`, `ROOT::RFileDialog` and `ROOT::Experimental::RFitPanel` keep what they are told, and `Show()` shows nothing and returns 0, as in ROOT's batch mode. xrdroot starts no browser, so `Show("headless")` and `RBrowser` are refused; `ROOT::RWebDisplayArgs` reads the name, the size and the address of the browser asked for as ROOT does, and keeps them. A window may be opened in a browser of your own all the same: `GetUrl()` starts the windows' server, on the loopback, and gives an address with a key that lets one browser in, once.

```python
window = ROOT.RWebWindow.Create()
window.SetDefaultPage("file:ping.html")      # the files beside it are served too
window.SetDataCallBack(lambda connection, text: window.Send(connection, text))
print(window.GetUrl())                       # http://localhost:9210/win1/?key=...#...
window.Run(60)                               # or gSystem.ProcessEvents() in a loop
```

The page talks to it with JSROOT's own `connectWebWindow`, which it loads from where `THttpServer::SetJSROOT` says: every message is signed with the window's key and the session's and numbered, so nobody else can join in or repeat one, and `CanSend`, `SetMaxQueueLength` and the credits a browser gives are ROOT's. Callbacks are called when the program has a moment - `ProcessEvents`, `Sync`, `WaitFor`, `WaitForTimed`, `Run` - or at once, in the connection's thread, after `UseServerThreads`. `SetConnToken`, `SetRequireAuthKey`, `SetConnLimit` with `RWebWindowsManager::SetSingleConnMode(false)`, and a page that is loaded again work as in ROOT. A window or a canvas inside another's page is not there, nor are the openui5 panels of `SetPanelName`, whose page is part of ROOT's installation. The port is one of 8800 to 9799, or the one `WebGui.HttpPort` names.

**The geometry a page is sent.** `RGeomDescription` writes a geometry as the JSON such a page is sent: its nodes, the solids drawn within its limits, what a search finds, and the answers to a page's requests, in ROOT's own order; `RGeomViewer` and `RGeomHierarchy` keep one and show nothing, and refuse a picture (`SaveImage`), which needs the page.

**ROOT 7's event display.** `ROOT::Experimental::REveManager::Create()` makes a display and sets `gEve`, and the `REve` classes build in it what ROOT builds in batch mode, where no browser is opened either: every element with its number, what a page would be told of it (`WriteCoreJson`) and the buffers it would be drawn from (`BuildRenderData`), compared with ROOT's own to single precision.

```python
eve = ROOT.Experimental.REveManager.Create()
points = ROOT.Experimental.REvePointSet("hits")
points.SetNextPoint(1, 2, 3)
eve.GetEventScene().AddElement(points)
points.BuildRenderData()
points.GetRenderData().SizeV()                # 4 numbers: a point, and one over
```

Here are the points, lines, boxes, jets, ellipsoids and geometry shapes with solids cut out of others; tracks through a field by ROOT's two steppers, with their marks; projections onto a plane with their distortions and scales; calorimeters in space and on planes; sets of digits with a palette; collections of a macro's own objects with their filters, their builders and their tables; `REveGeoTopNodeData` and its drawing; extracts, written to a file and read back; compounds, selections and highlights; texts, which are placed and not drawn, since a page draws them from a picture of a font's letters that only OpenGL makes, and axes at the edge or at the origin. A method that is not among them is refused by its name. So are a few things whole: `REveCaloLego`, and the columns of a table for a class nobody described. Three things are not as ROOT 6.40 has them: a model kept with `InsertVizDBEntry` is found again, `REveCaloData::SetAxisFromBins` gives each axis its own edges, and a track exactly across the field has points and not `nan`.

**A server of published objects.** `THttpServer("http:8080")` publishes what a program registers with it to a browser: ROOT's own REST endpoints, answered in plain Python's `http.server` from a thread of their own, on the loopback unless the URL names another address. The URL is ROOT's — `http:port` or `http:host:port`, which `http://host:port` and a trailing slash name as well — and its options are ROOT's too: `top=` names the root of the hierarchy, `rw` lets a browser call the published objects' methods, and `thrds=` is accepted and changes nothing here, since every request is already a thread. `Register` publishes an object under its own name in a folder made on the way, `RegisterCommand` publishes a button — a C++ statement, which runs through the translator, or `/path/->Method(args)`, which calls that object's method — and `Hide`, `SetItemField`, `CreateItem`, `SetTopName`, `SetReadOnly`, `SetJSROOT` and `SetDefaultPage` are the rest of what a program says about it.

```python
serv = ROOT.THttpServer("http:127.0.0.1:8080?top=job1")
serv.Register("/", hpx)                       # /hpx/root.json, /hpx/root.bin
serv.RegisterCommand("/Reset", "/hpx/->Reset()", "button;rootsys/icons/ed_delete.png")
serv.Hide("/Reset")                           # a button on the toolbar, not a line of the tree
serv.SetItemField("/", "_monitoring", "5000")
serv.SetItemField("/", "_drawopt", "col")
serv.CreateItem("/Debug", "debug output")
serv.SetItemField("/Debug", "_kind", "Text")
```

`/h.json` is the hierarchy the tree is drawn from, `/<path>/root.json` the object as ROOT's `TBufferJSON` writes it (at either of the four compact levels, `?compact=0` to `3`), `/<path>/root.bin` the object streamed as the file writer lays it out, `/<path>/exe.json?method=` the value one of its methods returns, `/<path>/cmd.json` a command — `0` when it ran and `false` when it could not, which is what ROOT answers — and `/<path>/item.json` one item without its children. A browser drawing the tree is told only the fields that decide how an item looks, the ones ROOT spells with a leading `_`; the item's own value, the text of a `Text` item say, comes with `item.json`. The page itself loads JSROOT from the CDN `SetJSROOT` names — ROOT's own by default — and `SetDefaultPage` serves a page of your own in its place. What the server has no answer for is asked of `MissedRequest`, which a class made from `THttpServer` overrides: it is handed the request as a `THttpCallArg` and puts its answer in it, whole or - with `SetChunked` - a piece at a time.

A command may ask the browser for an argument: `RegisterCommand("/Rebin", "/hpx/->Rebin(%arg1%)")` has JSROOT ask for one, and `/Rebin/cmd.json?arg1=2` calls it. What is typed goes in as a number or as a string literal, never as a statement of its own. `AddLocation("/data/", "plots")` serves the files of a directory, but never a hidden one or one a link takes outside it, and `SetAutoLoad("/currentdir/page.mjs")` a script of the program's own, which the page loads with the tree.

**Who may see what.** A server may ask for a name and a password, and keep an item or a folder from some of those who give one:

```python
serv = ROOT.THttpServer("http:8080?auth_file=auth.txt&auth_domain=root")
serv.Restrict("/hpx", "visible=admin")                     # nobody else is told it is there
serv.Restrict("/hpxpy", "allow=admin&readonly=guest")      # who may call its methods
serv.Restrict("/log", "allow_method=GetTitle,GetName")     # which of them anyone may
```

The file holds a line for each account as Apache's `htdigest` writes it, and the login is HTTP's digest scheme, as in ROOT. Names in a restriction mean nothing on a server with no login. xrdroot is stricter than ROOT in four things: a hidden command cannot be run by someone who knows its address, a method allowed on one object is not allowed on the next, a login of which only the file or only the domain is given is refused, and the directory the program runs in is not served whole.

**Web sockets.** A class made from `THttpWSHandler` holds a conversation with a page, as `tutorials/http/ws.C` does. Registered with `Register` - or with `RegisterWS`, which lists it nowhere - it has its page at `<path>/`, which `GetDefaultPageContent` gives as text or as `file:` and a name, and its socket at `<path>/root.websocket`. Its `ProcessWS` is asked about each connection: `WS_CONNECT`, which it may refuse, `WS_READY`, `WS_DATA` with what the page sent in `GetPostData()`, and `WS_CLOSE`. `SendCharStarWS`, `SendWS` and `SendHeaderWS` send text, bytes or both to a connection, `CloseWS` ends it, and `GetNumWS`, `GetWS` and `HasWS` say who is there.

```python
class Echo(ROOT.THttpWSHandler):
    def GetDefaultPageContent(self):
        return "file:ws.htm"

    def ProcessWS(self, arg):
        if arg.IsMethod("WS_DATA"):
            self.SendCharStarWS(arg.GetWSId(), f"you said {arg.GetPostData()}")
        return True

serv.Register("/folder1", Echo("name1", "title1"))   # http://127.0.0.1:8080/folder1/name1/
```

The protocol is RFC 6455's, whole messages of up to 64 MiB. A browser lets any page open a socket to any address, the loopback's too, so only the server's own pages may, unless `SetCors` - or `?cors=` in the URL - names another's origin, or `*`; a program that is no browser names none and is let in. The files beside a page are served where the handler's `CanServeFiles` says so, but never a hidden one or one outside its directory. ROOT's long polls, for a browser with no web sockets, are not answered. `ProcessWS` is called in the connection's own thread, one at a time with the server's other work, so it needs no event loop; a `TTimer` does, and fires when the program calls `gSystem->ProcessEvents()`.

Nothing is served of the disk but what the program names. Refused are a `fastcgi:` or `https:` engine, which needs a web server or a certificate in front of it, a page whose JSROOT `SetJSROOT("")` has taken away, and a class this kit has no JSON for — each in a sentence saying what to register or call instead. A port another program already holds is not one of those: ROOT writes its two lines about it and goes on with no engine — `IsAnyEngine()` is false and `GetPort()` is 0 — so a macro that publishes its histograms still fills them and still ends, which is what `tutorials/http/httpserver.C` does with the browser port taken. A server stops at `SetTerminate`, at the end of a `with` block, or when it is dropped: the socket closes with the object, so nothing is left listening, and the interpreter stops every server still up before it takes its modules apart, since a daemon thread cannot be waited for once it is going.

**Complex numbers and URLs.** `TComplex` keeps ROOT's names (`Re`, `Im`,
`Rho`, `Theta`, static `Sqrt`, `Exp`, `Power`) and print, `(4,0i)`, and does
its arithmetic with a real number on either side. `TUrl` takes a URL apart
as ROOT does - a bare word is a host over `http`, a path a local file - and
`Compare`s by its text. `TObject`'s comparison operators are ROOT's, through
`IsEqual` and `Compare`, so a list of `TUrl` or `TNamed` sorts. A
`TFileCollection` is a list of files read from a text file, a pattern or
`Add`, each a `TFileInfo` with its URLs, size and checksum, which
`TTreeProcessorMP` takes as it takes names.

**Threads.** `TThread(name, function, argument)` is run by `Run`, waited for by
`Join(&result)` and listed by `TThread::Ps()` as ROOT lists it; `Lock` and
`UnLock` are ROOT's one mutex. `Kill` ends a thread at its next
`TThread::CancelPoint()`, there being no way to stop a Python thread anywhere
else. `TThreadPool` runs the `runTask` of what is pushed onto it.

**Signals.** A pad or canvas tells what `Connect` gave it when it is closed,
cleared, modified or given a new range: `c->Connect("Closed()", 0, 0,
"closed(Int_t=1)")` calls a function of the program, and with a receiver a
method of that object. `Emit` sends one and `Disconnect` stops it.

**Enumerations and the interpreter's table.** `TEnum` is one enumeration of the
interpreter's - its name as C++ writes it, the comment over it as its title, its
constants and their values (`TEnumConstant`, `GetConstants`), whether it is an
`enum class` and the `EDataType` code of the integer type it is stored as
(`GetUnderlyingType`, which `TDataType::GetDataType` turns into the type).
`TEnum::GetEnum` takes a name or a `typeid`, and `ESearchAction` - `kNone` 0,
`kAutoload` 1, `kInterpLookup` 2, `kALoadAndInterpLookup` 3, the default - says
whether a library a rootmap lists the enumeration in may be read first, which
it is not when the interpreter already has the scope the name is qualified
with. The table is ROOT's `TROOT::GetListOfEnums`, `TClass::GetListOfEnums` for
the part of it a class or namespace owns, and `TROOT::GetListOfGlobals` for a
`TGlobal` per enumerator declared outside every namespace - whose address a
macro reads the number through. It is filled as the interpreter reads
declarations: a line run with `ProcessLine` and a dictionary loaded into the
session both add to it, with their constants' values worked out as C++ counts
them.

**Python compiled for C++.** `@ROOT.Numba.Declare(["float"], "float")`
compiles a function with numba (the `numba` extra) for the C++ types given -
numbers, and `RVec`, `std::vector` and `std::array` of them - and puts it
in the `Numba` namespace, so a macro, `ProcessLine` or an RDataFrame
expression calls `Numba::f(x)`.

**cppyy.** `xrdroot.cppyy` is cppyy's interface over the translator:
`cppdef`, `include`, `load_library` (a `.xrdlib`), `gbl` - C++'s global
namespace, ROOT's classes in it - `addressof`, `bind_object`, `nullptr`,
`ll.cast` and `py.add_pythonization`. `xrdroot run script.py` makes
`import cppyy` this module when no real cppyy is installed.

**A macro's random numbers.** `std::mt19937`, `std::uniform_real_distribution`
(of a `double`, or of a `float` from one word), `std::normal_distribution`,
`std::exponential_distribution` and `std::poisson_distribution` draw what
libc++ draws, number for number - with the multiply-adds clang fuses on an arm64
Mac rounded once, as there - so a macro that fills from them fills what ROOT filled.

**Sockets and messages.** `TServerSocket(port)` binds a TCP port (a port of `0`
asks the system for a free one, `kInaddrLoopback` keeps it to `127.0.0.1`) and
`Accept()` gives the next caller as a `TSocket`; `TSocket("host", port)` or
`TSocket("/tmp/x")` connects. A caller that closed before its connection was
accepted, with nothing left to read, is passed over and the wait goes on - ROOT
hands that dead socket to its caller to find out about, and a wait for a client
stays a wait for a client here. `Send` writes one message - a `TMessage` whole, or a
string wrapped in one of the kind asked for - `SendObject` writes an object,
`SendRaw`/`RecvRaw` move bytes with no framing at all, and `Recv()` answers the
`TMessage` it read, as PyROOT's binding does, `Recv(max)` the string of a string
message. `GetInetAddress` and `GetLocalInetAddress` are `TInetAddress`es,
`GetBytesSent`/`GetBytesRecv` count what crossed, `IsValid` says whether a
connection was ever made, and a socket given a compression level sends its messages
compressed. A `TMonitor` watches any of them - `Add`, `Select(milliseconds)`, which
answers the one with something waiting, `GetActive`, `DeActivateAll` - and a wait
that ran out is `kNoSocket`, which compares equal to ROOT's `(TSocket *)-1`; a wait
with nothing watched is still a wait, and answers when its timeout runs out. A port
already held, or a server that does not answer, leaves the socket invalid, with ROOT's
line about it for the port; a service's name stands for its port, as in ROOT.

**Several connections used as one.** `TPSocket("host", port, size)` asks a
`TPServerSocket` for `size` connections and shares each transfer out among them, by
ROOT's rule and with ROOT's handshake: `pserv.C` and `pclient.C` run between two xrdroot
processes, and between xrdroot and ROOT with either as the server.

`TUDPSocket("host", port)` sends and receives datagrams with `SendRaw`, `RecvRaw` and
`Select`, and `SetOption(kNoBlock, 1)` has its reads wait for nothing, `-4` as in ROOT;
a `Recv` of a message is refused, since a datagram is read whole and ROOT's waits for ever.

**Files merged as they arrive.** `TMemFile::CopyTo(mess)` puts a file in memory into a
message, and `TMemFile(name, mess.Buffer() + mess.Length(), length)` opens it at the
other end; `ResetAfterMerge` begins the sender's file again with its trees emptied, and
`TFileMerger::PartialMerge(kAllIncremental)` merges each arrival into the output, every
name keeping its one cycle. `fastMergeServer.C` and `treeClient.C` run so, with ROOT at
either end too. `TFile::Open("out.root?pmerge=host:port", "RECREATE")` - or `?pmerge=/path`
for a local socket - is a `TParallelMergingFile`, which does the sending itself at every
`Write` and as an RNTuple in it is finished. `parallelMergeServer.C` and
`parallelMergeClient.C` run together, and each with ROOT's other half. Between two merges the
output may be changed: `TFileMerger::GetOutputFile()` is the file itself, open, whose keys
`TKey::Delete` takes out; `PartialMerge` with `kResetable` alone merges the trees and with
`kNonResetable` alone everything else; `TMemFile(name, buffer, length, "UPDATE")` opens what
arrived to have keys taken out of it, or put in with `TKey(directory, key, 0)`, which copies
the record as it is. `TFileMerger::OutputFile` begins a file that is there again, as ROOT's
does, unless it is given `"UPDATE"`.

**What a message holds.** A `TMessage` is a length word, a word of its kind
(`kMESS_STRING`, `kMESS_OBJECT`, `kMESS_ANY`, plus `kMESS_ACK` and `kMESS_ZIP`),
and a payload: a string as `TBufferFile::WriteString` writes one, or an object as
`WriteObject` writes one - its class named in front of the bytes the file writer
would put in a key - so `ReadObject` gives back the object a file of it would have,
bins and all, and `GetClass` names it. `SetCompressionLevel` and
`SetCompressionSettings` make the compressed copy ROOT sends, byte for byte as
`TMessage::Compress` makes it. The bytes here are ROOT 6.40's own: a `TH1F` in a
message is the message ROOT sends for it, and `hserv.C` with two `hclient.C`s, and
`spyserv.C` answering a client's `"get hpx"`, run between xrdroot processes as they
do between ROOT ones. The pre-2005 compression algorithm is refused by name.

**Objects shared through a mapped file.** `TMapFile::Create("hsimple.map",
"RECREATE", size, title)` makes a file that several processes map at once. An
object made while its directory is current, or given to `Add`, is put there again
at every `Update()`; another process opens the file and takes a copy of an object
as it stood at the last one with `Get("hpx", old)`. `Print`, `ls`, `GetFirst` and
`Remove` are ROOT's, so `hprod.C` in one process and `hcons.C` in another run as
they do with `rootn.exe`, ROOT's one program that has mapped files.

```python
import xrdroot.pyroot as ROOT

shared = ROOT.TMapFile.Create("hsimple.map", "RECREATE", 1000000, "Demo")
h = ROOT.TH1F("hpx", "px", 100, -4, 4)       # made in the file's directory, so shared
h.FillRandom("gaus", 1000)
shared.Update()
print(ROOT.TMapFile.Create("hsimple.map").Get("hpx").GetEntries())  # in any process
```

The layout of the file is xrdroot's own: a header, and each object's name, class
and bytes as a message would carry them, changed under a lock. ROOT's is the C++
heap of the process that made it, at the address it had there, so neither can read
the other's, and each says so. An object that no longer fits ends the program with
ROOT's "storage exhausted". What only a C++ heap has - `GetMmallocDesc`,
`OrgAddress`, `WhichMapFile`, `SetMapAddress` - is refused by name.

A message can also carry a `TTree` with inline baskets, a `TChain` with its
file list and disabled branches, or an object whose C++ declaration the
receiver knows. Reading a chain leaves its files unopened. For an in-memory
round trip, call `message.WriteObject(tree)`, `message.Reset()` and
`message.SetReadMode()`, then `message.ReadObject(message.GetClass())`.
Use `Reset()` followed by `SetWriteMode()` to reuse the message.
`TTree.Merge(collection)` appends entries from the trees in the collection
and returns the resulting entry count. A branch reports its record and
basket sizes together with `GetTotalSize()`. Pass `"*"` to include subbranches.

`TClass.GetClass` shares a descriptor across threads. When a dictionary
arrives for a class previously known only from a file, a fresh lookup returns
the loaded descriptor. The global `gCoreMutex` and `gROOTMutex` share a
recursive lock, so readers and writers both acquire it exclusively.

**An object ROOT asks about.** `ROOT::Detail::HasBeenDeleted(obj)` answers whether
the object a macro holds has gone; nothing here destructs an object in place, so it
is `False` for every live one, which keeps a server loop going.

## Ratio plots

`TRatioPlot` is ROOT's plot of two histograms with their ratio beneath, or of
a fitted histogram with its fit's residuals beneath, and as in ROOT it is a
layout of pads rather than a picture of its own: the upper pad holds the
histograms, the lower - below `SetSplitFraction`, three tenths of the height
by default - what is worked out from them, and a clear pad over both the
axes, so that the two share one x axis. It is built on the live pads, so
`GetUpperPad()` is a `TPad` to draw a legend in, and the canvas saved is
drawn as ROOT draws it.

```python
import xrdroot.pyroot as ROOT

c = ROOT.TCanvas("c", "A ratio example")
rp = ROOT.TRatioPlot(h1, h2)                 # h1 / h2, by TGraphAsymmErrors::Divide "pois"
rp.Draw()
rp.GetLowYaxis().SetNdivisions(505)
rp.GetUpperPad().cd()
ROOT.TLegend(0.3, 0.7, 0.7, 0.85).Draw()

fit = ROOT.TRatioPlot(h, "errfunc")          # h fitted: (h - f) / sqrt(f), with its bands
fit.SetGridlines([-2, -1, 0, 1, 2])
fit.SetConfidenceIntervalColors(ROOT.kBlue, ROOT.kRed)
fit.Draw()
fit.GetLowerRefGraph().SetMinimum(-2)
```

**What the lower pad shows.** By default the two histograms are divided by
`TGraphAsymmErrors::Divide` with the constructor's option passed on
(`"pois"` unless another is given) - a divide that is ROOT's line for line,
every interval with it: Clopper-Pearson, `n`, `w`, `ac`, `midp`, `b(a,b)`
with `mode` and `cen`, `cl=`, `pois`, `e0` and `v`, weighted histograms
counted by their effective entries. `divsym` divides with `TH1::Divide`,
into symmetric errors; `diff` subtracts, and `diffsig` divides each
difference by its bin's error. For one fitted histogram each bin's residual
is shown over its error - with `errasym` the error on the side the function
lies, from `SetBinErrorOption`'s Poisson intervals, with `errfunc` the root
of the function - and the latest fit's one- and two-sigma bands, or those
of the `TFitResult` given, are drawn about it, divided by the same error.
Each mode draws ROOT's dashed reference lines: at 0.7, 1 and 1.3 for a
ratio, 0 for a difference, and -1, 0 and 1 for a significance or residual.

**Its axes.** Each pad's own axes are hidden, and a `TGaxis` is drawn at
each frame's edge, graduated over the frame's range and styled from the
axis it stands for - the upper x axis unlabelled, the lower y axis's ticks
lengthened by the ratio of the frames' heights - with twins on the top and
right when the parent pad has ticks there or its frame no fill. They are
placed afresh whenever the canvas is drawn, so a range or title set after
`Draw` is shown. Where the pads nearly touch (`SetSeparationMargin` below
0.025) the lower axis's top label is hidden, or the upper's bottom one with
`hideup`; `fhideup` and `fhidelow` hide one regardless, `nohide` neither.
Every tutorial's picture is ROOT's to a structural similarity above 0.97.

| What | ROOT's names here |
| --- | --- |
| making one | `TRatioPlot(h1, h2[, option])`, `(stack, h2)`, `(h1, stack)`, `(h1[, option, fitresult])`; the options `divsym`, `diff`, `diffsig`, `errasym`, `errfunc` and `Divide`'s own |
| drawing | `Draw` with `grid`/`nogrid`, `confint`/`noconfint`, `hideup`, `hidelow`, `fhideup`, `fhidelow`, `nohide`; `SetH1DrawOpt`, `SetH2DrawOpt`, `SetGraphDrawOpt`, `SetFitDrawOpt` |
| its parts | `GetUpperPad`, `GetLowerPad`, `GetUpperRefObject`, `GetUpperRefXaxis`/`Yaxis`, `GetLowerRefGraph`, `GetLowerRefXaxis`/`Yaxis`, `GetXaxis`, `GetUpYaxis`, `GetLowYaxis`, `GetCalculationOutputGraph`, `GetConfidenceInterval1`/`2` |
| layout | `SetSplitFraction`, `SetInsetWidth`, `SetSeparationMargin`/`GetSeparationMargin`, `SetLeftMargin`, `SetRightMargin`, `SetUpTopMargin`, `SetUpBottomMargin`, `SetLowTopMargin`, `SetLowBottomMargin` |
| the calculation | `SetGridlines(vector)` or `(array, n)`, `SetConfidenceLevels`, `SetConfidenceIntervalColors` (numbers or `"kBlue"`), `SetC1`, `SetC2`, `SetFitResult` |

`Divide` shares the same interval implementations as `TEfficiency`, including
Feldman-Cousins (`fc`) and shortest Bayesian (`sh`) intervals.

## Spectra

`TSpectrum` and `TSpectrum2` are Miroslav Morhac's spectrum processing, as
ROOT's `hist/spectrum` has it: the background under peaks by SNIP clipping,
Markov-chain smoothing, Gold's and Richardson-Lucy's deconvolution,
unfolding through a response matrix, and the high-resolution peak search
that deconvolves by a Gaussian before it looks. Each is ROOT's algorithm
step for step (`xrdroot.spectrum`): a loop ROOT runs channel by channel is
run here over the whole spectrum at once, but with every channel's sums
added in ROOT's order from ROOT's first term, and a loop that feeds on
itself is a loop over Python floats, which are C doubles - so every number
is ROOT 6.40's to the last bit, checked against it on the tutorials'
spectra and on every option: each filter order, window direction and
smoothing width, Compton edges, boosted repetitions, and searches with and
without background removal and smoothing.

```python
import numpy as np
import xrdroot.pyroot as ROOT

s = ROOT.TSpectrum()
source = np.array([h.GetBinContent(i + 1) for i in range(1024)])
s.Background(source, 1024, 20, ROOT.TSpectrum.kBackDecreasingWindow,
             ROOT.TSpectrum.kBackOrder8, True, ROOT.TSpectrum.kBackSmoothing5, True)
dest = np.zeros(1024)
n = s.SearchHighRes(source, dest, 1024, 8, 2, True, 3, True, 3)
print(s.GetPositionX()[:n])            # the peaks, in channels, highest first
n = s.Search(h, 2, "", 0.10)           # on a histogram: bin centres, a TPolyMarker, drawn
hb = s.Background(h, 20, "same")       # h_background, red, drawn over it
```

**Arrays in, answers in place.** Where ROOT takes a `Double_t *` and its
size and leaves its answer there, so do these: a NumPy array - what a
translated macro's `Double_t source[1024]` is - an `array.array` or a list,
filled in place; a `Double_t **` is a list of rows (a macro's `new
Double_t *[n]`, a vector's `data()`) or a two-dimensional array. The
methods that can refuse hand back ROOT's own message - `"Too Large Clipping
Window"` - and `None` otherwise, as ROOT's `const char *` is `nullptr`;
`SearchHighRes` prints ROOT's `Error in <TSpectrum::SearchHighRes>` and
finds nothing, and warns `Peak buffer full` as ROOT does. `GetPositionX`
hands back the array itself, as ROOT hands back its pointer, so a macro
indexes it; `Search` on a histogram works over its axis range, leaves bin
centres and contents there, hangs a `TPolyMarker` of red triangles on the
histogram - replacing the last - and draws it unless told `goff` or
`nodraw`; `Print` prints ROOT's `Number of positions`.

**ROOT's quirks, kept.** The smoothed eighth-order filter takes one of its
terms with the wrong sign, the two-dimensional search smooths a
non-square plane read from where ROOT's copy - at `2 * ssizex_ext` columns
- leaves it, and the one-dimensional search reads its `H'y` shifted by the
response's length: all as ROOT does, because what ROOT prints is what
these print. The one place they part is where ROOT reads memory it never
wrote: the last `length - 1` channels of a Richardson-Lucy deconvolution,
never solved for, are whatever ROOT's heap held (often the previous
deconvolution's leftovers) and are zero here.

**Fitting peaks.** `TSpectrumFit` and `TSpectrum2Fit` are Morhac's peak
fitters, step for step: peaks of one sigma - in two dimensions correlated
Gaussians with a ridge along x and one along y beside each - with tails,
steps and a linear or quadratic background, fitted by AWMI, the algorithm
without matrix inversion, in which each parameter moves along its own
gradient over its own curvature, or by Stiefel and Hestenes' conjugate
gradients on the normal equations. A script calls them as ROOT's:
`SetFitParameters(xmin, xmax, iterations, alpha, kFitOptimChiCounts,
kFitAlphaHalving, kFitPower2, kFitTaylorOrderFirst)`, `SetPeakParameters`,
then `FitAwmi(source)`, which leaves the fitted spectrum in `source`;
`GetPositions`, `GetAmplitudes` and `GetAreas` (`GetVolumes` in two
dimensions) give what was found, with their errors beside them, and
`GetSigma(sigma, sigmaErr)` fills the variables it is handed. Every sum
over the channels is added channel by channel in ROOT's order, with ROOT's
own approximation to `erfc` and the C library's `exp`, so on ROOT's machine
every chi, value and error is ROOT 6.40's to the last bit - but for a
two-dimensional volume error ROOT builds from memory it never wrote, which
is 0 here. ROOT's quirks are kept, because each changes the numbers, and
what ROOT refuses is refused in ROOT's words.

**Transforms.** `TSpectrumTransform` and `TSpectrum2Transform` are Morhac's
fast orthogonal transforms of a spectrum whose length is a power of two:
Haar, Walsh, cosine, sine, Fourier and Hartley, and the mixed
Fourier-Walsh, Fourier-Haar, Walsh-Haar, cosine-Walsh, cosine-Haar,
sine-Walsh and sine-Haar of any degree the spectrum allows, forward and
back. `FilterZonal` sets the coefficients in a region to one value and
`Enhance` multiplies them, each then transforming back. Each is ROOT's own
arithmetic, stage by stage over ROOT's working space, so every coefficient
is ROOT 6.40's to the last bit, and each object changes itself as ROOT's
does: a one-dimensional cosine or sine transform doubles its size, and a
cosine or sine mixed transform raises its degree, every time it runs; the
two-dimensional filter scales what it returns back to the source's sum,
and writes nothing when that sum is zero. What ROOT would do only by
reading memory it never set is refused in a sentence: a second call
reading past the source, or a degree raised until ROOT would divide by zero.

| What | ROOT's names here |
| --- | --- |
| one dimension | `TSpectrum(maxpositions=100)`: `Background` (of an array, with `kBackIncreasingWindow`/`kBackDecreasingWindow`, `kBackOrder2`...`8`, `kBackSmoothing3`...`15` and Compton edges; or of a histogram, with the option words `BackIncreasingWindow`, `BackOrder4`, `nosmoothing`, `BackSmoothing7`, `Compton`, `same`), `SmoothMarkov`, `Deconvolution`, `DeconvolutionRL`, `Unfolding`, `SearchHighRes`, `Search1HighRes`, `Search` (`nobackground`, `nomarkov`, `nodraw`, `goff`), `StaticSearch`, `StaticBackground`, `GetPositionX`/`Y`, `GetNPeaks`, `SetAverageWindow`, `SetDeconIterations`, `SetResolution`, `Print` |
| two dimensions | `TSpectrum2`: `Background` (`kBackSuccessiveFiltering`, `kBackOneStepFiltering`; of a `TH2` with `BackIncreasingWindow`, `BackOneStepFiltering`, `same`), `SmoothMarkov`, `Deconvolution`, `SearchHighRes`, `Search`, `StaticSearch`, `StaticBackground`, `GetPositionX`/`Y`, `Print` |
| transforms | `TSpectrumTransform(size)` and `TSpectrum2Transform(sizeX, sizeY)`: `SetTransformType(kTransformHaar` ... `kTransformSinHaar, degree)`, `SetDirection(kTransformForward` or `kTransformInverse)`, `SetRegion`, `SetFilterCoeff`, `SetEnhanceCoeff`, `Transform(source, dest)`, `FilterZonal`, `Enhance` |
| fitting peaks | `TSpectrumFit(n)`, `TSpectrum2Fit(n)`: `SetFitParameters`, `SetPeakParameters`, `SetBackgroundParameters`, `SetTailParameters`, `FitAwmi`, `FitStiefel`, `GetPositions`, `GetPositionsErrors` (2-D `GetPositionErrors`), `GetAmplitudes`, `GetAmplitudesErrors` (2-D `GetAmplitudeErrors`), `GetAreas`/`GetAreasErrors` (2-D `GetVolumes`/`GetVolumeErrors`), `GetSigma` (2-D `GetSigmaX`/`GetSigmaY`/`GetRo`), `GetBackgroundParameters`, `GetTailParameters`, `GetChi`, the `kFit…` constants |

## RooFit

`ROOT.RooRealVar`, `ROOT.RooGaussian`, `ROOT.RooFit.Save()` and the rest of
RooFit are here too, over an engine of its own, `xrdroot.roofit`, which has
only NumPy, this library's fitting, histograms, graphs and random numbers
under it. A RooFit script runs unchanged, and what it prints is what ROOT
6.40 prints: the same generated events, the same fit, the same
`RooFitResult`, the same messages in the same order.

```python
import xrdroot.pyroot as ROOT

x = ROOT.RooRealVar("x", "x", -10, 10)
mean = ROOT.RooRealVar("mean", "mean of gaussian", 1, -10, 10)
sigma = ROOT.RooRealVar("sigma", "width of gaussian", 1, 0.1, 10)
gauss = ROOT.RooGaussian("gauss", "gaussian PDF", x, mean, sigma)

data = gauss.generate({x}, 10000)          # RooRandom's TRandom3: ROOT's events
r = gauss.fitTo(data, Save=True, PrintLevel=-1)
r.Print()                                  # ROOT's table, to the digit
frame = x.frame(Title="Gaussian pdf")
data.plotOn(frame)
gauss.plotOn(frame, LineColor="r")
gauss.paramOn(frame)
frame.Draw()
```

**Why the numbers are ROOT's.**
- **Densities** are computed as RooFit's batch kernels compute them, and normalised by
  RooFit's own closed forms. Where there is no closed form, the integral is numerical, by
  RooFit's integrators ported step for step: Romberg in one dimension, adaptive cubature in
  more. Each is announced where RooFit announces one.

- **Likelihoods** are summed with RooFit's Kahan sum.
  - A value that cannot be had - a negative density, say - is packed as RooFit packs it, and
    scored as it scores it.
  - The minimiser is Minuit2 through iminuit, set up as RooFit sets it up: its step sizes,
    tolerance, strategy, call limit and error level.
- **Generation** draws from `RooRandom`'s own `TRandom3` in RooFit's order, through the same
  generator contexts:
  - a density's own generator where it has one;
  - TFoam, ported bit for bit, where it has none;
  - accept-reject for a density that is conditional on prototype data.
- **Plots** follow `plotOn`'s option list as RooFit reads it, warnings about repeated options
  included. A curve is sampled adaptively, as `RooCurve` samples one, and data carry
  Poisson intervals.

`ROOT.RooNumIntConfig` controls numerical integration precision and method
parameters. `RooAbsReal.defaultIntegratorConfig()` returns the shared global
default; `setIntegratorConfig(config)` gives a function an independent copy,
and `createIntegral(observables, NumIntConfig=config)` overrides that function's
settings for one integral. `specialIntegratorConfig(True)` creates a private
copy for editing. Romberg supports midpoint or trapezoid summation, fixed or
adaptive refinement and extrapolation controls. Adaptive Gauss–Kronrod supports
the 15, 21, 31, 41, 51 and 61 point rules on finite intervals, with configurable
precision and segment limits.

`ROOT.RooNumGenConfig` selects numeric samplers and their parameters.
`RooAbsPdf.defaultGeneratorConfig()` returns the shared configuration;
`setGeneratorConfig(config)` installs a private copy on a density, and
`specialGeneratorConfig(True)` creates one for editing. Methods are selected
separately for the dimension, conditional observables and category variables.
FOAM honors `nSample`, the dimension's `nCell` setting and `chatLevel`.
Accept/reject sampling honors the dimension's `nTrial` setting, retains its
trial cache and trims earlier production if a larger maximum is discovered.
As in ROOT, the default starts with `N/A` choices until a numeric generator
initializes the available samplers.

**What it has.**
- **Variables and functions**: `RooRealVar` (named ranges, and ranges with functions for
  ends), `RooConstVar`, `RooCategory` (bracket-defined states, shared named ranges and a
  steppable state iterator) and its derived kinds, `RooFormulaVar`,
  `RooRealProxy`, `RooCategoryProxy` and `RooTemplateProxy` for hand-written models,
  `RooGenericPdf`, `RooPolyVar`, `RooProduct` and `RooAddition`. `RooPolyFunc` is a polynomial
  in any number of variables built a term at a time (`addTerm`), and
  `RooPolyFunc.taylorExpand` expands a function about a point to first or second order.
  `RooClassFactory.makePdfInstance` and `makeFunctionInstance` turn an expression and
  its variables into a `RooGenericPdf` or `RooFormulaVar` without generated C++;
  a custom integral expression is refused. `RooFunctorBinding`, `RooFunctor1DBinding`
  and `RooFunctorPdfBinding` expose a `ROOT::Math::GradFunctor` (or `GradFunctor1D`) as
  a RooFit value or density, accepting both its Python gradient and ROOT's
  `(function, dimension, gradient-writer)` overload.
- **Densities**: the standard shapes (Gaussian, exponential, polynomial, Chebychev, Bernstein,
  ARGUS, Crystal Ball, Breit-Wigner, Landau, Poisson, gamma, chi-square, non-central
  chi-square...). `RooBernstein`'s basis is mapped from `x`'s range, or from the one
  `selectNormalizationRange` names, and its integral is analytic over any range the question
  asks for. `RooWrapperPdf` makes a density of any function, dividing it by its integral -
  or, with `selfNormalized`, only changing its type - and forwards the function's closed-form
  integral, sampling hints and parameters.
- **Compositions**: sums (`RooAddPdf`, recursive fractions too), products with conditional
  factors, `RooExtendPdf`, `RooSimultaneous`, `RooRealSumPdf`, `RooHistPdf`,
  `RooMultiVarGaussian`, `RooFFTConvPdf`, `RooKeysPdf`, and the resolution models and B
  decays. `RooRealSumPdf.expectedEvents` uses its normalization integral, including a
  range selected with `setNormRange`. Updates to HistFactory `FlexibleInterpVar`
  coefficients are reflected in expected counts. `RooExtendedBinding` gives a density's
  `expectedEvents()` as a function - 1 without the observable set it may be built with, the
  density's integral over that set with one - so an expected count can be a term in an
  expression or a parameterisation. `RooParametricStepFunction` is a binned step density whose
  first `nBins - 1` coefficients are free heights and whose last bin closes the total area to
  one. `RooLagrangianMorphFunc` morphs one-dimensional histograms
  of samples made at known couplings to any other values of them, with one vertex or a
  production and a decay vertex, flags and non-interfering couplings; its coefficient files,
  factory and persistence are not there yet.
- **Data**: `RooDataSet` and `RooDataHist` (imported from trees, histograms or slices;
  reduced, appended, binned, tabulated; with global observables) and `createHistogram`, whose
  `AutoBinning`/`AutoSymBinning` take the range from the data and whose histogram keeps the
  squares of its weights, as ROOT's does.
- **Generation**: `generate` and `generateBinned`, prototype data (`ProtoData`) included. A
  sum's generator fills every observable a chosen component does not depend on with a uniform
  draw, as `RooAddGenContext` does.
- **Fitting**: `fitTo` and its options, `createNLL`, `RooMinimizer` (MIGRAD, HESSE, MINOS)
  and `RooFitResult`, including `createHessePdf`, `randomizePars` and `correlation`.
  Constraint terms are found in products, or given, and normalised over the global
  observables, as RooFit does.
- **Studies and plots**: `RooMCStudy`, with `Constrain` drawing each sample's parameter values
  from the model's constraints and keeping them as the `<p>_gen` columns a pull is measured
  against; `RooPlot` with components, ranges, projection
  ranges, slices, projections over data, error bands, `chiSquare`, `residHist`, `pullHist`
  and `paramOn`.
- **The workspace**: `RooWorkspace` with its factory language (`SUM`, `PROD`, `EXPR`,
  `SIMUL`...). `writeToFile(filename)` writes native ROOT records for Gaussian,
  Chebychev, polynomial and Bernstein models, formulas, wrapped functions, polynomials in several
  variables, sums and recursive fractions, real variables and
  categories, and unweighted datasets of real observables. Snapshots, named sets,
  errors, attributes, fixed binnings, named ranges and private integration settings
  are preserved. `writeToFile(filename, False)` appends file cycles, and `Write()`
  writes into the current `TFile` or subdirectory and returns the written workspace
  key's byte count. Unsupported model or dataset forms are refused before an existing
  file is truncated.
- **Moments and morphs**: `mean(x)`, `sigma(x)` and `moment(x, order, central, root)`
  are functions of the parameters, and `RooMomentMorphFuncND` moves and stretches
  densities by them, between those of a grid.
- **Models compiled for a set**: `RooFit.Detail.compileForNormSet(pdf, set)` gives the
  copy a likelihood evaluates, its densities normalised; `redirectServers` and
  `recursiveRedirectServers` give a function other inputs.
- **HS3**: `RooJSONFactoryWSTool` writes a workspace as the JSON document ROOT 6.40.04 writes,
  and reads one back: densities, functions, HistFactory channels, binned and unbinned data,
  domains, likelihoods, `ModelConfig`s and snapshots. `RooFit.JSONIO` takes exporters and
  importers of your own (`registerExporter`, `registerImporter`) and ROOT's tables of keys and
  factory expressions. A class nothing can write is refused; ROOT leaves it out of the document.
- **ASCII configuration files**: `RooArgSet.writeToFile` writes the set as ROOT writes it -
  `f =  0.45 +/- 0.03 L(0 - 1) `, five significant figures by the error's precision, then
  `C`, `L(lo - hi)`, `B(n)` and the unit - and `readFromFile` reads such a file back:
  sections, `include`, `echo`, `abort`, `if`/`else`/`endif`, and the deprecated `P(...)`
  and `F(...)`, with ROOT's own warnings and errors. Values are read as `RooFit::toDouble`
  reads them, so an unbounded `L(-INF - +INF)` line does not read back, as in ROOT.
- **Messages**: `RooMsgService` and `RooAbsReal` evaluation-error logging controls. A
  conditional density whose normalisation integral depends on another observable says so on
  the `FastEvaluations` INFO topic when a non-legacy evaluation backend builds its likelihood.
  `setEvalErrorLoggingMode` accepts the constants or names `PrintErrors`, `CollectErrors`,
  `CountErrors` and `Ignore`. `logEvalError` follows that policy; `numEvalErrors` counts
  errors, `numEvalErrorItems` counts objects with collected messages, and `printEvalErrors`
  writes the log to a Python stream or `std::cout`. `clearEvalErrorLog` clears the collected
  messages in collect mode, or the counter in count mode. Switching modes preserves both
  stores, as ROOT does.

**What it refuses.** A class or method RooFit has that this engine does not is refused by
name, like the rest of the namespace: `ROOT has RooCustomizer; xrdroot.pyroot does not yet`.
The same goes for, among others:
- `RooNDKeysPdf`, `RooLagrangianMorphFunc`, `RooMultiPdf`, `RooParamHistFunc`,
  and the `RooMCStudy` add-on modules;
- the graph printers.

Refusing is better than a curve or a fit that is almost ROOT's. A workspace read from a ROOT
file is read into the same engine, class by class; a class it has no maker for - or one whose
C++ code the file holds for ROOT to compile - is refused by name.
`xrdroot diff` compares workspace definitions, shared model references, parameters,
datasets, snapshots and named sets. It normalizes `TProcessID` UUID spellings while
checking reference sharing; ordinary UUID-looking `TNamed` titles remain literal.
An unreadable workspace is reported as not compared and makes the command exit with
status 1, including when neither file's workspace can be read.

## RooStats

`ROOT.RooStats` is RooStats 6.40 over the same engine: the calculators and intervals of a
limit or a discovery, printing what ROOT prints and drawing from `RooRandom`'s `TRandom3` in
ROOT's order, so toys are ROOT's toys.

```python
import xrdroot.pyroot as ROOT

f = ROOT.TFile.Open("example_combined_GaussExample_model.root")   # hist2workspace's
w = f.Get("combined")
data, sb = w.data("obsData"), w.obj("ModelConfig")
poi = sb.GetParametersOfInterest().first()
b = sb.Clone("B")
poi.setVal(0)
b.SetSnapshot(ROOT.RooArgSet(poi))

calc = ROOT.RooStats.AsymptoticCalculator(data, b, sb)
calc.SetOneSided(True)
inverter = ROOT.RooStats.HypoTestInverter(calc)
inverter.UseCLs(True)
inverter.SetFixedScan(6, 0, 3)
result = inverter.GetInterval()
print(result.UpperLimit(), result.GetExpectedUpperLimit(0))
ROOT.RooStats.HypoTestInverterPlot("scan", "CLs scan", result).Draw("CLb 2CL")
```

**What it has.**
- **Models**: `ModelConfig` - kept in its workspace by name, and read back with it - and the
  helpers of `RooStatsUtils` (`FactorizePdf`, `MakeNuisancePdf`, `StripConstraints`,
  `PValueToSignificance`, ...), `NumberCountingPdfFactory` and `NumberCountingUtils`.
- **Intervals**: `ProfileLikelihoodCalculator` and `LikelihoodInterval` (with Minuit's
  contours and `LikelihoodIntervalPlot`); `FeldmanCousins` and `NeymanConstruction` with
  `ConfidenceBelt`; `BayesianCalculator` (numerical integration and scans, its posterior
  plot); `MCMCCalculator`, `MetropolisHastings`, `MarkovChain`, the proposal functions and
  `ProposalHelper`, `MCMCInterval` and `MCMCIntervalPlot`.
- **Tests**: `ProfileLikelihoodTestStat` and the other test statistics, `ToyMCSampler`,
  `FrequentistCalculator`, `HybridCalculator`, `AsymptoticCalculator` (its Asimov data,
  global observables and expected p-values), `HypoTestResult`, `SamplingDistribution`,
  `SamplingDistPlot` and `HypoTestPlot`.
- **Limits**: `HypoTestInverter` - fixed scans and the automatic search - with
  `HypoTestInverterResult` (interpolated and expected limits, `ExclusionCleanup`) and
  `HypoTestInverterPlot`'s observed curve and expected bands.
- **Files**: `Write` puts a `SamplingDistribution`, a `HypoTestResult` - its toys with it - or a
  `HypoTestInverterResult` in the current file as ROOT does, and either program reads it back.
- **Inspection**: `ProfileInspector`.
- **Models and data**: `SPlot`, whose weights go into the dataset it is given or a copy, and
  `BernsteinCorrection`, with the sampling distributions its toys fill. `RooJeffreysPrior` is
  the prior a model has for its own parameters: one fit for each value of it.

**Why the numbers are ROOT's.** The fits are RooFit's, set up as RooStats sets them up - its
retries included. The one-dimensional minimisation, integration and root finding are
MathCore's and GSL's, ported: Brent's minimiser and root finder, QAGS, and Cephes' normal
quantiles. The asymptotic formulae are RooStats' own, step for step.

Numerical Bayesian calculations batch parameter evaluations for analytic HistFactory
models. Independent posterior integrals keep separate adaptive subdivisions, ROOT's
point order and stopping rules. Custom models and unsupported normalization choices
use the ordinary evaluator.

**What it refuses**, by name: `HypoTestInverter`'s rebuilt limit distributions, the
spline interpolation of a scan, and PROOF.

An `MCMCInterval` is found from the chain's histogram, from a keys density of its points
(`SetUseKeys`) - its highest part that holds the level, searched for and printed as ROOT
does - or, in one parameter, from the bins the chain visits (`SetUseSparseHist`); and
`ProposalHelper::SetClues` takes a dataset to send the chain to.

## HistFactory

`ROOT.RooStats.HistFactory` builds a model from histograms, as `hist2workspace` and
`MakeModelAndMeasurementFast` build it: the same `RooWorkspace`, the same `ModelConfig`, the
same printout, on the RooFit engine - not a translation into another format - so everything
RooStats does with a HistFactory model it does here.

```python
import xrdroot.pyroot as ROOT

meas = ROOT.RooStats.HistFactory.Measurement("meas", "meas")
meas.SetOutputFilePrefix("./results/example")
meas.SetPOI("SigXsecOverSM")
meas.AddConstantParam("Lumi")
meas.SetLumi(1.0)
meas.SetLumiRelErr(0.10)
chan = ROOT.RooStats.HistFactory.Channel("channel1")
chan.SetData("data", "data/example.root")
chan.SetStatErrorConfig(0.05, "Poisson")
signal = ROOT.RooStats.HistFactory.Sample("signal", "signal", "data/example.root")
signal.AddOverallSys("syst1", 0.95, 1.05)
signal.AddNormFactor("SigXsecOverSM", 1, 0, 3)
chan.AddSample(signal)
meas.AddChannel(chan)
meas.CollectHistograms()
w = ROOT.RooStats.HistFactory.MakeModelAndMeasurementFast(meas)
```

**What it has**: `Measurement`, `Channel`, `Sample` and `Data`; overall, shape and
normalisation systematics (`OverallSys`, `HistoSys`, `NormFactor`, `ShapeSys`,
`ShapeFactor`, `StatError`) with Gaussian, Poisson, Gamma and log-normal constraints;
`FlexibleInterpVar`, `PiecewiseInterpolation` and `ParamHistFunc`; Asimov datasets;
`PrintTree`. HistFactory workspaces written by ROOT are read, and the output files hold the
measurement itself (`meas`) as ROOT 6.40 streams it, byte for byte, beside the histograms.

**From XML**: `xrdroot prepareHistFactory [DIR]` lays out `config`, `data` and `results` with
the examples of ROOT's tutorials (`ROOT_TUTORIAL_DIR` says where those are), and
`xrdroot hist2workspace config/example.xml` makes the workspaces of every measurement a
configuration describes, with ROOT's options, output and refusals:

```console
$ ROOT_TUTORIAL_DIR=root/tutorials xrdroot prepareHistFactory .
$ xrdroot hist2workspace config/example.xml       # results/example_combined_..._model.root
$ xrdroot hist2workspace -v config/example.xml    # -v: each element read, each step; -vv: more
$ xrdroot hist2workspace -disable_binned_fit_optimization config/example.xml
```

`ROOT.RooStats.HistFactory.ConfigParser` is the reader alone: `GetMeasurementsFromXML(driver)`
gives the measurements, whose `CollectHistograms` then reads the histograms. As in ROOT, the
documents are not held to the `HistFactorySchema.dtd` they name, and an attribute or element
the parser does not know ends the run. The schema copied is ROOT 6.40.04's own
(`roofit/etc/HistFactorySchema.dtd`, LGPL-2.1-or-later), kept in `src/xrdroot/etc`, which is
what `gROOT->GetEtcDir()` answers. A configuration that cannot be built ends with the status
of ROOT's abort, 134, and the reason.

**What it refuses**: writing a measurement as XML (`PrintXML`), a shape factor's initial
shape, and keeping the data histogram's errors in the workspace
(`Configuration::storeDataError`).

## TMVA

`ROOT.TMVA.Factory`, `ROOT.TMVA.DataLoader`, `ROOT.TMVA.Reader` and the rest of TMVA are
here, over an engine of its own, `xrdroot.tmva`, with NumPy under it and scikit-learn,
SciPy, XGBoost and - where it has a wheel - PyTorch for the methods that learn
iteratively (`pip install xrdroot[tmva]`). A TMVA macro runs unchanged: its option
strings are read as TMVA reads them, and it prints TMVA's messages and tables, writes
TMVA's output file - `dataset/InputVariables_*`, `Method_<type>/<title>`, `TestTree` and
`TrainTree` - and TMVA's weight files, `dataset/weights/<job>_<title>.weights.xml`.

```python
import xrdroot.pyroot as ROOT

loader = ROOT.TMVA.DataLoader("dataset")
for name in ("var1", "var2", "var3", "var4"):
    loader.AddVariable(name, "F")
loader.AddSignalTree(signal)
loader.AddBackgroundTree(background)
loader.PrepareTrainingAndTestTree("", "SplitMode=Random:NormMode=NumEvents:!V")

output = ROOT.TFile.Open("TMVAC.root", "RECREATE")
factory = ROOT.TMVA.Factory("TMVAClassification", output, "!V:AnalysisType=Classification")
factory.BookMethod(loader, ROOT.TMVA.Types.kBDT, "BDT", "NTrees=850:MaxDepth=3")
factory.TrainAllMethods(); factory.TestAllMethods(); factory.EvaluateAllMethods()
print(factory.GetROCIntegral(loader, "BDT"))

reader = ROOT.TMVA.Reader("!Color:!Silent")      # and back, one event at a time
```

**ROOT to xrdroot.**
- **The data set** - the split, the renormalisation, the correlation matrices - is TMVA's
  to the digit: the events are drawn from TMVA's `TRandom3(SplitSeed)` and shuffled as
  libc++'s `std::shuffle` shuffles them.
- **The transformations** (`I`, `N`, `D`, `P`, `G`, `U` and chains of them, per class or
  for all) are TMVA's, PCA's eigenvectors by the same Householder reduction and QL iterations
  (JAMA's, as `TMatrixDSymEigen` has them), signs and all.
- **The evaluation** is TMVA's: the efficiencies from its 10000-bin cumulative histograms
  and root finder, the ROC integral from `ROCCurve`, the regression's biases, RMS and
  mutual information, the multiclass 1-vs-rest tables and confusion matrices.
- **The Reader** takes `&var` addresses (cells) from a macro and one-element arrays from
  Python; `EvaluateMVA`, `EvaluateRegression`, `EvaluateMulticlass`, `GetProba`,
  `GetRarity`, `GetMVAError` and `FindMVA` are TMVA's. It reads every weight file the
  Factory here writes, and TMVA's own for the methods listed below as read.
- **CrossValidation** splits folds by `SplitExpr` or TMVA's own shuffled draw, trains a
  method per fold and a `CrossValidation` method over them; the Envelope
  `TMVA::Experimental::Classification` is here too.
- **`TMVA::Experimental`**: `RTensor` (`RTensor("float")` is `RTensor<float>`, and
  `numpy.asarray` views it), `AsTensor`, `AsRTensor` (a NumPy array's memory, in its
  layout), `RReader`, `Compute`, `RStandardScaler`, `RBDT` and `SaveXGBoost`; and
  `ROOT.Experimental.ML.RDataLoader` - over one frame or a list of them, split frame by
  frame with `load_eager=True`, and two frames balanced by `sampling_type`
  (`"undersampling"`, `"oversampling"`), `sampling_ratio` and `replacement`.
- **The genetic algorithm** (`GeneticFitter`, `IFitterTarget`, `Interval`) is TMVA's, draw
  for draw.
- **`TMVA::DNN`**, TMVA's deep-learning vocabulary: `EActivationFunction`,
  `EOutputFunction` and `ELossFunction`, whose members carry TMVA's own numbers and
  letters; `TCpuMatrix<T>` (`TCpuMatrix("float")` is `TCpuMatrix<float>`), the CPU
  backend's matrix, which a `TMatrixT<T>` is made from and makes; and the free
  functions `evaluate<Arch>(...)` and `evaluateGradients<Arch>(...)` of a loss
  function, over the three loss functions TMVA has - cross entropy, mean squared
  error and softmax cross entropy - and their gradients, weighted per row of the
  matrix as `TMVA/DNN/Architectures/Cpu/LossFunctions.hxx` weights them. `TCpu<T>`,
  `TCpuTensor<T>`, `TNet<T>` and `TDeepNet<T>` - the backend's own tensors, dense,
  convolutional and recurrent layers and the training over them - are refused by
  name, so TMVA's DNN unit tests beyond the loss functions do not run.

**The methods, and what trains them.** Where the method is TMVA's closed form or TMVA's
own sampler, it is ported, and its outputs are TMVA's to single precision; where TMVA
trains iteratively, a library does, with TMVA's options mapped onto it.

| Method | Trained by | Against TMVA 6.40 (the tutorials' samples) |
|---|---|---|
| `LD`, `Fisher` (and `Mahalanobis`) | TMVA's sums and inversions | coefficients and outputs exact |
| `Likelihood` (`Spline0`-`Spline2` PDFs, `TransformOutput`) | TMVA's PDFs, smoothing and interpolation | outputs exact, ranking too |
| `Cuts` (`FitMethod=MC`, `GA`; `FMax`/`FMin`/`FSmart`) | TMVA's Monte Carlo and genetic samplers | cuts and efficiencies exact |
| `FDA` (`FitMethod=MC`, `GA`) | TMVA's samplers over the user's formula | MC exact; GA see below |
| `PDERS` (every kernel; `Unscaled`, `MinMax`, `RMS`, `Adaptive`) | TMVA's adaptive box, in single precision | outputs exact, search tree written node for node |
| `PDEFoam` (one foam, two, multiclass, regression) | TMVA's foam, draw for draw | outputs exact |
| `KNN` | brute-force neighbours, TMVA's scaling and kernels | outputs exact |
| `SVM` | TMVA's own optimisation of its working set (a regression: scikit-learn's `SVR`) | support vectors exact |
| `BDT` (`AdaBoost`, `RealAdaBoost`, `Grad`, `Bagging`, `AdaBoostR2`; regression, multiclass) | TMVA's own trees, boosting and bagging | trees exact |
| `MLP` (`BFGS`, `BP`; Bayesian regulator) | NumPy back-propagation, SciPy's L-BFGS | ROC 0.921 vs 0.919 |
| `DL`/`DNN` (dense, convolutional, pooling, batch normalisation, RNN, LSTM, GRU) | NumPy, by TMVA's layers, loaders and optimisers | weights to about 1e-7 for a given seed |
| `RuleFit` (`RFTMVA`) | a boosted scikit-learn forest, a gradient-directed path | ROC 0.893 vs 0.875 |
| `Category` | its sub-methods, each over its own data set | as its sub-methods |
| `CrossValidation` | its folds' methods | as they |
| `PyRandomForest`, `PyAdaBoost`, `PyGTB` | scikit-learn, as TMVA's PyMVA wraps it | - |
| `PyTorch` | the user's own `TorchScript` model, trained by the user's own loop | - |
| `PyKeras` | the user's own Keras model, trained by Keras on the events | - |

**Why some are not TMVA's to the digit.** A deep network's products are rounded by
whichever BLAS library works them out, its dropout is seeded from the clock, and TMVA's
`FDA_GA` and `TMVAGAexample` draw from a generator seeded from the clock too
(`GeneticAlgorithm`'s store is `TRandom3(0)`), so ROOT does not repeat itself either. After
reading a weight file TMVA does not process a method's options again, so a PDERS read back
evaluates with the box kernel, whatever was booked - xrdroot does the same, since that is what
TMVA's test outputs are.

**A ROC curve of one's own.** `TMVA::ROCCurve` takes outputs for signal and background, or
outputs with a `std::vector<bool>` that says which is which, each with or without weights, or a
vector of tuples; `GetROCIntegral`, `GetEffSForEffB`, `GetROCCurve` and `GetMvas` are ROOT's.

**SOFIE** - `TMVA::Experimental::SOFIE` - turns a trained network into C++. `RModelParser_ONNX`
(no `onnx` package is needed), `PyKeras::Parse` and `PyTorch::Parse` read a file, or an `RModel`
is put together from `ROperator_Gemm`, `ROperator_Relu`, `ROperator_Sigmoid`, `ROperator_Tanh`
and `ROperator_Softmax`; `Generate` and `OutputGenerated` write the header and the weights, which
are ROOT's letter for letter. The header is then included like any other and its `Session` run:

```python
SOFIE = ROOT.TMVA.Experimental.SOFIE
model = SOFIE.RModelParser_ONNX().Parse("Higgs.onnx")
model.Generate(SOFIE.Options.kDefault, 1)
model.OutputGenerated("Higgs.hxx")
ROOT.gInterpreter.Declare('#include "Higgs.hxx"')
answer = ROOT.TMVA_SOFIE_Higgs.Session("Higgs.dat").infer(values)
```

`RSofieReader` does all of that for a file at once, and `SofieFunctor<N, Session>` makes of a
session what `RDataFrame::Define` calls. Any other ONNX operator or Keras layer is refused by its
name.

`RModel_GNN` and `RModel_GraphIndependent` read the networks of DeepMind's `graph_nets` -
perceptrons, single layers and perceptrons with a `LayerNorm`, which pass on sums - with
`ParseFromMemory(module, graph, filename)`. Their sessions change a `GNN_Data` in place, which
`Copy` copies and `Concatenate` joins to another. A network that passes on the mean is refused,
because the code ROOT 6.40 writes for it does not compile.

**PyMVA's `PyTorch`** trains nothing itself, as ROOT's does not: `UserCode=<file>` names a
Python script that builds a `TorchScript` model, saves it, and leaves `load_model_custom_objects`
holding its training loop, loss, prediction function and (optionally) optimiser. xrdroot runs
that script, loads `FilenameModel`, hands the loop the training events as dataloaders - one-hot
targets for a classification or a multiclass, the targets themselves for a regression, the last
`ValidationSize` of them held back to validate on - and writes the best model, or the last one,
to `FilenameTrainedModel`. The weight file holds no weights, only those options, exactly as
ROOT's writes none, so a `Reader` loads the trained model on its first evaluation. It needs
`pip install 'xrdroot[pymva]'`.

**PyMVA's `PyKeras`** wraps a Keras model the same way, except that Keras does the training.
The user's script builds a model, **compiles** it and saves it (`.keras`, or `.h5`); xrdroot
loads `FilenameModel` and calls `model.fit` on the training events as NumPy arrays of single
precision - the class one-hot or the targets beside them, each event's weight as the sample's,
the last `ValidationSize` of them held back to validate on. ROOT's options become Keras's
callbacks: `SaveBestOnly` writes the model whenever the validation loss improves,
`TriesEarlyStopping` stops the training, `LearningRateSchedule` and `TensorBoard` set the rate
and log the run, and without `SaveBestOnly` the last model is written at the end. `NumThreads`
sizes TensorFlow's pools and `GpuOptions=allow_growth=True` lets its GPU's memory grow.
`UserCode=<file>` may leave `load_model_custom_objects` for `load_model` to rebuild the user's
own layers with. A multiclass model's softmax row is TMVA's one output per class; a
classification's first output is the chance of the signal class, as it is ROOT's. The weight
file holds no weights, and the model is loaded from `FilenameTrainedModel` on first
evaluation. It needs `pip install 'xrdroot[pymva]'`, which brings TensorFlow: xrdroot's Keras
is `tf.keras`, whatever `tf.keras` was asked for, since TensorFlow is the only backend here.

**What it refuses.** A method this engine does not have is refused by name when booked or
read: `HMatrix`, `CFMlpANN`, `TMlpANN`, `BoostedFisher` (TMVA's generalised boosting), and
SOFIE. So are the options that need
what is not here: `FitMethod=SA` and `MINUIT` and a MINUIT `Converger`, RuleFit's
`RFFriedman`, the `Spline3`, `Spline5` and `KDE` PDFs, PDEFoam's decision-tree cell splitting and kernels, and the DL layers other
than dense (`CONV`, `MAXPOOL`, `RNN`, `LSTM`, `GRU`, `BNORM`...). PDE-Foam writes its foams
beside the weight file as trees of cells. It also reads TMVA's own `_foams.root`, whose
`PDEFoam` objects link their cells by `TRef`, so an Application given ROOT's weight files
answers as ROOT does. `RStandardScaler.Save` and `SaveXGBoost` write trees that
xrdroot reads but ROOT does not. TMVA's standalone `.class.C` files are not written.

## Neural networks

`ROOT.TMultiLayerPerceptron` is ROOT's own network, and `ROOT.TMLPAnalyzer` the class that
looks at one afterwards; `ROOT.TNeuron` and `ROOT.TSynapse` are the units it is built from.
The layout string is ROOT's - the input expressions, then how many neurons each hidden layer
has, then the output expressions, `"@msumf,@ptsumf,@acolin:5:3:type"` - and an `@`
normalises that expression to mean 0 and RMS 1 over the tree, a trailing `!` makes the output
layer a sigmoid (one output) or a set of softmaxes.

```python
import xrdroot.pyroot as ROOT

net = ROOT.TMultiLayerPerceptron("@x,@y:5:3:f", tree, "Entry$%2", "(Entry$+1)%2")
net.Train(100, "text,graph,update=10")
print(net.Result(0), net.Evaluate(0, [0.4, -0.2]))
net.Export("nn", "python")
net.DumpWeights("weights.txt")

ana = ROOT.TMLPAnalyzer(net)
ana.GatherInformations()
ana.CheckNetwork()
ana.DrawDInputs()
```

**ROOT to xrdroot.**
- **The training is ROOT's arithmetic**, operation for operation, from
  `math/mlp/src/TMultiLayerPerceptron.cxx`: the summed derivatives divided by the sample's
  length, the six learning methods (`kStochastic`, `kBatch`, `kSteepestDescent`,
  `kRibierePolak`, `kFletcherReeves` and the default `kBFGS`), the parabolic line search with
  its widening and narrowing, and the epoch loop that stops on `minErrorTrain`/`minErrorTest`.
  Given the same starting weights, the epochs print ROOT's errors digit for digit.
- **`Train`'s options** are ROOT's: `text`, `graph`, `update=N`, `+` to keep the weights the
  network has instead of randomising them, `current` to draw in the canvas already there.
  `Result`, `GetError(event)` and `GetError(kTraining|kTest)`, `Evaluate`, `DrawResult` (with
  `test`, `train`, `comp` and `nocanv`) and `Draw` of the network itself are ROOT's too.
- **`TNeuron`'s sigmoid** is evaluated as the logistic ROOT's table of it approximates, with
  the same saturation at both ends and ROOT's own `exp(-|x|)` derivative past |x| = 5.
- **`DumpWeights`** writes ROOT's three comments and one number per line, and `LoadWeights`
  reads them back as ROOT reads them - the two normalisations as `Float_t`. The numbers are
  written with more digits than ROOT's six, so a dump and a load give the same network back.
  `Export` writes the `C++`, `FORTRAN` and `PYTHON` functions ROOT's does.
- **`Randomize`** draws every weight from a `TRandom3` seeded from the clock, as ROOT's own
  does, so no two runs agree - ROOT's included. `Randomize(seed)` fixes the seed for a test.
- **`TMLPAnalyzer`** fills the two trees `GatherInformations` makes: the leverage of every
  input, shifted up and down by a tenth of its RMS on every test entry, and an I/O tree of
  the inputs, outputs and truths `DrawTruthDeviations`, `DrawTruthDeviationInOut`,
  `DrawTruthDeviationInsOut` and the tutorial's own `Out.Out0-True.True0` draw read.

## Columns

```python
tree.show()  # one line per column: name, type, variable or not
tree.typenames()  # {'Muon_pt': 'float32', 'nMuon': 'int32', ...}
tree.keys()  # every column
tree.readable()  # the ones this reader decodes
tree.unreadable  # {name: why not}, rather than quietly missing
```

A column comes back as one of three things, and which one is knowable in
advance from `tree[name].is_jagged` and `typename`:

| The column | What `array()` gives |
| --- | --- |
| a plain number (`x/F`) | a NumPy array of one value per entry |
| a fixed array (`x[10]/F`) | a NumPy array of shape `(entries, branch.length)` |
| a variable one (`x[n]/F`) | a `Jagged` — rows of different lengths |
| a character leaf (`x/C`) | a `list[str]` |
| a string, `std::string` or `TString` | a `list[str]` |
| an STL container | a `list`, one Python object per entry |

```python
tree["nMuon"].array()  # array([2, 0, 3, ...], dtype=int32)
tree["Muon_pt"].array(0, 1000)  # <Jagged 1000 rows of 2431 float32 values>
jets = tree["Muon_pt"].array()
jets[7]  # array([22.5, 19. ], dtype=float32)
jets.lengths()  # array([2, 0, 3, ...])
jets.content, jets.offsets  # every value, and where each row starts and stops
jets[100:200]  # a Jagged of those rows, sharing the same values
values, width = jets.padded()  # a flat rectangle and its width
```

A `Jagged` is kept the way Awkward Array and Arrow keep a list — one flat
array of values and one of offsets — so `jets.to_awkward()` and
`jets.to_arrow()` hand it over without copying the values. Every column is
decoded in C: a basket's bytes become an array in one pass, and the rows of a
variable column are cut out of it by one mask rather than one slice each.

Entry numbers behave like a Python slice, negatives included:
`branch.array(-1000)` is the last thousand entries.

## Reading a file that does not fit

`iterate` walks the tree in batches, holding one batch rather than one file:

```python
for batch in tree.iterate(["Muon_pt", "Muon_eta"], step=50_000):
    analyse(batch["Muon_pt"], batch["Muon_eta"])
```

`tree.arrays()` is the same for one range, and takes every readable column
when it is not told which.

## A cache between the tree and the file

Without a cache a basket is a read of the file, so walking a tree of five branches costs
five reads for every cluster of entries. `SetCacheSize` makes a `TTreeCache`, which fetches
the baskets of the cached branches for a whole cluster in one read and serves the rest of
that cluster from memory:

```python
tree.SetCacheSize(10_000_000)       # bytes of baskets to keep; -1 is ROOT's 30 MB
stats = TTreePerfStats("ioperf", tree)
for entry in range(tree.GetEntries()):
    tree.GetEntry(entry)
stats.Print()                       # ReadCalls = how many reads the file really served
stats.SaveAs("ioperf.root")         # a TGraph of each read, entry against offset
```

| call | what it does |
|---|---|
| `TTree::SetCacheSize(bytes)` | make the cache, or drop it at `0`; `-1` is ROOT's 30 MB default |
| `TTree::GetCacheSize()` | the size the cache keeps, `0` when there is none |
| `TTree::AddBranchToCache(name, sub)` | cache a branch by name, wildcard or `"*"`, and with `sub` the branches under it; 0, or -1 for a name no branch has |
| `TTree::DropBranchFromCache(name, sub)` | stop caching them; `-1` for a name no branch has |
| `TTree::SetCacheEntryRange(first, last)` | cache the baskets of those entries only |
| `TTree::SetCacheLearnEntries(n)`, `TTreeCache::SetLearnEntries(n)` | the entries watched before the cache settles on the branches actually read |
| `TTree::StopCacheLearningPhase()` | settle now: prefetch for the branches read so far and no others |
| `TFile::GetCacheRead(tree)` | the cache this file reads `tree` through |
| `TTreeCache::GetEfficiency()`, `GetEfficiencyRel()` | baskets found in the cache over those fetched, and over every basket read |
| `TTreeCache::GetCachedBranches()`, `Print()`, `IsLearning()`, `GetBufferSize()` | what is cached, printed in ROOT's lines, and whether it is still watching |
| `TTreeCache::SetEntryRange(first, last)`, `FillBuffer()`, `SetBufferSize(bytes)` | narrow the entries, bring the cluster being read home now, resize the buffer |
| `TTreePerfStats(name, tree)` | count the reads the file serves, in `GetReadCalls`, `GetBytesRead`, `Print` and `SaveAs` |

Baskets written into a file of their own (`TBranch::SetFile`) are not cached: their bytes
are read through that file's own source. A tree still being filled reads nothing, so it
keeps only the size it was given.

## Expressions

A name `arrays` is given that is not a branch is a `TTree::Draw` expression —
ROOT's `TTreeFormula` language — and comes back under its own text. `cut` is a
selection in the same language:

```python
batch = tree.arrays(
    ["nJet", "Sum$(jet_pt > 30)", "jet_pt * cosh(jet_eta)"],
    cut="nJet >= 2 && met > 50",
    aliases={"met": "sqrt(met_x*met_x + met_y*met_y)"},
)
batch["Sum$(jet_pt > 30)"]  # array([2., 3., 1., ...]), one per entry
batch["jet_pt * cosh(jet_eta)"]  # a Jagged, one per jet
```

Only the branches the expressions and the cut need are read, once each, and
`iterate` and a chain's `arrays` take the same arguments. The language on its
own is `xrdroot.compile_formula`, for anything built on top of it:

```python
f = xrdroot.compile_formula("Max$(jet_pt)", tree.keys())
f.branches  # ('jet_pt',) — resolved to the tree's own names
f.evaluate(tree.arrays(f.branches))  # array([88., 0., 41.5, ...])
values, valid = f.evaluate_masked(columns)  # where an index ran off the end
```

Everything is evaluated over the whole batch at once, on the flat values and
offsets a `Jagged` is made of: `Sum$(jet_pt > 30)` over a million entries of
six jets each takes about 80 ms, and `jet_pt * cosh(jet_eta)` about 125 ms,
against some 75 ms for the same arithmetic written in NumPy by hand.

| ROOT | Here |
| --- | --- |
| `+ - * /`, `%`, `& \| << >> ~`, `== != < <= > >=`, `&& \|\| !`, `? :` | the same, with C's precedence; arithmetic in `double`, so `3/2` is `1.5`; `%` and the bitwise operators on integers truncated toward zero |
| `x^2` | a power, as ROOT's formulas have always read it — not C's exclusive or |
| `(int)x`, `int(x)`, `(double)`, `(float)`, `(bool)`, `Long64_t`… | C++'s conversions |
| `1`, `0x1f`, `2.5f`, `1e3`, `"text"` | numbers as C++ writes them, and strings to compare a string branch with |
| `TMath::Abs`, `Sqrt`, `Power`, `Exp`, `Log`, `Log10`, trigonometry and its inverses and hyperbolics, `ATan2`, `Min`, `Max`, `Floor`, `Ceil`, `Nint`, `Sign`, `Hypot`, `Erf`, `Erfc`, `Gamma`, `Gaus`, `BreitWigner`, `IsNaN`, `Finite`, `Even`, `Odd`, `Pi()`, `TwoPi()`, `E()`… | the same functions, over whole arrays |
| `abs`, `fabs`, `sqrt`, `pow`, `exp`, `log`, `sin`… `fmod`, `round`, `min`, `max`, `std::` in front of any | C's `<cmath>` |
| `strstr(s, "abc")`, `s == "abc"` | string branches: containment and equality |
| `evt.P3.Px`, `P3.Px`, `friend.x`, `ArrayI16` for `ArrayI16[10]` | branch names; the longest branch a dotted name spells wins |
| `x[0]`, `m[1][2]`, `x[n-1]`, `m[][2]`, `x[]` | an index, any expression; `[]` loops over the dimension |
| `x.size()`, `@x.size()` | how many elements a collection holds; without `@`, of each innermost one |
| `Length$(x)`, `Sum$(x)`, `Min$(x)`, `Max$(x)`, `MinIf$(x, c)`, `MaxIf$(x, c)` | one value per entry over the elements of `x`; `0` for an entry with none |
| `Alt$(x[3], -1)` | `x[3]`, or `-1` where there is no `x[3]` |
| `Entry$`, `Entries$`, `LocalEntry$`, `Iteration$`, `Length$` | where the loop is |

**The implicit loop.** A branch that is a collection makes the expression one
value per *element*: `jet_pt * 2` is a `Jagged` of one value per jet. Every
dimension not given an index is looped over; the dimensions looped over are
matched left to right across the branches, ignoring the ones given an index;
and dimensions matched together share one index and run to the *shortest* of
them, as ROOT documents. A number per entry, or `jet_pt[0]`, goes with every
element. So with `m` a `[3][3]` array and `v` one of five, `m - v` is nine
values, `m[i][j] - v[i]`; `m[][2] - v` is three; and `pt + eta` over three and
two elements is two — where go-hep's port refuses collections of different
lengths, this does what ROOT does. `Formula.per_element` says which kind an
expression is, when it was compiled against a mapping of names to their
dimensions, as `arrays` compiles it.

**What is missing.** `pt[3]` of an entry with two jets has no value. ROOT's
`Draw` leaves such an entry out, and so does `evaluate`: a row of elements
loses the missing ones, and a value per entry is `NaN`. `evaluate_masked`
gives the mask instead, and `Alt$` the fallback. A cut leaves out entries whose
cut is missing too.

**Cuts.** A cut that is one value per entry keeps the entries where it is
nonzero. One that loops — `jet_pt > 30` — is applied element by element, as
`Draw` applies it, to every column that is one value per element: expressions
that loop, variable-length branches and fixed arrays alike, pairing its
elements with theirs up to the shorter of the two. An entry is kept when any
of its elements passes, so the columns still line up.

What it will not do is refused by name: a name no branch has, with the nearest
that do; a member of an object the tree holds whole; a method other than
`size()`; and one of ROOT's rarer loops — a branch indexed by a collection
beside another looped over outside the index, which ROOT runs as two nested
loops.

## Draw and Scan

`tree.draw` is ROOT's `TTree::Draw`, and `tree.scan` its `TTree::Scan`, on a
tree, a tree with friends and a chain alike:

```python
h = tree.draw("jet_pt", "Sum$(jet_pt > 30) > 1")  # a TH1F called htemp
h.entries, h.mean(), h.std(), h.selected  # selected: what Draw returns
h2 = tree.draw("eta:phi>>map(64, -3.2, 3.2, 50, -2.5, 2.5)", "pt > 20")
p = tree.draw("response:pt", "", "prof")  # a TProfile of response in bins of pt
print(tree.scan("run:event:nJet", "nJet > 4", entries=100))
```

## The tree as a spreadsheet

`TTreeViewer` is what a spreadsheet is to a csv file: open the tree, and the data
is there — the columns with their types, pages of rows to scroll, a plot a
double-click away, and a filter typed rather than coded:

```python
import xrdroot.pyroot as ROOT

viewer = ROOT.TTreeViewer(f["events"])       # or tree.StartViewer()
viewer.columns()                             # the names, types and shapes it holds
viewer[1000:1050]                            # one page of rows
viewer.plot("mu_pt")                          # the histogram of one gesture
viewer.cut = "nmuon >= 2"                     # the page and the plot both answer
viewer.cut = "cutg1"                           # so does a graphical cut's name
viewer.add_cut("tight", "nmuon >= 2")         # kept by name, for the analysis back
print(viewer.text("run:event:nJet"))          # TTree::Scan's table, the cut applied
```

The cut is the same grammar `draw` and `Filter` read, so what a session finds in
the viewer is already a line of the analysis. `viewer.serve(port)` is the whole
of it in a browser: the grid, the cut box and the plot on one page, one callback
redrawing all three.

A macro says `tree.StartViewer()` and ROOT shows its viewer window; here that
call hands back the spreadsheet above and, in a session that is not in batch,
opens the workbench window on the tree's own file - the window `xrdroot view
FILE` opens - then serves it until it is closed, or opens this window beside one
already served and returns at once. A window opens files, so a tree still being
written, or one in memory, is told in one sentence on standard error what to run
once its file is closed, and no window is opened. A batch session (`xrdroot run`,
the tutorial and suite harnesses, a test) opens nothing and says nothing.

A macro that sets ROOT's viewer up itself is answered by the same viewer.
`TTreeViewer("T")` takes the tree of that name and `TTreeViewer()` none until
`SetTreeName`; `ExpressionItem(i)` is a `TTVLVEntry` - X, Y, Z, the cut and the scan
list, then the user's own expressions (`SetNexpressions`) and the tree's leaves - and
an alias that begins with `~` may be used in the others. `ExecuteDraw` is `TTree::Draw`
of them. A `TTVSession` keeps `TTVRecord`s, each what was on the axes, the cut, the
option and the code to run, and `Show` draws one again:

```cpp
auto viewer = new TTreeViewer("T");
viewer->ExpressionItem(5)->SetExpression("sqrt(px*px+py*py)", "~pt");
viewer->ExpressionItem(0)->SetExpression("~pt*2", "~twice");
auto session = new TTVSession(viewer);
viewer->SetSession(session);
session->Show(session->AddRecord());
viewer->SaveSource("again.C");            // a macro that opens all of this again
```

Each draw is a step of the viewer's own session, so `viewer.Show()` opens the workbench
with those pictures in it. The macro `SaveSource` writes runs here and in ROOT; the one
ROOT 6.40 writes itself does not compile. What is only for ROOT's own window - the
dialogue of `EditExpression`, `ExecuteSpider`, `ProcessMessage` - is refused by name.

The viewer is also where the studies live — the four an analysis asks for by
habit, each one gesture from the grid:

```python
fit = viewer.fit("mass", "gaus", fit_range=(4.6, 5.4))     # a peak: fitted and drawn
fit.parameters, fit.errors, fit.function                   # the curve is on the histogram
print(fit.summary())                     # mean, sigma and the peak's yield, chi2/ndf

# a peak on a background, spelled the numbered way: five parameters, and seeded for you
sum_ = viewer.fit("mass", "gaus(0)+expo(3)", fit_range=(1, 12))
sum_.summary()                           # the Gaussian term's mean, sigma and yield, then p3, p4

study = viewer.sideband("mass", (4.5, 5.5), "expo")          # the side-band extraction
study.observed, study.expected, study.signal                 # seen, expected, the difference
study.sides                                                 # the background's graph, the fit attached

for name, drawn in viewer.distributions().items():           # every branch after a cut
    drawn                                                   # which one moved, one histogram each

flow = viewer.add_cut("tight", "pt > 20").cascade()          # the cut set, told as a flow
flow.total, flow.survivors, flow.fails()                     # what each cut left, and took
flow.export_c("cuts.C", "data.root", "tree")                 # a ROOT macro re-applies them all
```

The side-band fits its model to a graph of the bins outside the window — the
window's own bins are not points, so their emptiness can tell the fit nothing —
and a function fitted to binned content is calibrated in bin counts, ROOT's own
convention, so the width comes back out before the window's background is read
off its integral. `cascade()` is cumulative, as a cut flow is: each cut counts
what reached it, and `export_c()` writes plain ROOT C++ — the named cuts, a
`TTree::GetEntries` per cut in order, each one's pass and fail written to
`cutflow.root` — that real ROOT runs unchanged.

A sum of shapes is spelled the numbered way — `gaus(0)+expo(3)`, never `gaus+expo`.
ROOT gives the unnumbered sum's two terms the same `p0..p2`, so it is three
parameters and no background of its own; the numbered one is a peak plus a
background, and it is what `viewer.fit` seeds, what `summary()` reads a term off,
and what the page's model menu offers. Seeding is `initial=None`'s default for
that shape: the Gaussian starts at the highest bin of the fit range with the
width of its half-maximum crossing, and the background at its own fit to the bins
three sigma away from that peak, because a fit of five or six parameters has more
than one minimum and the flat default is not always the one holding the peak. Pass
`initial=(...)` to start where you say instead, and the recorded step keeps the
start so the exported macro fits from the same place.

### Start here: the workbench

If you have never used ROOT, start with the window rather than with a script. It is one window on
white paper, with nothing to type before the first picture and nothing that can be torn off: a
header, a Branches column, the pad with its region line and its gallery of ways of drawing, an
inspector of cuts and of the fits already made, a drawer with the ROOT macro in it, and a footer.
Everything you do is already a ROOT macro to take away.

```bash
xrdroot view                          # the window, on its welcome page
xrdroot view data.root                # the window, on the file's only tree
xrdroot view data.root --tree events  # one named tree; several files open at once
xrdroot view --session study.json     # a session saved from an earlier one, reopened
```

- **Open something.** *File → Open…* takes a `.root` file, *File → Open a URL…* takes one behind
  an XRootD door (`root://`) or a web server (`https://`), and a file dropped on the window is
  opened the same way. With nothing of your own to hand, press *Open the demo file*: it writes a
  small tree — a peak at 5 on a falling background, with `pt`, `eta` and `nj` beside it — beside
  the working directory, opens it and draws its first column. The files opened last time are links
  on the welcome page and entries under *File → Recent*.
- **Click a branch.** The Branches column lists the open files, each file's tree and the current
  tree's branches, one row each: the name, its type in small monospaced grey beneath it, and a
  sparkline of the branch's own distribution, drawn one row per turn of the event loop so that a
  tree of five hundred branches opens at once. A click fills the X well and draws it; a
  Shift-click fills the next empty well, so two clicks make a picture of one against the other and
  three make a cloud in space. A branch dragged out of the column and let go on a well fills that
  well. The filter narrows the column as it is typed, and matches a row's type as well as its
  name — `float64` is every column of doubles in every open tree.
- **A branch that holds other branches opens like a folder.** ROOT writes a split object as one
  branch per member and leaves the object itself holding nothing, so `evt` is a row with a `▸` that
  opens into its members, an object among them again, to any depth; a member that holds a number is
  drawn by a click under the name `TTree::Draw` takes for it, exactly as a top-level branch is. A
  branch that is not a column of numbers — an object the file streamed whole, a class this reader
  does not decode, a column of words — says so in a full sentence naming the branch, the class the
  file wrote it with, and what to read it with instead, rather than failing inside the expression.
- **A file's folders open.** Real analysis files keep their trees in folders — an LHCb ntuple is
  `GetIntegratedLuminosity/LumiTuple` and `Btree/DecayTree` and nothing else — so a folder is a
  row with a `▸` that a click, Right or Enter turns to `▾` and lists what the folder holds one
  indent deeper, to any depth; a second click, or Left, shuts it. What is inside behaves exactly
  as what is at the top: a tree becomes current and lists its branches under itself, a histogram
  or a graph is drawn. A file opens on its only tree wherever that sits, or on the largest of
  several with a sentence naming the others, and the folders above the tree the window is showing
  are always open so that the way to it is visible; `--tree Btree/DecayTree` and a saved session
  name a tree by that same path, and `--tree DecayTree` is enough when only one tree of the file,
  at any depth, is called that — two of one name are refused with both of their paths. Finding the
  trees reads each folder's key list and each tree's
  one record and no basket of entries, and stops after eight folders or five thousand keys,
  saying so; a folder of more than 200 keys lists the first 200 and a last row saying how many
  more there are, which the filter then finds by name, each match shown with its path.
- **The status line tells the truth.** A tree is named with its entries and the share of them the
  cuts keep; a tree with nothing to count — every branch an object or a word, so there is no column
  to fill a histogram with — is named with its entries alone, because `0 pass (0.0%)` would be a
  failure invented by the sentence rather than found in the file.
- **Say what to draw.** The Draw box in the header is `TTree::Draw`'s own argument —
  `mass`, `time:mass`, `sqrt(a*a+b²)` — completed from the tree's branches and `TMath::`, and
  Return draws it. It and the X, Y and Z wells are two views of one expression, `z:y:x`, so a
  branch in a well and a branch typed in the header are the same thing drawn twice. *Log y*,
  *Grid*, *Stats* and *Before cuts* are beside the wells; *Before cuts* draws the distribution
  before the cuts behind the one they kept, scaled to the same area, so that two shapes compare.
- **Choose a way of drawing.** The gallery under the pad offers every way the current expressions
  can be drawn — *Histogram* `HIST` and *Points* `E1` for one expression, *Heat map* `COLZ`,
  *Scatter* `SCAT`, *Boxes* `BOX`, *Contours* `CONT`, *Lego* `LEGO2`, *Surface* `SURF1` and
  *Profile* `PROF` for two, *3-D scatter* `P` and *3-D colour* `PCOL` for three — each a small
  picture of *this* data drawn that way, and the chosen one outlined in blue. A card's tooltip is
  the line of ROOT that draws it, and choosing one is a gesture like a cut: it is undone and redone
  and the macro carries it.
- **Drag across the pad to mark a region.** A drag shades a band, labels it above the frame with
  its ends and a × that removes it, and the line under the pad says what the regions hold and
  offers, once, what all of them are for: *Keep only these* · *Cut these out* · *Keep what lies
  between* (two or more) · *Fit the background in them* · *Zoom* (one) · *Clear*. Under the
  buttons stands **the cut the regions write**, in monospace and character for character the line
  a macro runs — `(5203 <= mass && mass < 5318) || (5424 <= mass && mass < 5551)` — and the count
  beside it follows the edges as they move. There is no limit and no mode: another drag marks
  another band, an edge dragged moves one, a double click on a label renames it, Backspace
  removes the chosen one and Escape removes them all. Two side bands round a peak are the
  side-band study; there is no tab for it because it is two drags and a function. Regions belong
  to their expression, so they are still there when another column has been drawn and `mass`
  comes back. On a flat picture of two expressions a dragged rectangle is the box selection, one
  cut of both conditions written out in the line as `4 <= m && m < 6.5 && 20 <= pt && pt < 80`.
- **Look at the fits instead of choosing one.** Under the cut cards is the function explorer: every
  function of ROOT's Fit panel — Gaussian `gaus`, Landau `landau`, Crystal Ball `crystalball`,
  Breit-Wigner `breitwigner`, Exponential `expo`, Constant `pol0`, Line `pol1`, Parabola `pol2`,
  Cubic `pol3` — is **already fitted** to the bins inside the regions (or to what is shown), and
  each is a tile: a 96×44 picture of this data with that fit over it, its plain name and its
  `χ²/ndf`, with the best of them starred. *A peak stands on* chooses the background beneath a
  peak — nothing, a line, an exponential, a parabola. Hovering a tile lays its curve dashed over
  the pad; clicking keeps it, which draws the curve solid, the pulls underneath and a card under
  the tiles with every number the fit found and the error on it. A function that cannot be
  trusted is greyed with *does not fit* and its one plain reason as the tooltip, and shows no
  numbers at all when it is kept — a fit made over two side bands adds the sentence the study is
  for: `Between 5318 and 5424: observed 36,246 · background 7,986 ± 59 · signal 28,340 ± 200`.
  The card's *Remove* takes the kept fit off the pad and out of the macro. On a flat picture of two
  expressions the same panel holds ROOT's `TF2` functions instead — `xygaus`, `bigaus` (a tilted
  Gaussian, which has a correlation), `xylandau`, a plane, a paraboloid, a 2-D exponential and each
  peak standing on a plane — plus any formula of `TF2`'s typed into the box, each fitted to every
  cell shown (to the cells inside the marked shapes when there are shapes) from the workbench's own
  seed and with ROOT's `B`, and each with its `χ²/ndf`. A kept one draws its contours on the pad at
  the heights that hold one, two and three sigma of a Gaussian, or at five even heights for a
  function that is not a peak; its pulls are a second small heat map of (data − fit)/error under the
  picture, its figures join the statistics box, and its card lists every parameter with its error
  under ROOT's own name — `Constant`, `Mean x`, `Sigma x`, `Mean y`, `Sigma y`, and `Rho` for a
  tilted Gaussian — beside the entries under the peak with the error the covariance puts on them. What
  the picture's margins project is drawn with the fit's own projection over it in red, which is where
  a two-variable fit that is wrong in shape shows first.
- **Click the data.** A click on a bar — not a drag — opens a short menu at the pointer: *A Gaussian
  peak here*, *A Landau peak here*, *A Crystal Ball peak here*, *A Breit-Wigner peak here*, each
  fitted in a window found from the click (the tallest bin near it, its full width at half
  maximum, and 2.6 of those either side); the whole-distribution shapes; and *Mark this peak as a
  region*, which marks the same window so that the peak can be studied as a region. On a flat
  picture the same click offers *A 2-D Gaussian peak here* and *A tilted one here*: the window is
  read from the cells about the click — climbed to the cell the peak's top is in, then its full
  width at half maximum on each axis and 2.6 of those either side — and the fit inside it is the
  peak on a plane, so the window's own background is described rather than the peak's flanks.
- **Type a cut.** The inspector's *Try a cut* box is counted as you type — `passes 3,632 of
  20,000 (18.2%) · Return keeps it`, or the formula's own refusal in red — and *Keep* adds it under
  a name as a card: its switch, its expression, a bar of what it keeps of what reaches it, and the
  count in words. Untick the switch and the pad and every card below it redraw; drag a card to
  reorder the flow; a right click edits, renames, removes, and shows the plot with all the *other*
  cuts kept.
- **Study it from the menu, when the pad is not enough.** *Study → Fit* keeps the best of the
  tiles, *Side band* reads the background off the bins outside the window the regions hold,
  *Subtract* takes another branch's side bands off this one's window, and *Compare* draws every
  numeric branch before and after the selection, most sculpted first, as a grid of small pictures
  that takes the drawer's place — each one click from being the pad. All four report where a
  fit's numbers are reported: in the card under the tiles.
- **Watch the macro write itself.** The drawer under the pad has four tabs: *ROOT macro* first and
  shown by default, the session as a `.C` file rewritten after every recorded gesture; *Entries*,
  the entries that pass, a page at a time; *Steps*, what has been recorded and can be removed; and
  *Messages*, every refusal and every file written, with a count while any is unseen. Only
  gestures record — a Draw, a cut, a fit, a way of drawing, a save. What is only looked at records
  nothing.
- **Take it away.** *File → Export macro…* writes that text, and real ROOT runs it unchanged:

```bash
root -l -b -q analysis.C                            # the session's own file and tree
root -l -b -q 'analysis.C("next.root", "events")'  # the same selection on the next sample
```

*File → Save pass…* writes the entries the cuts keep as a tree of their own, and *File → Save
session…* writes the JSON that `xrdroot view --session` reopens. *Edit → Undo* (Ctrl+Z) walks back
over every gesture — a marked region, a moved edge, a removed one and a kept fit are gestures like
a cut — and the window is remembered where you left it, with the files you had open and how wide
you dragged the two side columns (250 and 372 to begin with, and never narrower than 180 and 300).
A column is hidden from the *View* menu and never closed, so nothing in this window can be lost.

The keys: Ctrl+O opens a file, Ctrl+E exports the macro, Ctrl+S saves the session, Ctrl+Z and
Ctrl+Shift+Z undo and redo, Ctrl+L puts the keyboard in the Draw box, Ctrl+F in the branch filter,
1 to 4 bring the drawer's four tabs to the front, and Escape removes every region marked on the
plot. Every control has a tooltip that says what it does, and ROOT's own line for it where there
is one.

The window has one theme, drawn by Qt's Fusion style over the note's table of colours, so it is
the same on every system and a dark desktop theme does not leak into it: white paper for the pad,
one blue for the chosen thing, and ROOT's own kBird for anything coloured by a value.

On a machine with no display the window cannot open, and the command says so and points at
`--web`, which serves the same workbench as a page in a browser instead:

```bash
xrdroot view --web data.root --port 8060   # the page, at http://127.0.0.1:8060/
```

### The workbench in a browser

`xrdroot view data.root events` serves the same viewer as a page — the plot, the cut list
with its flow, the studies, the comparison, the grid and an export bar — and prints the URL
it is on (`--port` moves it, `--session` reopens a session saved from it). With no tree
named the file's only tree is taken, and a file holding several is refused naming them.
Dash is the one thing the page needs and it is optional: `pip install xrdroot[gui]`.
Without it the viewer still answers in Python, and the page's refusals are shown in its
status lines rather than raised.

- **plot.** Type an expression, and its bins and range if you want them, and the picture
follows; `plot` records the gesture, so the exported macro replays that histogram too.
- **cut.** Type an expression in the cut box and add it under a name; the checkbox beside
the list switches a cut on and off while the cut-flow bars redraw — the tree's total, then
what each cut leaves, cumulatively. `remove`, `up` and `down` edit the list and its order.
Typing a cut or switching a kept one on or off redraws the plot and the grid's count at
once: nothing has to be pressed for the page to answer the selection it is showing.
- **drag a region.** Box-select across the plot and the region is kept under it: it is the
fit range of the next peak, and the window of the next side band.
- **fit a peak.** Choose the model — `gaus`, `gaus(0)+pol1(3)`, `gaus(0)+pol2(3)`,
`gaus(0)+expo(3)`, `crystalball`, `landau` — and press `fit peak`: the curve is drawn over
the histogram, the range it looked at shaded, and mean, sigma, yield and chi2/ndf are the
table beside it. A numbered sum is fitted from the seed the histogram gives it, and the fit
is quiet, so Minuit's banner does not land on the server's console for every press.
- **side band.** Press `side band` for the background fitted to the bins outside the region —
or to the one band the two side-band boxes name — drawn over the distribution, with observed,
expected and signal in the table.
- **subtract.** Choose another branch and press `subtract`: its distribution in the window
less the background's own share of it, and the scale that was taken off it.
- **compare.** Press `compare` for every numeric branch before and after the selection, as
normalised small multiples, the most sculpted first — and N-1 for the cut chosen beside it,
which is the plot that says where that cut belongs.
- **export.** `download the macro` sends `cuts.C`, `save pass` writes the entries the
selection keeps, and `save session` writes the JSON a later `xrdroot view --session` reopens.

The macro is plain C++ that replays the session — the cut flow, the pass, and every plot,
fit, side band and subtraction under the selection and the binning each was made with — so
the numbers keep coming back without the page:

```bash
root -l -b -q cuts.C                            # the defaults are the session's file and tree
root -l -b -q 'cuts.C("next.root", "events")'  # the same selection on the next sample
```

What is pressed on purpose — Plot, Fit peak, Side band, Subtract, Save pass — records a
step and replays; what is only looked at records nothing.

The tree is read a batch at a time — `step` entries, a hundred thousand
unless told — so memory is one batch and never the tree. Every axis, the
selection and the weight are evaluated together in one loop, as ROOT's
`TTreeFormulaManager` runs them: their collections are paired element by
element up to the shortest, a number per entry goes with every element, and
`met` drawn with a cut on the jets is filled once for every jet that passes.
The selection's value *multiplies* the weight — a cut gives 0 or 1, a number
is a weight — and a fill of weight zero is not made. What is filled is
filled through `Histogram.fill`, in the order ROOT would meet it, so the
bins, the entries and the moments are ROOT's.

Given no binning, a draw books what ROOT books: a `TH1F` of 100 bins, a
`TH2F` of 40 a side, a `TH3F` of 20, a `TProfile` of 100 or a `TProfile2D`
of 100 by 100, named `htemp`, titled with the expression and `{selection}`,
its axes titled with their expressions. The first `estimate` fills — ROOT's
`TTree::GetEstimate()`, a million — are held back to find the axes with
`THLimitsFinder`, ported statement by statement: the range widened by a
tenth, a bin width rounded to 1, 2 or 5 times a power of ten, and bins a
whole number wide when the expression is a lone integer branch, `Entry$`,
`Length$` or `Iteration$`. After those, a value off an end doubles the axis
until it is on it, as `TH1::ExtendAxis` does for ROOT's own `htemp`, and a
NaN stops a histogram extending at all. ROOT's histograms buffer their first
thousand fills (`TH1::SetDefaultBufferSize`), so a draw of no more than that
moves no axis, and what is off its ends is in the flow bins; nor does an axis
move once its draw is over, whatever `>>+h` adds. So a draw of a billion
entries ends up with the axes ROOT would give it too.

| ROOT | xrdroot |
| --- | --- |
| `t->Draw("x")` | `t.draw("x")` — a `TH1F` named `htemp` |
| `t->Draw("x", "y > 2")`, `t->Draw("x", "w")` | `t.draw("x", "y > 2")`, `t.draw("x", "w")` — the selection is a weight |
| `t->SetWeight(2); t->Draw("x")` | `t.draw("x", weight=2)`, or `weight="w_expr"` |
| `t->Draw("y:x")`, `t->Draw("z:y:x")` | `t.draw("y:x")`, `t.draw("z:y:x")` — the vertical axis first |
| `t->Draw("x>>h(100, 0, 10)")` | the same, or `t.draw("x", bins=(100, 0, 10), name="h")` |
| `t->Draw("y:x>>h(10, 0, 1, 20, -1, 1)")` | the same, or `bins=[(10, 0, 1), (20, -1, 1)]` |
| `t->Draw("x>>h(50)")` | the same, or `bins=50`: 50 bins, the ends found |
| variable bins, `TH1D h(..., n, edges); t->Draw("x>>h")` | `bins=[0, 1, 5, 10]` |
| `t->Draw("x>>+h")` | `t.draw("x>>+h", histograms=d)` — `d` stands for `gDirectory` |
| `t->Draw("y:x", "", "prof")`, `"profs"`, `"profi"`, `"profg"` | the same — a `TProfile`, with its error option |
| `t->Draw("z:y:x", "", "prof")` | the same — a `TProfile2D` |
| `t->Draw("y:x", "", "p")`, `"l"`, `"*"` | the same — the scatter of points, as a `Graph` named `Graph` |
| `t->Draw("x", "", "e")`, `"norm"` | the same: squares of weights kept, and scaled to a sum of one |
| `t->Draw("x", "", "goff")` | every draw; draw onto matplotlib with `ax=` |
| `t->Draw("x", "", "", n, first)` | `t.draw("x", entries=n, first_entry=first)` |
| `t->SetEstimate(n)` | `t.draw(..., estimate=n)` |
| `t->GetSelectedRows()`, `Draw`'s return value | `h.selected` |
| `t->Scan("a:b", "c > 0")` | `print(t.scan("a:b", "c > 0"))` |
| `t->Scan()`, `t->Scan("*")` | `t.scan("")` — the first eight columns — and `t.scan()` — all |
| `t->Scan("a", "", "colsize=12 precision=4")` | `t.scan("a", width=12, precision=4)` |
| `SetScanRedirect`, `SetScanFileName` | `t.scan(..., file=handle)`; the text also comes back |
| `TChain::Draw`, a friend's `t->Draw("f.x")` | `chain.draw(...)`, `t.draw("f.x")` |

The result is a `Histogram`, `Profile` or `Graph` like any other — to fill
more, compute with, plot, or write to a file — carrying `selected`, the
number of fills made. `>>name` names what
is filled; with `histograms=` — a dict standing for `gDirectory` — the result
is put in it under its name, `>>name` refills a histogram already there
from nothing, as ROOT resets it, and `>>+name` adds to it: to a histogram of
your own too, whose entries then grow by what was selected. Brackets after a
name that is there make a new one, as ROOT deletes the old. A histogram of
the wrong shape for the expression is refused where ROOT would warn and
replace it.

A `y:x` draw with no option fills a `TH2F`: this is ROOT's `goff`, since
nothing is drawn unless `ax=` is given, and with `goff` ROOT fills the
`htemp` it otherwise leaves empty behind a scatter plot. Options asking for
points or lines — `p`, `l`, `*`, unless `col`, `box` or another binned style
is there too — give the scatter itself, as a `Graph` of every fill in order,
which does hold all of them. `same` does nothing. `para`, `candle`, `gl5d`
and filling an entry list with `>>list` are refused by name, and so is an
expression of strings, which ROOT bins by label.

`scan` prints ROOT's table to the character: the eleven-star corner, the
`*    Row   *` and `* Instance *` columns, each number through `%9.9g`
trimmed before its exponent when too wide, a column as wide as its name from
nine to twenty characters, names too long cut to `...`, and
`==> 3 selected entries` under a selection. An expression over a collection
prints a row per element; the columns go down together only when the
selection loops too, as ROOT synchronises them, and otherwise each runs to
its own length with the ones that run out left blank. It returns the text and
writes it to `file` as it goes; ROOT's pause every fifty rows is not made,
and `"*"` means the columns this reads, under their names here — ROOT spells
a plain leaf `x.x`.

## Chains

A dataset is rarely one file. `xrdroot.chain` reads the tree of one name in
each of many as one tree, entries end to end — which is ROOT's `TChain`:

```python
events = xrdroot.chain("Events", ["run1/*.root", "root://host//store/extra.root"])
len(events)  # the entries of every file together
events["Muon_pt"].array(95_000, 105_000)  # across the boundary of two files
for batch in events.iterate(["Muon_pt", "Muon_eta"], step=100_000):
    ...
events.arrays(["nMuon"], library="pd")
events.close()  # or use it in a with block
```

A source is a path, a URL, or a file already open; a local path with `*`, `?`
or `[` in it is a glob, standing for every file it matches in sorted order. A
chain reads with everything a tree reads with — `keys`, `typenames`, `show`,
`arrays`, `iterate` — and the columns are joined across files as one read
would give them: arrays end to end, `Jagged` rows with each file's offsets
carried on, lists as one list. A batch of `iterate` runs off the end of one
file and into the next, so every batch but the last is `step` long.

Files are opened when first needed and once each. The number of entries needs
every file — `len`, a range counted from the end, or an entry in the tenth file
all need to know how long the nine before it are — and that costs a small read
of each file's header, key list and tree record, no baskets. A column whose
type differs from one file to another is refused by name, and so is one that a
later file does not have. A chain pickles as where its files are, so it can go
to a worker process, which opens them again there.

## Friends

A friend is another tree of the same entries, read beside a tree as though it
were part of it — weights computed afterwards, say, written to a file of their
own:

```python
events = f["Events"]
events.add_friend(g["Weights"], "w")
events["w.nominal"].array(0, 10)  # the friend's column, entry for entry
events["nominal"].array(0, 10)  # the same, when no other tree has the name
events.arrays(["Muon_pt", "w.nominal"])
```

A friend has to have exactly as many entries, since entry `i` of it is read as
entry `i` of the tree. Its columns are there by `alias.branch` — the alias is
the friend's own name unless given — and by their bare names too, when neither
the tree nor another friend has one of the same name; a name two friends share
has to be asked for by alias, except of a tree read through `xrdroot.pyroot`,
where it is the first such friend's, as it is in ROOT. A `Chain` can be a friend as well as a tree.

ROOT records the friends a tree was given when it was written, and those are
read back: `tree.friends` finds them the first time it is asked for. A friend
in another file is looked for where ROOT wrote down it was, then beside this
file under the same name, then beside it by the file's last part — usually the
right one, since the friend was shipped with the tree — and a remote file's
friend is looked for beside it on the same server. The files opened for them
close when the tree's file does.

## Entry lists

A selection run over a big tree can be kept as a `TEntryList` — just the
numbers of the entries that passed — or the older `TEventList`. Either comes
back as an `EntryList`, and every read takes one:

```python
kept = f["passed_cuts"]
kept.entries  # array([ 3,  4, 17, ...]): the entry numbers, int64
tree.arrays(["Muon_pt"], entries=kept)  # just those entries
tree["Muon_pt"].array(entries=[7, 2, 90])  # or any entry numbers, in that order
tree["Muon_pt"].array(entries=mask)  # or a mask of one bool per entry
for batch in tree.iterate(step=1000, entries=kept):
    ...
```

Only the baskets holding an entry that was asked for are read. A list made
over a chain keeps one list per tree, in `kept.lists`, each naming its tree
and file; `tree.arrays(entries=kept)` takes the one for the tree it is
reading, a `Chain` takes each file's from it, and `kept.for_tree(name, file)`
finds one by hand. `kept.entries` on such a list refuses, since its numbers
count from the start of each tree rather than from one place.

## Into pandas, Awkward, Arrow and Polars

`arrays` and `iterate` take a `library`, which says what to hand the columns
back as:

```python
tree.arrays(["pt", "eta", "jet_pt"], library="pd")  # a pandas DataFrame
tree.arrays(library="ak")  # an Awkward record array
tree.arrays(library="pa")  # a pyarrow Table, jagged columns as large_list
tree.arrays(library="pl")  # a Polars DataFrame
for frame in tree.iterate(step=100_000, library="pd"):
    ...
```

`np`, the default, is a dict of what the branches gave. A jagged column is a
real list type in Awkward, Arrow and Polars, and a column of arrays — one per
row — in pandas; a fixed-size array column is Arrow's `fixed_size_list`. None
of these libraries is a dependency: each is imported when it is asked for, and
one that is not installed is refused with the `pip install` that fixes it.

## C++ classes and containers

A file written by a physics framework is usually a C++ class per entry, split
by ROOT into one branch per member. Those branches are columns here like any
other, under the names ROOT gave them:

```python
tree.keys()  # ['Muon.pt', 'Muon.eta', 'evt.N', 'evt.StlVecF64', ...]
tree["evt.StlVecF64"].array(0, 100)  # <Jagged 100 rows of ...>
```

The object itself is a branch too, holding nothing at all — every byte of it
is in the members — so asking for it gives back one dictionary per entry, and
an object nested inside it is a dictionary inside that:

```python
tree.groups()  # ['evt', 'P3'] - the objects that were split
tree["evt"].array(1, 2)
# [{'I32': 1, 'Str': 'evt-001', 'P3': {'Px': 0, 'Py': 1.0, 'Pz': 0}, ...}]
```

This reads exactly the same baskets as asking for the members, and costs the
same; it is a shape, not a shortcut. `tree.arrays()` and `tree.iterate()`
leave the split objects out, because their members are already there under
their own names and taking both would read every basket twice. A member this
reader will not decode is absent from the dictionary and named in
`tree["evt"].unreadable`, with the same sentence `tree.unreadable` gives it.

A file written with splitting turned off puts the whole object in one branch,
with nothing under it. That reads as the same dictionary per entry, walked
member by member in the order the class declares them, using the layout the
file's own streamer information gives:

```python
tree.keys()  # ['evt'] - the object, and nothing under it
tree["evt"].array(1, 2)
# [{'Beg': 'beg-001', 'I32': 1, 'P3': {'Px': 0, 'Py': 1.0, 'Pz': 0}, ...}]
```

A class that inherits keeps each base under the base's own name, because a
derived class is allowed to declare a member its base already declared and
flattening the two together would quietly drop one of them. `TObject`, which
nearly every ROOT class inherits, comes back as the identifier and bits it
really is:

```python
tree["p4"].array(0, 1)
# [{'TObject': {'fUniqueID': 0, 'fBits': 50331648},
#   'fP': {'TObject': {...}, 'fX': 0.0, 'fY': 1.0, 'fZ': 2.0}, 'fE': 3.0}]
```

Some classes stream themselves rather than being written out by the file's
streamer information - `TLorentzVector` is one - and then the entry is the
class's own record with a version in front of the members. Both are read, and
so is the older `TBranchObject`, which writes the name of the class in front
of every entry; a branch of that kind holding more than one class stops with a
message naming both rather than reading the one as the other.

The same events written the two ways read back the same values, member for
member. Splitting is still the cheaper way to have written them - a split file
lets you read one member without touching the rest, and an unsplit one cannot -
but neither is a file this reader has to refuse. A class the file's streamer
information does not describe is refused, because its layout is then not
knowable, and so is a member of a kind this reader has no reader for: an
unsplit object is read from first byte to last, so one member it cannot walk
past is the whole entry.

A member that is an STL container comes back as the Python thing it most
nearly is, one per entry:

| In the file | In Python |
| --- | --- |
| `std::vector<double>`, `list`, `deque`, `set` of numbers | a `Jagged` — rows of NumPy arrays |
| a container of strings | a `list[list[str]]` |
| `vector<vector<T>>` | a `list` of `list`s of NumPy arrays |
| `std::map<K, V>`, `unordered_map` | a `list[dict]`, one dict per entry |
| `std::string`, `TString` | a `list[str]` |
| `std::vector<bool>` | rows of 0 and 1, a byte an element, which is how ROOT wrote it |
| `ROOT::VecOps::RVec<T>` | whatever the same `std::vector<T>` gives, which is what it is written as |
| `std::bitset<N>` | rows of 0 and 1, `bs[0]` first, a byte a bit as ROOT wrote it |
| `TDatime` | a `datetime.datetime`, out of the one word it packs itself into |

`Double32_t` and `Float16_t` are floats squeezed into three or four bytes by a
recipe written as `[xmin,xmax,nbits]`, where the ends may be given in units of
`pi`. A branch of its own keeps the recipe in the leaf title; a member of a
split class keeps it in the trailing comment on the declaration, which is in
the file's streamer information — either way it is unpacked back to `float64`,
so `typenames()` says `float64` and nothing about the packing reaches you. A
packed member of a class the file does not describe is refused rather than
read at the default, because the wrong recipe gives plausible wrong numbers.

A `TVector3` tree branch preserves its three coordinates. Formulas can use
`pos.X()`, `pos.Y()` and `pos.Z()` as well as the stored member names.

## Into PyTorch and TensorFlow

Turning what comes out of a tree into tensors is [`xrdml`](https://github.com/rob-c/xrdml),
a package of its own on top of this one: `xrdml.tensors` batches a tree into
PyTorch or TensorFlow a basket at a time, and `xrdml.load` takes a URL
straight to a training loop.

## RDataFrame

`frame.Hist["double"]([axis], ["x"])` books a ROOT 7 histogram. For a
weighted booking with no explicit bin type, the result stores the sum of
weights and the sum of squared weights in each bin. `GetSharedPtr()`
returns the filled histogram. `RDF.RunGraphs` fills a shared histogram
from all its booked frames before returning.

When PyROOT reads a frame from a tree, it registers the file's streamer
layouts for reflection. A frame can therefore reopen a snapshot of an
interpreted class in a new session. If there is no dictionary, `TClass`
uses the stored layout and reports the missing dictionary.
`GetColumnType` can also recover split class and base names from the
branches. For scalar tree branches, a typed `Histo1D` checks the requested
type when the result is first accessed. A mismatch raises `RuntimeError` and
reports the branch and both types.

`xrdroot.RDataFrame` is ROOT's declarative analysis: describe what to select,
compute and fill, and one event loop does all of it, reading each column once.
The interface is ROOT's, method for method, and the expressions are ROOT's
too — C++, with `ROOT::VecOps` in scope. What is different is what runs.
ROOT calls the code of a `Define` or `Filter` once per entry; here an
expression, or a Python callable, is evaluated over a whole batch of entries
at once, as NumPy arrays and `Jagged` collections, so nothing loops over
entries in Python.

ROOT's `df102_NanoAODDimuonAnalysis`, line for line:

```python
from xrdroot import RDataFrame

df = RDataFrame("Events", "root://eospublic.cern.ch//eos/opendata/cms/Run2012BC_DoubleMuParked_Muons.root")
two = df.Filter("nMuon == 2", "Events with exactly two muons")
pair = two.Filter("Muon_charge[0] != Muon_charge[1]", "Muons with opposite charge")
mass = pair.Define("Dimuon_mass", "InvariantMass(Muon_pt, Muon_eta, Muon_phi, Muon_mass)")
h = mass.Histo1D(("Dimuon_mass", "Dimuon mass;m_{#mu#mu} (GeV);N_{Events}", 30000, 0.25, 300), "Dimuon_mass")
report = df.Report()

h.GetValue().plot()        # the loop runs here, once, for both results
print(report.GetValue())
# Events with exactly two muons: pass=... all=...   -- eff=... % cumulative eff=... %
```

Nothing is read until a result is asked for. `Define`, `Filter`, `Alias` and
`Range` each give a new frame over the same graph, and leave the one they were
called on as it was, so one source feeds several branches of an analysis;
`Count`, `Sum`, `Histo1D` and the other actions book a result and give a
`Result` — ROOT's `RResultPtr` — whose `GetValue()` (or `.value`, `float()`,
iteration, indexing, or any attribute of the value itself) runs the loop for
every result booked so far. A column is computed only for the entries that
reach the node it was defined at, so a `Define` after a `Filter` never sees an
entry the filter rejected.

```python
RDataFrame(tree)                                  # a TTree, a Chain or an RNTuple
RDataFrame("Events", "events.root")               # a tree or RNTuple, by name
RDataFrame("Events", ["a.root", "run2/*.root"])   # several files, globs too
RDataFrame(1_000_000).Define("x", "rdfentry_ * 2.")   # empty entries to define columns on
RDataFrame(tree, workers=4, step=200_000)         # four processes, batches of 200 000
```

A frame made from a name opens its files and closes them with `close()` or a
`with` block; one handed a tree leaves it open. The first tree file stays open
after discovery so reading its columns reuses that connection. If construction
fails, the frame closes the files it opened.

`df.Cache(["x", "weight"])` books a lazy in-memory copy. The first action
on the cache runs the source once, and subsequent actions reuse its values.
To keep original entry numbers across a filter, alias `rdfentry_` before
filtering and include that alias in the cache. The cache’s own `rdfentry_`
counts from zero.

### Expressions

A string is a C++ expression over the frame's columns, evaluated as C++
would: integers stay integers and divide as C divides them (`7 / 2` is `3`),
`float` stays `float`, `bool` and the small integers are promoted to `int`,
and `^` is exclusive or. A collection is an `RVec`: arithmetic pairs its
elements with another's one for one, a number per entry goes with each of its
entry's elements, comparing gives an `RVec<int>`, and a mask indexes one:

```python
df.Define("good_pt", "Muon_pt[Muon_pt > 30 && abs(Muon_eta) < 2.4]")   # a collection per entry
df.Define("n_good", "good_pt.size()")
df.Define("lead", "n_good > 0 ? good_pt[0] : -1.f")
df.Filter("Sum(Jet_pt > 30) >= 2", "two jets")
df.Define("dr", "DeltaR(Muon_eta[0], Muon_eta[1], Muon_phi[0], Muon_phi[1])")
df.Define("pairs", "Combinations(Muon_pt, 2)")       # Take(Muon_pt, pairs[0]) and pairs[1]
```

An `RVec` condition vector must have the same length as the values it
selects. Every nonzero condition keeps its corresponding value, including
integer and floating-point conditions. Python lists and NumPy index arrays
keep their positional indexing.

What C++ evaluates conditionally is evaluated conditionally: the right side of
`&&` and `||`, and each branch of `? :`, is evaluated only for the entries that
reach it, so `nMuon > 0 && Muon_pt[0] > 30` never looks at the first muon of an
entry with none. Where C++ is undefined — an index past the end, the `Max` of
an empty collection, an integer divided by zero — the expression is refused,
naming the entry, rather than given a made-up value. A name no column has is
refused when `Define` or `Filter` is called, with the nearest names that are
columns.

`ROOT::VecOps` is there by its bare names and with `VecOps::` or
`ROOT::VecOps::` in front: `Sum`, `Product`, `Mean`, `Var`, `StdDev`, `Max`,
`Min`, `ArgMax`, `ArgMin`, `Any`, `All`, `Dot`, `Take` (of positions, of the
first or last `n`, padded with a default), `Nonzero`, `Where`, `Argsort`,
`StableArgsort`, `Sort`, `Reverse`, `Concatenate`, `Drop`, `Enumerate`,
`Range`, `Combinations`, `DeltaPhi`, `DeltaR2`, `DeltaR`, `InvariantMass` and
`InvariantMasses`; so are `<cmath>` and `TMath`, element by element over
collections, casts in all three spellings, and an `RVec`'s `size()`,
`empty()`, `front()`, `back()` and `at(i)`. `ROOT.VecOps.swap(a, b)` exchanges two
`RVec`s, `ROOT.Internal.VecOps.RVecInlineStorageSize.value["int"]` is ROOT's inline
capacity for a type, and `ROOT.vdt.fast_exp` and its siblings are the VDT fast maths
functions. `rdfentry_` and `rdfslot_` are
columns of every frame, and so, as in ROOT, are the names they had when its
frame was `TDataFrame` - `tdfentry_` and `tdfslot_`, aliases that no list of
columns shows. A C++ lambda is refused, naming a Python callable —
which does the same job — as the alternative.

### Python callables

A callable is given its columns a batch at a time — NumPy arrays, `Jagged`
collections, lists of strings — named by `columns`, or by its own parameters
when that is not given, and gives back one value per entry of the batch:

```python
import numpy as np
from xrdroot.rdf import vecops

df.Define("pt2", lambda Muon_pt: vecops.Map(np.square, Muon_pt))
df.Define("r", np.hypot, ["x", "y"])
df.Filter(lambda nMuon: nMuon >= 2, name="two or more")
df.Define("mass", vecops.InvariantMass, ["Muon_pt", "Muon_eta", "Muon_phi", "Muon_mass"])
```

`xrdroot.rdf.vecops` is `ROOT::VecOps` for callables: the same functions by
the same names, on a `Jagged` of every entry's collection at once, giving an
array of one value per entry or another `Jagged`. They are the kernels the
string expressions use, so the numbers are the same either way. Where C++
would be undefined these do not make something up either: `Max` and `Min` put
`default` (NaN unless told) in an empty entry, and `Take` past the end is
refused unless given a default to pad with.

Through `xrdroot.pyroot` - `ROOT` in a script `xrdroot run` runs - a plain
Python function is called once per entry instead, as ROOT calls the function
numba compiled for it, a collection given as a NumPy array; `extra_args`
gives it values of its own by name:

```python
df.Define("s", lambda v: v.sum(), ["v"])
df.Define("xy", lambda x, y: x * y, extra_args={"y": 0.5})
```

### Results

| Action | Gives |
| --- | --- |
| `Count()` | the number of entries reaching the node |
| `Sum(c)`, `Mean(c)`, `Min(c)`, `Max(c)`, `StdDev(c)` | over every value — every element, of a collection |
| `Stats(c, w)` | a `TStatistic`: `GetN`, `GetMean`, `GetRMS`, `GetMin`, `GetMax`, ... |
| `Histo1D(model, x, w)`, `Histo1D(x)` | a `Histogram`, filled with ROOT's bookkeeping |
| `Histo2D(model, x, y, w)`, `Histo3D(model, x, y, z, w)` | the same, of more axes |
| `Profile1D(model, x, y, w)`, `Profile2D(model, x, y, z, w)` | a `Profile` |
| `HistoND(model, columns, w)`, `HistoNSparseD(model, columns, w)` | a histogram of many axes, a column an axis: dense, or keeping only the bins filled |
| `Graph(x, y)` | a `Graph` of a point per entry, in entry order |
| `GraphAsymmErrors(x, y, exl, exh, eyl, eyh)` | the same with a bar of its own each side of a point along each axis: ROOT's `TGraphAsymmErrors` |
| `Take(c)`, `AsNumpy(columns, exclude)` | the values: an array, a `Jagged`, a list; a dict of them |
| `Reduce(f, c, init)` | the values folded by `f` — a NumPy ufunc reduces a batch in C |
| `Aggregate(aggregator, merger, c, init)` | `aggregator(acc, batch_values)` per batch, `merger(a, b)` across |
| `Foreach(f, columns)`, `ForeachSlot` | `f` called on every batch, now |
| `Display(columns, rows, elements)` | ROOT's box of the first entries |
| `Report()` | the cut flow of the named filters, printed as ROOT 6.40 prints it: each name in twenty columns |
| `Snapshot(tree, file, columns)` | the entries and columns written to a file, and a frame over it |
| `Book(helper, columns)` | the RooFit data object a helper filled, once the loop is done |

A histogram's model is ROOT's `TH1DModel` as a tuple — `("name", "title",
nbins, low, high)`, or a number of bins and a list of edges per axis, a
profile's followed by the range of values it averages and its error option —
or a `Histogram` or `Profile` already booked, whose binning and kind are used.
In `xrdroot.pyroot` a histogram given as the model is ROOT's `TH1DModel` of
it - its name, its title and its bins, a profile's range and error option
with them - so that, as in ROOT, the titles of its axes, a range set on one,
its squared weights and its line's colour are none of them the result's.
Without one, `Histo1D` books 128 bins spanning every value it is filled with.
`HistoND`'s model is a histogram of many axes already booked - a
`DenseHistogram`, or the `SparseHistogram` of `HistoNSparseD` - whose bins and
titles are used; in `xrdroot.pyroot` it is ROOT's `THnDModel`, the arguments
of `THnD`'s constructor or a `THnD`, of which ROOT keeps the name, the title
and the bins. A weight is a column named apart; one more column in the list
than there are axes is still taken for it, with ROOT's warning, which - as in
ROOT - only an error handler put in the default one's place is given.
Any column an action names may be an expression instead, as ROOT's actions do
not allow: `df.Sum("x * 2")`.

`Snapshot` writes as ROOT's does — immediately, with every other result booked
— through `xrdroot.create`, a `TTree` or, with `rntuple=True`, an RNTuple:
numbers, collections and strings; columns as a list or a regular expression,
every one by default; `mode="UPDATE"` to add to a file already there;
`lazy=True` for a `Result` rather than the frame over the file written. A
loop that fails abandons the file rather than leaving half of one.

`Book` is ROOT's bridge to RooFit: a `RooDataSetHelper` or a
`RooDataHistHelper`, given the RooFit variables and the frame's columns, is
filled by the loop and gives back the dataset or the histogram it filled.
ROOT matches the columns to the variables by position, and so does this, and
every `Book` of one frame costs one event loop between them:

```python
x = ROOT.RooRealVar("x", "x", -5.0, 5.0)
y = ROOT.RooRealVar("y", "y", -50.0, 50.0)
x.setBins(10)
y.setBins(20)
booked = df.Book(ROOT.std.move(ROOT.RooDataSetHelper("data", "a dataset", ROOT.RooArgSet(x, y))),
                 ("x", "y"))
data = booked.GetValue()          # a RooDataSet, filled at GetValue, not before
```

`Vary` gives a column other values, one for each tag of a systematic
variation, and `variations_for` - ROOT's `RDF::Experimental::VariationsFor` -
books a result again for each of them. Nothing changes until it is asked for:
the column keeps its nominal values, and the one loop that fills the result
fills its variations too.

```python
from xrdroot.rdf import variations_for

varied = df.Vary("pt", "ROOT::RVecD{pt * 0.9, pt * 1.1}", ["down", "up"])   # xrdroot.pyroot
histos = variations_for(varied.Filter("pt > 30").Histo1D(model, "pt"))
histos.keys()                     # ['nominal', 'pt:down', 'pt:up']
histos["pt:up"]                   # the histogram of pt * 1.1 where that passes 30
```

The expression makes a collection per entry with a value for each tag - of
several columns varied together (`Vary(["pt", "eta"], ..., "scale")`, which
then needs the variation's name) a collection for each column of them, ROOT's
`RVec<RVec<T>>`. As in ROOT, only what is defined or filtered *after* the
`Vary` follows it, a varied column is not redefined and an alias is not
varied, and an entry given another number of values than there are tags stops
the loop with ROOT's error. The keys are `nominal` and `<name>:<tag>`, named
by the column when the variation has no name of its own and by `0`, `1`, ...
when only `nVariations` is given, in ROOT's order: the variations of the
filters, the nearest first, then those of the columns, each lot sorted. Every
action but `Display`, `Snapshot` and a `Book` or `Fill` of an object that
cannot be made again (ROOT's `MakeNew`, an object's `Reset`) can be varied. In
`xrdroot.pyroot` the call takes ROOT's overloads - a C++ function with the
columns it reads, or a string, which may be only the braces of its values
(`"{pt * 0.9, pt * 1.1}"`) - `VariationsFor` gives ROOT's `RResultMap`
(`GetKeys()`, `map["pt:up"]`, pairs of `first` and `second` when iterated), a
varied histogram or graph is named `NAME_pt_up` after the nominal one, and
`GetVariations()` describes a frame's variations as ROOT does. Its refusals
are ROOT's, word for word. A variation of a column a C++ lambda defines needs
the column's type, which is known only where the lambda's own return type is.

Results of two frames are added up by hand as ROOT's distributed frames add
their tasks': `ROOT.Detail.RDF.GetMergeableValue(result)` gives a booked
result's `RMergeableValue` - running the loop for it first, once, with
everything else booked - and `MergeValues(a, b, ...)` adds the others into
the first and gives it back, the ones passed in left null as the
`unique_ptr` a C++ program moves in are. What is kept is what the value is
finished from, not the value: a `Mean` adds its sums and counts, a `StdDev`
its moments, a histogram of many axes its entries in their order. The result
maps of `VariationsFor` are merged key by key, in place (`GetKeys()`,
`GetVariation("pt:up")`). A pickled `RMergeableValue` comes back as the
value itself, as PyROOT's does, and `MergeValues` of those adds into the
first where it is and gives nothing back. ROOT's refusals are kept, in its
words: a `Min` is not added to a `Max`, nor two cut flows of different cuts
(a `TypeError` to a script, as cppyy reports it, and a `ValueError` too, as
a C++ program catches `std::invalid_argument`). The engine's
`xrdroot.rdf.distributed.mergeable(result)` is the partial itself, with
`Merge` and `GetValue`.

One graph is run again over other entries as ROOT's distributed tasks run
theirs: `ROOT.Internal.RDF.ChangeEmptyEntryRange(df, (begin, end))` says
which entries a frame of no data makes, `ChangeBeginAndEndEntries(df, begin,
end)` which entries of its data a frame reads, and `ChangeSpec(df, spec)`
gives it another `RDatasetSpec`'s samples and range to read - the columns,
filters and variations built on it staying as they are.
`CloneResultAndAction(result)` books a result again on the same graph - a
`Snapshot`'s into the file named, a result map's under every key - and
`TriggerRun(df)` runs the loop now. What has its value keeps it: only what
is booked, or booked again, after a change is computed over the new entries.
The engine's names are `point_empty_at`, `point_at`, `rebook` and `run` in
`xrdroot.rdf.distributed`.

`ROOT.RDF.RResultHandle(result)` holds a booked result without saying its
type, so a list of them is what `RunGraphs` takes for results of any kind;
one is made of an `RResultPtr`, of an `RResultMap` (whose nominal result it
then is) or of nothing, and making it runs no loop. `GetValue['double']()`
and `GetPtr['double']()` run the loop and, as ROOT's do, refuse a type the
result is not of - "Got the type float but the RResultHandle refers to a
result of type ULong64_t." - where the booking fixes the type: a `Count`, a
`Mean`, a `StdDev`, a `Histo1D`, and a `Sum`, `Min` or `Max`, which are of
the type their template names and a `double` without one. `IsReady()`, and
`==` between handles of one result. Result pointers compare as ROOT's do,
without running the loop: with `None` - is it the null pointer
`RResultPtr()` is? - and with another pointer - are they at one result? A
null pointer's `GetPtr()` is `None`, and its value is refused in ROOT's
words.

A result can be looked at while the loop fills it: `h.OnPartialResult(50, f)`
has the loop call `f(h)` after every 50 entries it reads, `h.kOnce` in their
place once before the first, and `OnPartialResultSlot(50, f)` calls `f(slot, h)`.
What `f` is given is the result as it stands then, and stays as it was when the
loop goes on; ROOT gives the object it is filling. As in ROOT, a `StdDev` or a
`Snapshot` has nothing to show partway and is refused. The loop of implicit
multithreading runs in one slot here, so a callback sees every entry.

A column that is a collection of objects - ROOT reads a
`std::vector<ROOT::Math::XYZTVector>` branch as an
`ROOT::VecOps::RVec<ROOT::Math::XYZTVector>` - is one column, of the
four-vectors of each entry, so `tracks.size()` and a C++ function taking the
`RVec` both work on it, and `Snapshot` writes it back as ROOT's branch of
each coordinate. The branches under it are readable on their own as well.

`GetColumnNames()` (or `.columns`), `GetDefinedColumnNames()`,
`GetColumnType(c)` — ROOT's names for the types, `Float_t` for a tree's
branch, `ROOT::VecOps::RVec<double>` for a defined collection or a `Define` of
`ROOT::RVec<float>({...})` — `HasColumn`, `GetFilterNames`, `GetNRuns` and
`Describe()` say what a frame is. `Describe()` says `(in-memory)` for a tree in
no file and adds ROOT's `with friend(s)` block for a tree's or chain's friends;
`Print()` writes to `std::cout`, so a macro's `rdbuf` capture sees it.
`to_pandas()`, `to_awkward()`, `to_arrow()` and `to_polars()` hand its columns
over. Every method has a snake_case spelling too: `define`, `filter`,
`histo1d`, `as_numpy`, `get_column_names`.

### In parallel

`xrdroot.EnableImplicitMT(n)` chooses the implicit pool on its first call,
with the request bounded by the available CPUs and `ROOT_MAX_THREADS` when
set to a positive count. Omitting `n` requests the available CPUs. Further
calls keep the pool until `xrdroot.DisableImplicitMT()` is called. A pool of
one is still enabled; `GetThreadPoolSize()` returns zero while disabled,
and frames then use one process. An explicit `workers=n` on a frame chooses
that frame's own process count.

`workers=n`, or `xrdroot.EnableImplicitMT(n)` for every frame made after it,
shares the loop across `n` worker processes — processes rather than ROOT's
threads, which is what lets Python in a `Define` run side by side. The entries
are cut into tasks of `step` entries that never straddle two files, a worker
opens the files again for itself (a chain, a tree and an RNTuple all pickle as
where their files are), and each task's partial results come back and are
merged in task order — exactly as one process merges them — so the results
are the same to the last bit however many workers made them. `workers=1`, the
default, runs the same tasks here.

Everything sent to a worker is pickled, so a callable must be a function
defined at the top level of a module, or a NumPy function; a lambda is refused
with that said. `Range`, which counts entries in the order they arrive, and
`Foreach`, which runs for its side effects, are refused with more than one
worker, as ROOT refuses `Range` under implicit multithreading. `RunGraphs`
computes the results of several frames, in one loop for frames made over the
very same tree object.

A dimuon analysis like the one above, with a second histogram and the report,
over a million NanoAOD-like entries in a local file, takes 1.45 s in one
process — the same as reading its six columns with `arrays` and nothing else,
1.47 s, because the vectorised arithmetic is a small part of it — and 1.04 s
with four workers, process start-up included.

### From ROOT

| ROOT | xrdroot |
| --- | --- |
| `ROOT::RDataFrame df("Events", "f.root")` | `df = RDataFrame("Events", "f.root")` |
| `ROOT::RDataFrame df(1000)` | `RDataFrame(1000)` |
| `df.Define("pt2", "pt*pt")` | `df.Define("pt2", "pt*pt")` |
| `df.Define("r", [](float x, float y) { ... }, {"x", "y"})` | `df.Define("r", func, ["x", "y"])` — `func` takes arrays |
| `df.Filter("n > 1", "cut")` | `df.Filter("n > 1", "cut")` |
| `df.Range(100)`, `df.Alias("a", "b")`, `df.Redefine(...)` | the same |
| `df.Histo1D({"h", "t", 100, 0., 1.}, "x", "w")` | `df.Histo1D(("h", "t", 100, 0.0, 1.0), "x", "w")` |
| `df.Profile1D({"p", "", 10, 0., 1., 0., 5., "s"}, "x", "y")` | `df.Profile1D(("p", "", 10, 0.0, 1.0, 0.0, 5.0, "s"), "x", "y")` |
| `auto n = df.Count(); *n` | `n = df.Count(); n.GetValue()` |
| `h->Draw()` | `h.GetValue().plot()` |
| `df.Report()->Print()` | `print(df.Report().GetValue())` |
| `df.Display({"x", "y"}, 5)->Print()` | `print(df.Display(["x", "y"], 5).GetValue())` |
| `df.Snapshot("t", "out.root", {"x"})` | `df.Snapshot("t", "out.root", ["x"])` |
| `ROOT::RDF::RSnapshotOptions opts; opts.fLazy = true` | `df.Snapshot(..., lazy=True)` |
| `ROOT::EnableImplicitMT(4)` | `xrdroot.EnableImplicitMT(4)` |
| `ROOT::RDF::SaveGraph(df)`, `SaveGraph(result, "g.dot")` | `xrdroot.pyroot`'s `RDF.SaveGraph`; `xrdroot.rdf.lineage.lineage_of(df)` gives the steps themselves |
| `ROOT::RDF::RunGraphs({r1, r2})` | `xrdroot.RunGraphs([r1, r2])` |
| `ROOT::RDF::Experimental::VariationsFor(r)` | `xrdroot.rdf.variations_for(r)` |
| `ROOT::Detail::RDF::GetMergeableValue(r)` | `xrdroot.rdf.distributed.mergeable(r)` |
| `ROOT::Internal::RDF::CloneResultAndAction(r)` | `xrdroot.rdf.distributed.rebook(r)` |
| `ROOT.RDataFrame(...).AsNumpy(["x"])` | `df.AsNumpy(["x"]).GetValue()` |
| `ROOT::VecOps::Sum(v)` in C++ | `vecops.Sum(v)` in Python, `Sum(v)` in a string |

What differs from ROOT, and why:

- A callable is called once per batch with arrays, not once per entry with
  numbers; it gives back an array of the batch's length. A C++ macro's
  lambda, which is written for one entry, is called once per entry, as ROOT
  calls it - a collection reaching it as an `RVec`. Each collection owns
  its copied values: changing one does not change the source column or
  another entry.
- `v.size()` is a `Long64_t` rather than `size_t`, so `v.size() - 1` of an
  empty collection is `-1`, not a wrapped-around unsigned number.
- What C++ leaves undefined is refused, naming the entry, rather than read out
  of whatever memory was there.
- `Sum` adds integers exactly and anything else in `double`, batch by batch,
  with the batches' sums added by `math.fsum`; `StdDev` of fewer than two
  values is zero, as go-hep has it; a `Graph`'s points are in entry order
  however many workers there were. `Sum(c, initial)` starts at `initial`,
  which is ROOT's `Sum<T>(column, initValue)`. Through `xrdroot.pyroot` a
  `Sum`, a `Min` and a `Max` are a `double` unless the booking names a
  type - `Max<int>("i")`, `df.Max["int"]("i")` - as ROOT's results are, so
  the `Max` of an `int` column prints as `2.55968e+08`; `xrdroot.rdf`'s own
  are in the column's type.
- A frame's default columns - `RDataFrame(tree, file, {"x", "y"})` - are the
  columns of an action given none and, as in ROOT, of a histogram, a profile
  or a graph given fewer names than it has axes, or an empty one:
  `Histo2D(model, "x")` is `Histo2D(model)`, and a weight's place given a
  name makes the weight the default column after them. Through
  `xrdroot.pyroot` they are also the columns of a function given `{}` for
  its own - `Filter(cut, {}, "name")` - and of `Histo2D<int, int,
  double>(model)`, whose type more than its axes is a weight's. Too few are
  refused in ROOT's words: "2 column names are required but none were
  provided and the default list has size 1".
- `Histo1D` without a model spans exactly the values it was filled with, where
  ROOT rounds the range out to "nice" numbers.
- A loop that fails fails every result it was computing; results booked after
  it compute as usual.
- A column's name that cannot be taken - no C++ name, one a column has
  already, one no column has - is refused by `xrdroot.rdf`'s frame in a
  sentence of its own (a `ValueError`, a `KeyError`, or a `FormulaError` that
  names every unknown column of the call), and by `xrdroot.pyroot`'s in
  ROOT's, as the `RuntimeError` a translated program's
  `catch (const std::runtime_error &)` catches: `RDataFrame::Define: cannot
  define column "x". A column with that name is already present in the input
  data source. Use Redefine to force redefinition.`, `Unknown column: "x"`,
  `Unknown columns: "x", "y"`.
- `DefineSlot` and `DefineSlotEntry` give a callable the slot once for a
  batch, then - the second - the entries' numbers, then its columns as
  `Define` gives them; a macro's lambda is called once an entry with the
  slot, the entry and the values, as ROOT calls it. `RedefineSlot` and
  `RedefineSlotEntry` are the two of a column that is there already, and
  refuse what `Redefine` refuses - in ROOT's words through `xrdroot.pyroot`,
  where a column a variation reaches is "this operation cannot work with
  columns that depend on systematic variations".
- `Range` counts entries in the order they come. `xrdroot.rdf`'s frame
  refuses one when its loop would be shared among workers; `xrdroot.pyroot`'s
  refuses it when it is asked, as ROOT does, whenever `EnableImplicitMT` is
  on ("Range was called with ImplicitMT enabled, but multi-thread is not
  supported."), and a stride of nothing or an end before the beginning in
  ROOT's sentence too.
- String lambdas are not here.

### Reading records and data sources

A tree or chain can expose a numeric member of an unsplit record by its
dotted path, such as `tree["track.hit.pos"].array()`. For a vector of
records the result groups values by entry. A frame can read vectors of
declared records and write them with `Snapshot`. Split leaves are available
by their stored names and by their paths from the top branch.
`GetDatasetTopLevelFieldNames()` lists the original top-level fields before
projections and definitions. `GetNFiles()` on the frame
or its `Describe()` result counts the inputs, including repeated paths in
a chain. An in-memory tree contributes no files.

`ROOT.RDF.RDataSource` provides the column and slot interface for
`RCsvDS`, `RSqliteDS`, `RLazyDS`, `RNTupleDS` and `RTrivialDS`. Call `SetNSlots`,
book a typed reader with `GetColumnReaders(slot, name, typeName)`, then
call `Initialize()`. Each `GetEntryRanges()` gives the next batch of
half-open ranges. When `SetEntry(slot, entry)` succeeds, read the value
with `reader.TryGet[typeName](entry)`. Slots keep independent positions.

`ROOT.RDF.RNTupleDS("events", "part*.root")` exposes record members such
as `jets.pt` and their size columns. In a frame, use `#jets` or
`R_rdf_sizeof_jets` to read lengths. Nested collections keep the outer
grouping and report the length of each innermost collection. An RNTuple
snapshot of a record preserves its fields. Selecting a single member writes
its dotted name with underscores. Use `RNTupleModel.AddProjectedField`
to reuse a scalar column, project a vector member or expose a collection
count without adding storage to each entry.

`ROOT.Internal.RDF.RRootDS("events", "part*.root")` exposes a tree or chain
through this interface. Use `source.GetColumnReaders["int"]("x")` for a reader
per slot, and `source.close()` to release the files after use.
`TGraph` and its error subclasses, histograms and `TStatistic` can be
stored as individual objects in snapshots. A `TStatistic` also keeps its
weighted moments and name when written as a file key. Numeric vector
columns in a PyROOT snapshot use `ROOT::VecOps::RVec` by default.
Set `RSnapshotOptions.fVector2RVec = False` to write `std::vector`. Numeric `RResultPtr` objects
run the booked operations on first use in arithmetic expressions.

`ROOT.RDF.MakeTrivialDataFrame(10)` supplies the numbers 0 through 9 in
`col0`. For a counter without a size, start with a bounded range such as
`ROOT.RDF.MakeTrivialDataFrame().Range(10)`.

### From CSV files and SQLite

`ROOT.RDF.FromCSV("events.csv", linesChunkSize=2000)` partitions the
event loop into chunks of up to 2,000 rows. The input is still read into
memory in full. Empty integer and Boolean fields trigger a warning when
the loop starts.

`ROOT.RDF.FromCSV` and `ROOT.RDF.FromSqlite` make a frame of a CSV file's
columns or of the rows an SQL query gives, typed as ROOT's `RCsvDS` and
`RSqliteDS` type them: a CSV column by the letter given for it (`O` bool,
`D` double, `L` Long64_t, `T` string) or by the look of its first value,
with ROOT's quoting, its `nan` for an empty field and its warning for an
integer column that has one; an SQLite column by its declared type, or by
its first value when it declares none. Either may be named by an
`http://` or `https://` URL, which is fetched whole first - as may a
`TFile` - and `RDF.MakeLazyDataFrame` makes a frame of results `Take` booked.

```python
import xrdroot.pyroot as ROOT

df = ROOT.RDF.FromCSV("muons.csv")                       # readHeaders, delimiter, ... as ROOT's
options = ROOT.RDF.RCsvDS.ROptions()
options.fColumnTypes = {"Run": "D"}
typed = ROOT.RDF.FromCSV("muons.csv", options)
rows = ROOT.RDF.FromSqlite("stats.sqlite", "SELECT Version FROM accesslog")
```

The one type SQLite's own tools do not say is a column its table declares
with no type: ROOT types it by its first value, and here - the declared
types found through a temporary view of the query - it is a blob.

#### SQL itself: `TSQLServer`

`TSQLServer::Connect("sqlite://file.db", "", "")` opens an SQLite file, through
Python's own `sqlite3`: `Query` gives a `TSQLResult` whose rows are `TSQLRow`s, and
`Statement` a `TSQLStatement` with its parameters bound by place. A server of any other
kind - `mysql://`, `pgsql://`, `oracle://` - is refused by name, as xrdroot has no client
for one.

`TSQLFile`, which keeps objects in a MySQL or an Oracle server's tables, is refused.

### Distributed RDataFrame

Given a Dask client as its `executor`, `ROOT.RDataFrame` records the graph
built on it and, when a result is asked for, cuts the data into
`npartitions` ranges - empty entries evenly, trees at their cluster
boundaries - runs the whole graph over each range as a Dask task, on
xrdroot's own frame, and adds the tasks' results up: histograms bin by bin,
counts and sums, means and standard deviations from their sums and counts,
`AsNumpy`'s columns end to end, and a `Snapshot` as a file per task, read
back as a distributed frame of them all. Dask is the `distrdf` extra
(`pip install "xrdroot[distrdf]"`).

```python
import xrdroot.pyroot as ROOT
from dask.distributed import Client

client = Client()                                   # or a cluster's address
df = ROOT.RDataFrame("Events", files, executor=client, npartitions=8)
h = df.Filter("nMuon == 2").Histo1D(("m", "m", 100, 0, 200), "m")
ROOT.RDF.RunGraphs([h, df.Count()])                 # several graphs at once

ROOT.RDF.Distributed.initialize(setup, 42)          # run first in every task, and here
ROOT.RDF.Distributed.DistributeCppCode("int twice(int x) { return 2 * x; }")
ROOT.RDF.Distributed.DistributeHeaders(["helpers.h"])   # declared on every worker
ROOT.RDF.Distributed.DistributeFiles(["weights.txt"])   # into each worker's directory
```

`ROOT.RDF.Distributed.LiveVisualize({h: fit, g: None})`, called before the graph
runs, draws those results each time more of them return from the cluster, each given
to its callback first. A callback may fit or style what it is given, and is skipped
with a warning if its source changes the contents.

`ROOT.RDF.Distributed.Dask.RDataFrame(..., daskclient=client)` and
`ROOT.RDF.Experimental.Distributed` are the older spellings, warned about
as in ROOT. The operations are ROOT's distributed ones: a `Histo*D` needs
its model, so that every task books the same bins. `DistributeSharedLibs`
loads the `.xrdlib` libraries `xrdroot build library` makes, not compiled
ones; `VariationsFor`, `LiveVisualize` and Spark are refused.
`RDF.RSnapshotOptions` is `Snapshot`'s fourth argument - `fAutoFlush`
ending a cluster every so many entries.

Set `fOutputFormat` to `ROOT.RDF.ESnapshotOutputFormat.kRNTuple` for an
RNTuple. Snapshots use Zstandard level 5 by default for this format.
`fCompressionAlgorithm` and `fCompressionLevel` select the codec and level.
The writer uses the smaller of `fApproxZippedClusterSize` and
`fMaxUnzippedClusterSize` as its cluster byte target, and
`fMaxUnzippedPageSize` as the page limit. It accepts the initial page
allocation hint but uses fixed page limits. Set `fEnablePageChecksums`
and `fEnableSamePageMerging` before booking a lazy snapshot. Merging
identical pages requires checksums. In update mode an existing object
requires `fOverwriteIfExists` when using `RSnapshotOptions`.

For an RNTuple snapshot from a tree or chain, select the parent branch to
keep a split record with its nested collections. The snapshot takes member
types, versions and checksums from the input streamers. It includes the
count branch of each selected variable-length array once. Such arrays become
`ROOT::VecOps::RVec` fields. Set `fVector2RVec = False` to retain top-level
`std::vector` branches as vectors. Typed `Take` and `GetView` reconstruct
objects when the corresponding classes have been declared.

A column defined in C++ can return a record, a vector of records or nested
vectors of records or numbers. `Snapshot` writes each nested vector with its
own count, including empty inner vectors. TTree output uses unsplit
`std::vector` branches. `RNTupleImporter` and RNTuple snapshots preserve the
nesting across file boundaries in a chain. For example, with
`struct Hit { float energy; };` declared, a reader can access the energy of
the second hit in the first group of entry 0 with
`reader.GetView("groups")(0)[0][1].energy`.

For a collection with no declared C++ class, pass an item field called
`_0` to `ROOT.RVectorField.CreateUntyped(name, item)`. An item may be
a `ROOT.RRecordField` of named members. RNTupleDS exposes its members as
columns and provides their collection sizes. The callbacks you pass to
`Aggregate` can update a scalar accumulator by reference. RNTuple callbacks
check integer ranges and accept compatible sequence types, including widening
a vector of floats to doubles.

Use `descriptor.FindFieldId("event.hits")` or pass the parent field ID as
the second argument to `FindFieldId("hits", eventId)`. A missing field returns
`ROOT.kInvalidDescriptorId`. Call `GetFieldDescriptor(id).GetTypeName()`
to inspect the stored C++ type. The aliases `RVecC`, `RVecU`, `RVecUL`,
`RVecLL` and `RVecULL` are also available in the PyROOT namespace.

On a reader's descriptor, `GetClusterDescriptor(i).GetColumnRange(column)`
returns an `RColumnRange` with the physical column number, first element,
element count, compression settings and suppression state.
`GetPageRange(column).GetPageInfos()` exposes each page's `HasChecksum()`.

`ROOT.RDF.RDisplay` formats a dataframe preview. Call
`df.Display().AsString([ROOT.RDF.RDisplay.EPrintFormat.kHtml])` for HTML.
`AsString()` includes all collection elements in the requested rows.
`Print()` limits the width and collection lengths and follows
`std::cout.rdbuf()` redirection in translated C++.

`RDF.Experimental.RDatasetSpec` describes a dataset sample by sample, for a
local or a distributed frame: each sample an `RSample` - made as any of
ROOT's four constructors makes one, of a tree in a file or in several, of
trees with their files, or of pairs of the two, a file's name a glob if it
likes - with an `RMetaData` of its own, whose values are read back only as
the type they were added as (`GetI`, `GetD`, `GetS`, `Dump`). The spec adds
friends of the whole dataset (`WithGlobalFriends`, in the same four ways)
and the range of entries to go through
(`WithGlobalRange(RDatasetSpec.REntryRange(begin, end))`).
`RDF.Experimental.FromSpec("spec.json")` reads one from ROOT's JSON -
`"samples"` with their `"trees"`, `"files"` and `"metadata"`, `"friends"`
and `"range"` - and, given `executor=`, makes the distributed frame of it.
The samples may be RNTuples instead of trees: what the first file holds
under the first name decides, as in ROOT, and the RNTuples must then all be
of that one name ("More than one RNTuple name was found…" otherwise).

```python
df = ROOT.RDF.Experimental.FromSpec("spec.json")
df = df.DefinePerSample("lumi", 'rdfsampleinfo_.GetD("lumi")')
df = df.DefinePerSample("sample", "rdfsampleinfo_.GetSampleName()")
```

A string given to `DefinePerSample` is compiled as ROOT compiles it, as the
body of a C++ function of `rdfslot_` and `rdfsampleinfo_`. The sample's
information says the file and tree an entry is from (`AsString()`,
`Contains(text)`, `EntryRange()`, `NEntries()`) and, for a frame made from
a spec, the sample that file is part of: `GetSampleName()`, `GetSampleId()`
and the metadata's `GetI`, `GetD` and `GetS` - on a distributed task as on
this machine. Asked of data that was given no samples, they are ROOT's
`std::logic_error`, as are a spec's and a JSON file's mistakes, in ROOT's
words.

A `DefinePerSample` function is run as ROOT runs it: whenever a loop gets
to a file - once for the file, however its entries are batched, and whether
or not a result of that loop reads the column. `EntryRange()` is the
entries the loop is about to read of the file, counted from the file's own
first, so each file of a chain read whole is `(0, its entries)`. A frame
told to read a range (`ChangeBeginAndEndEntries`, a spec's
`WithGlobalRange`) says that range of every file, as ROOT's reader does. A
frame of no data is named `Empty source, range: {0, 5}`, and with
`EnableImplicitMT` is cut into ROOT's two tasks a slot, each told its own
entries. Columns in memory - a CSV file's, `Cache`'s - are of no sample, as
a data source's are to ROOT: no name, and the range `(0, 0)`.

## Writing

`create` makes a new ROOT file anywhere this library can put bytes — a local
path, any URL scheme it writes, or an already-open binary file, used as it is
and left open:

```python
import xrdroot

with xrdroot.create("root://eos.example.org//store/user/me/out.root") as f:
    f["counts"] = xrdroot.Histogram.new("counts", edges, values)
    f["scan"] = xrdroot.Graph.new("scan", xs, ys, yerr=bars)
    f["note"] = "made from run 4711"
    f["weights"] = np.asarray(weights)
    f["events"] = {"pt": pt, "eta": eta}  # a tree, from arrays or any DataFrame
    f["spectrum"] = hist_object  # a hist.Hist, boost histogram or numpy.histogram
```

The file is a mapping from name to object, closed with `with` or `close()`. It
is the real thing — keys, directory, free list, and the streamer information
describing its classes exactly as the ROOT the layouts were harvested from
would — so ROOT, uproot and this library's own reader all read it back by its
own self-description. A name written twice becomes a second cycle of itself,
exactly as in ROOT, and reading back gives the newest.

Records go out as they are made, a few megabytes at a time, so a file far
larger than memory is written in the memory of one basket per column; only the
header at the front, which points at the bookkeeping written last, is held back
and filled in at the close. A `with` block that raises takes back everything it
wrote — the target is cut back to where the file began — on the principle that
no file is better than half a file, and a remote file is opened
persist-on-successful-close, so a process that dies part way leaves the server
nothing. A target that cannot seek, such as a pipe, is the one exception: that
file is kept in memory and written in order at the close.

What can be written is what can be written *correctly*: trees of numbers,
histograms and graphs — read from another file, built from plain numbers, or
made by `hist`, `boost-histogram` or `numpy.histogram` — and the functions
fitted to them, plus strings and
one-dimensional arrays of signed integers or floats, which become the matching
`TArray`. `Histogram.new` takes every bin edge — or a set of edges per axis,
for two or three — the values shaped the way the axes are (two more along an
axis fills its flow bins), and optionally per-bin errors or variances, axis
labels and an entry count; evenly spaced edges are stored the compact way ROOT
stores an even axis. Every `TH1`, `TH2` and `TH3` of chars, shorts, ints,
floats and doubles is written, and so are `TProfile`, `TProfile2D`,
`TProfile3D` and `TEfficiency` — booked and filled here or read from a file;
`Histogram.of(...)` turns any histogram Python has into one of these.
`Graph.new` picks its own class: plain points make a `TGraph`, one bar per
point a `TGraphErrors`, and any `(low, high)` pair of runs a
`TGraphAsymmErrors`.

Anything else is refused by name rather than guessed at — a
`TGraphMultiErrors`, an unsigned array ROOT has no class for, a histogram
whose list of functions holds anything but functions, or an axis with labels
(take them out first, rather than have them silently dropped), a name a
reader could never ask back for —
because a plausible-looking file that ROOT misreads is worse than an error
message.

`create(..., compression="zstd")` chooses the algorithm — zlib unless said
otherwise, or `lzma`, `lz4`, `zstd`, `None` to store raw — and `level` the
effort; an object that did not get smaller is stored raw anyway, exactly as
ROOT does.

### Trees

`f.tree(name, columns)` declares a tree, and `fill` gives it entries:

```python
with xrdroot.create("out.root") as f:
    tree = f.tree("events", {"energy": float, "hits": ("i", 4), "ok": bool})
    for event in run:
        tree.fill(energy=event.energy, hits=event.hits, ok=event.passed)
```

A column is a Python `bool`, `int` or `float`, an [`array`][array] type code
such as `'f'` for a narrower number, anything NumPy calls a type
(`np.float32`, `"uint8"`, a dtype), or a pair of any of those and how many
values every entry holds — `("i", 4)` is four `int32`s per entry. A Python
`int` gets the widest ROOT has, because a Python int has no width of its own
and a column that quietly stopped fitting halfway down the file would be worse.

Rows whose length changes from entry to entry are declared with `None` for the
count, and strings with `str`:

```python
with xrdroot.create("out.root") as f:
    tree = f.tree("events", {
        "jet_pt": ("f", None),       # float32 rows, counted by njet_pt
        "mu_px": ("f", "nmu"),       # two columns sharing one counter, nmu
        "mu_py": ("f", "nmu"),
        "trigger": str,
    })
    tree.fill(jet_pt=[40.5, 22.0], mu_px=[1.5], mu_py=[-0.5], trigger="HLT_Mu20")
```

These are laid out the way ROOT lays out a leaf-list `x[n]/F`: a counter
branch of `int32`s — `n` and the column's name, unless one is named — that
comes just before the first column it counts, a data leaf that points at the
counter's leaf, and baskets that carry a table of where each entry begins
after the values, as ROOT's own do. The counter is never filled by hand: it
is the length of each row, and columns that share one must agree about that
in every entry. A string is a `TLeafC`, its length and then its bytes. `fill`
takes any one-dimensional sequence for a row and a `str` for text; `extend`
takes a `Jagged`, an Awkward Array or a list of arrays for a column of rows,
and a list or NumPy array of strings for text, and packs rows in C the way it
packs everything else.

`extend` is the fast way in: given a mapping of column name to array, it packs
every column in C, checks the shapes and refuses a float going into an integer
column or an integer too wide for one, and puts the entries into exactly the
baskets filling them one by one would have. Given an iterable of mappings it
takes them as entries instead. Writing a table under a name — `f["events"] =
frame` — declares the tree from the arrays' own types and extends it in one
go: a `Jagged`, an Awkward Array of lists, a list of arrays or a frame's
column of lists becomes a column of rows, and strings a column of text.

[array]: https://docs.python.org/3/library/array.html

Entries go out a basket at a time as they gather — `basket_size` bytes of a
column at a time, 32 kB unless said otherwise — so a tree can be far larger
than memory, and reading a range back later costs one read per basket it
touches rather than one read of everything. Each column fills its own baskets
at its own rate, so a wide image column and a one-byte label column do not
force each other's geometry. The tree's own record says where every basket
landed, so it is written when the file closes.

An entry that does not fit its columns is refused whole — nothing is kept for
any column, so the tree is exactly as it was — and it is refused by name:
which column, what it holds, and what arrived instead — a row that is not
flat, a float for an integer column, a string with a NUL in it, which ROOT
would take to end there. Split C++ objects are refused rather than
approximated, on the same principle as the rest of the writer.

The result is a tree laid out the way ROOT lays one out, down to the record
versions and the `fLeaves` references pointing at the very leaves the branches
hold, so ROOT, uproot and this library's own reader all walk it the same way.

### Trees the way ROOT writes them

`xrdroot.pyroot` is `import ROOT` for a PyROOT script or a translated macro,
and its `TTree` is filled the way ROOT's tutorials fill one: an address bound
to each branch, the value at the address changed, then `Fill`, which reads
every address at that moment.

```python
import numpy as np
import xrdroot
from xrdroot.pyroot import TTree, std

px, n, e = np.zeros(1, "f"), np.zeros(1, "i"), np.zeros(10)
hits = std.vector["float"]()
tree = TTree("t1", "a simple tree")
tree.Branch("px", px, "px/F")
tree.Branch("n", n, "n/I")
tree.Branch("e", e, "e[n]/D")           # counted by n, as ROOT's x[n]/F is
tree.Branch("hits", hits)                # a std::vector: rows of different lengths
for i in range(1000):
    px[0], n[0] = np.random.normal(), i % 10
    e[: n[0]] = np.random.exponential(size=n[0])
    hits.assign(np.random.normal(size=i % 4))
    tree.Fill()
with xrdroot.create("tree1.root") as f:
    tree.SetDirectory(f)
    tree.Write()
```

An address is anything that can be read and changed in place: a NumPy array,
an `array.array`, a `ctypes` number or array, a `std.vector` or `std.string`,
or any object with a `.value` - which is what the macro translator makes of
`Float_t px;`. A Python `float` is refused by name, because a tree that read a
copy would fill every entry with the first one's value. A leaf list is
ROOT's: `x/D`, `x[3]/F`, `x[n]/F` counted by an integer branch declared
before it, and `a/I:b:c/F` of several leaves, which are given a struct - a
NumPy structured array, a `ctypes.Structure`, an array of the leaves one after
another, or an object whose attributes they are named after. A branch given
no leaf list takes its type from its address.

Two things are written differently from ROOT, because this writer lays a
tree out a leaf to a branch and rows the leaf-list way: the leaves of a leaf
list are each a branch of their own (`a`, `b` and `c` above), and a
`std::vector` is written as rows with a counter branch of its own
(`nhits`), which ROOT reads as `hits[nhits]/F`. While the tree is being
filled, `Print`, `GetListOfBranches` and `GetBranch` show it as it was
declared.

A tree saves itself part way the way ROOT's does, and writes itself part way too. ROOT
sends a basket as soon as it is full, so a fill that has come near the autoflush's threshold
is laid out in the file as it is filled - the entries handed to a tree in the file one at a
time until its baskets pass the thirty million compressed bytes, then a cluster at a time -
and `GetBytesWritten` says so before any `Write`. That first flush is ROOT's own moment:
`TTree::Fill` flushes the baskets, calls `OptimizeBaskets`, writes the tree's record and the
file's streamer info where the file stands, frees the key it replaces - whose length goes over
its first four bytes, and is counted too - and sets `fAutoSave` and `fAutoFlush` to the
entries it flushed at. From there the tree flushes and saves itself every as many entries
again, and its newest record is the only key it lists between saves. `Write` writes the cycle
after the last of them, and that saved cycle stays in the file as the backup - a tree of ten
thousand `TH1F`s, uncompressed, leaves `T;2` and `T;1` with `GetBytesWritten()` at 45442825,
and twenty thousand leave `T;4` and `T;3` with 90838067, both ROOT's own numbers.
`GetAutoFlush()`, `GetAutoSave()` and `AutoSave()` answer as ROOT's do, `AutoSave()` writing
the tree as it stands there and then. A compressed tree whose baskets never pass the
threshold writes nothing until its `Write`, and keeps `fAutoFlush` and `fAutoSave` at ROOT's
defaults.

`Branch(collection)` is ROOT's other form, and names its branches ROOT's way: one
branch per object the collection holds, called after the collection and the object - a
`TList` holding a `TObjArray` named `myobjarray` of `one` and `two` gives
`myobjarray_one` and `myobjarray_two`; a name ending in `_` takes no second underscore;
and a split level above 99 ends the name with a dot, which is how ROOT marks a branch it
will not split further. A `TClonesArray` is refused in ROOT's words, since it is
branched as the array it is. A collection's objects (`TObjString`) are written whole - one `TBranchElement` per object, what split level 0
asks ROOT for - and ROOT reads such a branch back into the object.

A branch may hold an object of one of ROOT's own classes - a `TNamed`, a `TVector3`, a
`TList`, a `TLine`, a `TParticle`, a histogram - and is laid out as ROOT lays out that class.
One with a `Streamer` of its own is never split: at split level 0 the branch is a
`TBranchObject`, above it an unsplit `TBranchElement`, with ROOT's warning that it *cannot be
split*. One without is a branch per member above level 0. Either is read back into a pointer of
the class, or as `tree.name`. A `TRef`, a `TArrayD` and its like, and a class whose members this
kit does not keep are refused by name. A drawing can be written by itself too - `line.Write()`,
a `TLegend` with what its entries stand for - and `f.Get` gives the same class back.

Reading is `SetBranchAddress` and `GetEntry`, served a thousand entries at a
time so that the entry-by-entry loop costs a read per branch per thousand;
`tree.px` after `GetEntry`, `for event in tree`, `TTreeReader` with
`TTreeReaderValue["float"]` and `TTreeReaderArray["double"]`, `GetLeaf(...).GetValue()`,
`SetBranchStatus`, `AddFriend` (read entry for entry, or by `BuildIndex`),
`SetEntryList`, `CloneTree`, `CopyTree` (whose copy of a `TNtuple`, or of a
chain of them, is a `TNtuple`), `TChain.Add` with wildcards, `TChain.Merge`
into a file, and
`Draw`, `Scan`, `Show` and `Print` with ROOT's arguments, return values and
text all work the same on a tree being filled and on one read from a file.
When a split branch is bound through a base pointer, the branch supplies
the derived layout. A nested `TClonesArray` keeps the class of its elements
when rebinding an address. For a tree index, `GetIndex()` returns the entry
numbers in the same order as `GetIndexValues()` and `GetIndexValuesMinor()`.
Use `Append(index, True)` to defer sorting and `Append(None)` to finish.
A `TChainIndex` counts the non-empty input trees in `GetN()`.

Use `chain.Write("index")` to store a `TChain` in a ROOT file. Reopen it
with `file.Get("index")`. The key preserves the ordered input paths,
per-file tree names, known or deferred entry counts and disabled branches.
The input trees stay in their original files, so the paths must remain
accessible when the chain is read. Use `Merge` to copy the entries.

Fixed numeric reader leaves share writable branch storage: `value.Get()[0]`,
translated `*value`, and numeric reader-array elements write the same buffer
observed by `TLeaf` and an existing branch fill address. Moving to a different
entry reloads the saved row; selecting the same entry or restarting onto it
keeps its mutations. Object and variable-length collection readers keep their
existing read paths. Pointer stability across branch-address rebinding is not
part of this reader contract.

`TTreeFormula("name", "expression", tree)` is ROOT's own way of asking a tree
one question at a time: it is compiled once against the tree's branches -
members of the objects the tree holds whole included, and its aliases - and
then `EvalInstance(i)` gives instance `i` of the entry the tree last read, one
past the last element of a dynamic array being `NaN` as ROOT's is, while
`GetNdata()` says how many there are. An expression that does not compile is
reported as ROOT reports it - `Bad numerical expression` - and the formula
stays invalid, which is what `GetNdim()` returning 0 says; a `Scan` keeps such
a column and prints it empty. A formula added to `gROOT`'s list of functions
under a name ending in `()` - `TTreeFormula("myfunc()", "(i>5)", tree)` - may
be called by that name from another formula. `EvalObject`, `EvalClass`,
`EvalStringInstance` and `Print` name the C++ objects and the compiled
expression ROOT keeps; they are refused with a sentence saying what to use.

Its arithmetic, in `Draw`, `Scan` and `GetEntries` too, is ROOT's where a
function has no value: `x/0` is 0 and `x%0` is `x`; `log` and `log10` of
nothing or less are 0, `sqrt(x)` is that of `|x|`, `asin`, `acos` and `acosh`
outside their domains are 0, and `exp` is held at 700 and is 0 below -700.
`TMath::Log`, `TMath::Sqrt`, `pow` and the rest answer as C does, and so do a
`RooFormulaVar`'s and a data frame's expressions, which are C++.

`GetUserInfo()` is the `TList` a program keeps anything with the tree in: it
is written with the tree, read with it and copied with it, and so are the names
`SetAlias` gave (`GetListOfAliases`). A chain answers with its first tree's
names and its own. From Python alone, `f["t"].user_info` and `f["t"].aliases`
are what the file has.

`TTreeTableInterface(tree, "px:py:px*py", "pz > 0")` gives a tree's entries as
the rows of a table - `GetNRows`, `GetColumnHeader(c)`, `GetValue(r, c)`,
`GetValueAsString(r, c)` - to a `TGTable` or to a program that writes one itself.

`Print`'s byte counts are this writer's baskets', and a tree not yet written
prints its branches as ROOT's "One basket in memory".

`TTree::Draw("script.C+")`, given a file rather than a formula, is ROOT's
`DrawScript`: `TTree::MakeProxy` writes `generatedSel.h` - ROOT's
`TTreeProxyGenerator` text, line for line - and the tree is processed with it,
so `htemp` is filled with what `double script()` returns for each entry, under a
cut script given as the selection; `nohist` only calls it. The class holds a
`TBranchProxyDirector` and one proxy per branch - `TFloatProxy`, `TIntProxy`,
`TArrayDoubleProxy`, `TArrayCharProxy`, `TArrayProxy<TArrayType<Float_t,3> >` and
their kin - which the script reads as the numbers and arrays they stand for. This
header is written for a tree of leaves of numbers or text, one to a branch; a
tree with branches of objects gets a simpler header of xrdroot's that reads each
branch whole. A one-dimensional histogram booked with no range,
`TH1F("h", "h", 100, 0, 0)`, buffers its first thousand entries and takes the
range `THLimitsFinder` finds for them when the buffer is full or the histogram is
read, and an axis that may grow (`SetCanExtend`) doubles to take a value past it
(`TH1::ExtendAxis`), as ROOT's do. The buffer is ROOT's to ask about and to set:
`TH1D::SetDefaultBufferSize(n)` changes the thousand a histogram booked from then
on gets, `h.SetBuffer(n)` gives this one its own (a hundred at least, as ROOT's
does, and none at all for `0`), and `h.GetBuffer()`, `GetBufferLength()` and
`GetBufferSize()` say whether it has one, how many entries are waiting in it and
how many cells it is. `h.SetBit(TH1.kAutoBinPTwo)` takes the axis of no range from
`TH1::AutoP2FindLimits` instead, whose ends are a power of two apart and whose
bins a power of two, with a twentieth of them left free at either end
(`Hist.Binning.Auto.Side` says how much): such axes are what makes two histograms
that filled different entries mergeable, as `hist/hist101_TH1_autobinning.C`
shows. The one thing not modelled is ROOT's `GetEntries()` answering a buffered
histogram's count without emptying the buffer first - here a read empties it.

`ROOT::TTreeProcessorMT` and `ROOT::TTreeProcessorMP` hand a function a
`TTreeReader` over one piece of a dataset at a time - a file of it, or a range
of a tree's entries. `TTreeProcessorMT(files[, treename, nThreads, range])`,
or of a tree with a `TEntryList` or a range, runs `Process(f)`; `f` fills
`TThreadedObject`s, merged afterwards. `TTreeProcessorMP(nWorkers).Process(
dataset, f[, entries][, treename])` merges what `f` returns for each piece
with `Merge`, into the first piece's object, detached from its directory as
ROOT's workers detach it; the dataset is a file, several, a `TChain` or a
`TTree`. The pieces run here one after another, a file at a time, which gives
the merged result ROOT's threads or processes give in whatever order they run.
A `TSelector` in `f`'s place is run as ROOT's workers run one, and its output
list is the result. `nToProcess` is refused in a sentence, and `jFirst` is warned of and ignored, as ROOT ignores it. A translated
`while (reader.Next()) h->Fill(*value);` fills the histogram from the value's
branch in one batch, bit for bit what the loop fills. So does a loop over a
`TTreeReaderArray<ROOT::Math::PxPyPzEVector>` in it whose body only fills
`TH1F`, `TH1D`, `TH2F` or `TH2D` histograms with arithmetic of what each
track is asked (`Px`, `Py`, `Pz`, `E`, `Pt`, `Perp2` and their other names):
the coordinates are read a column at a time, those no fill asks for not at
all. An array's four-vectors are handed to a loop as `PxPyPzEVector`s, whose
`Pt()` is GenVector's `sqrt(Perp2())`.

`ROOT::TBufferMerger(name[, option, compress])` is threads writing one file:
each thread's `GetFile()` is a `TBufferMergerFile`, a `TMemFile` that becomes
its current directory and is not in `gROOT`'s list of files, and its `Write()`
merges it into the output under a lock, as `hadd` merges - histograms added,
trees' entries appended in the order the files are written - and then empties
its trees (not its histograms, which ROOT adds again at the next `Write`). The
output, titled with its name, is whole after every `Write`. `SetNotrees`
leaves the trees out; `UPDATE` keeps what the output held ahead of what is
merged; the queue ROOT 6.32 removed answers as ROOT's does, with nothing in it.

`TTree.Draw("y:x")` leaves a `TGraph` named `Graph` in the current pad,
with the selected coordinates and the tree's line, fill and marker attributes.
An empty `TH2F` supplies its axes. With `>>name`, the named histogram also
keeps the weighted fills, while its separate pad copy hides statistics.
`SAME` adds the points over the existing pad, and `goff` fills without drawing.
`GetHistogram()` returns the last draw's histogram; `GetV1()` and `GetV2()`
return the selected y and x coordinates.

**A graphical cut is a name a selection may write.** A `TCutG` kept in the
session - `cutg = ROOT.TCutG("cutg1", 5)`, a point at a time by `SetPoint`, and
`SetVarX("mass")` with `SetVarY("time")` - is ROOT's name for a region of the
plane, and every selection reads it as ROOT's `TTreeFormula` does:

```python
n = tree.Draw("time:mass", "cutg1", "goff")      # what is inside the polygon
n = tree.Draw("time:mass", "!cutg1", "goff")     # and what is outside it
tree.GetEntries("cutg1 && mass > 5300")           # combined with anything else
```

It is asked of a batch of entries at once - `TCutG::IsInside`'s crossing count,
under `TMath::IsInside`'s edge rules, which put a point on a square's left edge
out and one on its right edge in - so ten million entries through an eight-corner
polygon cost a fraction of a second. The two variables are expressions rather
than only branch names (`SetVarY("TMath::Abs(time)")`), an alias of `SetAlias`
among them (`SetVarX("two_mass")`), and they may be elements of a collection
(`SetVarX("vs[0]")`) or a whole fixed-size array (`SetVarX("vs")`), which ROOT
reads element by element: such a cut keeps the *elements* the polygon holds, and
a draw of it has one row per kept element rather than one per entry - `Draw`
counts those rows, and `GetV1` and `GetV2` hand back the pairs. With only `VarX` set the name is ROOT's 1-D cut:
`min(x) <= VarX && VarX <= max(x)`, the band of the polygon's own extent. With
no `VarX` at all - neither variable set, or only `VarY` - ROOT reports `Found a
TCutG without leaf information` and its formula compiles to nothing; here the
selection is refused in a sentence that names the cut and says to set the
variables. A name the tree has as a leaf of its own, or as an alias of
`SetAlias`, stays what the tree says it is, as it does in ROOT.

`GetMinimum(name)` and `GetMaximum(name)` are ROOT's: they read a *leaf* - every
element of one that holds several - over the entries the tree's own entry or
event list selects, comparing strictly so a `NaN` is never the answer. A name
that is no leaf answers 0, as `TLeaf`'s absence does in ROOT, and a tree with
nothing read answers `DBL_MAX` and `-DBL_MAX`. Two leaves ROOT answers 0 for are
not answered that way here: a leaf of text is refused in a sentence that says to
compare the strings in a selection, and a `std::vector` leaf is read element by
element, which ROOT's own `TLeaf::GetValue` cannot do.

`xrdroot.pyroot.std` has the containers a script hands a tree:
`std.vector["float"]()` - the spelling the translator writes for
`std::vector<float> v;`, the same class as `std.vector("float")` and
`std.vector[np.float32]` - with `push_back`, `size`, `[]` and `data()`, a
view of its NumPy storage, and `v += values`; `std.map["std::string", "int"]`,
`std.set["int"]`, `std.pair` and `std.string`. `ROOT.RDataFrame` is xrdroot's frame taking
these trees, with `AsNumpy` giving an array per entry of a collection - ROOT's `ndarray`,
knowing its `result_ptr`, or with `lazy=True` an `AsNumpyResult` - `ROOT.RDF.FromNumpy`,
`ROOT.RDF.RunGraphs`, and `ROOT.RVec` and `ROOT.VecOps` over NumPy, `VecOps.AsRVec`
adopting an array's memory.

### Objects of the classes a macro declares

A class a macro, a library or ACLiC declares is a ROOT class here. One derived
from `TObject`, `TNamed` or `TAttLine` has its base's members and calls them
unqualified (`GetName()`, `TNamed::Print(opt)`), an override called through a
base pointer takes the base's default arguments, and `ClassDef` gives it a
version, `Class()` and `Class_Name()`. A `TNamed`'s name and title are the
`TString` members `fName` and `fTitle`, which a derived class writes in place -
`fName.Form("%s_%d", name, GetID())` renames the object, as roottest's
`tref_test_pid` does - and `TObjString::String()` is the `TString` it holds.
`TClass::GetClass("MyClass")` describes it as ROOT's dictionary would: `GetClassVersion`
(-1 without a `ClassDef`),
`GetCheckSum`, `GetListOfDataMembers` (`//!` transient, `//[n]` counted),
`GetListOfBases`, `GetBaseClass`, `New`, and `GetStreamerInfo()`, whose `ls()`
lists the layout as ROOT 6.40 does. `GetStreamerInfos()` adds each layout a
file opened since describes the class with.

`TClass.GetState()` distinguishes a forward declaration, an on-file layout,
an interpreted definition and a loaded dictionary. A `TListOfDataMembers`
obtained before a definition can be refreshed with `Load()` after including
the header. Selecting a class via a typedef in a LinkDef registers its target.

For a class template named at runtime, `TClass` can substitute type arguments
in the primary template's data members and bases. A concrete declaration
takes precedence. `HasInterpreterInfo()` can be true before a compiled
dictionary is loaded. Standard stream aliases resolve to their
`basic_*` classes, so `TClass.GetClass("std::stringstream").GetBaseClass("ostream")`
finds the indirect base. Template members retain the ROOT storage names
`Long64_t`, `ULong64_t`, `Float16_t` and `Double32_t` in streamer metadata.

A class known only from a file exposes its stored members and bases through
`GetListOfDataMembers()` and `GetListOfBases()`. `ForceWriteInfo(file)`
writes the streamer layout even before an instance is written.
`TFile.WriteObject` and `TFile.Get` also handle nested `std::pair` objects,
preserving the types of both members. To pass an interpreted object to a
tree branch, create a handle with `gInterpreter.MakeInterpreterValue()`,
call `gInterpreter.Evaluate(name, handle)` and use `handle.GetAsPointer()`.

Its functions are described too, as a dictionary describes them:
`GetListOfMethods` lists a `TMethod` per overload - a const function of the
same parameters is an overload of the non-const one - and
`GetMethod(name, params)` and `GetMethodWithPrototype` find one by its
parameters' types, preferring the non-const overload for a non-const object
and taking a `char*` for a `const char*` unless `ROOT::kExactMatch` is asked
for. A `TMethod` answers `GetReturnTypeName` (`int&`), `GetPrototype`
(`int& Holder::data()`), `GetClass` and `ExtraProperty`, whose bits are
ROOT's `kIsInlined`, `kIsConstructor`, `kIsDestructor`, `kIsConversion` and
`kIsOperator`; `GetFunctionTemplate` gives a member function template.
`GetMissingDictionaries(ht, recurse)` fills a `THashTable` with the `TClass`
of each class no dictionary describes - the class itself where nothing does,
the class of each data member, a standard container's elements, and, with
`recurse`, what those hold in turn. `TObject::SetObjectStat` and
`GetObjectStat` are ROOT's switch for its object table, which no table here
keeps, so a threaded program sets it and reads it back.

`f->WriteObject(&obj, "name")`, `obj.Write()` and `TBufferFile` write such an
object byte for byte as ROOT does - numbers, `Double32_t` and `Float16_t`
packed by their comment, fixed and counted arrays, `std::string` and
`TString`, the standard containers (member-wise for containers of objects),
objects by value and by pointer, and bases - with the file describing every
class reached. Reading one back makes an object of the class as it is
declared now and converts each member the file holds to its type then: schema
evolution of plain members, a member added or dropped, a `map` read into a
`vector<pair>`.

A tree branch of such a class is split member by member when every member is a
number and the class stands on no base; any other - `test/Event` with its
`TClonesArray` of tracks, `TRef`s, `TBits` and histogram among them - is
written whole, as ROOT writes an object it does not split, and ROOT reads it
back event for event.

```cpp
class Hit { public: int n = 3; Double32_t e = 1.5; //[0,10,12]
            std::vector<float> v; ClassDef(Hit, 2) };
TFile f("hits.root", "RECREATE");
Hit h;
f.WriteObject(&h, "hit");               // ROOT reads it with Hit's dictionary
TClass::GetClass("Hit")->GetStreamerInfo()->ls();
```

### Directories

A name with a `/` in it goes into a directory, and every directory along the
path is made if it is not there yet; `mkdir` makes one outright and hands it
back, with the same mapping, `tree` and `mkdir` as the file itself:

```python
with xrdroot.create("out.root") as f:
    f["runs/4711/pt"] = pt_hist             # runs and runs/4711 are made for it
    calib = f.mkdir("calibration")
    calib["gains"] = gains
    events = calib.tree("events", {"energy": float})
```

Each is ROOT's own `TDirectory`: a key in the directory above it, a record
behind that key, and a key list of its own written at the close, laid out
record for record the way ROOT 6 lays out the directories in
`tests/data/dirs-6.14.00.root`. Reading back is by path, `back["runs/4711/pt"]`,
here and in ROOT and uproot alike. `mkdir` of a directory already there gives
it back rather than making a second; a name already holding an object is
refused as a directory, and a directory's name refused as an object, because
either would hide the other from anything reading the file back.

### Files past 2 GB

ROOT keeps places in a file in four bytes until a file passes 2 GB, and in
eight after — keys, directory records, the free list and the header each have
a wide form for it. A file written here changes over exactly where ROOT does:
a record stays small until it is written past the 2 GB line or belongs to a
directory that was, and the header goes wide once the file ends past it. What
comes out is small keys at the front and wide ones after, as in ROOT's own big
files, and it reads back here, in ROOT and in uproot. Nothing is refused for
size any more.

### Updating a file

`update` opens a ROOT file that is already there — written by ROOT, uproot,
go-hep or this library — to add to it, with the same mapping, trees and
directories as a new one:

```python
with xrdroot.update("root://eos.example.org//store/user/me/out.root") as f:
    f["counts"] = newer_counts        # the next cycle of what was there
    f["runs/4712/pt"] = pt_hist       # into directories old or new
```

What was there stays where it was. New records go on the end; a name written
again becomes its next cycle; at the close the directories that gained
something get new key lists, the streamer information gains whatever classes
the new objects need — the file's own descriptions kept byte for byte, the new
ones added after — and the records those replace join the free list, marked
the way ROOT marks a gap. The header is the last thing written, so until then
the file still says exactly what it said before, and a `with` block that
raises cuts it back to its old length: a failed update leaves the file byte for
byte as it was. `compression` carries on with the file's own setting unless
told otherwise.

A file whose length is not where its header says it ends — still being
written, cut short, or added to by something else — is refused rather than
guessed at, as is one whose top directory has no room for the record an update
rewrites.

### The datasets everyone teaches with

Converting open data into ROOT — MNIST and its family, CIFAR, the UCI
teaching tables, the Hugging Face Hub mirrors and the rest, more than fourteen
hundred sets of them — is [`xrddatasets`](https://github.com/rob-c/xrddatasets),
which is built on this package and publishes the catalogue those files are
served from.

## Merging and copying

`merge` is ROOT's `hadd`, and `copy` is `rootcp` — or, given a cut,
`TTree::CopyTree`. Neither needs ROOT, and both work on anything this
library opens and writes, local or remote.

```python
import xrdroot

xrdroot.merge("all.root", ["run1.root", "run2.root", "run3.root"])
xrdroot.merge("all.root", paths, compression=505, force=True)    # hadd -f505
xrdroot.copy("in.root", "out.root", ["hists/*", "events"])       # rootcp
xrdroot.copy("in.root", "skim.root", "events", cut="nMuon >= 2",
             columns=["nMuon", "Muon_pt"])                       # TTree::CopyTree
```

Every name in every input is merged with the same name in the others, the
way ROOT's `TFileMerger` does it: directories are walked all the way down,
empty ones kept, and a name only a later file holds is taken up too. The
inputs are opened one at a time, in order, and closed before the next, so a
thousand of them cost one open file and the histograms being added up. What
comes back is a `Merged`: what became of each path, how many tree baskets
went across as they were, were packed again or were left where they were, and
how many entries were read and written the slow way.

| What | Merged as | ROOT's |
| --- | --- | --- |
| `TH1`, `TH2`, `TH3` of every storage | bins, squares of weights, running sums and entries added; the same binning required - but for those autobinned by powers of two, whose cells go into the axis they all have, each at its bin centre (`TH1Merger::AutoP2Merge`, which takes the first histogram's running sums twice, as ROOT does) | `TH1::Merge` |
| `TProfile`, `TProfile2D`, `TProfile3D` | the sums of each bin, its weights and their squares added | `TProfile::Merge` |
| `TEfficiency` | passed added to passed, total to total | `TEfficiency::Merge` |
| `TGraph`, `TGraphErrors`, `TGraphAsymmErrors` | the points of each after the last's, error bars of the first graph's kind | `TGraph::Merge` |
| `TMultiGraph` | the graphs of each after the last's | `TMultiGraph::Merge` |
| `TTree`, `TNtuple` | every input's entries one after another; baskets copied as they are where they can be | `TTree::Merge` with `"fast"` |
| `TList`, `THashList` | matching histograms and nested lists combined by position, other entries appended with their link options | `TSeqCollection::Merge` |
| `ROOT::RNTuple` | successive batches with their nested record layouts, streamer dictionaries, variant tags and projected columns | `RNTupleMerger` |
| anything else — `TF1`, `TObjString`, a string, a class of your own | carried over from every input as it was, a cycle each, with a `MergeWarning` saying so once | the pass-through for a class with no `Merge` |

RNTuple copies and merges use the stored field declarations, including when
the first input is empty. Member names, class versions and checksums must
agree across inputs. A wrapped scalar such as `std::atomic<int>` retains
its outer C++ type and its child column. After `chain.LoadTree(i)`,
`chain.GetChainEntryNumber(local)` converts a local entry in the current
tree back to its index in the chain.

Two histograms binned differently are refused by name rather than added bin
by bin into the wrong bins — ROOT's extendable and labelled axes are not
merged here — and so are two trees whose branches differ, two RNTuples whose
fields do, or one name holding different classes in different files. The
refusal names the object and the file, and a merge that raises leaves no
output behind.

Something ROOT does that is worth knowing: an object ROOT has no `Merge`
for is not "kept from the first file" but written from *every* file that has
it, one cycle each, and reading the name gives the last. This does the same.
A multigraph's graphs keep their data but not the draw option each was added
with, which the reader does not keep.

### The fast way

A tree is mostly its baskets, and a basket does not know which file it is
in. So a merged tree's baskets are the inputs' baskets, read and written
again byte for byte behind new keys, and only its `TTree` and `TBranch`
records are new — with each branch's leaf made again as ROOT made it: the
same leaf class, a counter of the same integer type, the largest count and
the longest string its inputs had. Nothing is decompressed, let alone decoded.

That needs every branch to be one this writer makes the same way: a number,
a fixed run of them, a run counted by another branch, or a string, each a
branch of one leaf. A basket goes across as it was when its input was
compressed as the output is, or with `keep_compression` (`hadd -fk`), which is
what leaving `compression` alone means; otherwise it is decompressed and
compressed again, still without decoding an entry. ROOT writes every basket's
key in its wide form so that a basket's table of entry offsets, which counts
from the start of its key, never moves; a basket is copied in the width its
key had for the same reason, and only one whose key has to grow — a
small-keyed basket landing past 2 GB, or a tree copied under a longer name —
has that table moved along, the basket unpacked for it and packed again.
Baskets ROOT kept inside a branch's record become baskets of their own.

A tree with a branch this writer does not make that way — a `TLeafG`, a
packed `Float16_t`, an STL vector ROOT wrote as a `TBranchElement` — goes the
slow way: its entries read a batch at a time and written through
`WritableTree`, as the nearest thing this writer makes. What neither way can
carry — a split object, a leaf list, an unreadable column — is refused by name.
`fast=False` (`hadd -O`) sends every tree the slow way.

Ten files of a million entries each — a float64, an int32, a bool and a
jagged float32, 178 MB between them — merge in about 3 s the fast way, 6 s
when every basket is packed again for another compression, and 31 s the slow
way; the fast way is the time it takes to copy the bytes.

### `hadd` flags

The command line takes `hadd`'s flags as `hadd` spells them:
`xrdroot merge [flags] TARGET SOURCES...`.

| `hadd` | `xrdroot merge` | `xrdroot.merge(...)` |
| --- | --- | --- |
| `-f` | `-f` | `force=True` |
| `-f505`, `-f[0-509]` | `-f505` | `compression=505` (or `"zstd"`, or `("zstd", 5)`) |
| `-fk`, `-fk505` | `-fk`, `-fk505` | `keep_compression=True` |
| `-ff` | `-ff` | `keep_compression=False`, `compression` left alone |
| `-a` | `-a` | `append=True` |
| `-k` | `-k` | `skip_errors=True` |
| `-O` | `-O` | `fast=False` |
| `-T` | `-T` | `trees=False` |
| `-L FILE -Ltype SkipListed` | the same | `skip_keys=[...]` |
| `-L FILE -Ltype OnlyListed` | the same | `only_keys=[...]` |
| `-v LEVEL` | `-v LEVEL` | — |
| `-j N`, `-n N` | taken and ignored | — |

One default differs: with no `-f` setting `hadd` writes ROOT's 101, where this
keeps the first input's setting and copies baskets as they are — `-f101` asks
for `hadd`'s. `-j` is taken and ignored because the inputs are merged in one
process, one at a time; `-n` because only one input is ever open. With `-a`
what the output already holds is the first input: its trees' baskets are
left where they are and pointed at, and each merged object takes the place, and
the cycle, of the one there. `skip_keys` and `only_keys` take names, paths from the top of the
file, or shell patterns of either; a directory named in `only_keys` is taken
whole.

### Copying

`copy(source, destination, keys)` copies what `keys` names — everything at
the top of the file, directories and all, when `None`; a path or shell
pattern, or a list of them; or a mapping of each path to a new one. An object
goes across as the very record it was, and the destination is made to
describe its classes as the source did, so a class this library has no
layout for reads back exactly as it read before. The destination is added to
if it is there, and a name already in it becomes its next cycle; it can also
be a directory of a file being written, which is left open.

A tree goes across as its baskets. `columns` naming branches keeps the fast
way — only those branches' baskets go, with the counters their runs need —
while `cut`, or `columns` as a mapping of name to expression, reads the
entries through the formula engine and writes only those that pass;
`tree_filter`, given each tree's path, says which trees they apply to.

On the command line, `xrdroot cp SOURCE... DEST` names what to take the way
`rootcp` does, `file.root:path` with a shell pattern allowed, and `DEST` may
be `out.root:directory`; `--cut`, `--columns a,b`, `-c 505` and `--recreate`
are the rest.

## RNTuple

Use `GetModelId()` to identify the model that owns an entry. Frozen model
clones share a schema id and accept each other's field tokens. Readers and
writers check the model id before using an entry. `Unfreeze()` invalidates
existing tokens. For a frozen model, `CreateBareEntry()` leaves fields
unbound until `BindValue`, `BindRawPtr` or `EmplaceNewValue` supplies storage.

A reader model can expose record members through
`model.RegisterSubfield("event.hit.pos")`. The returned reference shares
storage with the record. Field callbacks registered with `AddReadCallback`
run in order after `LoadEntry` has restored the field. Register subfields
only on reader models.

A `std::variant` value is a pair of the zero-based alternative index and
the payload. This preserves the distinction between alternatives of the
same type. `None` denotes a valueless variant or an empty `std::optional`
or `std::unique_ptr`. For the latter two fields, assign the payload directly
when present. A `std::byte` retains its type on reopening.

```python
model = ROOT.RNTupleModel.Create()
reading = model.MakeField["std::variant<int,double>"]("reading")
error = model.MakeField["std::optional<float>"]("error")
writer = ROOT.RNTupleWriter.Recreate(model, "events", "measurements.root")
reading.value, error.value = (0, 12), None
writer.Fill()
reading.value, error.value = (1, 12.5), 0.25
writer.Fill()
writer.CommitDataset()
```

Use `field.array(tagged=True)` with the low-level reader to keep the indices.
A model with no fields can still record one entry per `Fill()`. Page checksums
can be switched off. Merging identical pages requires checksums.
`GetColumnRepresentatives()` reports the encodings read from the file.

`RPageSinkFile` supports initialising a model and committing an empty dataset.
`CommitClusterGroup()` flushes pending entries within the writer's single
cluster group. `RPageSourceFile.Attach()` opens a file for descriptor and
entry range queries. `SetEntryRange((first, count))` selects a valid range.
These interfaces do not provide raw page access. The descriptor's
`CreateModel()` recovers a frozen model. Pass `RCreateModelOptions` with
`SetCreateBare(True)` to omit the default entry.

RNTuple is ROOT 7's successor to the `TTree`: a column of plain values for
every leaf of the schema, cut into compressed pages, grouped into clusters of
consecutive entries, and described in little-endian envelopes of its own
rather than in ROOT's streamer format. A directory lists only its anchor, a
`ROOT::RNTuple` key, and asking for one gives back an `RNTuple`, which is used
the way a tree is:

```python
events = f["Events"]  # <RNTuple 'Events' with 969 fields and 10 entries>
len(events), events.keys(), events.num_clusters
events.show()  # name, Python type and C++ type, one line per field
events.typenames()  # {'nMuon': 'uint32', 'Muon_pt': 'list[float32]', ...}
events.cxx_types()  # {'nMuon': 'ROOT::RNTupleCardinality<std::uint32_t>', ...}
events["Muon_pt"].array(0, 1000)  # <Jagged 1000 rows of 2372 float32 values>
events.arrays(["nMuon", "Muon_pt"], library="ak")
for batch in events.iterate(step=50_000, library="pd"):
    ...
```

A range of entries reads the page lists of the cluster groups it touches and
the pages of the fields asked for in the clusters it touches, nothing else —
the same bargain a tree's baskets make. Every column encoding of the
specification (1.0) is decoded: the plain little-endian numbers; the split
ones, whose pages hold every element's first byte, then every second; delta
for offsets and zigzag for signed integers on top of those; booleans a bit to
an element; half-precision floats; `Real32Trunc`, a float with its low
mantissa bits dropped; and `Real32Quant`, a float spread over the integers its
bits can count within the range the column declares. So is everything around
them: several clusters and cluster groups, a schema that grew while the file
was being written (its entries before a field existed read as zeros), a field
written through two encodings with a different one live in different
clusters, projected fields and their alias columns, blocks split across keys,
and the three versions of the format ROOT has shipped. Envelopes, pages and
the anchor each carry an XXH3 checksum; with the `lz4` extra's `xxhash`
installed every one is checked on the way in and a damaged one refused, and
without it they are passed over, as the LZ4 checksums are.

What comes back is shaped the way a tree's columns are:

| The field | What `array()` gives |
| --- | --- |
| a number or a `bool` | a NumPy array, of the type the C++ says — a `float` stored as `Real16` is still `float32` |
| `std::array<T, N>` of numbers, `std::bitset<N>` | a NumPy array of shape `(entries, N)`, a dimension per nesting |
| `std::vector`, `RVec` or set of numbers | a `Jagged` |
| `ROOT::RNTupleCardinality` | a NumPy array of how many items each entry's collection holds |
| `std::string` | a `list[str]` |
| a class or struct | a `dict` per entry, a key per member — a base class under the name of its class, as a tree's objects keep theirs |
| `std::pair`, `std::tuple` | a `tuple` per entry |
| `std::map`, `std::unordered_map` | a `dict` per entry; a multimap is a list of `(key, value)` pairs, so nothing is lost |
| `std::optional`, `std::unique_ptr` | the value, or `None` |
| `std::variant` | whichever alternative each entry holds, or `None` for none |
| `std::atomic`, an enum | what it wraps |
| anything nested | a list per entry, of the same shapes one level down: a `vector<vector<int>>` is a list of NumPy arrays per entry |

A member of a record is a field of its own under a dotted name,
`events["event.muon.pt"]`, which reads that column alone; so is a record held
in a record. A field ROOT streamed whole with its own streamer, and a column
type newer than the specification, are listed in `unreadable` with the reason
rather than read, and a feature flag this reader does not know refuses the
RNTuple outright, as the specification asks.

### Writing one

`f.rntuple(name, fields)` declares an RNTuple and `extend` and `fill` give it
entries; a table goes in whole with `rntuple=True`:

```python
with xrdroot.create("out.root") as f:
    events = f.rntuple("events", {"n": np.int32, "pt": [np.float32], "tag": str})
    events.extend({"n": counts, "pt": jagged_pt, "tag": tags})
    events.fill(n=2, pt=[10.5, 3.25], tag="last")
    f.write("summary", frame, rntuple=True)  # a dict of arrays or any DataFrame
```

A field is a number — a NumPy type, a C++ name such as `"std::uint16_t"` or
`"double"`, or a Python `bool`, `int` or `float` — or `str` for a
`std::string`, or a vector of a number, spelled `[np.float32]` or
`"std::vector<float>"`, or a `RecordSpec` for a class, or a
`CollectionSpec` for a set or a map. A float or a double field can be asked
to be stored in fewer bits than it holds, as `SetHalfPrecision()` and its two
kin do in ROOT, with a `LowPrecisionSpec`, and the column type that gives —
`Real16`, `Real32Trunc`, `Real32Quant` — is what the file says, the field
staying a `float` or a `double`:

```python
from xrdroot.rntuple import LowPrecisionSpec

fields = {
    "pt": LowPrecisionSpec.half(),                    # an IEEE half: 16 bits for 32
    "e": LowPrecisionSpec.truncated(20),              # the top 20 of the float's 32
    "phi": LowPrecisionSpec.quantized(24, -3.2, 3.2),  # a step between two values
}
```

A quantized field refuses a batch holding a value outside the range it
declares, which ROOT reports when it commits the cluster. A vector is given as a `Jagged`, an Awkward list, or a
list of rows. Entries gather a cluster at a time — `cluster_size` bytes of
values, 32 MB unless said otherwise — and each column is written in pages of
at most `page_size` bytes, ROOT's own megabyte by default, so an RNTuple far
larger than memory costs one cluster of it. The pages are compressed with the
file's algorithm, each followed by its checksum, in the unlisted `RBlob` keys
ROOT keeps them in; the header, page list, footer and anchor go in when the
file closes, and the file's streamer information describes `ROOT::RNTuple` as
ROOT itself does. The column encodings are ROOT's defaults: split, zigzag and
delta when the file is compressed, and the plain ones when it is not.

The checksums are XXH3, computed by `xxhash` when it is there and by a Python
XXH3 here when it is not, which the test suite holds to the C library's
digests and to the checksums ROOT wrote into the files under `tests/data`. What
this writes is read back by uproot and by go-hep, which checks every checksum.

A class is written as a `RecordSpec` of the members its dictionary declares,
and a set or a map as a `CollectionSpec` over its items, which is how ROOT
writes one. Variants and collections of strings are refused by name: a writer
that gets one subtly wrong makes files ROOT misreads, and each is refused
rather than guessed at.

## The shell and command-line tools

`pip install` puts an `xrdroot` command on the path — `python -m xrdroot` is the
same thing — and it is ROOT's prompt and ROOT's command-line kit at once, over
any URL `open_root` takes: a local path, `root://`, `https://`, `s3://`.

```console
$ xrdroot events.root                   # root -l events.root: a prompt, with _file0
$ xrdroot ls -t root://host//events.root
$ xrdroot dump events.root:dir/h        # every bin, point and entry, as text
$ xrdroot diff before.root after.root   # exit status 0 the same, 1 different
$ xrdroot print events.root:h -o h.png  # or .pdf, .svg
$ xrdroot scan events.root:Events "pt:eta" "pt > 30"
$ xrdroot draw events.root:Events pt -o pt.png
$ xrdroot info events.root              # version, compression, UUID, sizes, classes
```

A thing inside a file is `FILE:path`. A URL has colons of its own, so the
path is split off at the last `.root` that a `:` follows —
`root://host:1094//f.root:dir/h` is the file `root://host:1094//f.root` and
the path `dir/h` — and a file whose name does not end in `.root` names its
path with `-k` instead. A refusal is one line on standard error and exit
status 2.

| ROOT | here |
| --- | --- |
| `root -l f.root` | `xrdroot f.root` — `_file0`, `_file1`… as ROOT names them, and a `.py` among them run as a macro; `-q` leaves after |
| `.ls`, `.pwd`, `.cd dir`, `.q` | the same, at the prompt: `print(gROOT.ls())`, `gROOT.cd("dir")`… |
| `.x macro.C(1, 2)` | `.x macro.py(1, 2)` — or `gROOT.macro("macro.py", 1, 2)` — runs the file, then its function of the same name; a `.C` is [translated from C++](#running-root-macros) first |
| `root -b -q macro.C` | `xrdroot run macro.C` |
| `root -l` and C++ at `root [0]` | `xrdroot root -l` — [the C++ prompt](#the-c-prompt-xrdroot-root) |
| `gROOT`, `gDirectory`, `gFile` | `xrdroot.gROOT`, `xrdroot.gDirectory`; the file is `gROOT.cd()`'s answer, or `_file0` |
| `TFile::Open(url)` | `gROOT.open(url)`, which goes into the file as ROOT's does |
| `gROOT->Get("f.root:/dir/h")`, `FindObject("h")` | `gROOT.get("f.root:/dir/h")`, `gROOT["h"]` |
| `TBrowser`, `rootbrowse` | `new TBrowser` outside batch mode, or `xrdroot browse f.root` - [ROOT's browser window](#the-object-browser-tbrowser); in batch, ROOT's warning |
| a tree in `TBrowser`, `TTreeViewer` | `xrdroot view f.root --tree events` - [the workbench](#start-here-the-workbench), the window where cuts, peaks, side bands and the export are one click from a picture; `--web` serves the same thing as a [page](#the-workbench-in-a-browser) |
| `rootls`, `rootrm`, `rootmkdir`, `rootmv`, `rootcp` | `xrdroot ls`, `rm`, `mkdir`, `mv`, `cp` - [the same tools](#command-line-file-tools) |
| `rootprint`, `root-print` | `xrdroot print` |
| `rootdiff`, `root-diff` | `xrdroot diff`, with `--atol`, `--rtol` and `-k` |
| `root-dump` | `xrdroot dump`, with `-n` entries of each tree |
| `TTree::Scan`, `TTree::Draw` | `xrdroot scan`, `xrdroot draw` |
| `hadd` | `xrdroot hadd`; `xrdroot merge` is the same merge with xrdroot's defaults |
| `hist2workspace`, `prepareHistFactory` | `xrdroot hist2workspace`, `xrdroot prepareHistFactory` - [HistFactory from XML](#histfactory) |

### The object browser: TBrowser

`new TBrowser` outside batch mode opens ROOT's classic browser - its
`TRootBrowser` - as a Qt window: the *Browser* menu and the menus of the tab in
front, a *Files* tab, `Canvas_1` and `Editor 1` on the right, a *Command* prompt
underneath and a status bar in four parts, as `Browser.Options: FCEI` lays them
out. It browses as ROOT's does, because the objects `Browse` themselves into it:

```console
$ xrdroot browse hsimple.root        # rootbrowse: the file opened, the window served until closed
$ xrdroot root -l                    # without -b, and with a display:
root [0] TFile f("hsimple.root"); new TBrowser
```

| in the window | what happens, as in ROOT |
| --- | --- |
| double click a file | `ROOT Files` lists it; its keys show as `name;cycle`, with `root.mimes`' pictures |
| double click a histogram's key | the key is read and the histogram drawn on `Canvas_1` with the *Draw Option* box's option |
| double click a tree or an ntuple | its branches - an ntuple's leaves - are listed; a leaf is drawn as `TTree::Draw` draws it |
| double click a file on disk | a `.root` file is opened, a `.C` macro run with `.x`, a text file loaded into the editor in front |
| right click | the object's `*MENU*` methods; a method with arguments asks for them |
| move over the canvas | the status bar says the object, its name, the pixel and `GetObjectInfo`'s `(x=, y=, binx=, binc=, Sum=)` |
| the *Command* tab | a line of C++ run as the prompt runs it, and what it printed |
| *Browser* menu | Browse, Open, Clone, New Editor, New Canvas, Execute Plugin, Close Tab, Close Window, Quit |

The window stays live while `xrdroot root` waits for a line, as ROOT's prompt
keeps it; a Python script serves it with `gApplication.Run()` - or
`gSystem.ProcessEvents()` in a loop of its own. In batch mode - `-b`, or
`gROOT.SetBatch(True)`, the default for a Python script - `new TBrowser` prints
ROOT's own `The ROOT browser cannot run in batch mode` and opens nothing, so a
macro that makes one carries on as it does under ROOT. The web browser ROOT
6.40 starts by default (`ROOT::RWebBrowserImp`) is not provided; this is the
`Browser.Name: TRootBrowser` one. The HTML browser and the OpenGL viewer
plugins are refused, as ROOT refuses them without their libraries.

### Command-line file tools

`xrdroot ls`, `rm`, `mkdir`, `mv`, `cp` and `hadd` are ROOT's `rootls`,
`rootrm`, `rootmkdir`, `rootmv`, `rootcp` and `hadd`: the same flags, read
the way ROOT's own option parser reads them (`-1c` is `-1 -c`, `--name=value`,
`--` ending the flags), the same output to the space, the same messages on
standard error and the same exit statuses, so a command line written for ROOT
runs as it is and its output compares with a reference file ROOT wrote.

```console
$ xrdroot ls -1 test.root:tof              # rootls -1: a name a line
$ xrdroot ls -l 'test.root:h*'             # class, date, name;cycle, title
$ xrdroot ls -t events.root                # each tree's branches and clusters
$ xrdroot ls -R ntuple.root                # each RNTuple's fields
$ xrdroot rm -r out.root:dir               # rootrm: a directory, and the file with -r
$ xrdroot mkdir -p out.root:a/b/c          # rootmkdir: parents, and the file, as needed
$ xrdroot mv in.root:hpx in.root:histo     # rootmv: copied, then deleted where it was
$ xrdroot cp --replace -r in.root:tof out.root
$ xrdroot hadd -f505 all.root run1.root run2.root @more.txt
```

A macro runs them by ROOT's names: a command given to `gSystem->Exec`,
`gSystem->GetFromPipe` or `.!` finds `hadd`, `rootls` and the rest, `root`,
`hist2workspace` and `prepareHistFactory` on `PATH` if they are installed, and
xrdroot's own if they are not.

A source is `file.root:pattern`: the file, then after the first colon a path
whose every `/`-separated part is a shell pattern matched against the keys at
that depth - against `name;cycle` when the part has a `;` - as ROOT's
`RootObjTree` matches them. A URL splits after its last `.root`, so
`root://host:1094//f.root:dir` keeps its port.

| tool | what is the same | where xrdroot differs |
| --- | --- | --- |
| `ls` | `-1 -c -l -t -R -r`; columns as wide as the terminal allows (80 when nothing says), long lines with `[current cycle]`/`[backup cycle]`, tree branches with their bytes and `TTree::TClusterIterator`'s cluster ranges, RNTuple fields dotted out by level | no colours on a terminal |
| `rm` | `-f -i -n -r -v -vv`; every cycle a pattern matches, directories and files only with `-r`, stopping at the first pattern that matches nothing | the records go to the file's free list; a directory's contents go with its key |
| `mkdir` | `-p -v`; every path checked first, then each made, an empty file for a path-less name | |
| `mv` | `rootmv`'s `cmdLineUtils` program, its argparse help, logging warnings and summed status | a renamed object keeps its own `fName` inside the record |
| `cp` | `-c -r --replace --recreate -v -vv`; DEST a directory or a new name, rootcp's errors, DEST deleted after a failed run | plus `--cut`, `--columns` and `--slow`, `TTree::CopyTree` on the way |
| `hadd` | every flag and spelling, `@` lists, `Info in <hadd>`, `hadd Source file N`, `hadd Target path`, ROOT's 101 by default | `-j` is said and run in one process; the `Cmdline:` line names `hadd` |

A record copied under a name of another length - `cp in.root:hpx
out.root:histo` - would point at the wrong places inside itself, since ROOT
counts them from the start of the key. Its references are found by reading the
record as its file describes the class and moved by the difference; a record
holding anything that reading cannot account for is written afresh if
xrdroot writes its class, and refused if not.

### The prompt

`xrdroot` with no subcommand is a Python prompt — IPython if it is installed,
the standard library's otherwise — holding everything `from xrdroot import *`
brings, and NumPy as `np`. A line starting in its first column with one of
ROOT's dot-commands is the Python it stands for; anything else is Python, so
`h = _file0["h1d"]` and `.ls` sit side by side. `.help` lists the commands.

```text
$ xrdroot tests/data/dirs-6.14.00.root
>>> .cd dir1/dir11
>>> .ls
TDirectoryFile*		dir11	tests/data/dirs-6.14.00.root:/dir1/dir11
  KEY: TH1F	h1;1	h1
>>> gDirectory["h1"].sum()
5.0
```

In IPython or Jupyter, `%load_ext xrdroot` brings the same: the names, the
dot-commands, `%root_ls [dir]`, `%root_open FILE` (the next `_fileN`), and a
`%%root_macro` cell magic that runs its cell as `.x` runs a macro.

### gROOT

`gROOT` is ROOT's session made an object you can ask for — nothing else in the
library looks at it, so a program that never imports it never has one.

```python
from xrdroot import gROOT, gDirectory

f = gROOT.open("dirs.root")        # held open, and the session goes into it
gROOT.cd("dir1/dir11")             # "..", "/dir2", "other.root:/dir" and a Directory work too
gROOT.pwd()                        # 'dirs.root:/dir1/dir11'
print(gROOT.ls())                  # ROOT's TFile** / KEY: listing
gROOT["h1"]                        # here, then memory, then every open file
gROOT.get("dirs.root:/dir1/dir11/h1")
gROOT.add(Histogram.book("h", (10, 0, 1)))   # TH1::AddDirectory, said out loud
gROOT.files                        # every file open in the process, open_root's too
gROOT.close_all()                  # the files gROOT opened; open_root's are their opener's
```

A bare name is looked for where ROOT's `FindObject` looks: the current
directory, then the objects `add` put in memory, then each open file in the
order it was opened. `gDirectory` is whichever directory the session is in
when it is used — the session itself at the top — rather than the one it was
in when it was imported.

### The subcommands

`ls` is a line per key — class, name, title, cycle — walking directories all
the way down; `-t` lists every tree's and RNTuple's columns with their types
and entries, `-l` adds each record's bytes on disk and uncompressed, the ratio,
its date and each column's baskets. `dump` writes every key out: a tree an
entry and a column at a time, `[001][pt]: 42.5` as go-hep's `root-dump` does, a
histogram every bin with its edges and error, a graph every point with its
bars, a function its formula and parameters, anything else as it reads.
`diff` compares names, classes and values — a histogram's edges, contents,
errors and entries, a graph's points and bars, a tree column by column a batch
at a time — and says the first difference in each; numbers are the same
within `--atol` and `--rtol`, exactly unless told. `print` draws through
`.plot()` and saves the figure in the format the file name ends in, a whole
directory at once into `out_<path>.png` files, or prints the `.text()`
picture without `-o`; a `TCanvas` is drawn by `xrdroot.canvas` where that is
installed and refused by name where it is not. `info` is the header: the ROOT
release, the seek width, the file's size, its compression in words, its UUID,
where its free segments and class descriptions are, and every class it
describes.

Every subcommand is a module `xrdroot.cli.<name>` with an `add_parser(subparsers)`
and a `run(args)`, named in the list `xrdroot.cli.COMMANDS`; adding one is
writing the module and adding its name to that list.

## C++ dictionaries and native libraries

Use `gInterpreter.GenerateDictionary` to translate declarations in local headers. The
interpreter looks in the working directory and directories added with `AddIncludePath`.
It resolves template specialisations and records the class declaration for `TClass`.
Like ROOT's, it answers 1 when the dictionary was generated and 0 when it could not be.

```python
from xrdroot import pyroot as ROOT

ROOT.gInterpreter.AddIncludePath("include")
if not ROOT.gInterpreter.GenerateDictionary("detector::Hit;detector::Box<double>", "hits.hpp"):
    raise RuntimeError("The detector dictionary could not be generated.")
hit = ROOT.TClass.GetClass("detector::Hit")
print(hit.GetDeclFileName(), hit.GetDeclFileLine(), hit.Size())
```

For an existing C++ shared library, install `pip install 'xrdroot[native]'` and a
C++20-capable Clang toolchain. Only use trusted headers, dictionaries and libraries.
Loading one authorises native execution in the Python process. The library and
compiler must agree on the C++ ABI.

```python
from pycxx.native import Dictionary
from xrdroot import cppyy

api = Dictionary.generate("analysis.hpp", "libanalysis.so")
api.write("analysis.json")
session = cppyy.load_native_dictionary("analysis.json")
print(session.describe("analysis::fit"))
result = cppyy.gbl.analysis.fit(3.5)
```

For a single use, `cppyy.load_library("libanalysis.so", header="analysis.hpp")`
combines these steps. On macOS use the library's actual name, such as
`libanalysis.dylib`. The header and dictionary can be inspected before loading the
binary. The compiler builds a small adapter on the first call for each combination
of argument types. Native pointers and translated object handles have different
representations. Pass a native object by reference, or use `pycxx.native.pointer(obj)`
for its address. Use `ctypes` scalars for mutable numeric references. Pass
`None` for a null pointer. Keep any storage retained by a native function alive
until the library releases it.

Ordinary macros and translated `.xrdlib` libraries continue to run without a compiler.
For translated classes, `cppyy.sizeof` and `TClass.Size()` use the translator's
layout when available. Opaque types still use fallback sizes. Use the native
dictionary for ABI layout, including field offsets in bits. Neither dictionary
format supplies a compiled CERN ROOT streamer.

### Reading a rootcling dictionary

A ROOT 6.40 `*_rdict.pcm` file stores class layouts as `TProtoClass` records.
Read them offline with `cppyy.load_reflection_info("libData_rdict.pcm")`.
Then `ROOT.TClass.GetClass("experiment::Reading")` reports the stored class
size, base names, data members, array dimensions and byte offsets. The reader
uses xrdroot's ROOT file I/O and loads no shared library. Executable declarations
take precedence over saved metadata. Construction and method calls require a
header or a native binding. Clang module files use a different format.

To construct and call classes, explicitly pair the saved metadata with a trusted
header. The loader checks the class sizes, bases, field spellings, array bounds
and offsets before exposing names. A matching `.rootmap` with one header entry
can supply the header when omitted. Supply `library=` for out-of-line definitions
in a compatible standalone library. A previously compiled PyCXX adapter can
be supplied with `compiled=` in place of a header.

```python
from xrdroot import cppyy, pyroot as ROOT

session = cppyy.load_rootcling_dictionary("libData_rdict.pcm", header="Data.hpp")
info = ROOT.TClass.GetClass("experiment::Reading")
reading = info.New()
reading.id = 6
assert reading.times(7) == 42
session.compile_dictionary(session.dictionaries[0], "reading.so")
```

For a compatible Clang header module use `cppyy.load_clang_module("Lab.pcm")`.
Only load trusted modules, headers, rootmaps and libraries. A dictionary binary
requiring the ROOT runtime, Cling initialisation or a custom compiled streamer
still requires a standalone adapter.

A native class with public scalar numeric fields and no bases can be written
as a file key or a split or unsplit tree branch. Load its dictionary in the
same session as the object. Reading into a native object requires a default
constructor and writable fields. A `TClassRef(name)` resolves the current
class on each `GetClass()`, including after an emulated layout is replaced
by a loaded dictionary. Public method calls through the reference follow
the same lookup. `TClassTable.Init()` and `Next()` enumerate a snapshot.

Dictionaries retain `ROOT::Meta::Selection::KeepFirstTemplateArguments<N>`.
For a selected template, `RField[T].TypeName()` gives the expanded C++ spelling
and the field's `GetTypeName()` gives the shortened name. After lookup,
`TClassTable.GetClassAlternativeNames(short_name)` lists the registered
spellings. Dictionary generation diagnoses selected members that use a
custom `unique_ptr` deleter.

`TClass` exposes common shared and unique pointer methods, including
`get`, `swap` and assignment. A `TMethodCall` built from a `TMethod` checks
the receiver and the minimum argument count before invoking the binding.

### Python overrides and native reflection

`gInterpreter.AutoParse("std::vector<MyClass*>")` searches for dictionaries
of the template and its argument types, including nested templates. A
streamed record can hold nested sequences of pointers. The reader accepts
raw pointers and `std::unique_ptr` declarations for the same stored layout.

With the optional native toolchain, Python can derive from a C++ class. A call
through a C++ base reference uses the Python override. A qualified call through
Python's `super()` reaches the C++ implementation.

```python
from pycxx.native import Session

client = Session()
api = client.declare("""
#include <vector>
namespace samples {
    struct Weight {
        virtual ~Weight() = default;
        virtual double apply(double x) const { return x; }
    };
    std::vector<double> run(const Weight& w, std::vector<double> data) {
        for (double& x : data) x = w.apply(x);
        return data;
    }
}
""")
samples = client.gbl.samples

class Doubled(samples.Weight):
    def apply(self, x):
        return 2 * super().apply(x)

assert samples.run(Doubled(), [1, 2.5]) == [2.0, 5.0]
assert client.evaluate("samples::Weight{}.apply(4)") == 4.0
print(client.describe("samples::Weight::apply"))
```

Python subclasses can implement several C++ bases from the same dictionary.
For a class declared as `class Combined(api.Left, api.Right)`, pass one tuple of
constructor arguments per base, for example `Combined((3,), (4, 5))`. With
ordinary arguments the first base receives them and the others use their
default constructors. C++ adjusts the base pointers during virtual dispatch.

Synchronous overrides accept numeric references and pointers, class references
and pointers, strings and STL containers. Null pointers arrive as `None`.
Mutable numeric arguments and `std::string&` expose `.value`, and a mutable
vector or map can be edited in place. Changes are copied back on success.
Treat a numeric pointer as pointing to one element. A class argument is borrowed
for the callback only. An override may return a class object by value, reference
or pointer. The native type and const qualification must match. Keep objects alive
for as long as C++ retains their addresses. Final and `noexcept` methods cannot
be overridden.

Python callables also bind to synchronous `std::function` parameters. The adapter
rejects calls on another thread or after the enclosing call returns. Choose the
overload first if several function signatures are viable. A translated functor
with `operator()` can bind to a compatible callable parameter. Converting it to
a raw C function pointer requires an explicit adapter.

```python
client.declare("""
#include <functional>
int twice(std::function<int(int)> f, int n) { return f(f(n)); }
""")
assert client.gbl.twice(lambda i: i + 3, 7) == 13
```

Python exceptions raised in callbacks propagate to the Python caller. Native
C++ exceptions derive from `pycxx.native.NativeError` and carry `cpp_type` and
`what()`. Use `except client.exception_type("analysis::Failure")` to catch that
type or a registered subclass. Translated overloads keep the original exception
when it is unambiguous. Mixed conversion and execution failures retain the
exception as the `TypeError` cause. Dispatch does not retry a failing body.
An explicit `std::string` parameter preserves embedded nulls. Empty
`std::optional` values map to `None`, including inside containers.

Successive `client.declare()` calls extend one C++ header, so later declarations
can reuse earlier types, templates and overloads. Compiler flags stay fixed.
A syntax error leaves the previous declarations available. Keep shared mutable
state in a linked library because separate call adapters compile independently.
To distribute all the calls, pass the latest dictionary to `compile_dictionary`.

The compiler resolves overloaded operators and ordinary calls. Use
`obj.method.__overload__("int", True)` to select a const overload by its
canonical parameter types. The translated path also supports
`obj.__dispatch__("method", "int")`. Native sequences, sets, pairs, tuples
and maps convert by value, including nested numeric and string elements.
Choose the overload explicitly when the element type of an empty container
would otherwise be ambiguous. Read a polymorphic reference's dynamic type with
`client.dynamic_type(obj)`. A failed `client.dynamic_cast(samples.Weight, obj)`
returns a typed null pointer.

Pass a shared session to `cppyy.cppdef` to publish successive declarations
through both `cppyy.gbl` and `ROOT`. Each call with `native=True` uses its
own session.

```python
from pycxx.native import Session
from xrdroot import cppyy, pyroot as ROOT

session = Session()
cppyy.cppdef("namespace lab { struct Hit { int n; }; }", native=session)
cppyy.cppdef("namespace lab { int size(Hit h) {return h.n;} }", native=session)
assert ROOT.lab.size(cppyy.gbl.lab.Hit(4)) == 4
assert ROOT.TClass.GetClass("lab::Hit").GetDataMember("n").GetOffset() == 0
```

### Clang header modules

Use `api = client.import_module("Lab.pcm")` for a trusted named Clang header
module. The compiler identifies the module, libclang reads its saved declarations
and generated call sites import the module. Pass the implementation library as
the second argument when the module declares out-of-line functions. The module,
its imported dependencies, target, language options, compiler and libclang must
be compatible. Rebuild incompatible modules from their headers. This interface
does not start Cling or load ROOT streamers.

### Distributing compiled calls

After exercising the required calls, run
`client.compile_dictionary(api, "samples.so")` in the example above. This
bundles the declaration index and compiled adapters for those argument types.
In another process, use the same Python subclass definition with the new
session's symbols.

```python
from pycxx.native import Dictionary, Session

client = Session()
client.register(Dictionary.from_library("samples.so"))
samples = client.gbl.samples
print(client.describe("samples::Weight"))
```

Only open trusted binaries. Use a matching platform, C++ ABI and PyCXX bridge
version. An existing adapter can run without the header or a compiler. New
signatures still need the original header and toolchain. Distribute linked
libraries alongside the binary. The PyCXX entry point is `pycxx_dictionary_v1`.
A compiled adapter does not implement ROOT streamers.

Use `cppyy.cppdef(source, native=True)` for a trusted native declaration in
a fresh session. Native class dictionaries provide `TClass` with the class
size, declaration location, bases, field offsets and method prototypes.
`cppyy.load_compiled_dictionary("samples.so")` publishes the saved symbols
through `cppyy.gbl` and PyROOT. Use a fresh process when an existing session
already owns those names.

### Using PyCXX independently

[PyCXX](https://github.com/rob-c/pycxx/tree/v2.7.0) can translate programs and
inspect class declarations without importing xrdroot. For native calls, install
the `native` extra and use an independent session. The compiler selects the
overload and checks constraints on the supplied template arguments.

```python
from pycxx.native import Session

session = Session()
session.declare("""
namespace lab {
    template<class T, int N> struct Sample {
        T x;
        T scaled() const { return x * N; }
    };
    int pick(int) { return 1; }
    int pick(double) { return 2; }
}
""")
lab = session.gbl.lab
assert lab.Sample[int, 3](7).scaled() == 21
assert (lab.pick(5), lab.pick(5.0)) == (1, 2)
print(session.describe("lab::pick"))
```

Each adapter is a separate translation unit. Keep shared mutable state in
the linked library. Regenerate the index if the header, included files,
build options or library change.

## Running ROOT macros

A ROOT macro is C++ as Cling reads it. `xrdroot.pycint` translates it into
Python - with `xrdroot.pycxx`, the C++ translator, in ROOT's dialect - and runs
that (`xrdroot.cint` is the same package under its former name): `xrdroot run` is `root -b -q`, and `.x` at the prompt
takes a `.C` as readily as a `.py`.

```console
$ xrdroot run hsimple.C
$ xrdroot run 'fit.C(1000, "gaus")'       # .x fit.C(1000, "gaus"): the function fit, called
$ xrdroot run hsimple.C+                  # ACLiC: hsimple_C.xrdlib built, loaded, called
$ xrdroot run hsimple.C --python          # the translation, printed; nothing run
$ xrdroot run script.py                   # a PyROOT script, `import ROOT` being xrdroot.pyroot
```

What the macro's function returns is printed after its output as Cling
prints it - `(int) 3`, `(TCanvas *) 0x7f...`, `(double) 2.7000000` - and is
the exit status, as `root -q` makes it: a value from 0 to 255 as it is,
anything else, a pointer included, as 255. So `hsimple.C`, which returns
its `TFile *`, exits 255, as ROOT's CI expects of it.

```python
from xrdroot import pycint

pycint.run("hsimple.C")                    # the function named like the file, called
pycint.run("fit.C", args=(1000,))
python = pycint.translate(open("fit.C").read(), "fit.C")   # readable Python, to keep
pycint.process_line('printf("%d\\n", 7 / 2)')            # gROOT->ProcessLine
pycint.load("helpers.C")                   # .L: what it defines, nothing called
gROOT.macro("hsimple.C")                   # .x at the prompt
```

`gRandom->SetSeed()` with no argument asks ROOT for a stream no run repeats:
ROOT takes the seed from a fresh `TUUID`, out of the clock and the process id.
`xrdroot run --seed N` gives a zero seed `N` instead, for every generator - and
makes `time(0)` answer `N` too, for a macro that seeds its generator with the clock
itself, `TRandom3 rndm((Long64_t)time(0))` - so a run that seeds itself from the
clock can be repeated, which is what a comparison with ROOT's own run of the same
macro needs. The tutorial harness (`tools/tutorials/clock_seeds.json`) does it for
the tutorials that seed so: ROOT's own run is told the same number, by a `TRandom3`
whose zero seed is it or by a `#define` standing in for its `time()` call, and its
output is cached under a key naming both.

A macro runs as ROOT runs it: the function named like the file is called
with the arguments `.x` gave, an unnamed macro — a file that is a single
`{ ... }` block — runs its block, and a file with neither just defines what
it declares. Translations are kept under `$XRDROOT_CINT_CACHE` (by default
`~/.cache/xrdroot/cint`), filed by a hash of the macro, of every local header
it reads, and of the translator itself, so nothing stale is ever run.

### The C++ prompt: `xrdroot root`

`xrdroot root` (or `xrdroot cint`) is `root -l` and C++ typed at `root [0]`,
in the style of ROOT 6's cling. It takes `root`'s options — `-l` (no banner),
`-b`, `-q`, `-x` (leave when C++ fails as it runs), `-n` (no `rootlogon.C`),
`-e LINE` — anywhere, and its `-e` lines and files in the order given:
`f.root` is attached as `_file0` (`Attaching file f.root as _file0...`, then
the `TFile *`), a macro `x.C`, `'x.C(1, 2)'` or `x.C+` runs as `.x` runs it,
after `Processing x.C(1, 2)...`. Each was checked against ROOT 6.40.04's
`root.exe`:

- Every file is looked for before anything runs; a missing macro is `Error in
  <TApplication::GetOptions>: macro x.C not found` and exit status 2.
- A macro that fails ends the processing of the command line; a `-e` line that
  fails does not. A directory is gone into, as `root dir` does, and a library,
  `x_C.so(args)`, runs its function as `.x` runs one.
- `-q` exits with the value of the last line or macro run, as ROOT's
  `ProcessLine` hands it back: a macro's value, `int x = 4;` is 4,
  `printf("ab");` 2, a pointer or an object 255, a `void` 0, code that did not
  compile 1 (but 0 for a name nothing declares), `.ls`, `.pwd`, `.cd` and
  `.help` 1, every other dot command 0. `-e return` is 0 and `-e 'return x'`
  is `x`. `exit(n)` and `gApplication->Terminate(n)` end it with `n`.
- Without `-q`, standard input is read after the command line, and the session
  ends with 0 at `.q` or at the end of the input; a newline is printed before
  the command line's output, as `root` prints one.
- The banner shows when there is no `-l` and no file or `-e` line. It says
  what this is — xrdroot, not ROOT — rather than ROOT's welcome box.
- `gROOT` is called `Rint` in the session, so `.pwd` says `Current directory:
  Rint:/` and `Current style:     Modern`, and `gApplication` is a `TRint`
  with `GetName`, `Argc`, `Argv` and `Terminate`.

```console
$ xrdroot root -l tests/data/simple.root
Attaching file tests/data/simple.root as _file0...
(TFile *) 0x10e474440
root [1] TH1F h("h", "h", 10, 0, 1); h.Fill(.5);
root [2] h.GetEntries()
(double) 1.0000000
root [3] h
(TH1F &) Name: h Title: h NbinsX: 10
root [4] for (int i = 0; i < 2; i++) {
root (cont'ed, cancel with .@) [5] printf("%d\n", i); }
0
1
root [6] nope + 1
ROOT_prompt_6:1:1: error: use of undeclared identifier 'nope'
root [7] .q
$ echo 'TH1F h("h","h",10,0,1); h.Fill(.5); h.GetEntries()' | xrdroot root -l -b
(double) 1.0000000
```

What is declared at the prompt — variables, functions, classes, `#include`s,
`using namespace` — stays for every line after it. An expression without its
`;` prints its value as cling does: `(int) 4`, `(double) 3.1400000`,
`(const char *) "abc"`, `(bool) true`, `(std::string &) "x"`, `(TH1F *) 0x...`
for a pointer and, for an object, its type as a reference and what cling's
printer says of it. An input that does not translate, names something
undeclared or fails as it runs is reported at its `ROOT_prompt_N:line:column`
and not kept, and the session goes on. Each input is translated together
with every one before it, so the translator knows every type declared so
far; only the statements that have not run yet are run.

The dot commands are cling's and ROOT's: `.x`/`.X`, `.L` and `.U`, `.ls`,
`.cd`, `.pwd`, `.files`, `.libraries`, `.! command`, `.> file` and `.>`, `.g`, `.class Name`,
`.rawInput`, `.O`, `.@`, `.help` and `.q`. At a terminal, lines are read with
readline, with Tab completion and a history in `~/.xrdroot_history`; piped
input is run without prompts. The prompt in Python is
`xrdroot.pycint.interactive.Interpreter`: `feed(line)` hands back what it says.

### Libraries: dictionaries, ACLiC and `gSystem->Load`

ROOT builds C++ into shared libraries and loads them by name. xrdroot has no
compiler: a library is the translation of what it was built from, written as
a `.xrdlib` file where the `.so` would be, and loaded the way ROOT loads the
real one. `xrdroot build` makes them, as ROOT's build steps do:

```console
$ xrdroot build dictionary --name Event --linkdef EventLinkDef.h Event.h Event.cxx
$ xrdroot build dictionary --name Sel --selection selection.xml -I include Sel.h
$ xrdroot build library --name Shapes Circle.cxx Square.cxx
$ xrdroot build executable --name stress --library Event stress.cxx
$ xrdroot build aclic macro.C+           # macro_C.xrdlib, beside the macro or in --out
```

`dictionary` is rootcling's (genreflex's with `--selection`): the headers and
sources given, translated as one unit, into `lib<NAME>.xrdlib` in `--out` or
the working directory, with a rootmap of the classes and namespaces it
declares (none with `--no-rootmap`). Built where a library of that name is,
either step adds its files to it: a dictionary and then `library` with its
sources is one library. Each class the LinkDef's `#pragma link
C++ class` lines or the selection file's `<class name>` ask for and the
headers do not declare is `Warning: Unused class rule: Name`, as both tools
say it, and the build goes on. A missing file is rootcling's `fatal error:
'x.h' file not found`, then `Error: rootcling: compilation failure (...)`, and
exits 1; C++ the translator refuses is one line, `xrdroot build: file:line:
why`, and exit status 2: a build that cannot be done here.
`library` is the same without a rootmap. `executable` translates its sources
(so a refusal is the build's) and writes the program `NAME`: a shell script
running `xrdroot run --library ... SOURCE... -- "$@"` in the Python and the
xrdroot that built it, from any directory, its exit status the program's.
`--library NAME` names a library to load first, on any step; ROOT's own
(`Tree`, `ROOT::Hist`) and GoogleTest's need no loading.

Loading is ROOT's:

- `gSystem->Load("libEvent")`, `"libEvent.so"`, `"./libEvent.dylib"` and,
  from Python, `ROOT.gSystem.Load` find `libEvent.xrdlib` in the working
  directory, `gSystem->GetDynamicPath()`, `ROOT_LIBRARY_PATH`,
  `LD_LIBRARY_PATH` and `DYLD_LIBRARY_PATH` (or only where a name with a
  directory says; `Event` also finds `libEvent`). They answer 0 loaded, 1
  loaded already, and -1 with `Error in <TUnixSystem::FindDynamicLibrary>:
  ... does not exist in ...` when there is no such library. ROOT's own
  libraries are xrdroot's packages: `libTree` is 0 and then 1, `libCore` 1.
- `R__LOAD_LIBRARY(Event)` and `#pragma cling load("libEvent")` load before
  the macro is translated; `R__ADD_LIBRARY_PATH(dir)` and `#pragma cling
  add_library_path("dir")` add where to look. `.L libEvent.so` loads too.
- What a library defines is found by every later macro, line and Python
  script by its C++ name, a namespace's members included (`ROOT.geo.Shape`),
  and a name a library on the search path provides is loaded the first time
  it is used, as a rootmap lets ROOT autoload it. A library built with
  `--no-rootmap`, or by `library`, says nothing of itself: it is autoloaded
  only for a name a `.rootmap` file on the search path lists under it -
  `[ libEvent ]`, then `class ns::Event`, `namespace ns`, `typedef` and
  `enum` lines - found by the name's outermost part, a template's without
  its arguments.
- A typedef that is a class by another name - `typedef kept::Id Label;`,
  through a chain of them, in a namespace, or of a template's instantiation
  (`typedef Box<Id, 4> Boxed;`) - is the class itself to a program that names
  it with only the library loaded. One of a pointer, or of a type the library
  does not define, is not bound.
- A global a line given to `gROOT->ProcessLine` declares (`Marker m;`) is the
  session's: its destructor runs as the session ends, as ROOT's does.
- A line given to `gROOT->ProcessLine` reads and writes the variables a macro
  declares outside its functions, so `ProcessLine("bRun = kFALSE;")` - the
  command of a page's button, say - ends a macro's `while (bRun)`. What is
  written becomes the variable's type. The address of a number or a pointer
  an earlier line or a macro declared (`&n`) is where that variable is, so
  `ProcessLine("T->SetBranchAddress(\"event\", &e);")` fills the `e` later lines
  read. The variables of a macro's namespace are not to be had there.
- A macro that `#include`s a header a library was built from translates it
  again - the translator needs its types - and then uses the library's own
  classes and functions, loaded before or after: there is one `Shape`, with
  one set of static members, and what the header only declares the library
  defines.

ACLiC works wherever ROOT takes it: `.L macro.C+`, `.x macro.C+(args)`,
`gROOT->ProcessLine(".x macro.C++")`, `gROOT->LoadMacro("macro.C+")`,
`gSystem->CompileMacro("macro.C", "kc", "libname")` (1 when built), and
`xrdroot root` or `xrdroot run macro.C+`. The library is `macro_C.xrdlib`
beside the macro, or in `gSystem->SetBuildDir(dir, flat)`; it is built - `Info
in <TUnixSystem::ACLiC>: creating shared library ...` - when it is missing,
when the macro, a header it includes or the translator has changed, or with
`++` or option `f`, and loaded unless the option has `c`. A macro the
translator refuses is `Error in <ACLiC>: Compilation failed!`.

### Programs: `main` and GoogleTest

ROOT's stress programs (`test/stressVector.cxx`) and unit tests (each
module's `test/`) are programs, not macros: they have a `main`, or are
GoogleTest files whose `main` is GoogleTest's own. `xrdroot run` starts a
file as the first of these it defines:

1. the function named like the file, called with the arguments in brackets,
   its value printed and exited with, as above;
2. `main(argc, argv)` (or `main()`), with `argv[0]` the file's name without
   its extension and `argv[1:]` whatever follows `--` on the command line; its
   value, modulo 256, is the exit status;
3. the GoogleTest tests it defines, run as `gtest_main` runs them, with the
   arguments after `--` (`--gtest_filter=`, `--gtest_list_tests`,
   `--gtest_also_run_disabled_tests`); the exit status is 0 if and only if no
   test failed;
4. an unnamed macro's block.

A file with none of these is refused, on standard error and with exit status
2, naming what was looked for. ROOT does not run such a file silently either:
`root -b -q library.C` calls `library()`, which Cling reports as an
undeclared identifier. Several files make one program: each is translated
and run in order, in one namespace, and the first file says how the program
starts.

```console
$ xrdroot run stressVector.cxx -- 500           # main(2, {"stressVector", "500"})
$ xrdroot run testTH1.cxx -- --gtest_filter='TH1.*-*Slow*'
$ xrdroot run test_main.cxx helpers.cxx         # one program of two files
$ xrdroot run script.py -- -v                   # sys.argv is the script and -v
```

`#include <gtest/gtest.h>` defines GoogleTest's macros as the translator's
own C++: `TEST`, `TEST_F` with fixtures deriving `::testing::Test`
(`SetUp`, `TearDown`, `SetUpTestSuite` and the older `SetUpTestCase`),
`TEST_P` with `INSTANTIATE_TEST_SUITE_P` over `Values`, `ValuesIn`,
`Range`, `Bool` and `Combine`, and the `EXPECT_` and `ASSERT_` assertions
(`EQ`, `NE`, `LT`, `LE`, `GT`, `GE`, `TRUE`, `FALSE`, the `STR` comparisons,
`FLOAT_EQ` and `DOUBLE_EQ` within four units in the last place, `NEAR`,
`THROW`, `NO_THROW`, `ANY_THROW`, `THAT` with gmock's string and comparison
matchers), with `FAIL()`, `ADD_FAILURE()`, `SUCCEED()`, `GTEST_SKIP()`,
`SCOPED_TRACE` and a `<< message` after any of them. An `EXPECT_` failure is
recorded and the test goes on; an `ASSERT_` one returns from the function,
as GoogleTest's does. The output is GoogleTest's: `[ RUN      ]`,
`[       OK ]`, `[  FAILED  ]`, each failure as `file:line: Failure` with the
values compared. A test that raises — a C++ exception, or xrdroot refusing
something it needs — fails alone, with the exception's message, and the
run goes on. `EXPECT_DEATH`, whose statement is meant to end its process,
skips its test, saying so; the typed tests (`TYPED_TEST`) are refused.

ROOT's `ROOT/TestSupport.hxx` is there too: `ROOT_EXPECT_ERROR`,
`ROOT_EXPECT_WARNING`, `ROOT_EXPECT_INFO`, `ROOT_EXPECT_SYSERROR`, their
`_PARTIAL` forms, `ROOT_EXPECT_NODIAG` and
`ROOT::TestSupport::CheckDiagsRAII`. While one is checking, standard error
is read line by line, and a diagnostic it expects (`Error in <TFile::TFile>:
...`) is taken rather than printed; one missing, or an unexpected warning or
error, fails the test. An exception counts as the one an `EXPECT_THROW`
names only if a C++ `throw` could have made it: a `NameError`, an
`AttributeError` or xrdroot's `UnsupportedFeatureError` never passes for
`std::runtime_error`.

### What the Python looks like

```cpp
void count(int n = 10) {
   TH1F *h = new TH1F("h", "h", 10, 0, 1);
   Float_t px, py;
   for (int i = 0; i < n; i++) {
      gRandom->Rannor(px, py);
      h->Fill(px);
   }
   printf("%d entries, %d halves\n", (int)h->GetEntries(), n / 2);
}
```

```python
from xrdroot.pycint.runtime import *  # noqa: F403


def count(n=10):
    h = ROOT.TH1F('h', 'h', 10, 0, 1)
    px = Cell(0.0, 'float')
    py = Cell(0.0, 'float')
    for i in range(0, n):
        ROOT.gRandom.Rannor(px, py)
        h.Fill(px.value)
    printf('%d entries, %d halves\n', int(h.GetEntries()), idiv(n, 2))
```

Every name the macro did not declare is ROOT's, spelled `ROOT.<name>` and
looked up in `xrdroot.pyroot` when first used (`ROOT.bind(namespace)` points it
anywhere else); `std::vector<double>` is `ROOT.std.vector['double']`. A class of `std`'s is found
without it too, as PyROOT finds one: `ROOT.istringstream(text)`, which
`TTree.ReadStream` reads as `ReadFile` reads a file. The
runtime supplies what C++ has and Python lacks:

| C++ | Python |
| --- | --- |
| `7 / 2`, `-7 % 2` of integers | `idiv(7, 2)`, `imod(-7, 2)` — truncating toward zero; `div`/`mod` where the types are not known |
| `int n = x;`, `float f = x;`, `unsigned u = -1;` | `int(x)`, `f32(x)`, `u32(-1)`: C's conversion on every store |
| `&x`, a variable handed to `double&` or to ROOT's `Rannor(px, py)` | a `Cell`, read and written as `.value` — ROOT's address contract |
| `&a[i]`, pointer arithmetic on a number array | a NumPy view `a[i:]` |
| `double a[3] = {1}`, `TH1F *h[4]` | `array('double', 3, [1])` (NumPy, of the declared width), a list of `None` |
| `printf`, `sprintf(buf, ...)`, `Printf`, `Form`, `Info` | the C formatting, exactly: `%u`, `%x` of negatives, `%ld`, `%c`, `%*d` |
| `std::cout << x << std::setw(6) << std::fixed` | `cout << x << setw(6) << fixed`: iostreams' six significant digits, flags and widths |
| `std::string`, `const char*`, `char buf[64]` | `str`, with `.size()`, `.substr()`, `.find()` and `strlen`, `strcmp`, `atof` rewritten |
| `p == 0`, `if (!h)` for a pointer | `p is None`, `if h is None` |
| `std::sort(v.begin(), v.end(), less)`, `std::swap(a, b)` | `sort_range(v, 0, None, less)`, `a, b = b, a` |
| overloaded functions and constructors | `f__1`, `f__2` and an `Overloaded` choosing by count, then type |
| classes, inheritance (from ROOT's too), operators | Python classes; `operator+` is `__add__`, `~T()` is `_destruct`, called by `delete` |
| `switch`, `do`/`while`, `for`, `continue` | `if`/`elif` chains (a one-pass loop when a case falls through), `range` when the bound cannot change |
| `for (...) { float x = r.Gaus(m, s); h->Fill(x, w); }` | the `n` draws at once, `r.Gaus(m, s, n=count)`, and one `Fill` of the array: the same bins and moments to the last bit, in NumPy's time rather than Python's - for a body of nothing but one draw, floating arithmetic on it and a histogram's `Fill` |
| lambdas, `[x]` and `[&]` | a `def` before the statement; by-value captures bound as defaults, by-reference ones `nonlocal` |

An error as the macro runs is reported at its C++ line — `hsimple.C:42:
ZeroDivisionError: integer division by zero` — through the translation's
source map.

### What is refused

Anything the translator cannot turn into Python that does the same thing it
refuses, by name and at the C++ line, before running any of it:
`tutorials/foo.C:42: pointer arithmetic on a char* is not something this
translator turns into Python`. Among them: `goto`, placement `new` anywhere
but an element of an array (a `TClonesArray`'s slot), variadic templates,
value parameters of class templates, specialisations of class templates,
bit-fields, user-defined literals other than the library's (ROOT 7's
`0.1_normal`, `20_px`, `80_user` and `std::chrono`'s `100us`), assigning one
character of a `std::string` in place, and inline assembly. A program built
against Qt or SYCL - what `#include <QWidget>` or `<sycl/sycl.hpp>` says a
file is - is refused as a program, not a macro.

Some C++ has a Python that does the same only with the runtime's help:

| C++ | Python |
| --- | --- |
| `m(i, j) = v`, `p.X() = v`, `TMatrixDColumn(A, 0) = 1` | `assign_call`, `assign_method`, `assign_into`: an object's `__setcall__`, its `Set<Name>`, or a copy into it |
| `*p = v` of a pointer to an object, or of a type not known | `store_through(p, v)`: into the cell or the object |
| `static int n = f(x);` in a function, method or lambda | a module-level `Static`, initialised the first time its line is reached |
| a local whose destructor does something | the rest of its block in a `try`, whose `finally` runs `_destruct`s in reverse order |
| `template <unsigned N> f(T (&a)[N])` | `N` a keyword argument, `f<3>(a)` giving it, `len(a)` otherwise |
| `while (std::getline(in, s))`, `while (in >> a >> b)` | each value stored, then the stream tested: `stream_after(in, ...)` |
| `new (clones[i]) T(args)` | `construct_at(clones, i, T(args))` - ROOT's `AddAt` |
| `ostream &operator<<(ostream &, const T &)` | a function `cout << t` calls where `t` is a `T`, registered with the runtime for the macro's classes |
| a class's `operator++()`, `operator++(int)`, `operator*` | `_preinc`, `_postinc`, `_deref`, which `++it`, `it++`, `*it` and a range-for call |
| `std::thread`, `std::mutex`, `std::lock_guard`, `std::atomic`, `std::condition_variable` | the runtime's, over Python's `threading`; a guard gives its mutex back as its scope ends |
| `std::chrono::milliseconds(20)`, `high_resolution_clock::now()`, `duration_cast<T>(d)` | `chrono.milliseconds(20)` and the rest: durations that `count()` in their ticks |

`python tools/cint_survey.py ROOT/tutorials` translates every tutorial macro
and counts what translates, what is refused and why, and what (never, one
hopes) crashes; `--min-percent 98` makes it a ratchet that exits 1 below
that, or on any crash. Against ROOT 6.40.04's 910 macros it translates 900,
98.9%, into Python that compiles. Of the ten left, seven are the Qt and SYCL
programs; the other three are a class template with a value parameter
(`df018_customActions.C`), R's `ROOTR_EXPOSED_CLASS` macro, which only
ROOT-R defines (`math/r/Functor.C`), and a string written one character at a
time (`view3ds.C`).

## Measuring tutorial and API parity

The tutorial harness runs ROOT and xrdroot in separate processes and compares
their stdout, files and images. ROOT is an oracle for these developer tools;
it is never imported by the xrdroot runtime. Use the matching ROOT 6.40.04
tutorials and oracle installation:

```console
python -m tools.tutorials run --tutorials rootsrc-6.40/tutorials --jobs 4 \
    --oracle-prefix ~/.local/root-oracle --xrdroot-src "$PWD/src" \
    --python "$PWD/.venv/bin/python" --out /tmp/harness/full
python -m tools.tutorials ratchet /tmp/harness/full/results.json
```

Every previously passing tutorial must still pass, including tutorials missing
from the new results. A timeout fails the ratchet too. With `--rerun-timeouts`,
the ratchet reruns those tutorials one at a time with the original comparison
settings and records the evidence in `timeout-rechecks/`; only a passing rerun
excuses the concurrent timeout. The per-tutorial timeout is capped at 300 seconds,
including ROOT's `longtest` tutorials.

`results.json` keeps each run's own wall time, ROOT's and xrdroot's alike,
because that is a fact of the run and what a timeout is judged on. The reports
rank the slowest 30 tutorials by xrdroot's own wall time: a run's duration
including process startup is kept so speed work can find its tail, and no
ratio against ROOT is formed or committed anywhere, since a ratio moves
whenever either side does. After reviewing a full run:

```console
python -m tools.tutorials baseline /tmp/harness/full/results.json
```

This writes `tools/tutorials/baseline.json` (tutorial path to status). Update it
with the fix that changes it. Partial or uncompared runs cannot replace the
baseline.

The public API inventory measures classes and method names independently of
tutorial execution, grouped by their dictionary's ROOT library:

```console
python -m tools.tutorials api-coverage --oracle-prefix ~/.local/root-oracle \
    --out /tmp/harness/api
python -m tools.tutorials api-coverage --inventory /tmp/harness/api/api-oracle.json \
    --out /tmp/harness/api
```

The oracle exports its registered classes and inherited public methods after
loading the libraries listed by `--libraries` (by default the tutorial engines).
It also enumerates classes declared in ROOT's module headers, including
header-only RNTuple interfaces. Operators are compared with their Python
spellings where available, and inherited constructors and destructors are excluded.
`api-oracle.json` can be reused without ROOT. `api-coverage.json` lists every
class and method as present, refused, or missing; `api-coverage.md` gives counts
by library. Unavailable libraries and dictionary errors remain explicit and
make the command fail. A Python implementation's unconditional refusal is
recognised without constructing an object or calling its methods. Conditional
refusals remain present: structural presence requires separate behavioural
validation against ROOT.

## Compression

Every algorithm ROOT writes with is read here — and written: zlib, lzma, LZ4,
zstd, and the bare-deflate blocks ROOT wrote before 2005 (read only). LZ4 is
decoded and encoded in Python, checksum and all, when nothing else is there,
and by the C codec of the `lz4` extra when it is — about sixty times faster,
with the checksum then checked on the way in, so a damaged block is refused
rather than decoded. zstd uses Python 3.14's own `compression.zstd` where there
is one and the `zstandard` package otherwise, and is the one case where a file
may need something installed.

## Leaf lists with arrays in them

A branch made from a leaf list — `"n/I:px[n]/F:py[n]/F:q2/F"` — writes each
entry's leaves one after another, so where `py` and `q2` are depends on
`n`. Each leaf of such a branch reads the way ROOT reads it, by walking the
entry from its front with the counters it passes; only a counter that comes
after the array it counts, or a string among the leaves, is refused.

## Split collections, and baskets in another file

A `TClonesArray`, or a `std::vector` of a class, split into members is a
branch per member under one branch that holds how many objects each entry
has. Each member reads as a row per entry, one value per object — an array
member as the run of each object's values in turn, and a string, pointer or
object as a list of one per object — and the branch they hang from reads as
a dictionary per entry of those rows, as any split object does:

```python
>>> esd = xrdroot.open_root("alice_ESDs.root")["esdTree"]
>>> esd["Tracks.fITSncls"].array(0, 1)[0][:5]
array([5, 6, 6, 6, 6], dtype=int32)
```

A script's `TClonesArray` of one of ROOT's classes - a `TNamed`, a
`TObjString`, a `TLine` - is written split the same way when `TTree::Branch`
is given a split level of 1 or more, which is its default: its objects'
`TObject` part as `fUniqueID` and `fBits`, each base's members and then the
class's own, a `TString` member as a row of strings. A class whose members
include unsupported objects such as histogram axes needs split level 0.
Split `TLorentzVector` arrays store `fP` as a whole `TVector3` and `fE`
as a separate column. A tree formula can query a stored vector's `Mag()`,
`Mag2()`, `Pt()`, `Perp()`, `Theta()` or `Phi()`. Reading such a branch back into a `TClonesArray`, or a
null pointer to one, makes the objects again.

A branch ROOT was told to write to a file of its own — `TBranch::SetFile`,
which ALICE used for its `ESDfriend` — records that file's name, and its
baskets are read from it, found beside the tree's own file the way a
friend's is.

## Old files

A tree written by ROOT 4 opens like any other. Those files count entries in
doubles and keep their seek points in 32-bit integers, and one small enough
never to have been flushed holds its baskets inside the branch record rather
than out in the file — all of which is read here, so a decade-old Geant4 run
needs no copying forward first. So is the last basket of a tree saved while
it was still being filled, which the branch record keeps after the ones
written out.

Older trees open too, back to the ROOT 2.24 of the H1 files ROOT's
`h1analysis` tutorial reads. A `TTree` of versions 6 to 15 — ROOT 3.02 to
5.08, whose fields changed from release to release — is read the way ROOT
reads it, member by member from the description of `TTree` the file itself
carries; one older than that is read the way `TTree::Streamer` still reads
it by hand, as is the `TBranch` of version 5 under it and the arrays ROOT 2
wrote without a byte count. Only a `TBranch` older than version 5, which kept
no sizes for its baskets, is refused by name.

## Pictures

A `TASImage` — the picture a canvas is saved as, or an image read into ROOT
— streams itself as its name and the PNG it would have saved, and it reads
as an `xrdroot.Image`:

```python
>>> image = xrdroot.open_root("gallery.root")["hsimple.png."]
>>> image.width, image.height, image.array.shape
(696, 472, (472, 696, 4))
>>> image.save("hsimple.png")      # the stored bytes, as they are
>>> image.save("hsimple.jpg")      # the pixels, through matplotlib
```

`.png` is the stored PNG untouched and `.array` is its pixels as RGBA
`uint8`, decoded with nothing but `zlib` and NumPy.

An image ROOT made from numbers — the `galaxy_image` tutorial's NGC 4254 —
is kept as those numbers and the palette that colours them. It reads with
`.values`, the grid top row first, and `.palette`, the stops and the 16-bit
levels at each; `.array` colours it the way libAfterImage does, and is the
same array as ROOT's own `GetArgbArray()` of that image, pixel for pixel.
Its `.png` is those pixels encoded, since the file holds none.

## What it refuses, and why by name

A plausible misreading of physics data is worse than a refusal, so anything
this reader does not understand is named rather than guessed at. A column that
cannot be decoded is listed in `tree.unreadable` with the reason, and raises
with the same sentence if it is asked for:

```python
>>> tree.unreadable
{'vtx': 'Vertex, which is a C++ type this reader does not decode: this '
        "file's streamer information does not describe its layout, and a "
        'file written split would have its members as branches of their own'}
```

What is named that way:

- a class whose layout the file's streamer information does not describe, so
  that reading it whole would be a guess;
- a member of an unsplit object of a kind this reader has no reader for, which
  stops the entry it is in, because an unsplit entry is read from first byte to
  last and there is no length in front of a member to step over it by;
- a `multimap`, whose duplicate keys a `dict` would silently drop, and a map
  keyed by a container or nested inside one;
- a `pair` anywhere but directly under its own container, and a container of
  pairs written pair by pair, neither of which any file this reader has met
  writes (a map written pair by pair, as a `TFormula` writes its parameter
  names, is read);
- a graph of layered y errors asked for `yerr`, because summing the layers
  would be an answer this reader made up;
- a container of numbers in each object of a split `TClonesArray` or vector
  of a class: the entry holds one object's after another's with nothing to
  say where each ends (numbers, strings, pointers and objects there are read);
- a `TBranch` older than version 5, which kept no
  sizes for its baskets.

A class the file describes as having no members at all — `TLimit` is one —
reads as the empty `dict` it honestly is, rather than being refused.

## Errors

`xrdroot.ROOTError` is xrdroot's own `Exception`, the base of everything this
library raises and of no `xrdclient` class, so that a command that reads a local
file never imports the protocol behind a URL. An unreachable URL is the
transport's `xrdclient.errors.XRootDError`, raised where the URL is opened.

| Exception | Means |
| --- | --- |
| `FormatError` | the bytes are not the ROOT format they claim — a truncated download and an HTML error page both look like this |
| `UnsupportedFeatureError` | a valid file using something this reader does not do, named rather than guessed at |


## C++ standard-library runtime

The generic `ostream`, `ostringstream` and `ofstream` facilities and string
helpers are available from `xrdroot.cppstd`. Their interpreter compatibility
paths preserve the same types and shared state. See the
[C++ standard-library component](components/cppstd.md) for its scope and examples.
