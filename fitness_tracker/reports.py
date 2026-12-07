"""Weekly and monthly summary reports: built from the database, shown in the
app as plain text and exported to TXT or CSV files."""
from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

from . import APP_NAME
from .analytics import month_bounds, week_bounds
from .config import WEIGHT_MAINTAIN_TOLERANCE_KG
from .errors import ExportError
from .formatting import fmt_date, fmt_kcal, fmt_minutes, fmt_number, fmt_signed_kcal
from .models import DailyTotals, ExerciseStat, Goal, GoalType

if TYPE_CHECKING:  # pragma: no cover - imported for type hints only
    from .services import TrackerService


class ReportKind(str, Enum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"

    @property
    def label(self) -> str:
        return self.value.capitalize()


def period_bounds(kind: ReportKind, reference: date) -> tuple[date, date]:
    """Monday-Sunday week or first-last day of the month containing *reference*."""
    return week_bounds(reference) if kind is ReportKind.WEEKLY else month_bounds(reference)


@dataclass(frozen=True)
class GoalAchievement:
    goal: str
    target: str
    result: str      # Achieved / Partly achieved / Not achieved / In progress / No data
    detail: str


@dataclass
class PeriodReport:
    """All numbers of one weekly or monthly summary."""

    kind: ReportKind
    start: date
    end: date
    generated_at: datetime
    complete: bool                       # False while the period is still running
    days: list[DailyTotals]              # every elapsed day of the period (zero-filled)
    exercise_stats: list[ExerciseStat]
    weight_start: float | None
    weight_end: float | None
    goals: list[GoalAchievement] = field(default_factory=list)

    # --- totals ------------------------------------------------------------------
    @property
    def elapsed_days(self) -> int:
        return len(self.days)

    @property
    def total_consumed(self) -> float:
        return sum(d.consumed for d in self.days)

    @property
    def total_burned(self) -> float:
        return sum(d.burned for d in self.days)

    @property
    def total_net(self) -> float:
        return self.total_consumed - self.total_burned

    @property
    def total_minutes(self) -> float:
        return sum(d.minutes for d in self.days)

    @property
    def workouts(self) -> int:
        return sum(d.workouts for d in self.days)

    @property
    def meals(self) -> int:
        return sum(d.meals for d in self.days)

    @property
    def active_days(self) -> int:
        return sum(1 for d in self.days if d.workouts)

    @property
    def logged_days(self) -> int:
        return sum(1 for d in self.days if d.has_records)

    # --- averages (per elapsed day) ---------------------------------------------
    def _per_day(self, total: float) -> float:
        return total / self.elapsed_days if self.elapsed_days else 0.0

    @property
    def avg_consumed(self) -> float:
        return self._per_day(self.total_consumed)

    @property
    def avg_burned(self) -> float:
        return self._per_day(self.total_burned)

    @property
    def avg_net(self) -> float:
        return self._per_day(self.total_net)

    @property
    def avg_minutes(self) -> float:
        return self._per_day(self.total_minutes)

    # --- highlights ---------------------------------------------------------------
    @property
    def best_day(self) -> DailyTotals | None:
        """Day with the most calories burned (ties: more minutes, then earlier)."""
        candidates = [d for d in self.days if d.burned > 0]
        if not candidates:
            return None
        return max(candidates, key=lambda d: (d.burned, d.minutes, -d.log_date.toordinal()))

    @property
    def most_frequent_exercise(self) -> ExerciseStat | None:
        return self.exercise_stats[0] if self.exercise_stats else None

    @property
    def weight_change(self) -> float | None:
        if self.weight_start is None or self.weight_end is None:
            return None
        return self.weight_end - self.weight_start

    @property
    def title(self) -> str:
        return f"{self.kind.label} summary: {self.start:%d %b %Y} - {self.end:%d %b %Y}"


# --- Building -------------------------------------------------------------------------
def build_report(service: "TrackerService", kind: ReportKind, reference: date) -> PeriodReport:
    """Collect every number of the report for the period containing *reference*."""
    start, end = period_bounds(kind, reference)
    today = service.today()
    last = min(end, today)
    if last >= start:
        days = service.day_totals(start, last)
        stats = service.exercise_breakdown(start, last)
        weights = service.weight_series(start, last)
    else:
        days, stats, weights = [], [], []
    report = PeriodReport(
        kind=kind,
        start=start,
        end=end,
        generated_at=service.now(),
        complete=end < today,
        days=days,
        exercise_stats=stats,
        weight_start=weights[0][1] if weights else None,
        weight_end=weights[-1][1] if weights else None,
    )
    latest_weight = service.logged_weight(last) if last >= start else None
    report.goals = goal_achievements(service.list_goals(active_only=True), report, latest_weight)
    return report


def goal_achievements(
    goals: Iterable[Goal], report: PeriodReport, latest_weight: float | None
) -> list[GoalAchievement]:
    """How well each active goal was met during the report period."""
    results: list[GoalAchievement] = []
    days = report.days
    for goal in goals:
        target = goal.target_value
        label, target_text = goal.goal_type.label, goal.target_text

        if not days:
            results.append(GoalAchievement(label, target_text, "No data", "The period has not started yet."))
            continue

        if goal.goal_type is GoalType.DAILY_BURN:
            hit = sum(1 for d in days if d.burned >= target)
            result = "Achieved" if hit == len(days) else ("Partly achieved" if hit else "Not achieved")
            detail = f"Burn target met on {hit} of {len(days)} days ({hit / len(days):.0%})"

        elif goal.goal_type is GoalType.WEEKLY_MINUTES:
            if report.kind is ReportKind.WEEKLY:
                actual = report.total_minutes
                detail = f"{actual:,.0f} of {target:,.0f} exercise minutes this week"
            else:
                actual = report.total_minutes / (len(days) / 7.0)
                detail = f"Average {actual:,.0f} exercise minutes per week (target {target:,.0f})"
            if actual >= target:
                result = "Achieved"
            else:
                result = "Not achieved" if report.complete else "In progress"

        elif goal.goal_type is GoalType.DAILY_INTAKE:
            meal_days = [d for d in days if d.meals]
            if not meal_days:
                results.append(GoalAchievement(label, target_text, "No data", "No meals were logged."))
                continue
            within = sum(1 for d in meal_days if d.consumed <= target)
            result = "Achieved" if within == len(meal_days) else ("Partly achieved" if within else "Not achieved")
            detail = f"Within the limit on {within} of {len(meal_days)} days with meals logged"

        else:  # target weight
            if latest_weight is None:
                results.append(GoalAchievement(label, target_text, "No data", "No body weight logged yet."))
                continue
            baseline = goal.baseline_value if goal.baseline_value is not None else latest_weight
            if abs(baseline - target) < 1e-9:
                reached = abs(latest_weight - target) <= WEIGHT_MAINTAIN_TOLERANCE_KG
            elif baseline > target:
                reached = latest_weight <= target
            else:
                reached = latest_weight >= target
            result = "Achieved" if reached else "In progress"
            detail = f"Latest weight {latest_weight:.1f} kg (target {target:.1f} kg, started at {baseline:.1f} kg)"

        results.append(GoalAchievement(label, target_text, result, detail))
    return results


# --- Plain-text rendering ---------------------------------------------------------------
_WIDTH = 72


def _section(lines: list[str], title: str) -> None:
    lines.extend(["", title, "-" * _WIDTH])


def _pairs(lines: list[str], pairs: Sequence[tuple[str, str]]) -> None:
    label_width = max(len(label) for label, _ in pairs)
    lines.extend(f"  {label.ljust(label_width)} : {value}" for label, value in pairs)


def render_text(report: PeriodReport) -> str:
    """Render the report as fixed-width plain text (shown in the app and saved as .txt)."""
    lines = [
        "=" * _WIDTH,
        f"{APP_NAME.upper()} - {report.kind.label.upper()} SUMMARY".center(_WIDTH),
        "=" * _WIDTH,
        f"Period    : {fmt_date(report.start)}  to  {fmt_date(report.end)}",
        f"Generated : {report.generated_at:%Y-%m-%d %H:%M}",
    ]
    if not report.complete:
        lines.append("Status    : period still in progress - averages use the days so far")
    if not report.days:
        lines += ["", "This period has not started yet, so there is nothing to report."]
        return "\n".join(lines) + "\n"

    _section(lines, "TOTALS")
    _pairs(
        lines,
        [
            ("Calories consumed", fmt_kcal(report.total_consumed)),
            ("Calories burned", fmt_kcal(report.total_burned)),
            ("Net calories", fmt_signed_kcal(report.total_net)),
            ("Exercise time", f"{fmt_minutes(report.total_minutes)} ({report.total_minutes:,.0f} min)"),
            ("Workouts logged", fmt_number(report.workouts)),
            ("Meals logged", fmt_number(report.meals)),
            ("Active days", f"{report.active_days} of {report.elapsed_days}"),
        ],
    )

    _section(lines, f"DAILY AVERAGES (over {report.elapsed_days} days)")
    _pairs(
        lines,
        [
            ("Calories consumed", fmt_kcal(report.avg_consumed)),
            ("Calories burned", fmt_kcal(report.avg_burned)),
            ("Net calories", fmt_signed_kcal(report.avg_net)),
            ("Exercise minutes", f"{report.avg_minutes:,.1f} min"),
        ],
    )

    _section(lines, "HIGHLIGHTS")
    best = report.best_day
    frequent = report.most_frequent_exercise
    change = report.weight_change
    _pairs(
        lines,
        [
            (
                "Best day",
                f"{fmt_date(best.log_date)} - {fmt_kcal(best.burned)} burned in {fmt_minutes(best.minutes)}"
                if best
                else "No exercise logged",
            ),
            (
                "Most frequent exercise",
                f"{frequent.name} ({frequent.sessions} sessions, {fmt_minutes(frequent.minutes)})"
                if frequent
                else "No exercise logged",
            ),
            (
                "Body weight",
                f"{report.weight_start:.1f} kg -> {report.weight_end:.1f} kg ({change:+.1f} kg)"
                if change is not None and report.weight_start is not None and report.weight_end is not None
                else "Not enough weight entries",
            ),
        ],
    )

    _section(lines, "EXERCISE BREAKDOWN")
    if report.exercise_stats:
        lines.append(f"  {'Exercise':<28}{'Sessions':>10}{'Minutes':>12}{'kcal':>12}")
        for stat in report.exercise_stats:
            lines.append(f"  {stat.name[:27]:<28}{stat.sessions:>10}{stat.minutes:>12,.0f}{stat.calories:>12,.0f}")
    else:
        lines.append("  No exercise logged in this period.")

    _section(lines, "GOAL ACHIEVEMENT")
    if report.goals:
        for item in report.goals:
            lines.append(f"  {item.goal} ({item.target}): {item.result.upper()}")
            lines.append(f"      {item.detail}")
    else:
        lines.append("  No active goals. Set goals on the Goals page.")

    _section(lines, "DAY BY DAY")
    lines.append(f"  {'Date':<16}{'Eaten':>10}{'Burned':>10}{'Net':>10}{'Minutes':>10}{'Workouts':>10}")
    for d in report.days:
        lines.append(
            f"  {d.log_date:%a %d %b}".ljust(18)
            + f"{d.consumed:>10,.0f}{d.burned:>10,.0f}{d.net:>+10,.0f}{d.minutes:>10,.0f}{d.workouts:>10}"
        )
    lines.append("")
    return "\n".join(lines)


# --- Export ----------------------------------------------------------------------------------
def export_text(report: PeriodReport, path: str | Path) -> Path:
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_text(report), encoding="utf-8")
    except OSError as exc:
        raise ExportError(f"Could not write the report to:\n{target}\n\n{exc}") from exc
    return target


