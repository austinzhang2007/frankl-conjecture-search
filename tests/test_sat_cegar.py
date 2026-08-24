import unittest
from pathlib import Path
import tempfile

from sat_cegar import (
    add_native_atleast,
    build_atleast_cnf,
    solve_sat_cegar,
    solve_sat_lns_cegar,
)


class SatCegarTests(unittest.TestCase):
    def test_sequential_atleast_encoding_enforces_lower_bound(self) -> None:
        from pysat.solvers import Solver

        cnf = build_atleast_cnf(list(range(1, 5)), bound=3, top_id=4)
        with Solver(name="minicard", bootstrap_with=cnf.clauses) as solver:
            self.assertFalse(solver.solve(assumptions=[1, 2, -3, -4]))
            self.assertTrue(solver.solve(assumptions=[1, 2, 3, -4]))

    def test_native_atleast_enforces_lower_bound(self) -> None:
        from pysat.solvers import Solver

        with Solver(name="minicard") as solver:
            add_native_atleast(solver, [1, 2, 3, 4], bound=3)
            self.assertFalse(solver.solve(assumptions=[1, 2, -3, -4]))
            self.assertTrue(solver.solve(assumptions=[1, 2, 3, -4]))

    def test_finds_power_set_at_tight_frequency(self) -> None:
        result = solve_sat_cegar(
            universe_size=2,
            family_size=4,
            frequency_cap=2,
            include_empty=True,
            max_rounds=20,
        )
        self.assertEqual(result.status, "feasible")
        self.assertEqual(result.family, (0, 1, 2, 3))

    def test_global_search_accepts_per_call_conflict_budget(self) -> None:
        result = solve_sat_cegar(
            universe_size=2,
            family_size=4,
            frequency_cap=2,
            include_empty=True,
            max_rounds=20,
            conflict_budget=100,
        )
        self.assertEqual(result.status, "feasible")
        with self.assertRaisesRegex(ValueError, "conflict budget"):
            solve_sat_cegar(
                universe_size=2,
                family_size=4,
                frequency_cap=2,
                include_empty=True,
                max_rounds=1,
                conflict_budget=0,
            )

    def test_global_conflict_budget_exhaustion_is_not_infeasible(self) -> None:
        result = solve_sat_cegar(
            universe_size=4,
            family_size=10,
            frequency_cap=4,
            include_empty=True,
            max_rounds=1,
            conflict_budget=1,
        )
        self.assertEqual(result.status, "solver_limit")
        self.assertIsNone(result.family)

    def test_global_search_can_fix_symmetric_elements_at_cap(self) -> None:
        result = solve_sat_cegar(
            universe_size=2,
            family_size=4,
            frequency_cap=2,
            include_empty=True,
            max_rounds=5,
            minimum_cap_frequency_elements=2,
        )
        self.assertEqual(result.status, "feasible")
        self.assertEqual(result.family, (0, 1, 2, 3))

    def test_global_search_reuses_and_persists_cut_cache(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "cuts.txt"
            cache.write_text("1 2 3\n", encoding="utf-8")
            result = solve_sat_cegar(
                universe_size=2,
                family_size=4,
                frequency_cap=2,
                include_empty=True,
                max_rounds=5,
                cut_cache=cache,
            )
            self.assertEqual(result.status, "feasible")
            self.assertEqual(result.cuts, 1)
            self.assertEqual(cache.read_text(encoding="utf-8"), "1 2 3\n")

    def test_global_search_can_split_exact_cap_frequency_count(self) -> None:
        infeasible = solve_sat_cegar(
            universe_size=2,
            family_size=4,
            frequency_cap=2,
            include_empty=True,
            max_rounds=5,
            exact_cap_frequency_elements=1,
        )
        feasible = solve_sat_cegar(
            universe_size=2,
            family_size=4,
            frequency_cap=2,
            include_empty=True,
            max_rounds=5,
            exact_cap_frequency_elements=2,
        )
        self.assertEqual(infeasible.status, "infeasible")
        self.assertEqual(feasible.status, "feasible")

    def test_global_search_can_apply_minimum_universe_reductions(self) -> None:
        result = solve_sat_cegar(
            universe_size=2,
            family_size=4,
            frequency_cap=2,
            include_empty=True,
            max_rounds=5,
            minimal_universe_reductions=True,
        )
        self.assertEqual(result.status, "infeasible")

    def test_proves_small_impossible_fixed_target(self) -> None:
        result = solve_sat_cegar(
            universe_size=2,
            family_size=3,
            frequency_cap=1,
            include_empty=False,
            max_rounds=20,
        )
        self.assertEqual(result.status, "infeasible")
        self.assertIsNone(result.family)

    def test_lns_radius_zero_returns_source_family(self) -> None:
        source = (0, 1, 2, 3)
        result = solve_sat_lns_cegar(
            source,
            universe_size=2,
            frequency_cap=2,
            include_empty=True,
            max_changes=0,
            max_rounds=20,
            minimal_universe_reductions=False,
        )
        self.assertEqual(result.status, "feasible")
        self.assertEqual(result.family, source)

    def test_lns_accepts_per_call_conflict_budget(self) -> None:
        result = solve_sat_lns_cegar(
            (0, 1, 2, 3),
            universe_size=2,
            frequency_cap=2,
            include_empty=True,
            max_changes=0,
            max_rounds=20,
            minimal_universe_reductions=False,
            conflict_budget=100,
        )
        self.assertEqual(result.status, "feasible")

    def test_lns_rejects_wrong_branch_and_negative_radius(self) -> None:
        with self.assertRaisesRegex(ValueError, "empty-set branch"):
            solve_sat_lns_cegar(
                (0, 1, 2, 3),
                universe_size=2,
                frequency_cap=2,
                include_empty=False,
                max_changes=0,
                max_rounds=20,
            )
        with self.assertRaisesRegex(ValueError, "max_changes"):
            solve_sat_lns_cegar(
                (0, 1, 2, 3),
                universe_size=2,
                frequency_cap=2,
                include_empty=True,
                max_changes=-1,
                max_rounds=20,
            )


if __name__ == "__main__":
    unittest.main()
