#!/usr/bin/env python3
"""Complete local search for low-frequency join-character embeddings."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import time
from typing import Iterable

from character_search import minimum_character_embedding
from k_swap_search import enumerate_closed_deletions, iter_extensions
from swap_search import is_union_closed


@dataclass(frozen=True)
class CharacterSwapResult:
    status: str
    family: tuple[int, ...] | None
    source_family: tuple[int, ...] | None
    witnesses: tuple[int, ...]
    deletion_combinations: int
    closed_bases: int
    extension_families: int
    embedding_attempts: int
    maximum_eligible_characters: int
    elapsed_seconds: float
    total_closed_bases: int = 0
    next_closed_base: int = 0
    best_character_pressure: int | None = None


def _principal_character_frequencies_from_base(
    union_closed_base: Iterable[int],
    additions: Iterable[int],
    base_ideal_sizes: dict[int, int] | None = None,
) -> tuple[int, ...]:
    """Compute principal-character frequencies from fixed-base ideal deltas."""
    base = tuple(union_closed_base)
    added = tuple(additions)
    ideal_sizes = (
        {
            witness: sum((member | witness) == witness for member in base)
            for witness in base
        }
        if base_ideal_sizes is None
        else base_ideal_sizes
    )
    family_size = len(base) + len(added)
    frequencies = []
    for witness in base:
        ideal_size = ideal_sizes[witness] + sum(
            (member | witness) == witness for member in added
        )
        frequencies.append(family_size - ideal_size)
    for witness in added:
        ideal_size = sum(
            (member | witness) == witness for member in base
        ) + sum((member | witness) == witness for member in added)
        frequencies.append(family_size - ideal_size)
    return tuple(frequencies)


def _eligible_principal_characters_from_base(
    union_closed_base: Iterable[int],
    additions: Iterable[int],
    frequency_cap: int,
    base_ideal_sizes: dict[int, int] | None = None,
) -> int:
    """Count eligible characters using ideal-size deltas from a fixed base."""
    return sum(
        0 < frequency <= frequency_cap
        for frequency in _principal_character_frequencies_from_base(
            union_closed_base,
            additions,
            base_ideal_sizes,
        )
    )


def _character_target_reachable_upper_bound(
    union_closed_base: Iterable[int],
    partial_additions: Iterable[int],
    base_ideal_sizes: dict[int, int],
    final_family_size: int,
    add_count: int,
    frequency_cap: int,
    target_columns: int,
) -> bool:
    """Optimistically bound how many low-frequency characters remain possible.

    Every remaining addition is credited as lying below every existing witness,
    and every not-yet-added witness is credited as eligible.  The bound can
    therefore cause false positives but cannot prune a feasible endpoint.
    """
    base = tuple(union_closed_base)
    state = tuple(partial_additions)
    remaining = add_count - len(state)
    if remaining < 0:
        return False
    minimum_ideal_size = final_family_size - frequency_cap
    potentially_eligible = remaining
    for witness in base:
        optimistic_ideal_size = (
            base_ideal_sizes[witness]
            + sum((member | witness) == witness for member in state)
            + remaining
        )
        potentially_eligible += optimistic_ideal_size >= minimum_ideal_size
    for witness in state:
        optimistic_ideal_size = (
            sum((member | witness) == witness for member in base)
            + sum((member | witness) == witness for member in state)
            + remaining
        )
        potentially_eligible += optimistic_ideal_size >= minimum_ideal_size
    return potentially_eligible >= target_columns


def _candidate_character_upper_bounds(
    union_closed_base: Iterable[int],
    base_ideal_sizes: dict[int, int],
    universe_size: int,
    final_family_size: int,
    add_count: int,
    frequency_cap: int,
    target_columns: int,
) -> tuple[bool, ...]:
    """Vectorize the generic upper bound for every one-candidate state."""
    base = tuple(union_closed_base)
    mask_count = 1 << universe_size
    remaining = add_count - 1
    minimum_ideal_size = final_family_size - frequency_cap

    down_counts = [0] * mask_count
    for member in base:
        down_counts[member] = 1
    for bit in range(universe_size):
        flag = 1 << bit
        for mask in range(mask_count):
            if mask & flag:
                down_counts[mask] += down_counts[mask ^ flag]

    always_eligible = sum(
        ideal_size + remaining >= minimum_ideal_size
        for ideal_size in base_ideal_sizes.values()
    )
    border_superset_counts = [0] * mask_count
    for witness, ideal_size in base_ideal_sizes.items():
        if ideal_size + remaining == minimum_ideal_size - 1:
            border_superset_counts[witness] = 1
    for bit in range(universe_size):
        flag = 1 << bit
        for mask in range(mask_count):
            if not mask & flag:
                border_superset_counts[mask] += border_superset_counts[
                    mask | flag
                ]

    return tuple(
        (
            remaining
            + always_eligible
            + border_superset_counts[candidate]
            + (
                down_counts[candidate] + 1 + remaining
                >= minimum_ideal_size
            )
        )
        >= target_columns
        for candidate in range(mask_count)
    )


def _validate_lifted_family(
    family: tuple[int, ...], target_columns: int, frequency_cap: int
) -> None:
    if len(set(family)) != len(family):
        raise AssertionError("character embedding did not separate all rows")
    if not is_union_closed(family):
        raise AssertionError("character embedding did not preserve joins")
    frequencies = tuple(
        sum(bool(member & (1 << element)) for member in family)
        for element in range(target_columns)
    )
    if max(frequencies, default=0) > frequency_cap:
        raise AssertionError("character embedding exceeded its frequency cap")


def search_exact_k_character_swap(
    initial_family: Iterable[int],
    universe_size: int,
    frequency_cap: int,
    target_columns: int,
    include_empty: bool,
    changes: int = 2,
    minimum_weight: int = 1,
    time_limit_per_embedding: float = 30.0,
    start_closed_base: int = 0,
    max_closed_bases: int | None = None,
    closed_deletions: tuple[tuple[int, ...], ...] | None = None,
    required_witness: int | None = None,
    required_witnesses: Iterable[int] = (),
) -> CharacterSwapResult:
    """Exhaust genuine k-swaps and test every resulting join-semilattice.

    The source masks are merely a concrete encoding of the join table.  A hit is
    re-embedded with exactly ``target_columns`` principal join characters, so its
    returned coordinate frequencies are bounded by ``frequency_cap``.
    """
    started = time.monotonic()
    supplied = tuple(initial_family)
    members = tuple(sorted(set(supplied)))
    if len(members) != len(supplied):
        raise ValueError("initial family members must be distinct")
    if not is_union_closed(members):
        raise ValueError("initial family is not union-closed")
    if (0 in members) != include_empty:
        raise ValueError("initial family is in the wrong empty-set branch")
    if universe_size <= 0 or target_columns <= 0:
        raise ValueError("universe and target column counts must be positive")
    if frequency_cap < 0:
        raise ValueError("frequency cap must be nonnegative")
    if changes <= 0:
        raise ValueError("changes must be positive")
    if minimum_weight < 0:
        raise ValueError("minimum weight must be nonnegative")
    if time_limit_per_embedding <= 0:
        raise ValueError("embedding time limit must be positive")
    if start_closed_base < 0:
        raise ValueError("start_closed_base must be nonnegative")
    if max_closed_bases is not None and max_closed_bases <= 0:
        raise ValueError("max_closed_bases must be positive")
    required = tuple(
        dict.fromkeys(
            (
                *((required_witness,) if required_witness is not None else ()),
                *tuple(required_witnesses),
            )
        )
    )
    if any(not 0 <= witness < (1 << universe_size) for witness in required):
        raise ValueError("required witness is outside the source universe")

    full_universe = (1 << universe_size) - 1
    protected = {full_universe}
    if include_empty:
        protected.add(0)
    removable_pool = tuple(
        member for member in members if member not in protected
    )
    if changes > len(removable_pool):
        raise ValueError("changes exceeds the unprotected family size")

    deletion_sets = (
        enumerate_closed_deletions(members, protected, changes)
        if closed_deletions is None
        else tuple(closed_deletions)
    )
    total_closed_bases = len(deletion_sets)
    stop_closed_base = total_closed_bases
    if max_closed_bases is not None:
        stop_closed_base = min(
            total_closed_bases,
            start_closed_base + max_closed_bases,
        )

    closed_bases = 0
    extension_families = 0
    embedding_attempts = 0
    maximum_eligible = 0
    best_proposal: tuple[int, ...] | None = None
    best_character_pressure: int | None = None
    original = set(members)
    for segment_offset, removed in enumerate(
        deletion_sets[start_closed_base:stop_closed_base]
    ):
        base = tuple(member for member in members if member not in set(removed))
        base_ideal_sizes = {
            witness: sum((member | witness) == witness for member in base)
            for witness in base
        }
        closed_bases += 1

        def partial_reachable(state: tuple[int, ...]) -> bool:
            if not _character_target_reachable_upper_bound(
                base,
                state,
                base_ideal_sizes,
                len(members),
                changes,
                frequency_cap,
                target_columns,
            ):
                return False
            remaining = changes - len(state)
            for witness in required:
                if witness not in base:
                    return False
                optimistic_ideal_size = (
                    base_ideal_sizes[witness]
                    + sum(
                        (member | witness) == witness for member in state
                    )
                    + remaining
                )
                if optimistic_ideal_size < len(members) - frequency_cap:
                    return False
            return True

        if not partial_reachable(()):
            continue
        candidate_upper_bounds = _candidate_character_upper_bounds(
            base,
            base_ideal_sizes,
            universe_size,
            len(members),
            changes,
            frequency_cap,
            target_columns,
        )
        for additions in iter_extensions(
            base,
            universe_size,
            changes,
            forbidden=original,
            minimum_weight=minimum_weight,
            partial_state_predicate=partial_reachable,
            candidate_predicate=lambda candidate: (
                candidate_upper_bounds[candidate]
                and partial_reachable((candidate,))
            ),
            block_predicate=partial_reachable,
        ):
            extension_families += 1
            required_failed = False
            for witness in required:
                required_ideal_size = base_ideal_sizes[witness] + sum(
                    (member | witness) == witness for member in additions
                )
                required_frequency = len(members) - required_ideal_size
                if not 0 < required_frequency <= frequency_cap:
                    required_failed = True
                    break
            if required_failed:
                continue
            character_frequencies = _principal_character_frequencies_from_base(
                base,
                additions,
                base_ideal_sizes,
            )
            eligible = sum(
                0 < frequency <= frequency_cap
                for frequency in character_frequencies
            )
            positive_frequencies = sorted(
                frequency for frequency in character_frequencies if frequency > 0
            )
            character_pressure = sum(
                max(0, frequency - frequency_cap) ** 2
                for frequency in positive_frequencies[:target_columns]
            ) + max(0, target_columns - len(positive_frequencies)) * (
                frequency_cap + 1
            ) ** 2
            proposal = tuple(sorted((*base, *additions)))
            if (
                eligible > maximum_eligible
                or (
                    eligible == maximum_eligible
                    and (
                        best_character_pressure is None
                        or character_pressure < best_character_pressure
                        or (
                            character_pressure == best_character_pressure
                            and (best_proposal is None or proposal < best_proposal)
                        )
                    )
                )
            ):
                maximum_eligible = eligible
                best_proposal = proposal
                best_character_pressure = character_pressure
            if eligible < target_columns:
                continue
            embedding_attempts += 1
            embedding = minimum_character_embedding(
                proposal,
                frequency_cap,
                target_columns,
                time_limit_per_embedding,
            )
            if embedding.status != "feasible" or embedding.family is None:
                continue
            _validate_lifted_family(
                embedding.family, target_columns, frequency_cap
            )
            return CharacterSwapResult(
                "feasible",
                embedding.family,
                proposal,
                embedding.witnesses,
                math.comb(len(removable_pool), changes),
                closed_bases,
                extension_families,
                embedding_attempts,
                maximum_eligible,
                time.monotonic() - started,
                total_closed_bases,
                start_closed_base + segment_offset + 1,
                best_character_pressure,
            )

    return CharacterSwapResult(
        "exhausted" if stop_closed_base >= total_closed_bases else "segment_exhausted",
        None,
        best_proposal,
        (),
        math.comb(len(removable_pool), changes),
        closed_bases,
        extension_families,
        embedding_attempts,
        maximum_eligible,
        time.monotonic() - started,
        total_closed_bases,
        stop_closed_base,
        best_character_pressure,
    )


def _read_bitsets(path: Path) -> tuple[tuple[int, ...], int]:
    bitstrings = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        value = raw_line.split("#", 1)[0].strip()
        if value:
            bitstrings.append(value)
    if not bitstrings or any(set(value) - {"0", "1"} for value in bitstrings):
        raise ValueError("source must contain binary bitsets")
    widths = {len(value) for value in bitstrings}
    if len(widths) != 1:
        raise ValueError("source bitsets must have equal width")
    return tuple(int(value, 2) for value in bitstrings), widths.pop()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--frequency-cap", type=int, required=True)
    parser.add_argument("--target-columns", type=int, default=13)
    parser.add_argument("--changes", type=int, default=2)
    parser.add_argument("--minimum-weight", type=int, default=1)
    parser.add_argument("--include-empty", action=argparse.BooleanOptionalAction)
    parser.add_argument("--time-limit-per-embedding", type=float, default=30.0)
    parser.add_argument("--start-closed-base", type=int, default=0)
    parser.add_argument("--max-closed-bases", type=int)
    parser.add_argument(
        "--required-witness",
        type=lambda value: int(value, 0),
        action="append",
        help="source mask whose principal character must reach the cap",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--best-source-output", type=Path)
    args = parser.parse_args()

    family, universe_size = _read_bitsets(args.source)
    include_empty = (0 in family) if args.include_empty is None else args.include_empty
    result = search_exact_k_character_swap(
        family,
        universe_size,
        args.frequency_cap,
        args.target_columns,
        include_empty,
        args.changes,
        args.minimum_weight,
        args.time_limit_per_embedding,
        args.start_closed_base,
        args.max_closed_bases,
        required_witnesses=args.required_witness or (),
    )
    print(
        f"status={result.status} bases={result.closed_bases}/"
        f"{result.total_closed_bases} next={result.next_closed_base} "
        f"extensions={result.extension_families} "
        f"embedding_attempts={result.embedding_attempts} "
        f"max_eligible={result.maximum_eligible_characters} "
        f"best_character_pressure={result.best_character_pressure} "
        f"seconds={result.elapsed_seconds:.3f}"
    )
    if result.status == "feasible" and result.family is not None:
        print("witnesses=" + ",".join(map(str, result.witnesses)))
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                "\n".join(
                    f"{member:0{args.target_columns}b}" for member in result.family
                )
                + "\n",
                encoding="utf-8",
            )
    if result.source_family is not None and args.best_source_output is not None:
        args.best_source_output.parent.mkdir(parents=True, exist_ok=True)
        args.best_source_output.write_text(
            "\n".join(
                f"{member:0{universe_size}b}"
                for member in result.source_family
            )
            + "\n",
            encoding="utf-8",
        )
    return 0 if result.status in {"feasible", "exhausted", "segment_exhausted"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
