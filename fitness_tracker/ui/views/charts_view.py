"""Progress Charts: four matplotlib charts with a period picker, a table view and PNG export."""
from __future__ import annotations

import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk

from ... import charts
from ...analytics import shift_month
from ...errors import ValidationError
from ...models import GoalType
from ..base import BaseView
from ..components import Card, FieldGroup, FormField, auto_wrap
from ..theme import space
from ..widgets import ChartCanvas, DateField, readonly_combobox

PERIODS = ("Last 7 days", "Last 30 days", "Last 12 weeks", "Last 6 months", "This month", "This year",
           "Custom range")
MAX_RANGE_DAYS = 366

CHART_HELP = {
    charts.CHART_KINDS[0]: "Bars show the calories burned by exercise each day; the dashed line is your daily goal.",
    charts.CHART_KINDS[1]: "Bars show exercise minutes per week (Monday to Sunday) against your weekly goal.",
    charts.CHART_KINDS[2]: "Compares calories eaten and burned each day. Net calories are in the table view.",
    charts.CHART_KINDS[3]: "Your logged body weight over time, with your target weight if you set one.",
}


def period_range(period: str, today: date) -> tuple[date, date] | None:
    """Start and end date of a named period (``None`` for the custom range)."""
    if period == "Last 7 days":
        return today - timedelta(days=6), today
    if period == "Last 30 days":
        return today - timedelta(days=29), today
    if period == "Last 12 weeks":
        return today - timedelta(weeks=12) + timedelta(days=1), today
    if period == "Last 6 months":
        return shift_month(today, -5), today
    if period == "This month":
        return today.replace(day=1), today
    if period == "This year":
        return today.replace(month=1, day=1), today
    return None


