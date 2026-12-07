"""Data-access layer: every SQL statement of the application lives in this module.

All statements are fixed strings with ``?`` or ``:name`` placeholders. User input
is only ever passed as a parameter and is never concatenated into SQL, which
prevents SQL injection. Optional filters use the ``(:value IS NULL OR ...)``
pattern so that even the search query is a single static statement.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from .db import Database
from .models import (
    CalorieBasis,
    DailyTotals,
    Exercise,
    ExerciseEntry,
    ExerciseMetrics,
    ExerciseStat,
    Goal,
    GoalType,
    MealEntry,
    MealType,
    SearchResult,
    TrackingType,
    describe_amount,
)


def _iso(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def _to_date(value: str) -> date:
    return date.fromisoformat(value)


# --- Row mappers ----------------------------------------------------------------
def _row_to_exercise(row: sqlite3.Row) -> Exercise:
    return Exercise(
        id=row["id"],
        name=row["name"],
        tracking_type=TrackingType(row["tracking_type"]),
        calorie_basis=CalorieBasis(row["calorie_basis"]),
        met_value=row["met_value"],
        calories_per_unit=row["calories_per_unit"],
        seconds_per_rep=row["seconds_per_rep"],
        minutes_per_km=row["minutes_per_km"],
        description=row["description"],
    )


def _row_to_entry(row: sqlite3.Row) -> ExerciseEntry:
    return ExerciseEntry(
        id=row["id"],
        log_date=_to_date(row["log_date"]),
        exercise_id=row["exercise_id"],
        exercise_name=row["exercise_name"],
        tracking_type=TrackingType(row["tracking_type"]),
        sets=row["sets"],
        reps=row["reps"],
        distance_km=row["distance_km"],
        duration_min=row["duration_min"],
        duration_estimated=bool(row["duration_estimated"]),
        calories_burned=row["calories_burned"],
        weight_kg_used=row["weight_kg_used"],
        notes=row["notes"],
    )


def _row_to_meal(row: sqlite3.Row) -> MealEntry:
    return MealEntry(
        id=row["id"],
        log_date=_to_date(row["log_date"]),
        name=row["name"],
        meal_type=MealType(row["meal_type"]),
        calories=row["calories"],
        protein_g=row["protein_g"],
        carbs_g=row["carbs_g"],
        fat_g=row["fat_g"],
        notes=row["notes"],
    )


def _row_to_goal(row: sqlite3.Row) -> Goal:
    return Goal(
        id=row["id"],
        goal_type=GoalType(row["goal_type"]),
        target_value=row["target_value"],
        baseline_value=row["baseline_value"],
        start_date=_to_date(row["start_date"]),
        end_date=_to_date(row["end_date"]) if row["end_date"] else None,
        is_active=bool(row["is_active"]),
        notes=row["notes"],
    )


def _row_to_totals(row: sqlite3.Row) -> DailyTotals:
    return DailyTotals(
        log_date=_to_date(row["log_date"]),
        workouts=row["workouts"],
        minutes=row["minutes"],
        burned=row["burned"],
        meals=row["meals"],
        consumed=row["consumed"],
        weight_kg=row["weight_kg"],
        has_notes=bool(row["has_notes"]),
    )


# --- Settings ---------------------------------------------------------------------
class SettingsRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, key: str, default: str | None = None) -> str | None:
        row = self._db.query_one("SELECT value FROM app_settings WHERE key = ?", (key,))
        return default if row is None else row["value"]

    def set(self, key: str, value: str) -> None:
        self._db.execute(
            """
            INSERT INTO app_settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )


