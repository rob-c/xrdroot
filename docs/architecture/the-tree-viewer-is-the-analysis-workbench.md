---
title: "The tree viewer is the analysis workbench: every gesture is a step a ROOT macro replays"
kind: "architecture"
summary: "TTreeViewer becomes the default place for cut studies, peak fits and side-band extraction: an ordered list of switchable named cuts, studies that record what they did as plain-data steps, the pass saved as a tree, and one export that writes a ROOT macro replaying the whole session."
tags: [ttree, viewer, design, cuts, sideband, peak, fit, export, macro, dash]
created: "2026-12-01T19:00:00.000Z"
updated: "2026-12-01T19:00:00.000Z"
---
The viewer already answers four studies (peak fit, side band, distributions, cut flow;
see *the viewer's four studies compose the engine's verbs*). This design makes it the
place an analyst *starts*: cuts are built up and switched on and off while watching what
they do, peaks and side bands are fitted on what the cuts leave, and when the selection is
right, one export writes a ROOT macro that re-does all of it mechanically, and saves the
entries that pass.

The principle is unchanged: the viewer owns no reading, cutting, drawing or fitting. What
is new is that **every study records itself as a step**, plain data in
`xrdroot.viewsession`, and the export is a function of the steps alone.

## 1. Cuts: an ordered, switchable list

