# Embedding-Threshold Annealing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a seeded sampled two-swap mode that minimizes a proved lower bound on the maximum frequency of any 13-character separating embedding, then run it from the best cap33 empty1 boundary state.

**Architecture:** Extend the existing sampled character annealer behind an opt-in `embedding_first` flag so historical behavior is unchanged.  Compute the count/separation lower bound for every proposal, use one cheap coarse sort, compute target-conflict metrics and deterministic greedy pair covers only for a four-times-neighbor provisional pool, and expose the new mode through separate CLI stems and JSON metadata.

**Tech Stack:** Python 3.13, integer bitsets, standard-library `random`/`math`/`json`, `unittest`; SciPy MILP only for post-search exact embedding verification.

## Global Constraints

- Preserve size 53, union closure, the requested empty-set branch, full union, current-coordinate full use and separation, and minimum nonempty weight three in this heuristic mode.
- Do not change `sampled-character-anneal` results for the same source, parameters, and seed.
- Best-state and neighbor retention use integer tuples; floating energy is only a Metropolis surrogate.
- `L` and greedy coverage are heuristic search evidence, not UNSAT or counterexample certificates.
- A candidate is a counterexample only after exact 13-character embedding and both independent integer/bitset verifiers establish `Delta<0`.

---

### Task 1: Embedding threshold and deterministic greedy cover

**Files:**
- Modify: `tests/test_swap_search.py`
- Modify: `swap_search.py`

**Interfaces:**
- Consumes: `_principal_character_conflict_metrics` and character frequencies aligned with the sorted family.
- Produces: `_principal_embedding_lower_bound(family, character_frequencies, target_characters) -> int` and `_greedy_principal_cover_indices(family, character_frequencies, frequency_cap) -> tuple[int, ...]`.

- [x] **Step 1: Write the failing lower-bound test**

Import both new helpers.  Add a test that independently enumerates every principal separator on the six-member fixture and checks `L=max(q_k,s)`:

```python
def test_principal_embedding_lower_bound_matches_brute_force(self) -> None:
    family = (0, 15, 23, 28, 29, 31)
    frequencies = tuple(
        len(family)
        - sum((member | witness) == witness for member in family)
        for witness in family
    )
    target = 5
    positive = sorted(value for value in frequencies if value > 0)
    count_threshold = positive[target - 1]
    separator_threshold = max(
        min(
            frequency
            for witness, frequency in zip(family, frequencies)
            if ((family[left] | witness != witness)
                != (family[right] | witness != witness))
        )
        for left in range(len(family))
        for right in range(left + 1, len(family))
    )
    self.assertEqual(
        _principal_embedding_lower_bound(family, frequencies, target),
        max(count_threshold, separator_threshold),
    )
```

- [x] **Step 2: Write the failing greedy-cover test**

At the computed lower bound, call `_greedy_principal_cover_indices`; assert indices are deterministic, distinct, frequency-eligible, and their principal signatures distinguish every row:

```python
first = _greedy_principal_cover_indices(family, frequencies, lower_bound)
second = _greedy_principal_cover_indices(family, frequencies, lower_bound)
self.assertEqual(first, second)
self.assertEqual(len(first), len(set(first)))
self.assertTrue(all(0 < frequencies[index] <= lower_bound for index in first))
self.assertEqual(
    len({
        tuple((member | family[index]) != family[index] for index in first)
        for member in family
    }),
    len(family),
)
```

- [x] **Step 3: Run the two focused tests and observe import failures**

Run:

```bash
PYTHONPATH=.vendor python3.13 -m unittest \
  tests.test_swap_search.ClosurePreservingSwapTests.test_principal_embedding_lower_bound_matches_brute_force \
  tests.test_swap_search.ClosurePreservingSwapTests.test_greedy_principal_cover_is_deterministic_and_separating -v
```

Expected: FAIL because the helpers do not exist.

- [x] **Step 4: Implement the lower bound**

Validate alignment and the positive-character count.  Let `q` be the kth
positive frequency and reuse the conflict barrier at cap `q`:

```python
def _principal_embedding_lower_bound(
    family: Iterable[int],
    character_frequencies: Iterable[int],
    target_characters: int,
) -> int:
    members = tuple(sorted(family))
    frequencies = tuple(character_frequencies)
    if len(members) != len(frequencies):
        raise ValueError("character frequencies must align with the family")
    if target_characters <= 0:
        raise ValueError("target character count must be positive")
    positive = sorted(value for value in frequencies if value > 0)
    if len(positive) < target_characters:
        return len(members) + 1
    count_threshold = positive[target_characters - 1]
    _, barrier_excess, _ = _principal_character_conflict_metrics(
        members, frequencies, count_threshold
    )
    return count_threshold + barrier_excess
```

