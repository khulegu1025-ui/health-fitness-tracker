"""Tests for the SQL Server layer.

The first group needs no server. The second group runs only when a SQL Server
instance can be reached (``FITNESS_TRACKER_TEST_SQLSERVER``, or ``.\\SQLEXPRESS``
by default) and uses the throw-away database ``HealthFitnessTracker_Test``.
"""
import os
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path

from fitness_tracker.config import DEFAULT_SQLSERVER, DEFAULT_SQLSERVER_DATABASE, PROJECT_ROOT, SCHEMA_PATH
from fitness_tracker.db import Database
from fitness_tracker.db_sqlserver import (
    TABLE_ORDER,
    create_database_script,
    guarded_batches,
    pick_driver,
    split_batches,
    table_script,
    translate,
)
from fitness_tracker.errors import DatabaseError, DataIntegrityError, ValidationError
from fitness_tracker.models import MealType
from fitness_tracker.services import TrackerService

from .helpers import SQLSERVER_TEST_DATABASE, SQLSERVER_TEST_ENV_VAR, FixedClock, add_exercise


def _sqlite_columns(table: str) -> list[str]:
    with Database(":memory:") as db:
        db.initialize()
        return [row[1] for row in db.query_all(f"PRAGMA table_info({table})")]


def _sqlserver_columns(table: str) -> list[str]:
    create = split_batches(table_script(table))[0]
    return re.findall(r"^\s+\[(\w+)\]\s+[A-Z]", create, re.MULTILINE)


class TranslationTests(unittest.TestCase):
    def test_named_parameters_become_positional_in_order(self):
        sql, names = translate("SELECT * FROM t WHERE a = :a AND (:b IS NULL OR b = :b)")
        self.assertEqual(sql, "SELECT * FROM t WHERE a = ? AND (? IS NULL OR b = ?)")
        self.assertEqual(names, ("a", "b", "b"))

    def test_limit_becomes_fetch_next(self):
        self.assertIn("OFFSET 0 ROWS FETCH NEXT ? ROWS ONLY", translate("SELECT 1 ORDER BY x LIMIT :limit")[0])
        self.assertIn("OFFSET 0 ROWS FETCH NEXT ? ROWS ONLY", translate("SELECT 1 ORDER BY x LIMIT ?")[0])
        self.assertIn("OFFSET 0 ROWS FETCH NEXT 1 ROWS ONLY", translate("SELECT 1 ORDER BY x LIMIT 1")[0])

    def test_collate_nocase_is_removed(self):
        self.assertEqual(translate("ORDER BY name COLLATE NOCASE")[0], "ORDER BY name")

    def test_text_inside_quotes_is_left_alone(self):
        sql, names = translate("SELECT ':not_a_param LIMIT 5' WHERE x = :x")
        self.assertEqual(sql, "SELECT ':not_a_param LIMIT 5' WHERE x = ?")
        self.assertEqual(names, ("x",))

    def test_time_literals_are_not_parameters(self):
        self.assertEqual(translate("SELECT '12:30' WHERE a = ?"), ("SELECT '12:30' WHERE a = ?", ()))


class ScriptTests(unittest.TestCase):
    def test_every_table_has_a_script(self):
        for table in TABLE_ORDER:
            self.assertTrue(table_script(table).strip(), table)

    def test_tables_have_the_same_columns_as_the_sqlite_schema(self):
        for table in TABLE_ORDER:
            if table == "schema_info":
                continue
            with self.subTest(table=table):
                self.assertEqual(_sqlserver_columns(table), _sqlite_columns(table))

    def test_batches_are_guarded_so_they_can_run_twice(self):
        for batch in guarded_batches("goals", table_script("goals")):
            self.assertTrue(batch.startswith(("IF OBJECT_ID", "IF NOT EXISTS")), batch)

    def test_create_database_script_is_up_to_date(self):
        saved = (PROJECT_ROOT / "database" / "create_database.sql").read_text(encoding="utf-8")
        self.assertEqual(saved, create_database_script(DEFAULT_SQLSERVER_DATABASE),
                         "Run: python tools/build_sqlserver_script.py")

    def test_database_name_is_checked(self):
        with self.assertRaises(ValueError):
            create_database_script("bad]; DROP DATABASE x")

    def test_sqlite_schema_file_still_exists(self):
        self.assertTrue(SCHEMA_PATH.is_file())

    def test_driver_choice(self):
        self.assertEqual(pick_driver(["SQL Server", "ODBC Driver 18 for SQL Server"]),
                         "ODBC Driver 18 for SQL Server")
        with self.assertRaises(DatabaseError):
            pick_driver(["Some other driver"])


def _test_server() -> str:
    return os.environ.get(SQLSERVER_TEST_ENV_VAR, "").strip() or DEFAULT_SQLSERVER


def _server_reachable() -> bool:
    try:
        import pyodbc
    except ImportError:
        return False
    try:
        driver = pick_driver(pyodbc.drivers())
        pyodbc.connect(f"DRIVER={{{driver}}};SERVER={_test_server()};DATABASE=master;"
                       "Trusted_Connection=yes;TrustServerCertificate=yes", timeout=3).close()
    except Exception:
        return False
    return True


SERVER_AVAILABLE = _server_reachable()


