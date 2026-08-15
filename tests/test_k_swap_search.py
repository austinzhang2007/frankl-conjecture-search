import itertools
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from heuristic_search import evaluate_family
from k_swap_search import (
    _close_from_blocks,
    enumerate_closed_deletions,
    enumerate_extensions,
    iter_extensions,
    relative_extension,
    search_exact_k_swap,
)
from swap_search import is_union_closed


class RelativeExtensionTests(unittest.TestCase):
    def test_closed_deletion_enumeration_matches_brute_force(self) -> None:
        family = (0, 0b011, 0b101, 0b110, 0b111)
        protected = {0, 0b111}
        expected = tuple(
            removed
            for removed in itertools.combinations(
                (0b011, 0b101, 0b110),
                2,
            )
            if is_union_closed(
                member for member in family if member not in removed
            )
        )
        self.assertEqual(
            enumerate_closed_deletions(family, protected, changes=2),
            expected,
        )

    def test_relative_extension_adds_every_forced_union(self) -> None:
        base = (0, 0b111)
        extension = relative_extension(
            base,
            seeds=(0b001, 0b010),
            maximum_new=3,
        )
        self.assertEqual(extension, (0b001, 0b010, 0b011))
        assert extension is not None
        self.assertTrue(is_union_closed((*base, *extension)))

    def test_relative_extension_rejects_forbidden_forced_member(self) -> None:
        self.assertIsNone(
            relative_extension(
                (0, 0b111),
                seeds=(0b001, 0b010),
                maximum_new=3,
                forbidden={0b011},
            )
        )

    def test_precomputed_blocks_close_joins_between_new_sets(self) -> None:
        blocks = {
            0b001: (0b001,),
            0b010: (0b010,),
            0b011: (0b011,),
        }
        self.assertEqual(
            _close_from_blocks(
                base={0, 0b111},
                seeds={0b001, 0b010},
                blocks=blocks,
                maximum_new=3,
                forbidden=set(),
            ),
            (0b001, 0b010, 0b011),
        )

    def test_extension_enumeration_matches_brute_force(self) -> None:
        base = (0, 0b111)
        candidates = tuple(
            member
            for member in range(1 << 3)
            if member not in base and member.bit_count() >= 1
        )
        expected = tuple(
            additions
            for additions in itertools.combinations(candidates, 2)
            if is_union_closed((*base, *additions))
        )
        actual = enumerate_extensions(
            base,
            universe_size=3,
            add_count=2,
            minimum_weight=1,
        )
        self.assertEqual(actual, expected)

    def test_streaming_extension_iterator_matches_materialized_result(self) -> None:
        base = (0, 0b111)
        streamed = tuple(
            sorted(
                iter_extensions(
                    base,
                    universe_size=3,
                    add_count=2,
                    minimum_weight=1,
                )
            )
        )
        self.assertEqual(
            streamed,
            enumerate_extensions(
                base,
                universe_size=3,
                add_count=2,
                minimum_weight=1,
            ),
        )

    def test_extension_iterator_can_prune_partial_states(self) -> None:
        base = (0, 0b111)
        expected = tuple(
            extension
            for extension in enumerate_extensions(
                base,
                universe_size=3,
                add_count=2,
                minimum_weight=1,
            )
            if min(extension) == 1
        )
        actual = tuple(
            sorted(
                iter_extensions(
                    base,
                    universe_size=3,
                    add_count=2,
                    minimum_weight=1,
                    partial_state_predicate=lambda state: min(state) == 1,
                )
            )
        )
        self.assertEqual(actual, expected)

    def test_extension_iterator_can_filter_preclosed_blocks(self) -> None:
        base = (0, 0b111)
        actual = tuple(
            iter_extensions(
                base,
                universe_size=3,
                add_count=2,
                minimum_weight=1,
                block_predicate=lambda block: block != (1,),
            )
        )
        self.assertTrue(all(1 not in extension for extension in actual))

    def test_exact_swap_search_returns_only_verified_endpoint(self) -> None:
        initial = (0, 15, 23, 28, 29, 31)
        result = search_exact_k_swap(
            initial,
            universe_size=5,
            frequency_cap=5,
            include_empty=True,
            changes=2,
            minimum_weight=3,
        )
        self.assertEqual(result.status, "feasible")
        assert result.family is not None
        self.assertTrue(is_union_closed(result.family))
        self.assertEqual(len(result.family), len(initial))
        self.assertEqual(len(set(initial) - set(result.family)), 2)
        evaluation = evaluate_family(result.family, 5, len(initial))
        self.assertLessEqual(evaluation.max_frequency, 5)
        self.assertEqual(evaluation.nonseparating, 0)
        self.assertEqual(evaluation.unused_elements, 0)
        self.assertEqual(evaluation.small_members, 0)

    def test_exact_swap_search_can_bound_closed_base_segment(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        deletion_sets = enumerate_closed_deletions(
            family,
            {0, 31},
            changes=2,
        )
        result = search_exact_k_swap(
            family,
            universe_size=5,
            frequency_cap=5,
            include_empty=True,
            changes=2,
            minimum_weight=3,
            start_closed_base=0,
            max_closed_bases=1,
            closed_deletions=deletion_sets,
        )
        self.assertLessEqual(result.closed_bases, 1)
        self.assertEqual(result.next_closed_base, 1)
        self.assertGreaterEqual(result.total_closed_bases, 1)

    def test_exact_swap_cli_writes_feasible_certificate(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.txt"
            output = root / "hit.txt"
            source.write_text(
                "\n".join(f"{member:05b}" for member in family) + "\n",
                encoding="utf-8",
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    "k_swap_search.py",
                    str(source),
                    "--frequency-cap",
                    "5",
                    "--changes",
                    "2",
                    "--minimum-weight",
                    "3",
                    "--output",
                    str(output),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertTrue(output.exists())


if __name__ == "__main__":
    unittest.main()
