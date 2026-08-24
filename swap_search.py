#!/usr/bin/env python3
"""Closure-preserving fixed-size swaps for union-closed families."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
import json
import math
from pathlib import Path
import random
import time
from typing import Iterable

from heuristic_search import FamilyEvaluation, evaluate_family


@dataclass(frozen=True)
class SwapSearchResult:
    seed: int
    family: tuple[int, ...]
    evaluation: FamilyEvaluation
    iterations: int
    attempted_swaps: int
    accepted_swaps: int
    elapsed_seconds: float
    score_family: tuple[int, ...] | None = None
    score_evaluation: FamilyEvaluation | None = None


@dataclass(frozen=True)
class SwapNeighbor:
    removed: int
    replacement: int
    family: tuple[int, ...]
    evaluation: FamilyEvaluation


@dataclass(frozen=True)
class TwoSwapNeighbor:
    removed_pair: tuple[int, int]
    replacements: tuple[int, int]
    family: tuple[int, ...]
    evaluation: FamilyEvaluation
    eligible_characters: int | None = None
    character_pressure: int | None = None
    uncovered_character_pairs: int | None = None
    separator_barrier_excess: int | None = None
    separator_pressure: int | None = None
    embedding_cap_lower_bound: int | None = None
    greedy_cover_columns: int | None = None


@dataclass(frozen=True)
class SwapDescentResult:
    family: tuple[int, ...]
    evaluation: FamilyEvaluation
    steps: int
    elapsed_seconds: float


@dataclass(frozen=True)
class TwoSwapBeamResult:
    family: tuple[int, ...]
    evaluation: FamilyEvaluation
    depth_reached: int
    expanded_states: int
    generated_neighbors: int
    elapsed_seconds: float


@dataclass(frozen=True)
class CharacterDescentResult:
    family: tuple[int, ...]
    eligible_characters: int
    uncovered_character_pairs: int
    character_pressure: int
    steps: int
    elapsed_seconds: float


@dataclass(frozen=True)
class CharacterBeamResult:
    family: tuple[int, ...]
    eligible_characters: int
    uncovered_character_pairs: int
    character_pressure: int
    depth_reached: int
    expanded_states: int
    generated_neighbors: int
    elapsed_seconds: float


@dataclass(frozen=True)
class CharacterAnnealResult:
    seed: int
    family: tuple[int, ...]
    eligible_characters: int
    uncovered_character_pairs: int
    character_pressure: int
    iterations: int
    attempted_moves: int
    accepted_moves: int
    elapsed_seconds: float
    separator_barrier_excess: int | None = None
    separator_pressure: int | None = None
    embedding_cap_lower_bound: int | None = None
    greedy_cover_columns: int | None = None


def is_union_closed(family: Iterable[int]) -> bool:
    members = tuple(family)
    present = set(members)
    return len(present) == len(members) and all(
        left | right in present for left in members for right in members
    )


def removable_members(
    family: Iterable[int], protected: set[int] | None = None
) -> tuple[int, ...]:
    """Return members whose deletion leaves a union-closed family."""
    members = tuple(sorted(set(family)))
    if not is_union_closed(members):
        raise ValueError("family is not union-closed")
    protected_members = set() if protected is None else protected
    removable = []
    for removed in members:
        if removed in protected_members:
            continue
        remaining = tuple(member for member in members if member != removed)
        if all(
            left | right != removed
            for left_index, left in enumerate(remaining)
            for right in remaining[left_index:]
        ):
            removable.append(removed)
    return tuple(removable)


def admissible_replacements(
    family: Iterable[int],
    removed: int,
    universe_size: int,
    minimum_weight: int = 1,
) -> tuple[int, ...]:
    """Enumerate nontrivial one-for-one additions after deleting a member."""
    members = tuple(sorted(set(family)))
    if removed not in removable_members(members):
        raise ValueError("removed member is not removable")
    remaining = tuple(member for member in members if member != removed)
    present = set(remaining)
    replacements = []
    for candidate in range(1 << universe_size):
        if (
            candidate == removed
            or candidate in present
            or candidate.bit_count() < minimum_weight
        ):
            continue
        if all(
            candidate | member == candidate
            or candidate | member in present
            for member in remaining
        ):
            replacements.append(candidate)
    return tuple(replacements)


def swap_member(
    family: Iterable[int], removed: int, replacement: int
) -> tuple[int, ...]:
    members = tuple(family)
    if removed not in members:
        raise ValueError("removed member is absent")
    if replacement in members:
        raise ValueError("replacement is already present")
    return tuple(sorted(replacement if member == removed else member for member in members))


def pair_removable_members(
    family: Iterable[int],
    protected: set[int] | None = None,
) -> tuple[tuple[int, int], ...]:
    """Return deletion pairs whose simultaneous removal preserves closure."""
    members = tuple(sorted(set(family)))
    if not is_union_closed(members):
        raise ValueError("family is not union-closed")
    protected_members = set() if protected is None else protected
    pairs = []
    for left_index, left in enumerate(members):
        if left in protected_members:
            continue
        for right in members[left_index + 1 :]:
            if right in protected_members:
                continue
            removed = {left, right}
            remaining = tuple(member for member in members if member not in removed)
            if is_union_closed(remaining):
                pairs.append((left, right))
    return tuple(pairs)


def two_swap_family(
    family: Iterable[int],
    removed_pair: tuple[int, int],
    replacements: tuple[int, int],
) -> tuple[int, ...]:
    """Apply a genuine two-for-two replacement."""
    members = tuple(family)
    removed = set(removed_pair)
    added = set(replacements)
    if len(removed) != 2 or not removed.issubset(members):
        raise ValueError("removed pair must contain two present members")
    if len(added) != 2 or added & set(members):
        raise ValueError("replacement pair must contain two new members")
    return tuple(sorted((set(members) - removed) | added))


def _pair_completion_is_closed(
    union_closed_base: Iterable[int],
    first: int,
    second: int,
) -> bool:
    """Check only joins involving two additions to a known closed base."""
    remaining = tuple(union_closed_base)
    present = set(remaining)
    if first == second or first in present or second in present:
        return False
    completed = present | {first, second}
    return (
        first | second in completed
        and all(
            first | member in completed and second | member in completed
            for member in remaining
        )
    )


def admissible_pair_replacements(
    family: Iterable[int],
    removed_pair: tuple[int, int],
    universe_size: int,
    minimum_weight: int = 1,
) -> tuple[tuple[int, int], ...]:
    """Enumerate every genuine two-set completion after a deletion pair."""
    members = tuple(sorted(set(family)))
    removed = set(removed_pair)
    if len(removed) != 2 or not removed.issubset(members):
        raise ValueError("removed pair must contain two present members")
    remaining = tuple(member for member in members if member not in removed)
    if not is_union_closed(remaining):
        raise ValueError("removed pair is not pair-removable")
    present = set(remaining)
    original = set(members)
    free_additions = []
    forced_pairs: set[tuple[int, int]] = set()

    for candidate in range(1 << universe_size):
        if candidate in original or candidate.bit_count() < minimum_weight:
            continue
        missing = set()
        for member in remaining:
            joined = candidate | member
            if joined != candidate and joined not in present:
                missing.add(joined)
                if len(missing) > 1:
                    break
        if not missing:
            free_additions.append(candidate)
            continue
        if len(missing) == 1:
            forced = next(iter(missing))
            if (
                forced not in original
                and forced != candidate
                and forced.bit_count() >= minimum_weight
            ):
                forced_pairs.add(tuple(sorted((candidate, forced))))

    candidates = set(forced_pairs)
    for left_index, left in enumerate(free_additions):
        for right in free_additions[left_index + 1 :]:
            candidates.add((left, right))

    return tuple(
        replacements
        for replacements in sorted(candidates)
        if _pair_completion_is_closed(remaining, *replacements)
    )


def _two_swap_frequency_summary(
    frequencies: tuple[int, ...],
    removed_pair: tuple[int, int],
    replacements: tuple[int, int],
    target_size: int,
) -> tuple[int, int, tuple[int, ...]]:
    """Update frequencies exactly from the four changed incidence rows."""
    updated = list(frequencies)
    for mask, change in (
        (removed_pair[0], -1),
        (removed_pair[1], -1),
        (replacements[0], 1),
        (replacements[1], 1),
    ):
        remaining_bits = mask
        while remaining_bits:
            lowest = remaining_bits & -remaining_bits
            updated[lowest.bit_length() - 1] += change
            remaining_bits ^= lowest
    updated_frequencies = tuple(updated)
    maximum = max(updated_frequencies, default=0)
    cap = (target_size - 1) // 2
    pressure = sum(
        max(0, frequency - cap) ** 2 for frequency in updated_frequencies
    )
    return 2 * maximum - target_size, pressure, updated_frequencies


def _element_pair_distinction_counts(
    family: Iterable[int], universe_size: int
) -> tuple[int, ...]:
    """Count rows distinguishing each element pair in lexicographic order."""
    members = tuple(family)
    return tuple(
        sum(
            bool(member & (1 << left))
            != bool(member & (1 << right))
            for member in members
        )
        for left in range(universe_size)
        for right in range(left + 1, universe_size)
    )


def _principal_ideal_sizes(family: Iterable[int]) -> dict[int, int]:
    """Map each member t to the number of family members below t."""
    members = tuple(sorted(family))
    return {
        witness: sum((member | witness) == witness for member in members)
        for witness in members
    }


def _principal_character_metrics(
    family: Iterable[int], frequency_cap: int, target_characters: int
) -> tuple[int, int, int]:
    members = tuple(family)
    ideal_sizes = _principal_ideal_sizes(members)
    frequencies = tuple(
        len(members) - ideal_size
        for ideal_size in ideal_sizes.values()
    )
    positive_frequencies = sorted(
        frequency for frequency in frequencies if frequency > 0
    )
    eligible = sum(
        frequency <= frequency_cap for frequency in positive_frequencies
    )
    pressure = sum(
        max(0, frequency - frequency_cap) ** 2
        for frequency in positive_frequencies[:target_characters]
    ) + max(0, target_characters - len(positive_frequencies)) * (
        frequency_cap + 1
    ) ** 2
    uncovered = _uncovered_principal_character_pairs(
        members, frequencies, frequency_cap
    )
    return eligible, uncovered, pressure


def _character_objective_key(
    eligible: int,
    uncovered: int,
    pressure: int,
    target_characters: int,
) -> tuple[int, int, int, int]:
    return (
        max(0, target_characters - eligible),
        uncovered,
        pressure,
        -eligible,
    )


def _character_objective_energy(
    eligible: int,
    uncovered: int,
    pressure: int,
    target_characters: int,
    target_size: int,
    frequency_cap: int,
) -> float:
    """Encode the exact character key on an approximately unit first scale."""
    pair_bound = target_size * (target_size - 1) // 2
    pressure_bound = (
        target_characters * max(target_size, frequency_cap + 1) ** 2
    )
    eligible_penalty = target_size - min(eligible, target_size)
    packed = (
        (
            (
                max(0, target_characters - eligible) * (pair_bound + 1)
                + uncovered
            )
            * (pressure_bound + 1)
            + pressure
        )
        * (target_size + 1)
        + eligible_penalty
    )
    normalizer = (
        (pair_bound + 1) * (pressure_bound + 1) * (target_size + 1)
    )
    return packed / normalizer


def _barrier_character_objective_key(
    eligible: int,
    uncovered: int,
    barrier_excess: int,
    separator_pressure: int,
    character_pressure: int,
    target_characters: int,
) -> tuple[int, int, int, int, int, int]:
    return (
        max(0, target_characters - eligible),
        barrier_excess,
        uncovered,
        separator_pressure,
        character_pressure,
        -eligible,
    )


def _barrier_character_objective_energy(
    eligible: int,
    uncovered: int,
    barrier_excess: int,
    separator_pressure: int,
    character_pressure: int,
    target_characters: int,
    target_size: int,
) -> float:
    """Embed the barrier objective in a bounded lexicographic energy."""
    pair_bound = target_size * (target_size - 1) // 2
    separator_pressure_bound = pair_bound * target_size * target_size
    character_pressure_bound = (
        target_characters * target_size * target_size
    )
    scale = float(target_size + 1)
    energy = float(max(0, target_characters - eligible))
    energy += barrier_excess / scale
    scale *= pair_bound + 1
    energy += uncovered / scale
    scale *= separator_pressure_bound + 1
    energy += separator_pressure / scale
    scale *= character_pressure_bound + 1
    energy += character_pressure / scale
    scale *= target_size + 1
    energy += (target_size - min(eligible, target_size)) / scale
    return energy


def _embedding_provisional_objective_key(
    lower_bound: int,
    eligible: int,
    character_pressure: int,
    frequency_cap: int,
    target_characters: int,
) -> tuple[int, int, int, int, int]:
    return (
        max(0, lower_bound - frequency_cap),
        lower_bound,
        max(0, target_characters - eligible),
        character_pressure,
        -eligible,
    )


def _embedding_objective_key(
    lower_bound: int,
    greedy_columns: int,
    eligible: int,
    uncovered: int,
    barrier_excess: int,
    separator_pressure: int,
    character_pressure: int,
    frequency_cap: int,
    target_characters: int,
) -> tuple[int, int, int, int, int, int, int, int, int, int]:
    return (
        max(0, lower_bound - frequency_cap),
        max(0, greedy_columns - target_characters),
        lower_bound,
        max(0, target_characters - eligible),
        barrier_excess,
        uncovered,
        separator_pressure,
        character_pressure,
        greedy_columns,
        -eligible,
    )


def _embedding_objective_energy(
    lower_bound: int,
    greedy_columns: int,
    eligible: int,
    uncovered: int,
    barrier_excess: int,
    separator_pressure: int,
    character_pressure: int,
    frequency_cap: int,
    target_characters: int,
    target_size: int,
) -> float:
    """Return a bounded Metropolis surrogate, not an exact ranking key."""
    base = float(target_size + 2)
    pair_bound = target_size * (target_size - 1) // 2
    separator_bound = max(1, pair_bound * target_size * target_size)
    character_bound = max(1, target_characters * target_size * target_size)
    energy = float(max(0, lower_bound - frequency_cap))
    energy += max(0, greedy_columns - target_characters) / base
    energy += lower_bound / base**2
    energy += max(0, target_characters - eligible) / base**3
    energy += barrier_excess / base**4
    energy += (uncovered / max(1, pair_bound)) / base**5
    energy += (separator_pressure / separator_bound) / base**6
    energy += (character_pressure / character_bound) / base**7
    energy += greedy_columns / base**8
    energy += (target_size - min(eligible, target_size)) / base**9
    return energy


def _two_swap_character_frequencies(
    family: Iterable[int],
    ideal_sizes: dict[int, int],
    removed_pair: tuple[int, int],
    replacements: tuple[int, int],
) -> tuple[int, ...]:
    """Update every principal join-character frequency after a two-swap."""
    members = tuple(sorted(family))
    removed = set(removed_pair)
    proposal = tuple(
        sorted((set(members) - removed) | set(replacements))
    )
    frequencies = []
    for witness in proposal:
        if witness in ideal_sizes and witness not in removed:
            ideal_size = ideal_sizes[witness]
            ideal_size -= sum(
                (member | witness) == witness for member in removed_pair
            )
            ideal_size += sum(
                (member | witness) == witness for member in replacements
            )
        else:
            ideal_size = sum(
                (member | witness) == witness for member in proposal
            )
        frequencies.append(len(proposal) - ideal_size)
    return tuple(frequencies)


def _uncovered_principal_character_pairs(
    family: Iterable[int],
    character_frequencies: Iterable[int],
    frequency_cap: int,
) -> int:
    members = tuple(sorted(family))
    frequencies = tuple(character_frequencies)
    eligible_witnesses = tuple(
        witness
        for witness, frequency in zip(members, frequencies)
        if 0 < frequency <= frequency_cap
    )
    signature_counts: dict[int, int] = {}
    for member in members:
        signature = 0
        for column, witness in enumerate(eligible_witnesses):
            if member | witness != witness:
                signature |= 1 << column
        signature_counts[signature] = signature_counts.get(signature, 0) + 1
    return sum(
        count * (count - 1) // 2 for count in signature_counts.values()
    )


def _principal_character_conflict_metrics(
    family: Iterable[int],
    character_frequencies: Iterable[int],
    frequency_cap: int,
) -> tuple[int, int, int]:
    """Measure how expensive the row pairs missed by eligible characters are.

    Returns the number of uncovered row pairs, the largest excess of a
    pair's cheapest principal separator over the frequency cap, and the sum
    of squared excesses. Only pairs colliding under all currently eligible
    characters require the more expensive separator scan.
    """
    members = tuple(sorted(family))
    frequencies = tuple(character_frequencies)
    if len(members) != len(frequencies):
        raise ValueError("character frequencies must align with the family")
    eligible_indices = tuple(
        index
        for index, frequency in enumerate(frequencies)
        if 0 < frequency <= frequency_cap
    )
    signature_groups: dict[int, list[int]] = {}
    for row, member in enumerate(members):
        signature = 0
        for column, witness_index in enumerate(eligible_indices):
            witness = members[witness_index]
            if member | witness != witness:
                signature |= 1 << column
        signature_groups.setdefault(signature, []).append(row)

    uncovered = 0
    barrier_excess = 0
    separator_pressure = 0
    for rows in signature_groups.values():
        for left_index, left in enumerate(rows):
            for right in rows[left_index + 1 :]:
                minimum_separator = min(
                    frequency
                    for witness, frequency in zip(members, frequencies)
                    if (
                        (members[left] | witness != witness)
                        != (members[right] | witness != witness)
                    )
                )
                excess = minimum_separator - frequency_cap
                if excess <= 0:
                    raise AssertionError(
                        "eligible separator omitted from row signature"
                    )
                uncovered += 1
                barrier_excess = max(barrier_excess, excess)
                separator_pressure += excess * excess
    return uncovered, barrier_excess, separator_pressure


def _principal_embedding_lower_bound(
    family: Iterable[int],
    character_frequencies: Iterable[int],
    target_characters: int,
) -> int:
    """Lower-bound the cap of a distinct separating character embedding.

    Any target-character embedding needs that many positive characters and
    a character separating every row pair.  At the target-th smallest
    positive frequency, the existing conflict barrier is exactly the extra
    frequency needed to meet the latter condition.
    """
    members = tuple(sorted(family))
    frequencies = tuple(character_frequencies)
    if len(members) != len(frequencies):
        raise ValueError("character frequencies must align with the family")
    if target_characters <= 0:
        raise ValueError("target character count must be positive")
    positive = sorted(value for value in frequencies if value > 0)
    if len(positive) < target_characters:
        return len(members) + 1
    count_threshold = positive[target_characters - 1]
    _, barrier_excess, _ = _principal_character_conflict_metrics(
        members,
        frequencies,
        count_threshold,
    )
    return count_threshold + barrier_excess


def _greedy_principal_cover_indices(
    family: Iterable[int],
    character_frequencies: Iterable[int],
    frequency_cap: int,
) -> tuple[int, ...]:
    """Greedily cover every unordered row pair with eligible characters."""
    members = tuple(sorted(family))
    frequencies = tuple(character_frequencies)
    if len(members) != len(frequencies):
        raise ValueError("character frequencies must align with the family")
    eligible = tuple(
        index
        for index, value in enumerate(frequencies)
        if 0 < value <= frequency_cap
    )
    pair_count = len(members) * (len(members) - 1) // 2
    full_cover = (1 << pair_count) - 1
    covers: dict[int, int] = {}
    for index in eligible:
        witness = members[index]
        cover = 0
        pair = 0
        for left in range(len(members)):
            left_value = members[left] | witness != witness
            for right in range(left + 1, len(members)):
                if left_value != (members[right] | witness != witness):
                    cover |= 1 << pair
                pair += 1
        covers[index] = cover

    uncovered = full_cover
    selected: list[int] = []
    remaining = set(eligible)
    while uncovered:
        best_index = None
        best_gain = 0
        for index in sorted(remaining):
            gain = (covers[index] & uncovered).bit_count()
            if gain > best_gain:
                best_index = index
                best_gain = gain
        if best_index is None:
            raise ValueError("frequency cap cannot separate all rows")
        selected.append(best_index)
        remaining.remove(best_index)
        uncovered &= ~covers[best_index]
    return tuple(selected)


def _two_swap_evaluation_summary(
    original: FamilyEvaluation,
    distinction_counts: tuple[int, ...],
    removed_pair: tuple[int, int],
    replacements: tuple[int, int],
    universe_size: int,
    target_size: int,
    separation_weight: float = 4.0,
    unused_weight: float = 8.0,
    small_member_weight: float = 8.0,
    frequency_pressure_weight: float = 0.0,
) -> FamilyEvaluation:
    """Evaluate a two-swap from incidence-count deltas without rescanning rows."""
    delta, pressure, frequencies = _two_swap_frequency_summary(
        original.frequencies,
        removed_pair,
        replacements,
        target_size,
    )
    updated_distinctions = []
    pair_index = 0
    for left in range(universe_size):
        left_bit = 1 << left
        for right in range(left + 1, universe_size):
            right_bit = 1 << right
            count = distinction_counts[pair_index]
            for member in removed_pair:
                count -= bool(member & left_bit) != bool(member & right_bit)
            for member in replacements:
                count += bool(member & left_bit) != bool(member & right_bit)
            updated_distinctions.append(count)
            pair_index += 1
    nonseparating = sum(count == 0 for count in updated_distinctions)
    unused = sum(frequency == 0 for frequency in frequencies)
    small_members = original.small_members
    small_members -= sum(
        bool(member) and member.bit_count() <= 2 for member in removed_pair
    )
    small_members += sum(
        bool(member) and member.bit_count() <= 2 for member in replacements
    )
    size = original.size
    size_error = abs(size - target_size)
    score = (
        40.0 * size_error
        + float(delta)
        + separation_weight * nonseparating
        + unused_weight * unused
        + small_member_weight * small_members
        + frequency_pressure_weight * pressure
    )
    return FamilyEvaluation(
        size,
        frequencies,
        max(frequencies, default=0),
        delta,
        size_error,
        nonseparating,
        unused,
        small_members,
        pressure,
        score,
    )


def best_two_swap_neighbors(
    family: Iterable[int],
    universe_size: int,
    target_size: int,
    include_empty: bool,
    minimum_weight: int = 3,
    limit: int = 10,
    allow_structural_violations: bool = False,
    separation_weight: float = 100.0,
    unused_weight: float = 200.0,
    small_member_weight: float = 200.0,
    frequency_pressure_weight: float = 0.02,
    structure_first: bool = False,
    frequency_cap: int | None = None,
    principal_character_cap: int | None = None,
    principal_character_target: int = 13,
    character_first: bool = False,
) -> tuple[TwoSwapNeighbor, ...]:
    """Return the exact two-swap neighborhood's best members."""
    if limit <= 0:
        raise ValueError("neighbor limit must be positive")
    if principal_character_cap is not None and principal_character_cap < 0:
        raise ValueError("principal character cap must be nonnegative")
    if principal_character_target <= 0:
        raise ValueError("principal character target must be positive")
    if character_first and principal_character_cap is None:
        raise ValueError("character-first ranking requires a character cap")
    members = tuple(sorted(family))
    full_universe = (1 << universe_size) - 1
    if len(members) != target_size or not is_union_closed(members):
        raise ValueError("family violates size or closure")
    if (0 in members) != include_empty or full_universe not in members:
        raise ValueError("family violates the requested branch")
    original_evaluation = evaluate_family(
        members,
        universe_size,
        target_size,
    )
    distinction_counts = _element_pair_distinction_counts(
        members, universe_size
    )
    ideal_sizes = (
        _principal_ideal_sizes(members)
        if principal_character_cap is not None
        else None
    )

    protected = {full_universe}
    if include_empty:
        protected.add(0)
    seen_families: set[tuple[int, ...]] = set()
    retained: list[TwoSwapNeighbor] = []
    for removed_pair in pair_removable_members(members, protected):
        for replacements in admissible_pair_replacements(
            members,
            removed_pair,
            universe_size,
            minimum_weight,
        ):
            proposal = two_swap_family(members, removed_pair, replacements)
            if (0 in proposal) != include_empty:
                continue
            if proposal in seen_families:
                continue
            seen_families.add(proposal)
            delta, pressure, _frequencies = _two_swap_frequency_summary(
                original_evaluation.frequencies,
                removed_pair,
                replacements,
                target_size,
            )
            if (
                not allow_structural_violations
                and not character_first
                and retained
            ):
                worst = retained[-1]
                if len(retained) >= limit and (
                    delta,
                    pressure,
                    proposal,
                ) >= (
                    worst.evaluation.delta,
                    worst.evaluation.frequency_pressure,
                    worst.family,
                ):
                    continue
            evaluation = _two_swap_evaluation_summary(
                original_evaluation,
                distinction_counts,
                removed_pair,
                replacements,
                universe_size,
                target_size,
                separation_weight=separation_weight,
                unused_weight=unused_weight,
                small_member_weight=small_member_weight,
                frequency_pressure_weight=frequency_pressure_weight,
            )
            if (
                frequency_cap is not None
                and evaluation.max_frequency > frequency_cap
            ):
                continue
            if not allow_structural_violations and (
                evaluation.nonseparating
                or evaluation.unused_elements
                or evaluation.small_members
            ):
                continue
            eligible_characters = None
            character_pressure = None
            uncovered_character_pairs = None
            if principal_character_cap is not None:
                assert ideal_sizes is not None
                character_frequencies = _two_swap_character_frequencies(
                    members,
                    ideal_sizes,
                    removed_pair,
                    replacements,
                )
                eligible_characters = sum(
                    0 < frequency <= principal_character_cap
                    for frequency in character_frequencies
                )
                positive_frequencies = sorted(
                    frequency
                    for frequency in character_frequencies
                    if frequency > 0
                )
                character_pressure = sum(
                    max(0, frequency - principal_character_cap) ** 2
                    for frequency in positive_frequencies[
                        :principal_character_target
                    ]
                )
                character_pressure += max(
                    0,
                    principal_character_target - len(positive_frequencies),
                ) * (principal_character_cap + 1) ** 2
                uncovered_character_pairs = _uncovered_principal_character_pairs(
                    proposal,
                    character_frequencies,
                    principal_character_cap,
                )
            retained.append(
                TwoSwapNeighbor(
                    removed_pair,
                    replacements,
                    proposal,
                    evaluation,
                    eligible_characters,
                    character_pressure,
                    uncovered_character_pairs,
                )
            )
            if allow_structural_violations:
                if character_first:
                    retained.sort(
                        key=lambda neighbor: (
                            -min(
                                int(neighbor.eligible_characters or 0),
                                principal_character_target,
                            ),
                            int(neighbor.uncovered_character_pairs or 0),
                            int(neighbor.character_pressure or 0),
                            -int(neighbor.eligible_characters or 0),
                            neighbor.evaluation.nonseparating
                            + neighbor.evaluation.unused_elements
                            + neighbor.evaluation.small_members,
                            neighbor.evaluation.max_frequency,
                            neighbor.evaluation.frequency_pressure,
                            neighbor.family,
                        )
                    )
                elif structure_first:
                    retained.sort(
                        key=lambda neighbor: (
                            neighbor.evaluation.nonseparating
                            + neighbor.evaluation.unused_elements
                            + neighbor.evaluation.small_members,
                            neighbor.evaluation.delta,
                            neighbor.evaluation.frequency_pressure,
                            neighbor.family,
                        )
                    )
                else:
                    retained.sort(
                        key=lambda neighbor: (
                            neighbor.evaluation.score,
                            neighbor.family,
                        )
                    )
            else:
                if character_first:
                    retained.sort(
                        key=lambda neighbor: (
                            -min(
                                int(neighbor.eligible_characters or 0),
                                principal_character_target,
                            ),
                            int(neighbor.uncovered_character_pairs or 0),
                            int(neighbor.character_pressure or 0),
                            -int(neighbor.eligible_characters or 0),
                            neighbor.evaluation.delta,
                            neighbor.evaluation.frequency_pressure,
                            neighbor.family,
                        )
                    )
                else:
                    retained.sort(
                        key=lambda neighbor: (
                            neighbor.evaluation.delta,
                            neighbor.evaluation.frequency_pressure,
                            neighbor.family,
                        )
                    )
            if len(retained) > limit:
                retained.pop()
    return tuple(retained)