- [x] **Step 5: Implement deterministic greedy coverage**

Build the universe of unordered row pairs as a Python integer bitset.  Build
one cover bitset for each eligible character, repeatedly select the index
with maximal newly covered bit count, and break ties toward the smaller
sorted-family index.  Raise `ValueError` if the supplied cap cannot separate
the rows rather than returning a misleading finite size.

```python
def _greedy_principal_cover_indices(
    family: Iterable[int],
    character_frequencies: Iterable[int],
    frequency_cap: int,
) -> tuple[int, ...]:
    members = tuple(sorted(family))
    frequencies = tuple(character_frequencies)
    if len(members) != len(frequencies):
        raise ValueError("character frequencies must align with the family")
    eligible = tuple(
        index
        for index, value in enumerate(frequencies)
        if 0 < value <= frequency_cap
    )
    pair_count = len(members) * (len(members) - 1) // 2
    full_cover = (1 << pair_count) - 1
    covers: dict[int, int] = {}
    for index in eligible:
        witness = members[index]
        cover = 0
        pair = 0
        for left in range(len(members)):
            left_value = members[left] | witness != witness
            for right in range(left + 1, len(members)):
                if left_value != (members[right] | witness != witness):
                    cover |= 1 << pair
                pair += 1
        covers[index] = cover
    uncovered = full_cover
    selected: list[int] = []
    while uncovered:
        best = max(
            (cover & uncovered).bit_count(), -index, index
            for index, cover in covers.items()
            if index not in selected
        )
        if best[0] == 0:
            raise ValueError("frequency cap cannot separate all rows")
        selected.append(best[2])
        uncovered &= ~covers[best[2]]
    return tuple(selected)
```

- [x] **Step 6: Run focused and full swap-search tests**

Run the focused command from Step 3, then:

```bash
PYTHONPATH=.vendor python3.13 -m unittest tests.test_swap_search -v
```

Expected: both focused tests and all swap-search tests PASS.

### Task 2: Opt-in embedding-first sampled annealing

**Files:**
- Modify: `tests/test_swap_search.py`
- Modify: `swap_search.py`

**Interfaces:**
- Consumes: the two Task 1 helpers and existing barrier-aware proposal metrics.
- Produces: optional `embedding_cap_lower_bound` and `greedy_cover_columns` result fields plus `sampled_character_two_swap_anneal(..., embedding_first=False)`.

- [x] **Step 1: Write a failing reproducibility and invariant test**

Call the sampled annealer twice on `(0,15,23,28,29,31)` with the existing
small parameters and `embedding_first=True`.  Assert identical family,
counters, `embedding_cap_lower_bound`, and `greedy_cover_columns`; assert both
new fields are non-null and the returned family satisfies every existing hard
invariant.

- [x] **Step 2: Run the focused test and observe the unexpected keyword failure**

Run:

```bash
PYTHONPATH=.vendor python3.13 -m unittest \
  tests.test_swap_search.ClosurePreservingSwapTests.test_sampled_embedding_anneal_is_reproducible_and_safe -v
```

Expected: FAIL because `embedding_first` is not accepted.

- [x] **Step 3: Add fields and exact ranking helpers**

Add the two optional integer fields to `TwoSwapNeighbor` and
`CharacterAnnealResult`.  Add `_embedding_objective_key` with components
exactly matching the design document.  Add a bounded energy helper whose
first scale is `max(0,L-cap)` and whose second scale is
`max(0,G-target_characters)`; document that it is only an annealing surrogate.

```python
def _embedding_objective_key(
    lower_bound: int,
    greedy_columns: int,
    eligible: int,
    uncovered: int,
    barrier_excess: int,
    separator_pressure: int,
    character_pressure: int,
    frequency_cap: int,
    target_characters: int,
) -> tuple[int, ...]:
    return (
        max(0, lower_bound - frequency_cap),
        max(0, greedy_columns - target_characters),
        lower_bound,
        greedy_columns,
        max(0, target_characters - eligible),
        barrier_excess,
        uncovered,
        separator_pressure,
        character_pressure,
        -eligible,
    )
```

- [x] **Step 4: Extend the sampled proposal pipeline without changing the default**

When `embedding_first=False`, execute the current code path byte-for-byte in
the same RNG order.  When true:

1. compute `L` for each valid proposal;
2. provisionally retain at most `4*neighbor_limit` by
   `(max(0,L-cap), L, target gap, character pressure, -eligible)`;
3. after the chosen deletion pair is exhausted, compute target-conflict
   metrics and greedy indices for each provisional proposal at its `L`;
4. retain `neighbor_limit` by the full integer tuple;
5. use the embedding energy for Metropolis acceptance and the full integer
   tuple for best-state retention.

