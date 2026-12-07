"""Domain model: enumerations and plain data classes shared by every layer."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Literal, TypeVar

from .config import DEFAULT_MINUTES_PER_KM, DEFAULT_SECONDS_PER_REP


# --- Enumerations -------------------------------------------------------------
class TrackingType(str, Enum):
    """How an exercise is measured when it is logged."""

    REPS = "reps"
    DISTANCE = "distance"
    DURATION = "duration"

    @property
    def label(self) -> str:
        return _TRACKING_LABELS[self.value]

    @property
    def unit(self) -> str:
        """The unit a *calories per unit* basis refers to (rep, km or min)."""
        return _TRACKING_UNITS[self.value]


class CalorieBasis(str, Enum):
    """How the calories burned by an exercise are calculated."""

    MET = "met"
    PER_UNIT = "per_unit"

    @property
    def label(self) -> str:
        return "MET value" if self is CalorieBasis.MET else "Calories per unit"


class MealType(str, Enum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"

    @property
    def label(self) -> str:
        return self.value.capitalize()


class GoalType(str, Enum):
    DAILY_BURN = "daily_burn"
    WEEKLY_MINUTES = "weekly_minutes"
    TARGET_WEIGHT = "target_weight"
    DAILY_INTAKE = "daily_intake"

    @property
    def label(self) -> str:
        return _GOAL_LABELS[self.value]

    @property
    def unit(self) -> str:
        return _GOAL_UNITS[self.value]


class GoalStatus(str, Enum):
    ACHIEVED = "Achieved"
    ON_TRACK = "On track"
    BEHIND = "Behind"
    NO_DATA = "No data"

    @property
    def label(self) -> str:
        return self.value


_TRACKING_LABELS = {"reps": "Reps x sets", "distance": "Distance (km)", "duration": "Duration (min)"}
_TRACKING_UNITS = {"reps": "rep", "distance": "km", "duration": "min"}
_GOAL_LABELS = {
    "daily_burn": "Daily calorie burn",
    "weekly_minutes": "Weekly exercise minutes",
    "target_weight": "Target body weight",
    "daily_intake": "Daily calorie intake limit",
}
_GOAL_UNITS = {
    "daily_burn": "kcal/day",
    "weekly_minutes": "min/week",
    "target_weight": "kg",
    "daily_intake": "kcal/day",
}

E = TypeVar("E", bound=Enum)


def from_label(enum_cls: type[E], label: str) -> E:
    """Return the member of *enum_cls* whose ``label`` equals *label* (for combo boxes)."""
    for member in enum_cls:
        if getattr(member, "label", None) == label:
            return member
    raise ValueError(f"Unknown {enum_cls.__name__} label: {label!r}")


def describe_amount(
    tracking_type: TrackingType,
    sets: int | None,
    reps: int | None,
    distance_km: float | None,
    duration_min: float | None,
) -> str:
    """Human-readable amount of an exercise entry, e.g. ``4 x 10 reps`` or ``2.50 km``."""
    if tracking_type is TrackingType.REPS:
        return f"{sets or 1} x {reps or 0} reps"
    if tracking_type is TrackingType.DISTANCE:
        return f"{distance_km or 0:.2f} km"
    return f"{duration_min or 0:g} min"


# --- Data classes ---------------------------------------------------------------
@dataclass
class Exercise:
    """An exercise definition in the user's custom library."""

    name: str
    tracking_type: TrackingType
    calorie_basis: CalorieBasis
    met_value: float | None = None
    calories_per_unit: float | None = None
    seconds_per_rep: float = DEFAULT_SECONDS_PER_REP
    minutes_per_km: float = DEFAULT_MINUTES_PER_KM
    description: str = ""
    id: int | None = None

    @property
    def basis_text(self) -> str:
        """Short description of the calorie basis, e.g. ``MET 9.8`` or ``0.2 kcal / rep``."""
        if self.calorie_basis is CalorieBasis.MET:
            return f"MET {self.met_value:g}" if self.met_value is not None else "MET ?"
        if self.calories_per_unit is None:
            return "kcal ?"
        return f"{self.calories_per_unit:g} kcal / {self.tracking_type.unit}"

    @property
    def pace_text(self) -> str:
        """How minutes are estimated when no duration is entered."""
        if self.tracking_type is TrackingType.REPS:
            return f"{self.seconds_per_rep:g} s / rep"
        if self.tracking_type is TrackingType.DISTANCE:
            return f"{self.minutes_per_km:g} min / km"
        return "entered"