def two_swap_beam_search(
    initial_family: Iterable[int],
    universe_size: int,
    target_size: int,
    include_empty: bool,
    beam_width: int,
    depth: int,
    neighbor_limit: int,
    minimum_weight: int = 3,
    allow_structural_violations: bool = False,
    structure_first: bool = False,
    frequency_cap: int | None = None,
) -> TwoSwapBeamResult:
    """Search a bounded number of levels in the exact two-swap graph."""
    started = time.monotonic()
    if beam_width <= 0:
        raise ValueError("beam width must be positive")
    if depth <= 0:
        raise ValueError("depth must be positive")
    if neighbor_limit <= 0:
        raise ValueError("neighbor limit must be positive")
    initial = tuple(sorted(initial_family))
    full_universe = (1 << universe_size) - 1
    evaluation = evaluate_family(initial, universe_size, target_size)
    if (
        len(initial) != target_size
        or not is_union_closed(initial)
        or (0 in initial) != include_empty
        or full_universe not in initial
        or (
            not allow_structural_violations
            and (
                evaluation.nonseparating
                or evaluation.unused_elements
                or evaluation.small_members
            )
        )
        or (
            frequency_cap is not None
            and evaluation.max_frequency > frequency_cap
        )
    ):
        raise ValueError("initial family violates a hard invariant")

    best_family = initial
    best_evaluation = evaluation
    frontier = ((initial, evaluation),)
    seen = {initial}
    expanded_states = 0
    generated_neighbors = 0
    depth_reached = 0
    for level in range(1, depth + 1):
        candidates: dict[tuple[int, ...], FamilyEvaluation] = {}
        for current_family, _current_evaluation in frontier:
            neighbors = best_two_swap_neighbors(
                current_family,
                universe_size,
                target_size,
                include_empty,
                minimum_weight,
                neighbor_limit,
                allow_structural_violations=allow_structural_violations,
                structure_first=structure_first,
                frequency_cap=frequency_cap,
            )
            expanded_states += 1
            generated_neighbors += len(neighbors)
            for neighbor in neighbors:
                if neighbor.family in seen:
                    continue
                seen.add(neighbor.family)
                candidates[neighbor.family] = neighbor.evaluation
        if not candidates:
            break
        ranked = sorted(
            candidates.items(),
            key=lambda item: (
                (
                    item[1].nonseparating
                    + item[1].unused_elements
                    + item[1].small_members
                )
                if structure_first
                else 0,
                item[1].delta,
                item[1].frequency_pressure,
                item[0],
            ),
        )
        frontier = tuple(ranked[:beam_width])
        depth_reached = level
        candidate_family, candidate_evaluation = frontier[0]
        candidate_defects = (
            candidate_evaluation.nonseparating
            + candidate_evaluation.unused_elements
            + candidate_evaluation.small_members
        )
        best_defects = (
            best_evaluation.nonseparating
            + best_evaluation.unused_elements
            + best_evaluation.small_members
        )
        if (
            candidate_defects if structure_first else 0,
            candidate_evaluation.delta,
            candidate_evaluation.frequency_pressure,
            candidate_family,
        ) < (
            best_defects if structure_first else 0,
            best_evaluation.delta,
            best_evaluation.frequency_pressure,
            best_family,
        ):
            best_family = candidate_family
            best_evaluation = candidate_evaluation

    return TwoSwapBeamResult(
        best_family,
        best_evaluation,
        depth_reached,
        expanded_states,
        generated_neighbors,
        time.monotonic() - started,
    )


