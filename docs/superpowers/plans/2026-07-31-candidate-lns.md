# Candidate-Centered Exact LNS Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add exact Hamming-ball MILP/CEGAR search around a verified union-closed family and use it to lower the \(13/53\) frequency record.

**Architecture:** Reuse the sparse-row and lazy-cut machinery in `exact_search.py`, omitting label symmetries that are unsafe inside a fixed labelled ball. Add a dedicated CLI command that reads a bitset certificate, searches one empty-set branch, and writes only fully closed candidates.

**Tech Stack:** Python 3.13, NumPy 2.1, SciPy/HiGHS 1.15, integer bitsets, `unittest`.

## Global Constraints

- Keep family size fixed and preserve the source certificate's empty-set branch.
- The Hamming radius counts removed members; fixed size makes additions equal removals.
- Do not call a solver `infeasible` result an independent proof without a proof certificate.
- Do not impose frequency-order symmetry inside a labelled Hamming ball.
- Follow witnessed red-green TDD for every new function and CLI behavior.

---

### Task 1: Exact Hamming-ball CEGAR solver

**Files:**
- Modify: `tests/test_search.py`
- Modify: `exact_search.py`

**Interfaces:**
- Produces: `swap_distance(left, right) -> int`
- Produces: `solve_lns_cegar(initial_family, universe_size, frequency_cap, include_empty, max_changes, max_rounds=50, time_limit_per_round=30.0, minimal_universe_reductions=True) -> ExactResult`

- [x] Add a failing test asserting `swap_distance((0,1,3),(0,2,3)) == 1`.
- [x] Run `PYTHONPATH=.vendor python3.13 -m unittest tests.test_search.CegarTests.test_swap_distance_counts_removed_members -v`; expect an import failure for `swap_distance`.
- [x] Implement set-difference distance and rerun the focused test green.
- [x] Add failing tests that radius zero returns the source power set and that negative radius, wrong branch, and duplicate members raise `ValueError`.
- [x] Implement the sparse base rows, Hamming overlap row, symmetric minimum-universe reductions, and lazy closure loop.
- [x] Run `PYTHONPATH=.vendor python3.13 -m unittest tests.test_search -v`; expect all focused tests to pass.

### Task 2: CLI and certificate output

**Files:**
- Modify: `tests/test_search.py`
- Modify: `exact_search.py`

**Interfaces:**
- Produces: `exact_search.py lns SOURCE --frequency-cap Q --max-changes R --output PATH`

- [x] Add a subprocess test using a two-element power-set source at radius zero; assert exit code zero and an identical output certificate.
- [x] Run the test and confirm failure because `lns` is not a recognized command.
- [x] Add source parsing, one-branch execution, status output, and certificate writing.
- [x] Rerun the CLI test and all `tests.test_search` tests green.

### Task 3: \(13/53\) descending-cap experiments

**Files:**
- Create: `results/lns_*.txt` when a feasible family is found
- Modify: `research_log.md`
- Modify: `README.md`
- Modify: `Makefile`

**Interfaces:**
- Consumes: `results/two_swap_beam_m13_n53_delta13_empty1_width4_depth4.txt`

- [x] Search cap 32 with bounded MILP and SAT CEGAR and record every solver status; both backends were performance-limited before a radius ladder could finish.
- [ ] If cap 32 is feasible, independently verify the candidate and repeat from it at cap 31; continue descending while verified candidates exist.
- [ ] Run the no-empty branch from its current record as an independent calibration.
- [x] Add reproducible verification targets for every improved certificate.
- [ ] Run the full test suite, both verifiers, `py_compile`, and conflict-marker scan.

### Task 4: Complete radius-three combinatorial search

**Files:**
- Create: `k_swap_search.py`
- Create: `tests/test_k_swap_search.py`
- Modify: `research_log.md`

**Interfaces:**
- Produces: `relative_extension(base, seeds, maximum_new, forbidden=()) -> tuple[int, ...] | None`
- Produces: `enumerate_extensions(base, universe_size, add_count, forbidden=(), minimum_weight=3, capacities=None) -> tuple[tuple[int, ...], ...]`
- Produces: `search_exact_k_swap(initial_family, universe_size, frequency_cap, include_empty, changes=3, minimum_weight=3) -> KSwapResult`

- [x] Add a failing test comparing `relative_extension` with direct closure on a three-element universe.
- [x] Implement queue-based relative closure and rerun green.
- [x] Add a failing test comparing all fixed-size extensions with brute-force combinations.
- [x] Implement canonical DFS with state deduplication, forbidden-member rejection, and capacity pruning.
- [x] Add a search-level hard-invariant test, implement deletion enumeration and result accounting, then rerun all focused tests.
- [x] Search the \(13/53\) cap-32 radius-three neighborhood completely without claiming certificate-backed infeasibility.
