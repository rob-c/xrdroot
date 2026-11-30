---
title: "Minuit2's const is a flag set at Add time, not the error's value"
kind: "gotcha"
summary: "IsConst is Minuit2's fConst FLAG set at Add time; deriving it from the error makes a failed minimum's zero error silently const the parameter and empty the simplex."
tags: [minuit2, pyminuit2, const, minuitparameter, simplex]
created: "2026-11-30T20:40:31.430Z"
updated: "2026-11-30T20:40:31.430Z"
---
`MinuitParameter::IsConst()` is the `fConst` FLAG, set by the `Add(name, val)`
constructor and never revisited. A port that derives it from the error (`error <= 0`)
agrees with ROOT at Add time but diverges later: a minimum reported with a zero error -
which a failed descent legitimately produces - then reads as "const", `free()` drops
the parameter, and the simplex fallback of `MnMinimize` starts from an empty list and
dies with a `StopIteration` deep in the old engine's `_Problem`.

## What happens

`VariableMetricBuilder` reports `error = int2extError(i, sqrt(2*up*InvHessian(i,i)))`,
and a failed minimum's inverse Hessian can be zero on its diagonal - `max(., 0)` guards
the sqrt but the error is then 0. Minuit2 keeps the parameter free with error 0; the
derived-const reading silently removes it from the minimisation.

## What to do

Decide constness when the parameter is made - `Add(name, value, error)` stores
`const = error <= 0` - and have `IsConst()` return the flag. Every pin keeps its meaning:
the pyroot wrapper's `Add(name, value)` already passes 0.0 for the error, so a parameter
added with no error is still the constant ROOT makes.
