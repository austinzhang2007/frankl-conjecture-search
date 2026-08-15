# Candidate-Centered Exact LNS Design

## Goal

Search exact Hamming neighborhoods of the current \(m=13,n=53\) record for
families with successively lower maximum frequency, while retaining lazy
union-closure constraints and the two independent certificate verifiers.

## Model

For every \(S\subseteq[13]\), use a binary variable \(x_S\).  The fixed target
constraints remain
\[
\sum_Sx_S=53,\qquad
\sum_{S\ni i}x_S\le q,\qquad
x_\varnothing\in\{0,1\}.
\]

For the incumbent family \(\mathcal F_0\) and swap radius \(r\), add
\[
\sum_{S\in\mathcal F_0}x_S\ge53-r.
\]
Because the target cardinality is fixed, this is exactly the condition that
at most \(r\) old members are deleted and at most \(r\) new members are
inserted.  It covers all simultaneous \(k\)-swaps for \(k\le r\), including
moves that cannot be decomposed into closure-preserving one- or two-swaps.

The solver begins without all \(O(4^m)\) closure rows.  Whenever a candidate
contains \(A,B\) but omits \(A\cup B\), it adds the globally valid row
\[
x_A+x_B-x_{A\cup B}\le1
\]
and resolves.  A candidate is returned only when no integer-bitset closure
violation remains.

## Symmetry and reductions

No frequency ordering or lexicographic element symmetry is imposed: a
Hamming ball around a labelled incumbent is not invariant under relabelling,
so those constraints could delete every nearby representative.

For \(m=13\), the already certified \(m\le12\) boundary permits the existing
minimum-universe reductions: every label is used, element columns are
distinct, the full universe is selected, and nonempty members of size one or
two are excluded.  Separation uses the symmetric XOR witness, not the
directional form that depends on frequency ordering.

## Interface and evidence

`solve_lns_cegar(initial_family, universe_size, frequency_cap, include_empty,
max_changes, ...)` returns the existing `ExactResult`.  `feasible` includes a
fully closed family within the stated radius.  `infeasible` or a solver limit
is only a solver result; without DRAT/LRAT or an equivalent certificate it is
not reported as a finite-range proof.

Tests cover radius zero, radius validation, wrong branch/size rejection, and
the distance bound on every returned family.  Experiments descend from cap 32
and expand radii only after smaller balls fail to produce a verified
candidate.

## Architecture pivot after profiling

The MILP implementation reached 22,426 closure cuts after 300 rounds but
restarted HiGHS on every round.  An incremental MiniCard implementation
retained clauses, but both sequential and native cardinality variants spent
more than two minutes in bounded oracle calls before producing a CEGAR
candidate.  These are performance limits, not infeasibility results.

For radius three, use a complete combinatorial alternative.  Enumerate all
three-member deletion sets whose removal leaves a union-closed base
\(\mathcal G\).  For a seed set \(S\), compute its relative extension by
repeatedly adding every missing union involving a new set.  Abort when more
than three new sets are forced, a deleted member is forced back, or an
element's residual frequency capacity is exceeded.  A canonical DFS beginning
with the numerically least new member enumerates every three-set extension
exactly.  Small-universe tests compare the extension list with brute-force
combinations.
