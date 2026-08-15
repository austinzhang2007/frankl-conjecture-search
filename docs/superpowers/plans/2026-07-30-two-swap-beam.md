# Two-Swap / Beam Search Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and experimentally exercise an exact two-for-two closure-preserving neighborhood with bounded beam search.

**Architecture:** Add focused pure functions to `swap_search.py`: exact deletion-pair enumeration, exact addition-pair enumeration, ranked structural neighbors, and a beam driver. Reuse `evaluate_family` and the existing certificate conventions; validate every saved record with both independent verifiers.

**Tech Stack:** Python 3 standard library, integer bitsets, `unittest`, existing project verifiers.

## Global Constraints

- Do not force the empty set; run and preserve both branches independently.
- Preserve family size, union closure, full-universe membership, full element use, separating columns, and exclusion of nonempty size-one/two members.
- A failed or exhausted heuristic search is not a finite-range proof.
- Production code follows a witnessed red-green TDD cycle.

---

### Task 1: Exact two-swap neighborhood

**Files:**
- Modify: `tests/test_swap_search.py`
- Modify: `swap_search.py`

**Interfaces:**
- Produces: `pair_removable_members(family, protected=None) -> tuple[tuple[int, int], ...]`
- Produces: `admissible_pair_replacements(family, removed_pair, universe_size, minimum_weight=1) -> tuple[tuple[int, int], ...]`
- Produces: `two_swap_family(family, removed_pair, replacements) -> tuple[int, ...]`

- [ ] Add a test that compares pair-removable output with direct closure checks.
- [ ] Run `python3 -m unittest tests.test_swap_search -v`; confirm failure because the functions are absent.
- [ ] Implement deletion-pair enumeration and rerun the focused test.
- [ ] Add a brute-force small-universe completeness test for replacement pairs.
- [ ] Run it red, implement the missing-value classification and final closure check, then rerun green.

### Task 2: Ranked neighbors and beam

**Files:**
- Modify: `tests/test_swap_search.py`
- Modify: `swap_search.py`

**Interfaces:**
- Produces: `TwoSwapNeighbor`
- Produces: `best_two_swap_neighbors(..., limit) -> tuple[TwoSwapNeighbor, ...]`
- Produces: `TwoSwapBeamResult`
- Produces: `two_swap_beam_search(..., beam_width, depth) -> TwoSwapBeamResult`

- [ ] Add a deterministic top-\(k\) ranking test and observe it fail.
- [ ] Implement streamed endpoint deduplication and bounded ranking; rerun green.
- [ ] Add a beam invariant test and invalid-width/depth tests; observe failure.
- [ ] Implement bounded beam expansion, seen-family suppression, and result accounting; rerun green.

### Task 3: CLI, experiments, and independent verification

**Files:**
- Modify: `swap_search.py`
- Modify: `Makefile`
- Modify: `README.md`
- Modify: `research_log.md`
- Create: `results/two_swap_*.txt`
- Create: `results/two_swap_*.json`

**Interfaces:**
- CLI mode selects `anneal` or `beam` without changing existing anneal defaults.

- [ ] Add CLI coverage through argument-level helper tests if parsing logic becomes nontrivial.
- [ ] Run beam searches from all four current structured records, prioritizing \(13/53\) with empty set.
- [ ] Validate every improved family using `verifier.py` and `independent_verifier.py`.
- [ ] Record seeds/configuration, exact versus bounded parts, frequencies, \(\Delta\), pressure, and certificate hashes.
- [ ] Run `make test`, certificate verification targets, `py_compile`, and conflict-marker scan before reporting.

