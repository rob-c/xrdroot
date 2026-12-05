---
title: "ROOT's pdg_table.txt is read by column position, and keeps less than it shows"
kind: "discovery"
summary: "ROOT's pdg_table.txt is parsed by column position with fscanf, so a misaligned field parses silently as a number; the layout and what ROOT actually keeps are recorded here."
tags: [tdatabasepdg, pdg-table, particles, root-parity]
created: "2026-12-04T17:04:06.785Z"
updated: "2026-12-04T17:04:06.785Z"
---
`etc/pdg_table.txt` in a ROOT installation is read by `TDatabasePDG::ReadPDGTableImpl` with `fscanf`, column by column, and the columns carry no names beyond a comment banner. Reading it wrong is silent: a misaligned field still parses as a number, and the pion simply weighs something else.

```text
pion row:  98 pi+  211  1 100 Meson  3 1.395704e-01 2.528400e-17 -100 -1 -100 -1  -1  2
              |    |   |  |    |    |      |             |          \____ flavour, tracking, N(decay)
              |    |   |  |    |    |      |             +-- width
              |    |   |  |    |    |      +-- mass
              |    |   |  |    |    +-- charge in units of |e|/3
              |    |   |  |    +-- class name
              |    |   |  +-- an unread integer (100)
              |    |   +-- anti: 1 when the particle has an antiparticle
              |    +-- PDG code; a negative code names an antiparticle and the line ends there
              +-- index

decay row:       1  0  9.99877e-01  2  -13  14      ...
                 |  |       |       |   \__ daughter codes, N of them
                 |  |       |       +-- number of daughters
                 |  |       +-- branching ratio
                 |  +-- PYTHIA's matrix-element code
                 +-- channel number
```

## What to do

- `xrdroot` keeps its copy as `src/xrdroot/pyroot/core/pdg_table.tsv`, tab-separated, with the same fields and a header explaining them; read it, do not re-parse ROOT's fixed-width file.
- Keep only what ROOT keeps: spin, isospin, I3 and flavour are parsed into locals ROOT never stores, so `Spin()` is 0 everywhere. `tracking_code` is the second-to-last integer. Stability is `width <= 1e-10`.
- An antiparticle's channels are the charge conjugate of its particle's (`daughter->AntiParticle()` decides whether to negate), and `fAntiParticle` is the particle itself when the anti column is 1, null when it is 0.
