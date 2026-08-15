import unittest

from character_search import (
    apply_principal_characters,
    enumerate_principal_characters,
    minimum_character_embedding,
)
from character_swap_search import (
    _candidate_character_upper_bounds,
    _character_target_reachable_upper_bound,
    _eligible_principal_characters_from_base,
    _principal_character_frequencies_from_base,
    search_exact_k_character_swap,
)


class PrincipalCharacterTests(unittest.TestCase):
    def test_enumerates_principal_ideal_characters(self) -> None:
        characters = enumerate_principal_characters((0, 1, 2, 3))
        by_witness = {character.witness: character for character in characters}
        self.assertEqual(by_witness[0].frequency, 3)
        self.assertEqual(by_witness[1].frequency, 2)
        self.assertEqual(by_witness[2].frequency, 2)
        self.assertEqual(by_witness[3].frequency, 0)

    def test_two_characters_embed_the_two_element_power_set(self) -> None:
        result = minimum_character_embedding(
            (0, 1, 2, 3),
            frequency_cap=2,
            target_columns=2,
            time_limit=5,
        )
        self.assertEqual(result.status, "feasible")
        self.assertEqual(result.minimum_columns, 2)
        self.assertEqual(len(result.witnesses), 2)
        self.assertEqual(len(set(result.family)), 4)

    def test_reports_when_target_has_too_few_columns(self) -> None:
        result = minimum_character_embedding(
            (0, 1, 2, 3),
            frequency_cap=2,
            target_columns=1,
            time_limit=5,
        )
        self.assertEqual(result.status, "minimum_exceeds_target")
        self.assertEqual(result.minimum_columns, 2)

    def test_can_explicitly_pad_embedding_with_repeated_characters(self) -> None:
        result = minimum_character_embedding(
            (0, 1, 2, 3),
            frequency_cap=2,
            target_columns=3,
            time_limit=5,
            allow_repeated_characters=True,
        )
        self.assertEqual(result.status, "feasible")
        self.assertEqual(result.minimum_columns, 2)
        self.assertEqual(len(result.witnesses), 3)
        self.assertEqual(len(set(result.family)), 4)

    def test_frequency_cap_can_make_embedding_impossible(self) -> None:
        result = minimum_character_embedding(
            (0, 1, 2, 3),
            frequency_cap=1,
            target_columns=2,
            time_limit=5,
        )
        self.assertEqual(result.status, "infeasible")

    def test_applied_characters_preserve_pairwise_joins(self) -> None:
        source = (0, 1, 2, 3)
        lifted = apply_principal_characters(source, (1, 2))
        index = dict(zip(source, lifted))
        self.assertTrue(
            all(
                index[left | right] == index[left] | index[right]
                for left in source
                for right in source
            )
        )


class CharacterSwapTests(unittest.TestCase):
    def test_fast_candidate_upper_bounds_match_generic_bound(self) -> None:
        base = (0, 3, 7)
        ideal_sizes = {
            witness: sum((member | witness) == witness for member in base)
            for witness in base
        }
        actual = _candidate_character_upper_bounds(
            base,
            ideal_sizes,
            universe_size=3,
            final_family_size=5,
            add_count=2,
            frequency_cap=3,
            target_columns=3,
        )
        expected = tuple(
            _character_target_reachable_upper_bound(
                base,
                (candidate,),
                ideal_sizes,
                final_family_size=5,
                add_count=2,
                frequency_cap=3,
                target_columns=3,
            )
            for candidate in range(8)
        )
        self.assertEqual(actual, expected)

    def test_character_target_upper_bound_is_safe_and_can_reject(self) -> None:
        base = (0, 7)
        ideal_sizes = {0: 1, 7: 2}
        self.assertTrue(
            _character_target_reachable_upper_bound(
                base,
                (1,),
                ideal_sizes,
                final_family_size=4,
                add_count=2,
                frequency_cap=3,
                target_columns=3,
            )
        )
        self.assertFalse(
            _character_target_reachable_upper_bound(
                base,
                (1,),
                ideal_sizes,
                final_family_size=4,
                add_count=2,
                frequency_cap=3,
                target_columns=5,
            )
        )

    def test_incremental_eligible_character_count_matches_full_scan(self) -> None:
        base = (0, 2, 3)
        additions = (7,)
        proposal = tuple(sorted((*base, *additions)))
        expected = sum(
            0 < character.frequency <= 3
            for character in enumerate_principal_characters(proposal)
        )
        self.assertEqual(
            _eligible_principal_characters_from_base(base, additions, 3),
            expected,
        )
        self.assertEqual(
            sorted(
                _principal_character_frequencies_from_base(base, additions)
            ),
            sorted(
                character.frequency
                for character in enumerate_principal_characters(proposal)
            ),
        )

    def test_exact_one_swap_finds_low_frequency_embedding(self) -> None:
        result = search_exact_k_character_swap(
            (0, 1, 3, 7),
            universe_size=3,
            frequency_cap=3,
            target_columns=3,
            include_empty=True,
            changes=1,
            minimum_weight=1,
        )
        self.assertEqual(result.status, "feasible")
        self.assertIsNotNone(result.family)
        assert result.family is not None
        self.assertEqual(len(result.family), 4)
        self.assertEqual(len(set(result.family)), 4)
        frequencies = tuple(
            sum(bool(member & (1 << element)) for member in result.family)
            for element in range(3)
        )
        self.assertLessEqual(max(frequencies), 3)
        present = set(result.family)
        self.assertTrue(
            all(
                left | right in present
                for left in result.family
                for right in result.family
            )
        )

    def test_exact_character_swap_supports_closed_base_segments(self) -> None:
        result = search_exact_k_character_swap(
            (0, 1, 3, 7),
            universe_size=3,
            frequency_cap=3,
            target_columns=3,
            include_empty=True,
            changes=1,
            minimum_weight=1,
            max_closed_bases=1,
        )
        self.assertEqual(result.closed_bases, 1)
        self.assertEqual(result.next_closed_base, 1)

    def test_exact_character_swap_can_require_a_surviving_witness(self) -> None:
        feasible = search_exact_k_character_swap(
            (0, 1, 3, 7),
            universe_size=3,
            frequency_cap=3,
            target_columns=3,
            include_empty=True,
            changes=1,
            minimum_weight=1,
            required_witness=3,
        )
        impossible = search_exact_k_character_swap(
            (0, 1, 3, 7),
            universe_size=3,
            frequency_cap=3,
            target_columns=3,
            include_empty=True,
            changes=1,
            minimum_weight=1,
            required_witness=7,
        )
        self.assertEqual(feasible.status, "feasible")
        self.assertEqual(impossible.status, "exhausted")

    def test_exact_character_swap_can_require_multiple_witnesses(self) -> None:
        result = search_exact_k_character_swap(
            (0, 1, 3, 7),
            universe_size=3,
            frequency_cap=3,
            target_columns=3,
            include_empty=True,
            changes=1,
            minimum_weight=1,
            required_witnesses=(3, 7),
        )
        self.assertEqual(result.status, "exhausted")

    def test_exhausted_character_swap_retains_best_endpoint(self) -> None:
        result = search_exact_k_character_swap(
            (0, 1, 3, 7),
            universe_size=3,
            frequency_cap=3,
            target_columns=4,
            include_empty=True,
            changes=1,
            minimum_weight=1,
        )
        self.assertEqual(result.status, "exhausted")
        self.assertIsNotNone(result.source_family)
        self.assertGreaterEqual(result.maximum_eligible_characters, 0)


if __name__ == "__main__":
    unittest.main()
