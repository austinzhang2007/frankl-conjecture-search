# Round 9 reproducibility summary

This tracked summary records the small metadata needed to reproduce the
ignored local certificates. None of the entries below is a Frankl
counterexample or a global impossibility certificate.

## Literature status

Checked through 2026-08-24 against the original arXiv records. Bouchard's
`arXiv:2607.26425` (submitted 2026-07-29) remains the newest directly
relevant preprint found; it proves a chain supersaturation theorem and does
not settle Frankl's conjecture. The main search grid remains
`m=13,n=53,cap=26`.

## Barrier-aware sampled search

The exact ranking tuple is
`(target-character gap, separator barrier excess, uncovered row pairs,`
` separator excess-square sum, character pressure, -eligible characters)`.

| branch/cap | seed | iterations | accepted | eligible | uncovered | barrier | sep. pressure | char. pressure | seconds | certificate SHA-256 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| empty1/cap32 | 2026081641 | 500 | 77 | 13 | 14 | 5 | 350 | 0 | 161.468 | `4c9716a71f3c41e0a4997db9bc9b840303fb88924121eb33fadc007db41af2c5` |
| empty1/cap32 | 2026081642 | 500 | 70 | 13 | 14 | 5 | 350 | 0 | 178.301 | `4c9716a71f3c41e0a4997db9bc9b840303fb88924121eb33fadc007db41af2c5` |
| empty0/cap33 | 2026081652 | 500 | 49 | 13 | 15 | 7 | 553 | 0 | 199.371 | `3c18c43f89e4d31536db159236ab0cd0d633444c0817f17386b4a5a490eba3d2` |
| empty1/cap26 | 2026081671 | 500 | 333 | 4 | 247 | 14 | 27,273 | 1,270 | 2172.600 | `34dcb9f55222b9370a774873600410bfa27c04039cb889d42283f70eeeec44fb` |
| empty1/cap26 | 2026081672 | 500 | 316 | 3 | 452 | 12 | 43,438 | 1,315 | 1239.553 | `f81985f9427bd1a908f7f76702ccebd808d2b5a41c1eb77051b325e52218bd72` |

The cap26 source had zero eligible characters. The two last rows therefore
break that heuristic plateau, but exact principal-character embedding still
needs cap40 and cap41 respectively.

Example reproduction command:

```bash
PYTHONPATH=.vendor python3.13 swap_search.py \
  results/character_descent_m13_n53_cap26_eligible0_pressure290_empty1.txt \
  --target-size 53 --include-empty \
  --search-mode sampled-character-anneal \
  --principal-character-cap 26 --principal-character-target 13 \
  --iterations 500 --neighbor-limit 30 --pair-attempt-limit 64 \
  --minimum-weight 3 --initial-temperature 0.35 \
  --final-temperature 0.00005 --seeds 2026081671 2026081672 \
  --output-directory results/round9_barrier_sampled_cap26_empty1_batch1
```

## Directed exact local branch

For the empty-set cap32 center, all 14 uncovered row pairs share source
witness `1111110111111` (8127) at frequency 37. Requiring that witness to
reach cap32 in exactly five member changes yielded:

- 24,712 / 24,712 closed deletion bases covered in two disjoint segments;
- 73 + 76 = 149 threshold-feasible complete extensions;
- at most 12 eligible cap32 characters;
- zero embedding attempts and no candidate.

This exhausts only that fixed-center, fixed-witness, radius-five branch.

## Exact CEGAR continuation

Starting from 473,805 globally valid closure cuts, one 120-second-bounded
round per empty-set branch ended at `round_limit` after finding genuine
closure violations. No closed candidate or UNSAT result was produced.

- empty0: 89.421 seconds, cache at 475,025 cuts;
- empty1: 77.744 seconds, final shared cache at 476,219 cuts;
- independent cache audit: 476,219 lines, 476,219 unique valid
  `u=a|b` triples, zero malformed triples;
- SHA-256:
  `56955e3c0f6db5cdc135adafcb07df0ddac4c1cc9a2d38f7161288d9e344bd7d`.

The cut cache is a collection of valid clauses, not an UNSAT certificate.
