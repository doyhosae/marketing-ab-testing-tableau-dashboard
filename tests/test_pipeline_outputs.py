from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"


class PipelineOutputsTest(unittest.TestCase):
    def test_user_export_reconciles_to_source_snapshot(self) -> None:
        path = PROCESSED / "experiment_users.csv"
        users = 0
        user_ids: set[str] = set()
        group_users: Counter[str] = Counter()
        group_conversions: Counter[str] = Counter()
        with path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                users += 1
                user_ids.add(row["user_id"])
                group_users[row["variant"]] += 1
                group_conversions[row["variant"]] += int(
                    row["converted_flag"]
                )
        self.assertEqual(users, 588101)
        self.assertEqual(len(user_ids), users)
        self.assertEqual(group_users, {"ad": 564577, "psa": 23524})
        self.assertEqual(group_conversions, {"ad": 14423, "psa": 420})

    def test_overall_export_contains_decision_fields(self) -> None:
        path = PROCESSED / "experiment_overall.csv"
        with path.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["quality_status"], "PASS")
        self.assertEqual(
            row["rollout_recommendation"],
            "조건부 단계적 확대 권고",
        )
        self.assertAlmostEqual(float(row["absolute_lift"]), 0.0076924531922)
        self.assertGreater(float(row["absolute_lift_ci_lower"]), 0)

    def test_segment_export_has_expected_families(self) -> None:
        path = PROCESSED / "segment_effects.csv"
        with path.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        counts = Counter(row["segment_dimension"] for row in rows)
        self.assertEqual(
            counts,
            {
                "peak_day": 7,
                "peak_hour": 24,
                "hour_band": 4,
                "exposure_band": 6,
            },
        )
        self.assertTrue(
            all(row["adjusted_p_value"] != "" for row in rows)
        )

    def test_day_hour_export_is_complete_grid(self) -> None:
        path = PROCESSED / "day_hour_effects.csv"
        with path.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        cells = {
            (row["peak_exposure_day"], row["hour_band"])
            for row in rows
        }
        self.assertEqual(len(rows), 28)
        self.assertEqual(len(cells), 28)

    def test_no_critical_quality_failures(self) -> None:
        path = REPORTS / "quality_checks.csv"
        with path.open("r", encoding="utf-8", newline="") as handle:
            failures = [
                row
                for row in csv.DictReader(handle)
                if row["severity"] == "critical" and row["status"] == "FAIL"
            ]
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
