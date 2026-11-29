set -u
cd /Users/rcurrie/.cache/xrdroot-runs/ralph-round-202611290006/main
export PYTHONPATH=$PWD/src
PY=/Users/rcurrie/src/xrdroot/.venv/bin/python
rm -f .coverage
echo "=== part 1"
$PY -m pytest -q -p no:cacheprovider -n 4 --cov=xrdroot \
  --ignore=tests/test_tmva_learn_networks.py --ignore=tests/test_pyroot_references.py --cov-report=
echo "part1 exit=$?"
echo "=== part 2"
$PY -m pytest -q -p no:cacheprovider \
  tests/test_tmva_learn_networks.py tests/test_pyroot_references.py --cov=xrdroot --cov-append
echo "part2 exit=$?"
echo "=== report"
$PY -m coverage report | tail -3
echo "=== done"
