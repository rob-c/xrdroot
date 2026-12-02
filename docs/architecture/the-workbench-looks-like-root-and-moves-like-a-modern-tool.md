---
title: "The workbench looks like ROOT and moves like a modern tool"
kind: "architecture"
summary: "The tree workbench's second design: a ROOT pad on white paper in a quiet native window - the statistics box with its shadow, minor ticks, kBird, LEGO2 and SURF1 by name - with a gallery of live 1-D, 2-D and 3-D pictures, as many dragged regions as a side-band study needs, and a Fit panel that is a function explorer."
tags: [gui, qt, treeviewer, workbench, design, charts, fit, sideband]
created: "2026-12-02T16:30:00.000Z"
updated: "2026-12-02T19:00:00.000Z"
---

# The workbench looks like ROOT and moves like a modern tool

The first window ([the workbench is the window a new ROOT user starts
in](the-workbench-is-the-window-a-new-root-user-starts-in.md)) proved the behaviour: a click
plots, a drag cuts or fits, the macro writes itself. This note is its second design, made after
driving that window state by state and looking at every picture it drew. The behaviour stays;
the look, the plot, the ways of drawing, the selection and the fitting change.

## What looking at the first window showed

- **It is a toolkit's default, not a design.** Four docks with float and close buttons, a text
  toolbar, grey on grey. Nothing says where to look first, and before a file is open three empty
  panels surround the welcome page.
- **The plot is not ROOT's and not anyone's.** No statistics box, ticks outside the frame, and
  a grey "before" histogram that dwarfs the selection it is there to explain: a cut that keeps
  18% leaves the data a blue sliver under a grey mountain.
- **Two expressions have one picture.** `pt:m` is a heat map and nothing else - no lego, no
  surface, no scatter, no profile - its axes are labelled "entries" and "pt:m", and three
  expressions draw nothing.
- **One range at a time.** A side-band study needs a band below the peak and a band above it;
  the plot holds one drag, so the bands are typed into boxes or guessed by the program.
- **Fitting is a menu of six names.** Nothing shows what a function looks like on this data
  before it is chosen, and nothing is fitted by pointing at the peak.
- **The rows take the best part of the screen**, and on a tree of ten million entries read over
  the network the table never arrives: it reads every passing row to count them.

A first sketch of this design was dark, rounded and glowing, and its first reader called it a
crypto website. He was right: none of it said *physics*. What follows is the second sketch.

## The idea

**A ROOT pad on paper, in a quiet window.** Someone who has seen a ROOT plot recognises this
one at once, because it is one: white paper, a black frame, major and minor ticks inside it, the
title centred above as `TTree::Draw` writes it (`mass {time > 0.5}`), the axis title at the far
end of its axis, the statistics box in the top right corner with its drop shadow and its
Entries, Mean and Std Dev, a fit's `χ² / ndf` and parameters added to that box in red as
`gStyle->SetOptFit` adds them, the fitted curve in kRed, the histogram filled with ROOT's
colour 38, kBird for anything coloured by a value, a lego in its box with dotted lines on the
back walls. Every way of drawing and every function is named as ROOT names it (`LEGO2`,
`gaus(0)+pol1(3)`), beside a plain word for it.

What is modern is the manners, not the paint: nothing to type before the first picture; every
choice shown as a small picture of *this* data before it is made; several things selected at
once; the picture answering the mouse everywhere; and bars that travel to their new heights
when a cut changes, so that the eye sees what the cut did.

Five rules decide the rest.

1. **The pad is the largest thing, always**, and it is paper: white whatever the system's theme.
2. **Show, then name.** A chart, a function: each is offered as a thumbnail of the current data
   drawn or fitted that way, with its plain name and ROOT's.
3. **Point at it.** A peak is fitted by clicking it, a band is made by dragging it, a band is
   moved by its edge. Boxes for numbers exist, and are never the only way.
