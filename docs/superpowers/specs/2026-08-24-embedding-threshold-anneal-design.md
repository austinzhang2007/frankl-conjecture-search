# Embedding-threshold sampled annealing

## Purpose and evidence

Round 9 ranked a fixed abstract union-semilattice first by the number of
principal characters whose frequency is at most the requested cap.  That
metric can point away from a 13-column embedding: the cap26 source has exact
embedding threshold 37, while the two states with four and three cap26
characters have thresholds 40 and 41.  A new heuristic mode must rank the
necessary embedding threshold directly while preserving every validity check
and every historical mode.

## Mathematical metric

For a 53-member finite join-semilattice `F`, the principal character indexed
by `t in F` is `c_t(A)=1` exactly when `A` is not below `t`.  Its frequency is
`p_t = |F|-|down(t)|`.  These characters include every binary join
homomorphism: the zero fibre of such a homomorphism is a finite principal
join-ideal.

For target column count `k`, define:

- `q_k`: the kth-smallest positive principal-character frequency;
- `s`: over all distinct rows `A,B`, the maximum of the minimum frequency of
  a principal character that separates `A` and `B`;
- `L=max(q_k,s)`.

Every separating embedding by `k` distinct characters with maximum frequency
`c` satisfies `c>=q_k` because it needs `k` available characters, and `c>=s`
because every row pair needs a separator.  Therefore `c>=L`.  The existing
conflict routine computes `s-q_k` as its barrier excess at cap `q_k`, so `L`
can be evaluated without a MILP.

At cap `L`, a deterministic greedy set cover repeatedly selects the eligible
character covering the largest number of uncovered row pairs, breaking ties
by the sorted witness index.  Its selected column count `G` is an upper bound
on the exact minimum.  Thus `L<=cap` and `G<=k` is a sufficient heuristic
certificate that an exact `k`-column embedding should exist after padding
with distinct eligible characters; the existing exact MILP remains the
authority.

## Search objective

Add `sampled-embedding-anneal` without changing
`sampled-character-anneal`.  Candidate ranking is the exact tuple

`(max(0,L-cap), max(0,G-k), L, G, target character gap, target barrier,`
` target uncovered pairs, target separator pressure, character pressure,`
` -eligible characters)`.

The first two components drive the two independently necessary goals.  The
remaining cap-specific metrics guide ties.  Best-state retention always uses
this integer tuple; Metropolis acceptance may use a bounded floating-point
surrogate and is never evidence of optimality.

To control cost, each sampled deletion pair exhaustively enumerates its legal
two-insertion completions, computes `L` for all of them, and performs one
coarse sort by

`(max(0,L-cap), L, target character gap, character pressure, -eligible)`.

Only the first `4*neighbor_limit` proposals then receive the more expensive
target-conflict metrics and greedy cover `G`; the full integer objective
reduces that pool to `neighbor_limit`.  Sampling still concerns deletion
pairs only, so the optimization defers expensive scoring without dropping a
completion before the proved lower bound and cheap metrics have been checked.

## Interfaces and artifacts

- `TwoSwapNeighbor` and `CharacterAnnealResult` gain optional
  `embedding_cap_lower_bound` and `greedy_cover_columns` fields.
- `_principal_embedding_lower_bound(family, frequencies, target_characters)`
  returns the proved integer lower bound `L`.
- `_greedy_principal_cover_indices(family, frequencies, cap)` returns the
  deterministic selected witness indices; their count is `G`.  It raises on
  inconsistent frequency alignment or a cap that cannot separate the rows.
- `sampled_character_two_swap_anneal(..., embedding_first=False)` preserves
  the old seeded behavior by default.  The new CLI mode passes
  `embedding_first=True`.
- New certificate stems and JSON metadata record `L`, `G`, all old barrier
  metrics, seed, temperatures, sampling limits, move counts, and elapsed time.

Every emitted abstract state must retain size, union closure, the selected
empty-set branch, the full union, used and separating current coordinates,
and no nonempty member of weight at most two.  These are heuristic search
filters, not restrictions on the exact global model.

## Verification and evidence classification

Small tests compare `L` with a brute-force scan over all row pairs and
principal-character frequencies, verify the greedy cover actually separates
every row, and check deterministic seeded search plus CLI metadata.  Existing
mode reproducibility tests must stay green.

For every strict m=13 improvement, run `minimum_character_embedding` at the
reported threshold.  Any resulting 13-bit family must then pass both
independent integer/bitset verifiers.  Search scores, `L`, and greedy coverage
are heuristic evidence only.  No negative run is an UNSAT result, and no
local enumeration is a global proof.
