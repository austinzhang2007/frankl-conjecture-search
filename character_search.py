#!/usr/bin/env python3
"""Exact column search over join characters of a fixed union-closed family."""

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
class PrincipalCharacter:
    witness: int
    signature: int
    frequency: int


@dataclass(frozen=True)
class CharacterEmbeddingResult:
    status: str
    minimum_columns: int | None
    witnesses: tuple[int, ...]
    family: tuple[int, ...] | None
    eligible_characters: int
    elapsed_seconds: float
    solver_message: str


def _validated_family(family: Iterable[int]) -> tuple[int, ...]:
    supplied = tuple(family)
    members = tuple(sorted(set(supplied)))
    if len(members) != len(supplied):
        raise ValueError("source family contains duplicate members")
    present = set(members)
    for left in members:
        for right in members:
            if left | right not in present:
                raise ValueError("source family is not union-closed")
    return members


def enumerate_principal_characters(
    family: Iterable[int],
) -> tuple[PrincipalCharacter, ...]:
    """Enumerate c_t(A)=1 iff A is not below t, for every t in the family."""
    members = _validated_family(family)
    characters = []
    for witness in members:
        signature = 0
        for row, member in enumerate(members):
            if member | witness != witness:
                signature |= 1 << row
        characters.append(
            PrincipalCharacter(witness, signature, signature.bit_count())
        )
    return tuple(characters)


def apply_principal_characters(
    family: Iterable[int], witnesses: Iterable[int]
) -> tuple[int, ...]:
    """Represent each source member by the selected join-character columns."""
    members = _validated_family(family)
    selected = tuple(witnesses)
    lifted = []
    for member in members:
        image = 0
        for column, witness in enumerate(selected):
            if member | witness != witness:
                image |= 1 << column
        lifted.append(image)
    return tuple(lifted)


def minimum_character_embedding(
    family: Iterable[int],
    frequency_cap: int,
    target_columns: int | None = None,
    time_limit: float = 60.0,
    allow_repeated_characters: bool = False,
) -> CharacterEmbeddingResult:
    """Find a minimum set of low-frequency characters separating all rows."""
    started = time.monotonic()
    members = _validated_family(family)
    characters = tuple(
        character
        for character in enumerate_principal_characters(members)
        if 0 < character.frequency <= frequency_cap
    )
    pair_cover: list[list[int]] = []
    for left in range(len(members)):
        for right in range(left + 1, len(members)):
            covering = [
                index
                for index, character in enumerate(characters)
                if ((character.signature >> left) ^ (character.signature >> right))
                & 1
            ]
            if not covering:
                return CharacterEmbeddingResult(
                    "infeasible",
                    None,
                    (),
                    None,
                    len(characters),
                    time.monotonic() - started,
                    f"rows {left} and {right} have no eligible separator",
                )
            pair_cover.append(covering)

    rows = []
    columns = []
    values = []
    for row, covering in enumerate(pair_cover):
        for column in covering:
            rows.append(row)
            columns.append(column)
            values.append(1.0)
    matrix = coo_matrix(
        (values, (rows, columns)),
        shape=(len(pair_cover), len(characters)),
    ).tocsr()
    result = milp(
        c=np.ones(len(characters), dtype=float),
        integrality=np.ones(len(characters), dtype=np.uint8),
        bounds=Bounds(0.0, 1.0),
        constraints=LinearConstraint(
            matrix,
            np.ones(len(pair_cover), dtype=float),
            np.full(len(pair_cover), np.inf, dtype=float),
        ),
        options={"time_limit": time_limit, "mip_rel_gap": 0.0, "presolve": True},
    )
    if result.status == 2:
        return CharacterEmbeddingResult(
            "infeasible",
            None,
            (),
            None,
            len(characters),
            time.monotonic() - started,
            result.message,
        )
    if result.x is None:
        return CharacterEmbeddingResult(
            "solver_limit",
            None,
            (),
            None,
            len(characters),
            time.monotonic() - started,
            result.message,
        )

    selected_indices = [
        index for index, value in enumerate(result.x) if value > 0.5
    ]
    minimum = len(selected_indices)
    status = "feasible"
    if target_columns is not None:
        if minimum > target_columns:
            status = "minimum_exceeds_target"
        elif len(characters) < target_columns and not allow_repeated_characters:
            status = "insufficient_characters"
        else:
            for index in range(len(characters)):
                if len(selected_indices) == target_columns:
                    break
                if index not in selected_indices:
                    selected_indices.append(index)
            if allow_repeated_characters and selected_indices:
                while len(selected_indices) < target_columns:
                    selected_indices.append(selected_indices[0])

    witnesses = tuple(
        characters[index].witness for index in selected_indices
    )
    lifted = apply_principal_characters(members, witnesses)
    return CharacterEmbeddingResult(
        status,
        minimum,
        witnesses,
        lifted,
        len(characters),
        time.monotonic() - started,
        result.message,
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
    parser.add_argument("--time-limit", type=float, default=60.0)
    parser.add_argument("--allow-repeated-characters", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    family, _source_width = _read_bitsets(args.source)
    result = minimum_character_embedding(
        family,
        args.frequency_cap,
        args.target_columns,
        args.time_limit,
        args.allow_repeated_characters,
    )
    print(
        f"status={result.status} minimum_columns={result.minimum_columns} "
        f"eligible={result.eligible_characters} "
        f"seconds={result.elapsed_seconds:.3f}"
    )
    if (
        result.status == "feasible"
        and result.family is not None
        and args.output is not None
    ):
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            "\n".join(
                f"{member:0{args.target_columns}b}" for member in result.family
            )
            + "\n",
            encoding="utf-8",
        )
        print("witnesses=" + ",".join(map(str, result.witnesses)))
        print(f"output={args.output}")
    return 0 if result.status == "feasible" else 2


if __name__ == "__main__":
    raise SystemExit(main())
