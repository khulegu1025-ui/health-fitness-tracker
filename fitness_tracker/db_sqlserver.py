"""Microsoft SQL Server connection management, schema creation and transactions.

:class:`SqlServerDatabase` offers the same methods as the SQLite
:class:`~fitness_tracker.db.Database`, so the repositories and the service work
unchanged with either engine. The repositories write their SQL once; the small
differences between the two dialects (``LIMIT``, ``COLLATE NOCASE`` and named
``:parameters``) are translated here before a statement is sent to the server.

The tables are defined in ``database/Tables/*.sql``, the same scripts that make
up the SQL Server Database Project in the Visual Studio solution.
"""
from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import SQLSERVER_TABLES_DIR
from .errors import DatabaseError, DataIntegrityError

SCHEMA_VERSION = 1

TABLE_ORDER: tuple[str, ...] = (
    "app_settings",
    "exercises",
    "daily_logs",
    "exercise_entries",
    "meal_entries",
    "goals",
    "schema_info",
)

PREFERRED_DRIVERS: tuple[str, ...] = (
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "SQL Server",
)

_NAME_RULE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,99}$")

_INTEGRITY_MESSAGES: tuple[tuple[str, str], ...] = (
    ("uq_exercises_name", "An exercise with this name already exists."),
    ("ux_goals_one_active_per_type", "Only one active goal of each type is allowed."),
    ("uq_daily_logs_log_date", "A log for this date already exists."),
    ("REFERENCE constraint", "This record is linked to other records, so it cannot be changed or deleted."),
    ("FOREIGN KEY constraint", "This record is linked to other records, so it cannot be changed or deleted."),
    ("Cannot insert the value NULL", "A required value is missing."),
    ("CHECK constraint", "A value is outside the allowed range."),
)


def _load_pyodbc():
    try:
        import pyodbc
    except ImportError as exc:
        raise DatabaseError(
            "The pyodbc package is missing, so SQL Server cannot be used.\n\n"
            "Install the requirements first:\n    python -m pip install -r requirements.txt"
        ) from exc
    return pyodbc


def server_message(exc: Exception) -> str:
    """The readable part of an ODBC error, without the driver prefixes and codes."""
    text = str(exc.args[1]) if len(exc.args) > 1 else str(exc)
    text = re.sub(r"\[[^\]]*\]", "", text)
    text = re.sub(r"\(\d+\)\s*\(SQL\w+\)", "", text)
    return " ".join(text.split()).strip(" .;") + "."


def friendly_integrity_message(exc: Exception) -> str:
    text = str(exc)
    for needle, message in _INTEGRITY_MESSAGES:
        if needle in text:
            return message
    return f"The change breaks a data rule ({server_message(exc)})"


def pick_driver(available: Sequence[str]) -> str:
    for name in PREFERRED_DRIVERS:
        if name in available:
            return name
    raise DatabaseError(
        "No ODBC driver for SQL Server is installed.\n\n"
        "Install \"ODBC Driver 18 for SQL Server\" from Microsoft, then start the app again."
    )


@lru_cache(maxsize=512)
def translate(sql: str) -> tuple[str, tuple[str, ...]]:
    """Turn a statement written for SQLite into T-SQL with ``?`` placeholders.

    Returns the new statement and the parameter names in the order they appear
    (empty when the statement already uses ``?``).
    """
    parts = sql.split("'")
    names: list[str] = []
    for index in range(0, len(parts), 2):
        code = parts[index]
        code = re.sub(r"\s+COLLATE\s+NOCASE\b", "", code, flags=re.IGNORECASE)
        code = re.sub(r"\bLIMIT\s+(\d+|\?|:[A-Za-z_]\w*)", r"OFFSET 0 ROWS FETCH NEXT \1 ROWS ONLY", code,
                      flags=re.IGNORECASE)

        def positional(match: re.Match[str]) -> str:
            names.append(match.group(1))
            return "?"

        parts[index] = re.sub(r"(?<![:\w]):([A-Za-z_]\w*)", positional, code)
    return "'".join(parts), tuple(names)


def split_batches(script: str) -> list[str]:
    """Split a script at ``GO`` lines, as SQL Server Management Studio does."""
    batches = re.split(r"^\s*GO\s*;?\s*$", script, flags=re.IGNORECASE | re.MULTILINE)
    return [batch.strip() for batch in batches if batch.strip()]


def table_script(table: str) -> str:
    path = SQLSERVER_TABLES_DIR / f"{table}.sql"
    try:
        return path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise DatabaseError(f"The table script is missing:\n{path}") from exc


def guarded_batches(table: str, script: str) -> list[str]:
    """Batches of one table script that only create objects which do not exist yet."""
    guarded = []
    for batch in split_batches(script):
        index = re.match(r"CREATE\s+(?:UNIQUE\s+)?(?:CLUSTERED\s+|NONCLUSTERED\s+)?INDEX\s+\[?(\w+)\]?",
                         batch, re.IGNORECASE)
        if index:
            guarded.append(f"IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'{index.group(1)}' "
                           f"AND object_id = OBJECT_ID(N'dbo.{table}'))\n{batch}")
        else:
            guarded.append(f"IF OBJECT_ID(N'dbo.{table}', N'U') IS NULL\nBEGIN\n{batch}\nEND;")
    return guarded


