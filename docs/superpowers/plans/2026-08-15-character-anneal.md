# Character Two-Swap Annealing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a deterministic-by-seed stochastic character-objective two-swap search mode and use it on the current 13/53 character platforms.

**Architecture:** Reuse `best_two_swap_neighbors` as the trusted proposal generator. Add one result dataclass, one normalized objective helper, one annealing function, and one CLI branch in `swap_search.py`; keep certificate and metadata formatting consistent with existing character modes.

**Tech Stack:** Python 3.13, standard-library `random` and `math`, `unittest`, integer bitsets.

## Global Constraints

- Preserve size, union closure, empty-set branch, full universe, full use, separating columns, and minimum nonempty member weight.
- Fixed seeds must reproduce the same family and counters.
- The exact tuple, not floating-point energy, selects the retained best family.
- This mode is heuristic and must never emit an UNSAT/proof claim.

---

### Task 1: Annealing core

**Files:**
- Modify: `tests/test_swap_search.py`
- Modify: `swap_search.py`

**Interfaces:**
- Consumes: `best_two_swap_neighbors`, `_principal_character_metrics`.
- Produces: `CharacterAnnealResult` and
  `character_two_swap_anneal(initial_family, universe_size, target_size,
  include_empty, frequency_cap, target_characters, seed, iterations,
  neighbor_limit, minimum_weight=1, initial_temperature=1.0,
  final_temperature=0.001)`.

- [x] **Step 1: Write failing invariant and reproducibility tests**

Import `character_two_swap_anneal`; call it twice on
`(0, 15, 23, 28, 29, 31)` with seed 29, four iterations, cap 3, target 5,
and neighbor limit 4. Assert equal families/counters, union closure, empty and
full members, and zero structural defects.

- [x] **Step 2: Run the focused test and observe ImportError**

Run:
`PYTHONPATH=.vendor python3.13 -m unittest tests.test_swap_search -v`

Expected: FAIL because `character_two_swap_anneal` does not exist.

- [x] **Step 3: Implement the result, exact key, normalized energy, and loop**

Use a frozen dataclass containing seed, family, the three character metrics,
iterations, attempted moves, accepted moves, and elapsed seconds. Validate
temperatures, counts, and initial hard invariants. Compute the geometric
temperature schedule and Metropolis acceptance with the seeded RNG.

- [x] **Step 4: Run the focused test**

Run:
`PYTHONPATH=.vendor python3.13 -m unittest tests.test_swap_search -v`

Expected: all swap-search tests PASS.

### Task 2: CLI and metadata

**Files:**
- Modify: `tests/test_swap_search.py`
- Modify: `swap_search.py`

**Interfaces:**
- Consumes: `character_two_swap_anneal`.
- Produces: `--search-mode character-anneal` and
  `character_anneal_*.txt/.json`.

- [x] **Step 1: Write a failing CLI test**

Run the CLI on the five-bit fixture with one iteration, seed 29, cap 3, target
5, and neighbor limit 3. Assert return code 0 and exactly one certificate and
one JSON metadata file whose `search_mode` is `character-anneal`.

- [x] **Step 2: Run the focused CLI test and observe argparse rejection**

Run:
`PYTHONPATH=.vendor python3.13 -m unittest tests.test_swap_search.ClosurePreservingSwapTests.test_character_anneal_cli_writes_certificate -v`

Expected: FAIL because the mode is not an allowed choice.

- [x] **Step 3: Add the parser branch and JSON writer**

Require cap and seeds; write all character metrics, seed, iteration counters,
neighbor limit, temperatures, and elapsed seconds. Print one concise line per
seed.

- [x] **Step 4: Run focused and full regression tests**

Run:
`PYTHONPATH=.vendor python3.13 -m unittest tests.test_swap_search -v`

Then:
`PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.vendor make test`

Expected: all tests PASS.

### Task 3: Research experiments

**Files:**
- Modify: `research_log.md`
- Modify: `README.md` only if a record improves
- Create under ignored `results/`: seeded certificates and JSON files

**Interfaces:**
- Consumes: the CLI from Task 2.
- Produces: reproducible m=13,n=53 experiment records.

- [ ] **Step 1: Run cap32 empty1 seeds on the 13-character/14-uncovered platform**

Use at least four explicit 20260815xx seeds, 40 iterations, and a retained
neighbor pool of 30.

- [ ] **Step 2: Run cap33 empty0 seeds on its 13-character/13-uncovered platform**

Use the same seed count and budgets, without `--include-empty`.

- [ ] **Step 3: Independently inspect every strict improvement**

Run the principal-character embedding tool. If it produces a 13-bit family,
run both bitset verifiers and compute \(\Delta\).

- [ ] **Step 4: Log seeds, metrics, failures, and strict evidence class**

Label search results as heuristic unless both integer verifiers establish a
closed \(\Delta<0\) family.

## Execution record (2026-08-16)

Tasks 1 and 2 were completed.  Task 3 deliberately deviated from the original
budget: the exact scan took 22--30 minutes per 40-step seed, so only two seeds
per empty-set branch (`2026081611/12` and `2026081621/22`) were run instead of
the planned four, after the calendar date had advanced.  Both pairs returned
their respective starting best family.  The experiment then moved to the
separately specified sampled-character route, which made the larger seeded
batches practical.  This note records the deviation; it does not mark the
original four-seed task as fully executed.
