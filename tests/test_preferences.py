"""Tests for the interface preferences added with the UI redesign.

Theme, last section, last exercise and the onboarding flag are stored as
key/value rows in the existing ``app_settings`` table, so the database schema
does not change and older diaries open unchanged.
"""
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from fitness_tracker.errors import ValidationError
from fitness_tracker.services import (
    LAST_EXERCISE_SETTING,
    LAST_VIEW_SETTING,
    THEME_SETTING,
    TrackerService,
)

from .helpers import TODAY, FixedClock, add_exercise, make_service


class ThemePreferenceTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()

    def tearDown(self):
        self.service.close()

    def test_light_is_the_default(self):
        self.assertEqual(self.service.theme_mode(), "light")

    def test_dark_is_remembered(self):
        self.service.set_theme_mode("dark")
        self.assertEqual(self.service.theme_mode(), "dark")

    def test_unknown_theme_is_rejected_with_a_field_name(self):
        with self.assertRaises(ValidationError) as caught:
            self.service.set_theme_mode("neon")
        self.assertEqual(caught.exception.field, "Theme")
        self.assertEqual(self.service.theme_mode(), "light")

    def test_a_corrupt_stored_value_falls_back_to_light(self):
        self.service._settings.set(THEME_SETTING, "neon")
        self.assertEqual(self.service.theme_mode(), "light")


class GeneralPreferenceTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()

    def tearDown(self):
        self.service.close()

    def test_unknown_keys_are_refused(self):
        with self.assertRaises(ValueError):
            self.service.set_preference("default_weight_kg", "500")

    def test_overlong_values_are_refused(self):
        with self.assertRaises(ValidationError):
            self.service.set_preference(LAST_VIEW_SETTING, "x" * 200)

    def test_values_are_trimmed_and_read_back(self):
        self.service.set_preference(LAST_VIEW_SETTING, "  goals ")
        self.assertEqual(self.service.get_preference(LAST_VIEW_SETTING), "goals")
        self.assertEqual(self.service.get_preference("missing", "fallback"), "fallback")


class OnboardingTests(unittest.TestCase):
    def test_a_new_empty_diary_needs_onboarding(self):
        service = make_service(starter=True)
        self.assertTrue(service.needs_onboarding())
        service.complete_onboarding()
        self.assertFalse(service.needs_onboarding())
        service.close()

    def test_an_existing_diary_is_never_interrupted(self):
        # Diaries created before the welcome screen existed have data but no flag.
        service = make_service()
        running = add_exercise(service, "Running")
        service.log_exercise(TODAY, running.id, distance_km=5)
        self.assertFalse(service.needs_onboarding())
        service.close()


class LastExerciseTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()
        self.running = add_exercise(self.service, "Running")
        self.pushups = add_exercise(self.service, "Push-ups")

    def tearDown(self):
        self.service.close()

    def test_nothing_logged_yet(self):
        self.assertIsNone(self.service.last_exercise_id())

    def test_follows_the_latest_log(self):
        self.service.log_exercise(TODAY, self.running.id, distance_km=5)
        self.assertEqual(self.service.last_exercise_id(), self.running.id)
        self.service.log_exercise(TODAY, self.pushups.id, sets=3, reps=10)
        self.assertEqual(self.service.last_exercise_id(), self.pushups.id)

    def test_a_deleted_or_garbled_exercise_is_ignored(self):
        self.service.set_preference(LAST_EXERCISE_SETTING, "9999")
        self.assertIsNone(self.service.last_exercise_id())
        self.service.set_preference(LAST_EXERCISE_SETTING, "not a number")
        self.assertIsNone(self.service.last_exercise_id())


class RecentEntriesTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()
        running = add_exercise(self.service, "Running")
        pushups = add_exercise(self.service, "Push-ups")
        self.oldest = self.service.log_exercise(TODAY - timedelta(days=3), running.id, distance_km=4)
        self.middle = self.service.log_exercise(TODAY - timedelta(days=1), pushups.id, sets=2, reps=12)
        self.newest = self.service.log_exercise(TODAY, running.id, distance_km=6)
        # Logged later but for an earlier day: day order wins over insertion order.
        self.backfilled = self.service.log_exercise(TODAY - timedelta(days=2), running.id, distance_km=3)

    def tearDown(self):
        self.service.close()

    def test_latest_day_first(self):
        ids = [e.id for e in self.service.recent_exercise_entries(3)]
        self.assertEqual(ids, [self.newest.id, self.middle.id, self.backfilled.id])

    def test_limit_is_clamped(self):
        self.assertEqual(len(self.service.recent_exercise_entries(0)), 1)
        self.assertEqual(len(self.service.recent_exercise_entries(500)), 4)


class PersistenceTests(unittest.TestCase):
    def test_preferences_survive_reopening_and_reopening_changes_nothing_else(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "diary.db"
            service = TrackerService.open(path, clock=FixedClock())
            exercises = len(service.list_exercises())
            service.set_theme_mode("dark")
            service.set_preference(LAST_VIEW_SETTING, "calendar")
            service.complete_onboarding()
            service.close()

            for _ in range(2):  # opening twice must be harmless (idempotent start-up)
                service = TrackerService.open(path, clock=FixedClock())
                self.assertEqual(service.theme_mode(), "dark")
                self.assertEqual(service.get_preference(LAST_VIEW_SETTING), "calendar")
                self.assertFalse(service.needs_onboarding())
                self.assertEqual(len(service.list_exercises()), exercises)
                service.close()


if __name__ == "__main__":
    unittest.main()
