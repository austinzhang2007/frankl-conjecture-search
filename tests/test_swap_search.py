from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from heuristic_search import evaluate_family
import swap_search
from swap_search import (
    _embedding_objective_energy,
    _embedding_objective_key,
    _pair_completion_is_closed,
    _element_pair_distinction_counts,
    _principal_character_conflict_metrics,
    _principal_embedding_lower_bound,
    _greedy_principal_cover_indices,
    _principal_ideal_sizes,
    _two_swap_character_frequencies,
    _two_swap_evaluation_summary,
    _two_swap_frequency_summary,
    admissible_replacements,
    admissible_pair_replacements,
    best_swap_neighbor,
    best_two_swap_neighbors,
    character_two_swap_anneal,
    character_two_swap_beam_search,
    character_two_swap_descent,
    is_union_closed,
    pair_removable_members,
    sampled_character_two_swap_anneal,
    removable_members,
    steepest_descent,
    swap_anneal,
    swap_member,
    two_swap_beam_search,
    two_swap_family,
)


class ClosurePreservingSwapTests(unittest.TestCase):
    def setUp(self) -> None:
        self.family = (0, 0b011, 0b101, 0b110, 0b111)

    def test_identifies_exactly_the_removable_nonprotected_members(self) -> None:
        removable = removable_members(
            self.family,
            protected={0, 0b111},
        )
        self.assertEqual(removable, (0b011, 0b101, 0b110))

    def test_enumerated_replacements_preserve_union_closure(self) -> None:
        replacements = admissible_replacements(
            self.family,
            removed=0b011,
            universe_size=3,
            minimum_weight=1,
        )
        self.assertIn(0b001, replacements)
        self.assertIn(0b010, replacements)
        self.assertNotIn(0b011, replacements)
        self.assertTrue(
            all(
                is_union_closed(
                    swap_member(self.family, 0b011, replacement)
                )
                for replacement in replacements
            )
        )

    def test_nonremovable_member_has_no_valid_swap(self) -> None:
        with self.assertRaisesRegex(ValueError, "not removable"):
            admissible_replacements(
                self.family,
                removed=0b111,
                universe_size=3,
                minimum_weight=1,
            )

    def test_swap_preserves_size_and_distinctness(self) -> None:
        swapped = swap_member(self.family, 0b011, 0b001)
        self.assertEqual(len(swapped), len(self.family))
        self.assertEqual(len(set(swapped)), len(swapped))

    def test_pair_removability_matches_direct_closure_check(self) -> None:
        protected = {0, 0b111}
        expected = tuple(
            (left, right)
            for left_index, left in enumerate(self.family)
            for right in self.family[left_index + 1 :]
            if left not in protected
            and right not in protected
            and is_union_closed(
                member
                for member in self.family
                if member not in {left, right}
            )
        )
        self.assertEqual(
            pair_removable_members(self.family, protected),
            expected,
        )

    def test_pair_replacements_are_complete_against_brute_force(self) -> None:
        removed_pair = (0b011, 0b101)
        remaining = tuple(
            member for member in self.family if member not in removed_pair
        )
        absent = tuple(
            candidate
            for candidate in range(1 << 3)
            if candidate not in self.family and candidate.bit_count() >= 1
        )
        expected = tuple(
            (left, right)
            for left_index, left in enumerate(absent)
            for right in absent[left_index + 1 :]
            if is_union_closed((*remaining, left, right))
        )
        actual = admissible_pair_replacements(
            self.family,
            removed_pair,
            universe_size=3,
            minimum_weight=1,
        )
        self.assertEqual(actual, expected)
        self.assertTrue(
            all(
                is_union_closed(
                    two_swap_family(self.family, removed_pair, replacements)
                )
                for replacements in actual
            )
        )

    def test_pair_completion_check_matches_full_closure_check(self) -> None:
        remaining = (0, 0b110, 0b111)
        absent = tuple(
            candidate for candidate in range(1 << 3) if candidate not in remaining
        )
        for left_index, left in enumerate(absent):
            for right in absent[left_index + 1 :]:
                self.assertEqual(
                    _pair_completion_is_closed(remaining, left, right),
                    is_union_closed((*remaining, left, right)),
                    (left, right),
                )

    def test_incremental_two_swap_frequency_summary_matches_evaluation(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        original = evaluate_family(family, 5, 6)
        removed_pair = (15, 23)
        replacements = (7, 27)
        proposal = two_swap_family(family, removed_pair, replacements)
        proposed = evaluate_family(proposal, 5, 6)
        self.assertEqual(
            _two_swap_frequency_summary(
                original.frequencies,
                removed_pair,
                replacements,
                target_size=6,
            ),
            (
                proposed.delta,
                proposed.frequency_pressure,
                proposed.frequencies,
            ),
        )

    def test_incremental_two_swap_evaluation_matches_full_evaluation(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        original = evaluate_family(family, 5, 6)
        removed_pair = (15, 23)
        replacements = (7, 27)
        proposal = two_swap_family(family, removed_pair, replacements)
        expected = evaluate_family(
            proposal,
            5,
            6,
            separation_weight=3.0,
            unused_weight=5.0,
            small_member_weight=7.0,
            frequency_pressure_weight=0.1,
        )
        actual = _two_swap_evaluation_summary(
            original,
            _element_pair_distinction_counts(family, 5),
            removed_pair,
            replacements,
            universe_size=5,
            target_size=6,
            separation_weight=3.0,
            unused_weight=5.0,
            small_member_weight=7.0,
            frequency_pressure_weight=0.1,
        )
        self.assertEqual(actual, expected)

    def test_incremental_two_swap_character_frequencies_match_full_scan(self) -> None:
        from character_search import enumerate_principal_characters

        family = (0, 15, 23, 28, 29, 31)
        removed_pair = (15, 23)
        replacements = (7, 27)
        proposal = two_swap_family(family, removed_pair, replacements)
        expected = tuple(
            character.frequency
            for character in enumerate_principal_characters(proposal)
        )
        actual = _two_swap_character_frequencies(
            family,
            _principal_ideal_sizes(family),
            removed_pair,
            replacements,
        )
        self.assertEqual(actual, expected)

    def test_principal_character_conflict_metrics_match_brute_force(
        self,
    ) -> None:
        family = (0, 15, 23, 28, 29, 31)
        frequencies = tuple(
            len(family)
            - sum((member | witness) == witness for member in family)
            for witness in family
        )
        for cap in range(7):
            minimum_separators = tuple(
                min(
                    frequency
                    for witness, frequency in zip(family, frequencies)
                    if (
                        (family[left] | witness != witness)
                        != (family[right] | witness != witness)
                    )
                )
                for left in range(len(family))
                for right in range(left + 1, len(family))
            )
            excesses = tuple(
                minimum - cap
                for minimum in minimum_separators
                if minimum > cap
            )
            self.assertEqual(
                _principal_character_conflict_metrics(
                    family,
                    frequencies,
                    cap,
                ),
                (
                    len(excesses),
                    max(excesses, default=0),
                    sum(excess * excess for excess in excesses),
                ),
            )

    def test_principal_embedding_lower_bound_matches_brute_force(
        self,
    ) -> None:
        family = (0, 15, 23, 28, 29, 31)
        frequencies = tuple(
            len(family)
            - sum((member | witness) == witness for member in family)
            for witness in family
        )
        target = 5
        positive = sorted(value for value in frequencies if value > 0)
        count_threshold = positive[target - 1]
        separator_threshold = max(
            min(
                frequency
                for witness, frequency in zip(family, frequencies)
                if (
                    (family[left] | witness != witness)
                    != (family[right] | witness != witness)
                )
            )
            for left in range(len(family))
            for right in range(left + 1, len(family))
        )
        self.assertEqual(
            _principal_embedding_lower_bound(
                family,
                frequencies,
                target,
            ),
            max(count_threshold, separator_threshold),
        )

    def test_embedding_key_prioritizes_threshold_crossing_after_cover_fits(
        self,
    ) -> None:
        compressed_cover = _embedding_objective_key(
            lower_bound=33,
            greedy_columns=10,
            eligible=10,
            uncovered=16,
            barrier_excess=1,
            separator_pressure=16,
            character_pressure=3,
            frequency_cap=32,
            target_characters=13,
        )
        closer_to_cap32 = _embedding_objective_key(
            lower_bound=33,
            greedy_columns=12,
            eligible=11,
            uncovered=16,
            barrier_excess=1,
            separator_pressure=16,
            character_pressure=2,
            frequency_cap=32,
            target_characters=13,
        )
        self.assertLess(closer_to_cap32, compressed_cover)

        cover_does_not_fit = _embedding_objective_key(
            lower_bound=33,
            greedy_columns=14,
            eligible=13,
            uncovered=0,
            barrier_excess=0,
            separator_pressure=0,
            character_pressure=0,
            frequency_cap=32,
            target_characters=13,
        )
        cover_fits = _embedding_objective_key(
            lower_bound=33,
            greedy_columns=13,
            eligible=10,
            uncovered=16,
            barrier_excess=1,
            separator_pressure=16,
            character_pressure=3,
            frequency_cap=32,
            target_characters=13,
        )
        self.assertLess(cover_fits, cover_does_not_fit)

    def test_embedding_energy_follows_threshold_crossing_directions(
        self,
    ) -> None:
        common = {
            "lower_bound": 33,
            "uncovered": 16,
            "barrier_excess": 1,
            "separator_pressure": 16,
            "frequency_cap": 32,
            "target_characters": 13,
            "target_size": 53,
        }
        compressed_cover = _embedding_objective_energy(
            greedy_columns=10,
            eligible=10,
            character_pressure=3,
            **common,
        )
        closer_to_cap32 = _embedding_objective_energy(
            greedy_columns=12,
            eligible=11,
            character_pressure=2,
            **common,
        )
        self.assertLess(closer_to_cap32, compressed_cover)

        cover_does_not_fit = _embedding_objective_energy(
            greedy_columns=14,
            eligible=13,
            character_pressure=0,
            **common,
        )
        cover_fits = _embedding_objective_energy(
            greedy_columns=13,
            eligible=10,
            character_pressure=3,
            **common,
        )
        self.assertLess(cover_fits, cover_does_not_fit)

    def test_greedy_principal_cover_is_deterministic_and_separating(
        self,
    ) -> None:
        family = (0, 15, 23, 28, 29, 31)
        frequencies = tuple(
            len(family)
            - sum((member | witness) == witness for member in family)
            for witness in family
        )
        lower_bound = _principal_embedding_lower_bound(
            family,
            frequencies,
            target_characters=5,
        )
        first = _greedy_principal_cover_indices(
            family,
            frequencies,
            lower_bound,
        )
        second = _greedy_principal_cover_indices(
            family,
            frequencies,
            lower_bound,
        )
        self.assertEqual(first, second)
        self.assertEqual(len(first), len(set(first)))
        self.assertTrue(
            all(
                0 < frequencies[index] <= lower_bound
                for index in first
            )
        )
        self.assertEqual(
            len(
                {
                    tuple(
                        (member | family[index]) != family[index]
                        for index in first
                    )
                    for member in family
                }
            ),
            len(family),
        )

    def test_best_two_swap_neighbors_matches_brute_force(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        protected = {0, 31}
        absent = tuple(
            candidate
            for candidate in range(1 << 5)
            if candidate not in family and candidate.bit_count() >= 3
        )
        brute = {}
        for left_index, left in enumerate(family):
            for right in family[left_index + 1 :]:
                if left in protected or right in protected:
                    continue
                remaining = tuple(
                    member for member in family if member not in {left, right}
                )
                if not is_union_closed(remaining):
                    continue
                for add_index, first in enumerate(absent):
                    for second in absent[add_index + 1 :]:
                        proposal = tuple(sorted((*remaining, first, second)))
                        if not is_union_closed(proposal):
                            continue
                        evaluation = evaluate_family(proposal, 5, 6)
                        if (
                            evaluation.nonseparating
                            or evaluation.unused_elements
                            or evaluation.small_members
                        ):
                            continue
                        key = (
                            evaluation.delta,
                            evaluation.frequency_pressure,
                            proposal,
                        )
                        brute[proposal] = key
        expected = tuple(
            family_key
            for family_key, _key in sorted(
                brute.items(),
                key=lambda item: item[1],
            )[:3]
        )
        actual = best_two_swap_neighbors(
            family,
            universe_size=5,
            target_size=6,
            include_empty=True,
            minimum_weight=3,
            limit=3,
        )
        self.assertEqual(tuple(neighbor.family for neighbor in actual), expected)

    def test_relaxed_two_swap_neighbors_rank_structurally_invalid_states(self) -> None:
        family = (0, 0b0011, 0b1100, 0b1111)
        removed_pair = (0b0011, 0b1100)
        replacements = admissible_pair_replacements(
            family,
            removed_pair,
            universe_size=4,
            minimum_weight=1,
        )
        brute = []
        for added in replacements:
            proposal = two_swap_family(family, removed_pair, added)
            evaluation = evaluate_family(
                proposal,
                4,
                4,
                separation_weight=3.0,
                unused_weight=5.0,
                small_member_weight=7.0,
                frequency_pressure_weight=0.1,
            )
            brute.append((evaluation.score, proposal))
        expected = tuple(
            proposal for _score, proposal in sorted(brute)[:3]
        )
        actual = best_two_swap_neighbors(
            family,
            universe_size=4,
            target_size=4,
            include_empty=True,
            minimum_weight=1,
            limit=3,
            allow_structural_violations=True,
            separation_weight=3.0,
            unused_weight=5.0,
            small_member_weight=7.0,
            frequency_pressure_weight=0.1,
        )
        self.assertEqual(tuple(neighbor.family for neighbor in actual), expected)

    def test_relaxed_two_swap_neighbors_support_structure_first_ranking(self) -> None:
        family = (0, 0b0011, 0b1100, 0b1111)
        removed_pair = (0b0011, 0b1100)
        brute = []
        for added in admissible_pair_replacements(
            family,
            removed_pair,
            universe_size=4,
            minimum_weight=1,
        ):
            proposal = two_swap_family(family, removed_pair, added)
            evaluation = evaluate_family(proposal, 4, 4)
            defects = (
                evaluation.nonseparating
                + evaluation.unused_elements
                + evaluation.small_members
            )
            brute.append(
                (
                    defects,
                    evaluation.delta,
                    evaluation.frequency_pressure,
                    proposal,
                )
            )
        expected = tuple(item[-1] for item in sorted(brute)[:3])
        actual = best_two_swap_neighbors(
            family,
            universe_size=4,
            target_size=4,
            include_empty=True,
            minimum_weight=1,
            limit=3,
            allow_structural_violations=True,
            structure_first=True,
        )
        self.assertEqual(tuple(neighbor.family for neighbor in actual), expected)

    def test_relaxed_two_swap_neighbors_respect_frequency_cap(self) -> None:
        family = (0, 0b0011, 0b1100, 0b1111)
        actual = best_two_swap_neighbors(
            family,
            universe_size=4,
            target_size=4,
            include_empty=True,
            minimum_weight=1,
            limit=20,
            allow_structural_violations=True,
            structure_first=True,
            frequency_cap=2,
        )
        self.assertTrue(actual)
        self.assertTrue(
            all(neighbor.evaluation.max_frequency <= 2 for neighbor in actual)
        )

    def test_two_swap_neighbors_can_rank_by_low_frequency_characters(self) -> None:
        from character_search import enumerate_principal_characters

        family = (0, 15, 23, 28, 29, 31)
        brute = []
        for removed_pair in pair_removable_members(family, {0, 31}):
            for replacements in admissible_pair_replacements(
                family, removed_pair, universe_size=5, minimum_weight=1
            ):
                proposal = two_swap_family(family, removed_pair, replacements)
                evaluation = evaluate_family(proposal, 5, 6)
                eligible = sum(
                    0 < character.frequency <= 3
                    for character in enumerate_principal_characters(proposal)
                )
                positive = sorted(
                    character.frequency
                    for character in enumerate_principal_characters(proposal)
                    if character.frequency > 0
                )
                character_pressure = sum(
                    max(0, frequency - 3) ** 2 for frequency in positive[:3]
                ) + max(0, 3 - len(positive)) * 16
                defects = (
                    evaluation.nonseparating
                    + evaluation.unused_elements
                    + evaluation.small_members
                )
                eligible_characters = tuple(
                    character
                    for character in enumerate_principal_characters(proposal)
                    if 0 < character.frequency <= 3
                )
                row_codes = []
                for row in range(len(proposal)):
                    code = 0
                    for column, character in enumerate(eligible_characters):
                        code |= ((character.signature >> row) & 1) << column
                    row_codes.append(code)
                uncovered_pairs = sum(
                    row_codes.count(code) * (row_codes.count(code) - 1) // 2
                    for code in set(row_codes)
                )
                brute.append(
                    (
                        -min(eligible, 3),
                        uncovered_pairs,
                        character_pressure,
                        -eligible,
                        defects,
                        evaluation.max_frequency,
                        evaluation.frequency_pressure,
                        proposal,
                    )
                )
        expected = tuple(item[-1] for item in sorted(brute)[:5])
        actual = best_two_swap_neighbors(
            family,
            universe_size=5,
            target_size=6,
            include_empty=True,
            minimum_weight=1,
            limit=5,
            allow_structural_violations=True,
            principal_character_cap=3,
            principal_character_target=3,
            character_first=True,
        )
        self.assertEqual(tuple(neighbor.family for neighbor in actual), expected)
        self.assertTrue(
            all(neighbor.eligible_characters == 3 for neighbor in actual)
        )
        self.assertTrue(
            all(neighbor.character_pressure == 0 for neighbor in actual)
        )
        self.assertTrue(
            all(
                neighbor.uncovered_character_pairs is not None
                for neighbor in actual
            )
        )

    def test_two_swap_beam_preserves_all_hard_invariants(self) -> None:
        result = two_swap_beam_search(
            (0, 15, 23, 28, 29, 31),
            universe_size=5,
            target_size=6,
            include_empty=True,
            beam_width=3,
            depth=2,
            neighbor_limit=4,
            minimum_weight=3,
        )
        self.assertEqual(len(result.family), 6)
        self.assertTrue(is_union_closed(result.family))
        self.assertIn(0, result.family)
        self.assertIn(31, result.family)
        self.assertEqual(result.evaluation.nonseparating, 0)
        self.assertEqual(result.evaluation.unused_elements, 0)
        self.assertEqual(result.evaluation.small_members, 0)

    def test_two_swap_beam_can_traverse_relaxed_hard_cap_states(self) -> None:
        result = two_swap_beam_search(
            (0, 0b0011, 0b1100, 0b1111),
            universe_size=4,
            target_size=4,
            include_empty=True,
            beam_width=2,
            depth=1,
            neighbor_limit=3,
            minimum_weight=1,
            allow_structural_violations=True,
            structure_first=True,
            frequency_cap=2,
        )
        self.assertTrue(is_union_closed(result.family))
        self.assertLessEqual(result.evaluation.max_frequency, 2)

    def test_character_two_swap_descent_takes_strict_improvements(self) -> None:
        result = character_two_swap_descent(
            (0, 15, 23, 28, 29, 31),
            universe_size=5,
            target_size=6,
            include_empty=True,
            frequency_cap=3,
            target_characters=5,
            minimum_weight=1,
            max_steps=3,
        )
        self.assertGreaterEqual(result.steps, 1)
        self.assertGreaterEqual(result.eligible_characters, 2)
        self.assertTrue(is_union_closed(result.family))

    def test_character_two_swap_beam_can_cross_character_levels(self) -> None:
        result = character_two_swap_beam_search(
            (0, 15, 23, 28, 29, 31),
            universe_size=5,
            target_size=6,
            include_empty=True,
            frequency_cap=3,
            target_characters=5,
            beam_width=2,
            depth=2,
            neighbor_limit=4,
            minimum_weight=1,
        )
        self.assertGreaterEqual(result.eligible_characters, 2)
        self.assertTrue(is_union_closed(result.family))

    def test_character_two_swap_anneal_is_reproducible_and_preserves_invariants(
        self,
    ) -> None:
        arguments = {
            "initial_family": (0, 15, 23, 28, 29, 31),
            "universe_size": 5,
            "target_size": 6,
            "include_empty": True,
            "frequency_cap": 3,
            "target_characters": 5,
            "seed": 29,
            "iterations": 4,
            "neighbor_limit": 4,
            "minimum_weight": 1,
            "initial_temperature": 1.0,
            "final_temperature": 0.01,
        }
        first = character_two_swap_anneal(**arguments)
        second = character_two_swap_anneal(**arguments)
        self.assertEqual(first.family, second.family)
        self.assertEqual(first.eligible_characters, second.eligible_characters)
        self.assertEqual(
            first.uncovered_character_pairs,
            second.uncovered_character_pairs,
        )
        self.assertEqual(first.character_pressure, second.character_pressure)
        self.assertEqual(first.attempted_moves, second.attempted_moves)
        self.assertEqual(first.accepted_moves, second.accepted_moves)
        self.assertEqual(len(first.family), 6)
        self.assertTrue(is_union_closed(first.family))
        self.assertIn(0, first.family)
        self.assertIn(31, first.family)
        evaluation = evaluate_family(first.family, 5, 6)
        self.assertEqual(evaluation.nonseparating, 0)
        self.assertEqual(evaluation.unused_elements, 0)
        self.assertEqual(evaluation.small_members, 0)
        self.assertLessEqual(first.accepted_moves, first.attempted_moves)

    def test_character_two_swap_anneal_rejects_nonpositive_temperature(
        self,
    ) -> None:
        with self.assertRaisesRegex(ValueError, "temperature"):
            character_two_swap_anneal(
                (0, 15, 23, 28, 29, 31),
                universe_size=5,
                target_size=6,
                include_empty=True,
                frequency_cap=3,
                target_characters=5,
                seed=29,
                iterations=1,
                neighbor_limit=4,
                initial_temperature=0.0,
            )

    def test_character_two_swap_anneal_preserves_empty0_with_weight_zero(
        self,
    ) -> None:
        result = character_two_swap_anneal(
            (7, 11, 13, 14, 15, 31),
            universe_size=5,
            target_size=6,
            include_empty=False,
            frequency_cap=3,
            target_characters=5,
            seed=6,
            iterations=1,
            neighbor_limit=1_000,
            minimum_weight=0,
            initial_temperature=1e100,
            final_temperature=1e100,
        )
        self.assertNotIn(0, result.family)

    def test_sampled_character_two_swap_anneal_is_reproducible_and_safe(
        self,
    ) -> None:
        arguments = {
            "initial_family": (0, 15, 23, 28, 29, 31),
            "universe_size": 5,
            "target_size": 6,
            "include_empty": True,
            "frequency_cap": 3,
            "target_characters": 5,
            "seed": 31,
            "iterations": 8,
            "neighbor_limit": 4,
            "pair_attempt_limit": 8,
            "minimum_weight": 1,
            "initial_temperature": 1.0,
            "final_temperature": 0.01,
        }
        first = sampled_character_two_swap_anneal(**arguments)
        second = sampled_character_two_swap_anneal(**arguments)
        self.assertEqual(first.family, second.family)
        self.assertEqual(first.eligible_characters, second.eligible_characters)
        self.assertEqual(
            first.uncovered_character_pairs,
            second.uncovered_character_pairs,
        )
        self.assertEqual(first.character_pressure, second.character_pressure)
        self.assertEqual(first.attempted_moves, second.attempted_moves)
        self.assertEqual(first.accepted_moves, second.accepted_moves)
        self.assertEqual(len(first.family), 6)
        self.assertEqual(len(set(first.family)), 6)
        self.assertTrue(is_union_closed(first.family))
        self.assertIn(0, first.family)
        self.assertIn(31, first.family)
        evaluation = evaluate_family(first.family, 5, 6)
        self.assertEqual(evaluation.nonseparating, 0)
        self.assertEqual(evaluation.unused_elements, 0)
        self.assertEqual(evaluation.small_members, 0)
        character_frequencies = tuple(
            len(first.family)
            - sum(
                (member | witness) == witness
                for member in first.family
            )
            for witness in first.family
        )
        conflict_metrics = _principal_character_conflict_metrics(
            first.family,
            character_frequencies,
            3,
        )
        self.assertEqual(
            first.uncovered_character_pairs,
            conflict_metrics[0],
        )
        self.assertEqual(
            first.separator_barrier_excess,
            conflict_metrics[1],
        )
        self.assertEqual(
            first.separator_pressure,
            conflict_metrics[2],
        )
        self.assertGreater(first.attempted_moves, 0)
        self.assertLessEqual(first.accepted_moves, first.attempted_moves)

    def test_sampled_embedding_anneal_is_reproducible_and_safe(
        self,
    ) -> None:
        arguments = {
            "initial_family": (0, 15, 23, 28, 29, 31),
            "universe_size": 5,
            "target_size": 6,
            "include_empty": True,
            "frequency_cap": 3,
            "target_characters": 5,
            "seed": 37,
            "iterations": 5,
            "neighbor_limit": 4,
            "pair_attempt_limit": 8,
            "minimum_weight": 1,
            "initial_temperature": 1.0,
            "final_temperature": 0.01,
            "embedding_first": True,
        }
        first = sampled_character_two_swap_anneal(**arguments)
        second = sampled_character_two_swap_anneal(**arguments)
        self.assertEqual(first.family, second.family)
        self.assertEqual(first.attempted_moves, second.attempted_moves)
        self.assertEqual(first.accepted_moves, second.accepted_moves)
        self.assertEqual(
            first.embedding_cap_lower_bound,
            second.embedding_cap_lower_bound,
        )
        self.assertEqual(
            first.greedy_cover_columns,
            second.greedy_cover_columns,
        )
        self.assertIsNotNone(first.embedding_cap_lower_bound)
        self.assertIsNotNone(first.greedy_cover_columns)
        self.assertEqual(len(first.family), 6)
        self.assertEqual(len(set(first.family)), 6)
        self.assertTrue(is_union_closed(first.family))
        self.assertIn(0, first.family)
        self.assertIn(31, first.family)
        evaluation = evaluate_family(first.family, 5, 6)
        self.assertEqual(evaluation.nonseparating, 0)
        self.assertEqual(evaluation.unused_elements, 0)
        self.assertEqual(evaluation.small_members, 0)

    def test_sampled_embedding_anneal_defers_target_conflict_scans(
        self,
    ) -> None:
        real_conflict_metrics = (
            swap_search._principal_character_conflict_metrics
        )
        arguments = {
            "initial_family": (0, 15, 23, 28, 29, 31),
            "universe_size": 5,
            "target_size": 6,
            "include_empty": True,
            "frequency_cap": 3,
            "target_characters": 5,
            "seed": 41,
            "iterations": 1,
            "neighbor_limit": 1,
            "pair_attempt_limit": 8,
            "minimum_weight": 1,
            "initial_temperature": 1.0,
            "final_temperature": 0.01,
        }

        def count_calls(embedding_first: bool) -> int:
            calls = 0

            def counted(*args: object, **kwargs: object) -> object:
                nonlocal calls
                calls += 1
                return real_conflict_metrics(*args, **kwargs)

            with patch.object(
                swap_search,
                "_principal_character_conflict_metrics",
                side_effect=counted,
            ):
                sampled_character_two_swap_anneal(
                    **arguments,
                    embedding_first=embedding_first,
                )
            return calls

        historical_calls = count_calls(False)
        embedding_calls = count_calls(True)
        self.assertLessEqual(
            embedding_calls,
            historical_calls + 4 * arguments["neighbor_limit"] + 1,
        )

    def test_sampled_character_anneal_preserves_empty0_with_weight_zero(
        self,
    ) -> None:
        result = sampled_character_two_swap_anneal(
            (7, 11, 13, 14, 15, 31),
            universe_size=5,
            target_size=6,
            include_empty=False,
            frequency_cap=3,
            target_characters=5,
            seed=0,
            iterations=1,
            neighbor_limit=1_000,
            pair_attempt_limit=1_000,
            minimum_weight=0,
            initial_temperature=1e100,
            final_temperature=1e100,
        )
        self.assertNotIn(0, result.family)

    def test_two_swap_beam_rejects_nonpositive_bounds(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        with self.assertRaisesRegex(ValueError, "beam"):
            two_swap_beam_search(
                family,
                universe_size=5,
                target_size=6,
                include_empty=True,
                beam_width=0,
                depth=1,
                neighbor_limit=1,
            )
        with self.assertRaisesRegex(ValueError, "depth"):
            two_swap_beam_search(
                family,
                universe_size=5,
                target_size=6,
                include_empty=True,
                beam_width=1,
                depth=0,
                neighbor_limit=1,
            )

    def test_beam_cli_writes_certificate_without_seeds(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.txt"
            source.write_text(
                "\n".join(f"{member:05b}" for member in family) + "\n",
                encoding="utf-8",
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    "swap_search.py",
                    str(source),
                    "--target-size",
                    "6",
                    "--include-empty",
                    "--search-mode",
                    "beam",
                    "--beam-width",
                    "2",
                    "--beam-depth",
                    "1",
                    "--neighbor-limit",
                    "3",
                    "--output-directory",
                    str(root),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            certificates = tuple(root.glob("two_swap_beam_*.txt"))
            metadata = tuple(root.glob("two_swap_beam_*.json"))
            self.assertEqual(len(certificates), 1)
            self.assertEqual(len(metadata), 1)
            saved = tuple(
                int(line, 2)
                for line in certificates[0].read_text(
                    encoding="utf-8"
                ).splitlines()
            )
            self.assertTrue(is_union_closed(saved))

    def test_character_descent_cli_writes_certificate(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.txt"
            source.write_text(
                "\n".join(f"{member:05b}" for member in family) + "\n",
                encoding="utf-8",
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    "swap_search.py",
                    str(source),
                    "--target-size",
                    "6",
                    "--include-empty",
                    "--search-mode",
                    "character-descent",
                    "--principal-character-cap",
                    "3",
                    "--principal-character-target",
                    "5",
                    "--iterations",
                    "1",
                    "--minimum-weight",
                    "1",
                    "--output-directory",
                    str(root),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(len(tuple(root.glob("character_descent_*.txt"))), 1)

    def test_character_beam_cli_writes_certificate(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.txt"
            source.write_text(
                "\n".join(f"{member:05b}" for member in family) + "\n",
                encoding="utf-8",
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    "swap_search.py",
                    str(source),
                    "--target-size",
                    "6",
                    "--include-empty",
                    "--search-mode",
                    "character-beam",
                    "--principal-character-cap",
                    "3",
                    "--principal-character-target",
                    "5",
                    "--beam-width",
                    "2",
                    "--beam-depth",
                    "1",
                    "--neighbor-limit",
                    "3",
                    "--minimum-weight",
                    "1",
                    "--output-directory",
                    str(root),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(len(tuple(root.glob("character_beam_*.txt"))), 1)

    def test_character_anneal_cli_writes_certificate(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.txt"
            source.write_text(
                "\n".join(f"{member:05b}" for member in family) + "\n",
                encoding="utf-8",
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    "swap_search.py",
                    str(source),
                    "--target-size",
                    "6",
                    "--include-empty",
                    "--search-mode",
                    "character-anneal",
                    "--principal-character-cap",
                    "3",
                    "--principal-character-target",
                    "5",
                    "--iterations",
                    "1",
                    "--neighbor-limit",
                    "3",
                    "--minimum-weight",
                    "1",
                    "--seeds",
                    "29",
                    "--output-directory",
                    str(root),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            certificates = tuple(root.glob("character_anneal_*.txt"))
            metadata = tuple(root.glob("character_anneal_*.json"))
            self.assertEqual(len(certificates), 1)
            self.assertEqual(len(metadata), 1)
            saved = tuple(
                int(line, 2)
                for line in certificates[0].read_text(
                    encoding="utf-8"
                ).splitlines()
            )
            self.assertTrue(is_union_closed(saved))
            details = json.loads(metadata[0].read_text(encoding="utf-8"))
            self.assertEqual(details["search_mode"], "character-anneal")
            self.assertEqual(details["seed"], 29)

    def test_sampled_character_anneal_cli_writes_certificate(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.txt"
            source.write_text(
                "\n".join(f"{member:05b}" for member in family) + "\n",
                encoding="utf-8",
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    "swap_search.py",
                    str(source),
                    "--target-size",
                    "6",
                    "--include-empty",
                    "--search-mode",
                    "sampled-character-anneal",
                    "--principal-character-cap",
                    "3",
                    "--principal-character-target",
                    "5",
                    "--iterations",
                    "2",
                    "--neighbor-limit",
                    "3",
                    "--pair-attempt-limit",
                    "8",
                    "--minimum-weight",
                    "1",
                    "--seeds",
                    "31",
                    "--output-directory",
                    str(root),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            certificates = tuple(
                root.glob("sampled_character_anneal_*.txt")
            )
            metadata = tuple(
                root.glob("sampled_character_anneal_*.json")
            )
            self.assertEqual(len(certificates), 1)
            self.assertEqual(len(metadata), 1)
            details = json.loads(metadata[0].read_text(encoding="utf-8"))
            self.assertEqual(
                details["search_mode"], "sampled-character-anneal"
            )
            self.assertEqual(details["pair_attempt_limit"], 8)
            self.assertEqual(details["seed"], 31)
            self.assertIn("separator_barrier_excess", details)
            self.assertIn("separator_pressure", details)

    def test_sampled_embedding_anneal_cli_writes_metrics(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.txt"
            source.write_text(
                "\n".join(f"{member:05b}" for member in family) + "\n",
                encoding="utf-8",
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    "swap_search.py",
                    str(source),
                    "--target-size",
                    "6",
                    "--include-empty",
                    "--search-mode",
                    "sampled-embedding-anneal",
                    "--principal-character-cap",
                    "3",
                    "--principal-character-target",
                    "5",
                    "--iterations",
                    "2",
                    "--neighbor-limit",
                    "3",
                    "--pair-attempt-limit",
                    "8",
                    "--minimum-weight",
                    "1",
                    "--seeds",
                    "37",
                    "--output-directory",
                    str(root),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            certificates = tuple(
                root.glob("sampled_embedding_anneal_*.txt")
            )
            metadata = tuple(
                root.glob("sampled_embedding_anneal_*.json")
            )
            self.assertEqual(len(certificates), 1)
            self.assertEqual(len(metadata), 1)
            details = json.loads(metadata[0].read_text(encoding="utf-8"))
            self.assertEqual(
                details["search_mode"],
                "sampled-embedding-anneal",
            )
            self.assertEqual(
                details["objective_version"],
                "threshold-crossing-v2",
            )
            self.assertIsInstance(
                details["embedding_cap_lower_bound"],
                int,
            )
            self.assertIsInstance(details["greedy_cover_columns"], int)

    def test_swap_anneal_preserves_all_hard_invariants(self) -> None:
        initial = (0, 0b0111, 0b1011, 0b1101, 0b1110, 0b1111)
        result = swap_anneal(
            initial,
            universe_size=4,
            target_size=6,
            include_empty=True,
            seed=23,
            iterations=20,
            minimum_weight=3,
        )
        self.assertEqual(len(result.family), 6)
        self.assertTrue(is_union_closed(result.family))
        self.assertIn(0, result.family)
        self.assertIn(0b1111, result.family)
        self.assertTrue(
            all(not member or member.bit_count() >= 3 for member in result.family)
        )
        self.assertEqual(result.evaluation.nonseparating, 0)
        self.assertEqual(result.evaluation.unused_elements, 0)

    def test_relaxed_swap_anneal_accepts_nonseparating_initial_family(self) -> None:
        initial = (0, 0b011, 0b111)
        result = swap_anneal(
            initial,
            universe_size=3,
            target_size=3,
            include_empty=True,
            seed=29,
            iterations=0,
            minimum_weight=1,
            allow_structural_violations=True,
            frequency_pressure_weight=0.0,
            separation_weight=3.0,
            unused_weight=4.0,
            small_member_weight=5.0,
        )
        self.assertEqual(result.family, initial)
        self.assertEqual(result.evaluation.nonseparating, 1)
        self.assertEqual(result.evaluation.small_members, 1)
        self.assertEqual(result.evaluation.score, 9.0)
        self.assertEqual(result.score_family, initial)
        self.assertEqual(result.score_evaluation, result.evaluation)
        self.assertTrue(is_union_closed(result.family))

    def test_relaxed_swap_anneal_can_enforce_a_hard_frequency_cap(self) -> None:
        initial = (0, 0b011, 0b111)
        result = swap_anneal(
            initial,
            universe_size=3,
            target_size=3,
            include_empty=True,
            seed=31,
            iterations=20,
            minimum_weight=1,
            allow_structural_violations=True,
            frequency_cap=2,
        )
        self.assertLessEqual(result.evaluation.max_frequency, 2)

    def test_swap_anneal_rejects_nonpositive_temperature(self) -> None:
        initial = (0, 0b0111, 0b1011, 0b1101, 0b1110, 0b1111)
        with self.assertRaisesRegex(ValueError, "temperature"):
            swap_anneal(
                initial,
                universe_size=4,
                target_size=6,
                include_empty=True,
                seed=23,
                iterations=1,
                initial_temperature=0,
            )

    def test_best_neighbor_uses_delta_then_frequency_pressure(self) -> None:
        family = (0, 15, 23, 28, 29, 31)
        neighbor = best_swap_neighbor(
            family,
            universe_size=5,
            target_size=6,
            include_empty=True,
            minimum_weight=3,
        )
        self.assertIsNotNone(neighbor)
        assert neighbor is not None
        self.assertEqual(neighbor.removed, 15)
        self.assertEqual(neighbor.replacement, 7)
        self.assertEqual(neighbor.evaluation.delta, 4)
        self.assertEqual(neighbor.evaluation.frequency_pressure, 19)

    def test_steepest_descent_stops_at_local_minimum(self) -> None:
        result = steepest_descent(
            (0, 15, 23, 28, 29, 31),
            universe_size=5,
            target_size=6,
            include_empty=True,
            minimum_weight=3,
            max_steps=10,
        )
        self.assertEqual(result.steps, 1)
        self.assertEqual(result.evaluation.frequency_pressure, 19)
        neighbor = best_swap_neighbor(
            result.family,
            universe_size=5,
            target_size=6,
            include_empty=True,
            minimum_weight=3,
        )
        assert neighbor is not None
        self.assertGreaterEqual(
            (
                neighbor.evaluation.delta,
                neighbor.evaluation.frequency_pressure,
            ),
            (
                result.evaluation.delta,
                result.evaluation.frequency_pressure,
            ),
        )


if __name__ == "__main__":
    unittest.main()
