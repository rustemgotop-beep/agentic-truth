import json
import unittest
from pathlib import Path

import tests
from agents.tester.suite import FULL_CASES
from agents.tester.metrics import compute_evaluation_metrics
from scripts.check_review import cases
from scripts.complete_evaluation import select_remaining
from scripts.scorecard import summary


class ScorecardTests(unittest.TestCase):
    def test_partition(self):
        contrast = cases(FULL_CASES)
        self.assertEqual(len(contrast), 49)
        first, rest = select_remaining(FULL_CASES, contrast)
        self.assertEqual((len(first), len(rest)), (40, 60))
        self.assertCountEqual([c["id"] for c in first+rest], [c["id"] for c in FULL_CASES])
        with self.assertRaises(ValueError):
            select_remaining(FULL_CASES, contrast[1:])
        with self.assertRaises(ValueError):
            select_remaining(FULL_CASES, [*contrast, contrast[0]])

    def test_recorded_metrics(self):
        root = Path(__file__).resolve().parents[1] / "reports"
        def load(name):
            return json.loads((root / (name + ".json")).read_text())
        old, final = load("five-agents"), load("full-final")
        measured = load("review-final")
        first, rest = select_remaining(FULL_CASES, measured["results"])
        self.assertEqual(final["results"][:40], first)
        self.assertEqual([r["id"] for r in final["results"][40:]], [c["id"] for c in rest])
        for run in (old, final, measured):
            self.assertEqual(run["metrics"], compute_evaluation_metrics(run["results"]))
            for row in run["results"]:
                self.assertEqual(row["checks"]["verdict"], row["verdict"] == row["expected_verdict"])
        self.assertEqual((root / "five-agents.md").read_text(),
                         summary(final, load("baseline-ce24a5d"), old, measured))
