from pathlib import Path
import subprocess
import sys
import unittest

from verifier import parse_bitsets, verify_family


FIXTURES = Path(__file__).parent / "fixtures"


class ParseBitsetsTests(unittest.TestCase):
    def test_parses_comments_and_fixed_width_binary(self) -> None:
        sets = parse_bitsets(FIXTURES / "valid_small.txt", universe_size=2)
        self.assertEqual(sets, [0, 1, 2, 3])

    def test_rejects_wrong_width(self) -> None:
        with self.assertRaisesRegex(ValueError, "exactly 2 bits"):
            parse_bitsets(["0"], universe_size=2)


class VerifyFamilyTests(unittest.TestCase):
    def test_accepts_valid_union_closed_family(self) -> None:
        result = verify_family(
            parse_bitsets(FIXTURES / "valid_small.txt", 2),
            universe_size=2,
            expected_size=4,
            max_frequency=2,
        )
        self.assertTrue(result.valid, result.errors)
        self.assertEqual(result.frequencies, (2, 2))
        self.assertEqual(result.max_frequency, 2)
        self.assertEqual(result.delta, 0)

    def test_rejects_missing_union(self) -> None:
        result = verify_family(
            parse_bitsets(FIXTURES / "not_union_closed.txt", 2),
            universe_size=2,
            expected_size=3,
            max_frequency=2,
        )
        self.assertFalse(result.valid)
        self.assertIn("union", " ".join(result.errors).lower())
        self.assertEqual(result.missing_union, (1, 2, 3))

    def test_rejects_duplicate_set(self) -> None:
        result = verify_family(
            parse_bitsets(FIXTURES / "duplicate.txt", 2),
            universe_size=2,
            expected_size=4,
            max_frequency=2,
        )
        self.assertFalse(result.valid)
        self.assertIn("distinct", " ".join(result.errors).lower())

    def test_rejects_frequency_overflow(self) -> None:
        result = verify_family(
            parse_bitsets(FIXTURES / "frequency_overflow.txt", 2),
            universe_size=2,
            expected_size=3,
            max_frequency=1,
        )
        self.assertFalse(result.valid)
        self.assertIn("frequency", " ".join(result.errors).lower())
        self.assertEqual(result.frequencies, (2, 1))

    def test_does_not_require_empty_set(self) -> None:
        result = verify_family(
            [1, 3],
            universe_size=2,
            expected_size=2,
            max_frequency=2,
        )
        self.assertTrue(result.valid, result.errors)

    def test_derives_full_union_from_closure(self) -> None:
        result = verify_family(
            [1, 2, 3],
            universe_size=2,
            expected_size=3,
            max_frequency=2,
        )
        self.assertTrue(result.valid, result.errors)
        self.assertEqual(result.family_union, 3)
        self.assertIn(3, result.sets)


class VerifierCliTests(unittest.TestCase):
    def test_cli_returns_nonzero_for_invalid_certificate(self) -> None:
        completed = subprocess.run(
            [
                sys.executable,
                "verifier.py",
                str(FIXTURES / "not_union_closed.txt"),
                "--universe-size",
                "2",
                "--expected-size",
                "3",
                "--max-frequency",
                "2",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 1)
        self.assertIn("INVALID", completed.stdout)


if __name__ == "__main__":
    unittest.main()