def character_two_swap_descent(
    initial_family: Iterable[int],
    universe_size: int,
    target_size: int,
    include_empty: bool,
    frequency_cap: int,
    target_characters: int,
    minimum_weight: int = 1,
    max_steps: int = 20,
    neighbor_limit: int = 10,
) -> CharacterDescentResult:
    """Take strict low-frequency-character improvements in exact neighborhoods."""
    started = time.monotonic()
    if frequency_cap < 0:
        raise ValueError("character frequency cap must be nonnegative")
    if target_characters <= 0:
        raise ValueError("target character count must be positive")
    if max_steps < 0:
        raise ValueError("max_steps must be nonnegative")
    if neighbor_limit <= 0:
        raise ValueError("neighbor_limit must be positive")
    family = tuple(sorted(set(initial_family)))
    full_universe = (1 << universe_size) - 1
    evaluation = evaluate_family(family, universe_size, target_size)
    if (
        len(family) != target_size
        or not is_union_closed(family)
        or (0 in family) != include_empty
        or full_universe not in family
        or evaluation.nonseparating
        or evaluation.unused_elements
        or evaluation.small_members
    ):
        raise ValueError("initial family violates a hard invariant")
    eligible, uncovered, pressure = _principal_character_metrics(
        family, frequency_cap, target_characters
    )
    steps = 0
    while steps < max_steps:
        neighbors = best_two_swap_neighbors(
            family,
            universe_size,
            target_size,
            include_empty,
            minimum_weight=minimum_weight,
            limit=neighbor_limit,
            allow_structural_violations=False,
            principal_character_cap=frequency_cap,
            principal_character_target=target_characters,
            character_first=True,
        )
        if not neighbors:
            break
        neighbor = neighbors[0]
        assert neighbor.eligible_characters is not None
        assert neighbor.character_pressure is not None
        assert neighbor.uncovered_character_pairs is not None
        if (
            -min(neighbor.eligible_characters, target_characters),
            neighbor.uncovered_character_pairs,
            neighbor.character_pressure,
            -neighbor.eligible_characters,
        ) >= (
            -min(eligible, target_characters),
            uncovered,
            pressure,
            -eligible,
        ):
            break
        family = neighbor.family
        eligible = neighbor.eligible_characters
        uncovered = neighbor.uncovered_character_pairs
        pressure = neighbor.character_pressure
        steps += 1
    return CharacterDescentResult(
        family,
        eligible,
        uncovered,
        pressure,
        steps,
        time.monotonic() - started,
    )


