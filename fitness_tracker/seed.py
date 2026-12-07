"""Starter exercise library and optional demo data (clearly separate from real use).

* :func:`add_starter_exercises` runs automatically for a brand-new database, so
  the exercise picker is never empty. Users can edit or delete these exercises.
* :func:`seed_demo_data` fills the last eight weeks with realistic sample logs,
  body weights and goals, for demonstrations. Run it with ``python main.py
  --seed`` or *File > Load sample data*. It refuses to touch a database that
  already contains logs, so real data is never mixed with demo data.

MET values are taken from the Compendium of Physical Activities (Ainsworth et
al.); they are typical values, not medical advice.
"""
from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from .errors import DataIntegrityError
from .models import CalorieBasis, Exercise, GoalType, MealType, TrackingType

if TYPE_CHECKING:  # pragma: no cover
    from .services import TrackerService

_REPS, _DIST, _DUR = TrackingType.REPS, TrackingType.DISTANCE, TrackingType.DURATION
_MET, _PER_UNIT = CalorieBasis.MET, CalorieBasis.PER_UNIT

STARTER_EXERCISES: tuple[Exercise, ...] = (
    Exercise("Push-ups", _REPS, _MET, met_value=3.8, seconds_per_rep=3.0,
             description="Bodyweight push-ups, moderate effort."),
    Exercise("Squats", _REPS, _MET, met_value=5.0, seconds_per_rep=3.0, description="Bodyweight squats."),
    Exercise("Sit-ups", _REPS, _MET, met_value=3.8, seconds_per_rep=3.0, description="Sit-ups or crunches."),
    Exercise("Pull-ups", _REPS, _MET, met_value=8.0, seconds_per_rep=4.0, description="Vigorous calisthenics."),
    Exercise("Jumping jacks", _REPS, _PER_UNIT, calories_per_unit=0.2, seconds_per_rep=1.0,
             description="Example of a calories-per-rep exercise."),
    Exercise("Running", _DIST, _MET, met_value=9.8, minutes_per_km=6.0, description="Running at about 10 km/h."),
    Exercise("Walking", _DIST, _MET, met_value=3.5, minutes_per_km=12.0, description="Brisk walk, about 5 km/h."),
    Exercise("Cycling", _DIST, _MET, met_value=8.0, minutes_per_km=3.0, description="Cycling at about 20 km/h."),
    Exercise("Plank", _DUR, _MET, met_value=3.8, description="Core hold."),
    Exercise("Jump rope", _DUR, _MET, met_value=11.8, description="Moderate pace, 100-120 skips per minute."),
    Exercise("Yoga", _DUR, _MET, met_value=2.5, description="Hatha yoga."),
    Exercise("Swimming", _DUR, _MET, met_value=5.8, description="Freestyle, light to moderate effort."),
)

# (name, kcal, protein g, carbs g, fat g)
DEMO_MEALS: dict[MealType, tuple[tuple[str, int, float, float, float], ...]] = {
    MealType.BREAKFAST: (
        ("Oatmeal with banana", 350, 10, 62, 6),
        ("Scrambled eggs and toast", 420, 22, 30, 22),
        ("Greek yogurt with berries", 250, 18, 30, 5),
        ("Avocado toast", 380, 10, 36, 22),
    ),
    MealType.LUNCH: (
        ("Chicken rice bowl", 650, 40, 75, 15),
        ("Tuna salad sandwich", 520, 30, 45, 22),
        ("Beef noodle soup", 600, 32, 70, 18),
        ("Veggie burrito", 580, 20, 80, 18),
    ),
    MealType.DINNER: (
        ("Salmon with vegetables", 560, 38, 25, 30),
        ("Pasta bolognese", 720, 35, 85, 24),
        ("Tofu stir-fry", 480, 25, 50, 18),
        ("Grilled chicken and potatoes", 640, 45, 55, 22),
    ),
    MealType.SNACK: (
        ("Apple", 95, 0.5, 25, 0.3),
        ("Protein bar", 210, 20, 22, 7),
        ("Almonds (30 g)", 170, 6, 6, 15),
        ("Banana", 105, 1.3, 27, 0.4),
    ),
}

WorkoutPlan = tuple[str, int, Callable[[random.Random], dict[str, Any]]]

