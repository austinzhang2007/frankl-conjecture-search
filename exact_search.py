#!/usr/bin/env python3
"""MILP/CEGAR models for union-closed counterexample searches."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import time
from typing import Iterable

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix


@dataclass(frozen=True)
class ExactResult:
    status: str
    family: tuple[int, ...] | None
    rounds: int
    cuts: int
    elapsed_seconds: float
    solver_message: str


def permute_mask(mask: int, left_element: int, right_element: int) -> int:
    """Swap two bit positions in one subset mask."""
    left = (mask >> left_element) & 1
    right = (mask >> right_element) & 1
    if left != right:
        mask ^= (1 << left_element) | (1 << right_element)
    return mask


def is_adjacent_lex_leader(
    family: Iterable[int], universe_size: int, prefix_length: int | None = None
) -> bool:
    """Check x >=lex pi(x) for every adjacent element transposition."""
    variable_count = 1 << universe_size
    length = variable_count if prefix_length is None else min(
        variable_count, prefix_length
    )
    present = set(family)
    vector = tuple(int(subset in present) for subset in range(length))
    for element in range(universe_size - 1):
        permuted = tuple(
            int(permute_mask(subset, element, element + 1) in present)
            for subset in range(length)
        )
        if vector < permuted:
            return False
    return True


def is_frequency_singleton_lex_leader(
    family: Iterable[int], universe_size: int
) -> bool:
    """Check descending lexicographic order of (frequency, singleton-selected)."""
    present = set(family)
    keys = []
    for element in range(universe_size):
        frequency = sum(
            bool(member & (1 << element)) for member in present
        )
        keys.append((frequency, int((1 << element) in present)))
    return all(keys[index] >= keys[index + 1] for index in range(len(keys) - 1))


def find_union_violations(family: Iterable[int]) -> list[tuple[int, int, int]]:
    """Return unique violated x_a + x_b - x_(a|b) <= 1 constraints."""
    members = sorted(set(family))
    present = set(members)
    violations: list[tuple[int, int, int]] = []
    for left_index, left in enumerate(members):
        for right in members[left_index + 1 :]:
            union = left | right
            if union != left and union != right and union not in present:
                violations.append((left, right, union))
    return violations


def _read_cut_cache(
    path: Path | None, universe_size: int
) -> set[tuple[int, int, int]]:
    """Read and validate globally valid union-closure clauses."""
    if path is None or not path.exists():
        return set()
    limit = 1 << universe_size
    cuts: set[tuple[int, int, int]] = set()
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        fields = line.split()
        try:
            left, right, union = map(int, fields)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"cut cache line {line_number} must contain three integers"
            ) from error
        if (
            len(fields) != 3
            or not (0 <= left < right < limit)
            or union != left | right
            or union in {left, right}
        ):
            raise ValueError(
                f"cut cache line {line_number} is not a nontrivial union clause"
            )
        cuts.add((left, right, union))
    return cuts


def _write_cut_cache(
    path: Path | None, cuts: Iterable[tuple[int, int, int]]
) -> None:
    """Atomically persist a deterministic set of learned closure clauses."""
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        "".join(f"{left} {right} {union}\n" for left, right, union in sorted(cuts)),
        encoding="utf-8",
    )
    temporary.replace(path)


def swap_distance(left: Iterable[int], right: Iterable[int]) -> int:
    """Count members deleted from the left family."""
    return len(set(left) - set(right))


def directional_separation_violations(
    family: Iterable[int], universe_size: int
) -> tuple[tuple[int, int], ...]:
    """Return ordered element pairs lacking a set that contains i but not j."""
    members = tuple(set(family))
    return tuple(
        (left_element, right_element)
        for left_element in range(universe_size)
        for right_element in range(left_element + 1, universe_size)
        if not any(
            member & (1 << left_element)
            and not member & (1 << right_element)
            for member in members
        )
    )


def minimal_reduction_violations(
    family: Iterable[int], universe_size: int
) -> tuple[str, ...]:
    """Report failures of reductions valid for a minimum-universe counterexample."""
    members = tuple(sorted(set(family)))
    violations: list[str] = []
    frequencies = tuple(
        sum(bool(member & (1 << element)) for member in members)
        for element in range(universe_size)
    )
    if any(frequency == 0 for frequency in frequencies):
        violations.append("unused_element")

    signatures = []
    for element in range(universe_size):
        signature = tuple(
            bool(member & (1 << element)) for member in members
        )
        signatures.append(signature)
    if len(set(signatures)) != len(signatures):
        violations.append("nonseparating_pair")

    if any(member and member.bit_count() <= 2 for member in members):
        violations.append("small_nonempty_member")
    if (1 << universe_size) - 1 not in members:
        violations.append("full_universe_absent")
    return tuple(violations)


def _append_row(
    rows: list[int],
    columns: list[int],
    values: list[float],
    lower: list[float],
    upper: list[float],
    coefficients: Iterable[tuple[int, float]],
    lower_bound: float,
    upper_bound: float,
) -> None:
    row = len(lower)
    for column, value in coefficients:
        if value:
            rows.append(row)
            columns.append(column)
            values.append(value)
    lower.append(lower_bound)
    upper.append(upper_bound)


def _append_minimal_universe_reductions(
    universe_size: int,
    frequency_rows: list[list[int]],
    rows: list[int],
    columns: list[int],
    values: list[float],
    lower: list[float],
    upper: list[float],
    directional_separation: bool,
) -> None:
    """Add reductions valid when every smaller universe is already certified."""
    variable_count = 1 << universe_size
    for containing in frequency_rows:
        _append_row(
            rows,
            columns,
            values,
            lower,
            upper,
            ((subset, 1.0) for subset in containing),
            1.0,
            np.inf,
        )
    for left_element in range(universe_size):
        for right_element in range(left_element + 1, universe_size):
            distinguishing = (
                subset
                for subset in range(variable_count)
                if (
                    (
                        bool(subset & (1 << left_element))
                        and not bool(subset & (1 << right_element))
                    )
                    if directional_separation
                    else (
                        bool(subset & (1 << left_element))
                        != bool(subset & (1 << right_element))
                    )
                )
            )
            _append_row(
                rows,
                columns,
                values,
                lower,
                upper,
                ((subset, 1.0) for subset in distinguishing),
                1.0,
                np.inf,
            )
    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        [((1 << universe_size) - 1, 1.0)],
        1.0,
        1.0,
    )
    for subset in range(1, variable_count):
        if subset.bit_count() <= 2:
            _append_row(
                rows,
                columns,
                values,
                lower,
                upper,
                [(subset, 1.0)],
                0.0,
                0.0,
            )


def _solve_binary_model(
    variable_count: int,
    row_data: tuple[list[int], list[int], list[float], list[float], list[float]],
    time_limit: float,
):
    rows, columns, values, lower, upper = row_data
    matrix = coo_matrix(
        (values, (rows, columns)), shape=(len(lower), variable_count)
    ).tocsr()
    return milp(
        c=np.zeros(variable_count, dtype=float),
        integrality=np.ones(variable_count, dtype=np.uint8),
        bounds=Bounds(0.0, 1.0),
        constraints=LinearConstraint(
            matrix, np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)
        ),
        options={
            "time_limit": time_limit,
            "mip_rel_gap": 0.0,
            "presolve": True,
        },
    )


def solve_fixed_cegar(
    universe_size: int,
    family_size: int,
    frequency_cap: int,
    include_empty: bool,
    max_rounds: int = 50,
    time_limit_per_round: float = 30.0,
    frequency_order: bool = True,
    minimal_universe_reductions: bool = False,
    cut_cache: Path | None = None,
    minimum_cap_frequency_elements: int = 0,
    exact_cap_frequency_elements: int | None = None,
) -> ExactResult:
    """Run a lazy union-closure MILP for one fixed (m,n,empty) branch."""
    started = time.monotonic()
    variable_count = 1 << universe_size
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
    if required_cap_elements and not frequency_order:
        raise ValueError(
            "frequency order is required to fix leading elements at the cap"
        )
    if exact_cap_frequency_elements is not None and not frequency_order:
        raise ValueError(
            "frequency order is required to fix the exact cap-frequency count"
        )
    rows: list[int] = []
    columns: list[int] = []
    values: list[float] = []
    lower: list[float] = []
    upper: list[float] = []

    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        ((subset, 1.0) for subset in range(variable_count)),
        family_size,
        family_size,
    )
    frequency_rows: list[list[int]] = []
    for element in range(universe_size):
        containing = [
            subset
            for subset in range(variable_count)
            if subset & (1 << element)
        ]
        frequency_rows.append(containing)
        _append_row(
            rows,
            columns,
            values,
            lower,
            upper,
            ((subset, 1.0) for subset in containing),
            -np.inf,
            frequency_cap,
        )
    if frequency_order:
        for element in range(universe_size - 1):
            coefficients = [(subset, 2.0) for subset in frequency_rows[element]]
            coefficients.extend(
                (subset, -2.0) for subset in frequency_rows[element + 1]
            )
            coefficients.append((1 << element, 1.0))
            coefficients.append((1 << (element + 1), -1.0))
            _append_row(
                rows,
                columns,
                values,
                lower,
                upper,
                coefficients,
                0.0,
                np.inf,
            )
    for element in range(required_cap_elements):
        _append_row(
            rows,
            columns,
            values,
            lower,
            upper,
            ((subset, 1.0) for subset in frequency_rows[element]),
            frequency_cap,
            frequency_cap,
        )
    if (
        exact_cap_frequency_elements is not None
        and exact_cap_frequency_elements < universe_size
    ):
        _append_row(
            rows,
            columns,
            values,
            lower,
            upper,
            (
                (subset, 1.0)
                for subset in frequency_rows[exact_cap_frequency_elements]
            ),
            -np.inf,
            frequency_cap - 1,
        )
    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        [(0, 1.0)],
        float(include_empty),
        float(include_empty),
    )
    if minimal_universe_reductions:
        _append_minimal_universe_reductions(
            universe_size,
            frequency_rows,
            rows,
            columns,
            values,
            lower,
            upper,
            frequency_order,
        )

    known_cuts = _read_cut_cache(cut_cache, universe_size)
    for left, right, union in sorted(known_cuts):
        _append_row(
            rows,
            columns,
            values,
            lower,
            upper,
            [(left, 1.0), (right, 1.0), (union, -1.0)],
            -np.inf,
            1.0,
        )
    _write_cut_cache(cut_cache, known_cuts)
    last_message = ""
    for round_number in range(1, max_rounds + 1):
        result = _solve_binary_model(
            variable_count,
            (rows, columns, values, lower, upper),
            time_limit_per_round,
        )
        last_message = result.message
        if result.status == 2:
            _write_cut_cache(cut_cache, known_cuts)
            return ExactResult(
                "infeasible",
                None,
                round_number,
                len(known_cuts),
                time.monotonic() - started,
                result.message,
            )
        if result.x is None:
            _write_cut_cache(cut_cache, known_cuts)
            return ExactResult(
                "solver_limit",
                None,
                round_number,
                len(known_cuts),
                time.monotonic() - started,
                result.message,
            )
        family = tuple(
            subset for subset, selected in enumerate(result.x) if selected > 0.5
        )
        violations = find_union_violations(family)
        if not violations:
            _write_cut_cache(cut_cache, known_cuts)
            return ExactResult(
                "feasible",
                family,
                round_number,
                len(known_cuts),
                time.monotonic() - started,
                result.message,
            )
        fresh = [cut for cut in violations if cut not in known_cuts]
        if not fresh:
            _write_cut_cache(cut_cache, known_cuts)
            return ExactResult(
                "numerical_stall",
                family,
                round_number,
                len(known_cuts),
                time.monotonic() - started,
                result.message,
            )
        for left, right, union in fresh:
            known_cuts.add((left, right, union))
            _append_row(
                rows,
                columns,
                values,
                lower,
                upper,
                [(left, 1.0), (right, 1.0), (union, -1.0)],
                -np.inf,
                1.0,
            )
        _write_cut_cache(cut_cache, known_cuts)

    _write_cut_cache(cut_cache, known_cuts)
    return ExactResult(
        "round_limit",
        None,
        max_rounds,
        len(known_cuts),
        time.monotonic() - started,
        last_message,
    )


def solve_lns_cegar(
    initial_family: Iterable[int],
    universe_size: int,
    frequency_cap: int,
    include_empty: bool,
    max_changes: int,
    max_rounds: int = 50,
    time_limit_per_round: float = 30.0,
    minimal_universe_reductions: bool = True,
    cut_cache: Path | None = None,
) -> ExactResult:
    """Search a labelled Hamming ball using globally valid lazy closure cuts."""
    started = time.monotonic()
    source = tuple(initial_family)
    members = tuple(sorted(set(source)))
    variable_count = 1 << universe_size
    if len(members) != len(source):
        raise ValueError("initial family members must be distinct")
    if not members:
        raise ValueError("initial family must be nonempty")
    if any(member < 0 or member >= variable_count for member in members):
        raise ValueError("initial family member is outside the universe")
    if (0 in members) != include_empty:
        raise ValueError("initial family is in the wrong empty-set branch")
    if max_changes < 0 or max_changes > len(members):
        raise ValueError("max_changes must lie between zero and the family size")
    if find_union_violations(members):
        raise ValueError("initial family is not union-closed")

    family_size = len(members)
    rows: list[int] = []
    columns: list[int] = []
    values: list[float] = []
    lower: list[float] = []
    upper: list[float] = []
    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        ((subset, 1.0) for subset in range(variable_count)),
        family_size,
        family_size,
    )
    frequency_rows: list[list[int]] = []
    for element in range(universe_size):
        containing = [
            subset
            for subset in range(variable_count)
            if subset & (1 << element)
        ]
        frequency_rows.append(containing)
        _append_row(
            rows,
            columns,
            values,
            lower,
            upper,
            ((subset, 1.0) for subset in containing),
            -np.inf,
            frequency_cap,
        )
    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        [(0, 1.0)],
        float(include_empty),
        float(include_empty),
    )
    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        ((member, 1.0) for member in members),
        family_size - max_changes,
        np.inf,
    )
    if minimal_universe_reductions:
        _append_minimal_universe_reductions(
            universe_size,
            frequency_rows,
            rows,
            columns,
            values,
            lower,
            upper,
            directional_separation=False,
        )

    known_cuts = _read_cut_cache(cut_cache, universe_size)
    for left, right, union in sorted(known_cuts):
        _append_row(
            rows,
            columns,
            values,
            lower,
            upper,
            [(left, 1.0), (right, 1.0), (union, -1.0)],
            -np.inf,
            1.0,
        )
    _write_cut_cache(cut_cache, known_cuts)
    last_message = ""
    for round_number in range(1, max_rounds + 1):
        result = _solve_binary_model(
            variable_count,
            (rows, columns, values, lower, upper),
            time_limit_per_round,
        )
        last_message = result.message
        if result.status == 2:
            _write_cut_cache(cut_cache, known_cuts)
            return ExactResult(
                "infeasible",
                None,
                round_number,
                len(known_cuts),
                time.monotonic() - started,
                result.message,
            )
        if result.x is None:
            _write_cut_cache(cut_cache, known_cuts)
            return ExactResult(
                "solver_limit",
                None,
                round_number,
                len(known_cuts),
                time.monotonic() - started,
                result.message,
            )
        family = tuple(
            subset for subset, selected in enumerate(result.x) if selected > 0.5
        )
        violations = find_union_violations(family)
        if not violations:
            if swap_distance(members, family) > max_changes:
                _write_cut_cache(cut_cache, known_cuts)
                return ExactResult(
                    "numerical_stall",
                    family,
                    round_number,
                    len(known_cuts),
                    time.monotonic() - started,
                    "solver returned a family outside the Hamming ball",
                )
            _write_cut_cache(cut_cache, known_cuts)
            return ExactResult(
                "feasible",
                family,
                round_number,
                len(known_cuts),
                time.monotonic() - started,
                result.message,
            )
        fresh = [cut for cut in violations if cut not in known_cuts]
        if not fresh:
            _write_cut_cache(cut_cache, known_cuts)
            return ExactResult(
                "numerical_stall",
                family,
                round_number,
                len(known_cuts),
                time.monotonic() - started,
                result.message,
            )
        for left, right, union in fresh:
            known_cuts.add((left, right, union))
            _append_row(
                rows,
                columns,
                values,
                lower,
                upper,
                [(left, 1.0), (right, 1.0), (union, -1.0)],
                -np.inf,
                1.0,
            )
        _write_cut_cache(cut_cache, known_cuts)

    _write_cut_cache(cut_cache, known_cuts)
    return ExactResult(
        "round_limit",
        None,
        max_rounds,
        len(known_cuts),
        time.monotonic() - started,
        last_message,
    )


def solve_fixed_full(
    universe_size: int,
    family_size: int,
    frequency_cap: int,
    include_empty: bool,
    time_limit: float = 60.0,
    frequency_order: bool = True,
    minimal_universe_reductions: bool = False,
) -> ExactResult:
    """Solve a fixed target with every nontrivial union clause materialized."""
    started = time.monotonic()
    variable_count = 1 << universe_size
    rows: list[int] = []
    columns: list[int] = []
    values: list[float] = []
    lower: list[float] = []
    upper: list[float] = []

    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        ((subset, 1.0) for subset in range(variable_count)),
        family_size,
        family_size,
    )
    frequency_rows = []
    for element in range(universe_size):
        containing = [
            subset
            for subset in range(variable_count)
            if subset & (1 << element)
        ]
        frequency_rows.append(containing)
        _append_row(
            rows,
            columns,
            values,
            lower,
            upper,
            ((subset, 1.0) for subset in containing),
            -np.inf,
            frequency_cap,
        )
    if frequency_order:
        for element in range(universe_size - 1):
            coefficients = [
                (subset, 2.0) for subset in frequency_rows[element]
            ]
            coefficients.extend(
                (subset, -2.0) for subset in frequency_rows[element + 1]
            )
            coefficients.append((1 << element, 1.0))
            coefficients.append((1 << (element + 1), -1.0))
            _append_row(
                rows,
                columns,
                values,
                lower,
                upper,
                coefficients,
                0.0,
                np.inf,
            )
    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        [(0, 1.0)],
        float(include_empty),
        float(include_empty),
    )
    if minimal_universe_reductions:
        _append_minimal_universe_reductions(
            universe_size,
            frequency_rows,
            rows,
            columns,
            values,
            lower,
            upper,
            frequency_order,
        )

    cut_count = 0
    for left in range(variable_count):
        for right in range(left + 1, variable_count):
            union = left | right
            if union == left or union == right:
                continue
            _append_row(
                rows,
                columns,
                values,
                lower,
                upper,
                [(left, 1.0), (right, 1.0), (union, -1.0)],
                -np.inf,
                1.0,
            )
            cut_count += 1
    result = _solve_binary_model(
        variable_count,
        (rows, columns, values, lower, upper),
        time_limit,
    )
    family = None
    status = "solver_limit"
    if result.status == 2:
        status = "infeasible"
    elif result.x is not None:
        status = "feasible"
        family = tuple(
            subset for subset, selected in enumerate(result.x) if selected > 0.5
        )
    return ExactResult(
        status,
        family,
        1,
        cut_count,
        time.monotonic() - started,
        result.message,
    )


def solve_small_counterexample(
    universe_size: int,
    include_empty: bool,
    time_limit: float = 60.0,
) -> ExactResult:
    """Search any nontrivial family with 2*f_i <= |F|-1, adding all closure rows."""
    started = time.monotonic()
    variable_count = 1 << universe_size
    rows: list[int] = []
    columns: list[int] = []
    values: list[float] = []
    lower: list[float] = []
    upper: list[float] = []

    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        ((subset, 1.0) for subset in range(1, variable_count)),
        1.0,
        np.inf,
    )
    for element in range(universe_size):
        coefficients = []
        for subset in range(variable_count):
            coefficients.append(
                (subset, 2.0 * bool(subset & (1 << element)) - 1.0)
            )
        _append_row(
            rows,
            columns,
            values,
            lower,
            upper,
            coefficients,
            -np.inf,
            -1.0,
        )
    _append_row(
        rows,
        columns,
        values,
        lower,
        upper,
        [(0, 1.0)],
        float(include_empty),
        float(include_empty),
    )

    cut_count = 0
    for left in range(variable_count):
        for right in range(left + 1, variable_count):
            union = left | right
            if union == left or union == right:
                continue
            _append_row(
                rows,
                columns,
                values,
                lower,
                upper,
                [(left, 1.0), (right, 1.0), (union, -1.0)],
                -np.inf,
                1.0,
            )
            cut_count += 1

    result = _solve_binary_model(
        variable_count,
        (rows, columns, values, lower, upper),
        time_limit,
    )
    family = None
    status = "solver_limit"
    if result.status == 2:
        status = "infeasible"
    elif result.x is not None:
        status = "feasible"
        family = tuple(
            subset for subset, selected in enumerate(result.x) if selected > 0.5
        )
    return ExactResult(
        status,
        family,
        1,
        cut_count,
        time.monotonic() - started,
        result.message,
    )


def write_certificate(path: Path, family: Iterable[int], universe_size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{member:0{universe_size}b}" for member in sorted(family)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_certificate(path: Path) -> tuple[tuple[int, ...], int]:
    values = [
        line.split("#", 1)[0].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    bitstrings = [value for value in values if value]
    widths = {len(value) for value in bitstrings}
    if not bitstrings or len(widths) != 1:
        raise ValueError("source must contain equal-width binary bitsets")
    if any(set(value) - {"0", "1"} for value in bitstrings):
        raise ValueError("source must contain only binary bitsets")
    return tuple(int(value, 2) for value in bitstrings), widths.pop()


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    small = subparsers.add_parser("small")
    small.add_argument("--max-universe-size", type=int, default=6)
    small.add_argument("--time-limit", type=float, default=60.0)

    target = subparsers.add_parser("target")
    target.add_argument("--universe-size", type=int, default=13)
    target.add_argument("--family-size", type=int, default=51)
    target.add_argument("--frequency-cap", type=int, default=25)
    target.add_argument("--max-rounds", type=int, default=50)
    target.add_argument("--time-limit-per-round", type=float, default=30.0)
    target.add_argument(
        "--minimal-universe-reductions",
        action="store_true",
        help=(
            "require every label used, separating columns, the full universe, "
            "and no nonempty member of size at most two; safe only after all "
            "smaller universes are excluded"
        ),
    )
    target.add_argument(
        "--cut-cache",
        type=Path,
        help="resume and persist globally valid lazy union-closure clauses",
    )
    target.add_argument(
        "--minimum-cap-frequency-elements",
        type=int,
        default=0,
        help=(
            "with frequency ordering, require this many leading elements "
            "to attain the frequency cap"
        ),
    )
    target.add_argument(
        "--exact-cap-frequency-elements",
        type=int,
        help=(
            "split by the exact number of elements attaining the cap; "
            "requires frequency ordering"
        ),
    )
    target.add_argument("--output", type=Path)

    lns = subparsers.add_parser("lns")
    lns.add_argument("source", type=Path)
    lns.add_argument("--frequency-cap", type=int, required=True)
    lns.add_argument("--max-changes", type=int, required=True)
    lns.add_argument("--max-rounds", type=int, default=50)
    lns.add_argument("--time-limit-per-round", type=float, default=30.0)
    lns.add_argument("--minimal-universe-reductions", action="store_true")
    lns.add_argument(
        "--cut-cache",
        type=Path,
        help="resume and persist globally valid lazy union-closure clauses",
    )
    lns.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "small":
        exit_code = 0
        for size in range(1, args.max_universe_size + 1):
            for include_empty in (False, True):
                result = solve_small_counterexample(
                    size, include_empty, args.time_limit
                )
                print(
                    f"m={size} empty={int(include_empty)} status={result.status} "
                    f"cuts={result.cuts} seconds={result.elapsed_seconds:.3f}"
                )
                if result.status not in {"infeasible"}:
                    exit_code = 2
        return exit_code

    if args.command == "lns":
        source, universe_size = read_certificate(args.source)
        result = solve_lns_cegar(
            source,
            universe_size,
            args.frequency_cap,
            0 in source,
            args.max_changes,
            args.max_rounds,
            args.time_limit_per_round,
            args.minimal_universe_reductions,
            args.cut_cache,
        )
        distance = (
            swap_distance(source, result.family)
            if result.family is not None
            else -1
        )
        print(
            f"m={universe_size} n={len(source)} "
            f"empty={int(0 in source)} cap={args.frequency_cap} "
            f"radius={args.max_changes} status={result.status} "
            f"rounds={result.rounds} cuts={result.cuts} "
            f"distance={distance} seconds={result.elapsed_seconds:.3f}"
        )
        if result.family is not None:
            write_certificate(args.output, result.family, universe_size)
        return 0 if result.status == "feasible" else 2

    exit_code = 0
    for include_empty in (False, True):
        result = solve_fixed_cegar(
            args.universe_size,
            args.family_size,
            args.frequency_cap,
            include_empty,
            args.max_rounds,
            args.time_limit_per_round,
            minimal_universe_reductions=args.minimal_universe_reductions,
            cut_cache=args.cut_cache,
            minimum_cap_frequency_elements=(
                args.minimum_cap_frequency_elements
            ),
            exact_cap_frequency_elements=args.exact_cap_frequency_elements,
        )
        print(
            f"m={args.universe_size} n={args.family_size} "
            f"empty={int(include_empty)} status={result.status} "
            f"rounds={result.rounds} cuts={result.cuts} "
            f"seconds={result.elapsed_seconds:.3f}"
        )
        if result.family is not None and args.output is not None:
            suffix = f".empty{int(include_empty)}.txt"
            path = args.output.with_name(args.output.stem + suffix)
            write_certificate(path, result.family, args.universe_size)
        if result.status == "feasible":
            exit_code = 10
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
