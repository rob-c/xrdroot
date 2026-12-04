---
title: "The extracted packages' coverage is measured outside the repo gate"
kind: "instruction"
summary: "The repo's coverage gate filters out the sibling packages; measure pyntuple/pyrdf with an explicit coverage run --source=pyntuple,pyrdf over their covering suites, or they sit unchecked."
tags: [coverage, pyntuple, pyrdf, extraction, gates]
created: "2026-12-01T16:19:29.406Z"
updated: "2026-12-01T16:19:29.406Z"
---
The repo's coverage gate does not see the extracted sibling packages: `[tool.coverage.run] source = ["xrdroot"]` and `[tool.coverage.report] include = ["*/xrdroot/*"]` in pyproject.toml filter out `pyntuple`, `pyrdf`, `pyminuit` and the rest, so a plain `pytest --cov=xrdroot` reports nothing about them and the `fail_under = 100` gate does not cover them. Their 100 % line-and-branch mark is measured by running coverage over their covering suites with the siblings named as the source.

```text
pytest --cov=xrdroot            the repo gate: xrdroot only,
  fail_under = 100                 pyntuple/pyrdf invisible to it

coverage run --source=pyntuple,pyrdf   the siblings' own measurement,
  -m pytest <covering suites>          over the suites that reach their
  --no-cov                              branches through the shims
coverage report --include="src/pyntuple/*,src/pyrdf/*"
  → TOTAL 1853 0 422 0 100%
```

## The command

From the repository root, with the venv active and `PYTHONPATH=$PWD/src`:

```bash
python -m coverage run --source=pyntuple,pyrdf -m pytest -q -p no:cacheprovider \
    tests/test_pyntuple.py tests/test_pyrdf.py \
    tests/test_rntuple_format.py tests/test_rntuple_read.py \
    tests/test_rntuple_checksum.py tests/test_rntuple_write.py \
    tests/test_rdf_vector_rows.py tests/test_rdf_masked_call.py \
    tests/test_root_compression.py tests/test_plot_notebook.py --no-cov
python -m coverage report --include="src/pyntuple/*,src/pyrdf/*"
```

The `--no-cov` keeps pytest-cov from starting its own tracer over the same run, and the `--include` on the report is what turns it from "everything under `*/xrdroot/*`" into the two packages. The suites beyond the packages' own are there because the moved code's branches (the writer's `encode`, the notebook table, the copy cache) are exercised by the xrdroot suites that use them through the shims. The mark to hold is `TOTAL … 0 missed, 0 partial — 100%`.
