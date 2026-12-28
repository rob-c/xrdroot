# TStatistic's batch constructor is a loop of Fill calls

ROOT has two constructors for `TStatistic`: `(name, title)` for an empty statistic and
`(name, n, values[, weights])` which copies `n` samples out of the arrays. The second
form is not a different accumulation rule: it is the same running second moment that
`Fill(value, weight)` updates, so the Python constructor recognises a numeric second
argument, takes the values (and optional weights) from the remaining arguments, and
calls `Fill` once per sample. A missing or null weight array means unit weights.

## Why the check is on the second argument

A title is a string, while the array form's second argument is an integer count, and a
macro can pass either spelling to the same name. Recognising the numeric spelling keeps
the two positional forms separate without adding a keyword the C++ call does not use.