def export_csv(report: PeriodReport, path: str | Path) -> Path:
    """Save the report as CSV (opens directly in Excel)."""
    best = report.best_day
    frequent = report.most_frequent_exercise
    rows: list[list[object]] = [
        ["Report", report.title],
        ["Generated", f"{report.generated_at:%Y-%m-%d %H:%M}"],
        ["Complete period", "yes" if report.complete else "no (in progress)"],
        [],
        ["Metric", "Total", "Daily average"],
        ["Calories consumed", round(report.total_consumed, 1), round(report.avg_consumed, 1)],
        ["Calories burned", round(report.total_burned, 1), round(report.avg_burned, 1)],
        ["Net calories", round(report.total_net, 1), round(report.avg_net, 1)],
        ["Exercise minutes", round(report.total_minutes, 1), round(report.avg_minutes, 1)],
        ["Workouts", report.workouts, ""],
        ["Meals", report.meals, ""],
        ["Active days", report.active_days, ""],
        ["Days in period so far", report.elapsed_days, ""],
        [],
        ["Best day", best.log_date.isoformat() if best else "", round(best.burned, 1) if best else ""],
        ["Most frequent exercise", frequent.name if frequent else "", frequent.sessions if frequent else ""],
        ["Weight start (kg)", report.weight_start if report.weight_start is not None else ""],
        ["Weight end (kg)", report.weight_end if report.weight_end is not None else ""],
        [],
        ["Exercise", "Sessions", "Minutes", "Calories burned"],
        *[[s.name, s.sessions, round(s.minutes, 1), round(s.calories, 1)] for s in report.exercise_stats],
        [],
        ["Goal", "Target", "Result", "Detail"],
        *[[g.goal, g.target, g.result, g.detail] for g in report.goals],
        [],
        ["Date", "Calories consumed", "Calories burned", "Net calories", "Exercise minutes", "Workouts", "Meals",
         "Weight (kg)"],
        *[
            [d.log_date.isoformat(), round(d.consumed, 1), round(d.burned, 1), round(d.net, 1), round(d.minutes, 1),
             d.workouts, d.meals, "" if d.weight_kg is None else d.weight_kg]
            for d in report.days
        ],
    ]
    return write_csv(path, rows)


def write_csv(path: str | Path, rows: Iterable[Sequence[object]]) -> Path:
    """Write rows to a UTF-8 CSV file (with BOM so Excel detects the encoding)."""
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", newline="", encoding="utf-8-sig") as handle:
            csv.writer(handle).writerows(rows)
    except OSError as exc:
        raise ExportError(f"Could not write the CSV file to:\n{target}\n\n{exc}") from exc
    return target
