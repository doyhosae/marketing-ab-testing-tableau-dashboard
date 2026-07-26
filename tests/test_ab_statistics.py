from __future__ import annotations

from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ab_statistics import (  # noqa: E402
    benjamini_hochberg,
    effect_from_counts,
    inference_eligible,
    rollout_recommendation,
    wilson_interval,
)


class StatisticalHelpersTest(unittest.TestCase):
    def test_supplied_experiment_effect(self) -> None:
        result = effect_from_counts(14423, 564577, 420, 23524)
        self.assertAlmostEqual(
            result.treatment_conversion_rate,
            0.025546559636683747,
            places=15,
        )
        self.assertAlmostEqual(
            result.control_conversion_rate,
            0.01785410644448223,
            places=15,
        )
        self.assertAlmostEqual(
            result.absolute_lift,
            0.007692453192201517,
            places=15,
        )
        self.assertLess(result.absolute_lift_ci_lower, result.absolute_lift)
        self.assertGreater(result.absolute_lift_ci_upper, result.absolute_lift)
        self.assertGreater(result.absolute_lift_ci_lower, 0)
        self.assertLess(result.p_value, 0.001)

    def test_wilson_interval_stays_bounded(self) -> None:
        self.assertEqual(wilson_interval(0, 100)[0], 0.0)
        self.assertEqual(wilson_interval(100, 100)[1], 1.0)

    def test_benjamini_hochberg_is_monotone(self) -> None:
        adjusted = benjamini_hochberg([0.01, 0.04, 0.03, None])
        self.assertAlmostEqual(adjusted[0], 0.03)
        self.assertAlmostEqual(adjusted[1], 0.04)
        self.assertAlmostEqual(adjusted[2], 0.04)
        self.assertIsNone(adjusted[3])

    def test_relative_lift_is_missing_when_control_has_no_conversion(self) -> None:
        result = effect_from_counts(1, 100, 0, 100)
        self.assertIsNone(result.risk_ratio)
        self.assertIsNone(result.relative_lift)

    def test_inference_thresholds_require_both_groups(self) -> None:
        stable = effect_from_counts(10, 1000, 8, 1000)
        sparse = effect_from_counts(10, 1000, 4, 1000)
        self.assertTrue(inference_eligible(stable, 100, 5))
        self.assertFalse(inference_eligible(sparse, 100, 5))

    def test_rollout_is_conditional_after_quality_pass(self) -> None:
        result = effect_from_counts(14423, 564577, 420, 23524)
        self.assertEqual(
            rollout_recommendation(result, quality_passed=True),
            "조건부 단계적 확대 권고",
        )
        self.assertIn(
            "판단 보류",
            rollout_recommendation(result, quality_passed=False),
        )


if __name__ == "__main__":
    unittest.main()
