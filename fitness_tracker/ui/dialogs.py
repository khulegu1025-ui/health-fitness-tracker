"""Modal dialogs: date picker and the edit dialogs for exercise and meal entries."""
from __future__ import annotations

import tkinter as tk
from datetime import date
from tkinter import ttk

from ..models import ExerciseEntry, MealEntry
from ..services import TrackerService
from .components import Card, FormField, Tooltip, button
from .errors_ui import guarded
from .forms import ExerciseEntryForm, MealForm, bind_submit
from .theme import C, space
from .widgets import DateField, MonthGrid


class Dialog(tk.Toplevel):
    """Base class for modal dialogs: centred on the parent, Escape cancels, Enter confirms."""

    def __init__(self, parent: tk.Misc, title: str, *, heading: str | None = None,
                 purpose: str | None = None) -> None:
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.configure(bg=C.app_bg)
        self.result: object | None = None
        outer = ttk.Frame(self, padding=(space("xl"), space("lg"), space("xl"), 0))
        outer.pack(fill="x")
        if heading:
            ttk.Label(outer, text=heading, style="TLabel", font="AppH2").pack(anchor="w")
        if purpose:
            ttk.Label(outer, text=purpose, style="Purpose.TLabel").pack(anchor="w", pady=(2, 0))
        self.body = ttk.Frame(self, padding=(space("xl"), space("md"), space("xl"), space("lg")))
        self.body.pack(fill="both", expand=True)
        self.button_bar = ttk.Frame(self, padding=(space("xl"), 0, space("xl"), space("lg")))
        self.button_bar.pack(fill="x")
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _e: self.cancel())

    def add_buttons(self, ok_text: str = "Save") -> None:
        button(self.button_bar, "Cancel", self.cancel, tooltip="Close without saving (Esc)").pack(side="right")
        button(self.button_bar, ok_text, self.ok, kind="primary", tooltip="Save (Enter)").pack(
            side="right", padx=(0, space("sm")))
        self.bind("<Return>", lambda _e: self.ok())

    def show(self) -> object | None:
        """Display the dialog modally and return its result (``None`` when cancelled)."""
        self.update_idletasks()
        parent = self.master.winfo_toplevel()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - self.winfo_reqwidth()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        self.focus_set()
        self.wait_window()
        return self.result

    def apply(self) -> bool:
        """Validate and store ``self.result``; return False to keep the dialog open."""
        return True

    def ok(self) -> None:
        if self.apply():
            self.destroy()

    def cancel(self) -> None:
        self.result = None
        self.destroy()


class DatePickerDialog(Dialog):
    """A small month calendar; clicking a day returns it."""

    CLEARED = object()   # returned by "Clear" when a blank date is allowed

    def __init__(self, parent: tk.Misc, *, initial: date, today: date, max_date: date | None = None,
                 allow_clear: bool = False) -> None:
        super().__init__(parent, "Choose a date")
        self._today = today
        header = ttk.Frame(self.body)
        header.pack(fill="x", pady=(0, space("sm")))
        previous = ttk.Button(header, text="‹", width=3, style="Icon.TButton",
                              command=lambda: self.month_grid.change_month(-1))
        previous.pack(side="left")
        Tooltip(previous, "Previous month (Page Up)")
        self.month_label = ttk.Label(header, text="", font="AppBodyBold", anchor="center")
        self.month_label.pack(side="left", fill="x", expand=True)
        following = ttk.Button(header, text="›", width=3, style="Icon.TButton",
                               command=lambda: self.month_grid.change_month(1))
        following.pack(side="left")
        Tooltip(following, "Next month (Page Down)")
        card = Card(self.body, padding=space("xs"))
        card.pack()
        # Click chooses a day; arrow keys only move the highlight and Enter chooses it.
        self.month_grid = MonthGrid(card.body, today_getter=lambda: today, on_select=self._choose,
                                    on_activate=self._choose, on_month_change=self._month_changed,
                                    max_date=max_date, compact=True, notify_on_keys=False,
                                    width=7 * 38, height=6 * 32 + 22)  # scaled by MonthGrid
        self.month_grid.pack()
        self.month_grid.selected = initial
        self.month_grid.show_month(initial.year, initial.month)
        button(self.button_bar, "Cancel", self.cancel).pack(side="right")
        button(self.button_bar, "Today", lambda: self._choose(today)).pack(side="left")
        if allow_clear:
            button(self.button_bar, "Clear", self._clear, tooltip="Leave the date empty").pack(
                side="left", padx=(space("sm"), 0))
        self.after_idle(self.month_grid.focus_set)

    def _month_changed(self, year: int, month: int) -> None:
        self.month_label.configure(text=date(year, month, 1).strftime("%B %Y"))

    def _choose(self, day: date) -> None:
        self.result = day
        self.destroy()

    def _clear(self) -> None:
        self.result = self.CLEARED
        self.destroy()


