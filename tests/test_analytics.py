import unittest
from datetime import date, datetime

from fitness_tracker.analytics import (
    GoalContext,
    active_day_fraction,
    date_range,
    evaluate_goal,
    exercise_streak,
    month_bounds,
    shift_month,
    week_start,
)
from fitness_tracker.models import Goal, GoalStatus, GoalType

TODAY = date(2026, 12, 5)  # a Saturday


def context(**overrides) -> GoalContext:
    values = dict(today=TODAY, day_fraction=0.5, burned_today=0.0, consumed_today=0.0, week_minutes=0.0,
                  week_days_elapsed=6, current_weight=None)
    values.update(overrides)
    return GoalContext(**values)


class DateHelperTests(unittest.TestCase):
    def test_week_starts_on_monday(self):
        self.assertEqual(week_start(TODAY), date(2026, 11, 30))
        self.assertEqual(week_start(date(2026, 11, 30)), date(2026, 11, 30))

    def test_month_bounds_including_leap_year(self):
        self.assertEqual(month_bounds(date(2024, 2, 10)), (date(2024, 2, 1), date(2024, 2, 29)))
        self.assertEqual(month_bounds(TODAY), (date(2026, 12, 1), date(2026, 12, 31)))

    def test_shift_month_across_years(self):
        self.assertEqual(shift_month(date(2026, 1, 31), -1), date(2025, 12, 1))
        self.assertEqual(shift_month(date(2026, 12, 5), 1), date(2027, 1, 1))

    def test_date_range(self):
        self.assertEqual(len(date_range(date(2026, 12, 1), date(2026, 12, 7))), 7)
        self.assertEqual(date_range(date(2026, 12, 2), date(2026, 12, 1)), [])

    def test_active_day_fraction(self):
        self.assertEqual(active_day_fraction(datetime(2026, 12, 5, 5, 0)), 0.0)
        self.assertEqual(active_day_fraction(datetime(2026, 12, 5, 14, 0)), 0.5)
        self.assertEqual(active_day_fraction(datetime(2026, 12, 5, 23, 0)), 1.0)


class StreakTests(unittest.TestCase):
    def test_streak_counts_back_from_today(self):
        days = [date(2026, 12, 3), date(2026, 12, 4), date(2026, 12, 5)]
        self.assertEqual(exercise_streak(days, TODAY), 3)

    def test_streak_survives_until_today_ends(self):
        self.assertEqual(exercise_streak([date(2026, 12, 3), date(2026, 12, 4)], TODAY), 2)

    def test_gap_breaks_the_streak(self):
        self.assertEqual(exercise_streak([date(2026, 12, 1), date(2026, 12, 2)], TODAY), 0)


class GoalEvaluationTests(unittest.TestCase):
    def test_daily_burn_achieved_on_track_and_behind(self):
        goal = Goal(GoalType.DAILY_BURN, 400, TODAY)
        self.assertEqual(evaluate_goal(goal, context(burned_today=450)).status, GoalStatus.ACHIEVED)
        self.assertEqual(evaluate_goal(goal, context(burned_today=250, day_fraction=0.5)).status,
                         GoalStatus.ON_TRACK)
        self.assertEqual(evaluate_goal(goal, context(burned_today=100, day_fraction=0.5)).status, GoalStatus.BEHIND)

    def test_progress_fraction_is_capped(self):
        goal = Goal(GoalType.DAILY_BURN, 100, TODAY)
        self.assertEqual(evaluate_goal(goal, context(burned_today=500)).fraction, 1.0)

    def test_weekly_minutes_uses_expected_progress(self):
        goal = Goal(GoalType.WEEKLY_MINUTES, 140, TODAY)
        # day 3 of 7 -> 60 minutes expected
        self.assertEqual(evaluate_goal(goal, context(week_minutes=60, week_days_elapsed=3)).status,
                         GoalStatus.ON_TRACK)
        self.assertEqual(evaluate_goal(goal, context(week_minutes=30, week_days_elapsed=3)).status,
                         GoalStatus.BEHIND)
        self.assertEqual(evaluate_goal(goal, context(week_minutes=140)).status, GoalStatus.ACHIEVED)

    def test_intake_limit(self):
        goal = Goal(GoalType.DAILY_INTAKE, 2000, TODAY)
        self.assertEqual(evaluate_goal(goal, context(consumed_today=1500)).status, GoalStatus.ON_TRACK)
        over = evaluate_goal(goal, context(consumed_today=2300))
        self.assertEqual(over.status, GoalStatus.BEHIND)
        self.assertIn("over", over.detail)

    def test_weight_goal_without_data(self):
        goal = Goal(GoalType.TARGET_WEIGHT, 70, TODAY, baseline_value=80)
        self.assertEqual(evaluate_goal(goal, context()).status, GoalStatus.NO_DATA)

    def test_weight_loss_progress(self):
        goal = Goal(GoalType.TARGET_WEIGHT, 70, date(2026, 11, 1), baseline_value=80)
        progress = evaluate_goal(goal, context(current_weight=75))
        self.assertEqual(progress.status, GoalStatus.ON_TRACK)
        self.assertAlmostEqual(progress.fraction, 0.5)
        self.assertEqual(evaluate_goal(goal, context(current_weight=69.5)).status, GoalStatus.ACHIEVED)
        self.assertEqual(evaluate_goal(goal, context(current_weight=81)).status, GoalStatus.BEHIND)

    def test_weight_gain_goal(self):
        goal = Goal(GoalType.TARGET_WEIGHT, 65, TODAY, baseline_value=60)
        self.assertEqual(evaluate_goal(goal, context(current_weight=66)).status, GoalStatus.ACHIEVED)

    def test_weight_goal_with_deadline(self):
        goal = Goal(GoalType.TARGET_WEIGHT, 70, date(2026, 11, 5), end_date=date(2027, 1, 4), baseline_value=80)
        # 30 of 60 days elapsed -> 50 % expected
        self.assertEqual(evaluate_goal(goal, context(current_weight=74)).status, GoalStatus.ON_TRACK)
        self.assertEqual(evaluate_goal(goal, context(current_weight=78)).status, GoalStatus.BEHIND)
        late = context(today=date(2027, 1, 10), current_weight=71)
        self.assertEqual(evaluate_goal(goal, late).status, GoalStatus.BEHIND)

    def test_maintain_weight_goal(self):
        goal = Goal(GoalType.TARGET_WEIGHT, 70, TODAY, baseline_value=70)
        self.assertEqual(evaluate_goal(goal, context(current_weight=70.4)).status, GoalStatus.ACHIEVED)
        self.assertEqual(evaluate_goal(goal, context(current_weight=72)).status, GoalStatus.BEHIND)


if __name__ == "__main__":
    unittest.main()
