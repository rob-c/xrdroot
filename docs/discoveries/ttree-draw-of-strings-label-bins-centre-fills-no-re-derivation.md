---
title: "TTree::Draw of strings: label bins, centre fills, no re-derivation"
kind: "discovery"
summary: "String-valued TTree::Draw bins by label: first-appearance order, fills at bin centres (not bin numbers), and >>existing fills by label without re-deriving."
tags: [treedraw, labels, alphanumeric, oracle]
created: "2026-12-01T10:04:32.984Z"
updated: "2026-12-01T10:04:32.984Z"
---
A `TTree::Draw` of a string branch is binned by label, and ROOT's rules for it are picky in ways that only bite once you compare against the oracle bin by bin. Three rules from `TTreePlayer` and `TH1`, all now in `xrdroot.treedraw`:

## The rules

**One bin per distinct value, in first-appearance order, axis 0..count.** `np.unique` answers sorted; the first occurrence of each value (via `return_index`) gives the appearance order. The axis is numeric underneath — 15 labels make a 15-bin axis from 0 to 15 — and the moments are computed over the bin **centres**, because `TH1::Fill(label)` adds at `GetBinCenter`. Filling at the bin *number* instead shifts every bin by one and puts the mean 0.5 out.

**A draw into an existing labelled histogram fills by label — it does not re-derive.** Even when the histogram is a `kCanRebin` clone of a previous draw, `>>hClone` looks up each value's label in the axis as it stands and overflows anything unknown; the label order of the first draw survives a second, differently-selected draw. (Do not "fix" this to re-derive — the oracle says otherwise.)

**`Clone` keeps `kCanRebin`.** ROOT's clone copies the bit, so a drawn histogram's extendability travels to its copy; `arithmetic.copied` now carries `extendable` for the drawn classes.

## What to do

Map labels to bins through the *sorted* uniques and a permutation — `np.searchsorted` on a first-appearance-ordered list silently permutes the answers. Guard whole-object member reads as `is_integer` does (`_whole_of` first), or a draw of `tlv.fE` raises `KeyError`. And when verifying, compare **label↔value pairs**, not printed lists: a permuted multiset looks right at a glance and is wrong.

```mermaid
graph LR
    draw[draw of a string branch] --> fresh[fresh: uniques in first-appearance order]
    draw --> existing[">>h: fill by label"]
    fresh --> centres[fill at bin centre, bin - 0.5]
    existing --> unknown[unknown label → overflow]
    centres --> pairs[check label-value pairs vs oracle]
```