@dataclass(frozen=True)
class ExerciseMetrics:
    """Calculated result for one exercise entry."""

    minutes: float
    calories: float
    duration_estimated: bool
    weight_kg: float


@dataclass
class ExerciseEntry:
    """One logged exercise on one day."""

    id: int
    log_date: date
    exercise_id: int
    exercise_name: str
    tracking_type: TrackingType
    sets: int | None
    reps: int | None
    distance_km: float | None
    duration_min: float
    duration_estimated: bool
    calories_burned: float
    weight_kg_used: float
    notes: str = ""

    @property
    def amount_text(self) -> str:
        return describe_amount(self.tracking_type, self.sets, self.reps, self.distance_km, self.duration_min)


@dataclass
class MealEntry:
    """One logged meal on one day."""

    id: int
    log_date: date
    name: str
    meal_type: MealType
    calories: float
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    notes: str = ""

    @property
    def macros_text(self) -> str:
        parts = [
            f"{label} {value:g} g"
            for label, value in (("P", self.protein_g), ("C", self.carbs_g), ("F", self.fat_g))
            if value is not None
        ]
        return "  ".join(parts)


@dataclass
class Goal:
    """A user goal. Only one goal per type can be active at a time."""

    goal_type: GoalType
    target_value: float
    start_date: date
    end_date: date | None = None
    baseline_value: float | None = None   # starting body weight for weight goals
    is_active: bool = True
    notes: str = ""
    id: int | None = None

    @property
    def target_text(self) -> str:
        decimals = 1 if self.goal_type is GoalType.TARGET_WEIGHT else 0
        return f"{self.target_value:,.{decimals}f} {self.goal_type.unit}"


@dataclass(frozen=True)
class GoalProgress:
    """Progress of one goal at one moment, ready for display."""

    goal: Goal
    current_value: float | None
    fraction: float          # 0.0 - 1.0, drives the progress bar
    status: GoalStatus
    detail: str


@dataclass
class DailyTotals:
    """Aggregated numbers for one calendar day."""

    log_date: date
    workouts: int = 0
    minutes: float = 0.0
    burned: float = 0.0
    meals: int = 0
    consumed: float = 0.0
    weight_kg: float | None = None
    has_notes: bool = False

    @property
    def net(self) -> float:
        """Net calories = consumed - burned."""
        return self.consumed - self.burned

    @property
    def has_records(self) -> bool:
        return bool(self.workouts or self.meals or self.weight_kg is not None or self.has_notes)


@dataclass
class DaySummary:
    """Everything recorded on one day (used by the calendar and log views)."""

    log_date: date
    exercises: list[ExerciseEntry] = field(default_factory=list)
    meals: list[MealEntry] = field(default_factory=list)
    weight_kg: float | None = None
    notes: str = ""

    @property
    def total_minutes(self) -> float:
        return sum(e.duration_min for e in self.exercises)

    @property
    def total_burned(self) -> float:
        return sum(e.calories_burned for e in self.exercises)

    @property
    def total_consumed(self) -> float:
        return sum(m.calories for m in self.meals)

    @property
    def net_calories(self) -> float:
        return self.total_consumed - self.total_burned

    @property
    def total_protein(self) -> float:
        return sum(m.protein_g or 0 for m in self.meals)

    @property
    def total_carbs(self) -> float:
        return sum(m.carbs_g or 0 for m in self.meals)

    @property
    def total_fat(self) -> float:
        return sum(m.fat_g or 0 for m in self.meals)

    @property
    def has_records(self) -> bool:
        return bool(self.exercises or self.meals or self.weight_kg is not None or self.notes)


@dataclass(frozen=True)
class ExerciseStat:
    """How often and how long one exercise was done in a period."""

    name: str
    sessions: int
    minutes: float
    calories: float


RecordKind = Literal["exercise", "meal"]


@dataclass(frozen=True)
class SearchResult:
    """One row of the search screen (an exercise entry or a meal entry)."""

    kind: RecordKind
    record_id: int
    log_date: date
    name: str
    category: str
    detail: str
    minutes: float | None
    calories: float
