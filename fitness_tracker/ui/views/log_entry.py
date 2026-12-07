"""Log Activity: everything recorded on one day - exercise, meals, body weight and notes."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import date
from tkinter import ttk

from ...formatting import fmt_date, fmt_kcal, fmt_minutes, fmt_signed_kcal
from ...validation import parse_optional_float
from ..base import BaseView
from ..components import Card, FieldGroup, FormField, button
from ..dialogs import edit_exercise_entry, edit_meal
from ..forms import ExerciseEntryForm, MealForm
from ..theme import space
from ..widgets import Column, DataTable, DateField, watch_number


class LogEntryView(BaseView):
    title = "Log Activity"
    purpose = "Record what you did and what you ate on any day up to today."
    icon = "log"

    def build(self) -> None:
        page = self.content
        page.columnconfigure(0, weight=1, uniform="log")
        page.columnconfigure(1, weight=1, uniform="log")
        gap = space("md")

        # Day bar: date, body weight and notes for the chosen day
        day_card = Card(page, padding=(space("lg"), space("md")))
        day_card.grid(row=0, column=0, columnspan=2, sticky="ew")
        bar = day_card.body
        bar.columnconfigure(2, weight=1)
        self.day_fields = FieldGroup()
        self.date_form_field = self.day_fields.add(FormField(
            bar, "Day", lambda p: DateField(p, initial=self.service.today(), today_getter=self.service.today,
                                            on_change=self._date_changed, show_today_button=True),
            hint="Example: 2026-12-05", keys=("Day", "Date"),
            tooltip="Everything on this page is saved on this day. Use ‹ › or the Up/Down keys to change it."))
        self.date_form_field.grid(row=0, column=0, sticky="nw", padx=(0, space("xl")))
        self.date_field: DateField = self.date_form_field.input  # type: ignore[assignment]

        self.weight_var = tk.StringVar()
        self.weight_field = self.day_fields.add(FormField(
            bar, "Body weight (kg)", lambda p: self._weight_input(p), hint="Optional. Example: 72.5",
            keys=("Body weight (kg)", "Body weight"),
            tooltip="Saving a weight here also updates the calories of MET-based exercises on and after this day."))
        self.weight_field.grid(row=0, column=1, sticky="nw", padx=(0, space("xl")))
        self.weight_field.watch(self.weight_var)

        self.notes_var = tk.StringVar()
        self.notes_field = self.day_fields.add(FormField(
            bar, "Day notes", lambda p: self._notes_input(p), hint="Optional. Example: rest day, slept badly",
            sticky="ew", keys=("Day notes", "Notes")))
        self.notes_field.grid(row=0, column=2, sticky="new")

        # Forms
        exercise_card = Card(page, title="Add exercise", subtitle="Minutes and calories are worked out for you",
                             icon="exercises")
        exercise_card.grid(row=1, column=0, sticky="nsew", padx=(0, gap // 2), pady=(space("lg"), 0))
        self.exercise_form = ExerciseEntryForm(exercise_card.body, self.service, date_getter=self.date_field.get,
                                               on_submit=self._add_exercise, on_cancel=self._cancel_exercise)
        self.exercise_form.pack(fill="x")
        buttons = ttk.Frame(exercise_card.body, style="Card.TFrame")
        buttons.pack(fill="x", pady=(space("lg"), 0))
        self.save_exercise_button = button(buttons, "Save exercise", self._add_exercise, kind="primary",
                                           tooltip="Save this exercise for the chosen day (Enter)")
        self.save_exercise_button.pack(side="left")
        self.primary_button = self.save_exercise_button
        button(buttons, "Clear", self._cancel_exercise, tooltip="Empty the form (Esc)").pack(
            side="left", padx=(space("sm"), 0))
        button(buttons, "Manage exercises", lambda: self.app.show_view("exercises"), kind="ghost",
               tooltip="Add or change exercises in your library").pack(side="right")

        meal_card = Card(page, title="Add meal", subtitle="Calories are required; the rest is optional", icon="meals")
        meal_card.grid(row=1, column=1, sticky="nsew", padx=(gap // 2, 0), pady=(space("lg"), 0))
        self.meal_form = MealForm(meal_card.body, self.service, on_submit=self._add_meal,
                                  on_cancel=self._cancel_meal)
        self.meal_form.pack(fill="x")
        buttons = ttk.Frame(meal_card.body, style="Card.TFrame")
        buttons.pack(fill="x", pady=(space("lg"), 0))
        button(buttons, "Save meal", self._add_meal, kind="primary",
               tooltip="Save this meal for the chosen day (Enter)").pack(side="left")
        button(buttons, "Clear", self._cancel_meal, tooltip="Empty the form (Esc)").pack(
            side="left", padx=(space("sm"), 0))

        # Records of the day
        self.exercise_list_card = Card(page, title="Exercise on this day", icon="exercises")
        self.exercise_list_card.grid(row=2, column=0, sticky="nsew", padx=(0, gap // 2), pady=(space("lg"), 0))
        self.exercise_table = DataTable(self.exercise_list_card.body, [
            Column("name", "Exercise", 130, stretch=True), Column("amount", "Amount", 100),
            Column("minutes", "Minutes", 70, "e", numeric=True), Column("kcal", "kcal", 70, "e", numeric=True),
            Column("notes", "Notes", 110, stretch=True),
        ], height=5, empty_title="No exercise on this day",
            empty_text="Use the form above to add one.", on_activate=self._edit_exercise)
        self.exercise_table.pack(fill="both", expand=True)
        self._table_buttons(self.exercise_list_card.body, self._edit_exercise, self._delete_exercise,
                            self.exercise_table, "exercise entry")

        self.meal_list_card = Card(page, title="Meals on this day", icon="meals")
        self.meal_list_card.grid(row=2, column=1, sticky="nsew", padx=(gap // 2, 0), pady=(space("lg"), 0))
        self.meal_table = DataTable(self.meal_list_card.body, [
            Column("name", "Meal", 130, stretch=True), Column("type", "Type", 80),
            Column("kcal", "kcal", 70, "e", numeric=True), Column("macros", "Macros", 140, stretch=True),
        ], height=5, empty_title="No meals on this day",
            empty_text="Use the form above to add one.", on_activate=self._edit_meal)
        self.meal_table.pack(fill="both", expand=True)
        self._table_buttons(self.meal_list_card.body, self._edit_meal, self._delete_meal, self.meal_table, "meal")
        page.rowconfigure(2, weight=1)

        self.totals_label = ttk.Label(page, text="", style="Muted.TLabel")
        self.totals_label.grid(row=3, column=0, columnspan=2, sticky="w", pady=(space("md"), 0))

    def _weight_input(self, parent: tk.Misc) -> ttk.Frame:
        frame = ttk.Frame(parent, style="Card.TFrame")
        entry = ttk.Entry(frame, textvariable=self.weight_var, width=8)
        entry.pack(side="left")
        watch_number(self.weight_var, entry)
        entry.bind("<Return>", lambda _e: self._save_weight())
        button(frame, "Save", self._save_weight, small=True, tooltip="Save the body weight for this day").pack(
            side="left", padx=(space("sm") - 2, 0))
        button(frame, "Clear", self._clear_weight, small=True, tooltip="Remove the body weight of this day").pack(
            side="left", padx=(space("xs"), 0))
        frame.entry = entry  # type: ignore[attr-defined]  # lets the form field show errors on the entry
        return frame

    def _notes_input(self, parent: tk.Misc) -> ttk.Frame:
        frame = ttk.Frame(parent, style="Card.TFrame")
        frame.columnconfigure(0, weight=1)
        entry = ttk.Entry(frame, textvariable=self.notes_var)
        entry.grid(row=0, column=0, sticky="ew")
        entry.bind("<Return>", lambda _e: self._save_notes())
        button(frame, "Save notes", self._save_notes, small=True, tooltip="Save the notes for this day").grid(
            row=0, column=1, padx=(space("sm") - 2, 0))
        frame.entry = entry  # type: ignore[attr-defined]
        return frame

    def _table_buttons(self, parent: tk.Misc, edit: Callable[[str], None], delete: Callable[[str], None],
                       table: DataTable, noun: str) -> None:
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", pady=(space("sm"), 0))

        def run(action: Callable[[str], None]) -> None:
            iid = table.selected()
            if iid is None:
                self.notify(f"Select a {noun} in the table first.", "info")
                return
            action(iid)

        button(row, "Edit", lambda: run(edit), small=True, tooltip=f"Change the selected {noun}").pack(side="left")
        button(row, "Delete", lambda: run(delete), small=True, kind="danger",
               tooltip=f"Delete the selected {noun}").pack(side="left", padx=(space("sm") - 2, 0))

    # -- section life cycle
    def on_show(self, **kwargs: object) -> None:
        target = kwargs.get("date")
        if isinstance(target, date):
            self.date_field.set(target, notify=False)
        self.exercise_form.reload_exercises()
        self.meal_form.reload_templates()
        self.refresh()
        focus = kwargs.get("focus")
        if focus == "exercise":
            self.exercise_form.focus_first()
        elif focus == "meal":
            self.meal_form.focus_first()

    def new_entry(self) -> None:
        self._cancel_exercise()
        self.exercise_form.focus_first()

    def current_date(self) -> date | None:
        try:
            return self.date_field.get()
        except Exception:
            return None

    def _date_changed(self, _value: date | None) -> None:
        self.refresh()
        self.exercise_form.schedule_preview()

    def refresh(self) -> None:
        day = self.current_date()
        if day is None:
            return
        with self.guarded():
            summary = self.service.get_day(day)
            self.date_form_field.set_hint(fmt_date(day))
            self.weight_var.set("" if summary.weight_kg is None else f"{summary.weight_kg:g}")
            self.notes_var.set(summary.notes)
            self.day_fields.clear()
            self.exercise_table.set_rows(
                (str(e.id), (e.exercise_name, e.amount_text, f"{e.duration_min:,.1f}", f"{e.calories_burned:,.0f}",
                             e.notes))
                for e in summary.exercises
            )
            self.meal_table.set_rows(
                (str(m.id), (m.name, m.meal_type.label, f"{m.calories:,.0f}", m.macros_text)) for m in summary.meals
            )
            self.exercise_list_card.set_title(f"Exercise on this day ({len(summary.exercises)})")
            self.meal_list_card.set_title(f"Meals on this day ({len(summary.meals)})")
            self.totals_label.configure(
                text=f"Day totals:  eaten {fmt_kcal(summary.total_consumed)}  ·  burned "
                     f"{fmt_kcal(summary.total_burned)}  ·  net {fmt_signed_kcal(summary.net_calories)}  "
                     f"·  exercise {fmt_minutes(summary.total_minutes)}")

    def _changed(self, message: str) -> None:
        self.notify(message)
        self.data_changed()
        self.refresh()

    # -- day bar actions
    def _save_weight(self) -> None:
        with self.guarded(self.day_fields) as outcome:
            day = self.date_field.get()
            weight = parse_optional_float(self.weight_var.get(), "Body weight (kg)")
            if weight is None:
                self.notify("Type a body weight first, or use Clear to remove it.", "info")
                return
            changed = self.service.set_body_weight(day, weight)  # type: ignore[arg-type]
        if outcome:
            extra = f"; {changed} entr{'y' if changed == 1 else 'ies'} recalculated" if changed else ""
            self._changed(f"Body weight {weight:g} kg saved for {fmt_date(day)}{extra}")
            self.exercise_form.schedule_preview()

    def _clear_weight(self) -> None:
        with self.guarded(self.day_fields) as outcome:
            day = self.date_field.get()
            changed = self.service.set_body_weight(day, None)  # type: ignore[arg-type]
        if outcome:
            extra = f"; {changed} entr{'y' if changed == 1 else 'ies'} recalculated" if changed else ""
            self._changed(f"Body weight removed for {fmt_date(day)}{extra}")
            self.exercise_form.schedule_preview()

    def _save_notes(self) -> None:
        with self.guarded(self.day_fields) as outcome:
            day = self.date_field.get()
            self.service.set_day_notes(day, self.notes_var.get())  # type: ignore[arg-type]
        if outcome:
            self._changed(f"Notes saved for {fmt_date(day)}")

    # -- entries
    def _cancel_exercise(self) -> None:
        self.exercise_form.clear()

    def _cancel_meal(self) -> None:
        self.meal_form.clear()

    def _chosen_day(self) -> date | None:
        """The day from the day bar; a problem with it is shown under the date field."""
        with self.guarded(self.day_fields) as outcome:
            day = self.date_field.get()
        return day if outcome else None

    def _add_exercise(self) -> None:
        day = self._chosen_day()
        if day is None:
            return
        with self.guarded(self.exercise_form.fields) as outcome:
            entry = self.service.log_exercise(day, **self.exercise_form.values())  # type: ignore[arg-type]
        if outcome:
            self.exercise_form.clear()
            self._changed(f"Saved {entry.exercise_name}: {entry.amount_text}, {fmt_minutes(entry.duration_min)}, "
                          f"{fmt_kcal(entry.calories_burned)}")
            self.exercise_table.select(str(entry.id))
            self.exercise_form.focus_first()

    def _add_meal(self) -> None:
        day = self._chosen_day()
        if day is None:
            return
        with self.guarded(self.meal_form.fields) as outcome:
            meal = self.service.log_meal(day, **self.meal_form.values())  # type: ignore[arg-type]
        if outcome:
            self.meal_form.clear()
            self.meal_form.reload_templates()
            self._changed(f"Saved {meal.name}: {fmt_kcal(meal.calories)}")
            self.meal_table.select(str(meal.id))

    def _edit_exercise(self, iid: str) -> None:
        if edit_exercise_entry(self, self.service, int(iid)):
            self._changed("Exercise entry updated")

    def _edit_meal(self, iid: str) -> None:
        if edit_meal(self, self.service, int(iid)):
            self.meal_form.reload_templates()
            self._changed("Meal updated")

    def _delete_exercise(self, iid: str) -> None:
        tree = self.exercise_table.tree
        name, amount, kcal = tree.set(iid, "name"), tree.set(iid, "amount"), tree.set(iid, "kcal")
        day = self.current_date()
        when = f" on {fmt_date(day)}" if day else ""
        if self.confirm("Delete exercise entry",
                        f"Delete the exercise entry “{name}, {amount}”{when}?\n\n"
                        f"Its {kcal} kcal will be removed from the day's totals. This cannot be undone."):
            with self.guarded() as outcome:
                self.service.delete_exercise_entry(int(iid))
            if outcome:
                self._changed(f"Deleted {name} ({amount})")

    def _delete_meal(self, iid: str) -> None:
        tree = self.meal_table.tree
        name, kcal = tree.set(iid, "name"), tree.set(iid, "kcal")
        day = self.current_date()
        when = f" on {fmt_date(day)}" if day else ""
        if self.confirm("Delete meal", f"Delete the meal “{name}” ({kcal} kcal){when}?\n\nThis cannot be undone."):
            with self.guarded() as outcome:
                self.service.delete_meal(int(iid))
            if outcome:
                self._changed(f"Deleted meal {name}")
