from pathlib import Path
import subprocess
import sys
import unittest


FIXTURES = Path(__file__).parent / "fixtures"


class IndependentVerifierTests(unittest.TestCase):
    def run_checker(self, fixture: str, size: int, cap: int) -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                sys.executable,
                "independent_verifier.py",
                str(FIXTURES / fixture),
                "--universe-size",
                "2",
                "--expected-size",
                str(size),
                "--max-frequency",
                str(cap),
            ],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_accepts_valid_family_using_separate_implementation(self) -> None:
        completed = self.run_checker("valid_small.txt", 4, 2)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("VALID", completed.stdout)

    def test_rejects_each_invalid_family(self) -> None:
        cases = [
            ("not_union_closed.txt", 3, 2),
            ("duplicate.txt", 4, 2),
            ("frequency_overflow.txt", 3, 1),
        ]
        for fixture, size, cap in cases:
            with self.subTest(fixture=fixture):
                completed = self.run_checker(fixture, size, cap)
                self.assertEqual(completed.returncode, 1)
                self.assertIn("INVALID", completed.stdout)


if __name__ == "__main__":
    unittest.main()
