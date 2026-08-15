import unittest
from dataclasses import replace
from pathlib import Path
import subprocess
import sys
import tempfile

from exact_search import (
    directional_separation_violations,
    find_union_violations,
    is_adjacent_lex_leader,
    is_frequency_singleton_lex_leader,
    minimal_reduction_violations,
    permute_mask,
    solve_fixed_cegar,
    solve_fixed_full,
    solve_lns_cegar,
    swap_distance,
)
from heuristic_search import (
    _exact_ranking_key,
    _mutate,
    _random_sparse_mask,
    anneal,
    clone_elements,
    close_generators,
    element_frequencies,
    evaluate_family,
    nonseparating_pairs,
)
import random


class GeneratorClosureTests(unittest.TestCase):
    def test_closes_generators_without_forcing_empty_set(self) -> None:
        family = close_generators([0b001, 0b010], include_empty=False)
        self.assertEqual(family, (0b001, 0b010, 0b011))

    def test_closes_generators_and_keeps_empty_branch(self) -> None:
        family = close_generators([0b001, 0b010], include_empty=True)
        self.assertEqual(family, (0, 0b001, 0b010, 0b011))

    def test_generated_family_is_pairwise_union_closed(self) -> None:
        family = close_generators([0b0011, 0b0101, 0b1000], include_empty=False)
        present = set(family)
        self.assertTrue(all((a | b) in present for a in family for b in family))

    def test_sparse_random_mask_respects_weight_bound(self) -> None:
        rng = random.Random(17)
        masks = [_random_sparse_mask(rng, 13, 4) for _ in range(100)]
        self.assertTrue(all(1 <= mask.bit_count() <= 4 for mask in masks))

    def test_sparse_random_mask_respects_minimum_weight(self) -> None:
        rng = random.Random(19)
        masks = [
            _random_sparse_mask(rng, 13, 5, minimum_weight=3)
            for _ in range(100)
        ]
        self.assertTrue(all(3 <= mask.bit_count() <= 5 for mask in masks))

    def test_clone_elements_preserves_joins(self) -> None:
        family = (0, 1, 2, 3)
        lifted = clone_elements(family, ((0, 2), (1, 3)))
        self.assertEqual(lifted, (0, 0b0101, 0b1010, 0b1111))

    def test_anneal_rejects_inverted_generator_range(self) -> None:
        with self.assertRaisesRegex(ValueError, "generator range"):
            anneal(
                universe_size=4,
                target_size=6,
                include_empty=True,
                seed=7,
                iterations=1,
                restarts=1,
                min_generators=5,
                max_generators=4,
            )

    def test_mutation_collision_cannot_cross_generator_floor(self) -> None:
        class CollisionRng:
            def __init__(self) -> None:
                self.randrange_values = iter((0, 1))

            def random(self) -> float:
                return 0.1

            def randrange(self, _stop: int) -> int:
                return next(self.randrange_values)

            def choice(self, items):
                return items[0]

        original = (0b001, 0b011)
        mutated = _mutate(
            original,
            CollisionRng(),
            universe_size=3,
            min_generators=2,
            max_generators=4,
            minimum_generator_weight=1,
        )
        self.assertEqual(mutated, original)


class HeuristicObjectiveTests(unittest.TestCase):
    def test_computes_frequencies_and_delta(self) -> None:
        family = (0, 1, 2, 3)
        self.assertEqual(element_frequencies(family, 2), (2, 2))
        evaluation = evaluate_family(family, universe_size=2, target_size=4)
        self.assertEqual(evaluation.delta, 0)
        self.assertEqual(evaluation.size_error, 0)

    def test_counts_identical_element_columns(self) -> None:
        family = (0, 0b011, 0b100)
        self.assertEqual(nonseparating_pairs(family, 3), 1)

    def test_counts_nonempty_members_of_size_at_most_two(self) -> None:
        evaluation = evaluate_family((0, 0b001, 0b011, 0b111), 3, 4)
        self.assertEqual(evaluation.small_members, 2)

    def test_frequency_pressure_squares_every_excess(self) -> None:
        evaluation = evaluate_family((0, 1, 2, 3), 2, 4)
        self.assertEqual(evaluation.frequency_pressure, 2)
        strengthened = evaluate_family(
            (0, 1, 2, 3),
            2,
            4,
            frequency_pressure_weight=2.0,
        )
        self.assertEqual(strengthened.score - evaluation.score, 4.0)

    def test_configurable_structure_penalties_change_score(self) -> None:
        family = (0, 0b011, 0b100)
        baseline = evaluate_family(family, universe_size=3, target_size=3)
        strengthened = evaluate_family(
            family,
            universe_size=3,
            target_size=3,
            separation_weight=100.0,
            unused_weight=200.0,
        )
        self.assertEqual(
            strengthened.score - baseline.score,
            96.0 * baseline.nonseparating
            + 192.0 * baseline.unused_elements,
        )

    def test_structure_first_ranking_prefers_separating_family(self) -> None:
        separating = replace(
            evaluate_family((0, 1, 2, 3), 2, 4),
            delta=9,
            nonseparating=0,
            unused_elements=0,
            small_members=0,
        )
        lower_delta_but_repeated = replace(
            separating,
            delta=1,
            nonseparating=1,
        )
        self.assertLess(
            _exact_ranking_key(lower_delta_but_repeated, False),
            _exact_ranking_key(separating, False),
        )
        self.assertLess(
            _exact_ranking_key(separating, True),
            _exact_ranking_key(lower_delta_but_repeated, True),
        )