def create_database_script(database: str) -> str:
    """One script for SQL Server Management Studio that creates the database and all of its tables.

    It can be run again safely: objects that already exist are left alone.
    """
    if not _NAME_RULE.match(database):
        raise ValueError(database)
    batches = [
        f"IF DB_ID(N'{database}') IS NULL\n    CREATE DATABASE [{database}];",
        f"USE [{database}];",
    ]
    for table in TABLE_ORDER:
        batches.extend(guarded_batches(table, table_script(table)))
    batches.append(f"IF NOT EXISTS (SELECT 1 FROM dbo.schema_info)\n"
                   f"    INSERT INTO dbo.schema_info (version) VALUES ({SCHEMA_VERSION});")
    return "\nGO\n\n".join(batches) + "\nGO\n"


class Row:
    """One result row; values can be read by column name or by position."""

    __slots__ = ("_values", "_columns")

    def __init__(self, values: Sequence[Any], columns: Mapping[str, int]) -> None:
        self._values = tuple(values)
        self._columns = columns

    def __getitem__(self, key: int | str) -> Any:
        if isinstance(key, str):
            return self._values[self._columns[key]]
        return self._values[key]

    def keys(self) -> list[str]:
        return list(self._columns)

    def __len__(self) -> int:
        return len(self._values)

    def __iter__(self) -> Iterator[Any]:
        return iter(self._values)

    def __repr__(self) -> str:
        return f"Row({dict(zip(self._columns, self._values))})"


class Result:
    """The complete result of one statement, read before the next statement runs."""

    def __init__(self, rows: list[Row], rowcount: int) -> None:
        self._rows = rows
        self._next = 0
        self.rowcount = rowcount

    def fetchone(self) -> Row | None:
        if self._next >= len(self._rows):
            return None
        self._next += 1
        return self._rows[self._next - 1]

    def fetchall(self) -> list[Row]:
        rows = self._rows[self._next:]
        self._next = len(self._rows)
        return rows


