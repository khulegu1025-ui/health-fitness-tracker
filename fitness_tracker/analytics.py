"""Pure analytics: date periods, streaks and goal evaluation (no I/O, easy to test)."""
from __future__ import annotations

import calendar
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .config import ACTIVE_DAY_END_HOUR, ACTIVE_DAY_START_HOUR, WEIGHT_MAINTAIN_TOLERANCE_KG
from .models import Goal, GoalProgress, GoalStatus, GoalType


# --- Date helpers -----------------------------------------------------------------
def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def week_start(d: date) -> date:
    """Monday of the week that contains *d*."""
    return d - timedelta(days=d.weekday())


def week_bounds(d: date) -> tuple[date, date]:
    start = week_start(d)
    return start, start + timedelta(days=6)


def month_bounds(d: date) -> tuple[date, date]:
    last_day = calendar.monthrange(d.year, d.month)[1]
    return d.replace(day=1), d.replace(day=last_day)


def date_range(start: date, end: date) -> list[date]:
    """Every date from *start* to *end* inclusive (empty if end < start)."""
    days = (end - start).days
    return [start + timedelta(days=i) for i in range(days + 1)] if days >= 0 else []


def shift_month(d: date, months: int) -> date:
    """First day of the month *months* away from *d*'s month."""
    index = d.year * 12 + (d.month - 1) + months
    return date(index // 12, index % 12 + 1, 1)


def active_day_fraction(now: datetime) -> float:
    """Share of the active day (06:00-22:00 by default) that has already passed."""
    hours = now.hour + now.minute / 60.0
    span = ACTIVE_DAY_END_HOUR - ACTIVE_DAY_START_HOUR
    return clamp((hours - ACTIVE_DAY_START_HOUR) / span)


def exercise_streak(workout_dates: Iterable[date], today: date) -> int:
    """Consecutive days with at least one workout, ending today (or yesterday).

    Today without a workout does not break the streak yet - the day is not over.
    """
    days = set(workout_dates)
    cursor = today if today in days else today - timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


# --- Goal evaluation ----------------------------------------------------------------
@dataclass(frozen=True)
class GoalContext:
    """The numbers needed to evaluate every goal type at one moment."""

    today: date
    day_fraction: float          # share of the active day already elapsed (0..1)
    burned_today: float
    consumed_today: float
    week_minutes: float          # minutes exercised since Monday
    week_days_elapsed: int       # 1 (Monday) .. 7 (Sunday)
    current_weight: float | None


def evaluate_goal(goal: Goal, ctx: GoalContext) -> GoalProgress:
    """Return progress, status and a human-readable detail for *goal*."""
    evaluators = {
        GoalType.DAILY_BURN: _daily_burn,
        GoalType.WEEKLY_MINUTES: _weekly_minutes,
        GoalType.DAILY_INTAKE: _daily_intake,
        GoalType.TARGET_WEIGHT: _target_weight,
    }
    return evaluators[goal.goal_type](goal, ctx)


def _daily_burn(goal: Goal, ctx: GoalContext) -> GoalProgress:
    target, current = goal.target_value, ctx.burned_today
    fraction = clamp(current / target)
    if current >= target:
        status = GoalStatus.ACHIEVED
        detail = f"{current:,.0f} of {target:,.0f} kcal burned today - goal reached!"
    else:
        status = GoalStatus.ON_TRACK if fraction >= ctx.day_fraction else GoalStatus.BEHIND
        detail = f"{current:,.0f} of {target:,.0f} kcal burned today ({target - current:,.0f} to go)"
    return GoalProgress(goal, current, fraction, status, detail)


def _weekly_minutes(goal: Goal, ctx: GoalContext) -> GoalProgress:
    target, current = goal.target_value, ctx.week_minutes
    fraction = clamp(current / target)
    expected = target * ctx.week_days_elapsed / 7.0
    if current >= target:
        status = GoalStatus.ACHIEVED
    elif current >= expected:
        status = GoalStatus.ON_TRACK
    else:
        status = GoalStatus.BEHIND
    detail = (
        f"{current:,.0f} of {target:,.0f} min this week "
        f"(day {ctx.week_days_elapsed} of 7, about {expected:,.0f} min expected by now)"
    )
    return GoalProgress(goal, current, fraction, status, detail)


def _daily_intake(goal: Goal, ctx: GoalContext) -> GoalProgress:
    limit, current = goal.target_value, ctx.consumed_today
    fraction = clamp(current / limit)
    if current > limit:
        status = GoalStatus.BEHIND
        detail = f"{current:,.0f} kcal eaten today - {current - limit:,.0f} kcal over the {limit:,.0f} kcal limit"
    else:
        status = GoalStatus.ON_TRACK
        detail = f"{current:,.0f} of {limit:,.0f} kcal eaten today ({limit - current:,.0f} kcal left)"
    return GoalProgress(goal, current, fraction, status, detail)


def _target_weight(goal: Goal, ctx: GoalContext) -> GoalProgress:
    current = ctx.current_weight
    target = goal.target_value
    if current is None:
        return GoalProgress(goal, None, 0.0, GoalStatus.NO_DATA, "Log your body weight to track this goal.")

    baseline = goal.baseline_value if goal.baseline_value is not None else current
    total_change = baseline - target

    if abs(total_change) < 1e-9:  # a "maintain my weight" goal
        difference = abs(current - target)
        within = difference <= WEIGHT_MAINTAIN_TOLERANCE_KG
        return GoalProgress(
            goal,
            current,
            1.0 if within else clamp(1 - difference / max(target, 1.0)),
            GoalStatus.ACHIEVED if within else GoalStatus.BEHIND,
            f"{current:.1f} kg now - keeping within {WEIGHT_MAINTAIN_TOLERANCE_KG:g} kg of {target:.1f} kg",
        )

    progress = (baseline - current) / total_change     # may be negative or above 1
    fraction = clamp(progress)
    losing = total_change > 0
    reached = current <= target if losing else current >= target

    if reached:
        status = GoalStatus.ACHIEVED
        detail = f"Target reached: {current:.1f} kg (target {target:.1f} kg, started at {baseline:.1f} kg)"
        return GoalProgress(goal, current, 1.0, status, detail)

    if goal.end_date is not None:
        if ctx.today > goal.end_date:
            status = GoalStatus.BEHIND
        else:
            span = (goal.end_date - goal.start_date).days
            elapsed = (ctx.today - goal.start_date).days
            expected = clamp(elapsed / span) if span > 0 else 1.0
            status = GoalStatus.ON_TRACK if progress >= expected else GoalStatus.BEHIND
    else:
        status = GoalStatus.ON_TRACK if progress >= 0 else GoalStatus.BEHIND

    verb = "lose" if losing else "gain"
    detail = (
        f"{current:.1f} kg now, target {target:.1f} kg - {abs(current - target):.1f} kg to {verb} "
        f"(started at {baseline:.1f} kg)"
    )
    if goal.end_date is not None:
        detail += f", deadline {goal.end_date.isoformat()}"
    return GoalProgress(goal, current, fraction, status, detail)
