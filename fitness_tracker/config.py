"""Application-wide configuration: file locations, defaults and validation limits.

Everything a developer may want to tweak lives here, so the rest of the code
base contains no "magic numbers".
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

# --- File locations -----------------------------------------------------------
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent
SCHEMA_PATH = PACKAGE_DIR / "schema.sql"
DATA_DIR = PROJECT_ROOT / "data"
EXPORT_DIR = PROJECT_ROOT / "exports"
LOG_DIR = PROJECT_ROOT / "logs"

DB_PATH_ENV_VAR = "FITNESS_TRACKER_DB"


def default_db_path() -> Path:
    """Return the database file to use.

    The default is ``data/fitness_tracker.db`` inside the project folder. Set the
    ``FITNESS_TRACKER_DB`` environment variable to use a different file.
    """
    override = os.environ.get(DB_PATH_ENV_VAR, "").strip()
    return Path(override).expanduser() if override else DATA_DIR / "fitness_tracker.db"


# --- Body and exercise defaults -----------------------------------------------
DEFAULT_WEIGHT_KG = 70.0          # used until the user logs a body weight
DEFAULT_SECONDS_PER_REP = 3.0     # to estimate minutes for rep-based exercises
DEFAULT_MINUTES_PER_KM = 6.0      # to estimate minutes for distance exercises

# --- Validation limits (all inclusive) ----------------------------------------
SETS_RANGE = (1, 100)
REPS_RANGE = (1, 10_000)
DISTANCE_KM_RANGE = (0.01, 1_000.0)
DURATION_MIN_RANGE = (0.01, 1_440.0)         # at most one full day
MET_RANGE = (0.5, 30.0)
CALORIES_PER_UNIT_RANGE = (0.001, 1_000.0)
SECONDS_PER_REP_RANGE = (0.5, 600.0)
MINUTES_PER_KM_RANGE = (0.5, 60.0)
BODY_WEIGHT_RANGE = (20.0, 500.0)
MEAL_CALORIES_RANGE = (0.0, 10_000.0)        # 0 kcal is valid (water, black coffee)
MACRO_GRAMS_RANGE = (0.0, 2_000.0)
MAX_ENTRY_CALORIES = 20_000.0                # sanity limit for one exercise entry
GOAL_TARGET_RANGES = {
    "daily_burn": (1.0, 10_000.0),
    "weekly_minutes": (1.0, 10_080.0),
    "target_weight": BODY_WEIGHT_RANGE,
    "daily_intake": (1.0, 20_000.0),
}
EARLIEST_DATE = date(2000, 1, 1)
MAX_SEARCH_TEXT_LENGTH = 100

MAX_EXERCISE_NAME_LENGTH = 60
MAX_MEAL_NAME_LENGTH = 80
MAX_NOTES_LENGTH = 500
MAX_DESCRIPTION_LENGTH = 300

# --- Goal evaluation ----------------------------------------------------------
# Daily goals are judged against how much of the "active day" has passed, so
# 50% of a daily target by 14:00 counts as "on track".
ACTIVE_DAY_START_HOUR = 6
ACTIVE_DAY_END_HOUR = 22
WEIGHT_MAINTAIN_TOLERANCE_KG = 0.5