def character_two_swap_beam_search(
    initial_family: Iterable[int],
    universe_size: int,
    target_size: int,
    include_empty: bool,
    frequency_cap: int,
    target_characters: int,
    beam_width: int,
    depth: int,
    neighbor_limit: int,
    minimum_weight: int = 1,
) -> CharacterBeamResult:
    """Beam search ranked by low-frequency principal join characters."""
    started = time.monotonic()
    if beam_width <= 0:
        raise ValueError("beam width must be positive")
    if depth <= 0:
        raise ValueError("depth must be positive")
    if neighbor_limit <= 0:
        raise ValueError("neighbor limit must be positive")
    family = tuple(sorted(set(initial_family)))
    full_universe = (1 << universe_size) - 1
    evaluation = evaluate_family(family, universe_size, target_size)
    if (
        len(family) != target_size
        or not is_union_closed(family)
        or (0 in family) != include_empty
        or full_universe not in family
        or evaluation.nonseparating
        or evaluation.unused_elements
        or evaluation.small_members
    ):
        raise ValueError("initial family violates a hard invariant")
    eligible, uncovered, pressure = _principal_character_metrics(
        family, frequency_cap, target_characters
    )
    best_family = family
    best_eligible = eligible
    best_uncovered = uncovered
    best_pressure = pressure
    frontier = ((family, eligible, uncovered, pressure),)
    seen = {family}
    expanded_states = 0
    generated_neighbors = 0
    depth_reached = 0
    for level in range(1, depth + 1):
        candidates: dict[tuple[int, ...], tuple[int, int, int]] = {}
        for current, _eligible, _uncovered, _pressure in frontier:
            neighbors = best_two_swap_neighbors(
                current,
                universe_size,
                target_size,
                include_empty,
                minimum_weight=minimum_weight,
                limit=neighbor_limit,
                allow_structural_violations=False,
                principal_character_cap=frequency_cap,
                principal_character_target=target_characters,
                character_first=True,
            )
            expanded_states += 1
            generated_neighbors += len(neighbors)
            for neighbor in neighbors:
                if neighbor.family in seen:
                    continue
                assert neighbor.eligible_characters is not None
                assert neighbor.character_pressure is not None
                assert neighbor.uncovered_character_pairs is not None
                seen.add(neighbor.family)
                candidates[neighbor.family] = (
                    neighbor.eligible_characters,
                    neighbor.uncovered_character_pairs,
                    neighbor.character_pressure,
                )
                if (
                    -min(neighbor.eligible_characters, target_characters),
                    neighbor.uncovered_character_pairs,
                    neighbor.character_pressure,
                    -neighbor.eligible_characters,
                    neighbor.family,
                ) < (
                    -min(best_eligible, target_characters),
                    best_uncovered,
                    best_pressure,
                    -best_eligible,
                    best_family,
                ):
                    best_family = neighbor.family
                    best_eligible = neighbor.eligible_characters
                    best_uncovered = neighbor.uncovered_character_pairs
                    best_pressure = neighbor.character_pressure
        if not candidates:
            break
        ranked = sorted(
            candidates.items(),
            key=lambda item: (
                -min(item[1][0], target_characters),
                item[1][1],
                item[1][2],
                -item[1][0],
                item[0],
            ),
        )
        frontier = tuple(
            (candidate, metrics[0], metrics[1], metrics[2])
            for candidate, metrics in ranked[:beam_width]
        )
        depth_reached = level
    return CharacterBeamResult(
        best_family,
        best_eligible,
        best_uncovered,
        best_pressure,
        depth_reached,
        expanded_states,
        generated_neighbors,
        time.monotonic() - started,
    )


def character_two_swap_anneal(
    initial_family: Iterable[int],
    universe_size: int,
    target_size: int,
    include_empty: bool,
    frequency_cap: int,
    target_characters: int,
    seed: int,
    iterations: int,
    neighbor_limit: int,
    minimum_weight: int = 1,
    initial_temperature: float = 1.0,
    final_temperature: float = 0.001,
) -> CharacterAnnealResult:
    """Anneal over exact two-swap neighbor pools ranked by join characters."""
    started = time.monotonic()
    if frequency_cap < 0:
        raise ValueError("character frequency cap must be nonnegative")
    if target_characters <= 0:
        raise ValueError("target character count must be positive")
    if iterations < 0:
        raise ValueError("iterations must be nonnegative")
    if neighbor_limit <= 0:
        raise ValueError("neighbor_limit must be positive")
    if initial_temperature <= 0 or final_temperature <= 0:
        raise ValueError("temperature values must be positive")
    family = tuple(sorted(set(initial_family)))
    full_universe = (1 << universe_size) - 1
    evaluation = evaluate_family(family, universe_size, target_size)
    if (
        len(family) != target_size
        or not is_union_closed(family)
        or (0 in family) != include_empty
        or full_universe not in family
        or evaluation.nonseparating
        or evaluation.unused_elements
        or evaluation.small_members
    ):
        raise ValueError("initial family violates a hard invariant")

    eligible, uncovered, pressure = _principal_character_metrics(
        family, frequency_cap, target_characters
    )
    best_family = family
    best_eligible = eligible
    best_uncovered = uncovered
    best_pressure = pressure
    rng = random.Random(seed)
    attempted = 0
    accepted = 0

    for step in range(iterations):
        neighbors = best_two_swap_neighbors(
            family,
            universe_size,
            target_size,
            include_empty,
            minimum_weight=minimum_weight,
            limit=neighbor_limit,
            allow_structural_violations=False,
            principal_character_cap=frequency_cap,
            principal_character_target=target_characters,
            character_first=True,
        )
        if not neighbors:
            break
        attempted += 1
        neighbor = rng.choice(neighbors)
        assert neighbor.eligible_characters is not None
        assert neighbor.uncovered_character_pairs is not None
        assert neighbor.character_pressure is not None
        current_energy = _character_objective_energy(
            eligible,
            uncovered,
            pressure,
            target_characters,
            target_size,
            frequency_cap,
        )
        proposed_energy = _character_objective_energy(
            neighbor.eligible_characters,
            neighbor.uncovered_character_pairs,
            neighbor.character_pressure,
            target_characters,
            target_size,
            frequency_cap,
        )
        fraction = step / max(1, iterations - 1)
        temperature = initial_temperature * (
            final_temperature / initial_temperature
        ) ** fraction
        energy_increase = proposed_energy - current_energy
        if energy_increase <= 0 or rng.random() < math.exp(
            -energy_increase / temperature
        ):
            family = neighbor.family
            eligible = neighbor.eligible_characters
            uncovered = neighbor.uncovered_character_pairs
            pressure = neighbor.character_pressure
            accepted += 1

        if _character_objective_key(
            eligible,
            uncovered,
            pressure,
            target_characters,
        ) < _character_objective_key(
            best_eligible,
            best_uncovered,
            best_pressure,
            target_characters,
        ):
            best_family = family
            best_eligible = eligible
            best_uncovered = uncovered
            best_pressure = pressure

    return CharacterAnnealResult(
        seed,
        best_family,
        best_eligible,
        best_uncovered,
        best_pressure,
        iterations,
        attempted,
        accepted,
        time.monotonic() - started,
    )


