"""Copy every record between two databases (SQL Server and SQLite).

Used to back up a SQL Server database into a single SQLite file, and to move an
existing SQLite diary into SQL Server. Rows keep their ``id`` values, so the
links between days, entries and exercises stay intact.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from .db import Database
from .errors import DatabaseError, ValidationError

TABLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("app_settings", ('"key"', "value")),
    ("exercises", ("id", "name", "tracking_type", "calorie_basis", "met_value", "calories_per_unit",
                   "seconds_per_rep", "minutes_per_km", "description", "created_at")),
    ("daily_logs", ("id", "log_date", "weight_kg", "notes", "created_at")),
    ("exercise_entries", ("id", "daily_log_id", "exercise_id", "sets", "reps", "distance_km", "duration_min",
                          "duration_estimated", "calories_burned", "weight_kg_used", "notes", "created_at")),
    ("meal_entries", ("id", "daily_log_id", "name", "meal_type", "calories", "protein_g", "carbs_g", "fat_g",
                      "notes", "created_at")),
    ("goals", ("id", "goal_type", "target_value", "baseline_value", "start_date", "end_date", "is_active",
               "notes", "created_at")),
)


def _portable(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    return value


def copy_records(source: Any, target: Any) -> dict[str, int]:
    """Copy all rows of every table from *source* into the empty tables of *target*."""
    counts: dict[str, int] = {}
    with target.transaction():
        for table, columns in TABLES:
            column_list = ", ".join(columns)
            order = " ORDER BY id" if "id" in columns else ""
            rows = [tuple(_portable(v) for v in row)
                    for row in source.query_all(f"SELECT {column_list} FROM {table}{order}")]
            placeholders = ", ".join("?" for _ in columns)
            with target.identity_insert(table):
                target.executemany(f"INSERT INTO {table} ({column_list}) VALUES ({placeholders})", rows)
            counts[table] = len(rows)
    return counts


def clear_records(db: Any) -> None:
    """Delete every record, children first, so the database can receive a copy."""
    with db.transaction():
        for table, _ in reversed(TABLES):
            db.execute(f"DELETE FROM {table}")


def export_to_sqlite(source: Any, destination: Path) -> Path:
    """Write a complete copy of *source* to a new SQLite file at *destination*."""
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            destination.unlink()
    except OSError as exc:
        raise DatabaseError(f"The backup could not be written:\n{destination}\n\n{exc}") from exc
    with Database(destination) as target:
        target.initialize()
        copy_records(source, target)
    return destination


def import_from_sqlite(target: Any, sqlite_path: Path) -> dict[str, int]:
    """Replace the records of *target* with those of the SQLite diary at *sqlite_path*."""
    if not sqlite_path.is_file():
        raise ValidationError(f"The SQLite file does not exist:\n{sqlite_path}")
    if target.scalar("SELECT COUNT(*) FROM daily_logs", default=0):
        raise ValidationError("The target database already has records; the SQLite diary was not imported.")
    with Database(sqlite_path) as source:
        source.initialize()
        with target.transaction():
            clear_records(target)
            return copy_records(source, target)
