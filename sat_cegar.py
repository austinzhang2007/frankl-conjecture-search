#!/usr/bin/env python3
"""Incremental native-cardinality SAT/CEGAR search for fixed (m,n)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys
import time


PROJECT_ROOT = Path(__file__).resolve().parent
VENDOR = PROJECT_ROOT / ".vendor"
if str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

from pysat.card import CardEnc, EncType  # noqa: E402
from pysat.solvers import Solver  # noqa: E402

from exact_search import (  # noqa: E402
    _read_cut_cache,
    _write_cut_cache,
    find_union_violations,
    swap_distance,
)


@dataclass(frozen=True)
class SatCegarResult:
    status: str
    family: tuple[int, ...] | None
    rounds: int
    cuts: int
    elapsed_seconds: float


def build_atleast_cnf(literals: list[int], bound: int, top_id: int):
    return CardEnc.atleast(
        lits=literals,
        bound=bound,
        top_id=top_id,
        encoding=EncType.seqcounter,
    )


def add_native_atleast(solver, literals: list[int], bound: int) -> None:
    """Add sum(literals) >= bound as a native at-most on their negations."""
    if bound < 0 or bound > len(literals):
        raise ValueError("atleast bound is outside the literal range")
    solver.add_atmost([-literal for literal in literals], len(literals) - bound)


def solve_sat_cegar(
    universe_size: int,
    family_size: int,
    frequency_cap: int,
    include_empty: bool,
    max_rounds: int,
    minimum_cap_frequency_elements: int = 0,
    cut_cache: Path | None = None,
    exact_cap_frequency_elements: int | None = None,
    minimal_universe_reductions: bool = False,
    conflict_budget: int | None = None,
) -> SatCegarResult:
    subset_count = 1 << universe_size
    if conflict_budget is not None and conflict_budget <= 0:
        raise ValueError("conflict budget must be positive")
    if not 0 <= minimum_cap_frequency_elements <= universe_size:
        raise ValueError("minimum cap-frequency element count is out of range")
    if exact_cap_frequency_elements is not None and not (
        0 <= exact_cap_frequency_elements <= universe_size
    ):
        raise ValueError("exact cap-frequency element count is out of range")
    if (
        exact_cap_frequency_elements is not None
        and minimum_cap_frequency_elements > exact_cap_frequency_elements
    ):
        raise ValueError("exact cap-frequency count is below the minimum")
    required_cap_elements = (
        exact_cap_frequency_elements
        if exact_cap_frequency_elements is not None
        else minimum_cap_frequency_elements
    )
    selection_variables = list(range(1, subset_count + 1))
    started = time.monotonic()
    cuts = _read_cut_cache(cut_cache, universe_size)
    atleast = build_atleast_cnf(
        selection_variables, family_size, subset_count
    )

    with Solver(name="minicard") as solver:
        solver.add_clause([1 if include_empty else -1])
        solver.add_atmost(selection_variables, family_size)
        solver.append_formula(atleast.clauses)
        for element in range(universe_size):
            containing = [
                subset + 1
                for subset in range(subset_count)
                if subset & (1 << element)
            ]
            element_cap = (
                frequency_cap - 1
                if exact_cap_frequency_elements is not None
                and element >= exact_cap_frequency_elements
                else frequency_cap
            )
            solver.add_atmost(containing, element_cap)
            if element < required_cap_elements:
                add_native_atleast(solver, containing, frequency_cap)
            if minimal_universe_reductions:
                solver.add_clause(containing)
        if minimal_universe_reductions:
            for left_element in range(universe_size):
                for right_element in range(left_element + 1, universe_size):
                    solver.add_clause(
                        [
                            subset + 1
                            for subset in range(subset_count)
                            if bool(subset & (1 << left_element))
                            != bool(subset & (1 << right_element))
                        ]
                    )
            solver.add_clause([subset_count])
            for subset in range(1, subset_count):
                if subset.bit_count() <= 2:
                    solver.add_clause([-(subset + 1)])
        for left, right, union in sorted(cuts):
            solver.add_clause([-(left + 1), -(right + 1), union + 1])
        _write_cut_cache(cut_cache, cuts)

        for round_number in range(1, max_rounds + 1):
            if conflict_budget is None:
                status = solver.solve()
            else:
                solver.conf_budget(conflict_budget)
                status = solver.solve_limited()
            if status is None:
                _write_cut_cache(cut_cache, cuts)
                return SatCegarResult(
                    "solver_limit",
                    None,
                    round_number,
                    len(cuts),
                    time.monotonic() - started,
                )
            if not status:
                _write_cut_cache(cut_cache, cuts)
                return SatCegarResult(
                    "infeasible",
                    None,
                    round_number,
                    len(cuts),
                    time.monotonic() - started,
                )
            positive = {
                literal for literal in solver.get_model() if literal > 0
            }
            family = tuple(
                subset
                for subset in range(subset_count)
                if subset + 1 in positive
            )
            violations = find_union_violations(family)
            if not violations:
                _write_cut_cache(cut_cache, cuts)
                return SatCegarResult(
                    "feasible",
                    family,
                    round_number,
                    len(cuts),
                    time.monotonic() - started,
                )
            for left, right, union in violations:
                cut = (left, right, union)
                if cut in cuts:
                    continue
                cuts.add(cut)
                solver.add_clause(
                    [-(left + 1), -(right + 1), union + 1]
                )
            _write_cut_cache(cut_cache, cuts)

    _write_cut_cache(cut_cache, cuts)
    return SatCegarResult(
        "round_limit",
        None,
        max_rounds,
        len(cuts),
        time.monotonic() - started,
    )


def solve_sat_lns_cegar(
    initial_family: tuple[int, ...],
    universe_size: int,
    frequency_cap: int,
    include_empty: bool,
    max_changes: int,
    max_rounds: int,
    minimal_universe_reductions: bool = True,
    conflict_budget: int | None = None,
) -> SatCegarResult:
    """Incrementally search a labelled Hamming ball around one family."""
    source = tuple(initial_family)
    members = tuple(sorted(set(source)))
    subset_count = 1 << universe_size
    if len(members) != len(source):
        raise ValueError("initial family members must be distinct")
    if not members:
        raise ValueError("initial family must be nonempty")
    if any(member < 0 or member >= subset_count for member in members):
        raise ValueError("initial family member is outside the universe")
    if (0 in members) != include_empty:
        raise ValueError("initial family is in the wrong empty-set branch")
    if max_changes < 0 or max_changes > len(members):
        raise ValueError("max_changes must lie between zero and the family size")
    if conflict_budget is not None and conflict_budget <= 0:
        raise ValueError("conflict_budget must be positive")
    if find_union_violations(members):
        raise ValueError("initial family is not union-closed")

    family_size = len(members)
    selection_variables = list(range(1, subset_count + 1))
    started = time.monotonic()
    cuts: set[tuple[int, int, int]] = set()
    budget_exhaustions = 0

    with Solver(name="minicard") as solver:
        solver.add_clause([1 if include_empty else -1])
        solver.add_atmost(selection_variables, family_size)
        add_native_atleast(solver, selection_variables, family_size)
        add_native_atleast(
            solver,
            [member + 1 for member in members],
            family_size - max_changes,
        )
        for element in range(universe_size):
            containing = [
                subset + 1
                for subset in range(subset_count)
                if subset & (1 << element)
            ]
            solver.add_atmost(containing, frequency_cap)
            if minimal_universe_reductions:
                solver.add_clause(containing)
        if minimal_universe_reductions:
            for left_element in range(universe_size):
                for right_element in range(left_element + 1, universe_size):
                    solver.add_clause(
                        [
                            subset + 1
                            for subset in range(subset_count)
                            if bool(subset & (1 << left_element))
                            != bool(subset & (1 << right_element))
                        ]
                    )
            solver.add_clause([subset_count])
            for subset in range(1, subset_count):
                if subset.bit_count() <= 2:
                    solver.add_clause([-(subset + 1)])

        for round_number in range(1, max_rounds + 1):
            if conflict_budget is None:
                status = solver.solve()
            else:
                solver.conf_budget(conflict_budget)
                status = solver.solve_limited()
            if status is None:
                budget_exhaustions += 1
                continue
            if not status:
                return SatCegarResult(
                    "infeasible",
                    None,
                    round_number,
                    len(cuts),
                    time.monotonic() - started,
                )
            positive = {
                literal for literal in solver.get_model() if literal > 0
            }
            family = tuple(
                subset
                for subset in range(subset_count)
                if subset + 1 in positive
            )
            violations = find_union_violations(family)
            if not violations:
                if swap_distance(members, family) > max_changes:
                    return SatCegarResult(
                        "numerical_stall",
                        family,
                        round_number,
                        len(cuts),
                        time.monotonic() - started,
                    )
                return SatCegarResult(
                    "feasible",
                    family,
                    round_number,
                    len(cuts),
                    time.monotonic() - started,
                )
            for left, right, union in violations:
                cut = (left, right, union)
                if cut in cuts:
                    continue
                cuts.add(cut)
                solver.add_clause(
                    [-(left + 1), -(right + 1), union + 1]
                )

    return SatCegarResult(
        "solver_limit" if budget_exhaustions else "round_limit",
        None,
        max_rounds,
        len(cuts),
        time.monotonic() - started,
    )


def _write_certificate(
    path: Path, family: tuple[int, ...], universe_size: int
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(f"{member:0{universe_size}b}" for member in family) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--universe-size", type=int, default=13)
    parser.add_argument("--family-size", type=int, default=51)
    parser.add_argument("--frequency-cap", type=int, default=25)
    parser.add_argument("--max-rounds", type=int, default=10_000)
    parser.add_argument(
        "--minimum-cap-frequency-elements", type=int, default=0
    )
    parser.add_argument("--cut-cache", type=Path)
    parser.add_argument("--exact-cap-frequency-elements", type=int)
    parser.add_argument("--minimal-universe-reductions", action="store_true")
    parser.add_argument("--conflict-budget", type=int)
    parser.add_argument(
        "--output-directory", type=Path, default=Path("results/sat_cegar")
    )
    args = parser.parse_args()

    summaries = []
    for include_empty in (False, True):
        result = solve_sat_cegar(
            args.universe_size,
            args.family_size,
            args.frequency_cap,
            include_empty,
            args.max_rounds,
            args.minimum_cap_frequency_elements,
            args.cut_cache,
            args.exact_cap_frequency_elements,
            args.minimal_universe_reductions,
            args.conflict_budget,
        )
        summary = {
            "universe_size": args.universe_size,
            "family_size": args.family_size,
            "frequency_cap": args.frequency_cap,
            "conflict_budget": args.conflict_budget,
            "include_empty": include_empty,
            "status": result.status,
            "rounds": result.rounds,
            "cuts": result.cuts,
            "elapsed_seconds": result.elapsed_seconds,
        }
        summaries.append(summary)
        print(
            f"empty={int(include_empty)} status={result.status} "
            f"rounds={result.rounds} cuts={result.cuts} "
            f"seconds={result.elapsed_seconds:.3f}",
            flush=True,
        )
        if result.family is not None:
            _write_certificate(
                args.output_directory
                / (
                    f"m{args.universe_size}_n{args.family_size}"
                    f"_cap{args.frequency_cap}"
                    f"_empty{int(include_empty)}.txt"
                ),
                result.family,
                args.universe_size,
            )
    args.output_directory.mkdir(parents=True, exist_ok=True)
    (
        args.output_directory
        / (
            f"m{args.universe_size}_n{args.family_size}"
            f"_cap{args.frequency_cap}_summary.json"
        )
    ).write_text(
        json.dumps(summaries, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
