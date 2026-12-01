---
title: "MnHesse has two costs; a minimum's own state is the cheap one"
kind: "discovery"
summary: "MnHesse costs 23 calls from a FunctionMinimum (its state carries the gradient) but 36 from a bare MnUserParameterState; a port must thread the internal state to tell them apart."
tags: [minuit2, pyminuit2, mnhesse, calls, quad4f]
created: "2026-11-30T20:40:24.823Z"
updated: "2026-11-30T20:40:24.823Z"
---
`MnHesse` has two overloads with different costs, and the pin that counts calls tells
them apart. Handed a `FunctionMinimum`, it starts from the minimum's own state - which
carries the gradient its MIGRAD ended with - and costs the bare Hessian: 23 calls for
`Quad4FMain`'s four parameters, `NFcn` 52 to 75. Handed a bare `MnUserParameterState`,
it must measure the gradient first, and the same Hessian then costs 36 calls.

## What happens

`FunctionMinimum::IsValid` reads the LAST state, and MIGRAD's last state is the
internal Hesse state whose `FunctionGradient` is the numerical one — so the
FunctionMinimum path never re-measures the gradient, whatever FCN it was fit with. A
port whose `FunctionMinimum` does not remember its internal state cannot tell the two
overloads apart and always pays the preamble.

## What to do

Thread the port's last internal state through the wrapper (`FunctionMinimum._internal`
→ the iminuit-face record's `_internal`), and have `MnHesse` start from it when present.
The counted-pins stay honest: the Quad4F Hesse after MIGRAD lands on exactly 75 calls
both sides, and a bare state still pays the 36.
