#!/usr/bin/env python3
"""Complete small-radius swaps via relative closures of a fixed base."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import time
from typing import Callable, Iterable

from heuristic_search import element_frequencies, evaluate_family
from swap_search import is_union_closed, removable_members


@dataclass(frozen=True)
class KSwapResult:
    status: str
    family: tuple[int, ...] | None
    deletion_combinations: int
    closed_bases: int
    extension_families: int
    elapsed_seconds: float
    total_closed_bases: int = 0
    next_closed_base: int = 0


def enumerate_closed_deletions(
    family: Iterable[int],
    protected: set[int],
    changes: int,
) -> tuple[tuple[int, ...], ...]:
    """Enumerate every size-``changes`` deletion leaving a closed residual."""
    members = tuple(sorted(set(family)))
    if not is_union_closed(members):
        raise ValueError("family is not union-closed")
    if changes < 0:
        raise ValueError("changes must be nonnegative")
    states = {frozenset()}
    for _depth in range(changes):
        next_states: set[frozenset[int]] = set()
        for removed in states:
            current = tuple(
                member for member in members if member not in removed
            )
            for candidate in removable_members(current, protected):
                next_states.add(removed | {candidate})
        states = next_states
        if not states:
            break
    return tuple(sorted(tuple(sorted(state)) for state in states))


def relative_extension(
    union_closed_base: Iterable[int],
    seeds: Iterable[int],
    maximum_new: int,
    forbidden: Iterable[int] = (),
) -> tuple[int, ...] | None:
    """Close a few seeds relative to a base, aborting beyond the size bound."""
    base = set(union_closed_base)
    blocked = set(forbidden)
    additions = set(seeds)
    if additions & base or additions & blocked or len(additions) > maximum_new:
        return None
    queue = list(additions)
    queue_index = 0
    while queue_index < len(queue):
        current = queue[queue_index]
        queue_index += 1
        for partner in tuple(base | additions):
            joined = current | partner
            if joined in base or joined in additions:
                continue
            if joined in blocked:
                return None
            additions.add(joined)
            queue.append(joined)
            if len(additions) > maximum_new:
                return None
    return tuple(sorted(additions))


def _fits_capacities(
    additions: Iterable[int],
    capacities: tuple[int, ...] | None,
) -> bool:
    if capacities is None:
        return True
    return all(
        sum(bool(member & (1 << element)) for member in additions)
        <= capacity
        for element, capacity in enumerate(capacities)
    )


def _close_from_blocks(
    base: set[int],
    seeds: set[int],
    blocks: dict[int, tuple[int, ...]],
    maximum_new: int,
    forbidden: set[int],
) -> tuple[int, ...] | None:
    """Close seeds using cached single-seed relative closures."""
    state = set(seeds)
    if state & base or state & forbidden or len(state) > maximum_new:
        return None
    for seed in tuple(state):
        block = blocks.get(seed)
        if block is None:
            return None
        state.update(block)
        if len(state) > maximum_new:
            return None
    changed = True
    while changed:
        changed = False
        snapshot = tuple(state)
        for left_index, left in enumerate(snapshot):
            for right in snapshot[left_index + 1 :]:
                joined = left | right
                if joined in base or joined in state:
                    continue
                if joined in forbidden:
                    return None
                block = blocks.get(joined)
                if block is None:
                    return None
                before = len(state)
                state.update(block)
                if len(state) > maximum_new:
                    return None
                changed = changed or len(state) != before
    return tuple(sorted(state))


def iter_extensions(
    union_closed_base: Iterable[int],
    universe_size: int,
    add_count: int,
    forbidden: Iterable[int] = (),
    minimum_weight: int = 3,
    capacities: tuple[int, ...] | None = None,
    partial_state_predicate: Callable[[tuple[int, ...]], bool] | None = None,
    candidate_predicate: Callable[[int], bool] | None = None,
    block_predicate: Callable[[tuple[int, ...]], bool] | None = None,
) -> Iterable[tuple[int, ...]]:
    """Yield every relative-closed extension of exactly ``add_count`` sets."""
    base = tuple(sorted(set(union_closed_base)))
    if not is_union_closed(base):
        raise ValueError("base is not union-closed")
    if add_count <= 0:
        raise ValueError("add_count must be positive")
    if capacities is not None and len(capacities) != universe_size:
        raise ValueError("capacities have the wrong length")
    blocked = set(forbidden)
    allowed_mask = (1 << universe_size) - 1
    if capacities is not None:
        allowed_mask = sum(
            1 << element
            for element, capacity in enumerate(capacities)
            if capacity > 0
        )
    base_set = set(base)
    candidates = tuple(
        member
        for member in range(1 << universe_size)
        if member not in base_set
        and member not in blocked
        and member.bit_count() >= minimum_weight
        and not member & ~allowed_mask
    )
    blocks = {}
    for candidate in candidates:
        if candidate_predicate is not None and not candidate_predicate(candidate):
            continue
        block = relative_extension(
            base,
            (candidate,),
            add_count,
            blocked,
        )
        if (
            block is not None
            and _fits_capacities(block, capacities)
            and (block_predicate is None or block_predicate(block))
        ):
            blocks[candidate] = block
    seen_states: set[tuple[int, ...]] = set()

    def visit(
        state: tuple[int, ...], root: int
    ) -> Iterable[tuple[int, ...]]:
        if state in seen_states:
            return
        seen_states.add(state)
        if not _fits_capacities(state, capacities):
            return
        if (
            partial_state_predicate is not None
            and not partial_state_predicate(state)
        ):
            return
        if len(state) == add_count:
            yield state
            return
        for seed in blocks:
            if seed <= root or seed in state:
                continue
            extension = _close_from_blocks(
                base_set,
                set(state) | {seed},
                blocks,
                add_count,
                blocked,
            )
            if extension is None or min(extension) != root:
                continue
            yield from visit(extension, root)

    for root in blocks:
        extension = _close_from_blocks(
            base_set,
            {root},
            blocks,
            add_count,
            blocked,
        )
        if extension is None or min(extension) != root:
            continue
        yield from visit(extension, root)


def enumerate_extensions(
    union_closed_base: Iterable[int],
    universe_size: int,
    add_count: int,
    forbidden: Iterable[int] = (),
    minimum_weight: int = 3,
    capacities: tuple[int, ...] | None = None,
) -> tuple[tuple[int, ...], ...]:
    """Materialize every relative-closed fixed-size extension in sorted order."""
    return tuple(
        sorted(
            iter_extensions(
                union_closed_base,
                universe_size,
                add_count,
                forbidden,
                minimum_weight,
                capacities,
            )
        )
    )


def search_exact_k_swap(
    initial_family: Iterable[int],
    universe_size: int,
    frequency_cap: int,
    include_empty: bool,
    changes: int = 3,
    minimum_weight: int = 3,
    start_closed_base: int = 0,
    max_closed_bases: int | None = None,
    closed_deletions: tuple[tuple[int, ...], ...] | None = None,
) -> KSwapResult:
    """Exhaust genuine ``changes``-for-``changes`` swaps, returning the first hit."""
    started = time.monotonic()
    source = tuple(initial_family)
    members = tuple(sorted(set(source)))
    if len(members) != len(source):
        raise ValueError("initial family members must be distinct")
    if not is_union_closed(members):
        raise ValueError("initial family is not union-closed")
    if (0 in members) != include_empty:
        raise ValueError("initial family is in the wrong empty-set branch")
    if changes <= 0:
        raise ValueError("changes must be positive")
    if start_closed_base < 0:
        raise ValueError("start_closed_base must be nonnegative")
    if max_closed_bases is not None and max_closed_bases <= 0:
        raise ValueError("max_closed_bases must be positive")
    full_universe = (1 << universe_size) - 1
    protected = {full_universe}
    if include_empty:
        protected.add(0)
    removable_pool = tuple(
        member for member in members if member not in protected
    )
    if changes > len(removable_pool):
        raise ValueError("changes exceeds the unprotected family size")

    deletion_combinations = math.comb(len(removable_pool), changes)
    closed_bases = 0
    extension_families = 0
    original = set(members)
    deletion_sets = (
        enumerate_closed_deletions(
            members,
            protected,
            changes,
        )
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
    selected_deletions = deletion_sets[start_closed_base:stop_closed_base]
    for segment_offset, removed in enumerate(selected_deletions):
        removed_set = set(removed)
        base = tuple(member for member in members if member not in removed_set)
        closed_bases += 1
        base_frequencies = element_frequencies(base, universe_size)
        capacities = tuple(
            frequency_cap - frequency for frequency in base_frequencies
        )
        if any(capacity < 0 for capacity in capacities):
            continue
        if sum(capacities) < changes * minimum_weight:
            continue
        for additions in iter_extensions(
            base,
            universe_size,
            changes,
            forbidden=original,
            minimum_weight=minimum_weight,
            capacities=capacities,
        ):
            extension_families += 1
            family = tuple(sorted((*base, *additions)))
            evaluation = evaluate_family(
                family,
                universe_size,
                len(members),
            )
            if (
                evaluation.max_frequency <= frequency_cap
                and not evaluation.nonseparating
                and not evaluation.unused_elements
                and not evaluation.small_members
                and is_union_closed(family)
            ):
                return KSwapResult(
                    "feasible",
                    family,
                    deletion_combinations,
                    closed_bases,
                    extension_families,
                    time.monotonic() - started,
                    total_closed_bases,
                    start_closed_base + segment_offset + 1,
                )
    return KSwapResult(
        (
            "exhausted"
            if stop_closed_base >= total_closed_bases
            else "segment_exhausted"
        ),
        None,
        deletion_combinations,
        closed_bases,
        extension_families,
        time.monotonic() - started,
        total_closed_bases,
        stop_closed_base,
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
    parser.add_argument("--changes", type=int, default=3)
    parser.add_argument("--minimum-weight", type=int, default=3)
    parser.add_argument("--include-empty", action=argparse.BooleanOptionalAction)
    parser.add_argument("--start-closed-base", type=int, default=0)
    parser.add_argument("--max-closed-bases", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    family, universe_size = _read_bitsets(args.source)
    include_empty = (0 in family) if args.include_empty is None else args.include_empty
    result = search_exact_k_swap(
        family,
        universe_size,
        args.frequency_cap,
        include_empty,
        args.changes,
        args.minimum_weight,
        args.start_closed_base,
        args.max_closed_bases,
    )
    print(
        f"status={result.status} bases={result.closed_bases}/"
        f"{result.total_closed_bases} next={result.next_closed_base} "
        f"extensions={result.extension_families} "
        f"seconds={result.elapsed_seconds:.3f}"
    )
    if result.family is not None and args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            "\n".join(
                f"{member:0{universe_size}b}" for member in result.family
            )
            + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
