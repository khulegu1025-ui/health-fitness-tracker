"""Shared test fixtures."""
from __future__ import annotations

import os
from datetime import date, datetime

from fitness_tracker.models import CalorieBasis, Exercise, TrackingType
from fitness_tracker.services import TrackerService

NOW = datetime(2026, 12, 5, 15, 0)
TODAY = NOW.date()
SQLSERVER_TEST_ENV_VAR = "FITNESS_TRACKER_TEST_SQLSERVER"
SQLSERVER_TEST_DATABASE = "HealthFitnessTracker_Test"


class FixedClock:
    """A clock the tests can move forward or backward."""

    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def make_service(*, starter: bool = False, clock: FixedClock | None = None) -> TrackerService:
    """A fresh, empty service. No starter exercises unless asked, to keep tests explicit.

    Uses an in-memory SQLite database. When ``FITNESS_TRACKER_TEST_SQLSERVER`` names a
    SQL Server instance, the same tests run against the ``HealthFitnessTracker_Test``
    database on that server instead (its tables are recreated for every test).
    """
    server = os.environ.get(SQLSERVER_TEST_ENV_VAR, "").strip()
    if not server:
        return TrackerService.open(":memory:", starter_exercises=starter, clock=clock or FixedClock())
    from fitness_tracker.db_sqlserver import SqlServerDatabase

    db = SqlServerDatabase(server, SQLSERVER_TEST_DATABASE)
    db.drop_tables()
    return TrackerService.from_database(db, starter_exercises=starter, clock=clock or FixedClock())


def add_exercise(service: TrackerService, name: str = "Running", **overrides) -> Exercise:
    defaults = {
        "Running": dict(tracking_type=TrackingType.DISTANCE, calorie_basis=CalorieBasis.MET, met_value=9.8,
                        minutes_per_km=6.0),
        "Push-ups": dict(tracking_type=TrackingType.REPS, calorie_basis=CalorieBasis.MET, met_value=3.8,
                         seconds_per_rep=3.0),
        "Plank": dict(tracking_type=TrackingType.DURATION, calorie_basis=CalorieBasis.MET, met_value=3.8),
        "Jumping jacks": dict(tracking_type=TrackingType.REPS, calorie_basis=CalorieBasis.PER_UNIT,
                              calories_per_unit=0.2, seconds_per_rep=1.0),
    }.get(name, dict(tracking_type=TrackingType.DURATION, calorie_basis=CalorieBasis.MET, met_value=5.0))
    defaults.update(overrides)
    return service.save_exercise(Exercise(name=name, **defaults))


def d(text: str) -> date:
    return date.fromisoformat(text)