4. **As many as the physics needs.** One region is a cut or a fit range; two are side bands; the
   plot holds any number.
5. **Nothing jumps and nothing glows.** Motion is short and only where it explains a change; the
   window's own colours are greys and one ROOT blue.

## The shell

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│ data.root › dataNTuple   Draw [ mass                                  ]                  │
│                                              [Undo][Redo][Save pass…][Export ROOT macro…]│
├────────────┬──────────────────────────────────────────────────────┬─────────────────────┤
│ Branches   │ X [mass ▾] Y [— ▾] Z [— ▾]   ☐Log y ☐Grid ☑Stats ☑Before cuts │ Cuts                │
│ [Filter  ] │ ┌──────────────────────────────────────────────────┐ │ [try a cut…       ] │
│ time  ▂█▃▁ │ │                     mass                         │ │ ☑ time > 0.5  Remove│
│ float32    │ │      [5203 – 5318 ×]        [5424 – 5551 ×]      │ │ ▬▬▬▬▬▬▬▬▬───        │
│ mass  ▁▁█▁ │ │ ┌────▒▒▒▒▒▒▒▒▒────────────────▒▒▒▒▒▒▒▒──────────┐│ │                     │
│ float32    │ │ │    ▒▒▒▒▒▒▒▒▒     █     ┌─────▒▒─mass──────┐    ││ │ Fit    over 2 regions│
│ sigmat ▃█▂ │ │ │    ▒▒▒▒▒▒▒▒▒    ███    │ Entries   54,755 │    ││ │ A peak stands on    │
│ float32    │ │ │    ▒▒▒▒▒▒▒▒▒    ███    │ χ²/ndf  102 / 57 │    ││ │ [a line          ▾] │
│ …          │ │ │ ▁▁▁▒▒▒▒▒▒▒▒▒▁▁▁█████▁▁▁│ Slope   -0.0018  │    ││ │ ┌────┐┌────┐┌────┐  │
│            │ │ └────────────────────────└─────────────────┘────┘│ │ │gaus││land││cbal│  │
│            │ └──────────────────────────────────────────────────┘ │ │ └────┘└────┘└────┘  │
│            │ 2 regions · 18,187 entries   Keep only these · Cut these │ │ ┌────┐┌────┐┌────┐  │
│            │   out · Keep what lies between · Fit the background · Clear │ │ │b-w ││expo││pol0│  │
│            │ [Histogram · HIST] [Points · E1]                      │ │ └────┘└────┘└────┘  │
│            │ ROOT macro │ Entries │ Steps │ Messages               │ │ [your own formula ] │
│            │ void analysis(const char *file = …                    │ │ Exponential  …      │
├────────────┴──────────────────────────────────────────────────────┴─────────────────────┤
│ data.root · dataNTuple · 54,755 entries · 54,755 pass (100.0%) ▬▬▬▬▬▬                    │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

- **One window, no docks.** A header, three columns divided by splitters (branches 250 px, the
  pad, the inspector 372 px), a footer. A column is hidden from the View menu or by dragging
  its splitter shut, and the widths are remembered. Nothing floats, nothing has a close button.
- **Header (48 px).** The file and the tree as a breadcrumb (each a menu when there are
  several; the file's has Open… and Recent). Then **Draw** and the expression as `TTree::Draw`
  takes it, completed from branch names and `TMath::`, focused by ⌘K / Ctrl+K. On the right
  Undo, Redo, Save pass…, and the window's one filled button, **Export ROOT macro…**. The menu
  bar keeps every action for the keyboard.
- **Branches (left).** One row per branch: its name, its type beneath it in small monospaced
  grey (`float32`, `int32`, `float32[]`), and a **sparkline** - its distribution in 28 bins,
  from at most the first 20,000 entries, drawn as the pad draws a histogram, when the row first
  scrolls into view. Click draws the branch alone; Shift-click adds it as the next axis; a row
  drags onto the X, Y or Z box. Directories and other trees of the file are sections above
  their branches; histograms and graphs stored in the file are listed under "Objects" and open
  as before. The filter narrows as it is typed.
- **Axis boxes and switches (above the pad).** X, Y and Z are combo boxes over the branches,
  "—" for none; they and Draw are two views of one expression (`z:y:x`). Four check boxes on
  the right: *Log y* (*Log z* when the height is the count), *Grid*, *Stats*, *Before cuts*.
- **The region line (under the pad, only while there are regions)**: see Regions.
- **The gallery (under that).** One card per way of drawing the current number of expressions,
  each a 108×66 thumbnail of the current selection drawn that way on white, redrawn when the
  selection changes. The chosen card has the blue outline. A card's tooltip is the line of ROOT
  that draws it: `tree->Draw("time:mass", cut, "LEGO2")`.
- **The drawer (bottom, 176 px, resizable, collapsible).** Tabs: **ROOT macro** first and shown
  by default, then Entries, Steps, Messages (with a count when unseen). The Entries table reads
  only the rows it shows and counts the passing entries from the cut's own answer, never by
  reading them.
- **Inspector (right, scrolling).** *Cuts*: the try-a-cut box and its one-line answer (green
  `passes 3,632 of 20,000 (18.2%) · Return keeps it`, or the refusal in red); each kept cut a
  white card with a check box, the expression in the monospaced face, Remove, a thin bar of
  what it keeps of what reaches it, and `3,632 pass · keeps 18.2% of what reaches it · 18.2%
  of all`. Cards drag to reorder; the context menu keeps Edit, Rename and "show all the other
  cuts" (N−1). *Fit*: the function explorer, below. Subtract and Compare are in the Study menu
  and show their results where a fit's are shown; Compare's grid takes the drawer's place.
- **Footer (28 px).** The status sentence and a thin bar of the share that passes.
- **The welcome page** is the pad alone with the two side columns hidden: the product's name,
  "Open a ROOT file…", "Open the demo file", the recent files, and the three lines of how it
  works. Dropping a file anywhere opens it.

### The colours

One table, used by the style sheet and the painter alike. There is one theme: paper. The
window is drawn in Qt's Fusion style over this palette, so that it is the same on every system
and a dark system theme does not leak into it.

| token | value | used for |
|---|---|---|
| `bg` | `#E6E7EA` | the window behind the pad |
| `panel` | `#F4F4F5` | header, side columns, footer |
| `card` | `#FFFFFF` | inputs, buttons, cut and result cards |
| `canvas` | `#FFFFFF` | the pad |
| `ink` | `#000000` | the frame, ticks, tick labels, titles, the statistics box |
| `line` | `#C6C9CF` | borders and dividers of the window |
| `text` / `mute` / `faint` | `#14161A` / `#565C67` / `#8C929C` | the window's text; hints; the dotted grid |
| `accent` | `#1F4FA3` | the chosen thing, links, the one filled button |
| `data` | `#1A2F8F` | a histogram's outline, scatter dots |
| `fill` | `#7D99D1` | a histogram's fill at 47% (ROOT's colour 38) |
| `fit` | `#E3120B` | fitted curves and their rows in the statistics box (kRed) |
| `region` | `#B86E00` | a dragged region: its edges, its label's border, its fill at 12% |
| `good` | `#1B8A4B` | a cut that parses |

Corners are 4 px on controls and cards and square on the pad. The window's text is the system's
face at 13 px, headings 13 px bold in sentence case, code and numbers in the monospaced face at
12 px. Everything on the pad is Helvetica (Helvetica Neue, Helvetica, Arial - ROOT's font 42):
tick labels 12 px, axis titles 13 px, the title 15 px. Qt's style sheets read `#AARRGGBB`, not
`#RRGGBBAA`, so a translucent tint is written `rgba(…)`.

Anything coloured by a value uses **kBird**, ROOT's default palette since 6.0, from its nine
published stops; an empty bin is not drawn, as ROOT leaves it.

## The ways of drawing

The number of expressions decides what is offered; the first of each row is the default.

| expressions | plain name | ROOT option | drawn from |
|---|---|---|---|
| 1 | Histogram | `HIST` | bars |
| 1 | Points | `E1` | bars, as markers with error bars |
| 2 | Heat map | `COLZ` | cells, kBird, the palette axis |
| 2 | Scatter | `SCAT` | a sample of the entries |
| 2 | Boxes | `BOX` | cells, an outlined square per bin, its area the content |
| 2 | Contours | `CONT` | cells, level lines coloured by kBird |
| 2 | Lego | `LEGO2` | cells, a column per bin coloured by its height |
| 2 | Surface | `SURF1` | cells, a mesh through the bin centres coloured by height |
| 2 | Profile | `PROF` | the mean of *y* in bins of *x*, with its error |
| 3 | 3-D scatter | `P` | a sample of the entries, in a box |
| 3 | 3-D colour | `PCOL` | the same, coloured by the third expression |

The chosen option belongs to the plot as its expression does: it is undone and redone, kept in
the session, named in the step list (`time:mass drawn as LEGO2`), and the macro carries the
line that draws it in ROOT as a comment beside the booking it replays.

A binned 2-D picture ranges over the middle 99.4% of each expression by default, so that one
far entry does not flatten the rest into a corner; zooming and the range boxes override it.

### The pad

Common to every flat picture: white paper with a one-pixel grey edge; the title centred above
in 15 px; the frame one pixel in ink; major ticks 9 px and four minor ticks between them at
4 px, inside the frame on the bottom and left; no grid unless *Grid* is on (then dotted, at the
major ticks); the horizontal axis's title right-aligned under the right-hand end of the axis and
the vertical one's rotated at its top end, as ROOT places them; the **statistics box** in the
frame's top right corner - white, a one-pixel black border, a 3 px shadow below and to the
right, the expression centred as its heading over a rule, then name and value rows (Entries,
Mean, Std Dev; per axis for more than one expression), a fit's `χ² / ndf` and parameters
following in red with their errors. A hint in small grey along the pad's bottom edge says what
the mouse does here.

- **Histogram**: the outline 1.3 px in `data` over a flat fill of `fill`. With a cut live and
  *Before cuts* on, the uncut distribution is a dashed grey outline **scaled to the same
  area**, so the comparison is of shape and the selection keeps the whole height of the frame.
  A fitted curve is 2 px in `fit`; a function being tried (hovered in the explorer) is the same
  dashed at 1.4 px.
- **Points**: a 2 px black disc per bin with its error bar; empty bins are not drawn.
- **Heat map**: cells painted without antialiasing so that neighbours share an edge; the palette
  axis is 22 px wide to the right of the frame, framed in black, with its own ticks.
- **Scatter**: at most 9,000 entries, 1.2 px discs in `data` at 43% opacity, so density reads
  as darkness. The statistics box says when it is a sample.
- **Boxes**: a centred black-outlined rectangle per bin whose area is proportional to the
  content.
- **Contours**: eight levels between the least and the greatest bin, each a kBird line.
- **Lego and Surface**: the box ROOT draws - the floor and the two walls behind the data in
  black line on white, dotted lines on the walls at the height ticks, the height's scale on the
  vertical edge to the viewer's left, the two expressions' scales along the floor's front edges.
  Columns have a top in the palette's colour and two sides darkened by 25% and 50%, with black
  hairline edges; the surface is the mesh through the bin centres. Colour follows height
  through kBird with a 0.6 power, so that low structure is not all one blue. 30×30 bins for a
  lego, 34×34 for a surface. The view starts at ROOT's θ = 30°, φ = 30°.
- **Profile**: the mean and its error as Points are drawn, the vertical axis titled
  "mean of *y*" and ranged over what the means cover.
- **3-D scatter and colour**: at most 5,000 entries in the same box; a disc is larger and more
  opaque the nearer it is to the viewer, which is what makes the cloud read as space.

### Motion and the mouse

- **Morphing.** When the picture's kind and binning are unchanged, bin contents travel from the
  old values to the new over 240 ms on an ease-out cubic; anything else is drawn at once.
- **Turning.** A drag on a lego, a surface or a 3-D scatter turns it: 0.45° of azimuth per
  pixel across, 0.35° of elevation per pixel down, elevation held between 4° and 86°. A double
  click puts it back. Turning must hold 30 frames a second on a 30×30 lego; a face that cannot
  draws fewer bins while the button is down.
- **Reading.** Over a histogram a note follows the mouse - black on ROOT's pale yellow
  (`#FFFFE1`) with a black border - saying the bin: `5364 – 5368:  6,747 ± 82.1`. Over a heat
  map it names the cell.
- **Zooming.** The region line's Zoom shows the regions' span with 15% of margin each side; a
  double click on a flat picture shows everything again. On a heat map, a scatter or boxes a
  drag selects a rectangle, with the same line under the pad offering "Keep only this" (both
  conditions), "Cut this out" and Zoom.
- **Thumbnails** are the same painter told to leave out scales, titles and the box, with half
  the bins; they are redrawn after the main picture, one per turn of the event loop, so that
  choosing a branch is never held up by small pictures.

## Regions

A drag across a histogram marks a **region**: a band shaded in `region` at 12% between two
vertical lines, with a small white label above the frame saying its ends (`5203 – 5318`) and a
× that removes it. Another drag marks another; there is no limit and no mode. Regions are kept
sorted, and one dragged over another joins it.

- An **edge** within 5 px of the mouse shows the resize cursor and drags; the label follows.
- A click inside a region **chooses** it (heavier lines); Backspace or Delete removes the chosen
  one; Escape removes all.
- The label's numbers are editable in place for an exact value.
- While there are regions, **the region line** under the pad says what they hold and what can
  be done with all of them at once:

  `2 regions · 18,187 entries in them   Keep only these · Cut these out · Keep what lies
  between · Fit the background in them · Zoom · Clear`

  - *Keep only these* keeps one cut, the regions joined with `||`:
    `(5203 <= mass && mass < 5318) || (5424 <= mass && mass < 5551)`.
  - *Cut these out* keeps its negation.
  - *Keep what lies between* (two or more) keeps the gaps: the signal window of two side bands.
  - *Fit the background in them* chooses, in the explorer, the smooth function last used
    (an exponential at first) fitted to the bins inside the regions only.
- **Every fit is over the regions** when there are any, and over what is shown when there are
  none. A curve fitted in regions is drawn solid inside them and **dashed across the gaps**:
  the dashes under a peak are the background the side bands predict there.
- With two or more regions and a smooth function fitted, the result card adds, for each gap,
  the side-band estimate: `Between 5318 and 5424: observed 36,285 · background 7,932 ± 59 ·
  signal 28,353 ± 200` - the background the fitted function's integral over the gap, its error
  propagated from the fit's covariance, the signal's error that and the observed count's.
  This replaces the first window's Side band tab: the study is what two regions and a function
  already are. Subtract uses the same regions for another branch.

Regions belong to the plot like its expression: undone and redone, kept in the session, and
written into the macro's side-band and fit steps as their ranges.

## The function explorer

The Fit section of the inspector is ROOT's Fit Panel turned inside out: instead of choosing a
function and then finding out, **every function is already fitted** to what is shown (or to the
regions, or to the peak that was clicked), and each is a tile.

- **The tiles**, three to a row: Gaussian `gaus`, Landau `landau`, Crystal Ball `crystalball`,
  Breit-Wigner `breitwigner`; Exponential `expo`, Constant `pol0`, Line `pol1`, Parabola
  `pol2`, Cubic `pol3`; Spline `TSpline3`. A tile is a 96×44 thumbnail of the data with that function's fit over
  it in red, its plain name, and its `χ²/ndf` (or "does not fit"); the best of them has a ★.
  The tooltip is ROOT's line: `h->Fit("gaus(0)+pol1(3)")`.
- **Hovering a tile** draws its curve dashed on the pad; **clicking** keeps it: the curve
  becomes solid, its `χ² / ndf` and parameters go into the statistics box, and the result card
  under the tiles lists them with errors under ROOT's own parameter names (Constant, Mean,
  Sigma; MPV; Slope; p0…), then "Entries in the peak" for a peak.
- **"A peak stands on"** chooses what a peak tile adds beneath the peak: no background, a line
  (the default), an exponential, a parabola. The formula box under the tiles shows the result
  as ROOT writes it (`gaus(0)+pol1(3)`) and takes **any formula of TF1's** instead
  (`[0]*exp(-x/[1]) + [2]`), which becomes a tile of its own for as long as it is there.
- **The spline tile** is the smooth line a spreadsheet draws through a chart's points, made
  with ROOT's own spline and made a fit. The curve is a `TSpline3` through knots whose
  positions stand evenly among the bins being fitted and whose **heights are the fit's
  parameters** - a linear problem, solved exactly and at once - so it has a `χ²/ndf` like any
  other tile. A slider beside "A spline has" sets how many knots: 3 at the left is a gentle
  trend, 12 is the default, and the right-hand end is "through every bin", the spreadsheet's
  line exactly, which has no degrees of freedom left and says "through the points" where the
  others say `χ²/ndf`. Moving the slider refits as it moves. A kept spline shows its knots as
  small open circles on the curve (ROOT's `P`), "Knots 14" in the statistics box, and the
  knots with their errors in the result card. Knots stand only inside the regions when there
  are regions, so across the gap between two side bands the spline is a prediction like any
  other smooth function's, and gives the same side-band estimate. A switch in the tile's
  context menu makes it quintic (`TSpline5`). The macro replays it as
  `TSpline3 spline("spline", x, y, n); spline.Draw("same");` with the fitted knots written out,
  which ROOT draws as the same curve because the coefficients are ROOT's own.
- **Clicking the data** - a click on or under the histogram's line, not a drag - opens a short
  menu at the mouse: "A Gaussian peak here", "A Landau peak here", "A Crystal Ball peak here",
  "A Breit-Wigner peak here"; "An exponential through everything shown", "A line", "A
  parabola", "A smooth spline through everything shown"; "Mark this peak as a region". A peak "here" is fitted over a window found from
  the data: the highest bin near the click, its full width at half maximum, and 2.6 of those
  widths either side.
- **The kept fit follows the data.** When a cut is typed, switched or removed, the tiles and the
  kept fit are fitted again and the curve morphs with the bars; the result card's numbers
  change as the cut is typed.
- The tiles are fitted after the picture is drawn, cheapest first, and a fit that takes more
  than a quarter of a second is abandoned as "does not fit" rather than holding the window.

The fits are the engine's (`xrdroot.fit` on Minuit2, ROOT's χ² with empty bins' errors as the
viewer already treats them), seeded as the viewer seeds a peak on a background; a kept fit is a
recorded step, replayed by the macro as `h->Fit("…", "", "", low, high)` or, over several
regions, as a function that rejects the points between them.

## Trees too large to redraw at a keystroke

Measured over the network on a public ATLAS file (1.58 GB, 9.8 million entries, 81 branches):
the file opens in 1.2 s, and then a branch takes 8 to 36 s to draw and a cut 5 s to try.
Correct, and unusable as it stands.

- The first picture of a branch is drawn from **the first baskets that arrive** and refined as
  more do, with the share read so far shown in the footer's bar and in the statistics box
  (`Entries 1,200,000 of 9,796,409 …`); the thumbnails and sparklines are drawn from that
  first slice and not refined.
- Reading happens **off the window's thread**; a gesture that makes a read pointless cancels it.
- What has been read is **kept**: a branch's values for the session (within a memory budget),
  so that a second cut on it costs nothing to read.
- The Entries table reads the rows it shows.

## Layers

Nothing here changes the split: [the workbench](the-workbench-is-the-window-a-new-root-user-starts-in.md)
decides what is on the plot, a face decides how it is painted.

- **`gui/bench/plotdata.py`** has `ChartKind`, `Points`, `Profile`, and on `PlotData` the fields
  `chart`, `points`, `profile`, `z_label`, `stats` and `cut`; a `Curve` gains the ranges it was
  fitted in and whether it is a preview, and a `Band` the style `region`.
- **`gui/bench/charts.py`**: the table of ways of drawing as data.
- **`pyroot/core/splines.py`** gains `TSpline3` beside the `TSpline5` it has: ROOT's cubic,
  `BuildCoeff` transcribed term for term with its end conditions (`b1`, `e1`, `b2`, `e2` and the
  default), `Eval`, `Derivative`, `GetKnot`, `GetCoeff`, `SaveAs`, drawn by a canvas. Its
  arithmetic is plain code beneath `pyroot`, so that the workbench's fit uses the same one.
- **`gui/bench/functions.py`**: the explorer's functions as data - plain name, ROOT's name,
  peak or smooth, ROOT's parameter names - and the formula of a peak on a background.
- **`gui/bench/workbench.py`**: `axes`, `plot_axes`, `chart` / `set_chart`, `preview(option)`,
  `sparkline(branch)`; `regions` with `add_region`, `move_region`, `remove_region`,
  `clear_regions`, `keep_regions(how)` for the three cuts; `explore()` (every function fitted to
  the current regions or range: name, formula, χ², ndf, parameters, curve - nothing recorded),
  `fit(function)` over the regions (recorded; its result carries the side-band estimate of each
  gap), `fit_at(x, function)` for a clicked peak, and the box selection of a flat 2-D picture.
- **`gui/bench/view3d.py`**: the turning as plain maths - projection, depth, the walls behind
  the data, the faces turned to the viewer, back-to-front orders.
- **`gui/bench/theme.py`**: the colours above as one frozen table, and `kbird(t)`. No Qt.
- **`gui/qtbench/plot.py`** and a module per family of picture (`plot1d`, `plot2d`, `plot3d`,
  `plotparts`): the same `PlotWidget` painting every `ChartKind` as a ROOT pad, with regions
  (`on_regions`, edges, labels, keys), `on_data_click`, `on_turn`, `on_box`, morphing, and
  `thumbnail(plot, width, height)`.
- **`gui/qtbench/`** the shell: `window`, `header`, `branches`, `gallery`, `regionline`,
  `inspector`, `explorer`, `drawer` replace the docks of the first window. `gui/browser`
  (TBrowser's own window) is not touched.

## Phases

1. **The data**: charts, three expressions, points and profiles, the chart as a gesture, the
   sparkline and the preview, the box selection.
2. **The pad**: every way of drawing as a ROOT pad, regions, the click on the data, morphing,
   turning, reading, thumbnails; the colours and the turning maths. Runs beside phase 1.
3. **Regions and the explorer in the workbench**: the regions as state and as cuts, every
   function fitted over them by the engine, the side-band estimate, the clicked peak, the
   macro's steps; `TSpline3`, and the spline fitted through its knots. After phase 1.
4. **The shell**: the window above over phases 1 to 3, the welcome page, the keys, the
   settings; `docs/root.md`'s "Start here" rewritten for it.
5. **Large trees**: the first slice, the worker, the cache, the Entries table that reads what
   it shows.
6. **After**: `TTree::StartViewer` opens it; the browser face restyled from the same table.
