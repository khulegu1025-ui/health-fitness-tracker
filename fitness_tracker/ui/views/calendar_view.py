"""Calendar: a month grid with marked days and a side panel for the selected day."""
from __future__ import annotations

from datetime import date
from tkinter import ttk

from ...formatting import fmt_date, fmt_kcal, fmt_minutes, fmt_signed_kcal, fmt_weight
from ...models import DaySummary
from ..base import BaseView
from ..components import Card, auto_wrap, button
from ..dialogs import edit_exercise_entry, edit_meal
from ..theme import px, space
from ..widgets import Column, DataTable, MonthGrid, calendar_legend


def _number(value: float | int | None, decimals: int = 0) -> str:
    if value is None:
        return "–"
    return f"{value:,.{decimals}f}" if decimals else f"{value:,.0f}"


class CalendarView(BaseView):
    title = "Calendar"
    purpose = "See which days have records. Click a day to view, edit or delete what was logged."
    icon = "calendar"

    def build(self) -> None:
        self.add_action("Log this day", lambda: self._open_in_log(self.grid_view.selected), kind="primary",
                        tooltip="Open the selected day in Log Activity to add records (double-click a day)")
        page = self.content
        page.columnconfigure(0, weight=5, uniform="cal")
        page.columnconfigure(1, weight=4, uniform="cal")
        page.rowconfigure(0, weight=1)
        self._day: DaySummary | None = None
        gap = space("md")

        # Left: the month
        month_card = Card(page, padding=(space("lg"), space("md"), space("lg"), space("lg")))
        month_card.grid(row=0, column=0, sticky="nsew", padx=(0, gap // 2))
        nav = ttk.Frame(month_card.body, style="Card.TFrame")
        nav.pack(fill="x", pady=(0, space("sm")))
        button(nav, "‹ Previous", lambda: self.grid_view.change_month(-1), small=True,
               tooltip="Previous month (Page Up)").pack(side="left")
        self.month_label = ttk.Label(nav, text="", style="CardTitle.TLabel", anchor="center")
        self.month_label.pack(side="left", fill="x", expand=True)
        button(nav, "Next ›", lambda: self.grid_view.change_month(1), small=True,
               tooltip="Next month (Page Down)").pack(side="left")
        button(nav, "Today", self.go_today, small=True, tooltip="Jump to today").pack(
            side="left", padx=(space("sm"), 0))
        self.grid_view = MonthGrid(month_card.body, today_getter=self.service.today, on_select=self._show_day,
                                   on_activate=self._open_in_log, on_month_change=self._month_changed,
                                   marker_provider=self.service.month_markers, max_date=None, width=520,
                                   height=360)
        self.grid_view.pack(fill="both", expand=True)
        calendar_legend(month_card.body).pack(anchor="w", pady=(space("md"), 2))
        self.month_summary = ttk.Label(month_card.body, text="", style="CardMuted.TLabel", justify="left")
        self.month_summary.pack(anchor="w", fill="x")
        auto_wrap(self.month_summary)

        # Right: the selected day
        detail = Card(page, title="", icon="calendar", padding=(space("lg"), space("sm"), space("lg"), space("lg")))
        detail.grid(row=0, column=1, sticky="nsew", padx=(gap // 2, 0))
        self.detail_card = detail
        body = detail.body
        body.columnconfigure(0, weight=1)
        totals = ttk.Frame(body, style="Card.TFrame")
        totals.grid(row=0, column=0, sticky="ew")
        self.total_labels: dict[str, ttk.Label] = {}
        for index, name in enumerate(("Eaten", "Burned", "Net", "Exercise", "Weight")):
            row, column = divmod(index, 3)
            ttk.Label(totals, text=name, style="CardMuted.TLabel").grid(row=row * 2, column=column, sticky="w",
                                                                        pady=(space("sm") - 2 if row else 0, 0))
            label = ttk.Label(totals, text="–", style="CardBold.TLabel")
            label.grid(row=row * 2 + 1, column=column, sticky="w")
            self.total_labels[name] = label
        for column in range(3):
            totals.columnconfigure(column, weight=1, uniform="totals")
        self.notes_label = ttk.Label(body, text="", style="CardMuted.TLabel", wraplength=px(320), justify="left")
        self.notes_label.grid(row=1, column=0, sticky="ew", pady=(space("sm"), 0))
        auto_wrap(self.notes_label)

        ttk.Label(body, text="Exercises", style="Section.TLabel").grid(row=2, column=0, sticky="w",
                                                                       pady=(space("md"), space("xs")))
        self.exercise_table = DataTable(body, [
            Column("name", "Exercise", 110, stretch=True), Column("sets", "Sets", 42, "e", numeric=True),
            Column("reps", "Reps", 46, "e", numeric=True), Column("km", "km", 50, "e", numeric=True),
            Column("minutes", "Min", 50, "e", numeric=True), Column("kcal", "kcal", 56, "e", numeric=True),
        ], height=4, empty_text="No exercise on this day.", on_activate=self._edit_exercise)
        self.exercise_table.grid(row=3, column=0, sticky="nsew")
        ttk.Label(body, text="Meals", style="Section.TLabel").grid(row=4, column=0, sticky="w",
                                                                   pady=(space("md"), space("xs")))
        self.meal_table = DataTable(body, [
            Column("name", "Meal", 140, stretch=True), Column("type", "Type", 80),
            Column("kcal", "kcal", 60, "e", numeric=True),
        ], height=4, empty_text="No meals on this day.", on_activate=self._edit_meal)
        self.meal_table.grid(row=5, column=0, sticky="nsew")
        body.rowconfigure(3, weight=1)
        body.rowconfigure(5, weight=1)
        # Selecting a row in one table clears the other, so Edit and Delete act on one clear choice.
        self.exercise_table.bind_select(lambda iid: iid and self.meal_table.clear_selection())
        self.meal_table.bind_select(lambda iid: iid and self.exercise_table.clear_selection())

        buttons = ttk.Frame(body, style="Card.TFrame")
        buttons.grid(row=6, column=0, sticky="ew", pady=(space("md"), 0))
        button(buttons, "Edit", self._edit_selected, small=True,
               tooltip="Change the selected exercise or meal (or double-click it)").pack(side="left")
        button(buttons, "Delete", self._delete_selected, small=True, kind="danger",
               tooltip="Delete the selected exercise or meal").pack(side="left", padx=(space("sm") - 2, 0))
        assert detail.actions is not None
        self.delete_day_button = button(detail.actions, "Delete day", self._delete_day, small=True, kind="danger",
                                        tooltip="Delete everything recorded on this day")
        self.delete_day_button.pack()

        today = self.service.today()
        self.grid_view.select(today, notify=False)
        self.grid_view.show_month(today.year, today.month)

    # -- section life cycle
    def on_show(self, **kwargs: object) -> None:
        target = kwargs.get("date")
        if isinstance(target, date):
            self.grid_view.select(target, notify=False)
        self.refresh()

    def refresh(self) -> None:
        self.grid_view.reload_markers()
        self._month_changed(self.grid_view.year, self.grid_view.month)
        self._show_day(self.grid_view.selected or self.service.today())

    def new_entry(self) -> None:
        self._open_in_log(self.grid_view.selected)

    def go_today(self) -> None:
        self.grid_view.select(self.service.today())

    # -- month
    def _month_changed(self, year: int, month: int) -> None:
        self.month_label.configure(text=date(year, month, 1).strftime("%B %Y"))
        markers = self.grid_view.markers
        if (year, month) != (self.grid_view.year, self.grid_view.month):
            return
        active = sum(1 for m in markers.values() if m.workouts)
        burned = sum(m.burned for m in markers.values())
        minutes = sum(m.minutes for m in markers.values())
        meals = sum(m.meals for m in markers.values())
        self.month_summary.configure(
            text=f"This month: {active} active day{'s' if active != 1 else ''}  ·  {fmt_minutes(minutes)} of "
                 f"exercise  ·  {fmt_kcal(burned)} burned  ·  {meals} meal{'s' if meals != 1 else ''} logged")

    # -- day details
    def _show_day(self, day: date) -> None:
        with self.guarded():
            summary = self.service.get_day(day)
            self._day = summary
            self.detail_card.set_title(fmt_date(day))
            self.total_labels["Eaten"].configure(text=fmt_kcal(summary.total_consumed))
            self.total_labels["Burned"].configure(text=fmt_kcal(summary.total_burned))
            self.total_labels["Net"].configure(text=fmt_signed_kcal(summary.net_calories))
            self.total_labels["Exercise"].configure(text=fmt_minutes(summary.total_minutes))
            self.total_labels["Weight"].configure(text=fmt_weight(summary.weight_kg))
            if summary.notes:
                self.notes_label.configure(text=f"Notes: {summary.notes}")
            elif not summary.has_records:
                self.notes_label.configure(text="Nothing recorded on this day. Use “Log this day” to add records.")
            else:
                self.notes_label.configure(text="")
            self.exercise_table.set_rows(
                (str(e.id), (e.exercise_name, _number(e.sets), _number(e.reps), _number(e.distance_km, 2),
                             _number(e.duration_min), _number(e.calories_burned)))
                for e in summary.exercises
            )
            self.meal_table.set_rows((str(m.id), (m.name, m.meal_type.label, f"{m.calories:,.0f}"))
                                     for m in summary.meals)
            self.delete_day_button.configure(state="normal" if summary.has_records else "disabled")

    def _after_change(self, message: str) -> None:
        self.notify(message)
        self.data_changed()
        self.refresh()

    # -- actions
    def _open_in_log(self, day: date | None) -> None:
        if day is None:
            return
        if day > self.service.today():
            self.notify("Records cannot be added to future dates.", "error")
            return
        self.app.show_view("log", date=day, focus="exercise")

    def _edit_exercise(self, iid: str) -> None:
        if edit_exercise_entry(self, self.service, int(iid)):
            self._after_change("Exercise entry updated")

    def _edit_meal(self, iid: str) -> None:
        if edit_meal(self, self.service, int(iid)):
            self._after_change("Meal updated")

    def _edit_selected(self) -> None:
        if (iid := self.exercise_table.selected()) is not None:
            self._edit_exercise(iid)
        elif (iid := self.meal_table.selected()) is not None:
            self._edit_meal(iid)
        else:
            self.notify("Select an exercise or meal in the lists first.", "info")

    def _delete_selected(self) -> None:
        exercise_iid = self.exercise_table.selected()
        meal_iid = self.meal_table.selected()
        day = self.grid_view.selected
        if (exercise_iid is None and meal_iid is None) or day is None:
            self.notify("Select an exercise or meal in the lists first.", "info")
            return
        if exercise_iid is not None:
            tree = self.exercise_table.tree
            name, kcal = tree.set(exercise_iid, "name"), tree.set(exercise_iid, "kcal")
            what = f"the exercise entry “{name}” ({kcal} kcal burned)"
        else:
            tree = self.meal_table.tree
            name, kcal = tree.set(meal_iid, "name"), tree.set(meal_iid, "kcal")  # type: ignore[arg-type]
            what = f"the meal “{name}” ({kcal} kcal)"
        if not self.confirm("Delete entry", f"Delete {what} from {fmt_date(day)}?\n\nThis cannot be undone."):
            return
        with self.guarded() as outcome:
            if exercise_iid is not None:
                self.service.delete_exercise_entry(int(exercise_iid))
            else:
                self.service.delete_meal(int(meal_iid))  # type: ignore[arg-type]
        if outcome:
            self._after_change(f"Deleted {name} from {fmt_date(day)}")

    def _delete_day(self) -> None:
        day = self.grid_view.selected
        if day is None or self._day is None or not self._day.has_records:
            return
        summary = self._day
        parts = [f"{len(summary.exercises)} exercise entr{'y' if len(summary.exercises) == 1 else 'ies'}",
                 f"{len(summary.meals)} meal{'' if len(summary.meals) == 1 else 's'}"]
        if summary.weight_kg is not None:
            parts.append("the body weight")
        if summary.notes:
            parts.append("the day notes")
        if not self.confirm("Delete day", f"Delete everything recorded on {fmt_date(day)}?\n\n"
                                          f"This removes {', '.join(parts)}.\nThis cannot be undone."):
            return
        with self.guarded() as outcome:
            exercises, meals = self.service.delete_day(day)
        if outcome:
            self._after_change(f"Deleted {fmt_date(day)}: {exercises} exercise entries and {meals} meals removed")
