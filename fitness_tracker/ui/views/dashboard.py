"""Dashboard: today's four key numbers with goal progress, recent activity, goals and the last 7 days."""
from __future__ import annotations

from datetime import timedelta
from tkinter import ttk

from ... import charts
from ...formatting import fmt_kcal, fmt_minutes, fmt_number, fmt_short_date, fmt_signed_kcal, fmt_weight
from ...models import GoalProgress, GoalType
from ..base import BaseView
from ..components import Card, EmptyState, GoalProgressRow, StatCard, button
from ..dialogs import edit_exercise_entry
from ..theme import space
from ..widgets import ChartCanvas, Column, DataTable


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


class DashboardView(BaseView):
    title = "Dashboard"
    purpose = "Your day at a glance: calories, exercise and progress towards your goals."
    icon = "dashboard"

    def build(self) -> None:
        self.add_action("Quick Log", self.quick_log, kind="primary",
                        tooltip="Record an exercise for today (Ctrl+N)")
        self.add_action("Log a meal", lambda: self.app.show_view("log", date=self.service.today(), focus="meal"),
                        tooltip="Record a meal for today")

        page = self.content
        page.columnconfigure(0, weight=1, uniform="half")
        page.columnconfigure(1, weight=1, uniform="half")
        gap = space("md")

        # Row 1: the four numbers that matter most today, each with its goal
        cards = ttk.Frame(page)
        cards.grid(row=0, column=0, columnspan=2, sticky="ew")
        specs = (
            ("burned", "Calories burned", "flame", "Energy used by today's exercise."),
            ("eaten", "Calories eaten", "meals", "Energy from today's meals."),
            ("net", "Net calories", "dashboard", "Calories eaten minus calories burned. Negative means you "
                                                 "burned more than you ate."),
            ("minutes", "Exercise minutes", "clock", "Minutes of exercise today; the bar shows this week "
                                                     "against your weekly goal."),
        )
        self.cards: dict[str, StatCard] = {}
        for column, (key, title, icon, tip) in enumerate(specs):
            card = StatCard(cards, title, icon=icon, tooltip=tip, with_progress=True)
            card.grid(row=0, column=column, sticky="nsew",
                      padx=(0 if column == 0 else gap // 2, 0 if column == len(specs) - 1 else gap // 2))
            cards.columnconfigure(column, weight=1, uniform="stat")
            self.cards[key] = card
        self.summary_line = ttk.Label(page, text="", style="Muted.TLabel")
        self.summary_line.grid(row=1, column=0, columnspan=2, sticky="w", pady=(space("sm"), 0))

        # Row 2: recent activity and goals
        self.recent_card = Card(page, title="Recent activity", subtitle="Your last three workouts", icon="log")
        self.recent_card.grid(row=2, column=0, sticky="nsew", padx=(0, gap // 2), pady=(space("lg"), 0))
        assert self.recent_card.actions is not None
        button(self.recent_card.actions, "Open calendar", lambda: self.app.show_view("calendar"), small=True).pack()
        self.recent_table = DataTable(self.recent_card.body, [
            Column("date", "Date", 90), Column("name", "Exercise", 130, stretch=True),
            Column("amount", "Amount", 110), Column("kcal", "kcal", 70, "e", numeric=True),
        ], height=3, empty_title="No activities yet",
            empty_text="Log your first workout and it appears here.",
            empty_action=("Log an activity", self.quick_log), on_activate=self._edit_exercise)
        # Only three rows: the table keeps its natural height instead of stretching to the goals card.
        self.recent_table.pack(fill="x", anchor="n")

        self.goals_card = Card(page, title="Goals", subtitle="Progress right now", icon="goals")
        self.goals_card.grid(row=2, column=1, sticky="nsew", padx=(gap // 2, 0), pady=(space("lg"), 0))
        assert self.goals_card.actions is not None
        button(self.goals_card.actions, "Manage goals", lambda: self.app.show_view("goals"), small=True).pack()

        # Row 3: last 7 days
        chart_card = Card(page, title="Calories burned, last 7 days", subtitle="Hover over a bar to see the day",
                          icon="charts")
        chart_card.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(space("lg"), 0))
        assert chart_card.actions is not None
        button(chart_card.actions, "All progress charts", lambda: self.app.show_view("charts"), small=True).pack()
        self.chart = ChartCanvas(chart_card.body, table_height=7)
        self.chart.pack(fill="both", expand=True)
        page.rowconfigure(3, weight=1, minsize=space("xxl") * 7)

    # -- actions
    def quick_log(self) -> None:
        self.app.show_view("log", date=self.service.today(), focus="exercise")

    def new_entry(self) -> None:
        self.quick_log()

    def refresh(self) -> None:
        service = self.service
        today = service.today()
        self.header.set_purpose(f"{today:%A %d %B %Y}. Your day at a glance: calories, exercise and goals.")
        day = service.get_day(today)
        progress = service.goal_progress()
        by_type: dict[GoalType, GoalProgress] = {item.goal.goal_type: item for item in progress}

        burn = by_type.get(GoalType.DAILY_BURN)
        self.cards["burned"].set(
            fmt_kcal(day.total_burned),
            f"{_plural(len(day.exercises), 'workout')}  ·  goal {burn.goal.target_text}" if burn
            else f"{_plural(len(day.exercises), 'workout')}  ·  no daily goal yet",
            fraction=burn.fraction if burn else None, status=burn.status if burn else None)
        intake = by_type.get(GoalType.DAILY_INTAKE)
        self.cards["eaten"].set(
            fmt_kcal(day.total_consumed),
            f"{_plural(len(day.meals), 'meal')}  ·  limit {intake.goal.target_text}" if intake
            else f"{_plural(len(day.meals), 'meal')}  ·  no daily limit set",
            fraction=intake.fraction if intake else None, status=intake.status if intake else None)
        self.cards["net"].set(fmt_signed_kcal(day.net_calories), "eaten minus burned")
        minutes = by_type.get(GoalType.WEEKLY_MINUTES)
        week_text = (f"today  ·  {minutes.current_value or 0:,.0f} of {minutes.goal.target_value:,.0f} min this week"
                     if minutes else "today  ·  no weekly goal yet")
        self.cards["minutes"].set(
            fmt_minutes(day.total_minutes), week_text,
            fraction=minutes.fraction if minutes else None, status=minutes.status if minutes else None)

        streak = service.current_streak()
        latest = service.latest_weight()
        weight = (f"body weight {fmt_weight(latest)}" if latest is not None
                  else f"default body weight {fmt_number(service.default_weight(), 1)} kg")
        self.summary_line.configure(text=f"Exercise streak: {_plural(streak, 'day')} in a row  ·  {weight}")

        # Recent activity
        recent = service.recent_exercise_entries(3)
        self.recent_table.set_rows(
            (str(e.id), (fmt_short_date(e.log_date), e.exercise_name, e.amount_text, f"{e.calories_burned:,.0f}"))
            for e in recent
        )

        # Goals
        for child in self.goals_card.body.winfo_children():
            child.destroy()
        if progress:
            for item in progress:
                GoalProgressRow(self.goals_card.body, item).pack(fill="x")
        else:
            EmptyState(self.goals_card.body, icon="goals", title="No goals yet",
                       text="Set a target for calories or exercise minutes to see your progress here.",
                       action_text="Set a goal", command=lambda: self.app.show_view("goals")).pack(
                expand=True, pady=space("sm"))

        # Chart
        days = service.day_totals(today - timedelta(days=6), today)
        if any(d.burned > 0 for d in days):
            burn_goal = burn.goal.target_value if burn else None
            self.chart.set_chart(charts.calories_burned_chart(days, burn_goal, size=(7.6, 2.6), compact=True))
        else:
            self.chart.show_empty(icon="charts", title="Nothing to chart yet",
                                  text="Exercise you log in the last 7 days appears here as bars.",
                                  action_text="Log an activity", command=self.quick_log)

    def _edit_exercise(self, iid: str) -> None:
        if edit_exercise_entry(self, self.service, int(iid)):
            self.notify("Exercise entry updated")
            self.data_changed()
            self.refresh()
