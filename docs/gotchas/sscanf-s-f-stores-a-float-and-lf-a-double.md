---
title: "sscanf's %f stores a float and %lf a double, and the difference shows in the printed value"
kind: "gotcha"
summary: "C's %f writes a 32-bit float through the pointer, so a scanned mass is rounded to 24 bits before any arithmetic; xrdroot's sscanf used to store a double for both, which changed the last digits of what a ROOT macro printed."
tags: [sscanf, cformat, pycppstd, float, root-parity]
created: "2026-12-04T20:44:00.000Z"
updated: "2026-12-04T20:44:00.000Z"
---

`sscanf(line, "%14f", &mass)` writes a **float**: C's conversion is defined by the format, not
by the variable's declared type, and `%lf` is the one that writes a `double`. A translated
macro that scans into a `Float_t` and prints the arithmetic on it therefore matches ROOT only
if the value is rounded to 24 bits at the scan.

ROOT's own `evegen/evegen_001_MonteCarlo.C` is where this shows: the PDG table's mass is read
with `%14f` into a `Float_t`, the database's own mass is assigned to another `Float_t`, and the
difference of the two is printed with `%E`. With both values narrowed, `80.398f - 80.377f` is
`2.100372E-02`; with the scan left as a `double` it is `2.100110E-02`, and the tutorial's stdout
differs from ROOT's on that line alone.

## What to do

- Keep the narrowing in `pycppstd.cformat`: a real conversion without `l` or `L` stores what a
  `float` holds (`struct.unpack("f", struct.pack("f", x))`, `inf` on overflow), and `%lf`/`%Lf`
  store the `double`.
- When a printed number differs from ROOT's in its fifth figure, check how it was scanned
  before suspecting the arithmetic: the width of the conversion is part of the value.
