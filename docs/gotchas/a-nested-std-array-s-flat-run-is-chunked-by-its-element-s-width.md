---
title: "A nested std::array's flat run is chunked by its element's width"
kind: "gotcha"
summary: "A std::array nested in another takes its flat run chunked by the element's width - push_back of a number on a container of containers builds vector(n), zeros."
tags: [std-array, conversion, reader, containers]
created: "2026-12-05T23:13:47.097Z"
updated: "2026-12-05T23:13:47.097Z"
---
Filling a `std::array` member from a flat run of values must chunk by the width the element's own type declares: `push_back` of the number 3 on an array of arrays would otherwise make an element of three zeros, the C++ `vector<int>(3)` constructor.

## What happens

A `std::array<std::array<int,3>,3>` member reads as nine values in a row - a leaf's column, or a record's element - but holds three elements of three. Filled one value at a time, each single value reached the element's constructor, and a container of containers took the number as a size: `[{ 0 }, { 0, 0 }, { 0, 0, 0 }, ...]`, the values 1, 2, 3 read as counts.

## What to do

`_array_refilled` chunks the flat run by `_flat_width` - one for a plain type, an array's count times its element's width for one nested in another - *only when every item is a scalar*: a record read hands the member a shaped array (3x3) or a list of rows, which is already chunked and must not be re-chunked into one element of three rows. The element's own conversion then gets the chunk, so `converted([1,2,3], std::array<int,3>)` makes the element from the three.
