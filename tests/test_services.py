"""Tests for the business-logic layer (CRUD, validation, recalculation, search, goals)."""
import unittest
from dataclasses import replace
from datetime import datetime, timedelta

from fitness_tracker.errors import DataIntegrityError, NotFoundError, ValidationError
from fitness_tracker.models import CalorieBasis, Exercise, GoalStatus, GoalType, MealType, TrackingType

from .helpers import TODAY, FixedClock, add_exercise, d, make_service


class ExerciseLibraryTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()

    def tearDown(self):
        self.service.close()

    def test_new_database_gets_starter_exercises(self):
        service = make_service(starter=True)
        self.assertGreaterEqual(len(service.list_exercises()), 10)
        service.close()

    def test_create_and_update(self):
        running = add_exercise(self.service, "Running")
        self.assertIsNotNone(running.id)
        updated = self.service.save_exercise(replace(running, met_value=10.5, description="Faster"))
        self.assertEqual(updated.met_value, 10.5)
        self.assertEqual(len(self.service.list_exercises()), 1)

    def test_duplicate_names_are_rejected_case_insensitively(self):
        add_exercise(self.service, "Running")
        with self.assertRaises(ValidationError):
            add_exercise(self.service, "  running ")

    def test_required_fields(self):
        with self.assertRaises(ValidationError):
            self.service.save_exercise(Exercise("", TrackingType.REPS, CalorieBasis.MET, met_value=3))
        with self.assertRaises(ValidationError):
            self.service.save_exercise(Exercise("Burpees", TrackingType.REPS, CalorieBasis.MET, met_value=None))
        with self.assertRaises(ValidationError):
            self.service.save_exercise(
                Exercise("Burpees", TrackingType.REPS, CalorieBasis.PER_UNIT, calories_per_unit=None)
            )

    def test_negative_and_absurd_met_values_are_rejected(self):
        for met in (-3.0, 0.0, 999.0):
            with self.subTest(met=met), self.assertRaises(ValidationError):
                self.service.save_exercise(Exercise("Burpees", TrackingType.REPS, CalorieBasis.MET, met_value=met))

    def test_unused_exercise_can_be_deleted(self):
        plank = add_exercise(self.service, "Plank")
        self.service.delete_exercise(plank.id)
        self.assertEqual(self.service.list_exercises(), [])

    def test_used_exercise_cannot_be_deleted(self):
        plank = add_exercise(self.service, "Plank")
        self.service.log_exercise(TODAY, plank.id, duration_min=3)
        with self.assertRaises(DataIntegrityError) as ctx:
            self.service.delete_exercise(plank.id)
        self.assertIn("1 logged entry", str(ctx.exception))

    def test_tracking_type_cannot_change_once_used(self):
        plank = add_exercise(self.service, "Plank")
        self.service.log_exercise(TODAY, plank.id, duration_min=3)
        with self.assertRaises(ValidationError):
            self.service.save_exercise(replace(plank, tracking_type=TrackingType.REPS))

    def test_deleting_a_missing_exercise(self):
        with self.assertRaises(NotFoundError):
            self.service.delete_exercise(12345)


class ExerciseLoggingTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()
        self.running = add_exercise(self.service, "Running")
        self.push_ups = add_exercise(self.service, "Push-ups")
        self.plank = add_exercise(self.service, "Plank")

    def tearDown(self):
        self.service.close()

    def test_log_reps_distance_and_duration(self):
        self.service.log_exercise(TODAY, self.push_ups.id, sets=4, reps=10)
        self.service.log_exercise(TODAY, self.running.id, distance_km=2.5)
        self.service.log_exercise(TODAY, self.plank.id, duration_min=3)
        day = self.service.get_day(TODAY)
        self.assertEqual(len(day.exercises), 3)
        self.assertAlmostEqual(day.total_minutes, 2 + 15 + 3)
        self.assertGreater(day.total_burned, 0)

    def test_default_weight_is_used_until_a_weight_is_logged(self):
        entry = self.service.log_exercise(TODAY, self.running.id, distance_km=5)
        self.assertEqual(entry.weight_kg_used, 70.0)

    def test_preview_matches_saved_entry(self):
        preview = self.service.preview_exercise(TODAY, self.running.id, distance_km=4)
        entry = self.service.log_exercise(TODAY, self.running.id, distance_km=4)
        self.assertEqual(preview.calories, entry.calories_burned)
        self.assertEqual(preview.minutes, entry.duration_min)

    def test_missing_required_amounts(self):
        with self.assertRaises(ValidationError):
            self.service.log_exercise(TODAY, self.push_ups.id, sets=3)
        with self.assertRaises(ValidationError):
            self.service.log_exercise(TODAY, self.running.id)
        with self.assertRaises(ValidationError):
            self.service.log_exercise(TODAY, self.plank.id)
        with self.assertRaises(ValidationError):
            self.service.log_exercise(TODAY, None, duration_min=5)

    def test_zero_and_negative_values_are_rejected(self):
        cases = [
            dict(exercise_id=self.push_ups.id, sets=3, reps=0),
            dict(exercise_id=self.push_ups.id, sets=0, reps=10),
            dict(exercise_id=self.running.id, distance_km=-2),
            dict(exercise_id=self.running.id, distance_km=0),
            dict(exercise_id=self.plank.id, duration_min=0),
            dict(exercise_id=self.plank.id, duration_min=-5),
        ]
        for case in cases:
            exercise_id = case.pop("exercise_id")
            with self.subTest(case=case), self.assertRaises(ValidationError):
                self.service.log_exercise(TODAY, exercise_id, **case)

    def test_very_large_numbers_are_rejected(self):
        with self.assertRaises(ValidationError):
            self.service.log_exercise(TODAY, self.push_ups.id, sets=100, reps=10_000)  # 833 hours
        with self.assertRaises(ValidationError):
            self.service.log_exercise(TODAY, self.running.id, distance_km=900)        # 90 hours
        with self.assertRaises(ValidationError):
            self.service.log_exercise(TODAY, self.plank.id, duration_min=10**9)

    def test_future_dates_are_rejected(self):
        with self.assertRaises(ValidationError):
            self.service.log_exercise(TODAY + timedelta(days=1), self.plank.id, duration_min=3)

    def test_unknown_exercise(self):
        with self.assertRaises(NotFoundError):
            self.service.log_exercise(TODAY, 9999, duration_min=3)

    def test_update_moves_entry_and_removes_the_empty_day(self):
        entry = self.service.log_exercise(d("2026-12-01"), self.plank.id, duration_min=3)
        self.service.update_exercise_entry(entry.id, d("2026-12-02"), self.plank.id, duration_min=4)
        markers = self.service.month_markers(2026, 12)
        self.assertNotIn(d("2026-12-01"), markers)
        self.assertEqual(markers[d("2026-12-02")].minutes, 4)

    def test_delete_entry_removes_the_empty_day(self):
        entry = self.service.log_exercise(TODAY, self.plank.id, duration_min=3)
        self.service.delete_exercise_entry(entry.id)
        self.assertFalse(self.service.has_log_data())
        with self.assertRaises(NotFoundError):
            self.service.delete_exercise_entry(entry.id)


class MealTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()

    def tearDown(self):
        self.service.close()

    def test_log_update_delete(self):
        meal = self.service.log_meal(TODAY, "Oatmeal", MealType.BREAKFAST, 350, protein_g=10, carbs_g=60, fat_g=6)
        self.assertEqual(self.service.get_day(TODAY).total_consumed, 350)
        updated = self.service.update_meal(meal.id, TODAY, "Oatmeal & honey", "breakfast", 420)
        self.assertEqual(updated.name, "Oatmeal & honey")
        self.assertIsNone(updated.protein_g)
        self.service.delete_meal(meal.id)
        self.assertEqual(self.service.get_day(TODAY).meals, [])

    def test_zero_calories_are_allowed(self):
        meal = self.service.log_meal(TODAY, "Black coffee", MealType.SNACK, 0)
        self.assertEqual(meal.calories, 0)

    def test_invalid_meals(self):
        with self.assertRaises(ValidationError):
            self.service.log_meal(TODAY, "", MealType.LUNCH, 500)
        with self.assertRaises(ValidationError):
            self.service.log_meal(TODAY, "Soup", MealType.LUNCH, -10)
        with self.assertRaises(ValidationError):
            self.service.log_meal(TODAY, "Soup", MealType.LUNCH, None)
        with self.assertRaises(ValidationError):
            self.service.log_meal(TODAY, "Soup", "brunch", 300)
        with self.assertRaises(ValidationError):
            self.service.log_meal(TODAY, "Soup", MealType.LUNCH, 300, protein_g=-1)
        with self.assertRaises(ValidationError):
            self.service.log_meal(TODAY, "Feast", MealType.DINNER, 1_000_000)

    def test_filtering_meals(self):
        self.service.log_meal(d("2026-12-01"), "Apple", MealType.SNACK, 95)
        self.service.log_meal(d("2026-12-02"), "100% juice", MealType.SNACK, 120)
        self.service.log_meal(d("2026-12-02"), "Pasta", MealType.DINNER, 700)
        self.assertEqual(len(self.service.list_meals(meal_type=MealType.SNACK)), 2)
        self.assertEqual(len(self.service.list_meals(start=d("2026-12-02"))), 2)
        # '%' is matched literally, not as a wildcard
        self.assertEqual([m.name for m in self.service.list_meals(text="100%")], ["100% juice"])
        self.assertEqual(len(self.service.list_meals(text="%")), 1)

    def test_meal_templates_remember_latest_values(self):
        self.service.log_meal(d("2026-12-01"), "Protein shake", MealType.SNACK, 200)
        self.service.log_meal(d("2026-12-02"), "protein shake", MealType.SNACK, 250)
        templates = self.service.meal_templates()
        self.assertEqual(len(templates), 1)
        self.assertEqual(templates[0].calories, 250)


class DayAndWeightTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()
        self.running = add_exercise(self.service, "Running")

    def tearDown(self):
        self.service.close()

    def test_daily_totals_and_net_calories(self):
        self.service.log_exercise(TODAY, self.running.id, distance_km=5)
        self.service.log_meal(TODAY, "Lunch", MealType.LUNCH, 800)
        day = self.service.get_day(TODAY)
        self.assertAlmostEqual(day.net_calories, 800 - day.total_burned)
        totals = self.service.day_totals(TODAY - timedelta(days=6), TODAY)
        self.assertEqual(len(totals), 7)
        self.assertEqual(totals[-1].consumed, 800)
        self.assertEqual(totals[0].consumed, 0)

    def test_delete_day_with_records_cascades(self):
        self.service.log_exercise(TODAY, self.running.id, distance_km=5)
        self.service.log_meal(TODAY, "Lunch", MealType.LUNCH, 800)
        self.service.log_meal(TODAY, "Dinner", MealType.DINNER, 600)
        self.assertEqual(self.service.delete_day(TODAY), (1, 2))
        self.assertFalse(self.service.get_day(TODAY).has_records)
        with self.assertRaises(NotFoundError):
            self.service.delete_day(TODAY)

    def test_logging_weight_recalculates_later_entries(self):
        entry = self.service.log_exercise(TODAY, self.running.id, distance_km=5)
        changed = self.service.set_body_weight(d("2026-12-01"), 90)
        self.assertEqual(changed, 1)
        recalculated = self.service.get_exercise_entry(entry.id)
        self.assertEqual(recalculated.weight_kg_used, 90)
        self.assertGreater(recalculated.calories_burned, entry.calories_burned)
        self.service.set_body_weight(d("2026-12-01"), None)
        self.assertEqual(self.service.get_exercise_entry(entry.id).calories_burned, entry.calories_burned)

    def test_invalid_body_weights(self):
        for weight in (-70, 0, 5, 1000):
            with self.subTest(weight=weight), self.assertRaises(ValidationError):
                self.service.set_body_weight(TODAY, weight)

    def test_default_weight_change_recalculates(self):
        entry = self.service.log_exercise(TODAY, self.running.id, distance_km=5)
        self.service.set_default_weight(80)
        self.assertEqual(self.service.get_exercise_entry(entry.id).weight_kg_used, 80)

    def test_changing_met_value_and_recalculating(self):
        entry = self.service.log_exercise(TODAY, self.running.id, distance_km=5)
        self.service.save_exercise(replace(self.running, met_value=self.running.met_value * 2))
        self.assertEqual(self.service.recalculate_entries(exercise_id=self.running.id), 1)
        self.assertAlmostEqual(self.service.get_exercise_entry(entry.id).calories_burned,
                               entry.calories_burned * 2, delta=0.2)

    def test_day_notes(self):
        self.service.set_day_notes(TODAY, "Rest day, sore legs")
        self.assertIn(TODAY, self.service.month_markers(2026, 12))
        self.service.set_day_notes(TODAY, "")
        self.assertFalse(self.service.has_log_data())

    def test_streak(self):
        for offset in range(3):
            self.service.log_exercise(TODAY - timedelta(days=offset), self.running.id, distance_km=3)
        self.assertEqual(self.service.current_streak(), 3)

    def test_weekly_minutes_groups_by_monday(self):
        self.service.log_exercise(d("2026-11-29"), self.running.id, distance_km=5)   # Sunday
        self.service.log_exercise(d("2026-11-30"), self.running.id, distance_km=5)   # Monday
        weeks = dict(self.service.weekly_minutes(d("2026-11-23"), TODAY))
        self.assertEqual(weeks[d("2026-11-23")], 30)
        self.assertEqual(weeks[d("2026-11-30")], 30)


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()
        running = add_exercise(self.service, "Running")
        push_ups = add_exercise(self.service, "Push-ups")
        self.service.log_exercise(d("2026-12-01"), running.id, distance_km=5, notes="park loop")
        self.service.log_exercise(d("2026-12-03"), push_ups.id, sets=3, reps=12)
        self.service.log_meal(d("2026-12-02"), "Running snack bar", MealType.SNACK, 200)
        self.service.log_meal(d("2026-12-03"), "Pasta", MealType.DINNER, 700)

    def tearDown(self):
        self.service.close()

    def test_text_matches_exercises_and_meals(self):
        names = {r.name for r in self.service.search(text="run")}
        self.assertEqual(names, {"Running", "Running snack bar"})

    def test_text_matches_notes(self):
        self.assertEqual(len(self.service.search(text="park")), 1)

    def test_date_range(self):
        results = self.service.search(start=d("2026-12-02"), end=d("2026-12-02"))
        self.assertEqual([r.name for r in results], ["Running snack bar"])

    def test_kind_and_type_filters(self):
        self.assertEqual(len(self.service.search(kind="meal")), 2)
        reps_only = self.service.search(tracking_type=TrackingType.REPS)
        self.assertEqual([r.name for r in reps_only], ["Push-ups"])
        dinner = self.service.search(meal_type="dinner")
        self.assertEqual([r.name for r in dinner], ["Pasta"])

    def test_results_are_newest_first(self):
        dates = [r.log_date for r in self.service.search()]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_sql_injection_is_treated_as_plain_text(self):
        self.assertEqual(self.service.search(text="'; DROP TABLE meal_entries; --"), [])
        self.assertEqual(len(self.service.search(kind="meal")), 2)

    def test_invalid_search_input(self):
        with self.assertRaises(ValidationError):
            self.service.search(start=d("2026-12-05"), end=d("2026-12-01"))
        with self.assertRaises(ValidationError):
            self.service.search(text="x" * 101)
        with self.assertRaises(ValidationError):
            self.service.search(kind="everything")