def sampled_character_two_swap_anneal(
    initial_family: Iterable[int],
    universe_size: int,
    target_size: int,
    include_empty: bool,
    frequency_cap: int,
    target_characters: int,
    seed: int,
    iterations: int,
    neighbor_limit: int,
    pair_attempt_limit: int,
    minimum_weight: int = 1,
    initial_temperature: float = 1.0,
    final_temperature: float = 0.001,
    embedding_first: bool = False,
) -> CharacterAnnealResult:
    """Anneal after sampling one pair-removable deletion per iteration.

    Unlike character_two_swap_anneal, this heuristic does not scan every
    deletion pair. It shuffles the unprotected pairs, tests at most
    pair_attempt_limit of them for removability, and fully enumerates the
    legal two-set completions of the first pair that yields a valid neighbor.
    Every accepted state still satisfies all hard invariants.
    """
    started = time.monotonic()
    if frequency_cap < 0:
        raise ValueError("character frequency cap must be nonnegative")
    if target_characters <= 0:
        raise ValueError("target character count must be positive")
    if iterations < 0:
        raise ValueError("iterations must be nonnegative")
    if neighbor_limit <= 0:
        raise ValueError("neighbor_limit must be positive")
    if pair_attempt_limit <= 0:
        raise ValueError("pair_attempt_limit must be positive")
    if initial_temperature <= 0 or final_temperature <= 0:
        raise ValueError("temperature values must be positive")

    family = tuple(sorted(set(initial_family)))
    full_universe = (1 << universe_size) - 1
    evaluation = evaluate_family(family, universe_size, target_size)
    if (
        len(family) != target_size
        or not is_union_closed(family)
        or (0 in family) != include_empty
        or full_universe not in family
        or evaluation.nonseparating
        or evaluation.unused_elements
        or evaluation.small_members
    ):
        raise ValueError("initial family violates a hard invariant")

    eligible, uncovered, pressure = _principal_character_metrics(
        family, frequency_cap, target_characters
    )
    initial_ideal_sizes = _principal_ideal_sizes(family)
    initial_character_frequencies = tuple(
        len(family) - initial_ideal_sizes[witness]
        for witness in family
    )
    (
        conflict_uncovered,
        barrier_excess,
        separator_pressure,
    ) = _principal_character_conflict_metrics(
        family,
        initial_character_frequencies,
        frequency_cap,
    )
    if conflict_uncovered != uncovered:
        raise AssertionError("inconsistent uncovered-pair metrics")
    embedding_lower_bound = None
    greedy_cover_columns = None
    if embedding_first:
        embedding_lower_bound = _principal_embedding_lower_bound(
            family,
            initial_character_frequencies,
            target_characters,
        )
        greedy_cover_columns = len(
            _greedy_principal_cover_indices(
                family,
                initial_character_frequencies,
                embedding_lower_bound,
            )
        )
    best_family = family
    best_eligible = eligible
    best_uncovered = uncovered
    best_pressure = pressure
    best_barrier_excess = barrier_excess
    best_separator_pressure = separator_pressure
    best_embedding_lower_bound = embedding_lower_bound
    best_greedy_cover_columns = greedy_cover_columns
    rng = random.Random(seed)
    attempted = 0
    accepted = 0
    protected = {full_universe}
    if include_empty:
        protected.add(0)

    for step in range(iterations):
        original_evaluation = evaluate_family(
            family, universe_size, target_size
        )
        distinction_counts = _element_pair_distinction_counts(
            family, universe_size
        )
        ideal_sizes = _principal_ideal_sizes(family)
        removable_candidates = tuple(
            member for member in family if member not in protected
        )
        deletion_pairs = [
            (left, right)
            for left_index, left in enumerate(removable_candidates)
            for right in removable_candidates[left_index + 1 :]
        ]
        rng.shuffle(deletion_pairs)
        neighbors: list[TwoSwapNeighbor] = []

        for removed_pair in deletion_pairs[:pair_attempt_limit]:
            removed = set(removed_pair)
            remaining = tuple(
                member for member in family if member not in removed
            )
            if not is_union_closed(remaining):
                continue
            for replacements in admissible_pair_replacements(
                family,
                removed_pair,
                universe_size,
                minimum_weight,
            ):
                proposal = two_swap_family(
                    family, removed_pair, replacements
                )
                if (0 in proposal) != include_empty:
                    continue
                proposed_evaluation = _two_swap_evaluation_summary(
                    original_evaluation,
                    distinction_counts,
                    removed_pair,
                    replacements,
                    universe_size,
                    target_size,
                )
                if (
                    proposed_evaluation.nonseparating
                    or proposed_evaluation.unused_elements
                    or proposed_evaluation.small_members
                ):
                    continue
                character_frequencies = _two_swap_character_frequencies(
                    family,
                    ideal_sizes,
                    removed_pair,
                    replacements,
                )
                proposed_eligible = sum(
                    0 < frequency <= frequency_cap
                    for frequency in character_frequencies
                )
                positive_frequencies = sorted(
                    frequency
                    for frequency in character_frequencies
                    if frequency > 0
                )
                proposed_pressure = sum(
                    max(0, frequency - frequency_cap) ** 2
                    for frequency in positive_frequencies[:target_characters]
                )
                proposed_pressure += max(
                    0, target_characters - len(positive_frequencies)
                ) * (frequency_cap + 1) ** 2
                if embedding_first:
                    proposed_embedding_lower_bound = (
                        _principal_embedding_lower_bound(
                            proposal,
                            character_frequencies,
                            target_characters,
                        )
                    )
                    proposed_uncovered = None
                    proposed_barrier_excess = None
                    proposed_separator_pressure = None
                else:
                    (
                        proposed_uncovered,
                        proposed_barrier_excess,
                        proposed_separator_pressure,
                    ) = _principal_character_conflict_metrics(
                        proposal,
                        character_frequencies,
                        frequency_cap,
                    )
                    proposed_embedding_lower_bound = None
                neighbors.append(
                    TwoSwapNeighbor(
                        removed_pair,
                        replacements,
                        proposal,
                        proposed_evaluation,
                        proposed_eligible,
                        proposed_pressure,
                        proposed_uncovered,
                        proposed_barrier_excess,
                        proposed_separator_pressure,
                        proposed_embedding_lower_bound,
                    )
                )
                if not embedding_first:
                    neighbors.sort(
                        key=lambda neighbor: (
                            _barrier_character_objective_key(
                                int(neighbor.eligible_characters or 0),
                                int(
                                    neighbor.uncovered_character_pairs
                                    or 0
                                ),
                                int(
                                    neighbor.separator_barrier_excess
                                    or 0
                                ),
                                int(neighbor.separator_pressure or 0),
                                int(neighbor.character_pressure or 0),
                                target_characters,
                            ),
                            neighbor.evaluation.delta,
                            neighbor.evaluation.frequency_pressure,
                            neighbor.family,
                        )
                    )
                    if len(neighbors) > neighbor_limit:
                        neighbors.pop()
            if neighbors and embedding_first:
                neighbors.sort(
                    key=lambda neighbor: (
                        _embedding_provisional_objective_key(
                            int(neighbor.embedding_cap_lower_bound or 0),
                            int(neighbor.eligible_characters or 0),
                            int(neighbor.character_pressure or 0),
                            frequency_cap,
                            target_characters,
                        ),
                        neighbor.evaluation.delta,
                        neighbor.evaluation.frequency_pressure,
                        neighbor.family,
                    )
                )
                neighbors = neighbors[: 4 * neighbor_limit]
                covered_neighbors = []
                for provisional in neighbors:
                    assert (
                        provisional.embedding_cap_lower_bound is not None
                    )
                    proposal_ideal_sizes = _principal_ideal_sizes(
                        provisional.family
                    )
                    proposal_frequencies = tuple(
                        len(provisional.family)
                        - proposal_ideal_sizes[witness]
                        for witness in provisional.family
                    )
                    (
                        proposed_uncovered,
                        proposed_barrier_excess,
                        proposed_separator_pressure,
                    ) = _principal_character_conflict_metrics(
                        provisional.family,
                        proposal_frequencies,
                        frequency_cap,
                    )
                    greedy_columns = len(
                        _greedy_principal_cover_indices(
                            provisional.family,
                            proposal_frequencies,
                            provisional.embedding_cap_lower_bound,
                        )
                    )
                    covered_neighbors.append(
                        replace(
                            provisional,
                            uncovered_character_pairs=(
                                proposed_uncovered
                            ),
                            separator_barrier_excess=(
                                proposed_barrier_excess
                            ),
                            separator_pressure=proposed_separator_pressure,
                            greedy_cover_columns=greedy_columns,
                        )
                    )
                covered_neighbors.sort(
                    key=lambda neighbor: (
                        _embedding_objective_key(
                            int(neighbor.embedding_cap_lower_bound or 0),
                            int(neighbor.greedy_cover_columns or 0),
                            int(neighbor.eligible_characters or 0),
                            int(neighbor.uncovered_character_pairs or 0),
                            int(neighbor.separator_barrier_excess or 0),
                            int(neighbor.separator_pressure or 0),
                            int(neighbor.character_pressure or 0),
                            frequency_cap,
                            target_characters,
                        ),
                        neighbor.evaluation.delta,
                        neighbor.evaluation.frequency_pressure,
                        neighbor.family,
                    )
                )
                neighbors = covered_neighbors[:neighbor_limit]
            if neighbors:
                break

        if not neighbors:
            continue
        attempted += 1
        neighbor = rng.choice(neighbors)
        assert neighbor.eligible_characters is not None
        assert neighbor.uncovered_character_pairs is not None
        assert neighbor.character_pressure is not None
        assert neighbor.separator_barrier_excess is not None
        assert neighbor.separator_pressure is not None
        if embedding_first:
            assert embedding_lower_bound is not None
            assert greedy_cover_columns is not None
            assert neighbor.embedding_cap_lower_bound is not None
            assert neighbor.greedy_cover_columns is not None
            current_energy = _embedding_objective_energy(
                embedding_lower_bound,
                greedy_cover_columns,
                eligible,
                uncovered,
                barrier_excess,
                separator_pressure,
                pressure,
                frequency_cap,
                target_characters,
                target_size,
            )
            proposed_energy = _embedding_objective_energy(
                neighbor.embedding_cap_lower_bound,
                neighbor.greedy_cover_columns,
                neighbor.eligible_characters,
                neighbor.uncovered_character_pairs,
                neighbor.separator_barrier_excess,
                neighbor.separator_pressure,
                neighbor.character_pressure,
                frequency_cap,
                target_characters,
                target_size,
            )
        else:
            current_energy = _barrier_character_objective_energy(
                eligible,
                uncovered,
                barrier_excess,
                separator_pressure,
                pressure,
                target_characters,
                target_size,
            )
            proposed_energy = _barrier_character_objective_energy(
                neighbor.eligible_characters,
                neighbor.uncovered_character_pairs,
                neighbor.separator_barrier_excess,
                neighbor.separator_pressure,
                neighbor.character_pressure,
                target_characters,
                target_size,
            )
        fraction = step / max(1, iterations - 1)
        temperature = initial_temperature * (
            final_temperature / initial_temperature
        ) ** fraction
        energy_increase = proposed_energy - current_energy
        if energy_increase <= 0 or rng.random() < math.exp(
            -energy_increase / temperature
        ):
            family = neighbor.family
            eligible = neighbor.eligible_characters
            uncovered = neighbor.uncovered_character_pairs
            barrier_excess = neighbor.separator_barrier_excess
            separator_pressure = neighbor.separator_pressure
            pressure = neighbor.character_pressure
            embedding_lower_bound = (
                neighbor.embedding_cap_lower_bound
                if embedding_first
                else None
            )
            greedy_cover_columns = (
                neighbor.greedy_cover_columns
                if embedding_first
                else None
            )
            accepted += 1

        if embedding_first:
            assert embedding_lower_bound is not None
            assert greedy_cover_columns is not None
            assert best_embedding_lower_bound is not None
            assert best_greedy_cover_columns is not None
            improved = _embedding_objective_key(
                embedding_lower_bound,
                greedy_cover_columns,
                eligible,
                uncovered,
                barrier_excess,
                separator_pressure,
                pressure,
                frequency_cap,
                target_characters,
            ) < _embedding_objective_key(
                best_embedding_lower_bound,
                best_greedy_cover_columns,
                best_eligible,
                best_uncovered,
                best_barrier_excess,
                best_separator_pressure,
                best_pressure,
                frequency_cap,
                target_characters,
            )
        else:
            improved = _barrier_character_objective_key(
                eligible,
                uncovered,
                barrier_excess,
                separator_pressure,
                pressure,
                target_characters,
            ) < _barrier_character_objective_key(
                best_eligible,
                best_uncovered,
                best_barrier_excess,
                best_separator_pressure,
                best_pressure,
                target_characters,
            )
        if improved:
            best_family = family
            best_eligible = eligible
            best_uncovered = uncovered
            best_pressure = pressure
            best_barrier_excess = barrier_excess
            best_separator_pressure = separator_pressure
            best_embedding_lower_bound = embedding_lower_bound
            best_greedy_cover_columns = greedy_cover_columns

    return CharacterAnnealResult(
        seed,
        best_family,
        best_eligible,
        best_uncovered,
        best_pressure,
        iterations,
        attempted,
        accepted,
        time.monotonic() - started,
        best_barrier_excess,
        best_separator_pressure,
        best_embedding_lower_bound,
        best_greedy_cover_columns,
    )