class SqlServerDatabase:
    """One connection to a Microsoft SQL Server database.

    * The database is created on the server when it does not exist yet.
    * Missing tables are created from the scripts of the database project.
    * :meth:`transaction` groups several statements into one atomic unit
      (nested calls join the outer transaction).
    * ODBC errors are translated into the app's own error classes.
    """

    engine = "sqlserver"

    def __init__(
        self,
        server: str,
        database: str,
        *,
        driver: str | None = None,
        user: str | None = None,
        password: str | None = None,
        create: bool = True,
        timeout: int = 5,
    ) -> None:
        if not _NAME_RULE.match(database):
            raise DatabaseError(f"\"{database}\" is not a valid database name (use letters, digits and _).")
        self._pyodbc = _load_pyodbc()
        self.server = server
        self.database = database
        self.driver = driver or pick_driver(self._pyodbc.drivers())
        self._user = user
        self._password = password
        self._timeout = timeout
        if create:
            self._create_database_if_missing()
        self.conn = self._connect(database)
        self._tx_depth = 0

    def _connection_string(self, database: str) -> str:
        parts = [f"DRIVER={{{self.driver}}}", f"SERVER={self.server}", f"DATABASE={database}",
                 "APP=Health and Fitness Tracker"]
        if self.driver.startswith("ODBC Driver"):
            parts.append("TrustServerCertificate=yes")
        if self._user:
            parts += [f"UID={self._user}", f"PWD={{{self._password or ''}}}"]
        else:
            parts.append("Trusted_Connection=yes")
        return ";".join(parts) + ";"

    def _connect(self, database: str):
        try:
            return self._pyodbc.connect(self._connection_string(database), autocommit=True, timeout=self._timeout)
        except self._pyodbc.Error as exc:
            raise DatabaseError(
                f"Cannot connect to the SQL Server database \"{database}\" on \"{self.server}\".\n\n"
                "Check that the SQL Server service is running and that your Windows account may log in.\n\n"
                f"{server_message(exc)}"
            ) from exc

    def _create_database_if_missing(self) -> None:
        master = self._connect("master")
        try:
            cursor = master.cursor()
            if cursor.execute("SELECT DB_ID(?)", self.database).fetchall()[0][0] is None:
                cursor.execute(f"CREATE DATABASE [{self.database}]")
        except self._pyodbc.Error as exc:
            raise DatabaseError(
                f"The database \"{self.database}\" could not be created on \"{self.server}\".\n\n{server_message(exc)}"
            ) from exc
        finally:
            master.close()

    @property
    def path(self) -> str:
        return f"SQL Server: {self.server} / {self.database}"

    @property
    def display_name(self) -> str:
        return f"{self.database} on {self.server} (SQL Server)"

    def initialize(self) -> bool:
        """Create missing tables and indexes. Returns ``True`` for a brand-new database."""
        try:
            for table in TABLE_ORDER:
                for batch in guarded_batches(table, table_script(table)):
                    self.conn.execute(batch)
            version = self.conn.execute("SELECT MAX(version) FROM dbo.schema_info").fetchall()[0][0]
            if version is not None and int(version) > SCHEMA_VERSION:
                raise DatabaseError("This database was created by a newer version of the app. Please update the app.")
            if version is None:
                self.conn.execute("INSERT INTO dbo.schema_info (version) VALUES (?)", SCHEMA_VERSION)
        except self._pyodbc.Error as exc:
            raise DatabaseError(f"The SQL Server database could not be prepared.\n\n{server_message(exc)}") from exc
        return version is None

    def drop_tables(self) -> None:
        """Remove every table of the app (used by the tests to start from an empty database)."""
        for table in reversed(TABLE_ORDER):
            self.conn.execute(f"DROP TABLE IF EXISTS dbo.{table}")

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        """Run the enclosed statements atomically (all succeed or none do)."""
        if self._tx_depth:
            self._tx_depth += 1
            try:
                yield self.conn
            finally:
                self._tx_depth -= 1
            return
        self.conn.autocommit = False
        self._tx_depth = 1
        try:
            yield self.conn
        except BaseException:
            self.conn.rollback()
            raise
        else:
            try:
                self.conn.commit()
            except self._pyodbc.Error as exc:
                self.conn.rollback()
                raise DatabaseError(f"Saving to the database failed: {server_message(exc)}") from exc
        finally:
            self._tx_depth = 0
            self.conn.autocommit = True

    @property
    def in_transaction(self) -> bool:
        return self._tx_depth > 0

    def _prepare(self, sql: str, params: Sequence[Any] | Mapping[str, Any]) -> tuple[str, list[Any]]:
        statement, names = translate(sql)
        if isinstance(params, Mapping):
            return statement, [params[name] for name in names]
        return statement, list(params)

    def _run(self, statement: str, args: list[Any]) -> Result:
        cursor = self.conn.cursor()
        try:
            cursor.execute(statement, args)
            rows: list[Row] = []
            if cursor.description:
                columns = {column[0]: i for i, column in enumerate(cursor.description)}
                rows = [Row(values, columns) for values in cursor.fetchall()]
            return Result(rows, cursor.rowcount)
        except self._pyodbc.IntegrityError as exc:
            raise DataIntegrityError(friendly_integrity_message(exc)) from exc
        except self._pyodbc.DataError as exc:
            raise DataIntegrityError(f"A value has the wrong format or is too large ({server_message(exc)})") from exc
        except self._pyodbc.Error as exc:
            raise DatabaseError(f"A database operation failed: {server_message(exc)}") from exc
        finally:
            cursor.close()

    def execute(self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()) -> Result:
        """Execute one parameterised statement, translating ODBC errors."""
        return self._run(*self._prepare(sql, params))

    def insert(self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()) -> int:
        """Run an ``INSERT`` and return the new row's ``id``."""
        statement, args = self._prepare(sql, params)
        statement = re.sub(r"\)\s*VALUES", ") OUTPUT INSERTED.id VALUES", statement, count=1, flags=re.IGNORECASE)
        row = self._run(statement, args).fetchone()
        assert row is not None
        return int(row[0])

    def executemany(self, sql: str, rows: Sequence[Sequence[Any]]) -> None:
        if not rows:
            return
        statement, _ = translate(sql)
        cursor = self.conn.cursor()
        try:
            cursor.fast_executemany = True
            cursor.executemany(statement, [list(row) for row in rows])
        except self._pyodbc.IntegrityError as exc:
            raise DataIntegrityError(friendly_integrity_message(exc)) from exc
        except self._pyodbc.Error as exc:
            raise DatabaseError(f"A database operation failed: {server_message(exc)}") from exc
        finally:
            cursor.close()

    @contextmanager
    def identity_insert(self, table: str) -> Iterator[None]:
        """Allow explicit ``id`` values while copying rows into *table*."""
        if table not in TABLE_ORDER:
            raise ValueError(table)
        has_identity = self.conn.execute(
            "SELECT OBJECTPROPERTY(OBJECT_ID(?), 'TableHasIdentity')", f"dbo.{table}").fetchall()[0][0]
        if not has_identity:
            yield
            return
        self.conn.execute(f"SET IDENTITY_INSERT dbo.{table} ON")
        try:
            yield
        finally:
            self.conn.execute(f"SET IDENTITY_INSERT dbo.{table} OFF")

    def query_all(self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()) -> list[Row]:
        return self.execute(sql, params).fetchall()

    def query_one(self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()) -> Row | None:
        return self.execute(sql, params).fetchone()

    def scalar(self, sql: str, params: Sequence[Any] | Mapping[str, Any] = (), default: Any = None) -> Any:
        row = self.query_one(sql, params)
        return default if row is None or row[0] is None else row[0]

    def backup_to(self, destination: str | Path) -> Path:
        """Save a complete copy of the SQL Server data as a SQLite file at *destination*."""
        from .transfer import export_to_sqlite

        return export_to_sqlite(self, Path(destination))

    def close(self) -> None:
        try:
            self.conn.close()
        except self._pyodbc.Error:
            pass

    def __enter__(self) -> "SqlServerDatabase":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