class GoalTests(unittest.TestCase):
    def setUp(self):
        self.clock = FixedClock(datetime(2026, 12, 5, 14, 0))
        self.service = make_service(clock=self.clock)
        self.running = add_exercise(self.service, "Running")

    def tearDown(self):
        self.service.close()

    def test_new_goal_replaces_the_active_goal_of_the_same_type(self):
        first = self.service.create_goal(GoalType.DAILY_BURN, 300)
        second = self.service.create_goal(GoalType.DAILY_BURN, 500)
        active = self.service.list_goals(active_only=True)
        self.assertEqual([g.id for g in active], [second.id])
        self.assertFalse(self.service.get_goal(first.id).is_active)
        self.service.set_goal_active(first.id, True)
        self.assertEqual([g.id for g in self.service.list_goals(active_only=True)], [first.id])

    def test_update_and_delete(self):
        goal = self.service.create_goal(GoalType.WEEKLY_MINUTES, 150)
        self.assertEqual(self.service.update_goal(goal.id, 200).target_value, 200)
        self.service.delete_goal(goal.id)
        self.assertEqual(self.service.list_goals(), [])
        with self.assertRaises(NotFoundError):
            self.service.delete_goal(goal.id)

    def test_invalid_goals(self):
        with self.assertRaises(ValidationError):
            self.service.create_goal(GoalType.DAILY_BURN, 0)
        with self.assertRaises(ValidationError):
            self.service.create_goal(GoalType.WEEKLY_MINUTES, 20_000)   # more minutes than a week has
        with self.assertRaises(ValidationError):
            self.service.create_goal(GoalType.TARGET_WEIGHT, 70, end_date=TODAY - timedelta(days=1))
        with self.assertRaises(ValidationError):
            self.service.create_goal("lose_everything", 1)

    def test_weight_goal_records_the_starting_weight(self):
        self.service.set_body_weight(TODAY, 82)
        goal = self.service.create_goal(GoalType.TARGET_WEIGHT, 75)
        self.assertEqual(goal.baseline_value, 82)

    def test_progress_statuses(self):
        self.service.create_goal(GoalType.DAILY_BURN, 300)
        self.service.create_goal(GoalType.DAILY_INTAKE, 2000)
        self.service.log_exercise(TODAY, self.running.id, distance_km=5)   # about 343 kcal
        self.service.log_meal(TODAY, "Big lunch", MealType.LUNCH, 2500)
        statuses = {p.goal.goal_type: p.status for p in self.service.goal_progress()}
        self.assertEqual(statuses[GoalType.DAILY_BURN], GoalStatus.ACHIEVED)
        self.assertEqual(statuses[GoalType.DAILY_INTAKE], GoalStatus.BEHIND)


if __name__ == "__main__":
    unittest.main()