# --- Exercise library -------------------------------------------------------------
class ExerciseRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def list_all(self) -> list[Exercise]:
        rows = self._db.query_all(
            """
            SELECT id, name, tracking_type, calorie_basis, met_value, calories_per_unit,
                   seconds_per_rep, minutes_per_km, description
            FROM exercises
            ORDER BY name COLLATE NOCASE
            """
        )
        return [_row_to_exercise(r) for r in rows]

    def list_with_usage(self) -> list[tuple[Exercise, int]]:
        rows = self._db.query_all(
            """
            SELECT e.id, e.name, e.tracking_type, e.calorie_basis, e.met_value, e.calories_per_unit,
                   e.seconds_per_rep, e.minutes_per_km, e.description, COUNT(x.id) AS uses
            FROM exercises e
            LEFT JOIN exercise_entries x ON x.exercise_id = e.id
            GROUP BY e.id
            ORDER BY e.name COLLATE NOCASE
            """
        )
        return [(_row_to_exercise(r), int(r["uses"])) for r in rows]

    def get(self, exercise_id: int) -> Exercise | None:
        row = self._db.query_one(
            """
            SELECT id, name, tracking_type, calorie_basis, met_value, calories_per_unit,
                   seconds_per_rep, minutes_per_km, description
            FROM exercises
            WHERE id = ?
            """,
            (exercise_id,),
        )
        return None if row is None else _row_to_exercise(row)

    def find_by_name(self, name: str) -> Exercise | None:
        row = self._db.query_one(
            """
            SELECT id, name, tracking_type, calorie_basis, met_value, calories_per_unit,
                   seconds_per_rep, minutes_per_km, description
            FROM exercises
            WHERE name = ? COLLATE NOCASE
            """,
            (name.strip(),),
        )
        return None if row is None else _row_to_exercise(row)

    def count(self) -> int:
        return int(self._db.scalar("SELECT COUNT(*) FROM exercises", default=0))

    def insert(self, exercise: Exercise) -> int:
        cursor = self._db.execute(
            """
            INSERT INTO exercises (name, tracking_type, calorie_basis, met_value, calories_per_unit,
                                   seconds_per_rep, minutes_per_km, description)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exercise.name,
                exercise.tracking_type.value,
                exercise.calorie_basis.value,
                exercise.met_value,
                exercise.calories_per_unit,
                exercise.seconds_per_rep,
                exercise.minutes_per_km,
                exercise.description,
            ),
        )
        return int(cursor.lastrowid)

    def update(self, exercise: Exercise) -> bool:
        cursor = self._db.execute(
            """
            UPDATE exercises
            SET name = ?, tracking_type = ?, calorie_basis = ?, met_value = ?, calories_per_unit = ?,
                seconds_per_rep = ?, minutes_per_km = ?, description = ?
            WHERE id = ?
            """,
            (
                exercise.name,
                exercise.tracking_type.value,
                exercise.calorie_basis.value,
                exercise.met_value,
                exercise.calories_per_unit,
                exercise.seconds_per_rep,
                exercise.minutes_per_km,
                exercise.description,
                exercise.id,
            ),
        )
        return cursor.rowcount > 0

    def delete(self, exercise_id: int) -> bool:
        cursor = self._db.execute("DELETE FROM exercises WHERE id = ?", (exercise_id,))
        return cursor.rowcount > 0

    def usage_count(self, exercise_id: int) -> int:
        return int(
            self._db.scalar("SELECT COUNT(*) FROM exercise_entries WHERE exercise_id = ?", (exercise_id,), 0)
        )


# --- Daily logs (one row per day) ---------------------------------------------------
class DailyLogRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get_id(self, log_date: date) -> int | None:
        value = self._db.scalar("SELECT id FROM daily_logs WHERE log_date = ?", (log_date.isoformat(),))
        return None if value is None else int(value)

    def get_or_create(self, log_date: date) -> int:
        self._db.execute(
            "INSERT INTO daily_logs (log_date) VALUES (?) ON CONFLICT(log_date) DO NOTHING",
            (log_date.isoformat(),),
        )
        day_id = self.get_id(log_date)
        assert day_id is not None
        return day_id

    def get_details(self, log_date: date) -> sqlite3.Row | None:
        return self._db.query_one(
            "SELECT id, weight_kg, notes FROM daily_logs WHERE log_date = ?", (log_date.isoformat(),)
        )

    def set_weight(self, day_id: int, weight_kg: float | None) -> None:
        self._db.execute("UPDATE daily_logs SET weight_kg = ? WHERE id = ?", (weight_kg, day_id))

    def set_notes(self, day_id: int, notes: str) -> None:
        self._db.execute("UPDATE daily_logs SET notes = ? WHERE id = ?", (notes, day_id))

    def latest_weight(self, on_or_before: date) -> float | None:
        value = self._db.scalar(
            """
            SELECT weight_kg FROM daily_logs
            WHERE weight_kg IS NOT NULL AND log_date <= ?
            ORDER BY log_date DESC
            LIMIT 1
            """,
            (on_or_before.isoformat(),),
        )
        return None if value is None else float(value)

    def weight_series(self, start: date, end: date) -> list[tuple[date, float]]:
        rows = self._db.query_all(
            """
            SELECT log_date, weight_kg FROM daily_logs
            WHERE weight_kg IS NOT NULL AND log_date BETWEEN ? AND ?
            ORDER BY log_date
            """,
            (start.isoformat(), end.isoformat()),
        )
        return [(_to_date(r["log_date"]), float(r["weight_kg"])) for r in rows]

    def totals(self, start: date, end: date) -> list[DailyTotals]:
        """Aggregated totals for every *logged* day between start and end (inclusive)."""
        rows = self._db.query_all(
            """
            SELECT d.log_date,
                   d.weight_kg,
                   d.notes <> '' AS has_notes,
                   COALESCE(x.workouts, 0) AS workouts,
                   COALESCE(x.minutes, 0)  AS minutes,
                   COALESCE(x.burned, 0)   AS burned,
                   COALESCE(m.meals, 0)    AS meals,
                   COALESCE(m.consumed, 0) AS consumed
            FROM daily_logs d
            LEFT JOIN (
                SELECT daily_log_id, COUNT(*) AS workouts, SUM(duration_min) AS minutes,
                       SUM(calories_burned) AS burned
                FROM exercise_entries
                GROUP BY daily_log_id
            ) x ON x.daily_log_id = d.id
            LEFT JOIN (
                SELECT daily_log_id, COUNT(*) AS meals, SUM(calories) AS consumed
                FROM meal_entries
                GROUP BY daily_log_id
            ) m ON m.daily_log_id = d.id
            WHERE d.log_date BETWEEN ? AND ?
            ORDER BY d.log_date
            """,
            (start.isoformat(), end.isoformat()),
        )
        return [_row_to_totals(r) for r in rows]

    def workout_dates(self, start: date, end: date) -> list[date]:
        rows = self._db.query_all(
            """
            SELECT DISTINCT d.log_date
            FROM daily_logs d
            JOIN exercise_entries x ON x.daily_log_id = d.id
            WHERE d.log_date BETWEEN ? AND ?
            ORDER BY d.log_date
            """,
            (start.isoformat(), end.isoformat()),
        )
        return [_to_date(r["log_date"]) for r in rows]

    def count(self) -> int:
        return int(self._db.scalar("SELECT COUNT(*) FROM daily_logs", default=0))

    def entry_counts(self, day_id: int) -> tuple[int, int]:
        row = self._db.query_one(
            """
            SELECT (SELECT COUNT(*) FROM exercise_entries WHERE daily_log_id = :id) AS workouts,
                   (SELECT COUNT(*) FROM meal_entries WHERE daily_log_id = :id) AS meals
            """,
            {"id": day_id},
        )
        assert row is not None
        return int(row["workouts"]), int(row["meals"])

    def delete(self, day_id: int) -> bool:
        cursor = self._db.execute("DELETE FROM daily_logs WHERE id = ?", (day_id,))
        return cursor.rowcount > 0

    def delete_if_empty(self, day_id: int) -> bool:
        """Remove a day row that no longer holds any record (keeps the calendar accurate)."""
        cursor = self._db.execute(
            """
            DELETE FROM daily_logs
            WHERE id = :id
              AND weight_kg IS NULL
              AND notes = ''
              AND NOT EXISTS (SELECT 1 FROM exercise_entries WHERE daily_log_id = :id)
              AND NOT EXISTS (SELECT 1 FROM meal_entries WHERE daily_log_id = :id)
            """,
            {"id": day_id},
        )
        return cursor.rowcount > 0


# --- Exercise entries ---------------------------------------------------------------
class ExerciseEntryRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, entry_id: int) -> ExerciseEntry | None:
        row = self._db.query_one(
            """
            SELECT x.id, d.log_date, x.exercise_id, e.name AS exercise_name, e.tracking_type,
                   x.sets, x.reps, x.distance_km, x.duration_min, x.duration_estimated,
                   x.calories_burned, x.weight_kg_used, x.notes
            FROM exercise_entries x
            JOIN daily_logs d ON d.id = x.daily_log_id
            JOIN exercises e ON e.id = x.exercise_id
            WHERE x.id = ?
            """,
            (entry_id,),
        )
        return None if row is None else _row_to_entry(row)

    def list_for_date(self, log_date: date) -> list[ExerciseEntry]:
        rows = self._db.query_all(
            """
            SELECT x.id, d.log_date, x.exercise_id, e.name AS exercise_name, e.tracking_type,
                   x.sets, x.reps, x.distance_km, x.duration_min, x.duration_estimated,
                   x.calories_burned, x.weight_kg_used, x.notes
            FROM exercise_entries x
            JOIN daily_logs d ON d.id = x.daily_log_id
            JOIN exercises e ON e.id = x.exercise_id
            WHERE d.log_date = ?
            ORDER BY x.id
            """,
            (log_date.isoformat(),),
        )
        return [_row_to_entry(r) for r in rows]

    def recent(self, limit: int) -> list[ExerciseEntry]:
        rows = self._db.query_all(
            """
            SELECT x.id, d.log_date, x.exercise_id, e.name AS exercise_name, e.tracking_type,
                   x.sets, x.reps, x.distance_km, x.duration_min, x.duration_estimated,
                   x.calories_burned, x.weight_kg_used, x.notes
            FROM exercise_entries x
            JOIN daily_logs d ON d.id = x.daily_log_id
            JOIN exercises e ON e.id = x.exercise_id
            ORDER BY d.log_date DESC, x.id DESC
            LIMIT ?
            """,
            (limit,),
        )
        return [_row_to_entry(r) for r in rows]

    def list_for_recalculation(self, exercise_id: int | None, from_date: date | None) -> list[ExerciseEntry]:
        rows = self._db.query_all(
            """
            SELECT x.id, d.log_date, x.exercise_id, e.name AS exercise_name, e.tracking_type,
                   x.sets, x.reps, x.distance_km, x.duration_min, x.duration_estimated,
                   x.calories_burned, x.weight_kg_used, x.notes
            FROM exercise_entries x
            JOIN daily_logs d ON d.id = x.daily_log_id
            JOIN exercises e ON e.id = x.exercise_id
            WHERE (:exercise_id IS NULL OR x.exercise_id = :exercise_id)
              AND (:from_date IS NULL OR d.log_date >= :from_date)
            ORDER BY d.log_date, x.id
            """,
            {"exercise_id": exercise_id, "from_date": _iso(from_date)},
        )
        return [_row_to_entry(r) for r in rows]

    def insert(
        self,
        day_id: int,
        exercise_id: int,
        sets: int | None,
        reps: int | None,
        distance_km: float | None,
        metrics: ExerciseMetrics,
        notes: str,
    ) -> int:
        cursor = self._db.execute(
            """
            INSERT INTO exercise_entries (daily_log_id, exercise_id, sets, reps, distance_km,
                                          duration_min, duration_estimated, calories_burned,
                                          weight_kg_used, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                day_id,
                exercise_id,
                sets,
                reps,
                distance_km,
                metrics.minutes,
                int(metrics.duration_estimated),
                metrics.calories,
                metrics.weight_kg,
                notes,
            ),
        )
        return int(cursor.lastrowid)

    def update(
        self,
        entry_id: int,
        day_id: int,
        exercise_id: int,
        sets: int | None,
        reps: int | None,
        distance_km: float | None,
        metrics: ExerciseMetrics,
        notes: str,
    ) -> bool:
        cursor = self._db.execute(
            """
            UPDATE exercise_entries
            SET daily_log_id = ?, exercise_id = ?, sets = ?, reps = ?, distance_km = ?,
                duration_min = ?, duration_estimated = ?, calories_burned = ?, weight_kg_used = ?,
                notes = ?
            WHERE id = ?
            """,
            (
                day_id,
                exercise_id,
                sets,
                reps,
                distance_km,
                metrics.minutes,
                int(metrics.duration_estimated),
                metrics.calories,
                metrics.weight_kg,
                notes,
                entry_id,
            ),
        )
        return cursor.rowcount > 0

    def update_metrics(self, entry_id: int, metrics: ExerciseMetrics) -> None:
        self._db.execute(
            """
            UPDATE exercise_entries
            SET duration_min = ?, duration_estimated = ?, calories_burned = ?, weight_kg_used = ?
            WHERE id = ?
            """,
            (metrics.minutes, int(metrics.duration_estimated), metrics.calories, metrics.weight_kg, entry_id),
        )

    def day_id_of(self, entry_id: int) -> int | None:
        value = self._db.scalar("SELECT daily_log_id FROM exercise_entries WHERE id = ?", (entry_id,))
        return None if value is None else int(value)

    def delete(self, entry_id: int) -> bool:
        cursor = self._db.execute("DELETE FROM exercise_entries WHERE id = ?", (entry_id,))
        return cursor.rowcount > 0

    def stats(self, start: date, end: date) -> list[ExerciseStat]:
        """Sessions, minutes and calories per exercise, most frequent first."""
        rows = self._db.query_all(
            """
            SELECT e.name, COUNT(*) AS sessions, SUM(x.duration_min) AS minutes,
                   SUM(x.calories_burned) AS calories
            FROM exercise_entries x
            JOIN daily_logs d ON d.id = x.daily_log_id
            JOIN exercises e ON e.id = x.exercise_id
            WHERE d.log_date BETWEEN ? AND ?
            GROUP BY e.id
            ORDER BY sessions DESC, minutes DESC, e.name COLLATE NOCASE
            """,
            (start.isoformat(), end.isoformat()),
        )
        return [ExerciseStat(r["name"], int(r["sessions"]), float(r["minutes"]), float(r["calories"])) for r in rows]


