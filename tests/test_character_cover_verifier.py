from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from character_cover_verifier import analyze_principal_cover


class PrincipalCoverVerifierTests(unittest.TestCase):
    def test_power_set_requires_both_eligible_characters(self) -> None:
        result = analyze_principal_cover((0, 1, 2, 3), frequency_cap=2)
        self.assertEqual(result.eligible_characters, 2)
        self.assertEqual(result.minimum_cover_columns, 2)
        self.assertEqual(len(result.cover_witnesses), 2)
        self.assertEqual(result.subsets_checked, 4)

    def test_infeasible_cap_reports_an_uncovered_row_pair(self) -> None:
        result = analyze_principal_cover((0, 1, 2, 3), frequency_cap=1)
        self.assertIsNone(result.minimum_cover_columns)
        self.assertIsNotNone(result.uncovered_pair)

    def test_rejects_non_union_closed_family(self) -> None:
        with self.assertRaisesRegex(ValueError, "union-closed"):
            analyze_principal_cover((0, 1, 2), frequency_cap=2)

    def test_tracked_lower_caps_report_expected_uncovered_pairs(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        cases = (
            (
                "round10_embedding_cap33_empty1_seed2026082412_embedded.txt",
                32,
                (76, 108),
            ),
            (
                "round10_embedding_cap34_empty0_seed2026082421_embedded.txt",
                33,
                (6111, 6143),
            ),
            (
                "round11_threshold_cap34_empty0_seed2026082541_embedded.txt",
                33,
                (8143, 8159),
            ),
        )
        from character_cover_verifier import read_bitsets

        for filename, cap, expected_pair in cases:
            with self.subTest(filename=filename):
                family, _ = read_bitsets(project_root / "results" / filename)
                result = analyze_principal_cover(family, frequency_cap=cap)
                self.assertIsNone(result.minimum_cover_columns)
                self.assertEqual(result.uncovered_pair, expected_pair)

    def test_cli_reports_exact_cover(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "family.txt"
            source.write_text("00\n01\n10\n11\n", encoding="utf-8")
            completed = subprocess.run(
                [
                    sys.executable,
                    "character_cover_verifier.py",
                    str(source),
                    "--frequency-cap",
                    "2",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn("VALID", completed.stdout)
            self.assertIn("eligible_characters=2", completed.stdout)
            self.assertIn("minimum_cover_columns=2", completed.stdout)


if __name__ == "__main__":
    unittest.main()
