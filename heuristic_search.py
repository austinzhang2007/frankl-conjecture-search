#!/usr/bin/env python3
"""Seeded simulated annealing over join-generating bitsets."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random
import time
from typing import Iterable


@dataclass(frozen=True)
class FamilyEvaluation:
    size: int
    frequencies: tuple[int, ...]
    max_frequency: int
    delta: int
    size_error: int
    nonseparating: int
    unused_elements: int
    small_members: int
    frequency_pressure: int
    score: float


@dataclass(frozen=True)
class HeuristicResult:
    seed: int
    include_empty: bool
    generators: tuple[int, ...]
    family: tuple[int, ...]
    evaluation: FamilyEvaluation
    exact_size_hits: int
    iterations: int
    elapsed_seconds: float
    separation_weight: float
    unused_weight: float
    small_member_weight: float
    frequency_pressure_weight: float
    minimum_generator_weight: int
    min_generators: int
    max_generators: int
    structure_first: bool


def close_generators(
    generators: Iterable[int], include_empty: bool
) -> tuple[int, ...]:
    """Return all distinct nonempty joins, with 0 included only on its branch."""
    closure = {0}
    for generator in generators:
        if generator == 0:
            continue
        closure.update(member | generator for member in tuple(closure))
    if not include_empty:
        closure.discard(0)
    return tuple(sorted(closure))


def clone_elements(
    family: Iterable[int], groups: tuple[tuple[int, ...], ...]
) -> tuple[int, ...]:
    """Replace old element i by the always-cooccurring labels in groups[i]."""
    occupied: set[int] = set()
    expanded_bits: list[int] = []
    for group in groups:
        if not group:
            raise ValueError("clone groups must be nonempty")
        if occupied.intersection(group):
            raise ValueError("clone groups must be disjoint")
        occupied.update(group)
        mask = 0
        for element in group:
            if element < 0:
                raise ValueError("element labels must be nonnegative")
            mask |= 1 << element
        expanded_bits.append(mask)

    lifted = []
    for member in family:
        new_member = 0
        for old_element, expanded in enumerate(expanded_bits):
            if member & (1 << old_element):
                new_member |= expanded
        lifted.append(new_member)
    return tuple(sorted(set(lifted)))


def element_frequencies(
    family: Iterable[int], universe_size: int
) -> tuple[int, ...]:
    members = tuple(family)
    return tuple(
        sum(bool(member & (1 << element)) for member in members)
        for element in range(universe_size)
    )


def _column_signatures(
    family: Iterable[int], universe_size: int
) -> tuple[int, ...]:
    members = tuple(sorted(family))
    signatures = []
    for element in range(universe_size):
        signature = 0
        for row, member in enumerate(members):
            if member & (1 << element):
                signature |= 1 << row
        signatures.append(signature)
    return tuple(signatures)


def nonseparating_pairs(family: Iterable[int], universe_size: int) -> int:
    signatures = _column_signatures(family, universe_size)
    return sum(
        signatures[left] == signatures[right]
        for left in range(universe_size)
        for right in range(left + 1, universe_size)
    )


def evaluate_family(
    family: Iterable[int],
    universe_size: int,
    target_size: int,
    separation_weight: float = 4.0,
    unused_weight: float = 8.0,
    small_member_weight: float = 8.0,
    frequency_pressure_weight: float = 0.0,
) -> FamilyEvaluation:
    members = tuple(family)
    frequencies = element_frequencies(members, universe_size)
    actual_max = max(frequencies, default=0)
    delta = 2 * actual_max - len(members)
    size_error = abs(len(members) - target_size)
    nonseparating = nonseparating_pairs(members, universe_size)
    unused = sum(frequency == 0 for frequency in frequencies)
    small_members = sum(
        bool(member) and member.bit_count() <= 2 for member in members
    )
    frequency_cap = (target_size - 1) // 2
    frequency_pressure = sum(
        max(0, frequency - frequency_cap) ** 2
        for frequency in frequencies
    )
    score = (
        40.0 * size_error
        + float(delta)
        + separation_weight * nonseparating
        + unused_weight * unused
        + small_member_weight * small_members
        + frequency_pressure_weight * frequency_pressure
    )
    return FamilyEvaluation(
        len(members),
        frequencies,
        actual_max,
        delta,
        size_error,
        nonseparating,
        unused,
        small_members,
        frequency_pressure,
        score,
    )


def _exact_ranking_key(
    evaluation: FamilyEvaluation, structure_first: bool
) -> tuple[float, ...]:
    if structure_first:
        structurally_invalid = int(
            evaluation.nonseparating > 0
            or evaluation.unused_elements > 0
            or evaluation.small_members > 0
        )
        return (
            structurally_invalid,
            evaluation.nonseparating,
            evaluation.unused_elements,
            evaluation.small_members,
            evaluation.delta,
            evaluation.score,
        )
    return (
        evaluation.delta,
        evaluation.nonseparating,
        evaluation.unused_elements,
        evaluation.small_members,
        evaluation.score,
    )


def _random_sparse_mask(
    rng: random.Random,
    universe_size: int,
    maximum_weight: int,
    minimum_weight: int = 1,
) -> int:
    upper = min(universe_size, maximum_weight)
    if minimum_weight < 1 or minimum_weight > upper:
        raise ValueError("minimum weight must lie between 1 and the maximum")
    weight = rng.randint(minimum_weight, upper)
    mask = 0
    for element in rng.sample(range(universe_size), weight):
        mask |= 1 << element
    return mask


def _mutate(
    generators: tuple[int, ...],
    rng: random.Random,
    universe_size: int,
    min_generators: int,
    max_generators: int,
    minimum_generator_weight: int,
) -> tuple[int, ...]:
    values = list(generators)
    operation = rng.random()
    if operation < 0.62 and values:
        index = rng.randrange(len(values))
        values[index] ^= 1 << rng.randrange(universe_size)
        while values[index].bit_count() < minimum_generator_weight:
            missing = [
                element
                for element in range(universe_size)
                if not values[index] & (1 << element)
            ]
            values[index] |= 1 << rng.choice(missing)
    elif operation < 0.78 and len(values) < max_generators:
        values.append(
            _random_sparse_mask(
                rng,
                universe_size,
                max(minimum_generator_weight, universe_size // 3),
                minimum_generator_weight,
            )
        )
    elif operation < 0.92 and len(values) > min_generators:
        del values[rng.randrange(len(values))]
    elif values:
        values[rng.randrange(len(values))] = _random_sparse_mask(
            rng,
            universe_size,
            max(minimum_generator_weight, universe_size // 3),
            minimum_generator_weight,
        )
    mutated = tuple(sorted(set(values)))
    if len(mutated) < min_generators:
        return generators
    return mutated


def anneal(
    universe_size: int,
    target_size: int,
    include_empty: bool,
    seed: int,
    iterations: int,
    restarts: int,
    min_generators: int = 5,
    max_generators: int = 11,
    separation_weight: float = 4.0,
    unused_weight: float = 8.0,
    small_member_weight: float = 8.0,
    frequency_pressure_weight: float = 0.0,
    minimum_generator_weight: int = 1,
    structure_first: bool = False,
) -> HeuristicResult:
    if min_generators < 1 or max_generators < min_generators:
        raise ValueError("generator range must satisfy 1 <= min <= max")
    rng = random.Random(seed)
    started = time.monotonic()
    best_state: tuple[int, ...] = ()
    best_family: tuple[int, ...] = ()
    best_evaluation: FamilyEvaluation | None = None
    best_exact_key: tuple[float, ...] | None = None
    exact_hits = 0

    per_restart = max(1, iterations // restarts)
    for _restart in range(restarts):
        count = rng.randint(min_generators, max_generators)
        state = tuple(
            sorted(
                {
                    _random_sparse_mask(
                        rng,
                        universe_size,
                        max(minimum_generator_weight, universe_size // 3),
                        minimum_generator_weight,
                    )
                    for _ in range(count)
                }
            )
        )
        family = close_generators(state, include_empty)
        evaluation = evaluate_family(
            family,
            universe_size,
            target_size,
            separation_weight,
            unused_weight,
            small_member_weight,
            frequency_pressure_weight,
        )

        for step in range(per_restart):
            fraction = step / max(1, per_restart - 1)
            temperature = 18.0 * (0.05 / 18.0) ** fraction
            proposal = _mutate(
                state,
                rng,
                universe_size,
                min_generators,
                max_generators,
                minimum_generator_weight,
            )
            proposed_family = close_generators(proposal, include_empty)
            proposed_evaluation = evaluate_family(
                proposed_family,
                universe_size,
                target_size,
                separation_weight,
                unused_weight,
                small_member_weight,
                frequency_pressure_weight,
            )
            change = proposed_evaluation.score - evaluation.score
            if change <= 0 or rng.random() < math.exp(-change / temperature):
                state = proposal
                family = proposed_family
                evaluation = proposed_evaluation

            if evaluation.size == target_size:
                exact_hits += 1
                exact_key = _exact_ranking_key(
                    evaluation,
                    structure_first,
                )
                if best_exact_key is None or exact_key < best_exact_key:
                    best_exact_key = exact_key
                    best_state = state
                    best_family = family
                    best_evaluation = evaluation
            elif best_exact_key is None and (
                best_evaluation is None
                or (
                    evaluation.size_error,
                    evaluation.delta,
                    evaluation.nonseparating,
                )
                < (
                    best_evaluation.size_error,
                    best_evaluation.delta,
                    best_evaluation.nonseparating,
                )
            ):
                best_state = state
                best_family = family
                best_evaluation = evaluation

    assert best_evaluation is not None
    return HeuristicResult(
        seed,
        include_empty,
        best_state,
        best_family,
        best_evaluation,
        exact_hits,
        per_restart * restarts,
        time.monotonic() - started,
        separation_weight,
        unused_weight,
        small_member_weight,
        frequency_pressure_weight,
        minimum_generator_weight,
        min_generators,
        max_generators,
        structure_first,
    )


def write_result(
    output_directory: Path, result: HeuristicResult, universe_size: int
) -> tuple[Path, Path]:
    output_directory.mkdir(parents=True, exist_ok=True)
    stem = (
        f"m{universe_size}_n{result.evaluation.size}"
        f"_delta{result.evaluation.delta}_empty{int(result.include_empty)}"
        f"_seed{result.seed}"
    )
    certificate = output_directory / f"{stem}.txt"
    metadata = output_directory / f"{stem}.json"
    certificate.write_text(
        "\n".join(
            f"{member:0{universe_size}b}" for member in result.family
        )
        + "\n",
        encoding="utf-8",
    )
    metadata.write_text(
        json.dumps(
            {
                "seed": result.seed,
                "include_empty": result.include_empty,
                "generators": list(result.generators),
                "family_size": result.evaluation.size,
                "frequencies": list(result.evaluation.frequencies),
                "max_frequency": result.evaluation.max_frequency,
                "delta": result.evaluation.delta,
                "size_error": result.evaluation.size_error,
                "nonseparating_pairs": result.evaluation.nonseparating,
                "unused_elements": result.evaluation.unused_elements,
                "small_members": result.evaluation.small_members,
                "frequency_pressure": result.evaluation.frequency_pressure,
                "score": result.evaluation.score,
                "exact_size_hits": result.exact_size_hits,
                "iterations": result.iterations,
                "elapsed_seconds": result.elapsed_seconds,
                "separation_weight": result.separation_weight,
                "unused_weight": result.unused_weight,
                "small_member_weight": result.small_member_weight,
                "frequency_pressure_weight": result.frequency_pressure_weight,
                "minimum_generator_weight": result.minimum_generator_weight,
                "min_generators": result.min_generators,
                "max_generators": result.max_generators,
                "structure_first": result.structure_first,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return certificate, metadata


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--universe-size", type=int, default=13)
    parser.add_argument("--target-size", type=int, default=51)
    parser.add_argument("--iterations", type=int, default=200_000)
    parser.add_argument("--restarts", type=int, default=20)
    parser.add_argument("--seeds", type=int, nargs="+", default=[2026072501])
    parser.add_argument("--separation-weight", type=float, default=4.0)
    parser.add_argument("--unused-weight", type=float, default=8.0)
    parser.add_argument("--small-member-weight", type=float, default=8.0)
    parser.add_argument("--frequency-pressure-weight", type=float, default=0.0)
    parser.add_argument("--minimum-generator-weight", type=int, default=1)
    parser.add_argument("--min-generators", type=int, default=5)
    parser.add_argument("--max-generators", type=int, default=11)
    parser.add_argument(
        "--structure-first",
        action="store_true",
        help="rank exact-size separating, fully used families before lower delta",
    )
    parser.add_argument("--output-directory", type=Path, default=Path("results"))
    args = parser.parse_args()

    for seed in args.seeds:
        for include_empty in (False, True):
            result = anneal(
                args.universe_size,
                args.target_size,
                include_empty,
                seed,
                args.iterations,
                args.restarts,
                min_generators=args.min_generators,
                max_generators=args.max_generators,
                separation_weight=args.separation_weight,
                unused_weight=args.unused_weight,
                small_member_weight=args.small_member_weight,
                frequency_pressure_weight=args.frequency_pressure_weight,
                minimum_generator_weight=args.minimum_generator_weight,
                structure_first=args.structure_first,
            )
            certificate, _metadata = write_result(
                args.output_directory, result, args.universe_size
            )
            print(
                f"seed={seed} empty={int(include_empty)} "
                f"size={result.evaluation.size} "
                f"delta={result.evaluation.delta} "
                f"maxfreq={result.evaluation.max_frequency} "
                f"hits={result.exact_size_hits} "
                f"seconds={result.elapsed_seconds:.3f} "
                f"certificate={certificate}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
