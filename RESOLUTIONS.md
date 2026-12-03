# Merge of local main (117 commits) with origin/main — WIP, not pushable

Branch `eni-land-main-2211`, HEAD `1cba6723`, worktree `/tmp/xrd-lm2`.

Static gates green: ruff, mypy strict (1224 files), components, maintainability, mkdocs --strict.

Remaining: 21 failures, all `tests/test_pyroot_cutg_selections.py` — main's cut / entry-list
subsystem, whose behaviour depends on how `player.py`'s `_evaluated`/`_view`/`_joined_values`
interact with a `TEntryList` and with a `TCutG`'s name.  Continue with:

    . /Users/rcurrie/src/xrdroot/.venv/bin/activate && export PYTHONPATH=$PWD/src
    cd /tmp/xrd-lm2 && python -m pytest -q -p no:cacheprovider tests/test_pyroot_cutg_selections.py

Then the full gate form:

    python -m pytest -q -p no:cacheprovider -n 2 \
      --ignore=tests/test_tmva_learn_networks.py \
      --ignore=tests/test_pyroot_glviewer.py --ignore=tests/test_gui_glviewer_view.py

Push only when that is clean: `git push origin eni-land-main-2211:main`.