# (exercise name, relative frequency, amount generator)
DEMO_WORKOUTS: tuple[WorkoutPlan, ...] = (
    ("Running", 5, lambda r: {"distance_km": round(r.uniform(3, 8), 1)}),
    ("Walking", 4, lambda r: {"distance_km": round(r.uniform(2, 6), 1)}),
    ("Cycling", 3, lambda r: {"distance_km": round(r.uniform(8, 25), 1)}),
    ("Push-ups", 3, lambda r: {"sets": r.randint(3, 5), "reps": r.randint(10, 20)}),
    ("Squats", 2, lambda r: {"sets": r.randint(3, 4), "reps": r.randint(15, 25)}),
    ("Plank", 2, lambda r: {"duration_min": float(r.choice([2, 3, 4, 5]))}),
    ("Yoga", 2, lambda r: {"duration_min": float(r.choice([20, 30, 45]))}),
    ("Jump rope", 1, lambda r: {"duration_min": float(r.choice([10, 15, 20]))}),
    ("Swimming", 1, lambda r: {"duration_min": float(r.choice([25, 30, 40]))}),
    ("Jumping jacks", 1, lambda r: {"sets": r.randint(2, 4), "reps": r.choice([30, 40, 50])}),
)

DEMO_NOTES = ("Felt strong today", "Easy pace", "Morning session", "With a friend", "Tired legs")


@dataclass(frozen=True)
class SeedSummary:
    days: int
    workouts: int
    meals: int
    weights: int
    goals: int

    def __str__(self) -> str:
        return (
            f"{self.days} days of sample data: {self.workouts} workouts, {self.meals} meals, "
            f"{self.weights} weigh-ins and {self.goals} goals."
        )


def add_starter_exercises(service: "TrackerService") -> int:
    """Add any starter exercise whose name is not in the library yet."""
    existing = {exercise.name.lower() for exercise in service.list_exercises()}
    added = 0
    with service.db.transaction():
        for template in STARTER_EXERCISES:
            if template.name.lower() not in existing:
                service.save_exercise(replace(template, id=None))
                added += 1
    return added


def seed_demo_data(service: "TrackerService", *, days: int = 56, seed: int = 7) -> SeedSummary:
    """Fill the last *days* days with reproducible sample data (empty databases only)."""
    if service.has_log_data():
        raise DataIntegrityError(
            "Sample data can only be loaded into an empty database, so it never mixes with your own logs."
        )
    rng = random.Random(seed)
    today = service.today()
    start = today - timedelta(days=days - 1)
    weight = 78.0
    workouts = meals = weigh_ins = 0

    with service.db.transaction():
        add_starter_exercises(service)
        by_name = {exercise.name: exercise for exercise in service.list_exercises()}
        service.set_default_weight(weight)
        names = [plan[0] for plan in DEMO_WORKOUTS]
        weights = [plan[1] for plan in DEMO_WORKOUTS]
        makers = {plan[0]: plan[2] for plan in DEMO_WORKOUTS}

        for offset in range(days):
            day = start + timedelta(days=offset)
            weight += rng.uniform(-0.28, 0.12)
            if offset % 3 == 0 or day == today:
                service.set_body_weight(day, round(weight, 1))
                weigh_ins += 1

            meal_types = [MealType.BREAKFAST, MealType.LUNCH]
            if day != today:
                meal_types.append(MealType.DINNER)
            if rng.random() < 0.6:
                meal_types.append(MealType.SNACK)
            for meal_type in meal_types:
                name, kcal, protein, carbs, fat = rng.choice(DEMO_MEALS[meal_type])
                service.log_meal(day, name, meal_type, kcal + rng.randint(-40, 40),
                                 protein_g=protein, carbs_g=carbs, fat_g=fat)
                meals += 1

            if rng.random() < 0.72:  # roughly two rest days a week
                for _ in range(1 if rng.random() < 0.65 else 2):
                    exercise_name = rng.choices(names, weights=weights)[0]
                    note = rng.choice(DEMO_NOTES) if rng.random() < 0.2 else ""
                    service.log_exercise(day, by_name[exercise_name].id, notes=note,
                                         **makers[exercise_name](rng))
                    workouts += 1

        service.create_goal(GoalType.DAILY_BURN, 350, notes="Sample goal")
        service.create_goal(GoalType.WEEKLY_MINUTES, 150, notes="WHO guideline: 150 min/week")
        service.create_goal(GoalType.DAILY_INTAKE, 2200, notes="Sample goal")
        service.create_goal(GoalType.TARGET_WEIGHT, 72, start_date=start,
                            end_date=today + timedelta(days=35), notes="Sample goal")

    return SeedSummary(days=days, workouts=workouts, meals=meals, weights=weigh_ins, goals=4)
