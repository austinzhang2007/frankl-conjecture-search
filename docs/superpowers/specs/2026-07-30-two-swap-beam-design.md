# Two-Swap / Beam Search Design

## Goal

Extend the fixed-size search from one-for-one swaps to exact two-for-two
closure-preserving moves, then use a bounded beam to cross the current
\((\Delta,P)=(17,749)\) one-swap local minimum at \(m=13,n=53\).

## Mathematical neighborhood

Let \(\mathcal F\) be union-closed and choose protected members
\(\varnothing\) (in the empty branch) and \([m]\).  A genuine two-swap removes
distinct unprotected \(B,C\) and inserts two distinct new sets \(S,T\), neither
already in \(\mathcal F\).

Put \(\mathcal G=\mathcal F\setminus\{B,C\}\).  If the final family does not
reinsert \(B\) or \(C\), then \(\mathcal G\) must itself be union-closed:
otherwise two retained members have union \(B\) or \(C\), which the two new,
different sets cannot repair.  Thus deletion pairs can be enumerated exactly
by checking closure of \(\mathcal G\).

For a proposed \(S\), define
\[
M(S)=\{S\cup A:A\in\mathcal G\}\setminus(\mathcal G\cup\{S\}).
\]
In a two-set completion \(\mathcal G\cup\{S,T\}\), every value in \(M(S)\)
must equal \(T\).  Therefore \(|M(S)|>1\) is impossible, \(|M(S)|=1\)
forces \(T\), and \(|M(S)|=0\) means \(S\) is individually admissible and can
be paired with another individually admissible set.  A final direct closure
check removes all residual cases.  Enumerating all \(S\subseteq[m]\) and all
deletion pairs is consequently complete for genuine two-swaps.

Moves that reinsert one deleted member reduce to an ordinary one-swap and are
already covered by `swap_search.py`; they are deliberately excluded here.

## Components

- `pair_removable_members`: enumerate all protected-respecting deletion pairs
  whose removal leaves a union-closed family.
- `admissible_pair_replacements`: enumerate every unordered new-set pair that
  completes one residual family to a union-closed family.
- `best_two_swap_neighbors`: stream the exact neighborhood, enforce the
  existing hard structural invariants, deduplicate endpoints, and retain only
  the best requested number under
  \((\Delta,P,\text{family bitsets})\).
- `two_swap_beam_search`: expand a bounded frontier for a fixed number of
  depths.  The initial family remains eligible, while worse intermediate
  states may survive in other beam slots and lead to later improvements.

All randomness is optional and seeded; the exact neighbor generator and its
ranking are deterministic.  Certificates are ordinary 13-bit family files
and remain subject to both existing independent verifiers.

## Safety and validation

Every returned endpoint must have the original size, the requested empty-set
branch, the full universe, pairwise union closure, all elements used,
separating incidence columns, and no nonempty member of size one or two.
Tests cover exact pair removability, forced paired additions, completeness
against brute force on a small universe, deterministic ranking, and beam hard
invariants.  Experimental records are heuristic evidence only; no search
failure is an unsatisfiability certificate.

