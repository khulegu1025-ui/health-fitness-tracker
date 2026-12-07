"""Pure calorie and duration calculations (no database, no UI).

Calories burned for exercises with a MET value use the standard formula::

    calories = MET x body weight (kg) x duration (hours)

MET (metabolic equivalent of task) values come from the Compendium of Physical
Activities. An exercise may instead burn a fixed number of calories per unit
(per rep, per km or per minute).

When the user does not enter a duration, it is estimated:

* reps-based:     sets x reps x seconds-per-rep / 60
* distance-based: distance (km) x minutes-per-km
"""
from __future__ import annotations

from .models import CalorieBasis, Exercise, ExerciseMetrics, TrackingType


def met_calories(met: float, weight_kg: float, minutes: float) -> float:
    """Calories burned for *minutes* of activity at the given MET value."""
    return met * weight_kg * (minutes / 60.0)


def estimate_minutes(
    exercise: Exercise, *, sets: int | None, reps: int | None, distance_km: float | None
) -> float:
    """Estimate active minutes for a rep- or distance-based exercise."""
    if exercise.tracking_type is TrackingType.REPS:
        return (sets or 1) * (reps or 0) * exercise.seconds_per_rep / 60.0
    if exercise.tracking_type is TrackingType.DISTANCE:
        return (distance_km or 0.0) * exercise.minutes_per_km
    raise ValueError("Duration-based exercises need an explicit duration.")


def units_performed(
    exercise: Exercise,
    *,
    sets: int | None,
    reps: int | None,
    distance_km: float | None,
    minutes: float,
) -> float:
    """Amount of work in the exercise's own unit: total reps, km or minutes."""
    if exercise.tracking_type is TrackingType.REPS:
        return float((sets or 1) * (reps or 0))
    if exercise.tracking_type is TrackingType.DISTANCE:
        return float(distance_km or 0.0)
    return float(minutes)


def calories_burned(exercise: Exercise, *, weight_kg: float, minutes: float, units: float) -> float:
    """Calories burned using the exercise's calorie basis."""
    if exercise.calorie_basis is CalorieBasis.MET:
        if exercise.met_value is None:
            raise ValueError(f"Exercise '{exercise.name}' has no MET value.")
        return met_calories(exercise.met_value, weight_kg, minutes)
    if exercise.calories_per_unit is None:
        raise ValueError(f"Exercise '{exercise.name}' has no calories-per-unit value.")
    return exercise.calories_per_unit * units


def compute_metrics(
    exercise: Exercise,
    *,
    weight_kg: float,
    sets: int | None = None,
    reps: int | None = None,
    distance_km: float | None = None,
    duration_min: float | None = None,
) -> ExerciseMetrics:
    """Calculate minutes and calories for one entry.

    An entered *duration_min* always wins; otherwise minutes are estimated from
    reps or distance. Inputs are assumed to be validated already.
    """
    if duration_min is not None:
        minutes, estimated = float(duration_min), False
    else:
        minutes = estimate_minutes(exercise, sets=sets, reps=reps, distance_km=distance_km)
        estimated = True
    units = units_performed(exercise, sets=sets, reps=reps, distance_km=distance_km, minutes=minutes)
    calories = calories_burned(exercise, weight_kg=weight_kg, minutes=minutes, units=units)
    return ExerciseMetrics(
        minutes=round(minutes, 2),
        calories=round(calories, 1),
        duration_estimated=estimated,
        weight_kg=weight_kg,
    )