# --- Meal entries ---------------------------------------------------------------------
class MealRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, meal_id: int) -> MealEntry | None:
        row = self._db.query_one(
            """
            SELECT m.id, d.log_date, m.name, m.meal_type, m.calories, m.protein_g, m.carbs_g,
                   m.fat_g, m.notes
            FROM meal_entries m
            JOIN daily_logs d ON d.id = m.daily_log_id
            WHERE m.id = ?
            """,
            (meal_id,),
        )
        return None if row is None else _row_to_meal(row)

    def list_for_date(self, log_date: date) -> list[MealEntry]:
        rows = self._db.query_all(
            """
            SELECT m.id, d.log_date, m.name, m.meal_type, m.calories, m.protein_g, m.carbs_g,
                   m.fat_g, m.notes
            FROM meal_entries m
            JOIN daily_logs d ON d.id = m.daily_log_id
            WHERE d.log_date = ?
            ORDER BY CASE m.meal_type
                         WHEN 'breakfast' THEN 1 WHEN 'lunch' THEN 2
                         WHEN 'dinner' THEN 3 ELSE 4 END,
                     m.id
            """,
            (log_date.isoformat(),),
        )
        return [_row_to_meal(r) for r in rows]

    def list_filtered(
        self,
        start: date | None,
        end: date | None,
        meal_type: MealType | None,
        name_pattern: str | None,
    ) -> list[MealEntry]:
        rows = self._db.query_all(
            """
            SELECT m.id, d.log_date, m.name, m.meal_type, m.calories, m.protein_g, m.carbs_g,
                   m.fat_g, m.notes
            FROM meal_entries m
            JOIN daily_logs d ON d.id = m.daily_log_id
            WHERE (:start IS NULL OR d.log_date >= :start)
              AND (:end IS NULL OR d.log_date <= :end)
              AND (:meal_type IS NULL OR m.meal_type = :meal_type)
              AND (:pattern IS NULL OR m.name LIKE :pattern ESCAPE '!')
            ORDER BY d.log_date DESC,
                     CASE m.meal_type
                         WHEN 'breakfast' THEN 1 WHEN 'lunch' THEN 2
                         WHEN 'dinner' THEN 3 ELSE 4 END,
                     m.id
            """,
            {
                "start": _iso(start),
                "end": _iso(end),
                "meal_type": None if meal_type is None else meal_type.value,
                "pattern": name_pattern,
            },
        )
        return [_row_to_meal(r) for r in rows]

    def latest_by_name(self, limit: int = 200) -> list[MealEntry]:
        """Most recent entry of every distinct meal name (used to auto-fill the meal form)."""
        rows = self._db.query_all(
            """
            SELECT m.id, d.log_date, m.name, m.meal_type, m.calories, m.protein_g, m.carbs_g,
                   m.fat_g, m.notes
            FROM meal_entries m
            JOIN daily_logs d ON d.id = m.daily_log_id
            WHERE m.id IN (SELECT MAX(id) FROM meal_entries GROUP BY name COLLATE NOCASE)
            ORDER BY m.name COLLATE NOCASE
            LIMIT ?
            """,
            (limit,),
        )
        return [_row_to_meal(r) for r in rows]

    def insert(
        self,
        day_id: int,
        name: str,
        meal_type: MealType,
        calories: float,
        protein_g: float | None,
        carbs_g: float | None,
        fat_g: float | None,
        notes: str,
    ) -> int:
        cursor = self._db.execute(
            """
            INSERT INTO meal_entries (daily_log_id, name, meal_type, calories, protein_g, carbs_g,
                                      fat_g, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (day_id, name, meal_type.value, calories, protein_g, carbs_g, fat_g, notes),
        )
        return int(cursor.lastrowid)

    def update(
        self,
        meal_id: int,
        day_id: int,
        name: str,
        meal_type: MealType,
        calories: float,
        protein_g: float | None,
        carbs_g: float | None,
        fat_g: float | None,
        notes: str,
    ) -> bool:
        cursor = self._db.execute(
            """
            UPDATE meal_entries
            SET daily_log_id = ?, name = ?, meal_type = ?, calories = ?, protein_g = ?,
                carbs_g = ?, fat_g = ?, notes = ?
            WHERE id = ?
            """,
            (day_id, name, meal_type.value, calories, protein_g, carbs_g, fat_g, notes, meal_id),
        )
        return cursor.rowcount > 0

    def day_id_of(self, meal_id: int) -> int | None:
        value = self._db.scalar("SELECT daily_log_id FROM meal_entries WHERE id = ?", (meal_id,))
        return None if value is None else int(value)

    def delete(self, meal_id: int) -> bool:
        cursor = self._db.execute("DELETE FROM meal_entries WHERE id = ?", (meal_id,))
        return cursor.rowcount > 0


# --- Goals ------------------------------------------------------------------------------
class GoalRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def list_goals(self, active_only: bool) -> list[Goal]:
        rows = self._db.query_all(
            """
            SELECT id, goal_type, target_value, baseline_value, start_date, end_date, is_active, notes
            FROM goals
            WHERE (:active_only = 0 OR is_active = 1)
            ORDER BY is_active DESC,
                     CASE goal_type
                         WHEN 'daily_burn' THEN 1 WHEN 'weekly_minutes' THEN 2
                         WHEN 'daily_intake' THEN 3 ELSE 4 END,
                     id DESC
            """,
            {"active_only": int(active_only)},
        )
        return [_row_to_goal(r) for r in rows]

    def get(self, goal_id: int) -> Goal | None:
        row = self._db.query_one(
            """
            SELECT id, goal_type, target_value, baseline_value, start_date, end_date, is_active, notes
            FROM goals
            WHERE id = ?
            """,
            (goal_id,),
        )
        return None if row is None else _row_to_goal(row)

    def insert(self, goal: Goal) -> int:
        cursor = self._db.execute(
            """
            INSERT INTO goals (goal_type, target_value, baseline_value, start_date, end_date,
                               is_active, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                goal.goal_type.value,
                goal.target_value,
                goal.baseline_value,
                goal.start_date.isoformat(),
                _iso(goal.end_date),
                int(goal.is_active),
                goal.notes,
            ),
        )
        return int(cursor.lastrowid)

    def update(self, goal: Goal) -> bool:
        cursor = self._db.execute(
            """
            UPDATE goals
            SET target_value = ?, baseline_value = ?, end_date = ?, notes = ?
            WHERE id = ?
            """,
            (goal.target_value, goal.baseline_value, _iso(goal.end_date), goal.notes, goal.id),
        )
        return cursor.rowcount > 0

    def deactivate_type(self, goal_type: GoalType) -> None:
        self._db.execute(
            "UPDATE goals SET is_active = 0 WHERE goal_type = ? AND is_active = 1", (goal_type.value,)
        )

    def set_active(self, goal_id: int, active: bool) -> bool:
        cursor = self._db.execute("UPDATE goals SET is_active = ? WHERE id = ?", (int(active), goal_id))
        return cursor.rowcount > 0

    def delete(self, goal_id: int) -> bool:
        cursor = self._db.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
        return cursor.rowcount > 0


