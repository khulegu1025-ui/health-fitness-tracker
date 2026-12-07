"""SQLite connection management, schema initialisation and transactions."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any, Union

from .config import SCHEMA_PATH
from .errors import DatabaseError, DataIntegrityError, ValidationError

SCHEMA_VERSION = 1

Params = Union[Sequence[Any], Mapping[str, Any]]

_INTEGRITY_MESSAGES: tuple[tuple[str, str], ...] = (
    ("UNIQUE constraint failed: exercises.name", "An exercise with this name already exists."),
    ("UNIQUE constraint failed: goals.goal_type", "Only one active goal of each type is allowed."),
    ("UNIQUE constraint failed: daily_logs.log_date", "A log for this date already exists."),
    ("FOREIGN KEY constraint failed", "This record is linked to other records, so it cannot be changed or deleted."),
    ("NOT NULL constraint failed", "A required value is missing."),
    ("CHECK constraint failed", "A value is outside the allowed range."),
)


def friendly_integrity_message(exc: sqlite3.IntegrityError) -> str:
    text = str(exc)
    for needle, message in _INTEGRITY_MESSAGES:
        if needle in text:
            return message
    return f"The change breaks a data rule ({text})."


class Database:
    """Thin wrapper around one :mod:`sqlite3` connection.

    * Foreign keys are switched on for the connection.
    * The connection runs in autocommit mode; :meth:`transaction` groups several
      statements into one atomic unit (nested calls join the outer transaction).
    * Low-level :class:`sqlite3.Error` exceptions are translated into the app's
      own :class:`~fitness_tracker.errors.AppError` subclasses.
    """

    engine = "sqlite"

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            try:
                Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise DatabaseError(f"Cannot create the folder for the database:\n{self.path}\n\n{exc}") from exc
        try:
            self.conn = sqlite3.connect(self.path, isolation_level=None)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys = ON")
        except sqlite3.Error as exc:
            raise DatabaseError(f"Cannot open the database file:\n{self.path}\n\n{exc}") from exc
        self._tx_depth = 0

    def initialize(self) -> bool:
        """Create missing tables and indexes. Returns ``True`` for a brand-new database."""
        try:
            script = SCHEMA_PATH.read_text(encoding="utf-8")
        except OSError as exc:
            raise DatabaseError(f"The database schema file is missing:\n{SCHEMA_PATH}") from exc
        try:
            version = int(self.conn.execute("PRAGMA user_version").fetchone()[0])
            if version > SCHEMA_VERSION:
                raise DatabaseError(
                    "This database was created by a newer version of the app. Please update the app."
                )
            self.conn.executescript(script)
        except sqlite3.Error as exc:
            raise DatabaseError(
                "The database could not be prepared. The file may be damaged or is not a "
                f"Health & Fitness Tracker database.\n\n{self.path}\n\n{exc}"
            ) from exc
        return version == 0

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run the enclosed statements atomically (all succeed or none do)."""
        if self._tx_depth:
            self._tx_depth += 1
            try:
                yield self.conn
            finally:
                self._tx_depth -= 1
            return
        try:
            self.conn.execute("BEGIN IMMEDIATE")
        except sqlite3.Error as exc:
            raise DatabaseError(f"The database is busy or read-only: {exc}") from exc
        self._tx_depth = 1
        try:
            yield self.conn
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        else:
            try:
                self.conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self.conn.execute("ROLLBACK")
                raise DatabaseError(f"Saving to the database failed: {exc}") from exc
        finally:
            self._tx_depth = 0

    @property
    def in_transaction(self) -> bool:
        return self._tx_depth > 0

    def execute(self, sql: str, params: Params = ()) -> sqlite3.Cursor:
        """Execute one parameterised statement, translating SQLite errors."""
        try:
            return self.conn.execute(sql, params)
        except sqlite3.IntegrityError as exc:
            raise DataIntegrityError(friendly_integrity_message(exc)) from exc
        except sqlite3.Error as exc:
            raise DatabaseError(f"A database operation failed: {exc}") from exc

    def insert(self, sql: str, params: Params = ()) -> int:
        """Run an ``INSERT`` and return the new row's ``id``."""
        return int(self.execute(sql, params).lastrowid)

    def executemany(self, sql: str, rows: Sequence[Sequence[Any]]) -> None:
        try:
            self.conn.executemany(sql, rows)
        except sqlite3.IntegrityError as exc:
            raise DataIntegrityError(friendly_integrity_message(exc)) from exc
        except sqlite3.Error as exc:
            raise DatabaseError(f"A database operation failed: {exc}") from exc

    @contextmanager
    def identity_insert(self, table: str) -> Iterator[None]:
        """SQLite accepts explicit ``id`` values without a special mode."""
        yield

    @property
    def display_name(self) -> str:
        return "in-memory SQLite database" if self.path == ":memory:" else f"{Path(self.path).name} (SQLite file)"

    def query_all(self, sql: str, params: Params = ()) -> list[sqlite3.Row]:
        return self.execute(sql, params).fetchall()

    def query_one(self, sql: str, params: Params = ()) -> sqlite3.Row | None:
        return self.execute(sql, params).fetchone()

    def scalar(self, sql: str, params: Params = (), default: Any = None) -> Any:
        row = self.query_one(sql, params)
        return default if row is None or row[0] is None else row[0]

    def backup_to(self, destination: str | Path) -> Path:
        """Copy the whole database to *destination* using SQLite's online backup."""
        target_path = Path(destination)
        if self.path != ":memory:" and target_path.resolve() == Path(self.path).resolve():
            raise ValidationError("Choose a different file: the backup cannot overwrite the live database.")
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(str(target_path))) as target:
                self.conn.backup(target)
        except (sqlite3.Error, OSError) as exc:
            raise DatabaseError(f"The backup could not be written:\n{target_path}\n\n{exc}") from exc
        return target_path

    def close(self) -> None:
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
