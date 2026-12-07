"""Business-logic facade used by the user interface.

The UI never talks to SQLite directly. It calls :class:`TrackerService`, which

1. validates input (required fields, ranges, dates),
2. performs the calculations (minutes, calories, goal progress), and
3. writes through the repositories, inside a transaction whenever a change
   touches more than one row or table.
"""
from __future__ import annotations

import dataclasses
from collections.abc import Callable
from datetime import date, datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import TypeVar

from . import analytics
from .calculations import compute_metrics
from .config import (
    BODY_WEIGHT_RANGE,
    CALORIES_PER_UNIT_RANGE,
    DEFAULT_MINUTES_PER_KM,
    DEFAULT_SECONDS_PER_REP,
    DEFAULT_WEIGHT_KG,
    DISTANCE_KM_RANGE,
    DURATION_MIN_RANGE,
    GOAL_TARGET_RANGES,
    MACRO_GRAMS_RANGE,
    MAX_DESCRIPTION_LENGTH,
    MAX_ENTRY_CALORIES,
    MAX_EXERCISE_NAME_LENGTH,
    MAX_MEAL_NAME_LENGTH,
    MAX_NOTES_LENGTH,
    MAX_SEARCH_TEXT_LENGTH,
    MEAL_CALORIES_RANGE,
    MET_RANGE,
    MINUTES_PER_KM_RANGE,
    REPS_RANGE,
    SECONDS_PER_REP_RANGE,
    SETS_RANGE,
)
from .db import Database
from .errors import DataIntegrityError, NotFoundError, ValidationError
from .models import (
    CalorieBasis,
    DailyTotals,
    DaySummary,
    Exercise,
    ExerciseEntry,
    ExerciseMetrics,
    ExerciseStat,
    Goal,
    GoalProgress,
    GoalType,
    MealEntry,
    MealType,
    SearchResult,
    TrackingType,
)
from .repositories import (
    DailyLogRepository,
    ExerciseEntryRepository,
    ExerciseRepository,
    GoalRepository,
    MealRepository,
    SearchRepository,
    SettingsRepository,
)
from .validation import check_date_order, check_log_date, check_range, optional_text, require_text

E = TypeVar("E", bound=Enum)

DEFAULT_WEIGHT_SETTING = "default_weight_kg"
WELCOME_SHOWN_SETTING = "welcome_shown"
# The welcome screen sets this when the user finishes or skips it (same key as before, so a
# database that already showed the old welcome message does not show the new one again).
ONBOARDING_DONE_SETTING = WELCOME_SHOWN_SETTING
THEME_SETTING = "theme_mode"
LAST_VIEW_SETTING = "last_view"
LAST_EXERCISE_SETTING = "last_exercise_id"
THEME_MODES = ("light", "dark")
# Interface preferences stored in app_settings. Only these keys can be written through
# ``set_preference``, so a typo can never create stray rows.
PREFERENCE_KEYS = (THEME_SETTING, LAST_VIEW_SETTING, LAST_EXERCISE_SETTING)
MAX_PREFERENCE_LENGTH = 60


def like_pattern(text: str) -> str:
    """Turn user text into a LIKE pattern that matches it literally ('!' escapes)."""
    escaped = text.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"


def _coerce_enum(enum_cls: type[E], value: object, field: str) -> E:
    if isinstance(value, enum_cls):
        return value
    try:
        return enum_cls(value)
    except ValueError:
        raise ValidationError(f"Please choose a valid {field.lower()}.", field=field) from None


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    return f"{count} {singular if count == 1 else (plural or singular + 's')}"