class ExerciseEntryDialog(Dialog):
    """Edit an exercise entry, including moving it to another date."""

    def __init__(self, parent: tk.Misc, service: TrackerService, entry: ExerciseEntry) -> None:
        super().__init__(parent, "Edit exercise entry", heading=f"Edit {entry.exercise_name}",
                         purpose="Change the amount or move the entry to another day.")
        self.service = service
        self.entry = entry
        card = Card(self.body, padding=space("lg"))
        card.pack(fill="both", expand=True)
        self.form = ExerciseEntryForm(card.body, service, date_getter=lambda: self.date_field.get(),
                                      on_submit=self.ok, on_cancel=self.cancel)
        self.date_form_field = FormField(
            card.body, "Date", lambda p: DateField(p, initial=entry.log_date, today_getter=service.today,
                                                   on_change=lambda _d: self.form.schedule_preview()),
            required=True, hint="Example: 2026-12-05")
        self.date_field: DateField = self.date_form_field.input  # type: ignore[assignment]
        self.date_form_field.pack(fill="x", pady=(0, space("md")))
        self.form.pack(fill="both", expand=True)
        self.form.fields.add(self.date_form_field)
        self.date_form_field.watch(self.date_field.var)
        bind_submit([self.date_field], self.ok, self.cancel)
        self.form.load(entry)
        self.add_buttons("Save changes")

    def apply(self) -> bool:
        with guarded(self, self.form.fields) as outcome:
            self.result = self.service.update_exercise_entry(self.entry.id, self.date_field.get(),
                                                             **self.form.values())  # type: ignore[arg-type]
        return bool(outcome)


class MealDialog(Dialog):
    """Edit a meal entry, including moving it to another date."""

    def __init__(self, parent: tk.Misc, service: TrackerService, meal: MealEntry) -> None:
        super().__init__(parent, "Edit meal", heading=f"Edit {meal.name}",
                         purpose="Change the details or move the meal to another day.")
        self.service = service
        self.meal = meal
        card = Card(self.body, padding=space("lg"))
        card.pack(fill="both", expand=True)
        self.date_form_field = FormField(
            card.body, "Date", lambda p: DateField(p, initial=meal.log_date, today_getter=service.today),
            required=True, hint="Example: 2026-12-05")
        self.date_field: DateField = self.date_form_field.input  # type: ignore[assignment]
        self.date_form_field.pack(fill="x", pady=(0, space("md")))
        self.form = MealForm(card.body, service, on_submit=self.ok, on_cancel=self.cancel)
        self.form.pack(fill="both", expand=True)
        self.form.fields.add(self.date_form_field)
        self.date_form_field.watch(self.date_field.var)
        bind_submit([self.date_field], self.ok, self.cancel)
        self.form.load(meal)
        self.add_buttons("Save changes")

    def apply(self) -> bool:
        with guarded(self, self.form.fields) as outcome:
            self.result = self.service.update_meal(self.meal.id, self.date_field.get(),
                                                   **self.form.values())  # type: ignore[arg-type]
        return bool(outcome)


def edit_exercise_entry(parent: tk.Misc, service: TrackerService, entry_id: int) -> ExerciseEntry | None:
    """Open the edit dialog for an exercise entry; returns the updated entry or None."""
    with guarded(parent):
        entry = service.get_exercise_entry(entry_id)
        result = ExerciseEntryDialog(parent, service, entry).show()
        return result if isinstance(result, ExerciseEntry) else None
    return None


def edit_meal(parent: tk.Misc, service: TrackerService, meal_id: int) -> MealEntry | None:
    """Open the edit dialog for a meal; returns the updated meal or None."""
    with guarded(parent):
        meal = service.get_meal(meal_id)
        result = MealDialog(parent, service, meal).show()
        return result if isinstance(result, MealEntry) else None
    return None
