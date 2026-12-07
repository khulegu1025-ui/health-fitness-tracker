"""Matplotlib chart builders for the Charts page and the dashboard.

The builders only create :class:`matplotlib.figure.Figure` objects (no pyplot,
no Tk), so they are easy to unit test and to save as PNG files. The UI embeds
the figures with ``FigureCanvasTkAgg``.

Every builder returns a :class:`ChartData` that also carries

* ``hover_targets`` - which mark shows which tooltip text (used by the UI), and
* a table view (headers + rows) of the same numbers, so no value can only be
  read from colour.

Design rules followed here: one y-axis per chart (never a dual axis), thin
marks with gaps between bars, a recessive solid hairline grid, neutral text
colours, a legend whenever two series share a chart, and selective direct
labels (only the extreme value and the goal line). The two series colours were
checked with a colour-vision-deficiency validator.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import matplotlib
import matplotlib.dates as mdates
from matplotlib.artist import Artist
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

from .errors import ExportError
from .formatting import fmt_minutes
from .models import DailyTotals

# --- Palette ------------------------------------------------------------------------
@dataclass(frozen=True)
class ChartPalette:
    """Colours of the charts. The UI switches it with :func:`set_palette` for the dark theme."""

    series_1: str = "#257de0"        # blue: single-series charts, "calories consumed"
    series_2: str = "#f47230"        # orange: "calories burned" when compared with consumed
    surface: str = "#ffffff"
    grid: str = "#e7e7e7"
    baseline: str = "#c2c2c2"
    text_primary: str = "#1a2230"
    text_secondary: str = "#566275"
    tooltip_bg: str = "#ffffff"
    tooltip_border: str = "#c5cdd7"


_palette = ChartPalette()


def palette() -> ChartPalette:
    """The palette new charts are drawn with."""
    return _palette


def set_palette(new: ChartPalette) -> None:
    """Use *new* for every chart built from now on (the UI redraws its charts after switching)."""
    global _palette
    _palette = new
    _apply_rc()


def _apply_rc() -> None:
    matplotlib.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"],
            "font.size": 9.5,
            "axes.titlesize": 11,
            "axes.titleweight": "semibold",
            "axes.titlecolor": _palette.text_primary,
            "axes.labelcolor": _palette.text_secondary,
            "xtick.color": _palette.text_secondary,
            "ytick.color": _palette.text_secondary,
            "axes.edgecolor": _palette.baseline,
            "legend.frameon": False,
            "text.color": _palette.text_primary,
        }
    )


_apply_rc()

CHART_KINDS = (
    "Calories burned per day",
    "Exercise minutes per week",
    "Calories consumed vs burned",
    "Body weight trend",
)


@dataclass
class HoverTarget:
    """A mark and the tooltip text(s) to show when the pointer is over it.

    Bars carry one label; a line carries one label per data point.
    """

    artist: Artist
    labels: list[str]


@dataclass
class ChartData:
    title: str
    figure: Figure
    axes: Axes
    hover_targets: list[HoverTarget] = field(default_factory=list)
    table_headers: list[str] = field(default_factory=list)
    table_rows: list[list[str]] = field(default_factory=list)


# --- Shared helpers -------------------------------------------------------------------
def _new_figure(size: tuple[float, float]) -> tuple[Figure, Axes]:
    figure = Figure(figsize=size, dpi=100, facecolor=_palette.surface, layout="constrained")
    axes = figure.add_subplot(111)
    axes.set_facecolor(_palette.surface)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(_palette.baseline)
    axes.grid(axis="y", color=_palette.grid, linewidth=0.8, linestyle="-")
    axes.set_axisbelow(True)
    axes.tick_params(axis="both", length=0, pad=6)
    axes.yaxis.set_major_locator(MaxNLocator(nbins=5, min_n_ticks=3))
    axes.yaxis.set_major_formatter(FuncFormatter(lambda value, _pos: f"{value:,.0f}"))
    return figure, axes


def _title(axes: Axes, title: str, subtitle: str = "") -> None:
    """Left-aligned title with an optional muted subtitle underneath (offsets in points, so any size works)."""
    axes.set_title(title, loc="left", pad=20 if subtitle else 8)
    if subtitle:
        axes.annotate(subtitle, xy=(0, 1), xycoords="axes fraction", xytext=(0, 6), textcoords="offset points",
                      fontsize=8.5, color=_palette.text_secondary, va="bottom", ha="left")


def _empty(axes: Axes, message: str) -> None:
    axes.set_xticks([])
    axes.set_yticks([])
    axes.spines["bottom"].set_visible(False)
    axes.grid(False)
    axes.text(0.5, 0.5, message, transform=axes.transAxes, ha="center", va="center", color=_palette.text_secondary,
              fontsize=11)


def _goal_line(axes: Axes, value: float, label: str) -> None:
    """A thin reference line with a direct label (the goal is a threshold, not data)."""
    axes.axhline(value, color=_palette.text_primary, linewidth=1.2, linestyle=(0, (5, 3)), alpha=0.7, zorder=3)
    # Placed in the right margin, outside the plot, so it can never collide with bars or points.
    axes.annotate(label.replace(" ", "\n", 1), xy=(1, value), xycoords=("axes fraction", "data"),
                  xytext=(6, 0), textcoords="offset points", ha="left", va="center", fontsize=8.5,
                  color=_palette.text_primary, annotation_clip=False)


def _format_date_axis(axes: Axes) -> None:
    locator = mdates.AutoDateLocator(minticks=3, maxticks=8)
    axes.xaxis.set_major_locator(locator)
    # The subtitle already states the exact date range, so the corner offset text is not needed.
    axes.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator, show_offset=False))


def _label_peak(axes: Axes, x: object, y: float, text: str) -> None:
    axes.annotate(text, xy=(x, y), xytext=(0, 5), textcoords="offset points", ha="center", va="bottom",
                  fontsize=8.5, color=_palette.text_primary)


def _headroom(axes: Axes, values: Sequence[float], goal: float | None) -> None:
    top = max([*values, goal or 0, 1])
    axes.set_ylim(0, top * 1.15)


# --- Chart builders -----------------------------------------------------------------
def calories_burned_chart(
    days: Sequence[DailyTotals], daily_goal: float | None = None, *, size: tuple[float, float] = (8.0, 4.2),
    compact: bool = False,
) -> ChartData:
    """Bar chart: calories burned on each day of the range."""
    figure, axes = _new_figure(size)
    title = "Calories burned per day"
    data = ChartData(title, figure, axes, table_headers=["Date", "Calories burned", "Exercise minutes", "Workouts"])
    data.table_rows = [[d.log_date.isoformat(), f"{d.burned:,.0f}", f"{d.minutes:,.0f}", str(d.workouts)]
                       for d in days]
    if not compact:
        _title(axes, title, _range_subtitle(days))
    if not days or not any(d.burned for d in days):
        _empty(axes, "No exercise logged in this range")
        return data

    dates = [d.log_date for d in days]
    values = [d.burned for d in days]
    bars = axes.bar(dates, values, width=0.72, color=_palette.series_1, zorder=2)
    for bar, day in zip(bars, days):
        data.hover_targets.append(HoverTarget(bar, [
            f"{day.log_date:%a %d %b %Y}\n{day.burned:,.0f} kcal burned\n{fmt_minutes(day.minutes)} of exercise"
        ]))
    _headroom(axes, values, daily_goal)
    if daily_goal:
        _goal_line(axes, daily_goal, f"Goal {daily_goal:,.0f} kcal")
    peak = max(days, key=lambda d: d.burned)
    _label_peak(axes, peak.log_date, peak.burned, f"{peak.burned:,.0f}")
    _format_date_axis(axes)
    axes.set_ylabel("Calories burned (kcal)")
    if not compact:
        axes.set_xlabel("Date")
    return data


def weekly_minutes_chart(
    weeks: Sequence[tuple[date, float]], weekly_goal: float | None = None, *, size: tuple[float, float] = (8.0, 4.2)
) -> ChartData:
    """Bar chart: total exercise minutes in each Monday-to-Sunday week."""
    figure, axes = _new_figure(size)
    title = "Exercise minutes per week"
    data = ChartData(title, figure, axes, table_headers=["Week starting", "Exercise minutes"])
    data.table_rows = [[start.isoformat(), f"{minutes:,.0f}"] for start, minutes in weeks]
    subtitle = f"{len(weeks)} weeks, Monday to Sunday" if weeks else ""
    _title(axes, title, subtitle)
    if not weeks or not any(minutes for _, minutes in weeks):
        _empty(axes, "No exercise logged in this range")
        return data

    positions = list(range(len(weeks)))
    values = [minutes for _, minutes in weeks]
    bars = axes.bar(positions, values, width=0.62, color=_palette.series_1, zorder=2)
    for bar, (start, minutes) in zip(bars, weeks):
        label = f"Week of {start:%d %b %Y}\n{minutes:,.0f} min ({fmt_minutes(minutes)})"
        data.hover_targets.append(HoverTarget(bar, [label]))
    step = max(1, len(weeks) // 8)
    axes.set_xticks(positions[::step], [start.strftime("%d %b") for start, _ in weeks][::step])
    _headroom(axes, values, weekly_goal)
    if weekly_goal:
        _goal_line(axes, weekly_goal, f"Goal {weekly_goal:,.0f} min")
    peak_index = max(positions, key=lambda i: values[i])
    _label_peak(axes, peak_index, values[peak_index], f"{values[peak_index]:,.0f}")
    axes.set_ylabel("Exercise (minutes)")
    axes.set_xlabel("Week starting (Monday)")
    return data


def intake_vs_burned_chart(days: Sequence[DailyTotals], *, size: tuple[float, float] = (8.0, 4.2)) -> ChartData:
    """Grouped bar chart: calories consumed next to calories burned for each day."""
    figure, axes = _new_figure(size)
    title = "Calories consumed vs burned"
    data = ChartData(title, figure, axes,
                     table_headers=["Date", "Consumed (kcal)", "Burned (kcal)", "Net (kcal)"])
    data.table_rows = [[d.log_date.isoformat(), f"{d.consumed:,.0f}", f"{d.burned:,.0f}", f"{d.net:+,.0f}"]
                       for d in days]
    _title(axes, title, _range_subtitle(days))
    if not days or not any(d.consumed or d.burned for d in days):
        _empty(axes, "No meals or exercise logged in this range")
        return data

    positions = list(range(len(days)))
    width = 0.38
    consumed = axes.bar([p - width / 2 - 0.01 for p in positions], [d.consumed for d in days], width=width,
                        color=_palette.series_1, label="Consumed", zorder=2)
    burned = axes.bar([p + width / 2 + 0.01 for p in positions], [d.burned for d in days], width=width,
                      color=_palette.series_2, label="Burned", zorder=2)
    for day, bar_in, bar_out in zip(days, consumed, burned):
        text = (f"{day.log_date:%a %d %b %Y}\nConsumed {day.consumed:,.0f} kcal\n"
                f"Burned {day.burned:,.0f} kcal\nNet {day.net:+,.0f} kcal")
        data.hover_targets.append(HoverTarget(bar_in, [text]))
        data.hover_targets.append(HoverTarget(bar_out, [text]))
    step = max(1, len(days) // 10)
    axes.set_xticks(positions[::step], [d.log_date.strftime("%d %b") for d in days][::step])
    _headroom(axes, [max(d.consumed, d.burned) for d in days], None)
    axes.legend(loc="upper left", ncols=2, bbox_to_anchor=(0, 1.0), handlelength=1.0, handleheight=1.0,
                labelcolor=_palette.text_primary)
    axes.set_ylabel("Calories (kcal)")
    axes.set_xlabel("Date")
    return data


def weight_trend_chart(
    series: Sequence[tuple[date, float]], target_weight: float | None = None, *,
    size: tuple[float, float] = (8.0, 4.2),
) -> ChartData:
    """Line chart: logged body weight over time, with the target weight as a reference line."""
    figure, axes = _new_figure(size)
    title = "Body weight trend"
    data = ChartData(title, figure, axes, table_headers=["Date", "Weight (kg)"])
    data.table_rows = [[d.isoformat(), f"{kg:.1f}"] for d, kg in series]
    subtitle = (f"{series[0][0]:%d %b %Y} - {series[-1][0]:%d %b %Y} ({len(series)} weigh-ins)"
                if series else "")
    _title(axes, title, subtitle)
    if not series:
        _empty(axes, "No body weight logged in this range")
        return data

    dates = [d for d, _ in series]
    weights = [kg for _, kg in series]
    (line,) = axes.plot(dates, weights, color=_palette.series_1, linewidth=2, marker="o", markersize=6,
                        markerfacecolor=_palette.series_1, markeredgecolor=_palette.surface, markeredgewidth=1.5, zorder=3)
    line.set_pickradius(8)
    data.hover_targets.append(HoverTarget(line, [f"{d:%a %d %b %Y}\n{kg:.1f} kg" for d, kg in series]))
    low = min([*weights, target_weight or weights[0]])
    high = max([*weights, target_weight or weights[0]])
    pad = max(1.0, (high - low) * 0.15)
    axes.set_ylim(low - pad, high + pad)
    axes.yaxis.set_major_formatter(FuncFormatter(lambda value, _pos: f"{value:,.1f}"))
    if target_weight:
        _goal_line(axes, target_weight, f"Target {target_weight:.1f} kg")
    axes.annotate(f"{weights[-1]:.1f} kg", xy=(dates[-1], weights[-1]), xytext=(0, 9), textcoords="offset points",
                  ha="center", fontsize=8.5, color=_palette.text_primary)
    _format_date_axis(axes)
    axes.set_ylabel("Body weight (kg)")
    axes.set_xlabel("Date")
    return data


def _range_subtitle(days: Sequence[DailyTotals]) -> str:
    if not days:
        return ""
    return f"{days[0].log_date:%d %b %Y} - {days[-1].log_date:%d %b %Y} ({len(days)} days)"


def save_figure(figure: Figure, path: str | Path) -> Path:
    """Save a chart as PNG (or any format matplotlib supports by extension)."""
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(target, dpi=150, facecolor=_palette.surface)
    except (OSError, ValueError) as exc:
        raise ExportError(f"Could not save the chart to:\n{target}\n\n{exc}") from exc
    return target
