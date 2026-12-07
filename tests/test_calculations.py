import unittest

from fitness_tracker.calculations import compute_metrics, estimate_minutes, met_calories
from fitness_tracker.models import CalorieBasis, Exercise, TrackingType

RUNNING = Exercise("Running", TrackingType.DISTANCE, CalorieBasis.MET, met_value=9.8, minutes_per_km=6.0)
PUSH_UPS = Exercise("Push-ups", TrackingType.REPS, CalorieBasis.MET, met_value=3.8, seconds_per_rep=3.0)
PLANK = Exercise("Plank", TrackingType.DURATION, CalorieBasis.MET, met_value=3.8)
JACKS = Exercise("Jumping jacks", TrackingType.REPS, CalorieBasis.PER_UNIT, calories_per_unit=0.2,
                 seconds_per_rep=1.0)


class MetFormulaTests(unittest.TestCase):
    def test_met_formula(self):
        # calories = MET x kg x hours  ->  8 x 70 x 1 = 560
        self.assertAlmostEqual(met_calories(8.0, 70.0, 60.0), 560.0)
        self.assertAlmostEqual(met_calories(8.0, 70.0, 30.0), 280.0)

    def test_zero_minutes_burn_nothing(self):
        self.assertEqual(met_calories(9.8, 70.0, 0.0), 0.0)


class MetricsTests(unittest.TestCase):
    def test_run_2_5_km_estimates_minutes_from_pace(self):
        metrics = compute_metrics(RUNNING, weight_kg=70.0, distance_km=2.5)
        self.assertEqual(metrics.minutes, 15.0)
        self.assertTrue(metrics.duration_estimated)
        self.assertAlmostEqual(metrics.calories, round(9.8 * 70 * 0.25, 1))

    def test_10_push_ups_x_4_sets(self):
        metrics = compute_metrics(PUSH_UPS, weight_kg=70.0, sets=4, reps=10)
        self.assertEqual(metrics.minutes, 2.0)  # 40 reps x 3 s
        self.assertAlmostEqual(metrics.calories, 8.9)

    def test_plank_for_3_minutes(self):
        metrics = compute_metrics(PLANK, weight_kg=60.0, duration_min=3)
        self.assertEqual(metrics.minutes, 3.0)
        self.assertFalse(metrics.duration_estimated)
        self.assertAlmostEqual(metrics.calories, round(3.8 * 60 * 0.05, 1))

    def test_entered_duration_overrides_the_estimate(self):
        metrics = compute_metrics(RUNNING, weight_kg=70.0, distance_km=5, duration_min=25)
        self.assertEqual(metrics.minutes, 25.0)
        self.assertFalse(metrics.duration_estimated)

    def test_calories_per_unit_uses_total_reps(self):
        metrics = compute_metrics(JACKS, weight_kg=70.0, sets=3, reps=50)
        self.assertAlmostEqual(metrics.calories, 30.0)   # 150 reps x 0.2 kcal
        self.assertAlmostEqual(metrics.minutes, 2.5)     # 150 reps x 1 s

    def test_heavier_person_burns_more_with_met(self):
        light = compute_metrics(RUNNING, weight_kg=55.0, distance_km=5)
        heavy = compute_metrics(RUNNING, weight_kg=95.0, distance_km=5)
        self.assertGreater(heavy.calories, light.calories)

    def test_missing_sets_counts_as_one_set(self):
        self.assertEqual(estimate_minutes(PUSH_UPS, sets=None, reps=20, distance_km=None), 1.0)

    def test_duration_exercise_cannot_be_estimated(self):
        with self.assertRaises(ValueError):
            estimate_minutes(PLANK, sets=None, reps=None, distance_km=None)


if __name__ == "__main__":
    unittest.main()