Compute current-state `L` and `G` before the loop and after every accepted
proposal.  Populate the optional result fields only in embedding-first mode.

- [x] **Step 5: Run the focused test, historical reproducibility test, and full swap tests**

Run:

```bash
PYTHONPATH=.vendor python3.13 -m unittest \
  tests.test_swap_search.ClosurePreservingSwapTests.test_sampled_embedding_anneal_is_reproducible_and_safe \
  tests.test_swap_search.ClosurePreservingSwapTests.test_sampled_character_two_swap_anneal_is_reproducible_and_safe -v
PYTHONPATH=.vendor python3.13 -m unittest tests.test_swap_search -v
```

Expected: PASS, including unchanged historical-mode behavior.

### Task 3: Separate CLI mode and metadata

**Files:**
- Modify: `tests/test_swap_search.py`
- Modify: `swap_search.py`

**Interfaces:**
- Consumes: Task 2's opt-in annealer.
- Produces: `--search-mode sampled-embedding-anneal` and
  `sampled_embedding_anneal_*.txt/.json`.

- [x] **Step 1: Write a failing CLI artifact test**

Run the five-bit fixture through the new mode for two iterations.  Assert one
certificate and one JSON file, with `search_mode` equal to
`sampled-embedding-anneal` and integer keys `embedding_cap_lower_bound` and
`greedy_cover_columns` present.

- [x] **Step 2: Run the test and observe argparse rejection**

Run:

```bash
PYTHONPATH=.vendor python3.13 -m unittest \
  tests.test_swap_search.ClosurePreservingSwapTests.test_sampled_embedding_anneal_cli_writes_metrics -v
```

Expected: FAIL because the parser does not allow the mode.

- [x] **Step 3: Add the CLI branch**

Accept the new mode in `--search-mode`.  Reuse all sampled-character
arguments, pass `embedding_first=True`, use a distinct filename stem
containing `_lowerbound{L}_greedy{G}`, and record every old and new metric in
JSON.  Print one concise completion line per seed.

- [x] **Step 4: Run CLI, swap-search, and full repository tests**

Run:

```bash
PYTHONPATH=.vendor python3.13 -m unittest \
  tests.test_swap_search.ClosurePreservingSwapTests.test_sampled_embedding_anneal_cli_writes_metrics -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.vendor make test
PYTHONPYCACHEPREFIX=/tmp/frankl-pycache python3.13 -m py_compile \
  swap_search.py tests/test_swap_search.py
git diff --check
```

Expected: all tests PASS, compilation succeeds, and the diff check is clean.

### Task 4: m=13,n=53 experiments and evidence audit

**Files:**
- Create under ignored `results/`: seeded certificates and JSON metadata.
- Modify: `research_log.md`
- Modify: `results/round9_summary.md` only by adding a clearly labeled Round 10 section, or create `results/round10_summary.md` if the section exceeds one page.
- Modify: `README.md` only for a strict verified record or a material search-method result.

**Interfaces:**
- Consumes: the new CLI and the seed-2026082403 cap33/12-column boundary state.
- Produces: reproducible Round 10 evidence and, if found, a dual-verified 13-bit candidate.

- [x] **Step 1: Run four 500-step empty1 seeds**

Use source
`results/round10_sampled_cap32_empty1_from_record_batch1/*seed2026082403.txt`,
cap32, target 13, `neighbor_limit=30`, `pair_attempt_limit=64`, temperatures
0.35 to 0.00005, and seeds `2026082411` through `2026082414`.

- [x] **Step 2: Exactly inspect every strict proxy improvement**

For each output with lower `L` or equal `L` and lower `G`, run
`character_search.py` at caps 26 through the reported `L`.  Record exact
minimum columns and never infer feasibility from greedy coverage alone.

- [x] **Step 3: Independently verify any exact 13-column embedding**

If `character_search.py` writes a 13-bit family, run both:

```bash
python3.13 verifier.py CANDIDATE --expected-size 53 --max-frequency CAP
python3.13 independent_verifier.py CANDIDATE --expected-size 53 --max-frequency CAP
```

Compute `Delta=2*max_frequency-53`.  Only `Delta<0` at cap26 is a Frankl
counterexample.

- [x] **Step 4: Run an empty0 diagnostic batch if empty1 has no cap32 hit**

Use the best empty0 structural source at cap34, target cap33, two 300-step
seeds, and the same sampling/temperature settings.  This covers both empty
branches heuristically without merging their states.

- [x] **Step 5: Log exact evidence classes and verify the repository**

Record every seed, source hash, parameters, elapsed time, `L`, `G`, exact
embedding threshold, verifier result, and failure branch.  Label sampled
search as heuristic, completed local scans as fixed-center computation, and
CEGAR/DRAT status separately.  Run the full test suite and `make verify-best`
before committing.
