<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/hero-dark.svg">
  <img src="docs/assets/readme/hero-light.svg" alt="xrdroot: CERN ROOT's analysis toolkit, rebuilt in Python on NumPy. Beside it, a dimuon mass spectrum from 5 million CMS Open Data events, with the omega, phi, J/psi, psi(2S), Upsilon and Z peaks labelled.">
</picture>

Particle physics keeps its data, its statistics and thirty years of analysis
code in [ROOT](https://root.cern), a large C++ framework. **xrdroot does ROOT's
work in Python**: it reads and writes the files, makes the fits, sets the limits,
draws the canvases, and runs existing PyROOT scripts and C++ macros. ROOT is
never installed.

    pip install git+https://github.com/rob-c/xrdroot

[Same numbers](#the-same-numbers) ·
[Your C++ macro, vectorised](#your-c-macro-vectorised) ·
[xrdroot or ROOT?](#xrdroot-or-root) ·
[What Python gains](#what-python-gains) ·
[How much works](#how-much-of-root-works) ·
[What comes next](#what-comes-next) ·
[30 billion tokens](#what-30-billion-tokens-built) ·
[Documentation](docs/root.md)

## The same numbers

Change one import and a PyROOT script runs on xrdroot:

```python
import xrdroot.pyroot as ROOT            # was: import ROOT

x = ROOT.RooRealVar("x", "x", -10, 10)
m = ROOT.RooRealVar("m", "m", 1, -10, 10)
s = ROOT.RooRealVar("s", "s", 1, 0.1, 10)
model = ROOT.RooGaussian("g", "g", x, m, s)
model.fitTo(model.generate({x}, 10000))
```

The random events, the likelihood and the minimiser all follow ROOT's, so the
answers do too. One script, run on both:

| | ROOT 6.40.04 | xrdroot |
|---|---|---|
| RooFit mean | `1.0066473703554468` | `1.0066473703554468` |
| RooFit mean, error | `0.009973600247382697` | `0.009973600247382697` |
| RooFit width | `0.9973601795406735` | `0.9973601795406735` |
| `gRandom->Rndm()`, after 10,000 Gaussian draws | `0.9045800643507391` | `0.9045800643507391` |
| `TMath::KolmogorovProb(0.9)` | `0.39273070795172355` | `0.39273070795172355` |
| `TH1::Fit("gaus")` mean | `0.011009104280`**`704144`** | `0.011009104280`**`146724`** |
| `TH1::Fit("gaus")` width | `0.9985106011529`**`911`** | `0.9985106011529`**`777`** |
| `TH1::Fit("gaus")` χ² | `60.281110417199`**`365`** | `60.281110417199`**`216`** |

The histogram fit agrees to eleven digits or better, where two runs of a minimiser
stop in very slightly different places. The gap is far below the fit's own error.

The pictures follow as well. These are ROOT's own macros, run unmodified:

![Six ROOT tutorial macros drawn by ROOT 6.40 and by xrdroot, side by side: a Feynman diagram, a 3-D tornado, a ratio plot with confidence bands, a RooFit surface, polar graphs and the charmonium spectrum](docs/assets/readme/gallery.png)

We picked six that come out well. They are close rather than identical: look at
the marker sizes and the missing titles on the polar graphs. Coloured 3-D
surfaces and map projections do not match ROOT yet.

## Your C++ macro, vectorised

xrdroot translates C++ into Python you can read, and turns event loops into
array operations where it recognises one it can convert. This macro:

```cpp
void m2() {
   TH1F h("h", "lifetime;t [ns];events", 50, 0, 10);
   TRandom3 rng(42);
   for (int i = 0; i < 1000; ++i) h.Fill(rng.Exp(2.2));
   std::cout << "mean " << h.GetMean() << std::endl;
}
```

becomes this, shown by `xrdroot run --python m2.C`:

```python
def m2():
    h = ROOT.TH1F('h', 'lifetime;t [ns];events', 50, 0, 10)
    rng = ROOT.TRandom3(42)
    count_1 = len(range(0, 1000))
    h.Fill(rng.Exp(2.2, n=count_1))
    cout << 'mean ' << h.GetMean() << endl
```

The loop has gone, and both ROOT and xrdroot print `mean 2.13912`. Whole
programs work too, including `main()` and GoogleTest suites, and
`xrdroot root -l` gives you a C++ prompt.

## xrdroot or ROOT?

| | xrdroot | ROOT |
|---|---|---|
| Install | `pip install` into any environment, Python 3.10 or later | A matched binary build from conda, a package manager or source |
| Size on disk | 148 MB, with every required dependency | 2.3 GB for the conda-forge environment, 868 MB of it ROOT itself |
| C++ macros | Translated to readable Python; no compiler | Compiled just in time by cling |
| Columns come back as | NumPy arrays, or pandas, Polars, Arrow or Awkward | C++ objects, or NumPy through RDataFrame |
| Use one part alone | Eighteen separate packages | One framework |
| Reading the source | Python throughout, strictly typed | C++, with Python bindings |
| When it cannot do something | Refuses by name and says why | Does it: this is the reference |

**Stay with ROOT** for large compiled event loops, an experiment's own C++
libraries, GPU work, or anything this project does not cover yet. ROOT is faster
at compiled loops, more complete, and has decades of use behind it. We have not
published a speed comparison. `import xrdroot` is light, but
`import xrdroot.pyroot` takes about as long to load as `import ROOT`.

**Reach for xrdroot** on a laptop, in a notebook, in CI, in a container, in
teaching, or in any Python project that needs ROOT's files or methods and not
ROOT's build.

## What Python gains

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/bridge-dark.svg">
  <img src="docs/assets/readme/bridge-light.svg" alt="On the left, what physics has: ROOT files, PyROOT scripts, C++ macros, grid storage and ROOT's conventions. They pass through xrdroot to what Python has: NumPy, pandas, Polars, Arrow, Awkward, hist, mplhep, matplotlib, plotly, bokeh, PyTorch and TensorFlow.">
</picture>

Python already has excellent physics libraries. [uproot](https://github.com/scikit-hep/uproot5)
reads and writes ROOT files, and [Awkward](https://github.com/scikit-hep/awkward),
[hist](https://github.com/scikit-hep/hist),
[iminuit](https://github.com/scikit-hep/iminuit) and
[pyhf](https://github.com/scikit-hep/pyhf) are the standard tools for their jobs.
xrdroot hands data to several of them. What it adds is the rest of ROOT, with ROOT's
behaviour: PyROOT scripts and C++ macros that run, RooFit and RooStats, TMVA,
RDataFrame, TSpectrum, TFoam, geometry and the canvas.

### From a URL to an answer

Remote files are read a basket at a time, so you pay for the entries you ask for
and not the whole file. The spectrum in the banner came from this pattern, over
the network from CERN:

```python
import xrdroot

url = ("root://eospublic.cern.ch//eos/opendata/cms/derived-data/"
       "AOD2NanoAODOutreachTool/Run2012BC_DoubleMuParked_Muons.root")
with xrdroot.open_root(url) as f:                          # or https://, s3://, a path
    for batch in f["Events"].iterate(["nMuon", "Muon_pt"], step=250_000):
        analyse(batch)                                     # arrays, not objects
```

Files convert to and from the rest of your stack:

```python
with xrdroot.create("out.root") as f:
    f["Events"] = {"pt": pt, "eta": eta}                   # arrays, or a DataFrame

with xrdroot.open_root("out.root") as f:
    frame = f["Events"].arrays(["pt", "eta"], library="pd")  # or "ak", "pa", "pl"
    f["h_pt"].to_hist()                                    # a hist.Hist
    f["h_pt"].plot()                                       # matplotlib, plotly or bokeh
```

ROOT's declarative analysis runs lazily, in one pass, over NumPy batches:

```python
df = xrdroot.RDataFrame("Events", "out.root")
central = df.Filter("pt > 20 && abs(eta) < 2.4", "acceptance").Define("pz", "pt * sinh(eta)")
h = central.Histo1D(("pz", "p_{z};p_{z} [GeV]", 100, -200, 200), "pz")
h.GetValue().plot(); print(central.Report().GetValue())
```

### Physics methods for everyone else

Much of what ROOT holds was never only about particles. xrdroot is built from
eighteen engines, each with its own repository, tests and documentation. None
needs ROOT, and none imports xrdroot.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/engines-dark.svg">
  <img src="docs/assets/readme/engines-light.svg" alt="The eighteen engines by group. Data: pyrootfile, pyrdf, pyhist, pyfitslite. Numbers: pyrandom, pymaths, pyformula, pyfoam. Inference: pyminuit, pyfit, pyroofit, pytmva. Pictures: pycanvas, pymultiplot, pydatabrowse, pygeom. And more: pyspectrum, pycxx.">
</picture>

| If you need to… | Take |
|---|---|
| find peaks on a background in any spectrum, or deconvolve one | [pyspectrum](https://github.com/rob-c/pyspectrum) |
| draw samples from an awkward density in several dimensions | [pyfoam](https://github.com/rob-c/pyfoam) |
| get asymmetric errors from a fit, with MINOS | [pyminuit](https://github.com/rob-c/pyminuit) |
| build a likelihood from parts and set a limit with it | [pyroofit](https://github.com/rob-c/pyroofit) |
| run C++ from Python with no compiler | [pycxx](https://github.com/rob-c/pycxx) |
| reproduce ROOT's random streams bit for bit | [pyrandom](https://github.com/rob-c/pyrandom) |

## How much of ROOT works

We measure this with ROOT's own test suite, and publish what fails.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/parity-dark.svg">
  <img src="docs/assets/readme/parity-light.svg" alt="Share of ROOT 6.40's tests that pass on xrdroot: roottest 75%, gtest 43%, pyunittests 83%, module tests 46%, stress programs 24%, tutorials 70%.">
</picture>

<details>
<summary>The figures as a table</summary>

| Kind | Passes | Fails, differs or times out | Refused as unsupported | Not run, or not comparable | Total |
|---|---:|---:|---:|---:|---:|
| roottest | 1,631 | 378 | 154 | 10 | 2,173 |
| gtest | 150 | 141 | 59 | 0 | 350 |
| pyunittests | 107 | 20 | 1 | 1 | 129 |
| module tests | 50 | 2 | 57 | 0 | 109 |
| `test/` | 14 | 6 | 39 | 0 | 59 |
| tutorials | 803 | 8 | 0 | 334 | 1,145 |

From the committed baselines of 23 December 2026:
[`tools/rootsuite/baseline.json`](tools/rootsuite/baseline.json) and
[`tools/tutorials/baseline.json`](tools/tutorials/baseline.json)
(over 110 further commits have landed on `main` since those baselines were recorded
and will raise these counts at the next full ratchet).

</details>

- **1,952 of 2,820 suite tests pass, or 69%** (plus **803 of 811 comparable tutorials, or 99%**;
  six of the eight baseline tutorial DIFFs are already fixed on `main`). A pass that is later
  lost fails the ratchet, so the number only moves deliberately.
- **A tutorial passes when what it prints and the files it writes match ROOT's.**
  Most tutorials draw a canvas and never save it, and those pictures are not
  compared. Some, such as `earth.C`, pass and still draw wrongly.
- **A refusal is a sentence, not a guess.** Where xrdroot will not decode a column
  or run a feature it says which and why, because a plausible misreading of
  physics data is worse than an error.

### What is covered

| Area | What you get |
|---|---|
| Files & I/O | `TTree`, RNTuple, `RFile` (Pythonised), histograms, graphs, directories, `TXMLFile` / `TBufferXML` / `TBufferJSON`, schema-evolution rules and version-aware whole-object reading, ROOT's compression algorithms, whole-object `hadd` merging, `rootcp` and friends |
| Histograms & Efficiencies | `TH1`–`TH3`, profiles, `THnSparse`, `TH2Poly`, `TKDTreeBinning`, and `TEfficiency` (all six frequentist & Bayesian interval formulas plus shortest Beta interval and bit-word settings), with ROOT's bookkeeping and comparison tests |
| Fitting & Maths | `TH1::Fit` and `TGraph::Fit` with ROOT's options, Minuit & Minuit2 (`MIGRAD`, `HESSE`, `MINOS`), Fumili, `TMath` / `ROOT::Math` special functions, `KahanSum`, `TFoam`, `TSpectrum`, `TUnfold`, UNU.RAN |
| Statistics | RooFit (including HS3 workspaces and fit-plan caching), RooStats, HistFactory |
| Analysis | RDataFrame with ROOT's C++ expressions, progress bars and remote mirrors, in one process or several |
| Learning | TMVA; trees into PyTorch and TensorFlow |
| Geometry | `TGeo` solids, `TGeoUnit`/`TGeant4Unit`, GDML import/export, navigation, and `TGeoChecker` / `CheckOverlaps` surface-sampling overlap detection |
| Reflection & C++ | `pycxx`/`pycint` C++ macro and program translator, `TClassEdit` C++ type-name parsing, `TClass` compiler-declared special members, `ROOT::Experimental::RResult`/`RError`, `Error`/`SysError` handler routing, `rootmap` loading |
| Drawing | ROOT's canvas and TLatex with ROOT's 29-face font kit and FreeType `Press` 5-shade rasteriser (`latex5.C` / `tmathtext.C` parity), or matplotlib, plotly and bokeh |
| Exploring | `xrdroot view`, a window for looking at trees that writes the macro for you (needs PySide6) |

[`docs/root.md`](docs/root.md) covers each in detail, including what is refused.

## What comes next

The committed baselines and recent suite runs show the remaining major blocks of
work, in rough order of leverage:

1. **Baseline ratchet & housekeeping** — run a full `tools.rootsuite` and
   `tools.tutorials` pass on `main` to lock in the ~111 commits landed since the
   23 December baselines (schema evolution, `TClassEdit`, `TGeoChecker`,
   `TEfficiency`, `TXMLFile`, `RResult`, `RFile`, FreeType `Press`, `pycxx`
   v2.11.23, `pyroofit` v2.3.8, `pygeom` v1.3.0).
2. **Schema evolution & `TTree` / `TTreeFormula` / `TTreeProxy` edge cases** —
   remaining `roottest/root/io` (`evolution`, `datamodelevolution`, `newstl`,
   `vararyobj`), `roottest/root/tree` (`addresses`, `branches`, `fastcloning`,
   `cache`, `chain`, `friend`), `treeformula`, and `treeproxy` tests.
3. **`cppyy` / PyROOT bindings & `roottest/root/meta`** — remaining
   `pyunittest/bindings/pyroot` (`cppyy`, `pythonizations`) and `meta` /
   `cling/dict` (`autoloading`, `alignment`, `dictSelection`, `genreflex`,
   `fwdDecls`) failures.
4. **RNTuple & RDataFrame internals** — remaining `gtest/tree/ntuple`
   (evolution shapes, bulk reading, casts, emulated classes, checksums,
   cluster/endianness internals) and `gtest/tree/dataframe` edge cases.
5. **Standalone compiled C++ test suites (`pycxx` / `pycint`)** — lift the
   remaining translator refusals blocking `other/math/*`, `other/tmva/*` and
   `test/*` stress programs.
6. **RooFit / TMVA / Hist gtests & timeouts** — close remaining
   `gtest/roofit/roofitcore`, `gtest/tmva`, `gtest/hist` and
   `roottest/root/multicore` gaps, and optimise the remaining `TIMEOUT` tests
   below the 300 s limit.
7. **Remaining graphics & interactive rendering parity** — wireframe `surf`
   shading for `rs401d_FeldmanCousins.py`, RCanvas parity for `df105.py`, and
   further 3-D / web-canvas fidelity.

[`AGENTS.md`](AGENTS.md) keeps the live engineering queue and gate commands.

## What 30 billion tokens built

xrdroot was written largely by AI coding agents, directed by its author, with
ROOT itself as the examiner.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/tokens-dark.svg">
  <img src="docs/assets/readme/tokens-light.svg" alt="About 30 billion tokens left 3,815 commits, 296 thousand lines of library, 204 thousand in the engines and 288 thousand lines of tests. Of the 27.4 billion in surviving logs, 26.7 billion were context read again from cache, 654 million new input and 45 million written. Passing ROOT suite tests rose from 857 on 13 November to 1,952 on 23 December 2026.">
</picture>

**What the number means.** Thirty billion is the author's estimate for the whole
project. The logs that survive, from November 2026 on, hold 27.4 billion. About
97% of those are agents re-reading context they had already seen; the models
wrote 45 million.

**Why you can check the result.** Nobody should trust this much generated code on
its word, so the project is arranged to be tested by something that did not write
it:

- **ROOT is the oracle.** Output, files and saved images are compared with a real
  ROOT 6.40.04, and many tests read files that ROOT itself wrote.
- **23,964 tests** run in CI on Linux, Python 3.10 to 3.13, and on macOS. Line and branch
  coverage must be 100%.
- **Every function has a ceiling** on its complexity and size, the whole package
  passes `mypy --strict`, and each component's imports are checked against a
  declared graph.

## Command line

    xrdroot ls -t root://eos.example.org//store/events.root   # what is in a file
    xrdroot run macro.C                                       # run a C++ macro
    xrdroot root -l                                           # ROOT's C++ prompt
    xrdroot view data.root                                    # explore a tree in a window
    xrdroot hadd all.root run*.root                           # merge files
    xrdroot diff before.root after.root && echo same          # compare two files

## Install

    pip install git+https://github.com/rob-c/xrdroot

NumPy, the [xrdclient](https://github.com/rob-c/xrdclient) transport and the
engines come with it. Everything else is optional, and xrdroot names the package
to install when you ask for something that needs one. Useful extras are `plot`,
`plotly`, `bokeh`, `hep`, `geom`, `tmva`, `lz4` and `zstd`. For the windows,
`pip install PySide6`.

## Where this sits

    xrdclient    the XRootD protocol, files, copies, authentication
      └─ xrdroot        ROOT's files and ROOT's analysis           (this package)
           └─ xrdml     trees to tensors, a URL to a training loop
                └─ xrddatasets   open data converted to ROOT, and the site that serves it

## Contributing

    pip install -e ".[dev,zstd]"
    pytest -q -n 4

[`AGENTS.md`](AGENTS.md) has the goal, the layout, the gates and the queue of
what remains. The figures on this page are drawn by `python tools/readme_graphics.py`
from the committed baselines and from
[`tools/readme_facts.json`](tools/readme_facts.json).

This project spells it **maths**, never *math*, and the rest in British English;
ROOT's own names keep their spelling. The full rule:
[Spell it maths, never math](docs/rules/spell-it-maths-never-math-and-everything-else-british.md).

## Licence and credits

LGPL-3.0-or-later. See [COPYING](COPYING) and [LICENSE](LICENSE).

xrdroot is an independent project, not affiliated with or endorsed by CERN or the
ROOT team, whose design, tests and tutorials it is measured against. Test fixtures
under `tests/data` include files from [go-hep](https://github.com/go-hep/hep),
under the licence kept beside them. The banner uses CMS Open Data.