def best_swap_neighbor(
    family: Iterable[int],
    universe_size: int,
    target_size: int,
    include_empty: bool,
    minimum_weight: int = 3,
) -> SwapNeighbor | None:
    """Return the structurally valid neighbor minimizing (delta, pressure)."""
    members = tuple(sorted(set(family)))
    full_universe = (1 << universe_size) - 1
    protected = {full_universe}
    if include_empty:
        protected.add(0)
    best: SwapNeighbor | None = None
    for removed in removable_members(members, protected):
        for replacement in admissible_replacements(
            members,
            removed,
            universe_size,
            minimum_weight,
        ):
            proposal = swap_member(members, removed, replacement)
            evaluation = evaluate_family(
                proposal,
                universe_size,
                target_size,
            )
            if (
                evaluation.nonseparating
                or evaluation.unused_elements
                or evaluation.small_members
            ):
                continue
            neighbor = SwapNeighbor(
                removed,
                replacement,
                proposal,
                evaluation,
            )
            if best is None or (
                evaluation.delta,
                evaluation.frequency_pressure,
                removed,
                replacement,
            ) < (
                best.evaluation.delta,
                best.evaluation.frequency_pressure,
                best.removed,
                best.replacement,
            ):
                best = neighbor
    return best


def steepest_descent(
    initial_family: Iterable[int],
    universe_size: int,
    target_size: int,
    include_empty: bool,
    minimum_weight: int = 3,
    max_steps: int = 100,
) -> SwapDescentResult:
    """Repeatedly take the best strict (delta, pressure) swap improvement."""
    started = time.monotonic()
    family = tuple(sorted(set(initial_family)))
    evaluation = evaluate_family(family, universe_size, target_size)
    if (
        len(family) != target_size
        or not is_union_closed(family)
        or evaluation.nonseparating
        or evaluation.unused_elements
        or evaluation.small_members
    ):
        raise ValueError("initial family violates a hard invariant")
    steps = 0
    while steps < max_steps:
        neighbor = best_swap_neighbor(
            family,
            universe_size,
            target_size,
            include_empty,
            minimum_weight,
        )
        if neighbor is None or (
            neighbor.evaluation.delta,
            neighbor.evaluation.frequency_pressure,
        ) >= (
            evaluation.delta,
            evaluation.frequency_pressure,
        ):
            break
        family = neighbor.family
        evaluation = neighbor.evaluation
        steps += 1
    return SwapDescentResult(
        family,
        evaluation,
        steps,
        time.monotonic() - started,
    )


def swap_anneal(
    initial_family: Iterable[int],
    universe_size: int,
    target_size: int,
    include_empty: bool,
    seed: int,
    iterations: int,
    minimum_weight: int = 3,
    frequency_pressure_weight: float = 0.02,
    initial_temperature: float = 12.0,
    final_temperature: float = 0.03,
    allow_structural_violations: bool = False,
    separation_weight: float = 100.0,
    unused_weight: float = 200.0,
    small_member_weight: float = 200.0,
    frequency_cap: int | None = None,
) -> SwapSearchResult:
    """Anneal through closure-preserving one-for-one swaps.

    By default the search remains inside the full-use, separating, no-small-
    member region.  The relaxed mode permits those defects as intermediate
    states while retaining size, union closure, the empty-set branch, and the
    full universe.
    """
    started = time.monotonic()
    if initial_temperature <= 0 or final_temperature <= 0:
        raise ValueError("temperature values must be positive")
    family = tuple(sorted(set(initial_family)))
    full_universe = (1 << universe_size) - 1
    if len(family) != target_size:
        raise ValueError("initial family has the wrong size")
    if not is_union_closed(family):
        raise ValueError("initial family is not union-closed")
    if (0 in family) != include_empty:
        raise ValueError("initial family is in the wrong empty-set branch")
    if full_universe not in family:
        raise ValueError("initial family does not contain the full universe")

    evaluation = evaluate_family(
        family,
        universe_size,
        target_size,
        separation_weight=separation_weight,
        unused_weight=unused_weight,
        small_member_weight=small_member_weight,
        frequency_pressure_weight=frequency_pressure_weight,
    )
    if frequency_cap is not None and evaluation.max_frequency > frequency_cap:
        raise ValueError("initial family exceeds the hard frequency cap")
    if not allow_structural_violations and (
        evaluation.nonseparating
        or evaluation.unused_elements
        or evaluation.small_members
    ):
        raise ValueError("initial family violates a hard structural invariant")

    rng = random.Random(seed)
    structurally_valid = not (
        evaluation.nonseparating
        or evaluation.unused_elements
        or evaluation.small_members
    )
    best_valid_family = family if structurally_valid else None
    best_valid_evaluation = evaluation if structurally_valid else None
    best_score_family = family
    best_score_evaluation = evaluation
    attempted = 0
    accepted = 0
    protected = {full_universe}
    if include_empty:
        protected.add(0)

    for step in range(iterations):
        removable = removable_members(family, protected)
        if not removable:
            break
        maximum = evaluation.max_frequency
        bottleneck_mask = sum(
            1 << element
            for element, frequency in enumerate(evaluation.frequencies)
            if frequency == maximum
        )
        best_removal_score = max(
            (member & bottleneck_mask).bit_count() for member in removable
        )
        removal_pool = tuple(
            member
            for member in removable
            if (member & bottleneck_mask).bit_count()
            >= max(0, best_removal_score - 1)
        )
        removed = rng.choice(removal_pool)
        replacements = admissible_replacements(
            family,
            removed,
            universe_size,
            minimum_weight,
        )
        valid_proposals = []
        for replacement in replacements:
            proposal = swap_member(family, removed, replacement)
            proposed_evaluation = evaluate_family(
                proposal,
                universe_size,
                target_size,
                separation_weight=separation_weight,
                unused_weight=unused_weight,
                small_member_weight=small_member_weight,
                frequency_pressure_weight=frequency_pressure_weight,
            )
            if (
                frequency_cap is not None
                and proposed_evaluation.max_frequency > frequency_cap
            ):
                continue
            if not allow_structural_violations and (
                proposed_evaluation.nonseparating
                or proposed_evaluation.unused_elements
                or proposed_evaluation.small_members
            ):
                continue
            valid_proposals.append((proposal, proposed_evaluation))
        if not valid_proposals:
            continue

        attempted += 1
        proposal, proposed_evaluation = rng.choice(valid_proposals)
        fraction = step / max(1, iterations - 1)
        temperature = initial_temperature * (
            final_temperature / initial_temperature
        ) ** fraction
        change = proposed_evaluation.score - evaluation.score
        if change <= 0 or rng.random() < math.exp(-change / temperature):
            family = proposal
            evaluation = proposed_evaluation
            accepted += 1
            if (
                evaluation.score,
                evaluation.delta,
                evaluation.frequency_pressure,
            ) < (
                best_score_evaluation.score,
                best_score_evaluation.delta,
                best_score_evaluation.frequency_pressure,
            ):
                best_score_family = family
                best_score_evaluation = evaluation
            structurally_valid = not (
                evaluation.nonseparating
                or evaluation.unused_elements
                or evaluation.small_members
            )
            if structurally_valid and (
                best_valid_evaluation is None
                or (
                    evaluation.delta,
                    evaluation.frequency_pressure,
                    evaluation.score,
                )
                < (
                    best_valid_evaluation.delta,
                    best_valid_evaluation.frequency_pressure,
                    best_valid_evaluation.score,
                )
            ):
                best_valid_family = family
                best_valid_evaluation = evaluation

    if best_valid_family is None or best_valid_evaluation is None:
        returned_family = best_score_family
        returned_evaluation = best_score_evaluation
    else:
        returned_family = best_valid_family
        returned_evaluation = best_valid_evaluation

    return SwapSearchResult(
        seed,
        returned_family,
        returned_evaluation,
        iterations,
        attempted,
        accepted,
        time.monotonic() - started,
        best_score_family,
        best_score_evaluation,
    )


