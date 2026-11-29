---
title: "Measuring the standard library: the survey, the differential cases, and the baseline"
kind: "instruction"
summary: "Use tools/std_survey.py (with tools/std_baseline.json as its ratchet) and tools/cppdiff.py over tests/cppstd/cases to measure and grow the C++ standard library stand-ins."
tags: [cppstd, standard-library, survey, conformance, cppdiff, baseline]
created: "2026-11-27T23:34:12.311Z"
updated: "2026-11-27T23:34:33.213Z"
---
The C++ standard library this project stands in for is now measurable: `tools/std_survey.py` reports which `std::` names and headers a corpus uses and whether a translated program has them, and `tools/cppdiff.py` compiles a corpus of small C++17 programs with `clang++` and compares their output with the same programs translated. Against ROOT's own tutorials, `test/` and `roottest/`, 138 of the 213 distinct `std::` names they use are answered; of the 75 that are not, the 13 used in more than one file are listed in `tools/std_baseline.json`, and the survey's `--ratchet` fails when one grows.

```mermaid
flowchart LR
  A["a corpus of C++<br/>ROOT's tutorials, test/, roottest/"] --> B["tools/std_survey.py<br/>names, files, headers"]
  B --> C{"answered by<br/>ROOT.std, the emitter,<br/>the traits, the typedefs?"}
  C -->|yes| D["provided"]
  C -->|no| E["MISSING<br/>tools/std_baseline.json"]
  F["tests/cppstd/cases/*.cpp"] --> G["clang++ -std=c++17"]
  F --> H["xrdroot run"]
  G --> I{"same bytes?"}
  H --> I
  E -. "the names to add, worst first" .-> F
```

## What was added this round

- `cppstd/objects.py`: `upper_bound`/`equal_range` with a comparator, `merge`, the four `set_*` operations, `includes`, `partition`/`stable_partition`/`is_partitioned`/`partition_point`, the six heap operations (`make_heap`, `push_heap`, `pop_heap`, `sort_heap`, `is_heap`, `is_heap_until`), `minmax_element`/`minmax`, `lexicographical_compare`, `equal`, `mismatch`, `find_first_of`/`search`/`find_end`, `adjacent_find`, `unique_copy`, `copy_if`, `remove_if`, `replace_if`, `move`, `swap_ranges`, the two-range `transform`, and `<numeric>`'s `partial_sum`, `adjacent_difference`, `reduce`, `transform_reduce`, `exclusive_scan`, `inclusive_scan`, `gcd`, `lcm`, `midpoint`.
- `cppstd/containers.py`: `std::queue`, `std::stack` and `std::priority_queue` - a class per element type, the third reading its comparator's spelling for `greater`.
- `cppstd/printf.py` and `cppstd/strings.py`: `snprintf` (truncating to the buffer and answering the whole length), `strcpy`/`strncpy`/`strcat`, `memset`/`memcpy`/`memmove`/`memcmp`, and `written_text` - what a byte write leaves of a longer array.
- `pycxx/emit_calls.py`: the emitters for all of the above, keyed by name in `_LIBRARY`. An iterator here is the container and an index, so `std::next`/`prev`/`distance` are `+`/`-` and `std::advance` writes the moved iterator back through `store_expression`.

## How the two instruments are used

```text
python tools/std_survey.py rootsrc/tutorials rootsrc/test rootsrc/roottest --missing --top 40
python tools/std_survey.py <corpus> --json tools/std_baseline.json     # a new baseline
python tools/std_survey.py <corpus> --ratchet tools/std_baseline.json  # fails on a loss

python tools/cppdiff.py tests/cppstd/cases            # clang++ against the translation
python tools/cppdiff.py tests/cppstd/cases --only set_
```

A survey counts a name in *how many files* use it, which is how many programs a gap blocks; the baseline leaves out single-file uses and libc++'s own spellings (`std::__1`, `std::__unwrap_iter`), which no program names. `tests/cppstd/cases/*.cpp` are whole programs: `tools/cppdiff.py` compiles each with `clang++ -std=c++17 -O0` (libc++, which is what ROOT is built against) and runs both, so a case's only contract is the bytes it prints. `tests/test_cppdiff.py` runs the corpus when a compiler is installed and skips cleanly when there is none.

## What is still missing, in the order the corpus asks for it

`type_info` and `typeid` (17 files), `allocator` (9), `function` with `bind`/`placeholders` (8), `enable_if`/`enable_if_t` in a signature (4), `ends`, `basic_string` as a template name, `binary_function`, `initializer_list`, `char_traits`, `cin`, `ios_base`. `std::auto_ptr`, `std::strerror` and `std::bad_alloc` were added in the same change: an ``auto_ptr`` is the pointer it holds (as a ``unique_ptr`` is), ``strerror`` is the platform's text for an error number, and ``bad_alloc`` is a ``MemoryError`` that says ``std::bad_alloc`` in ``what()``. Beyond ROOT's own tests, `std::format`, `std::ranges`, `std::span`'s mutating half and `std::expected` are C++20/23 and unimplemented; ROOT's installed headers name them, but no translated macro uses them.

## Checking coverage locally

`pytest -n 4 --cov=xrdroot` on this machine loses worker coverage data (14000 tests, several
workers, `coverage: failed workers`), and one single-process run segfaulted at 91%. What works is
one short process per test file - 702 files, 696 with data, combined:

```bash
rm -f .coverage .coverage.*
for f in $(fd -e py '^test_.*\.py$' tests); do
  python -m coverage run -p --source=xrdroot -m pytest -q -p no:cacheprovider "$f" >/dev/null 2>&1
done
python -m coverage combine && python -m coverage report
```

That run takes 18-32 minutes depending on the machine's load and reported **100%**: 130 484
statements with none missed, 32 798 branches with none partial, 1071 files complete, which is the
same threshold CI enforces. Two branches needed a targeted run on top of the loop - `stdutil`'s
`allocator.construct` without a list slot, and `_empty` of a class name - so keep the loop's
`.coverage` and merge those with `coverage run -p` + `coverage combine` rather than re-running the
loop for one line.

Tests written for the branches that had none: `tests/cppstd/test_cppstd_pure_regex.py`,
`test_cppstd_pure_members.py`, `test_cppstd_pure_algorithms.py`,
`tests/test_std_coverage_corners.py` and `tests/test_rdf_book_helpers.py`.