class CegarTests(unittest.TestCase):
    def test_swap_distance_counts_removed_members(self) -> None:
        self.assertEqual(swap_distance((0, 1, 3), (0, 2, 3)), 1)

    def test_fixed_cegar_reuses_global_cut_cache(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "cuts.txt"
            cache.write_text("1 2 3\n", encoding="utf-8")
            result = solve_fixed_cegar(
                universe_size=2,
                family_size=4,
                frequency_cap=2,
                include_empty=True,
                max_rounds=2,
                time_limit_per_round=5,
                frequency_order=False,
                cut_cache=cache,
            )
            self.assertEqual(result.status, "feasible")
            self.assertEqual(result.cuts, 1)

    def test_fixed_cegar_can_fix_leading_frequencies_at_cap(self) -> None:
        result = solve_fixed_cegar(
            universe_size=2,
            family_size=4,
            frequency_cap=2,
            include_empty=True,
            max_rounds=2,
            time_limit_per_round=5,
            frequency_order=True,
            minimum_cap_frequency_elements=2,
        )
        self.assertEqual(result.status, "feasible")
        assert result.family is not None
        frequencies = tuple(
            sum(bool(member & (1 << element)) for member in result.family)
            for element in range(2)
        )
        self.assertEqual(frequencies, (2, 2))

    def test_fixed_cegar_requires_frequency_order_for_leading_cap(self) -> None:
        with self.assertRaisesRegex(ValueError, "frequency order"):
            solve_fixed_cegar(
                universe_size=2,
                family_size=4,
                frequency_cap=2,
                include_empty=True,
                frequency_order=False,
                minimum_cap_frequency_elements=1,
            )

    def test_fixed_cegar_can_split_exact_cap_frequency_count(self) -> None:
        infeasible = solve_fixed_cegar(
            universe_size=2,
            family_size=4,
            frequency_cap=2,
            include_empty=True,
            max_rounds=2,
            time_limit_per_round=5,
            frequency_order=True,
            exact_cap_frequency_elements=1,
        )
        feasible = solve_fixed_cegar(
            universe_size=2,
            family_size=4,
            frequency_cap=2,
            include_empty=True,
            max_rounds=2,
            time_limit_per_round=5,
            frequency_order=True,
            exact_cap_frequency_elements=2,
        )
        self.assertEqual(infeasible.status, "infeasible")
        self.assertEqual(feasible.status, "feasible")

    def test_lns_radius_zero_returns_source_family(self) -> None:
        source = (0, 1, 2, 3)
        result = solve_lns_cegar(
            source,
            universe_size=2,
            frequency_cap=2,
            include_empty=True,
            max_changes=0,
            max_rounds=5,
            time_limit_per_round=5,
            minimal_universe_reductions=False,
        )
        self.assertEqual(result.status, "feasible")
        self.assertEqual(result.family, source)
        assert result.family is not None
        self.assertLessEqual(swap_distance(source, result.family), 0)

    def test_lns_rejects_invalid_source_or_radius(self) -> None:
        with self.assertRaisesRegex(ValueError, "max_changes"):
            solve_lns_cegar(
                (0, 1, 2, 3),
                universe_size=2,
                frequency_cap=2,
                include_empty=True,
                max_changes=-1,
            )
        with self.assertRaisesRegex(ValueError, "empty-set branch"):
            solve_lns_cegar(
                (0, 1, 2, 3),
                universe_size=2,
                frequency_cap=2,
                include_empty=False,
                max_changes=0,
            )
        with self.assertRaisesRegex(ValueError, "distinct"):
            solve_lns_cegar(
                (0, 1, 1, 3),
                universe_size=2,
                frequency_cap=2,
                include_empty=True,
                max_changes=0,
            )

    def test_lns_cli_writes_radius_zero_certificate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.txt"
            output = root / "result.txt"
            source.write_text("00\n01\n10\n11\n", encoding="utf-8")
            completed = subprocess.run(
                [
                    sys.executable,
                    "exact_search.py",
                    "lns",
                    str(source),
                    "--frequency-cap",
                    "2",
                    "--max-changes",
                    "0",
                    "--max-rounds",
                    "5",
                    "--time-limit-per-round",
                    "5",
                    "--output",
                    str(output),
                ],
                check=False,
                capture_output=True,
                text=True,
                env={"PYTHONPATH": ".vendor"},
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(
                output.read_text(encoding="utf-8"),
                source.read_text(encoding="utf-8"),
            )

    def test_lns_cut_cache_is_written_and_reused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "cuts.txt"
            source = (0, 1, 2, 3)
            first = solve_lns_cegar(
                source,
                universe_size=2,
                frequency_cap=2,
                include_empty=True,
                max_changes=0,
                max_rounds=5,
                time_limit_per_round=5,
                minimal_universe_reductions=False,
                cut_cache=cache,
            )
            self.assertEqual(first.status, "feasible")
            cache.write_text("1 2 3\n", encoding="utf-8")
            second = solve_lns_cegar(
                source,
                universe_size=2,
                frequency_cap=2,
                include_empty=True,
                max_changes=0,
                max_rounds=5,
                time_limit_per_round=5,
                minimal_universe_reductions=False,
                cut_cache=cache,
            )
            self.assertEqual(second.status, "feasible")
            self.assertEqual(second.cuts, 1)
            self.assertEqual(cache.read_text(encoding="utf-8"), "1 2 3\n")

    def test_lns_cut_cache_rejects_non_union_clause(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "cuts.txt"
            cache.write_text("1 2 2\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "cut cache"):
                solve_lns_cegar(
                    (0, 1, 2, 3),
                    universe_size=2,
                    frequency_cap=2,
                    include_empty=True,
                    max_changes=0,
                    minimal_universe_reductions=False,
                    cut_cache=cache,
                )

    def test_finds_only_missing_nontrivial_union_constraints(self) -> None:
        violations = find_union_violations([0, 1, 2])
        self.assertEqual(violations, [(1, 2, 3)])

    def test_reports_no_violations_for_closed_family(self) -> None:
        self.assertEqual(find_union_violations([0, 1, 2, 3]), [])

    def test_directional_separation_respects_frequency_order(self) -> None:
        self.assertEqual(
            directional_separation_violations((0, 1, 2, 3), 2),
            (),
        )

    def test_directional_separation_flags_reversed_nested_columns(self) -> None:
        self.assertEqual(
            directional_separation_violations((0, 0b10, 0b11), 2),
            ((0, 1),),
        )

    def test_permute_mask_swaps_element_labels(self) -> None:
        self.assertEqual(permute_mask(0b101, 0, 1), 0b110)

    def test_adjacent_lex_leader_uses_maximal_incidence_vector(self) -> None:
        self.assertTrue(is_adjacent_lex_leader([0, 1], 2))
        self.assertFalse(is_adjacent_lex_leader([0, 2], 2))

    def test_frequency_singleton_lex_leader_breaks_frequency_ties(self) -> None:
        self.assertFalse(
            is_frequency_singleton_lex_leader([0, 0b010, 0b101, 0b111], 3)
        )
        self.assertTrue(
            is_frequency_singleton_lex_leader([0, 0b001, 0b110, 0b111], 3)
        )

    def test_full_fixed_model_finds_tight_power_set(self) -> None:
        result = solve_fixed_full(2, 4, 2, include_empty=True, time_limit=5)
        self.assertEqual(result.status, "feasible")
        self.assertEqual(result.family, (0, 1, 2, 3))


class MinimalReductionTests(unittest.TestCase):
    def test_flags_unused_element(self) -> None:
        violations = minimal_reduction_violations((0, 0b001), 2)
        self.assertIn("unused_element", violations)

    def test_flags_identical_incidence_columns(self) -> None:
        violations = minimal_reduction_violations((0, 0b011), 2)
        self.assertIn("nonseparating_pair", violations)

    def test_flags_nonempty_members_of_size_at_most_two(self) -> None:
        violations = minimal_reduction_violations((0, 0b001, 0b111), 3)
        self.assertIn("small_nonempty_member", violations)

    def test_flags_missing_full_universe(self) -> None:
        violations = minimal_reduction_violations((0b001, 0b010), 3)
        self.assertIn("full_universe_absent", violations)

    def test_accepts_union_closed_structural_example(self) -> None:
        family = (0, 0b0111, 0b1011, 0b1101, 0b1110, 0b1111)
        self.assertEqual(minimal_reduction_violations(family, 4), ())

    def test_full_model_can_apply_minimal_reductions(self) -> None:
        result = solve_fixed_full(
            2,
            4,
            2,
            include_empty=True,
            time_limit=5,
            minimal_universe_reductions=True,
        )
        self.assertEqual(result.status, "infeasible")


if __name__ == "__main__":
    unittest.main()
