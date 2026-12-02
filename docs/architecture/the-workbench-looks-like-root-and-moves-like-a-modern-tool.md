---
title: "The workbench looks like ROOT and moves like a modern tool"
kind: "architecture"
summary: "The tree workbench's second design: one calm dark-or-light shell, a canvas that keeps ROOT's cues (the statistics box, kBird, ticks inside the frame, LEGO2 and SURF1 by their own names) and adds motion, and a gallery of live thumbnails that offers every 1-D, 2-D and 3-D way of drawing the chosen branches."
tags: [gui, qt, treeviewer, workbench, design, charts, theme]
created: "2026-12-02T16:30:00.000Z"
updated: "2026-12-02T16:30:00.000Z"
---

# The workbench looks like ROOT and moves like a modern tool

The first window ([the workbench is the window a new ROOT user starts
in](the-workbench-is-the-window-a-new-root-user-starts-in.md)) proved the behaviour: a click
plots, a drag cuts or fits, the macro writes itself. This note is its second design, made after
driving that window state by state and looking at every picture it drew. The behaviour stays;
the look, the plot and the ways of drawing change.

## What looking at the first window showed

- **It is a toolkit's default, not a design.** Four docks with float and close buttons, a text
  toolbar, grey on grey. Nothing says where to look first, and before a file is open three empty
  panels surround the welcome page.
- **The plot is not ROOT's and not anyone's.** No statistics box, the title centred above, ticks
  outside the frame, and a grey "before" histogram that dwarfs the selection it is there to
  explain: a cut that keeps 18% leaves the data a blue sliver under a grey mountain.
- **Two expressions have one picture.** `pt:m` is a heat map and nothing else - no lego, no
  surface, no scatter, no profile - its axes are labelled "entries" and "pt:m", and three
  expressions draw nothing.
- **The numbers a newcomer wants are squeezed.** A fit's result is a two-row table with a scroll
  bar; a cut's row shows its name, not what it keeps; the three binning boxes all say "auto".
- **The rows take the best part of the screen.** The table of entries has 40% of the window's
  height by default, and the macro - the thing the window is for - is behind a tab.

## The idea

**ROOT's cues, a modern tool's manners.** Someone who has seen a ROOT plot recognises this one
at once: the statistics box in the top right corner with Entries, Mean and Std Dev; the title as
`TTree::Draw` writes it, `pt:m {pt > 20}`; ticks inside the frame, on all four sides; the axis
title at the far end of its axis; the kBird palette; a lego plot in its box with dotted lines on
the back walls; and every way of drawing named by the option ROOT calls it. Everything around
those cues is what a tool written this decade does: one quiet surface, one accent colour, type
with a hierarchy, pictures that move from one state to the next instead of jumping, and nothing
on screen that is not about the data.

Four rules decide the rest.

1. **The picture is the largest thing, always.** Everything else is a margin around it.
2. **Show, then name.** A way of drawing is offered as a small live picture of *this* data, with
   its plain name and ROOT's option beside it (`Lego  LEGO2`), never as a menu of codes.
3. **Nothing jumps.** A cut typed, a switch flipped, a chart chosen: the bars travel to their new
   heights in a quarter of a second. Motion is how the reader sees *what changed*.
4. **Every pixel answers the mouse.** Hover reads the bin; a drag on a flat plot selects; a drag
   on a plot in space turns it; a double click puts it back.

