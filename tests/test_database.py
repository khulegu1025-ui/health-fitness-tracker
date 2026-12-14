"""Tests for the SQLite layer: schema, constraints, transactions and backup."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fitness_tracker.db import Database
from fitness_tracker.errors import DatabaseError, DataIntegrityError


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "sub" / "test.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_first_launch_creates_all_tables(self):
        with Database(self.path) as db:
            self.assertTrue(db.initialize())
            tables = {r[0] for r in db.query_all("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertTrue(
            {"app_settings", "exercises", "daily_logs", "exercise_entries", "meal_entries", "goals"} <= tables
        )
        self.assertTrue(self.path.exists())

    def test_second_launch_is_not_new_and_keeps_data(self):
        with Database(self.path) as db:
            db.initialize()
            db.execute("INSERT INTO daily_logs (log_date) VALUES ('2026-12-01')")
        with Database(self.path) as db:
            self.assertFalse(db.initialize())
            self.assertEqual(db.scalar("SELECT COUNT(*) FROM daily_logs"), 1)

    def test_foreign_keys_are_enforced(self):
        with Database(":memory:") as db:
            db.initialize()
            self.assertEqual(db.scalar("PRAGMA foreign_keys"), 1)
            with self.assertRaises(DataIntegrityError):
                db.execute(
                    "INSERT INTO meal_entries (daily_log_id, name, meal_type, calories) VALUES (999, 'x', 'lunch', 1)"
                )

    def test_not_a_database_file_gives_a_friendly_error(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"this is definitely not sqlite" * 100)
        db = Database(self.path)
        try:
            with self.assertRaises(DatabaseError):
                db.initialize()
        finally:
            db.close()


class ConstraintTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.db.initialize()
        self.day_id = self.db.execute("INSERT INTO daily_logs (log_date) VALUES ('2026-12-01')").lastrowid

    def tearDown(self):
        self.db.close()

    def test_negative_calories_are_rejected_by_the_database(self):
        with self.assertRaises(DataIntegrityError):
            self.db.execute(
                "INSERT INTO meal_entries (daily_log_id, name, meal_type, calories) VALUES (?, 'x', 'lunch', -1)",
                (self.day_id,),
            )

    def test_invalid_dates_are_rejected_by_the_database(self):
        inserts = (
            "INSERT INTO daily_logs (log_date) VALUES (?)",
            "INSERT INTO goals (goal_type, target_value, is_active, start_date) VALUES ('daily_burn', 300, 0, ?)",
            "INSERT INTO goals (goal_type, target_value, is_active, start_date, end_date) "
            "VALUES ('daily_burn', 300, 0, '2025-01-01', ?)",
        )
        for bad in ("2026-02-30", "2025-02-29", "2026-04-31", "garbage", "2026-1-1"):
            for sql in inserts:
                with self.subTest(bad=bad, sql=sql), self.assertRaises(DataIntegrityError):
                    self.db.execute(sql, (bad,))

    def test_unknown_meal_type_is_rejected(self):
        with self.assertRaises(DataIntegrityError):
            self.db.execute(
                "INSERT INTO meal_entries (daily_log_id, name, meal_type, calories) VALUES (?, 'x', 'brunch', 1)",
                (self.day_id,),
            )

    def test_met_exercise_needs_a_met_value(self):
        with self.assertRaises(DataIntegrityError):
            self.db.execute(
                "INSERT INTO exercises (name, tracking_type, calorie_basis) VALUES ('X', 'reps', 'met')"
            )

    def test_only_one_active_goal_per_type(self):
        sql = "INSERT INTO goals (goal_type, target_value, start_date) VALUES ('daily_burn', 300, '2026-12-01')"
        self.db.execute(sql)
        with self.assertRaises(DataIntegrityError) as ctx:
            self.db.execute(sql)
        self.assertIn("one active goal", str(ctx.exception))

    def test_deleting_a_day_cascades_to_its_entries(self):
        self.db.execute(
            "INSERT INTO meal_entries (daily_log_id, name, meal_type, calories) VALUES (?, 'x', 'lunch', 100)",
            (self.day_id,),
        )
        self.db.execute("DELETE FROM daily_logs WHERE id = ?", (self.day_id,))
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM meal_entries"), 0)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.db.initialize()

    def tearDown(self):
        self.db.close()

    def count(self) -> int:
        return self.db.scalar("SELECT COUNT(*) FROM daily_logs")

    def test_commit(self):
        with self.db.transaction():
            self.db.execute("INSERT INTO daily_logs (log_date) VALUES ('2026-12-01')")
            self.db.execute("INSERT INTO daily_logs (log_date) VALUES ('2026-12-02')")
        self.assertEqual(self.count(), 2)

    def test_failure_rolls_back_every_statement(self):
        with self.assertRaises(DataIntegrityError):
            with self.db.transaction():
                self.db.execute("INSERT INTO daily_logs (log_date) VALUES ('2026-12-01')")
                self.db.execute("INSERT INTO daily_logs (log_date) VALUES ('not a date')")
        self.assertEqual(self.count(), 0)

    def test_nested_transaction_joins_the_outer_one(self):
        with self.assertRaises(RuntimeError):
            with self.db.transaction():
                self.db.execute("INSERT INTO daily_logs (log_date) VALUES ('2026-12-01')")
                with self.db.transaction():
                    self.db.execute("INSERT INTO daily_logs (log_date) VALUES ('2026-12-02')")
                raise RuntimeError("simulated crash after the inner block")
        self.assertEqual(self.count(), 0)
        self.assertFalse(self.db.in_transaction)


class BackupTests(unittest.TestCase):
    def test_backup_copies_the_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            with Database(":memory:") as db:
                db.initialize()
                db.execute("INSERT INTO daily_logs (log_date) VALUES ('2026-12-01')")
                target = db.backup_to(Path(tmp) / "backup.db")
            with sqlite3.connect(target) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM daily_logs").fetchone()[0], 1)
            conn.close()


if __name__ == "__main__":
    unittest.main()
