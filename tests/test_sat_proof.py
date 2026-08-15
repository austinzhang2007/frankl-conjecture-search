import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sat_prove_small import (
    build_counterexample_cnf,
    build_fixed_counterexample_cnf,
    prove_fixed_branch,
)


class SmallSatEncodingTests(unittest.TestCase):
    def test_m2_both_empty_branches_are_unsatisfiable(self) -> None:
        from pysat.solvers import Solver

        for include_empty in (False, True):
            with self.subTest(include_empty=include_empty):
                cnf = build_counterexample_cnf(2, include_empty)
                with Solver(name="glucose42", bootstrap_with=cnf.clauses) as solver:
                    self.assertFalse(solver.solve())

    def test_encoding_contains_union_closure_clause(self) -> None:
        cnf = build_counterexample_cnf(2, include_empty=False)
        # Variables are mask+1: x_{01}=2, x_{10}=3, x_{11}=4.
        self.assertIn([-2, -3, 4], cnf.clauses)

    def test_fixed_m2_n3_cap1_instance_is_unsatisfiable(self) -> None:
        from pysat.solvers import Solver

        cnf = build_fixed_counterexample_cnf(2, 3, 1, include_empty=False)
        with Solver(name="glucose42", bootstrap_with=cnf.clauses) as solver:
            self.assertFalse(solver.solve())

    def test_fixed_branch_emits_independently_checked_proof(self) -> None:
        with TemporaryDirectory() as temporary:
            result = prove_fixed_branch(
                universe_size=2,
                family_size=3,
                frequency_cap=1,
                include_empty=False,
                output_directory=Path(temporary),
                drat_trim=Path("tools/drat-trim/drat-trim").resolve(),
                lrat_check=Path("tools/drat-trim/lrat-check").resolve(),
            )
            self.assertTrue(result["drat_verified"])
            self.assertTrue(result["lrat_verified"])
            self.assertEqual(result["family_size"], 3)
            self.assertEqual(result["frequency_cap"], 1)
            for artifact in result["files"].values():
                self.assertTrue(Path(artifact["path"]).is_file())


if __name__ == "__main__":
    unittest.main()
