# A deselected gate test hides whatever it would have caught

Round 182 shipped `pyroot/trees/tree.py::_declared` at `npath=256` against a
limit of 200, and rounds 182, 183 and 184 all ran their coverage gate with
`--deselect tests/test_maintainability.py::test_project_has_no_functions_over_maintainability_limits`
because another session's `tools/tutorials/pixels.py::compare` was red. Four
rounds later the violation was still there, in this loop's own file, unnoticed:
the deselect skipped **every** violation, not the one that justified it.

The test's assertion message lists all of them, so reading it costs nothing:

```
assert not (Violation(key='src/xrdroot/pyroot/trees/tree.py::_declared', metric='npath', ...),
            Violation(key='tools/tutorials/pixels.py::compare', metric='ccn', ...))
```

So a round may deselect the test to finish its coverage run, but it must run the
test on its own, read the assertion, and **name whose violation is whose** - and
must not carry last round's deselect forward without doing that again. When the
violation in the way is another session's, say so in the round's close; when it
is one of this loop's own, it is a gate break to fix in that round, from the
round that introduced it, not from the round that noticed it.

`python tools/maintainability.py check` prints the same list without pytest and
in one line per violation, which is the cheaper way to see it:

```bash
python tools/maintainability.py check
```

## The deselect is legitimate, the silence is not

The gate's own reason for the two-command coverage split (`W0-106`) is the same
shape: a command whose output needs reading is not a command to hide. A red
test whose redness belongs to somebody else still has to be *seen* each round,
because a shared checkout makes "somebody else's" a moving target - the same
deselect that hid `pixels.py` also hid this loop's `_declared`.
