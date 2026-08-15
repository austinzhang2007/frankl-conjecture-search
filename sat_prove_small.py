#!/usr/bin/env python3
"""Generate independently checkable SAT proofs for the m <= 6 reproduction."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


PROJECT_ROOT = Path(__file__).resolve().parent
VENDOR = PROJECT_ROOT / ".vendor"
if str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

from pysat.card import CardEnc, EncType  # noqa: E402
from pysat.formula import CNF  # noqa: E402
from pysat.solvers import Solver  # noqa: E402


def build_counterexample_cnf(
    universe_size: int, include_empty: bool
) -> CNF:
    """Encode a nontrivial union-closed family with every f_i < |F|/2."""
    subset_count = 1 << universe_size
    cnf = CNF()

    # At least one nonempty member; {empty} is excluded by the conjecture.
    cnf.append([subset + 1 for subset in range(1, subset_count)])
    cnf.append([1 if include_empty else -1])

    # x_A and x_B imply x_(A union B).
    for left in range(subset_count):
        for right in range(left + 1, subset_count):
            union = left | right
            if union == left or union == right:
                continue
            cnf.append([-(left + 1), -(right + 1), union + 1])

    # f_i < |F|-f_i.  If K=2^(m-1) masks omit i, this is equivalent to
    # sum_{i in S} x_S + sum_{i notin S} not(x_S) <= K-1.
    top_id = subset_count
    for element in range(universe_size):
        literals = [
            (subset + 1)
            if subset & (1 << element)
            else -(subset + 1)
            for subset in range(subset_count)
        ]
        encoded = CardEnc.atmost(
            lits=literals,
            bound=(subset_count // 2) - 1,
            top_id=top_id,
            encoding=EncType.seqcounter,
        )
        cnf.extend(encoded.clauses)
        top_id = encoded.nv
    return cnf


def build_fixed_counterexample_cnf(
    universe_size: int,
    family_size: int,
    frequency_cap: int,
    include_empty: bool,
) -> CNF:
    """Encode one fixed (m,n,frequency-cap,empty) target with full closure."""
    subset_count = 1 << universe_size
    cnf = CNF()
    cnf.append([1 if include_empty else -1])
    for left in range(subset_count):
        for right in range(left + 1, subset_count):
            union = left | right
            if union == left or union == right:
                continue
            cnf.append([-(left + 1), -(right + 1), union + 1])

    top_id = subset_count
    size_encoding = CardEnc.equals(
        lits=list(range(1, subset_count + 1)),
        bound=family_size,
        top_id=top_id,
        encoding=EncType.seqcounter,
    )
    cnf.extend(size_encoding.clauses)
    top_id = size_encoding.nv
    for element in range(universe_size):
        frequency_encoding = CardEnc.atmost(
            lits=[
                subset + 1
                for subset in range(subset_count)
                if subset & (1 << element)
            ],
            bound=frequency_cap,
            top_id=top_id,
            encoding=EncType.seqcounter,
        )
        cnf.extend(frequency_encoding.clauses)
        top_id = frequency_encoding.nv
    return cnf


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def prove_branch(
    universe_size: int,
    include_empty: bool,
    output_directory: Path,
    drat_trim: Path,
    lrat_check: Path,
) -> dict[str, object]:
    branch = output_directory / f"m{universe_size}" / (
        f"empty{int(include_empty)}"
    )
    branch.parent.mkdir(parents=True, exist_ok=True)
    cnf_path = branch.with_suffix(".cnf")
    drat_path = branch.with_suffix(".drat")
    lrat_path = branch.with_suffix(".lrat")

    cnf = build_counterexample_cnf(universe_size, include_empty)
    cnf.to_file(str(cnf_path))

    started = time.monotonic()
    with Solver(
        name="glucose42", bootstrap_with=cnf.clauses, with_proof=True
    ) as solver:
        satisfiable = solver.solve()
        proof = solver.get_proof() if not satisfiable else None
    solve_seconds = time.monotonic() - started
    if satisfiable or proof is None:
        raise RuntimeError(
            f"unexpected SAT result for m={universe_size}, "
            f"empty={int(include_empty)}"
        )
    drat_path.write_text("\n".join(proof) + "\n", encoding="ascii")

    drat_result = subprocess.run(
        [
            str(drat_trim),
            str(cnf_path),
            str(drat_path),
            "-L",
            str(lrat_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    drat_output = drat_result.stdout + drat_result.stderr
    if drat_result.returncode != 0 or "VERIFIED" not in drat_output:
        raise RuntimeError("DRAT verification failed:\n" + drat_output)

    lrat_result = subprocess.run(
        [str(lrat_check), str(cnf_path), str(lrat_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    lrat_output = lrat_result.stdout + lrat_result.stderr
    if lrat_result.returncode != 0 or "VERIFIED" not in lrat_output:
        raise RuntimeError("LRAT verification failed:\n" + lrat_output)

    files = {}
    for kind, path in (
        ("cnf", cnf_path),
        ("drat", drat_path),
        ("lrat", lrat_path),
    ):
        files[kind] = {
            "path": str(path),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
    return {
        "universe_size": universe_size,
        "include_empty": include_empty,
        "variables": cnf.nv,
        "clauses": len(cnf.clauses),
        "solver": "PySAT Glucose 4.2",
        "solve_seconds": solve_seconds,
        "drat_checker": drat_output.strip().splitlines()[-1],
        "lrat_checker": lrat_output.strip().splitlines()[-1],
        "files": files,
    }


def prove_fixed_branch(
    universe_size: int,
    family_size: int,
    frequency_cap: int,
    include_empty: bool,
    output_directory: Path,
    drat_trim: Path,
    lrat_check: Path,
) -> dict[str, object]:
    """Prove one fixed-size, fixed-frequency-cap branch and check DRAT/LRAT."""
    branch = output_directory / f"empty{int(include_empty)}"
    branch.parent.mkdir(parents=True, exist_ok=True)
    cnf_path = branch.with_suffix(".cnf")
    drat_path = branch.with_suffix(".drat")
    lrat_path = branch.with_suffix(".lrat")

    cnf = build_fixed_counterexample_cnf(
        universe_size,
        family_size,
        frequency_cap,
        include_empty,
    )
    cnf.to_file(str(cnf_path))

    started = time.monotonic()
    with Solver(
        name="glucose42", bootstrap_with=cnf.clauses, with_proof=True
    ) as solver:
        satisfiable = solver.solve()
        proof = solver.get_proof() if not satisfiable else None
    solve_seconds = time.monotonic() - started
    if satisfiable or proof is None:
        raise RuntimeError(
            f"unexpected SAT result for m={universe_size}, n={family_size}, "
            f"cap={frequency_cap}, empty={int(include_empty)}"
        )
    drat_path.write_text("\n".join(proof) + "\n", encoding="ascii")

    drat_result = subprocess.run(
        [
            str(drat_trim),
            str(cnf_path),
            str(drat_path),
            "-L",
            str(lrat_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    drat_output = drat_result.stdout + drat_result.stderr
    if drat_result.returncode != 0 or "VERIFIED" not in drat_output:
        raise RuntimeError("DRAT verification failed:\n" + drat_output)

    lrat_result = subprocess.run(
        [str(lrat_check), str(cnf_path), str(lrat_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    lrat_output = lrat_result.stdout + lrat_result.stderr
    if lrat_result.returncode != 0 or "VERIFIED" not in lrat_output:
        raise RuntimeError("LRAT verification failed:\n" + lrat_output)

    files = {}
    for kind, path in (
        ("cnf", cnf_path),
        ("drat", drat_path),
        ("lrat", lrat_path),
    ):
        files[kind] = {
            "path": str(path),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
    return {
        "universe_size": universe_size,
        "family_size": family_size,
        "frequency_cap": frequency_cap,
        "include_empty": include_empty,
        "variables": cnf.nv,
        "clauses": len(cnf.clauses),
        "solver": "PySAT Glucose 4.2",
        "solve_seconds": solve_seconds,
        "drat_verified": True,
        "lrat_verified": True,
        "drat_checker": drat_output.strip().splitlines()[-1],
        "lrat_checker": lrat_output.strip().splitlines()[-1],
        "files": files,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-universe-size", type=int, default=6)
    parser.add_argument(
        "--output-directory", type=Path, default=Path("proofs/small")
    )
    parser.add_argument(
        "--drat-trim", type=Path, default=Path("tools/drat-trim/drat-trim")
    )
    parser.add_argument(
        "--lrat-check", type=Path, default=Path("tools/drat-trim/lrat-check")
    )
    parser.add_argument("--fixed-universe-size", type=int)
    parser.add_argument("--fixed-family-size", type=int)
    parser.add_argument("--fixed-frequency-cap", type=int)
    args = parser.parse_args()

    fixed_values = (
        args.fixed_universe_size,
        args.fixed_family_size,
        args.fixed_frequency_cap,
    )
    if any(value is not None for value in fixed_values):
        if not all(value is not None for value in fixed_values):
            parser.error(
                "--fixed-universe-size, --fixed-family-size, and "
                "--fixed-frequency-cap must be supplied together"
            )
        manifest = []
        for include_empty in (False, True):
            result = prove_fixed_branch(
                args.fixed_universe_size,
                args.fixed_family_size,
                args.fixed_frequency_cap,
                include_empty,
                args.output_directory,
                args.drat_trim.resolve(),
                args.lrat_check.resolve(),
            )
            manifest.append(result)
            print(
                f"m={args.fixed_universe_size} n={args.fixed_family_size} "
                f"cap={args.fixed_frequency_cap} empty={int(include_empty)} "
                f"DRAT=VERIFIED LRAT=VERIFIED "
                f"seconds={result['solve_seconds']:.3f}",
                flush=True,
            )
        manifest_path = args.output_directory / "manifest.json"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return 0

    manifest = {
        "scope": "strict Frankl counterexample CNFs, all family sizes",
        "encoding": (
            "selection variables, pairwise union clauses, nontriviality, "
            "and strict f_i < |F|/2 sequential counters"
        ),
        "branches": [],
    }
    for universe_size in range(1, args.max_universe_size + 1):
        for include_empty in (False, True):
            result = prove_branch(
                universe_size,
                include_empty,
                args.output_directory,
                args.drat_trim.resolve(),
                args.lrat_check.resolve(),
            )
            manifest["branches"].append(result)
            print(
                f"m={universe_size} empty={int(include_empty)} "
                f"DRAT=VERIFIED LRAT=VERIFIED "
                f"seconds={result['solve_seconds']:.3f}",
                flush=True,
            )
    manifest_path = args.output_directory / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
