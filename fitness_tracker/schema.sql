-- Health & Fitness Tracker - SQLite schema (version 1)
--
-- Run automatically on every launch by fitness_tracker/db.py. Every statement is
-- idempotent (IF NOT EXISTS), so it is safe to run against an existing database.
--
-- Entity overview
--   exercises         1 ---< exercise_entries >--- 1  daily_logs
--   daily_logs        1 ---< meal_entries
--   goals             (independent; one ACTIVE goal per goal_type)
--   app_settings      (key/value profile settings, e.g. default body weight)
--
-- Dates are stored as ISO-8601 text (YYYY-MM-DD), which sorts correctly.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- The user's custom exercise library.
CREATE TABLE IF NOT EXISTS exercises (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT    NOT NULL COLLATE NOCASE UNIQUE
                              CHECK (length(trim(name)) BETWEEN 1 AND 60),
    tracking_type     TEXT    NOT NULL
                              CHECK (tracking_type IN ('reps', 'distance', 'duration')),
    calorie_basis     TEXT    NOT NULL
                              CHECK (calorie_basis IN ('met', 'per_unit')),
    met_value         REAL    CHECK (met_value IS NULL OR (met_value > 0 AND met_value <= 30)),
    calories_per_unit REAL    CHECK (calories_per_unit IS NULL OR (calories_per_unit > 0 AND calories_per_unit <= 1000)),
    seconds_per_rep   REAL    NOT NULL DEFAULT 3.0 CHECK (seconds_per_rep > 0),
    minutes_per_km    REAL    NOT NULL DEFAULT 6.0 CHECK (minutes_per_km > 0),
    description       TEXT    NOT NULL DEFAULT '',
    created_at        TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (calorie_basis <> 'met' OR met_value IS NOT NULL),
    CHECK (calorie_basis <> 'per_unit' OR calories_per_unit IS NOT NULL)
);

-- One row per calendar day that has any record (entries, weight or notes).
CREATE TABLE IF NOT EXISTS daily_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    log_date   TEXT NOT NULL UNIQUE CHECK (date(log_date) IS log_date),
    weight_kg  REAL CHECK (weight_kg IS NULL OR (weight_kg >= 20 AND weight_kg <= 500)),
    notes      TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Exercises performed on a day. Minutes and calories are calculated when the
-- entry is saved; weight_kg_used records the body weight used in the formula.
CREATE TABLE IF NOT EXISTS exercise_entries (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    daily_log_id       INTEGER NOT NULL REFERENCES daily_logs(id) ON DELETE CASCADE,
    exercise_id        INTEGER NOT NULL REFERENCES exercises(id) ON DELETE RESTRICT,
    sets               INTEGER CHECK (sets IS NULL OR sets > 0),
    reps               INTEGER CHECK (reps IS NULL OR reps > 0),
    distance_km        REAL    CHECK (distance_km IS NULL OR distance_km > 0),
    duration_min       REAL    NOT NULL CHECK (duration_min > 0),
    duration_estimated INTEGER NOT NULL DEFAULT 0 CHECK (duration_estimated IN (0, 1)),
    calories_burned    REAL    NOT NULL CHECK (calories_burned >= 0),
    weight_kg_used     REAL    NOT NULL CHECK (weight_kg_used > 0),
    notes              TEXT    NOT NULL DEFAULT '',
    created_at         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Meals eaten on a day.
CREATE TABLE IF NOT EXISTS meal_entries (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    daily_log_id INTEGER NOT NULL REFERENCES daily_logs(id) ON DELETE CASCADE,
    name         TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 80),
    meal_type    TEXT NOT NULL CHECK (meal_type IN ('breakfast', 'lunch', 'dinner', 'snack')),
    calories     REAL NOT NULL CHECK (calories >= 0),
    protein_g    REAL CHECK (protein_g IS NULL OR protein_g >= 0),
    carbs_g      REAL CHECK (carbs_g IS NULL OR carbs_g >= 0),
    fat_g        REAL CHECK (fat_g IS NULL OR fat_g >= 0),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Goals. baseline_value stores the starting body weight of a weight goal.
CREATE TABLE IF NOT EXISTS goals (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_type      TEXT NOT NULL
                   CHECK (goal_type IN ('daily_burn', 'weekly_minutes', 'target_weight', 'daily_intake')),
    target_value   REAL NOT NULL CHECK (target_value > 0),
    baseline_value REAL,
    start_date     TEXT NOT NULL CHECK (date(start_date) IS start_date),
    end_date       TEXT CHECK (end_date IS NULL OR (date(end_date) IS end_date AND end_date >= start_date)),
    is_active      INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    notes          TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS ix_exercise_entries_daily_log ON exercise_entries(daily_log_id);
CREATE INDEX IF NOT EXISTS ix_exercise_entries_exercise  ON exercise_entries(exercise_id);
CREATE INDEX IF NOT EXISTS ix_meal_entries_daily_log     ON meal_entries(daily_log_id);
CREATE INDEX IF NOT EXISTS ix_meal_entries_name          ON meal_entries(name COLLATE NOCASE);

-- Enforces "only one active goal per type" inside the database itself.
CREATE UNIQUE INDEX IF NOT EXISTS ux_goals_one_active_per_type
    ON goals(goal_type) WHERE is_active = 1;

PRAGMA user_version = 1;