class ChartsView(BaseView):
    title = "Progress Charts"
    purpose = "See your trends over time. Hover over a bar or point for the exact value."
    icon = "charts"

    def build(self) -> None:
        self.add_action("Save as PNG", self._save_png, kind="primary", tooltip="Save the chart as an image file")
        self.table_var = tk.BooleanVar(value=False)
        table_toggle = ttk.Checkbutton(self.header_actions, text="Show as table", variable=self.table_var,
                                       command=lambda: self.canvas.set_table_mode(self.table_var.get()))
        table_toggle.pack(side="right", padx=(space("sm"), space("sm")))
        page = self.content
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

        controls = Card(page, padding=(space("lg"), space("md")))
        controls.grid(row=0, column=0, sticky="ew", pady=(0, space("md")))
        bar = controls.body
        self.chart_var = tk.StringVar(value=charts.CHART_KINDS[0])
        self.period_var = tk.StringVar(value="Last 30 days")
        self.fields = FieldGroup()
        chart_field = FormField(bar, "Chart", lambda p: readonly_combobox(p, self.chart_var, charts.CHART_KINDS,
                                                                          width=28))
        period_field = FormField(bar, "Period", lambda p: readonly_combobox(p, self.period_var, PERIODS, width=15))
        today = self.service.today()
        self.start_box = self.fields.add(FormField(
            bar, "From", lambda p: DateField(p, initial=today - timedelta(days=29), today_getter=self.service.today,
                                             label="From date", on_change=lambda _d: self._custom_changed()),
            keys=("From date", "From")))
        self.end_box = self.fields.add(FormField(
            bar, "To", lambda p: DateField(p, initial=today, today_getter=self.service.today, label="To date",
                                           on_change=lambda _d: self._custom_changed()),
            keys=("To date", "To")))
        self.start_field: DateField = self.start_box.input  # type: ignore[assignment]
        self.end_field: DateField = self.end_box.input  # type: ignore[assignment]
        self.start_box.watch(self.start_field.var)
        self.end_box.watch(self.end_field.var)
        for column, field in enumerate((chart_field, period_field, self.start_box, self.end_box)):
            field.grid(row=0, column=column, sticky="nw", padx=(0, space("lg")))

        chart_card = Card(page, padding=(space("md"), space("md")))
        chart_card.grid(row=1, column=0, sticky="nsew")
        self.note_label = ttk.Label(chart_card.body, text="", style="CardMuted.TLabel", justify="left")
        self.note_label.pack(side="bottom", anchor="w", fill="x", pady=(space("sm") - 2, 0))
        auto_wrap(self.note_label)
        self.canvas = ChartCanvas(chart_card.body, table_height=14)
        self.canvas.pack(fill="both", expand=True)
        page.rowconfigure(1, minsize=space("xxl") * 10)

        self.chart_var.trace_add("write", lambda *_: self.refresh())
        self.period_var.trace_add("write", lambda *_: self._period_changed())
        self._period_changed(redraw=False)

    def on_show(self, **kwargs: object) -> None:
        kind = kwargs.get("chart")
        if isinstance(kind, str) and kind in charts.CHART_KINDS:
            self.chart_var.set(kind)   # the trace redraws
        else:
            self._period_changed()

    def new_entry(self) -> None:
        self.app.show_view("log", focus="exercise")

    def _period_changed(self, *, redraw: bool = True) -> None:
        span = period_range(self.period_var.get(), self.service.today())
        custom = span is None
        for box, field in ((self.start_box, self.start_field), (self.end_box, self.end_field)):
            field.set_enabled(custom)
            box.set_hint("Example: 2026-11-01" if custom else "Choose “Custom range” to type dates")
        if span is not None:
            self.start_field.set(span[0], notify=False)
            self.end_field.set(span[1], notify=False)
        if redraw:
            self.refresh()

    def _custom_changed(self) -> None:
        if self.period_var.get() == "Custom range":
            self.refresh()

    def _range(self) -> tuple[date, date]:
        start = self.start_field.get()
        end = self.end_field.get()
        assert start is not None and end is not None
        if start > end:
            raise ValidationError("The start date must be on or before the end date.", field="From date")
        if (end - start).days + 1 > MAX_RANGE_DAYS:
            raise ValidationError("Please choose a range of at most one year.", field="From date")
        return start, end

    def refresh(self) -> None:
        with self.guarded(self.fields) as outcome:
            start, end = self._range()
            goals = {g.goal_type: g.target_value for g in self.service.list_goals(active_only=True)}
            kind = self.chart_var.get()
            if kind == charts.CHART_KINDS[0]:
                days = self.service.day_totals(start, end)
                has_data = any(d.burned > 0 for d in days)
                chart = charts.calories_burned_chart(days, goals.get(GoalType.DAILY_BURN))
            elif kind == charts.CHART_KINDS[1]:
                weeks = self.service.weekly_minutes(start, end)
                has_data = any(minutes > 0 for _week, minutes in weeks)
                chart = charts.weekly_minutes_chart(weeks, goals.get(GoalType.WEEKLY_MINUTES))
            elif kind == charts.CHART_KINDS[2]:
                days = self.service.day_totals(start, end)
                has_data = any(d.burned > 0 or d.consumed > 0 for d in days)
                chart = charts.intake_vs_burned_chart(days)
            else:
                series = self.service.weight_series(start, end)
                has_data = bool(series)
                chart = charts.weight_trend_chart(series, goals.get(GoalType.TARGET_WEIGHT))
        if not outcome:
            self.note_label.configure(text="Fix the date marked in red to update the chart.")
            return
        if has_data:
            self.canvas.set_chart(chart)
            self.canvas.set_table_mode(self.table_var.get())
        elif kind == charts.CHART_KINDS[3]:
            self.canvas.show_empty(icon="charts", title="No body weight in this period",
                                   text="Log your weight on the Log Activity page and the trend appears here.",
                                   action_text="Log your weight", command=self.new_entry)
        else:
            self.canvas.show_empty(icon="charts", title="Nothing to chart in this period",
                                   text="Choose a longer period, or log an activity to start your first chart.",
                                   action_text="Log an activity", command=self.new_entry)
        self.note_label.configure(text=CHART_HELP.get(kind, ""))

    def _save_png(self) -> None:
        if self.canvas.chart is None:
            self.notify("There is no chart to save for this period.", "info")
            return
        name = self.canvas.chart.title.lower().replace(" ", "_")
        path = self.ask_save_path("Save chart", f"{name}_{self.service.today():%Y%m%d}.png", ".png", "PNG image")
        if path is None:
            return
        with self.guarded() as outcome:
            charts.save_figure(self.canvas.chart.figure, path)
        if outcome:
            self.notify(f"Chart saved to {path}")