## The shell

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│ ▣ demo.root › events        [ Plot anything — m   pt:m   sqrt(pt)*cosh(eta)      ⌘K ]    │
│                                                    Undo  Redo  [Save pass] [Export macro]│
├────────────┬──────────────────────────────────────────────────────────┬─────────────────┤
│ BRANCHES   │ X [m ▾]  Y [pt ▾]  Z [— ▾]              (Log y)(Stats)(Before)│ CUTS            │
│ [filter  ] │ ┌──────────────────────────────────────────────────────┐ │ [Try a cut    ] │
│ m   ▂█▃▁   │ │ pt:m {pt > 20}                       ┌─────────────┐ │ │ passes 3,632 of │
│ f64        │ │                                      │ pt:m        │ │ │ 20,000 · 18.2%  │
│ pt  █▅▂▁   │ │            the canvas                │ Entries 3632│ │ │ ┌─────────────┐ │
│ f64        │ │                                      │ Mean x 4.022│ │ │ │ pt > 20  (●)│ │
│ eta ▁▅█▅▁  │ │                                      └─────────────┘ │ │ │ ▬▬▬───────  │ │
│ f64        │ │                                                      │ │ │ 3,632 · 18% │ │
│ nj  █▆▃▁   │ └──────────────────────────────────────────────────────┘ │ └─────────────┘ │
│ i32        │ [▦ Heat map][⠿ Scatter][▫ Boxes][◍ Contours][▟ Lego][◭ Surface][┼ Profile]│ FIT             │
│            ├──────────────────────────────────────────────────────────┤ [Gaussian+expo▾]│
│            │ ROOT macro   Rows   Steps   Messages                      │ mean   4.997    │
│            │ void analysis(const char *file = …                        │ sigma  0.292    │
├────────────┴──────────────────────────────────────────────────────────┴─────────────────┤
│ demo.root · events · 20,000 entries · 3,632 pass (18.2%) ▬▬──────          ⌘K plot  E export │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

- **One window, no docks.** A header, three columns divided by splitters (branches 268 px, the
  canvas, the inspector 332 px), a footer. A column is hidden from the View menu or by dragging
  its splitter shut, and the widths are remembered. Nothing floats, nothing has a close button.
- **Header (56 px).** The file and the tree as a breadcrumb (the tree is a menu when the file
  has several; the file is a menu of the open files, with Open… and Recent). In the middle the
  **plot-anything box**: an expression as `TTree::Draw` takes it, completed from branch names
  and `TMath::`, focused by ⌘K / Ctrl+K. On the right Undo, Redo, Save pass, and the one filled
  button of the window, **Export ROOT macro**. The menu bar keeps every action for the keyboard.
- **Branches (left).** One row per branch: its name, its type as a small chip (`float64`,
  `int32`, `float32[]`), and a **sparkline** - its distribution in 28 bins, from at most the
  first 20,000 entries, drawn when the row first scrolls into view. Click plots the branch
  alone; Shift-click adds it as the next axis; a row drags onto the X, Y or Z well. Directories
  and other trees of the file are sections above their branches; histograms and graphs stored in
  the file are listed under "Objects" and open as before. The filter narrows as it is typed.
- **Axis wells and pills (above the canvas).** X, Y and Z are combo boxes over the branches,
  "—" for none; they and the plot-anything box are two views of one expression (`z:y:x`). Three
  pills on the right: *Log y* (*Log z* when the height is the count), *Stats*, *Before*.
- **The gallery (below the canvas).** One card per way of drawing the current number of
  expressions, each a 112×70 thumbnail of the current selection drawn that way, redrawn when the
  selection changes. The chosen card is outlined in the accent. A card's tooltip is the line of
  ROOT that draws it: `tree->Draw("pt:m", cut, "LEGO2")`.
- **The drawer (below the gallery, 190 px, resizable, collapsible).** Tabs with an underline for
  the chosen one: **ROOT macro** first and shown by default, then Rows, Steps, Messages (with a
  count when unseen).
- **Inspector (right).** Three sections under small capital headings.
  - *Cuts*: the try-a-cut box and its one-line answer (green `passes 3,632 of 20,000 · 18.2%
    ⏎ to keep`, or the refusal in red). Each kept cut is a **card**: the expression in the
    monospaced face, a switch, a remove button; under it a thin bar of what it keeps of what
    reached it, and `3,632 pass` on the left, `keeps 18.2% · 18.2% of all` on the right. Cards
    drag to reorder; the context menu keeps Edit, Rename and "show all the other cuts" (N−1).
  - *Fit*: the model and a filled Fit button; the result as a card of name and value rows, the
    values right-aligned in the monospaced face, with their errors.
  - *Studies*: Side bands, Subtract, Compare as three buttons; each opens its few choices in
    place and shows its result as the same kind of card. Compare's grid of small plots takes
    the drawer's place while it is shown.
- **Footer (30 px).** The status sentence, a thin bar of the share that passes, and three key
  hints.
- **The welcome page** is the canvas card alone, centred, with the two side columns hidden: the
  product's name, "Open a ROOT file…", "Open the demo file", the recent files, and the three
  lines of how it works. Dropping a file anywhere opens it.

### The tokens

One table of colours, used by the style sheet and by the canvas painter alike, in two themes
that follow the system's and can be forced from View → Theme.

| token | dark | light | used for |
|---|---|---|---|
| `bg` | `#0C0E13` | `#F4F6FA` | the window behind the canvas |
| `panel` | `#12151C` | `#FFFFFF` | header, side columns, drawer, footer |
| `card` | `#181C26` | `#F7F8FB` | inputs, buttons, cut and result cards, the statistics box |
| `canvas` | `#0F1219` | `#FFFFFF` | the plot's own surface |
| `line` | `#262C3A` | `#DDE2EA` | every border and divider, the dotted grid |
| `text` | `#E8ECF4` | `#161A22` | |
| `mute` | `#8A94A8` | `#5F6B7E` | secondary text, tick labels |
| `faint` | `#586176` | `#9AA4B5` | the frame, ticks, hints |
| `accent` | `#4C8DFF` | `#1F5FE0` | the data, the selection, the chosen thing, the one filled button |
| `fit` | `#FF5468` | `#D81E3F` | fitted curves and their rows in the statistics box (ROOT's red) |
| `good` / `warn` | `#39D98A` / `#FFB547` | `#168A53` / `#A86400` | a cut that parses; a side band |

Corners are 12 px on the canvas card, 10 on cards, 8 on inputs and buttons; spacing is in steps
of 4 (4, 8, 12, 16). The text is the system's own face at 13 px, section headings 11 px bold in
capitals with 1.2 px tracking, numbers and code in the system's monospaced face at 12 px. Qt's
style sheets read `#AARRGGBB`, not `#RRGGBBAA`, so a translucent tint is written `rgba(…)`.

The palette for anything coloured by a value is **kBird**, ROOT's default since 6.0, from its
nine published stops; an empty bin is not drawn, as ROOT leaves it.

## The ways of drawing

The number of expressions decides what is offered; the first of each row is the default.

| expressions | plain name | ROOT option | drawn from |
|---|---|---|---|
| 1 | Histogram | `HIST` | bars |
| 1 | Points | `E1` | bars, as markers with error bars |
| 2 | Heat map | `COLZ` | cells, kBird, a colour bar |
| 2 | Scatter | `SCAT` | a sample of the entries |
| 2 | Boxes | `BOX` | cells, a square per bin, its area the content |
| 2 | Contours | `CONT` | cells, level lines coloured by kBird |
| 2 | Lego | `LEGO2` | cells, a column per bin coloured by its height |
| 2 | Surface | `SURF1` | cells, a mesh through the bin centres coloured by height |
| 2 | Profile | `PROF` | the mean of *y* in bins of *x*, with its error |
| 3 | 3-D scatter | `P` | a sample of the entries, in a box |
| 3 | 3-D colour | `PCOL` | the same, coloured by the third expression |

The chosen option belongs to the plot as its expression does: it is undone and redone, kept in
the session, named in the step list (`pt:m drawn as LEGO2`), and the macro carries the line that
draws it in ROOT as a comment beside the booking it replays.

A binned 2-D picture ranges over the middle 99.4% of each expression by default, so that one
far entry does not flatten the rest into a corner; the range boxes override it.

### The canvas

Common to every picture: the card's surface, the title top left in bold with the cut after it
in braces and muted; the frame one pixel in `faint`; major ticks 6 px inside the frame on the
bottom and left and 4 px on the top and right; a dotted grid in `line` at the major ticks; tick
labels in `mute`; the horizontal axis's title right-aligned under the right-hand end of the
axis and the vertical one's rotated at its top end, as ROOT places them; the **statistics box**
top right - a card with the expression as its heading and name and value rows (Entries, Mean,
Std Dev; per axis for more than one expression), a fit's parameters following in `fit` red.

- **Histogram**: the step outline 1.6 px in the accent over a vertical gradient of it (47% at
  the top of the frame to 5% at the bottom). With a cut live and *Before* on, the uncut
  distribution is a dashed outline in `mute` **scaled to the same area**, so the comparison is
  of shape and the selection keeps the whole height of the frame; a legend in the frame's top
  left names the lines (`after cuts`, `before, same area`, `fit`). A fitted curve is 2 px in
  `fit` over a 6 px glow of the same at a quarter strength. Study windows and side bands stay
  shaded ranges in `good` and `warn`.
- **Points**: a 2.4 px disc per bin with its error bar; empty bins are not drawn.
- **Heat map**: cells painted without antialiasing so that neighbours share an edge; the colour
  bar is 12 px wide to the right of the frame with its own ticks.
- **Scatter**: at most 9,000 entries, 1.5 px discs in the accent at 37% opacity, so density
  reads as brightness. The statistics box says when it is a sample.
- **Boxes**: a centred rectangle per bin whose area is proportional to the content.
- **Contours**: eight levels between the least and the greatest bin, each a kBird line.
- **Lego and Surface**: the box ROOT draws - the floor, the two walls behind the data with
  dotted lines at the height ticks, the height's scale on the vertical edge to the viewer's
  left, the two expressions' scales along the floor's front edges. Columns have a lit top and
  two shaded sides (the top's colour darkened by 35% and 70%), hairline edges; the surface is
  the mesh through the bin centres. Colour follows height through kBird with a 0.6 power, so
  that low structure is not all one blue. 30×30 bins for a lego, 34×34 for a surface.
- **Profile**: the mean and its error as Points are drawn, the vertical axis titled
  "mean of *y*" and ranged over what the means cover.
- **3-D scatter and colour**: at most 5,000 entries in the same box; a disc is larger and more
  opaque the nearer it is to the viewer, which is what makes the cloud read as space.

### Motion and the mouse

- **Morphing.** When the picture's kind and binning are unchanged, bin contents travel from
  the old values to the new over 260 ms on an ease-out cubic; anything else is drawn at once.
  The share bar in the footer and the bars on the cut cards travel the same way.
- **Turning.** A drag on a lego, a surface or a 3-D scatter turns it: 0.45° of azimuth per
  pixel across, 0.35° of elevation per pixel down, elevation held between 4° and 86°. The view
  starts at ROOT's own θ = 30°, φ = 30°. A double click puts it back. The angles are shown
  small in the card's bottom left with the hint. Turning must hold 30 frames a second on a
  30×30 lego; a face that cannot draws fewer bins while the button is down.
- **Reading.** Over a histogram a hairline follows the mouse and a chip beside it says the bin:
  `4.95 – 5.05   412 ± 20.3`. Over a heat map the chip names the cell. Elsewhere nothing.
- **Selecting.** A drag across a histogram shades a range with a line at each end, and a
  **floating bar** appears inside the frame above it: Cut to this range · Fit a peak · Side
  bands · Zoom · ✕. A drag on a heat map, a scatter or boxes selects a rectangle, and the bar
  offers "Cut to this box" (both conditions) and Zoom. A plain click clears the selection, as
  Escape does.
- **Thumbnails** are the same painter told to leave out scales, titles and the box, with half
  the bins; they are redrawn after the main picture, one per turn of the event loop, so that
  choosing a branch is never held up by seven small pictures.

## Layers

Nothing here changes the split: [the workbench](the-workbench-is-the-window-a-new-root-user-starts-in.md)
decides what is on the plot, a face decides how it is painted.

- **`gui/bench/plotdata.py`** (done with this note) gains `ChartKind`, `Points`, `Profile`, and
  on `PlotData` the fields `chart`, `points`, `profile`, `z_label`, `stats` and `cut`.
- **`gui/bench/charts.py`**: the table above as data - `Chart(option, name, expressions)`,
  `CHARTS`, `charts_for(count)`, `default_chart(count)`.
- **`gui/bench/workbench.py`**: `axes` (the shown expressions, x first), `plot_axes(x, y="",
  z="", record=False)`, `chart` and `set_chart(option)` (a gesture: undone, recorded, kept in
  the session), `preview(option)` (the current selection as that chart at half the bins: no
  step, no notification, nothing remembered), `sparkline(branch)` (28 counts, cached),
  `select_box` and a `cut_to_selection` that writes both conditions, and `show` filling
  `points`, `profile`, `stats` and `cut` as the chart asks. Three expressions are plotted, not
  refused.
- **`gui/bench/view3d.py`**: the turning as plain maths - a `View(theta, phi)` that projects
  points of the unit box to the plane and gives their depth, names the two walls behind the
  data and the faces of a column turned to the viewer, and orders columns, mesh quads and
  points from the farthest to the nearest. No toolkit; tested with numbers.
- **`gui/bench/theme.py`**: the tokens as two frozen tables, `kbird(t)`, and nothing of Qt.
- **`gui/qtbench/theme.py`**: the style sheet built from the tokens, and which theme the system
  is in.
- **`gui/qtbench/plot.py`** and beside it one module per family of picture (`plot1d`, `plot2d`,
  `plot3d`, `plotparts` for the frame, ticks, statistics box and chips): the same `PlotWidget`
  and its callbacks, painting every `ChartKind` in the tokens, with `on_turn`, `on_box`,
  morphing, and `thumbnail(plot, width, height)`.
- **`gui/qtbench/`** the shell: `window`, `header`, `branches`, `gallery`, `inspector`, `drawer`
  replace the docks of the first window. `gui/browser` (TBrowser's own window) is not touched.

The browser face (`--web`) takes the same tokens and chart table afterwards.

## Phases

1. **The data**: charts, three expressions, points and profiles, the chart as a gesture, the
   sparkline and the preview, the box selection, the turning maths, the tokens.
2. **The canvas**: every way of drawing, in both themes, with morphing, turning, reading and
   the two selections, and thumbnails. Runs beside phase 1: it needs only `plotdata.py`.
3. **The shell**: the window above over phases 1 and 2, the welcome page, the keys, the
   settings; `docs/root.md`'s "Start here" rewritten for it.
4. **After**: `TTree::StartViewer` opens it; a worker thread for trees too large to redraw as
   they are typed at; the browser face restyled from the same tokens.