class TrackerService:
    """Single entry point for every feature of the application."""

    def __init__(self, db: Database, *, clock: Callable[[], datetime] | None = None) -> None:
        self.db = db
        self._clock = clock or datetime.now
        self._settings = SettingsRepository(db)
        self._exercises = ExerciseRepository(db)
        self._days = DailyLogRepository(db)
        self._entries = ExerciseEntryRepository(db)
        self._meals = MealRepository(db)
        self._goals = GoalRepository(db)
        self._search = SearchRepository(db)

    @classmethod
    def open(
        cls,
        path: str | Path,
        *,
        starter_exercises: bool = True,
        clock: Callable[[], datetime] | None = None,
    ) -> "TrackerService":
        """Open (or create) a database file and return a ready-to-use service.

        A brand-new database receives a starter exercise library so the app is
        useful immediately; users can edit or delete those exercises.
        """
        db = Database(path)
        try:
            is_new = db.initialize()
            service = cls(db, clock=clock)
            if is_new and starter_exercises:
                from .seed import add_starter_exercises

                add_starter_exercises(service)
        except Exception:
            db.close()
            raise
        return service

    # ------------------------------------------------------------------ basics
    @property
    def db_path(self) -> str:
        return self.db.path

    def close(self) -> None:
        self.db.close()

    def now(self) -> datetime:
        return self._clock()

    def today(self) -> date:
        return self._clock().date()

    def get_flag(self, key: str) -> bool:
        return self._settings.get(key) == "1"

    def set_flag(self, key: str, value: bool) -> None:
        self._settings.set(key, "1" if value else "0")

    def has_log_data(self) -> bool:
        return self._days.count() > 0

    # ------------------------------------------------------------------ interface preferences
    def get_preference(self, key: str, default: str | None = None) -> str | None:
        """A stored interface preference (theme, last screen, last exercise), or *default*."""
        return self._settings.get(key, default)

    def set_preference(self, key: str, value: str) -> None:
        if key not in PREFERENCE_KEYS:
            raise ValueError(f"Unknown preference: {key}")
        text = str(value).strip()
        if len(text) > MAX_PREFERENCE_LENGTH:
            raise ValidationError(f"The value for {key} is too long.")
        self._settings.set(key, text)

    def theme_mode(self) -> str:
        """``"light"`` or ``"dark"``; anything unexpected in the database falls back to light."""
        mode = self.get_preference(THEME_SETTING, "light")
        return mode if mode in THEME_MODES else "light"

    def set_theme_mode(self, mode: str) -> None:
        if mode not in THEME_MODES:
            raise ValidationError("Please choose Light or Dark.", field="Theme")
        self.set_preference(THEME_SETTING, mode)

    def needs_onboarding(self) -> bool:
        """True on the first start of a new diary: the welcome screen has not been finished
        and nothing has been logged yet."""
        return not self.get_flag(ONBOARDING_DONE_SETTING) and not self.has_log_data()

    def complete_onboarding(self) -> None:
        self.set_flag(ONBOARDING_DONE_SETTING, True)

    def last_exercise_id(self) -> int | None:
        """The exercise used in the most recent log entry, if it still exists."""
        raw = self.get_preference(LAST_EXERCISE_SETTING)
        try:
            exercise_id = int(raw) if raw else None
        except ValueError:
            return None
        if exercise_id is None or self._exercises.get(exercise_id) is None:
            return None
        return exercise_id

    def backup_database(self, destination: str | Path) -> Path:
        return self.db.backup_to(destination)

    # ------------------------------------------------------------------ body weight
    def default_weight(self) -> float:
        """Body weight used for calorie maths before any weight has been logged."""
        raw = self._settings.get(DEFAULT_WEIGHT_SETTING)
        try:
            value = float(raw) if raw is not None else DEFAULT_WEIGHT_KG
        except ValueError:
            return DEFAULT_WEIGHT_KG
        low, high = BODY_WEIGHT_RANGE
        return value if low <= value <= high else DEFAULT_WEIGHT_KG

    def set_default_weight(self, weight_kg: float) -> int:
        """Change the default weight. Returns the number of entries recalculated."""
        weight = float(check_range(float(weight_kg), "Default body weight (kg)", *BODY_WEIGHT_RANGE))
        with self.db.transaction():
            self._settings.set(DEFAULT_WEIGHT_SETTING, repr(weight))
            return self.recalculate_entries()

    def weight_for_date(self, log_date: date) -> float:
        """Latest logged weight on or before *log_date*, else the default weight."""
        logged = self._days.latest_weight(log_date)
        return logged if logged is not None else self.default_weight()

    def logged_weight(self, on_or_before: date) -> float | None:
        """Latest weight the user actually logged on or before a date (no default)."""
        return self._days.latest_weight(on_or_before)

    def latest_weight(self) -> float | None:
        return self.logged_weight(self.today())

    def set_body_weight(self, log_date: date, weight_kg: float | None) -> int:
        """Log (or clear, with ``None``) the body weight for a day.

        Calories of entries on or after that day are recalculated with the new
        weight. Returns the number of entries that changed.
        """
        log_date = check_log_date(log_date, self.today())
        if weight_kg is not None:
            weight_kg = float(check_range(float(weight_kg), "Body weight (kg)", *BODY_WEIGHT_RANGE))
        with self.db.transaction():
            if weight_kg is None:
                day_id = self._days.get_id(log_date)
                if day_id is None:
                    return 0
                self._days.set_weight(day_id, None)
                self._days.delete_if_empty(day_id)
            else:
                day_id = self._days.get_or_create(log_date)
                self._days.set_weight(day_id, weight_kg)
            return self.recalculate_entries(from_date=log_date)

    def weight_series(self, start: date, end: date) -> list[tuple[date, float]]:
        return self._days.weight_series(start, end)

    # ------------------------------------------------------------------ exercise library
    def list_exercises(self) -> list[Exercise]:
        return self._exercises.list_all()

    def list_exercises_with_usage(self) -> list[tuple[Exercise, int]]:
        return self._exercises.list_with_usage()

    def get_exercise(self, exercise_id: int) -> Exercise:
        exercise = self._exercises.get(exercise_id)
        if exercise is None:
            raise NotFoundError("That exercise no longer exists. It may have been deleted.")
        return exercise

    def exercise_usage(self, exercise_id: int) -> int:
        return self._exercises.usage_count(exercise_id)

    def save_exercise(self, exercise: Exercise) -> Exercise:
        """Create (``id is None``) or update an exercise definition."""
        clean = self._validate_exercise(exercise)
        duplicate = self._exercises.find_by_name(clean.name)
        if duplicate is not None and duplicate.id != clean.id:
            raise ValidationError(f"An exercise named '{duplicate.name}' already exists. Please choose another name.",
                                  field="Exercise name")
        with self.db.transaction():
            if clean.id is None:
                exercise_id = self._exercises.insert(clean)
            else:
                existing = self.get_exercise(clean.id)
                uses = self._exercises.usage_count(clean.id)
                if uses and existing.tracking_type is not clean.tracking_type:
                    raise ValidationError(
                        f"'{existing.name}' already has {_plural(uses, 'logged entry', 'logged entries')}, "
                        "so its tracking type cannot change. Create a new exercise instead.",
                        field="Tracking type",
                    )
                self._exercises.update(clean)
                exercise_id = clean.id
        return self.get_exercise(exercise_id)

    def _validate_exercise(self, exercise: Exercise) -> Exercise:
        name = require_text(exercise.name, "Exercise name", MAX_EXERCISE_NAME_LENGTH)
        tracking = _coerce_enum(TrackingType, exercise.tracking_type, "Tracking type")
        basis = _coerce_enum(CalorieBasis, exercise.calorie_basis, "Calorie basis")
        met_value: float | None = None
        per_unit: float | None = None
        if basis is CalorieBasis.MET:
            if exercise.met_value is None:
                raise ValidationError("MET value is required when calories are based on MET.", field="MET value")
            met_value = float(check_range(float(exercise.met_value), "MET value", *MET_RANGE))
        else:
            label = f"Calories per {tracking.unit}"
            if exercise.calories_per_unit is None:
                raise ValidationError(f"{label} is required.", field=label)
            per_unit = float(check_range(float(exercise.calories_per_unit), label, *CALORIES_PER_UNIT_RANGE))
        seconds_per_rep = (
            DEFAULT_SECONDS_PER_REP
            if exercise.seconds_per_rep is None
            else float(check_range(float(exercise.seconds_per_rep), "Seconds per rep", *SECONDS_PER_REP_RANGE))
        )
        minutes_per_km = (
            DEFAULT_MINUTES_PER_KM
            if exercise.minutes_per_km is None
            else float(check_range(float(exercise.minutes_per_km), "Minutes per km", *MINUTES_PER_KM_RANGE))
        )
        description = optional_text(exercise.description, "Description", MAX_DESCRIPTION_LENGTH)
        return Exercise(
            name=name,
            tracking_type=tracking,
            calorie_basis=basis,
            met_value=met_value,
            calories_per_unit=per_unit,
            seconds_per_rep=seconds_per_rep,
            minutes_per_km=minutes_per_km,
            description=description,
            id=exercise.id,
        )

    def delete_exercise(self, exercise_id: int) -> None:
        exercise = self.get_exercise(exercise_id)
        uses = self._exercises.usage_count(exercise_id)
        if uses:
            raise DataIntegrityError(
                f"'{exercise.name}' is used by {_plural(uses, 'logged entry', 'logged entries')}. "
                "Delete or change those entries first."
            )
        self._exercises.delete(exercise_id)

    # ------------------------------------------------------------------ exercise entries
    def _prepare_exercise(
        self,
        log_date: date,
        exercise_id: int | None,
        sets: int | None,
        reps: int | None,
        distance_km: float | None,
        duration_min: float | None,
    ) -> tuple[date, Exercise, int | None, int | None, float | None, ExerciseMetrics]:
        """Validate the inputs of an exercise entry and calculate its metrics."""
        log_date = check_log_date(log_date, self.today())
        if exercise_id is None:
            raise ValidationError("Please choose an exercise.", field="Exercise")
        exercise = self.get_exercise(exercise_id)
        tracking = exercise.tracking_type
        if tracking is TrackingType.REPS:
            if reps is None:
                raise ValidationError(f"Reps are required for '{exercise.name}'.", field="Reps")
            reps = int(check_range(reps, "Reps", *REPS_RANGE))
            sets = int(check_range(sets if sets is not None else 1, "Sets", *SETS_RANGE))
            distance_km = None
        elif tracking is TrackingType.DISTANCE:
            if distance_km is None:
                raise ValidationError(f"Distance (km) is required for '{exercise.name}'.", field="Distance (km)")
            distance_km = float(check_range(float(distance_km), "Distance (km)", *DISTANCE_KM_RANGE))
            sets = reps = None
        else:
            if duration_min is None:
                raise ValidationError(f"Duration (minutes) is required for '{exercise.name}'.",
                                      field="Duration (minutes)")
            sets = reps = None
            distance_km = None
        if duration_min is not None:
            duration_min = float(check_range(float(duration_min), "Duration (minutes)", *DURATION_MIN_RANGE))

        metrics = compute_metrics(
            exercise,
            weight_kg=self.weight_for_date(log_date),
            sets=sets,
            reps=reps,
            distance_km=distance_km,
            duration_min=duration_min,
        )
        if metrics.minutes > DURATION_MIN_RANGE[1]:
            raise ValidationError(
                f"The estimated duration ({metrics.minutes:,.0f} min) is longer than a whole day. "
                "Check the sets, reps or distance, or type the duration yourself.",
                field="Duration (minutes)",
            )
        if metrics.minutes < DURATION_MIN_RANGE[0]:
            raise ValidationError("The estimated duration is too short to log. Please type the duration yourself.",
                                  field="Duration (minutes)")
        if metrics.calories > MAX_ENTRY_CALORIES:
            raise ValidationError(
                f"The calculated calories ({metrics.calories:,.0f} kcal) are unrealistically high. "
                "Please check the values."
            )
        return log_date, exercise, sets, reps, distance_km, metrics

    def preview_exercise(
        self,
        log_date: date,
        exercise_id: int | None,
        *,
        sets: int | None = None,
        reps: int | None = None,
        distance_km: float | None = None,
        duration_min: float | None = None,
    ) -> ExerciseMetrics:
        """Calculate minutes and calories without saving (for the live preview)."""
        return self._prepare_exercise(log_date, exercise_id, sets, reps, distance_km, duration_min)[-1]

    def get_exercise_entry(self, entry_id: int) -> ExerciseEntry:
        entry = self._entries.get(entry_id)
        if entry is None:
            raise NotFoundError("That exercise entry no longer exists.")
        return entry

    def log_exercise(
        self,
        log_date: date,
        exercise_id: int | None,
        *,
        sets: int | None = None,
        reps: int | None = None,
        distance_km: float | None = None,
        duration_min: float | None = None,
        notes: str = "",
    ) -> ExerciseEntry:
        log_date, exercise, sets, reps, distance_km, metrics = self._prepare_exercise(
            log_date, exercise_id, sets, reps, distance_km, duration_min
        )
        notes = optional_text(notes, "Notes", MAX_NOTES_LENGTH)
        assert exercise.id is not None
        with self.db.transaction():
            day_id = self._days.get_or_create(log_date)
            entry_id = self._entries.insert(day_id, exercise.id, sets, reps, distance_km, metrics, notes)
            self._settings.set(LAST_EXERCISE_SETTING, str(exercise.id))
        return self.get_exercise_entry(entry_id)

    def update_exercise_entry(
        self,
        entry_id: int,
        log_date: date,
        exercise_id: int | None,
        *,
        sets: int | None = None,
        reps: int | None = None,
        distance_km: float | None = None,
        duration_min: float | None = None,
        notes: str = "",
    ) -> ExerciseEntry:
        old_day_id = self._entries.day_id_of(entry_id)
        if old_day_id is None:
            raise NotFoundError("That exercise entry no longer exists.")
        log_date, exercise, sets, reps, distance_km, metrics = self._prepare_exercise(
            log_date, exercise_id, sets, reps, distance_km, duration_min
        )
        notes = optional_text(notes, "Notes", MAX_NOTES_LENGTH)
        assert exercise.id is not None
        with self.db.transaction():
            day_id = self._days.get_or_create(log_date)
            self._entries.update(entry_id, day_id, exercise.id, sets, reps, distance_km, metrics, notes)
            if day_id != old_day_id:
                self._days.delete_if_empty(old_day_id)
        return self.get_exercise_entry(entry_id)

    def recent_exercise_entries(self, limit: int = 3) -> list[ExerciseEntry]:
        """The most recently logged exercise entries (latest day first, newest entry first)."""
        return self._entries.recent(max(1, min(int(limit), 50)))

    def delete_exercise_entry(self, entry_id: int) -> None:
        with self.db.transaction():
            day_id = self._entries.day_id_of(entry_id)
            if day_id is None:
                raise NotFoundError("That exercise entry no longer exists.")
            self._entries.delete(entry_id)
            self._days.delete_if_empty(day_id)

    def recalculate_entries(self, *, exercise_id: int | None = None, from_date: date | None = None) -> int:
        """Re-run the calorie maths for stored entries (after weight or MET changes).

        Durations the user typed are kept; estimated durations are re-estimated.
        Returns the number of entries whose values changed.
        """
        entries = self._entries.list_for_recalculation(exercise_id, from_date)
        cache: dict[int, Exercise] = {}
        changed = 0
        with self.db.transaction():
            for entry in entries:
                exercise = cache.get(entry.exercise_id)
                if exercise is None:
                    exercise = cache[entry.exercise_id] = self.get_exercise(entry.exercise_id)
                keep_duration = exercise.tracking_type is TrackingType.DURATION or not entry.duration_estimated
                metrics = compute_metrics(
                    exercise,
                    weight_kg=self.weight_for_date(entry.log_date),
                    sets=entry.sets,
                    reps=entry.reps,
                    distance_km=entry.distance_km,
                    duration_min=entry.duration_min if keep_duration else None,
                )
                if (
                    abs(metrics.calories - entry.calories_burned) > 0.05
                    or abs(metrics.minutes - entry.duration_min) > 0.005
                    or abs(metrics.weight_kg - entry.weight_kg_used) > 1e-6
                ):
                    self._entries.update_metrics(entry.id, metrics)
                    changed += 1
        return changed

    # ------------------------------------------------------------------ meals
    def _prepare_meal(
        self,
        log_date: date,
        name: str,
        meal_type: MealType | str,
        calories: float | None,
        protein_g: float | None,
        carbs_g: float | None,
        fat_g: float | None,
        notes: str,
    ) -> tuple[date, str, MealType, float, float | None, float | None, float | None, str]:
        log_date = check_log_date(log_date, self.today())
        name = require_text(name, "Meal name", MAX_MEAL_NAME_LENGTH)
        meal = _coerce_enum(MealType, meal_type, "Meal type")
        if calories is None:
            raise ValidationError("Calories are required.", field="Calories")
        calories = float(check_range(float(calories), "Calories", *MEAL_CALORIES_RANGE))
        protein, carbs, fat = (
            None if value is None else float(check_range(float(value), label, *MACRO_GRAMS_RANGE))
            for value, label in ((protein_g, "Protein (g)"), (carbs_g, "Carbs (g)"), (fat_g, "Fat (g)"))
        )
        notes = optional_text(notes, "Notes", MAX_NOTES_LENGTH)
        return log_date, name, meal, calories, protein, carbs, fat, notes

    def get_meal(self, meal_id: int) -> MealEntry:
        meal = self._meals.get(meal_id)
        if meal is None:
            raise NotFoundError("That meal entry no longer exists.")
        return meal

    def log_meal(
        self,
        log_date: date,
        name: str,
        meal_type: MealType | str,
        calories: float | None,
        *,
        protein_g: float | None = None,
        carbs_g: float | None = None,
        fat_g: float | None = None,
        notes: str = "",
    ) -> MealEntry:
        log_date, name, meal, calories, protein, carbs, fat, notes = self._prepare_meal(
            log_date, name, meal_type, calories, protein_g, carbs_g, fat_g, notes
        )
        with self.db.transaction():
            day_id = self._days.get_or_create(log_date)
            meal_id = self._meals.insert(day_id, name, meal, calories, protein, carbs, fat, notes)
        return self.get_meal(meal_id)

    def update_meal(
        self,
        meal_id: int,
        log_date: date,
        name: str,
        meal_type: MealType | str,
        calories: float | None,
        *,
        protein_g: float | None = None,
        carbs_g: float | None = None,
        fat_g: float | None = None,
        notes: str = "",
    ) -> MealEntry:
        old_day_id = self._meals.day_id_of(meal_id)
        if old_day_id is None:
            raise NotFoundError("That meal entry no longer exists.")
        log_date, name, meal, calories, protein, carbs, fat, notes = self._prepare_meal(
            log_date, name, meal_type, calories, protein_g, carbs_g, fat_g, notes
        )
        with self.db.transaction():
            day_id = self._days.get_or_create(log_date)
            self._meals.update(meal_id, day_id, name, meal, calories, protein, carbs, fat, notes)
            if day_id != old_day_id:
                self._days.delete_if_empty(old_day_id)
        return self.get_meal(meal_id)

    def delete_meal(self, meal_id: int) -> None:
        with self.db.transaction():
            day_id = self._meals.day_id_of(meal_id)
            if day_id is None:
                raise NotFoundError("That meal entry no longer exists.")
            self._meals.delete(meal_id)
            self._days.delete_if_empty(day_id)

    def list_meals(
        self,
        *,
        start: date | None = None,
        end: date | None = None,
        meal_type: MealType | str | None = None,
        text: str = "",
    ) -> list[MealEntry]:
        check_date_order(start, end)
        meal = None if meal_type is None else _coerce_enum(MealType, meal_type, "Meal type")
        text = (text or "").strip()
        if len(text) > MAX_SEARCH_TEXT_LENGTH:
            raise ValidationError(f"Search text must be at most {MAX_SEARCH_TEXT_LENGTH} characters.",
                                  field="Search text")
        return self._meals.list_filtered(start, end, meal, like_pattern(text) if text else None)

    def meal_templates(self) -> list[MealEntry]:
        """Latest entry of each distinct meal name, to auto-fill the meal form."""
        return self._meals.latest_by_name()

    # ------------------------------------------------------------------ days
    def get_day(self, log_date: date) -> DaySummary:
        details = self._days.get_details(log_date)
        return DaySummary(
            log_date=log_date,
            exercises=self._entries.list_for_date(log_date),
            meals=self._meals.list_for_date(log_date),
            weight_kg=None if details is None else details["weight_kg"],
            notes="" if details is None else details["notes"],
        )

    def set_day_notes(self, log_date: date, notes: str) -> None:
        log_date = check_log_date(log_date, self.today())
        notes = optional_text(notes, "Day notes", MAX_NOTES_LENGTH)
        with self.db.transaction():
            if notes:
                self._days.set_notes(self._days.get_or_create(log_date), notes)
            else:
                day_id = self._days.get_id(log_date)
                if day_id is not None:
                    self._days.set_notes(day_id, "")
                    self._days.delete_if_empty(day_id)

    def delete_day(self, log_date: date) -> tuple[int, int]:
        """Delete a day and everything logged on it. Returns (exercises, meals) removed."""
        with self.db.transaction():
            day_id = self._days.get_id(log_date)
            if day_id is None:
                raise NotFoundError(f"There are no records on {log_date.isoformat()}.")
            counts = self._days.entry_counts(day_id)
            self._days.delete(day_id)  # entries are removed by ON DELETE CASCADE
            # The day's weight may have been used for later entries.
            self.recalculate_entries(from_date=log_date)
        return counts

    def day_totals(self, start: date, end: date, *, fill_missing: bool = True) -> list[DailyTotals]:
        """Per-day totals from *start* to *end*; days without records are zero-filled."""
        rows = self._days.totals(start, end)
        if not fill_missing:
            return rows
        by_date = {row.log_date: row for row in rows}
        return [by_date.get(d) or DailyTotals(d) for d in analytics.date_range(start, end)]

    def month_markers(self, year: int, month: int) -> dict[date, DailyTotals]:
        """Days of a month that hold records (for marking the calendar)."""
        start, end = analytics.month_bounds(date(year, month, 1))
        return {row.log_date: row for row in self._days.totals(start, end) if row.has_records}

    def weekly_minutes(self, start: date, end: date) -> list[tuple[date, float]]:
        """Exercise minutes for every Monday-based week overlapping start..end."""
        first = analytics.week_start(start)
        last = analytics.week_start(end)
        totals = self.day_totals(first, last + timedelta(days=6))
        weeks: dict[date, float] = {}
        for day in totals:
            key = analytics.week_start(day.log_date)
            weeks[key] = weeks.get(key, 0.0) + day.minutes
        return sorted(weeks.items())

    def exercise_breakdown(self, start: date, end: date) -> list[ExerciseStat]:
        return self._entries.stats(start, end)

    def current_streak(self) -> int:
        today = self.today()
        dates = self._days.workout_dates(today - timedelta(days=400), today)
        return analytics.exercise_streak(dates, today)

    # ------------------------------------------------------------------ search
    def search(
        self,
        *,
        text: str = "",
        start: date | None = None,
        end: date | None = None,
        kind: str = "all",
        tracking_type: TrackingType | str | None = None,
        meal_type: MealType | str | None = None,
    ) -> list[SearchResult]:
        """Search exercise and meal entries by name/notes, date range and type.

        Choosing only an exercise type limits "all" results to exercises, and
        choosing only a meal type limits them to meals.
        """
        check_date_order(start, end)
        text = (text or "").strip()
        if len(text) > MAX_SEARCH_TEXT_LENGTH:
            raise ValidationError(f"Search text must be at most {MAX_SEARCH_TEXT_LENGTH} characters.",
                                  field="Search text")
        if kind not in ("all", "exercise", "meal"):
            raise ValidationError("Please choose what to search for.")
        tracking = None if tracking_type is None else _coerce_enum(TrackingType, tracking_type, "Exercise type")
        meal = None if meal_type is None else _coerce_enum(MealType, meal_type, "Meal type")
        include_exercises = kind in ("all", "exercise")
        include_meals = kind in ("all", "meal")
        if kind == "all" and tracking is not None and meal is None:
            include_meals = False
        if kind == "all" and meal is not None and tracking is None:
            include_exercises = False
        return self._search.search(
            pattern=like_pattern(text) if text else None,
            start=start,
            end=end,
            tracking_type=tracking,
            meal_type=meal,
            include_exercises=include_exercises,
            include_meals=include_meals,
        )

    # ------------------------------------------------------------------ goals
    def list_goals(self, *, active_only: bool = False) -> list[Goal]:
        return self._goals.list_goals(active_only)

    def get_goal(self, goal_id: int) -> Goal:
        goal = self._goals.get(goal_id)
        if goal is None:
            raise NotFoundError("That goal no longer exists.")
        return goal

    @staticmethod
    def check_goal_target(goal_type: GoalType, target_value: float | None) -> float:
        """Validate a goal target for its type (used by the form before asking any question)."""
        if target_value is None:
            raise ValidationError("Target value is required.", field="Target")
        low, high = GOAL_TARGET_RANGES[goal_type.value]
        return float(check_range(float(target_value), f"Target ({goal_type.unit})", low, high))

    def _validate_goal(
        self, goal_type: GoalType, target_value: float | None, start: date, end_date: date | None, notes: str
    ) -> tuple[float, date | None, str]:
        target = self.check_goal_target(goal_type, target_value)
        if end_date is not None and end_date < start:
            raise ValidationError("The deadline must be on or after the goal's start date.", field="Deadline")
        return target, end_date, optional_text(notes, "Notes", MAX_NOTES_LENGTH)

    def create_goal(
        self,
        goal_type: GoalType | str,
        target_value: float | None,
        *,
        end_date: date | None = None,
        notes: str = "",
        start_date: date | None = None,
    ) -> Goal:
        """Create a goal; any active goal of the same type is deactivated first."""
        kind = _coerce_enum(GoalType, goal_type, "Goal type")
        today = self.today()
        start = today if start_date is None else check_log_date(start_date, today, "Start date")
        if end_date is not None and end_date < today:
            raise ValidationError("The deadline cannot be in the past.", field="Deadline")
        target, end_date, notes = self._validate_goal(kind, target_value, start, end_date, notes)
        baseline = self.weight_for_date(start) if kind is GoalType.TARGET_WEIGHT else None
        goal = Goal(kind, target, start, end_date, baseline, True, notes)
        with self.db.transaction():
            self._goals.deactivate_type(kind)
            goal_id = self._goals.insert(goal)
        return self.get_goal(goal_id)

    def update_goal(
        self, goal_id: int, target_value: float | None, *, end_date: date | None = None, notes: str = ""
    ) -> Goal:
        goal = self.get_goal(goal_id)
        target, end_date, notes = self._validate_goal(goal.goal_type, target_value, goal.start_date, end_date, notes)
        self._goals.update(dataclasses.replace(goal, target_value=target, end_date=end_date, notes=notes))
        return self.get_goal(goal_id)

    def set_goal_active(self, goal_id: int, active: bool) -> Goal:
        goal = self.get_goal(goal_id)
        with self.db.transaction():
            if active:
                self._goals.deactivate_type(goal.goal_type)
            self._goals.set_active(goal_id, active)
        return self.get_goal(goal_id)

    def delete_goal(self, goal_id: int) -> None:
        if not self._goals.delete(goal_id):
            raise NotFoundError("That goal no longer exists.")

    def goal_context(self) -> analytics.GoalContext:
        now = self.now()
        today = now.date()
        week = self.day_totals(analytics.week_start(today), today)
        today_totals = week[-1]
        return analytics.GoalContext(
            today=today,
            day_fraction=analytics.active_day_fraction(now),
            burned_today=today_totals.burned,
            consumed_today=today_totals.consumed,
            week_minutes=sum(day.minutes for day in week),
            week_days_elapsed=today.weekday() + 1,
            current_weight=self._days.latest_weight(today),
        )

    def goal_progress(self) -> list[GoalProgress]:
        """Progress of every active goal right now."""
        context = self.goal_context()
        return [analytics.evaluate_goal(goal, context) for goal in self.list_goals(active_only=True)]
