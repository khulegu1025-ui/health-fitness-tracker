"""Command-line entry point: parses options, sets up logging and starts the window.

Usage (from the project folder)::

    python main.py                              uses the SQL Server database from database.ini
    python main.py --database HealthFitnessTrackerDemo --seed
                                                a separate SQL Server demo database with sample data
    python main.py --sqlite                     uses the local SQLite file data/fitness_tracker.db
    python main.py --db data/demo.db --seed     a separate SQLite demo file with sample data
    python -m fitness_tracker --version
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import APP_NAME, __version__
from .config import DB_PATH_ENV_VAR, LOG_DIR, DatabaseSettings, default_db_path, load_database_settings

log = logging.getLogger("fitness_tracker")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="fitness_tracker", description=f"{APP_NAME} - desktop diary for "
                                     "workouts, meals, body weight and goals.")
    parser.add_argument("--server", default=None,
                        help=r"SQL Server instance, e.g. .\SQLEXPRESS (default: database.ini)")
    parser.add_argument("--database", default=None,
                        help="SQL Server database name (default: database.ini, HealthFitnessTracker)")
    parser.add_argument("--sqlite", action="store_true",
                        help="use the local SQLite file data/fitness_tracker.db instead of SQL Server")
    parser.add_argument("--db", type=Path, default=None,
                        help=f"use this SQLite database file instead of SQL Server (or set ${DB_PATH_ENV_VAR})")
    parser.add_argument("--import-sqlite", type=Path, default=None, metavar="FILE",
                        help="copy the records of a SQLite diary into the empty SQL Server database, then start")
    parser.add_argument("--seed", action="store_true",
                        help="load 8 weeks of sample data if the database is still empty")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    return parser.parse_args(argv)


def setup_logging() -> Path | None:
    """Log warnings and errors to ``logs/fitness_tracker.log`` (rotated at 1 MB)."""
    log.setLevel(logging.INFO)
    handler: logging.Handler
    path: Path | None = LOG_DIR / "fitness_tracker.log"
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=3,
                                      encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()
        path = None
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    log.addHandler(handler)
    return path


def enable_high_dpi() -> None:
    """Make text sharp on high-DPI Windows screens (no effect on other systems)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def _startup_error(message: str) -> None:
    """Report a fatal start-up problem in a message box if Tk works, else on the console."""
    print(message, file=sys.stderr)
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(f"{APP_NAME} could not start", message, parent=root)
        root.destroy()
    except Exception:
        pass


def _open_sqlite(path: Path):
    from .errors import AppError, DatabaseError
    from .services import TrackerService

    try:
        return TrackerService.open(path)
    except AppError as exc:
        raise DatabaseError(f"{exc.message}\n\nDatabase file:\n{Path(path).resolve()}") from exc


def open_service(args: argparse.Namespace, settings: DatabaseSettings | None = None):
    """Open the database chosen by the options and ``database.ini``.

    Returns the service and a notice for the user when SQL Server could not be
    reached and the local SQLite file is used instead (``None`` otherwise).
    """
    from .db_sqlserver import SqlServerDatabase
    from .errors import AppError
    from .services import TrackerService

    if args.db is not None or args.sqlite or os.environ.get(DB_PATH_ENV_VAR, "").strip():
        return _open_sqlite(args.db if args.db is not None else default_db_path()), None
    settings = settings or load_database_settings()
    if settings.engine == "sqlite" and not (args.server or args.database):
        return _open_sqlite(default_db_path()), None
    server = args.server or settings.server
    database = args.database or settings.database
    try:
        db = SqlServerDatabase(server, database, driver=settings.driver, user=settings.user,
                               password=settings.password)
    except AppError as exc:
        if not settings.fallback_to_sqlite or args.import_sqlite is not None:
            raise
        log.warning("SQL Server is not available, using SQLite instead: %s", exc.message)
        print(f"SQL Server is not available, so the local SQLite file is used.\n{exc.message}", file=sys.stderr)
        notice = (f"SQL Server ({server}) is not available, so your records are kept in the local "
                  "SQLite file this time.")
        return _open_sqlite(default_db_path()), notice
    return TrackerService.from_database(db), None


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    log_path = setup_logging()
    log.info("Starting %s %s (Python %s)", APP_NAME, __version__, sys.version.split()[0])

    try:
        import matplotlib

        matplotlib.use("TkAgg")
    except ImportError:
        _startup_error("The matplotlib package is missing.\n\nInstall the requirements first:\n"
                       "    python -m pip install -r requirements.txt")
        return 1

    from .errors import AppError
    from .seed import seed_demo_data

    try:
        service, notice = open_service(args)
    except AppError as exc:
        _startup_error(exc.message)
        return 1
    log.info("Database: %s", service.db_label)

    if args.import_sqlite is not None:
        try:
            counts = service.import_sqlite_diary(args.import_sqlite)
        except AppError as exc:
            service.close()
            _startup_error(exc.message)
            return 1
        print("Imported from SQLite: " + ", ".join(f"{n} {table}" for table, n in counts.items()))

    if args.seed:
        if service.has_log_data():
            print("The database already has records; sample data was not added.", file=sys.stderr)
        else:
            print(f"Sample data loaded: {seed_demo_data(service)}")

    enable_high_dpi()
    try:
        from .ui.app import App

        app = App(service)
    except Exception as exc:
        log.exception("The window could not be created")
        service.close()
        hint = f"\n\nDetails: {log_path}" if log_path else ""
        _startup_error(f"The window could not be created:\n{exc}{hint}")
        return 1
    if notice:
        app.after(800, lambda: app.notify(notice, "warning"))
    app.mainloop()
    log.info("Closed normally")
    return 0


if __name__ == "__main__":
    sys.exit(main())
