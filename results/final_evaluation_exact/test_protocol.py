"""Focused checks for the isolated exact evaluation."""
from importlib.util import find_spec
import unittest


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(find_spec("run_evaluation"), "The final exact-evaluation runner is missing.")
        import run_evaluation
        self.run = run_evaluation

    def test_case_inventory(self):
        cases = self.run.build_cases()
        self.assertEqual([sum(case.group == g for case in cases)
                          for g in ("frozen_reference", "environment", "detour_scan")], [6, 20, 10])
        self.assertEqual([case.facts.extra for case in cases if case.group == "detour_scan"],
                         [5, 10, 11, 20, 32, 40, 50, 60, 61, 70])

    def test_care_short_label_and_fixed_reroute_at_scan_boundaries(self):
        schedules = self.run.branch_schedules
        facts = self.run.Facts
        for extra, care, fixed in ((10, (None, 0), (None, 0)),
                                   (11, (None, 20), (None, 0)),
                                   (60, (None, 20), (None, 0)),
                                   (61, (20, None), (20, None))):
            with self.subTest(extra=extra):
                plans = schedules(facts(120, 120 + extra, 240), 0.7)
                self.assertEqual(self.run.timers(plans["CARE"][0].schedule), care)
                self.assertEqual(self.run.timers(plans["Fixed Recovery"][0].schedule), fixed)

    def test_arrival_on_deadline_and_reroute_wait_fallback(self):
        facts = self.run.Facts
        row = self.run.evaluate_case(facts(180, 230, 230), 0.7)[0]["Always Reroute"]
        self.assertEqual(row["unresolved_probability"], 0)
        self.assertEqual(row["expected_delay_s"], 50)
        rows, _ = self.run.evaluate_case(facts(180, 230, 229), 0.7)
        self.assertEqual(rows["Always Reroute"], rows["Always Wait"])
        self.assertEqual(rows["Always Wait"]["observations"], 0)
        self.assertEqual(rows["CARE"]["observations"], 1)


if __name__ == "__main__":
    unittest.main()
