from importlib.util import find_spec
import unittest


class SavedValidationTests(unittest.TestCase):
    def test_response_levels_scale_continuous_bounds_before_discretizing(self):
        self.assertIsNotNone(find_spec("run_caregiver_sensitivity"), "Caregiver protocol runner is missing.")
        from run_caregiver_sensitivity import response_distribution
        from wheelchair_navigation.policy_d import RESPONSE_PRIOR
        self.assertEqual(response_distribution(1.0), RESPONSE_PRIOR)
        self.assertEqual(len(response_distribution(.5)), 136)
        self.assertEqual(len(response_distribution(1.5)), 406)
        self.assertGreater(response_distribution(.5)[4], 0)
        self.assertEqual(response_distribution(1.5)[11], 0)

    def test_ties_stay_on_frontier_and_oracle_is_excluded(self):
        self.assertIsNotNone(find_spec("validate_saved"), "Saved-evidence audit is missing.")
        from validate_saved import frontier
        rows = {"CARE": (5, .2, .02, 1), "Twin": (5, .2, .02, 1),
                "Slower": (6, .2, .02, 1), "Free": (5, .2, .02, 0),
                "Category Oracle": (1, 0, 0, 0)}
        self.assertEqual(frontier(rows, 3), {"CARE": [], "Twin": [], "Slower": ["CARE", "Twin", "Free"], "Free": []})
        self.assertEqual(frontier(rows, 4),
                         {"CARE": ["Free"], "Twin": ["Free"], "Slower": ["CARE", "Twin", "Free"], "Free": []})


if __name__ == "__main__":
    unittest.main()