def _read_bitsets(path: Path) -> tuple[tuple[int, ...], int]:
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
    parser.add_argument("source", type=Path)
    parser.add_argument("--target-size", type=int, required=True)
    parser.add_argument("--include-empty", action="store_true")
    parser.add_argument(
        "--search-mode",
        choices=(
            "anneal",
            "beam",
            "character-descent",
            "character-beam",
            "character-anneal",
            "sampled-character-anneal",
            "sampled-embedding-anneal",
        ),
        default="anneal",
    )
    parser.add_argument("--iterations", type=int, default=2_000)
    parser.add_argument("--seeds", type=int, nargs="+")
    parser.add_argument("--minimum-weight", type=int, default=3)
    parser.add_argument("--frequency-pressure-weight", type=float, default=0.02)
    parser.add_argument("--initial-temperature", type=float, default=12.0)
    parser.add_argument("--final-temperature", type=float, default=0.03)
    parser.add_argument("--allow-structural-violations", action="store_true")
    parser.add_argument("--separation-weight", type=float, default=100.0)
    parser.add_argument("--unused-weight", type=float, default=200.0)
    parser.add_argument("--small-member-weight", type=float, default=200.0)
    parser.add_argument("--hard-frequency-cap", type=int)
    parser.add_argument("--structure-first", action="store_true")
    parser.add_argument("--beam-width", type=int, default=4)
    parser.add_argument("--beam-depth", type=int, default=3)
    parser.add_argument("--neighbor-limit", type=int, default=20)
    parser.add_argument("--pair-attempt-limit", type=int, default=64)
    parser.add_argument("--principal-character-cap", type=int)
    parser.add_argument("--principal-character-target", type=int, default=13)
    parser.add_argument("--output-directory", type=Path, default=Path("results"))
    args = parser.parse_args()

    family, universe_size = _read_bitsets(args.source)
    args.output_directory.mkdir(parents=True, exist_ok=True)
    if args.search_mode == "sampled-embedding-anneal":
        if args.principal_character_cap is None:
            parser.error(
                "--principal-character-cap is required for "
                "sampled-embedding-anneal"
            )
        if not args.seeds:
            parser.error(
                "--seeds is required for sampled-embedding-anneal"
            )
        for seed in args.seeds:
            result = sampled_character_two_swap_anneal(
                family,
                universe_size,
                args.target_size,
                args.include_empty,
                args.principal_character_cap,
                args.principal_character_target,
                seed,
                args.iterations,
                args.neighbor_limit,
                args.pair_attempt_limit,
                args.minimum_weight,
                args.initial_temperature,
                args.final_temperature,
                embedding_first=True,
            )
            if (
                result.embedding_cap_lower_bound is None
                or result.greedy_cover_columns is None
            ):
                raise AssertionError("embedding metrics were not populated")
            stem = (
                f"sampled_embedding_anneal_m{universe_size}"
                f"_n{args.target_size}"
                f"_cap{args.principal_character_cap}"
                f"_lowerbound{result.embedding_cap_lower_bound}"
                f"_greedy{result.greedy_cover_columns}"
                f"_eligible{result.eligible_characters}"
                f"_uncovered{result.uncovered_character_pairs}"
                f"_barrier{result.separator_barrier_excess}"
                f"_empty{int(args.include_empty)}_seed{seed}"
            )
            certificate = args.output_directory / f"{stem}.txt"
            metadata = args.output_directory / f"{stem}.json"
            certificate.write_text(
                "\n".join(
                    f"{member:0{universe_size}b}"
                    for member in result.family
                )
                + "\n",
                encoding="utf-8",
            )
            metadata.write_text(
                json.dumps(
                    {
                        "source": str(args.source),
                        "search_mode": "sampled-embedding-anneal",
                        "objective_version": "threshold-crossing-v2",
                        "evidence_class": "heuristic",
                        "seed": seed,
                        "frequency_cap": args.principal_character_cap,
                        "target_characters": (
                            args.principal_character_target
                        ),
                        "minimum_weight": args.minimum_weight,
                        "iterations": result.iterations,
                        "neighbor_limit": args.neighbor_limit,
                        "pair_attempt_limit": args.pair_attempt_limit,
                        "initial_temperature": args.initial_temperature,
                        "final_temperature": args.final_temperature,
                        "attempted_moves": result.attempted_moves,
                        "accepted_moves": result.accepted_moves,
                        "embedding_cap_lower_bound": (
                            result.embedding_cap_lower_bound
                        ),
                        "greedy_cover_columns": (
                            result.greedy_cover_columns
                        ),
                        "eligible_characters": (
                            result.eligible_characters
                        ),
                        "uncovered_character_pairs": (
                            result.uncovered_character_pairs
                        ),
                        "separator_barrier_excess": (
                            result.separator_barrier_excess
                        ),
                        "separator_pressure": result.separator_pressure,
                        "character_pressure": result.character_pressure,
                        "elapsed_seconds": result.elapsed_seconds,
                    },
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
            print(
                f"mode=sampled-embedding-anneal seed={seed} "
                f"lowerbound={result.embedding_cap_lower_bound} "
                f"greedy={result.greedy_cover_columns} "
                f"eligible={result.eligible_characters} "
                f"uncovered={result.uncovered_character_pairs} "
                f"barrier={result.separator_barrier_excess} "
                f"accepted={result.accepted_moves}/"
                f"{result.attempted_moves} "
                f"seconds={result.elapsed_seconds:.3f} "
                f"certificate={certificate}",
                flush=True,
            )
        return 0
    if args.search_mode == "sampled-character-anneal":
        if args.principal_character_cap is None:
            parser.error(
                "--principal-character-cap is required for "
                "sampled-character-anneal"
            )
        if not args.seeds:
            parser.error(
                "--seeds is required for sampled-character-anneal"
            )
        for seed in args.seeds:
            result = sampled_character_two_swap_anneal(
                family,
                universe_size,
                args.target_size,
                args.include_empty,
                args.principal_character_cap,
                args.principal_character_target,
                seed,
                args.iterations,
                args.neighbor_limit,
                args.pair_attempt_limit,
                args.minimum_weight,
                args.initial_temperature,
                args.final_temperature,
            )
            stem = (
                f"sampled_character_anneal_m{universe_size}"
                f"_n{args.target_size}"
                f"_cap{args.principal_character_cap}"
                f"_eligible{result.eligible_characters}"
                f"_uncovered{result.uncovered_character_pairs}"
                f"_barrier{result.separator_barrier_excess}"
                f"_separatorpressure{result.separator_pressure}"
                f"_pressure{result.character_pressure}"
                f"_empty{int(args.include_empty)}_seed{seed}"
            )
            certificate = args.output_directory / f"{stem}.txt"
            metadata = args.output_directory / f"{stem}.json"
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
                        "source": str(args.source),
                        "search_mode": "sampled-character-anneal",
                        "seed": seed,
                        "frequency_cap": args.principal_character_cap,
                        "target_characters": (
                            args.principal_character_target
                        ),
                        "minimum_weight": args.minimum_weight,
                        "iterations": result.iterations,
                        "neighbor_limit": args.neighbor_limit,
                        "pair_attempt_limit": args.pair_attempt_limit,
                        "initial_temperature": args.initial_temperature,
                        "final_temperature": args.final_temperature,
                        "attempted_moves": result.attempted_moves,
                        "accepted_moves": result.accepted_moves,
                        "eligible_characters": (
                            result.eligible_characters
                        ),
                        "uncovered_character_pairs": (
                            result.uncovered_character_pairs
                        ),
                        "separator_barrier_excess": (
                            result.separator_barrier_excess
                        ),
                        "separator_pressure": result.separator_pressure,
                        "character_pressure": (
                            result.character_pressure
                        ),
                        "elapsed_seconds": result.elapsed_seconds,
                    },
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
            print(
                f"mode=sampled-character-anneal seed={seed} "
                f"eligible={result.eligible_characters} "
                f"uncovered={result.uncovered_character_pairs} "
                f"barrier={result.separator_barrier_excess} "
                f"separatorpressure={result.separator_pressure} "
                f"pressure={result.character_pressure} "
                f"accepted={result.accepted_moves}/"
                f"{result.attempted_moves} "
                f"seconds={result.elapsed_seconds:.3f} "
                f"certificate={certificate}",
                flush=True,
            )
        return 0
    if args.search_mode == "character-anneal":
        if args.principal_character_cap is None:
            parser.error(
                "--principal-character-cap is required for character-anneal"
            )
        if not args.seeds:
            parser.error(
                "--seeds is required for character-anneal"
            )
        for seed in args.seeds:
            result = character_two_swap_anneal(
                family,
                universe_size,
                args.target_size,
                args.include_empty,
                args.principal_character_cap,
                args.principal_character_target,
                seed,
                args.iterations,
                args.neighbor_limit,
                args.minimum_weight,
                args.initial_temperature,
                args.final_temperature,
            )
            stem = (
                f"character_anneal_m{universe_size}_n{args.target_size}"
                f"_cap{args.principal_character_cap}"
                f"_eligible{result.eligible_characters}"
                f"_uncovered{result.uncovered_character_pairs}"
                f"_pressure{result.character_pressure}"
                f"_empty{int(args.include_empty)}_seed{seed}"
            )
            certificate = args.output_directory / f"{stem}.txt"
            metadata = args.output_directory / f"{stem}.json"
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
                        "source": str(args.source),
                        "search_mode": "character-anneal",
                        "seed": seed,
                        "frequency_cap": args.principal_character_cap,
                        "target_characters": (
                            args.principal_character_target
                        ),
                        "minimum_weight": args.minimum_weight,
                        "iterations": result.iterations,
                        "neighbor_limit": args.neighbor_limit,
                        "initial_temperature": args.initial_temperature,
                        "final_temperature": args.final_temperature,
                        "attempted_moves": result.attempted_moves,
                        "accepted_moves": result.accepted_moves,
                        "eligible_characters": (
                            result.eligible_characters
                        ),
                        "uncovered_character_pairs": (
                            result.uncovered_character_pairs
                        ),
                        "character_pressure": (
                            result.character_pressure
                        ),
                        "elapsed_seconds": result.elapsed_seconds,
                    },
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
            print(
                f"mode=character-anneal seed={seed} "
                f"eligible={result.eligible_characters} "
                f"uncovered={result.uncovered_character_pairs} "
                f"pressure={result.character_pressure} "
                f"accepted={result.accepted_moves}/"
                f"{result.attempted_moves} "
                f"seconds={result.elapsed_seconds:.3f} "
                f"certificate={certificate}",
                flush=True,
            )
        return 0
    if args.search_mode == "character-beam":
        if args.principal_character_cap is None:
            parser.error(
                "--principal-character-cap is required for character-beam"
            )
        result = character_two_swap_beam_search(
            family,
            universe_size,
            args.target_size,
            args.include_empty,
            args.principal_character_cap,
            args.principal_character_target,
            args.beam_width,
            args.beam_depth,
            args.neighbor_limit,
            args.minimum_weight,
        )
        stem = (
            f"character_beam_m{universe_size}_n{args.target_size}"
            f"_cap{args.principal_character_cap}"
            f"_eligible{result.eligible_characters}"
            f"_uncovered{result.uncovered_character_pairs}"
            f"_pressure{result.character_pressure}"
            f"_empty{int(args.include_empty)}"
            f"_width{args.beam_width}_depth{args.beam_depth}"
        )
        certificate = args.output_directory / f"{stem}.txt"
        metadata = args.output_directory / f"{stem}.json"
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
                    "source": str(args.source),
                    "search_mode": "character-beam",
                    "frequency_cap": args.principal_character_cap,
                    "target_characters": args.principal_character_target,
                    "minimum_weight": args.minimum_weight,
                    "beam_width": args.beam_width,
                    "beam_depth": args.beam_depth,
                    "neighbor_limit": args.neighbor_limit,
                    "depth_reached": result.depth_reached,
                    "expanded_states": result.expanded_states,
                    "generated_neighbors": result.generated_neighbors,
                    "eligible_characters": result.eligible_characters,
                    "uncovered_character_pairs": (
                        result.uncovered_character_pairs
                    ),
                    "character_pressure": result.character_pressure,
                    "elapsed_seconds": result.elapsed_seconds,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        print(
            f"mode=character-beam eligible={result.eligible_characters} "
            f"uncovered={result.uncovered_character_pairs} "
            f"pressure={result.character_pressure} "
            f"depth={result.depth_reached}/{args.beam_depth} "
            f"expanded={result.expanded_states} "
            f"neighbors={result.generated_neighbors} "
            f"seconds={result.elapsed_seconds:.3f} "
            f"certificate={certificate}",
            flush=True,
        )
        return 0
    if args.search_mode == "character-descent":
        if args.principal_character_cap is None:
            parser.error(
                "--principal-character-cap is required for character-descent"
            )
        result = character_two_swap_descent(
            family,
            universe_size,
            args.target_size,
            args.include_empty,
            args.principal_character_cap,
            args.principal_character_target,
            args.minimum_weight,
            args.iterations,
            args.neighbor_limit,
        )
        stem = (
            f"character_descent_m{universe_size}_n{args.target_size}"
            f"_cap{args.principal_character_cap}"
            f"_eligible{result.eligible_characters}"
            f"_uncovered{result.uncovered_character_pairs}"
            f"_pressure{result.character_pressure}"
            f"_empty{int(args.include_empty)}"
        )
        certificate = args.output_directory / f"{stem}.txt"
        metadata = args.output_directory / f"{stem}.json"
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
                    "source": str(args.source),
                    "search_mode": "character-descent",
                    "frequency_cap": args.principal_character_cap,
                    "target_characters": args.principal_character_target,
                    "minimum_weight": args.minimum_weight,
                    "steps": result.steps,
                    "eligible_characters": result.eligible_characters,
                    "uncovered_character_pairs": (
                        result.uncovered_character_pairs
                    ),
                    "character_pressure": result.character_pressure,
                    "elapsed_seconds": result.elapsed_seconds,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        print(
            f"mode=character-descent eligible={result.eligible_characters} "
            f"uncovered={result.uncovered_character_pairs} "
            f"pressure={result.character_pressure} steps={result.steps} "
            f"seconds={result.elapsed_seconds:.3f} "
            f"certificate={certificate}",
            flush=True,
        )
        return 0
    if args.search_mode == "beam":
        result = two_swap_beam_search(
            family,
            universe_size,
            args.target_size,
            args.include_empty,
            args.beam_width,
            args.beam_depth,
            args.neighbor_limit,
            args.minimum_weight,
            args.allow_structural_violations,
            args.structure_first,
            args.hard_frequency_cap,
        )
        stem = (
            f"two_swap_beam_m{universe_size}_n{args.target_size}"
            f"_delta{result.evaluation.delta}"
            f"_empty{int(args.include_empty)}"
            f"_width{args.beam_width}_depth{args.beam_depth}"
        )
        certificate = args.output_directory / f"{stem}.txt"
        metadata = args.output_directory / f"{stem}.json"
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
                    "source": str(args.source),
                    "search_mode": "beam",
                    "beam_width": args.beam_width,
                    "beam_depth": args.beam_depth,
                    "neighbor_limit": args.neighbor_limit,
                    "minimum_weight": args.minimum_weight,
                    "allow_structural_violations": (
                        args.allow_structural_violations
                    ),
                    "structure_first": args.structure_first,
                    "hard_frequency_cap": args.hard_frequency_cap,
                    "depth_reached": result.depth_reached,
                    "expanded_states": result.expanded_states,
                    "generated_neighbors": result.generated_neighbors,
                    "elapsed_seconds": result.elapsed_seconds,
                    "family_size": result.evaluation.size,
                    "frequencies": result.evaluation.frequencies,
                    "max_frequency": result.evaluation.max_frequency,
                    "delta": result.evaluation.delta,
                    "frequency_pressure": result.evaluation.frequency_pressure,
                    "nonseparating_pairs": result.evaluation.nonseparating,
                    "unused_elements": result.evaluation.unused_elements,
                    "small_members": result.evaluation.small_members,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        print(
            f"mode=beam delta={result.evaluation.delta} "
            f"maxfreq={result.evaluation.max_frequency} "
            f"pressure={result.evaluation.frequency_pressure} "
            f"depth={result.depth_reached}/{args.beam_depth} "
            f"expanded={result.expanded_states} "
            f"neighbors={result.generated_neighbors} "
            f"seconds={result.elapsed_seconds:.3f} "
            f"certificate={certificate}",
            flush=True,
        )
        return 0

    if not args.seeds:
        parser.error("--seeds is required when --search-mode=anneal")
    for seed in args.seeds:
        result = swap_anneal(
            family,
            universe_size,
            args.target_size,
            args.include_empty,
            seed,
            args.iterations,
            args.minimum_weight,
            args.frequency_pressure_weight,
            args.initial_temperature,
            args.final_temperature,
            args.allow_structural_violations,
            args.separation_weight,
            args.unused_weight,
            args.small_member_weight,
            args.hard_frequency_cap,
        )
        stem = (
            f"swap_m{universe_size}_n{args.target_size}"
            f"_delta{result.evaluation.delta}"
            f"_empty{int(args.include_empty)}_seed{seed}"
        )
        certificate = args.output_directory / f"{stem}.txt"
        metadata = args.output_directory / f"{stem}.json"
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
                    "source": str(args.source),
                    "seed": seed,
                    "iterations": result.iterations,
                    "attempted_swaps": result.attempted_swaps,
                    "accepted_swaps": result.accepted_swaps,
                    "elapsed_seconds": result.elapsed_seconds,
                    "family_size": result.evaluation.size,
                    "frequencies": result.evaluation.frequencies,
                    "max_frequency": result.evaluation.max_frequency,
                    "delta": result.evaluation.delta,
                    "frequency_pressure": result.evaluation.frequency_pressure,
                    "nonseparating_pairs": result.evaluation.nonseparating,
                    "unused_elements": result.evaluation.unused_elements,
                    "small_members": result.evaluation.small_members,
                    "minimum_weight": args.minimum_weight,
                    "frequency_pressure_weight": args.frequency_pressure_weight,
                    "initial_temperature": args.initial_temperature,
                    "final_temperature": args.final_temperature,
                    "allow_structural_violations": (
                        args.allow_structural_violations
                    ),
                    "separation_weight": args.separation_weight,
                    "unused_weight": args.unused_weight,
                    "small_member_weight": args.small_member_weight,
                    "hard_frequency_cap": args.hard_frequency_cap,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        print(
            f"seed={seed} delta={result.evaluation.delta} "
            f"maxfreq={result.evaluation.max_frequency} "
            f"pressure={result.evaluation.frequency_pressure} "
            f"accepted={result.accepted_swaps}/{result.attempted_swaps} "
            f"seconds={result.elapsed_seconds:.3f} "
            f"certificate={certificate}",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
