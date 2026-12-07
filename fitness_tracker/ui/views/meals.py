"""Meals: every logged meal with filters, totals, edit, delete and CSV export."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ...formatting import fmt_kcal
from ...models import MealEntry, MealType, from_label
from ...reports import write_csv
from ...validation import check_date_order
from ..base import BaseView
from ..components import Card, FieldGroup, FormField, button
from ..dialogs import edit_meal
from ..theme import space
from ..widgets import Column, DataTable, DateField, readonly_combobox

ALL_TYPES = "All types"


def _grams(value: float | None) -> str:
    return "" if value is None else f"{value:g}"


class MealsView(BaseView):
    title = "Meals"
    purpose = "Everything you have eaten. Filter by dates, meal type or name; the list updates as you type."
    icon = "meals"

    def build(self) -> None:
        self.add_action("Add a meal", self.new_entry, kind="primary", tooltip="Record a meal (Ctrl+N)")
        self.add_action("Export CSV", self._export, tooltip="Save the meals shown below as a CSV file")
        self.add_action("Clear filters", self._reset, tooltip="Show every meal again")
        self._after_id: str | None = None
        self._meals: list[MealEntry] = []
        page = self.content
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

        filters = Card(page, padding=(space("lg"), space("md")))
        filters.grid(row=0, column=0, sticky="ew", pady=(0, space("md")))
        bar = filters.body
        bar.columnconfigure(3, weight=1)
        today = self.service.today
        self.filter_fields = FieldGroup()
        self.start_form_field = self.filter_fields.add(FormField(
            bar, "From", lambda p: DateField(p, today_getter=today, allow_blank=True, label="From date",
                                             on_change=lambda _d: self._schedule()),
            hint="Example: 2026-11-01", keys=("From date", "From")))
        self.start_field: DateField = self.start_form_field.input  # type: ignore[assignment]
        self.end_form_field = self.filter_fields.add(FormField(
            bar, "To", lambda p: DateField(p, today_getter=today, allow_blank=True, label="To date",
                                           on_change=lambda _d: self._schedule()),
            hint="Blank = up to today", keys=("To date", "To")))
        self.end_field: DateField = self.end_form_field.input  # type: ignore[assignment]
        self.type_var = tk.StringVar(value=ALL_TYPES)
        type_field = FormField(bar, "Meal type", lambda p: readonly_combobox(
            p, self.type_var, [ALL_TYPES, *(m.label for m in MealType)], width=11), hint="")
        self.text_var = tk.StringVar()
        self.text_form_field = self.filter_fields.add(FormField(
            bar, "Name or notes", lambda p: ttk.Entry(p, textvariable=self.text_var, width=16), sticky="ew",
            hint="Example: salad", keys=("Search text",)))
        for column, field in enumerate((self.start_form_field, self.end_form_field, type_field,
                                        self.text_form_field)):
            field.grid(row=0, column=column, sticky="new", padx=(0, space("lg")))
        self.start_form_field.watch(self.start_field.var)
        self.end_form_field.watch(self.end_field.var)
        for var in (self.type_var, self.text_var):
            var.trace_add("write", lambda *_: self._schedule())

        table_card = Card(page, padding=(space("lg"), space("md")))
        table_card.grid(row=1, column=0, sticky="nsew")
        footer = ttk.Frame(table_card.body, style="Card.TFrame")
        footer.pack(side="bottom", fill="x", pady=(space("md"), 0))
        self.summary_label = ttk.Label(footer, text="", style="CardMuted.TLabel")
        self.summary_label.pack(side="left")
        button(footer, "Delete", self._delete, kind="danger", small=True, tooltip="Delete the selected meal").pack(
            side="right")
        button(footer, "Edit", lambda: self._with_selection(self._edit), small=True,
               tooltip="Change the selected meal (or double-click it)").pack(side="right", padx=(0, space("sm")))
        self.table = DataTable(table_card.body, [
            Column("date", "Date", 95), Column("name", "Meal", 170, stretch=True), Column("type", "Type", 85),
            Column("kcal", "Calories", 75, "e", numeric=True), Column("protein", "Protein (g)", 85, "e", numeric=True),
            Column("carbs", "Carbs (g)", 75, "e", numeric=True), Column("fat", "Fat (g)", 65, "e", numeric=True),
            Column("notes", "Notes", 130, stretch=True),
        ], height=10, empty_icon="meals", empty_title="No meals yet",
            empty_text="Meals you log appear here with their calories and macros.",
            empty_action=("Add a meal", self.new_entry), on_activate=self._edit)
        self.table.pack(fill="both", expand=True)

    def new_entry(self) -> None:
        self.app.show_view("log", focus="meal")

    def _filters_active(self) -> bool:
        return bool(self.start_field.var.get().strip() or self.end_field.var.get().strip()
                    or self.type_var.get() != ALL_TYPES or self.text_var.get().strip())

    def _schedule(self) -> None:
        """Re-run the filter shortly after the last keystroke (debounce)."""
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(250, self.refresh)

    def _reset(self) -> None:
        self.start_field.set(None, notify=False)
        self.end_field.set(None, notify=False)
        self.type_var.set(ALL_TYPES)
        self.text_var.set("")
        self.refresh()

    def refresh(self) -> None:
        self._after_id = None
        with self.guarded(self.filter_fields) as outcome:
            start, end = self.start_field.get(), self.end_field.get()
            check_date_order(start, end)
            meal_type = None if self.type_var.get() == ALL_TYPES else from_label(MealType, self.type_var.get())
            self._meals = self.service.list_meals(start=start, end=end, meal_type=meal_type,
                                                  text=self.text_var.get())
        if not outcome:
            self.summary_label.configure(text="Fix the field marked in red to apply the filters.")
            return
        if self._filters_active():
            self.table.set_empty_text("Try a wider date range or clear the filters.", title="No meals match")
        else:
            self.table.set_empty_text("Meals you log appear here with their calories and macros.",
                                      title="No meals yet")
        self.table.set_rows(
            (str(m.id), (m.log_date.isoformat(), m.name, m.meal_type.label, f"{m.calories:,.0f}",
                         _grams(m.protein_g), _grams(m.carbs_g), _grams(m.fat_g), m.notes))
            for m in self._meals
        )
        total = sum(m.calories for m in self._meals)
        count = len(self._meals)
        average = total / count if count else 0
        days = len({m.log_date for m in self._meals})
        self.summary_label.configure(
            text=f"{count} meal{'s' if count != 1 else ''} on {days} day{'s' if days != 1 else ''}  ·  "
                 f"{fmt_kcal(total)} in total  ·  {fmt_kcal(average)} per meal on average")

    def _with_selection(self, action) -> None:  # type: ignore[no-untyped-def]
        iid = self.table.selected()
        if iid is None:
            self.notify("Select a meal in the table first.", "info")
            return
        action(iid)

    def _edit(self, iid: str) -> None:
        if edit_meal(self, self.service, int(iid)):
            self.notify("Meal updated")
            self.data_changed()
            self.refresh()

    def _delete(self) -> None:
        iid = self.table.selected()
        if iid is None:
            self.notify("Select a meal in the table first.", "info")
            return
        tree = self.table.tree
        name, when, kcal = tree.set(iid, "name"), tree.set(iid, "date"), tree.set(iid, "kcal")
        if not self.confirm("Delete meal", f"Delete the meal “{name}” ({kcal} kcal) on {when}?\n\n"
                                           "This cannot be undone."):
            return
        with self.guarded() as outcome:
            self.service.delete_meal(int(iid))
        if outcome:
            self.notify(f"Deleted meal {name} ({when})")
            self.data_changed()
            self.refresh()

    def _export(self) -> None:
        if not self._meals:
            self.notify("There are no meals to export with the current filters.", "info")
            return
        path = self.ask_save_path("Export meals", f"meals_{self.service.today():%Y%m%d}.csv", ".csv", "CSV file")
        if path is None:
            return
        with self.guarded() as outcome:
            headers = ["Date", "Meal", "Type", "Calories (kcal)", "Protein (g)", "Carbs (g)", "Fat (g)", "Notes"]
            rows = [[m.log_date.isoformat(), m.name, m.meal_type.label, m.calories, _grams(m.protein_g),
                     _grams(m.carbs_g), _grams(m.fat_g), m.notes] for m in self._meals]
            write_csv(path, [headers, *rows])
        if outcome:
            self.notify(f"Exported {len(self._meals)} meals to {path}")

