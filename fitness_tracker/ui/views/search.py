"""Search: find exercise and meal entries by name or notes, date range and type, while you type."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ...formatting import fmt_kcal, fmt_minutes
from ...models import MealType, SearchResult, TrackingType, from_label
from ...reports import write_csv
from ...validation import check_date_order
from ..base import BaseView
from ..components import Card, FieldGroup, FormField, button
from ..dialogs import edit_exercise_entry, edit_meal
from ..theme import space
from ..widgets import Column, DataTable, DateField, readonly_combobox

ANY = "Any"
KINDS = (("all", "Everything"), ("exercise", "Exercise only"), ("meal", "Meals only"))


class SearchView(BaseView):
    title = "Search"
    purpose = "Find any exercise or meal by name, notes, dates or type. Results appear as you type."
    icon = "search"

    def build(self) -> None:
        self.add_action("Export results", self._export, kind="primary",
                        tooltip="Save the results below as a CSV file")
        self.add_action("Clear search", self._reset, tooltip="Empty the search box and the filters")
        self._results: list[SearchResult] = []
        self._after_id: str | None = None
        page = self.content
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

        filters = Card(page, padding=(space("lg"), space("md")))
        filters.grid(row=0, column=0, sticky="ew", pady=(0, space("md")))
        line1 = filters.body
        line1.columnconfigure(0, weight=1)
        self.fields = FieldGroup()
        self.text_var = tk.StringVar()
        self.text_field = self.fields.add(FormField(
            line1, "Name or notes contain", lambda p: ttk.Entry(p, textvariable=self.text_var, width=26),
            sticky="ew", hint="Example: run, salad or “felt good”", keys=("Search text",)))
        self.text_field.grid(row=0, column=0, sticky="new", padx=(0, space("lg")))
        self.search_entry: ttk.Entry = self.text_field.input  # type: ignore[assignment]
        self.search_entry.bind("<Return>", lambda _e: self.refresh())
        self.search_entry.bind("<Escape>", lambda _e: self._reset())
        self.start_form_field = self.fields.add(FormField(
            line1, "From", lambda p: DateField(p, today_getter=self.service.today, allow_blank=True, label="From date",
                                               on_change=lambda _d: self._schedule()),
            hint="Optional", keys=("From date", "From")))
        self.start_form_field.grid(row=0, column=1, sticky="nw", padx=(0, space("lg")))
        self.start_field: DateField = self.start_form_field.input  # type: ignore[assignment]
        self.end_form_field = self.fields.add(FormField(
            line1, "To", lambda p: DateField(p, today_getter=self.service.today, allow_blank=True, label="To date",
                                             on_change=lambda _d: self._schedule()),
            hint="Optional", keys=("To date", "To")))
        self.end_form_field.grid(row=0, column=2, sticky="nw")
        self.end_field: DateField = self.end_form_field.input  # type: ignore[assignment]
        self.start_form_field.watch(self.start_field.var)
        self.end_form_field.watch(self.end_field.var)
        self.text_field.watch(self.text_var)

        line2 = ttk.Frame(filters.body, style="Card.TFrame")
        line2.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(space("sm"), 0))
        self.kind_var = tk.StringVar(value="all")
        ttk.Label(line2, text="Show", style="Field.TLabel").pack(side="left", padx=(0, space("sm")))
        for value, label in KINDS:
            ttk.Radiobutton(line2, text=label, value=value, variable=self.kind_var,
                            style="Card.TRadiobutton").pack(side="left", padx=(0, space("md")))
        ttk.Label(line2, text="Exercise type", style="Field.TLabel").pack(side="left", padx=(space("md"),
                                                                                             space("sm") - 2))
        self.tracking_var = tk.StringVar(value=ANY)
        self.tracking_combo = readonly_combobox(line2, self.tracking_var, [ANY, *(t.label for t in TrackingType)],
                                                width=14)
        self.tracking_combo.pack(side="left")
        ttk.Label(line2, text="Meal type", style="Field.TLabel").pack(side="left", padx=(space("lg"),
                                                                                         space("sm") - 2))
        self.meal_var = tk.StringVar(value=ANY)
        self.meal_combo = readonly_combobox(line2, self.meal_var, [ANY, *(m.label for m in MealType)], width=11)
        self.meal_combo.pack(side="left")
        for var in (self.text_var, self.kind_var, self.tracking_var, self.meal_var):
            var.trace_add("write", lambda *_: self._schedule())
        self.kind_var.trace_add("write", lambda *_: self._update_type_filters())

        results = Card(page, padding=(space("lg"), space("md")))
        results.grid(row=1, column=0, sticky="nsew")
        head = ttk.Frame(results.body, style="Card.TFrame")
        head.pack(side="top", fill="x", pady=(0, space("sm")))
        self.count_title = ttk.Label(head, text="", style="CardTitle.TLabel")
        self.count_title.pack(side="left")
        self.count_label = ttk.Label(head, text="", style="CardMuted.TLabel")
        self.count_label.pack(side="left", padx=(space("md"), 0))
        # The footer is packed before the table so it stays visible however small the window is.
        footer = ttk.Frame(results.body, style="Card.TFrame")
        footer.pack(side="bottom", fill="x", pady=(space("md"), 0))
        button(footer, "Show day in Calendar", self._open_day, small=True,
               tooltip="Open the day of the selected result in the Calendar").pack(side="left")
        button(footer, "Delete", self._delete, kind="danger", small=True,
               tooltip="Delete the selected record").pack(side="right")
        button(footer, "Edit", self._edit_selected, small=True,
               tooltip="Change the selected record (or double-click it)").pack(side="right", padx=(0, space("sm")))
        self.table = DataTable(results.body, [
            Column("date", "Date", 90), Column("kind", "Record", 70), Column("name", "Name", 150, stretch=True),
            Column("category", "Type", 100), Column("detail", "Details", 170, stretch=True),
            Column("minutes", "Minutes", 65, "e", numeric=True), Column("kcal", "kcal", 60, "e", numeric=True),
        ], height=10, empty_icon="search", empty_title="Nothing found",
            empty_text="No records match your search. Try a shorter word or clear the filters.",
            empty_action=("Clear search", self._reset), on_activate=self._edit)
        self.table.pack(fill="both", expand=True)

    def on_show(self, **kwargs: object) -> None:
        self.refresh()
        self.search_entry.focus_set()

    def new_entry(self) -> None:
        self.app.show_view("log", focus="exercise")

    def _update_type_filters(self) -> None:
        kind = self.kind_var.get()
        self.tracking_combo.configure(state="disabled" if kind == "meal" else "readonly")
        self.meal_combo.configure(state="disabled" if kind == "exercise" else "readonly")

    def _schedule(self) -> None:
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(300, self.refresh)

    def _reset(self) -> None:
        self.start_field.set(None, notify=False)
        self.end_field.set(None, notify=False)
        self.kind_var.set("all")
        self.tracking_var.set(ANY)
        self.meal_var.set(ANY)
        self.text_var.set("")
        self.refresh()

    def refresh(self) -> None:
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = None
        with self.guarded(self.fields) as outcome:
            kind = self.kind_var.get()
            start, end = self.start_field.get(), self.end_field.get()
            check_date_order(start, end)
            tracking = None if self.tracking_var.get() == ANY or kind == "meal" else \
                from_label(TrackingType, self.tracking_var.get())
            meal = None if self.meal_var.get() == ANY or kind == "exercise" else \
                from_label(MealType, self.meal_var.get())
            self._results = self.service.search(text=self.text_var.get(), start=start, end=end, kind=kind,
                                                tracking_type=tracking, meal_type=meal)
        if not outcome:
            self.count_title.configure(text="Check the search")
            self.count_label.configure(text="Fix the field marked in red to see results.")
            return
        self.table.set_rows(
            (f"{r.kind}:{r.record_id}", (r.log_date.isoformat(), r.kind.capitalize(), r.name, r.category,
                                          r.detail, "" if r.minutes is None else f"{r.minutes:,.0f}",
                                          f"{r.calories:,.0f}"))
            for r in self._results
        )
        count = len(self._results)
        self.count_title.configure(text=f"{count:,} result{'s' if count != 1 else ''}")
        exercises = [r for r in self._results if r.kind == "exercise"]
        meals = [r for r in self._results if r.kind == "meal"]
        parts = []
        if exercises:
            parts.append(f"{len(exercises)} exercise ({fmt_minutes(sum(r.minutes or 0 for r in exercises))}, "
                         f"{fmt_kcal(sum(r.calories for r in exercises))} burned)")
        if meals:
            parts.append(f"{len(meals)} meal{'s' if len(meals) != 1 else ''} "
                         f"({fmt_kcal(sum(r.calories for r in meals))} eaten)")
        self.count_label.configure(text="  ·  ".join(parts))

    @staticmethod
    def _split(iid: str) -> tuple[str, int]:
        kind, record_id = iid.split(":")
        return kind, int(record_id)

    def _selected(self) -> str | None:
        iid = self.table.selected()
        if iid is None:
            self.notify("Select a result in the table first.", "info")
        return iid

    def _edit_selected(self) -> None:
        iid = self._selected()
        if iid is not None:
            self._edit(iid)

    def _edit(self, iid: str) -> None:
        kind, record_id = self._split(iid)
        updated = (edit_exercise_entry(self, self.service, record_id) if kind == "exercise"
                   else edit_meal(self, self.service, record_id))
        if updated:
            self.notify("Entry updated")
            self.data_changed()
            self.refresh()

    def _delete(self) -> None:
        iid = self._selected()
        if iid is None:
            return
        kind, record_id = self._split(iid)
        tree = self.table.tree
        name, when, kcal = tree.set(iid, "name"), tree.set(iid, "date"), tree.set(iid, "kcal")
        label = "exercise entry" if kind == "exercise" else "meal"
        if not self.confirm(f"Delete {label}", f"Delete the {label} “{name}” ({kcal} kcal) on {when}?\n\n"
                                               "This cannot be undone."):
            return
        with self.guarded() as outcome:
            if kind == "exercise":
                self.service.delete_exercise_entry(record_id)
            else:
                self.service.delete_meal(record_id)
        if outcome:
            self.notify(f"Deleted {label} {name} ({when})")
            self.data_changed()
            self.refresh()

    def _open_day(self) -> None:
        iid = self._selected()
        if iid is None:
            return
        kind, record_id = self._split(iid)
        result = next((r for r in self._results if r.kind == kind and r.record_id == record_id), None)
        if result is not None:
            self.app.show_view("calendar", date=result.log_date)

    def _export(self) -> None:
        if not self._results:
            self.notify("There are no results to export.", "info")
            return
        path = self.ask_save_path("Export search results", f"search_{self.service.today():%Y%m%d}.csv", ".csv",
                                  "CSV file")
        if path is None:
            return
        with self.guarded() as outcome:
            rows = [["Date", "Record", "Name", "Type", "Details", "Minutes", "Calories (kcal)"]]
            rows += [[r.log_date.isoformat(), r.kind, r.name, r.category, r.detail,
                      "" if r.minutes is None else round(r.minutes, 1), round(r.calories, 1)] for r in self._results]
            write_csv(path, rows)
        if outcome:
            self.notify(f"Exported {len(self._results)} results to {path}")
