# Character two-swap annealing design

## Goal

Add a reproducible stochastic search mode that can cross local plateaus in the
principal-character objective while preserving family size, union closure, the
chosen empty-set branch, the full universe, full label use, separating columns,
and the absence of nonempty members of size at most two.

## Alternatives considered

1. **Anneal over a bounded exact-neighbor pool (selected).** For every current
   family, reuse `best_two_swap_neighbors` to enumerate the complete two-swap
   neighborhood and retain its best `neighbor_limit` character-ranked
   endpoints. Select one endpoint with a seeded RNG and accept uphill moves by
   the Metropolis rule. This reuses the already cross-checked neighborhood and
   incremental character calculations.
2. Randomly sample deletion and insertion pairs. This is faster per step but
   produces many invalid proposals and makes the proposal distribution harder
   to audit.
3. Increase beam width and depth. This remains deterministic, but Round 8 spent
   3,360.990 seconds on 21,300 retained neighbors without improving the
   13-character/14-uncovered-pair platform.

## Objective and acceptance

The exact comparison key is

```text
(max(0, target_characters - eligible),
 uncovered_character_pairs,
 character_pressure,
 -eligible)
```

The Metropolis energy is a normalized mixed-radix representation of this key.
Bounds derived from `target_size`, `frequency_cap`, and
`target_characters` ensure that a one-unit improvement in an earlier
component dominates all later components. At temperature `T`, a proposal
with energy increase `d>0` is accepted with probability `exp(-d/T)`.

Each iteration expands one exact two-swap neighborhood, samples uniformly from
the retained pool, and records attempted and accepted moves. The best family is
ranked by the exact tuple, not by floating-point energy.

## Interface and output

- Function: `character_two_swap_anneal(..., seed, iterations,
  neighbor_limit, initial_temperature, final_temperature)`.
- CLI: `--search-mode character-anneal`; requires
  `--principal-character-cap`, `--seeds`, and existing temperature,
  iteration, target, and neighbor-limit flags.
- One bitset certificate and JSON metadata file per seed. Metadata includes the
  seed, character metrics, attempted/accepted moves, temperatures, and elapsed
  time.

## Validation

- Unit test deterministic results for a fixed seed and verify every hard
  invariant.
- Unit test rejection of nonpositive temperatures.
- CLI test verifies certificate and JSON creation.
- Run the complete 121-test-or-higher suite before experiments.
- Any coordinate family produced by a later character embedding must still pass
  `verifier.py` and `independent_verifier.py`.

## Scope

This is a heuristic search operator. A negative search result is not a finite
range proof, and a low-character-frequency abstract endpoint is not a
counterexample until it is embedded and passes both bitset verifiers with
\(\Delta<0\).