@unittest.skipUnless(SERVER_AVAILABLE, "SQL Server is not reachable")
class SqlServerTests(unittest.TestCase):
    def setUp(self):
        from fitness_tracker.db_sqlserver import SqlServerDatabase

        self.db = SqlServerDatabase(_test_server(), SQLSERVER_TEST_DATABASE)
        self.db.drop_tables()
        self.service = TrackerService.from_database(self.db, starter_exercises=False, clock=FixedClock())

    def tearDown(self):
        self.service.close()

    def test_all_tables_and_the_goal_index_exist(self):
        tables = {row[0] for row in self.db.query_all("SELECT name FROM sys.tables")}
        self.assertLessEqual(set(TABLE_ORDER), tables)
        self.assertEqual(self.db.scalar(
            "SELECT COUNT(*) FROM sys.indexes WHERE name = 'ux_goals_one_active_per_type' AND has_filter = 1"), 1)
        self.assertEqual(self.db.scalar("SELECT MAX(version) FROM schema_info"), 1)

    def test_initialize_twice_keeps_data(self):
        add_exercise(self.service, "Running")
        self.assertFalse(self.db.initialize())
        self.assertEqual(len(self.service.list_exercises()), 1)

    def test_insert_returns_the_new_id(self):
        first = add_exercise(self.service, "Running")
        second = add_exercise(self.service, "Plank")
        self.assertEqual(second.id, first.id + 1)

    def test_exercise_names_are_unique_ignoring_case(self):
        add_exercise(self.service, "Running")
        with self.assertRaises((DataIntegrityError, ValidationError)):
            add_exercise(self.service, "RUNNING")

    def test_logging_and_reading_back(self):
        running = add_exercise(self.service, "Running")
        day = date(2026, 12, 1)
        self.service.log_exercise(day, running.id, distance_km=5.0)
        self.service.log_meal(day, "Oatmeal", MealType.BREAKFAST, 350)
        [totals] = self.service.day_totals(day, day)
        self.assertEqual(totals.workouts, 1)
        self.assertGreater(totals.burned, 0)
        self.assertEqual(totals.consumed, 350)

    def test_used_exercise_cannot_be_deleted(self):
        running = add_exercise(self.service, "Running")
        self.service.log_exercise(date(2026, 12, 1), running.id, distance_km=5.0)
        with self.assertRaises((DataIntegrityError, ValidationError)):
            self.service.delete_exercise(running.id)

    def test_deleting_a_day_removes_its_entries(self):
        running = add_exercise(self.service, "Running")
        day = date(2026, 12, 1)
        self.service.log_exercise(day, running.id, distance_km=5.0)
        self.service.log_meal(day, "Oatmeal", MealType.BREAKFAST, 350)
        self.service.delete_day(day)
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM exercise_entries"), 0)
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM meal_entries"), 0)

    def test_only_one_active_goal_per_type(self):
        self.db.execute("INSERT INTO goals (goal_type, target_value, start_date) VALUES ('daily_burn', 300, ?)",
                        (date(2026, 12, 1),))
        with self.assertRaises(DataIntegrityError) as caught:
            self.db.execute("INSERT INTO goals (goal_type, target_value, start_date) VALUES ('daily_burn', 400, ?)",
                            (date(2026, 12, 1),))
        self.assertIn("one active goal", caught.exception.message)

    def test_failed_transaction_is_rolled_back(self):
        with self.assertRaises(RuntimeError):
            with self.db.transaction():
                self.db.execute("INSERT INTO app_settings ([key], value) VALUES ('a', '1')")
                raise RuntimeError("stop")
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM app_settings"), 0)

    def test_search_treats_wildcards_as_plain_text(self):
        running = add_exercise(self.service, "Running")
        self.service.log_exercise(date(2026, 12, 1), running.id, distance_km=5.0, notes="100% [easy]_pace")
        self.assertEqual(len(self.service.search(text="100%")), 1)
        self.assertEqual(len(self.service.search(text="[easy]")), 1)
        self.assertEqual(len(self.service.search(text="0_%")), 0)

    def test_backup_and_import_round_trip(self):
        running = add_exercise(self.service, "Running")
        self.service.log_exercise(date(2026, 12, 1), running.id, distance_km=5.0)
        self.service.log_meal(date(2026, 12, 1), "Oatmeal", MealType.BREAKFAST, 350)
        with tempfile.TemporaryDirectory() as tmp:
            backup = Path(tmp) / "backup.db"
            self.db.backup_to(backup)
            with closing(sqlite3.connect(backup)) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM exercise_entries").fetchone()[0], 1)
            self.db.drop_tables()
            self.db.initialize()
            counts = self.service.import_sqlite_diary(backup)
        self.assertEqual(counts["meal_entries"], 1)
        self.assertEqual(self.service.list_exercises()[0].name, "Running")
        self.assertEqual(add_exercise(self.service, "Plank").id, running.id + 1)

    def test_import_refuses_a_database_with_records(self):
        running = add_exercise(self.service, "Running")
        self.service.log_exercise(date(2026, 12, 1), running.id, distance_km=5.0)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "other.db"
            with Database(source) as other:
                other.initialize()
            with self.assertRaises(ValidationError):
                self.service.import_sqlite_diary(source)


if __name__ == "__main__":
    unittest.main()
