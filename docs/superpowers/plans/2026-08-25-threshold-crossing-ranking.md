# Threshold-Crossing Ranking Implementation Plan

**Goal:** Reorder the embedding annealer only after greedy cover feasibility
so the search targets a cap32 crossing instead of surplus cover compression.

- [x] Add a failing integer-key ordering regression test.
- [x] Reorder `_embedding_objective_key` and its Metropolis surrogate.
- [x] Run focused tests, the full suite, compilation, and diff checks.
- [x] Run two or more deterministic 500-step empty1 seeds from the
  seed2026082403 boundary state; inspect every strict `L` improvement exactly.
- [x] If no cap32 hit, run at least two empty0 diagnostics at target cap33.
- [x] Continue both exact CEGAR empty-set branches from the shared audited cut
  cache and re-audit the final cache.
- [x] Add an independent integer/bitset exhaustive principal-cover verifier and
  certify the Round 10 minimum-column claims without trusting HiGHS status.
- [x] Record seeds, timing, hashes, exact checks, verifier results, and strict
  evidence classes; obtain independent review and update GitHub.
