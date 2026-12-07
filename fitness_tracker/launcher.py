"""Command-line entry point: parses options, sets up logging and starts the window.

Usage (from the project folder)::

    python main.py                      # normal start, data in data/fitness_tracker.db
    python main.py --db data/demo.db --seed   # separate demo database with 8 weeks of sample data
    python -m fitness_tracker --version
"""
from __future__ import annotations

import argparse
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import APP_NAME, __version__
from .config import DB_PATH_ENV_VAR, LOG_DIR, default_db_path

log = logging.getLogger("fitness_tracker")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="fitness_tracker", description=f"{APP_NAME} - desktop diary for "
                                     "workouts, meals, body weight and goals.")
    parser.add_argument("--db", type=Path, default=None,
                        help=f"database file to use (default: data/fitness_tracker.db, or ${DB_PATH_ENV_VAR})")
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
        handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=3,  # type: ignore[arg-type]
                                      encoding="utf-8")
    except OSError:  # read-only folder: log to the console instead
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

        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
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
    except Exception:  # noqa: BLE001 - nothing more we can do
        pass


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
    from .services import TrackerService

    db_path = args.db if args.db is not None else default_db_path()
    try:
        service = TrackerService.open(db_path)
    except AppError as exc:
        _startup_error(f"{exc.message}\n\nDatabase file:\n{Path(db_path).resolve()}")
        return 1

    if args.seed:
        if service.has_log_data():
            print("The database already has records; sample data was not added.", file=sys.stderr)
        else:
            print(f"Sample data loaded: {seed_demo_data(service)}")

    enable_high_dpi()
    try:
        from .ui.app import App

        app = App(service)
    except Exception as exc:  # noqa: BLE001
        log.exception("The window could not be created")
        service.close()
        hint = f"\n\nDetails: {log_path}" if log_path else ""
        _startup_error(f"The window could not be created:\n{exc}{hint}")
        return 1
    app.mainloop()
    log.info("Closed normally")
    return 0


if __name__ == "__main__":
    sys.exit(main())
