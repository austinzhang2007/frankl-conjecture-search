# Sampled character two-swap annealing

## Purpose

The exact two-swap neighbor scan takes roughly 28--39 seconds per state at
`m=13,n=53`.  Its bottleneck is repeating the full `2^13` completion scan
for every pair-removable deletion.  This design increases heuristic
throughput without weakening the validity checks applied to returned
families.

## State and hard invariants

Every state is a 53-member union-closed family on 13 bit positions.  The
selected empty-set branch is fixed, the full union is retained, and the
search rejects proposals with unused elements, identical element columns,
or nonempty members of size at most two.  Those structural restrictions are
used only inside this minimum-universe heuristic search; they are not added
to the unrestricted exact model.

## Sampled move

At each iteration:

1. Shuffle all unordered pairs of unprotected family members using the
   recorded PRNG seed.
2. Test at most `pair_attempt_limit` pairs.  A pair is eligible only when
   deleting it leaves a union-closed base.
3. For the first eligible pair that has valid neighbors, enumerate every
   legal two-set completion with `admissible_pair_replacements`.
4. Check the completed family's structural invariants and retain the best
   `neighbor_limit` proposals under the principal-character objective.
5. Choose uniformly from that retained pool and apply the existing
   temperature-dependent Metropolis rule.

The move samples deletion pairs, so failure to improve is only heuristic
evidence.  For the sampled pair, however, completion enumeration and all
hard checks are exhaustive.

## Barrier-aware objective

The first 1,000-step batch exposed a defect in ranking only by the number of
uncovered row pairs.  Starting from 14 pairs whose cheapest separators all
had frequency 37, it found families with 9 and 5 pairs, but their hardest
cheapest separators had frequencies 47 and 51.  Those were surface
improvements and structural regressions.

For each row pair not separated by the currently eligible characters, define
`d(A,B)` as the minimum frequency of any principal character separating
the pair.  The revised exact tuple is:

`(max(0, 13-eligible), max(d-cap), uncovered pairs,`
` sum(d-cap)^2, character pressure, -eligible)`.

The conflict metric is cross-checked against a brute-force scan over every
row pair and every principal character on the small test family.  The CLI
mode `sampled-character-anneal` writes the best visited family as
fixed-width bitsets plus JSON containing source, seed, iteration count,
temperatures, neighborhood limits, move counts, barrier metrics, character
metrics, and elapsed time.  Any prospective 13-column embedding must
subsequently pass both independent bitset verifiers.
