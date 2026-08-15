#!/usr/bin/env python3
"""Independent checker for Frankl counterexample certificates.

The certificate format is deliberately small: comments start with ``#`` and
every other nonblank line is a fixed-width binary bitset.  The rightmost bit
represents element 1.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class VerificationResult:
    valid: bool
    errors: tuple[str, ...]
    sets: tuple[int, ...]
    frequencies: tuple[int, ...]
    max_frequency: int
    delta: int
    family_union: int
    missing_union: tuple[int, int, int] | None


def parse_bitsets(
    source: str | Path | Iterable[str], universe_size: int = 13
) -> list[int]:
    """Parse fixed-width binary bitsets from a path or an iterable of lines."""
    if universe_size <= 0:
        raise ValueError("universe_size must be positive")
    if isinstance(source, (str, Path)):
        lines = Path(source).read_text(encoding="utf-8").splitlines()
    else:
        lines = list(source)

    parsed: list[int] = []
    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if len(line) != universe_size:
            raise ValueError(
                f"line {line_number}: bitset must contain exactly "
                f"{universe_size} bits"
            )
        if any(bit not in "01" for bit in line):
            raise ValueError(f"line {line_number}: bitset is not binary")
        parsed.append(int(line, 2))
    return parsed


def verify_family(
    bitsets: Iterable[int],
    universe_size: int = 13,
    expected_size: int = 51,
    max_frequency: int = 25,
) -> VerificationResult:
    """Check range, distinctness, size, frequencies, and pairwise union closure."""
    raw_sets = list(bitsets)
    errors: list[str] = []
    limit = 1 << universe_size

    out_of_range = [value for value in raw_sets if value < 0 or value >= limit]
    if out_of_range:
        errors.append(
            f"{len(out_of_range)} set(s) are outside the {universe_size}-bit universe"
        )

    unique_sets = set(raw_sets)
    if len(unique_sets) != len(raw_sets):
        errors.append("family members must be distinct")
    if len(raw_sets) != expected_size:
        errors.append(
            f"family has {len(raw_sets)} listed members; expected {expected_size}"
        )

    ordered_sets = tuple(sorted(unique_sets))
    frequencies = tuple(
        sum((member >> element) & 1 for member in ordered_sets)
        for element in range(universe_size)
    )
    actual_max = max(frequencies, default=0)
    if actual_max > max_frequency:
        errors.append(
            f"maximum element frequency is {actual_max}; limit is {max_frequency}"
        )

    missing_union: tuple[int, int, int] | None = None
    for index, left in enumerate(ordered_sets):
        for right in ordered_sets[index:]:
            union = left | right
            if union not in unique_sets:
                missing_union = (left, right, union)
                errors.append(
                    "family is not union-closed: "
                    f"{left:0{universe_size}b} OR "
                    f"{right:0{universe_size}b} = "
                    f"{union:0{universe_size}b} is absent"
                )
                break
        if missing_union is not None:
            break

    family_union = 0
    for member in ordered_sets:
        family_union |= member
    delta = 2 * actual_max - len(ordered_sets)

    return VerificationResult(
        valid=not errors,
        errors=tuple(errors),
        sets=ordered_sets,
        frequencies=frequencies,
        max_frequency=actual_max,
        delta=delta,
        family_union=family_union,
        missing_union=missing_union,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify a fixed-width bitset certificate for a union-closed family."
    )
    parser.add_argument("certificate", type=Path)
    parser.add_argument("--universe-size", type=int, default=13)
    parser.add_argument("--expected-size", type=int, default=51)
    parser.add_argument("--max-frequency", type=int, default=25)
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    try:
        family = parse_bitsets(args.certificate, args.universe_size)
        result = verify_family(
            family,
            universe_size=args.universe_size,
            expected_size=args.expected_size,
            max_frequency=args.max_frequency,
        )
    except (OSError, ValueError) as error:
        print(f"INVALID: {error}")
        return 1

    print("VALID" if result.valid else "INVALID")
    print(f"members={len(result.sets)}")
    print("frequencies=" + ",".join(map(str, result.frequencies)))
    print(f"max_frequency={result.max_frequency}")
    print(f"delta={result.delta}")
    print(f"family_union={result.family_union:0{args.universe_size}b}")
    for error in result.errors:
        print(f"error={error}")
    return 0 if result.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
