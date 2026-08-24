# Threshold-Crossing Ranking Design

**Date:** 2026-08-25

## Observation

Round 10 minimized the exact tuple

`(L-cap excess, G-k excess, L, G, target gap, barrier, uncovered, ...)`.

At the empty1 `L=33` plateau both `G=10` and `G=12` already satisfy the
13-column requirement.  Ranking raw `G` before cap32 metrics therefore moved
from 11 to 10 cap32-eligible principal characters without improving `L`.
This is reproducible heuristic evidence, not a mathematical monotonicity
claim.

## Safe objective change

Retain the two feasibility defects first, but move raw `G` behind every
cap-specific crossing metric:

`(max(0,L-cap), max(0,G-k), L, target gap, target barrier,`
` target uncovered, target separator pressure, character pressure, G,`
` -eligible)`.

This does not change the proved meaning of `L` or the greedy upper-bound
meaning of `G`.  It only changes heuristic ranking.  A proposal with `G>k`
still loses before all cap-specific tie breakers; once both covers fit within
`k`, reducing raw `G` is treated as redundancy rather than progress toward a
lower frequency cap.

Use the analogous component order in the bounded Metropolis surrogate.  Best
retention continues to use only the integer tuple.  The historical
`sampled-character-anneal` branch and its RNG sequence must remain unchanged.
Every future embedding JSON record must include
`"objective_version": "threshold-crossing-v2"` so records cannot silently mix
the two rankings.

## Verification

Add a focused ordering test with equal `L`: a `G=12`, 11-eligible proposal
must beat a `G=10`, 10-eligible proposal when both `G<=13`; a `G=14` proposal
must still lose to a `G=13` proposal.  Run the full suite and a historical-mode
golden comparison before m=13 experiments.  Any output remains heuristic
until exact character embedding and both independent bitset verifiers pass.