# --- Search -------------------------------------------------------------------------------
class SearchRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def search(
        self,
        *,
        pattern: str | None,
        start: date | None,
        end: date | None,
        tracking_type: TrackingType | None,
        meal_type: MealType | None,
        include_exercises: bool,
        include_meals: bool,
        limit: int = 2000,
    ) -> list[SearchResult]:
        rows = self._db.query_all(
            """
            SELECT 'exercise' AS kind, x.id AS record_id, d.log_date AS log_date, e.name AS name,
                   e.tracking_type AS category, x.sets AS sets, x.reps AS reps,
                   x.distance_km AS distance_km, x.duration_min AS minutes,
                   x.calories_burned AS calories, NULL AS protein_g, NULL AS carbs_g, NULL AS fat_g
            FROM exercise_entries x
            JOIN daily_logs d ON d.id = x.daily_log_id
            JOIN exercises e ON e.id = x.exercise_id
            WHERE :include_exercises = 1
              AND (:pattern IS NULL OR e.name LIKE :pattern ESCAPE '!' OR x.notes LIKE :pattern ESCAPE '!')
              AND (:start IS NULL OR d.log_date >= :start)
              AND (:end IS NULL OR d.log_date <= :end)
              AND (:tracking_type IS NULL OR e.tracking_type = :tracking_type)
            UNION ALL
            SELECT 'meal', m.id, d.log_date, m.name, m.meal_type, NULL, NULL, NULL, NULL,
                   m.calories, m.protein_g, m.carbs_g, m.fat_g
            FROM meal_entries m
            JOIN daily_logs d ON d.id = m.daily_log_id
            WHERE :include_meals = 1
              AND (:pattern IS NULL OR m.name LIKE :pattern ESCAPE '!' OR m.notes LIKE :pattern ESCAPE '!')
              AND (:start IS NULL OR d.log_date >= :start)
              AND (:end IS NULL OR d.log_date <= :end)
              AND (:meal_type IS NULL OR m.meal_type = :meal_type)
            ORDER BY log_date DESC, kind, name COLLATE NOCASE
            LIMIT :limit
            """,
            {
                "pattern": pattern,
                "start": _iso(start),
                "end": _iso(end),
                "tracking_type": None if tracking_type is None else tracking_type.value,
                "meal_type": None if meal_type is None else meal_type.value,
                "include_exercises": int(include_exercises),
                "include_meals": int(include_meals),
                "limit": limit,
            },
        )
        results: list[SearchResult] = []
        for r in rows:
            if r["kind"] == "exercise":
                tracking = TrackingType(r["category"])
                results.append(
                    SearchResult(
                        kind="exercise",
                        record_id=r["record_id"],
                        log_date=_to_date(r["log_date"]),
                        name=r["name"],
                        category=tracking.label,
                        detail=describe_amount(tracking, r["sets"], r["reps"], r["distance_km"], r["minutes"]),
                        minutes=r["minutes"],
                        calories=r["calories"],
                    )
                )
            else:
                meal = MealEntry(0, _to_date(r["log_date"]), r["name"], MealType(r["category"]), r["calories"],
                                 r["protein_g"], r["carbs_g"], r["fat_g"])
                results.append(
                    SearchResult(
                        kind="meal",
                        record_id=r["record_id"],
                        log_date=meal.log_date,
                        name=meal.name,
                        category=meal.meal_type.label,
                        detail=meal.macros_text,
                        minutes=None,
                        calories=meal.calories,
                    )
                )
        return results
