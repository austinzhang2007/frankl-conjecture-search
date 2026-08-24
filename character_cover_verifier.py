#!/usr/bin/env python3
"""Independent exhaustive verifier for bounded principal-character covers.

This module deliberately imports no project verifier, search code, MILP
solver, or third-party package.  It uses only Python integers and bitsets.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class PrincipalCoverResult:
    members: int
    eligible_characters: int
    minimum_cover_columns: int | None
    cover_witnesses: tuple[int, ...]
    cover_frequencies: tuple[int, ...]
    subsets_checked: int
    uncovered_pair: tuple[int, int] | None


def read_bitsets(path: Path) -> tuple[tuple[int, ...], int]:
    values = [
        line.split("#", 1)[0].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    rows = [value for value in values if value]
    widths = {len(value) for value in rows}
    if not rows or len(widths) != 1:
        raise ValueError("certificate must contain equal-width bitsets")
    if any(set(value) - {"0", "1"} for value in rows):
        raise ValueError("certificate must contain only 0/1 bitsets")
    return tuple(int(value, 2) for value in rows), widths.pop()


def _is_union_closed(members: tuple[int, ...]) -> bool:
    lookup = set(members)
    return all((left | right) in lookup for left in members for right in members)


def analyze_principal_cover(
    family: Iterable[int],
    frequency_cap: int,
    max_eligible: int = 20,
) -> PrincipalCoverResult:
    """Exhaust all eligible principal-character subsets in size order."""
    if frequency_cap < 0:
        raise ValueError("frequency cap must be nonnegative")
    if max_eligible < 0:
        raise ValueError("max eligible count must be nonnegative")
    raw = tuple(family)
    members = tuple(sorted(raw))
    if not members:
        raise ValueError("family must be nonempty")
    if len(set(members)) != len(members):
        raise ValueError("family members must be distinct")
    if any(member < 0 for member in members):
        raise ValueError("family members must be nonnegative integers")
    if not _is_union_closed(members):
        raise ValueError("family is not union-closed")

    principal: list[tuple[int, int, int]] = []
    signatures: set[int] = set()
    for witness in members:
        signature = 0
        for row, member in enumerate(members):
            if (member | witness) != witness:
                signature |= 1 << row
        if signature in signatures:
            raise AssertionError("distinct witnesses gave one principal character")
        signatures.add(signature)
        frequency = signature.bit_count()
        if 0 < frequency <= frequency_cap:
            principal.append((witness, signature, frequency))

    eligible_count = len(principal)
    if eligible_count > max_eligible:
        raise ValueError(
            f"{eligible_count} eligible characters exceed exhaustive limit "
            f"{max_eligible}"
        )

    pair_separator_masks: set[int] = set()
    for left in range(len(members)):
        for right in range(left + 1, len(members)):
            separators = 0
            for index, (_, signature, _) in enumerate(principal):
                if ((signature >> left) & 1) != ((signature >> right) & 1):
                    separators |= 1 << index
            if separators == 0:
                return PrincipalCoverResult(
                    len(members),
                    eligible_count,
                    None,
                    (),
                    (),
                    0,
                    (members[left], members[right]),
                )
            pair_separator_masks.add(separators)

    masks = tuple(sorted(pair_separator_masks))
    checked = 0
    for size in range(eligible_count + 1):
        for indices in combinations(range(eligible_count), size):
            checked += 1
            selection = 0
            for index in indices:
                selection |= 1 << index
            if all(selection & separators for separators in masks):
                return PrincipalCoverResult(
                    len(members),
                    eligible_count,
                    size,
                    tuple(principal[index][0] for index in indices),
                    tuple(principal[index][2] for index in indices),
                    checked,
                    None,
                )
    return PrincipalCoverResult(
        len(members), eligible_count, None, (), (), checked, None
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("certificate", type=Path)
    parser.add_argument("--frequency-cap", type=int, required=True)
    parser.add_argument("--max-eligible", type=int, default=20)
    args = parser.parse_args()
    try:
        family, width = read_bitsets(args.certificate)
        result = analyze_principal_cover(
            family, args.frequency_cap, args.max_eligible
        )
    except (OSError, ValueError, AssertionError) as error:
        print(f"INVALID: {error}")
        return 2

    if result.minimum_cover_columns is None:
        print("INFEASIBLE")
        print(f"members={result.members}")
        print(f"eligible_characters={result.eligible_characters}")
        if result.uncovered_pair is not None:
            left, right = result.uncovered_pair
            print(f"uncovered_pair={left:0{width}b},{right:0{width}b}")
        return 1

    print("VALID")
    print(f"members={result.members}")
    print(f"eligible_characters={result.eligible_characters}")
    print(f"minimum_cover_columns={result.minimum_cover_columns}")
    print(f"subsets_checked={result.subsets_checked}")
    print(
        "cover_witnesses="
        + ",".join(f"{value:0{width}b}" for value in result.cover_witnesses)
    )
    print(
        "cover_frequencies="
        + ",".join(str(value) for value in result.cover_frequencies)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