| Name | Meaning |
| --- | --- |
| `viewer.cuts` | `list[NamedCut]`, in the order kept; each `NamedCut(name, expression, enabled=True)` |
| `viewer.scratch` | the expression being tried, not yet kept (the cut box) |
| `viewer.cut` (property) | **the selection everything answers to**: the enabled named cuts and the scratch, joined by `viewsession.join` |
| `viewer.cut = "x"` | sets the scratch (so the old one-cut usage keeps working) |
| `viewer.named_cuts` (property) | `{name: expression}` of the enabled cuts, read-only (the old attribute's meaning) |
| `add_cut(name, expression=None)` | keep a cut by name (the scratch, when `expression` is None) and clear the scratch; a name already kept is replaced in place |
| `enable(name, on=True)`, `remove(name)`, `move(name, index)` | edit the list |
| `n_minus_one(name, expression, **binning)` | `expression` drawn under every enabled cut *except* `name`: the plot that says where that cut belongs |

`join(parts)` drops empty parts; one part is returned exactly as written (no parentheses),
several are each parenthesised and joined with ` && `. So after `add_cut("tight", "n > 50")`
`viewer.cut == "n > 50"`, as before.

## 2. Studies record steps

Every plot and study takes the live selection unless `cut=` is given, uses **explicit
binning** (`bins`, `low`, `high`; when not given, the binning `TTree::Draw` chose, read back
from the histogram's axis), and appends one step to `viewer.session.steps`. A step holds the
full selection string it was made under, so a replay never depends on later edits to the
cut list. `record=False` on any study skips the recording (the browser face uses it for
previews).

| Gesture | Step | Answer |
| --- | --- | --- |
| `plot(expr)` | `PlotStep` | `DrawnHistogram` |
| `fit(expr, model, fit_range=)` | `PeakStep` (also the fitted parameters, errors, chi2, ndf) | `PeakFit` (adds `summary()`: mean, sigma, yield for a gaus-family model, chi2/ndf) |
| `sideband(expr, window, sidebands=, model=)` | `SidebandStep` (also observed, expected) | `Sideband` |
| `subtract(target, expr, window, sidebands=, model=)` | `SubtractStep` (also the scale) | `Subtracted(signal_region, sideband_region, scale, histogram)` |
| `compare(columns=, cut=, baseline="")` | none (looking, not a result) | `dict[str, Comparison(before, after, distance)]`, most-sculpted first |
| `save_pass(path, columns=, cut=, failed=False)` | `SaveStep` | the path written |

**Side bands.** `window` is `(low, high)` or a cut string naming two numbers (unchanged).
`sidebands` is `None`, meaning everything in the span outside the window (today's
behaviour), or a list of `(low, high)` regions. The background is fitted to a graph of the
side bins only, as today; `expected` is the fitted background's integral over the window
divided by the bin width; `signal = observed - expected`.

**Side-band subtraction.** `subtract` histograms another branch, `target`, in the signal
window and in the side bands under the same selection, with the same binning for both, and
returns `signal_region - scale * sideband_region`, where `scale` is the fitted background's
integral over the window divided by its integral over the side bands. That is the
background-subtracted distribution of `target`.

**Comparisons.** `before` is the distribution under `baseline` (default: no cut), `after`
under the live selection (or `cut`), both on the binning of `before`. `distance` is the
largest difference of the two normalised cumulative distributions (a Kolmogorov distance on
bins), 0 for an empty side. Jagged and string columns stay out, as in `distributions`.

**Saving the pass.** `save_pass` writes the entries the selection keeps (or, with
`failed=True`, the ones it removes) to a new ROOT file as a tree of the source tree's name,
through the engine's own copying (`xrdroot.merging`), never pyroot. `columns` narrows it.

## 3. The session

`viewer.session` is a `viewsession.Session(file, tree, cuts, steps)`. `file` and `tree` are
the source's path and tree name (empty when unknown, for example an in-memory tree).
`Session.to_json()` / `Session.from_json(text)` round-trip it exactly;
`viewer.save_session(path)` writes it, and `TTreeViewer.open_session(path)` opens the file
and tree named in it and restores the cuts and the steps (without re-running them).

## 4. The export: one macro that replays the session

`viewer.export_c(path, output="")` calls `viewmacro.write_macro(session, path, output)`.
The macro is plain C++ that real ROOT 6.40 and `xrdroot run` both execute, entry function
named after the file's stem (`cuts.C` defines `cuts()`), with
`(const char *file = "<session.file>", const char *tree = "<session.tree>", const char *output = "<stem>_out.root")`.
It:

1. opens the input, finds the tree, refuses with `Error(...)` and returns when it is missing;
2. opens `output` with `"recreate"` *before* anything is booked, so everything lands there;
3. replays the cut flow over the enabled cuts, cumulatively: prints one line per cut
   (`printf("cut %-20s passed %lld failed %lld\n", ...)`) and fills the `cut_results` tree
   (`cut/C`, `passed/L`, `failed/L`), exactly as `cutflow.write_c` does today;
4. writes the pass: `t->CopyTree(<all enabled cuts>)`, as a tree of the source tree's name;
   one more `CopyTree` per `SaveStep` with its own selection (and its `columns` through
   `SetBranchStatus`, its `failed` as `!(selection)`), each under `<tree>_<k>`;
5. replays each step in order, each under its own recorded selection and binning, naming
   histograms `h<k>_<sanitised expression>`:
   - `PlotStep`: `t->Draw("expr>>name(n,lo,hi)", sel, "goff")`;
   - `PeakStep`: the same, then `h->Fit("model", "<option> Q", "", lo, hi)`, then one
     `printf` per parameter (`"peak %s p%d = %.6g +- %.6g\n"`) and chi2/ndf; the values the
     viewer found are written beside it as a comment;
   - `SidebandStep`: the histogram, a `TGraphErrors` of the side bins (centres, counts,
     sqrt(counts)) fitted with the model (`"Q"`), `expected = f->Integral(lo, hi) / width`,
     `observed = t->GetEntries(sel && window)`, printed as
     `"sideband %s observed %.6g expected %.6g signal %.6g\n"`;
   - `SubtractStep`: the target drawn under `sel && window` and `sel && sidebands`, the
     scale from the fitted background as above, `Add(sideband, -scale)`, printed scale;
6. writes every booked object and closes the output.

Every C string the macro embeds is escaped for C (`"` and `\`). The existing
`Cascade.export_c` keeps its behaviour and signature.

## 5. The face (after the engine lands)

`xrdroot view FILE [TREE] [--port N]` serves the workbench. The page has a plot pane (an
expression box; box-select on the plot sets a fit range or a side-band window), a cut list
(add from the cut box, switch on and off, remove, reorder) with the cut-flow bars beside it,
a study panel (peak fit with a model choice, side band with window and side bands from the
plot, subtraction of another branch, results as a table), a comparison panel (small
multiples of before and after, most sculpted first), and an export bar (download the macro,
save the pass, save the session). Dash stays optional: the extra `gui = ["dash>=2.14"]` is
declared in `pyproject.toml`, and the refusal names it.

## Files

| File | Owner |
| --- | --- |
| `src/xrdroot/viewsession.py` | the steps, `join`, JSON (interface written first, stubs) |
| `src/xrdroot/treeview.py` | the viewer: cut list, recording, studies, compare, save, sessions |
| `src/xrdroot/viewmacro.py` | `write_macro(session, path, output="") -> str` |
| `src/xrdroot/gui/treeviewer.py`, `src/xrdroot/cli/view.py` | the face and the command |
