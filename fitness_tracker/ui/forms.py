"""Input forms for exercise entries and meals.

Both forms are used twice: inline on the Log Activity page (to add records) and
inside the edit dialogs. The date is not part of the forms; the owner passes a
``date_getter`` so the same form works with the Log Activity date or a dialog's
own date field.

Every input is a :class:`~fitness_tracker.ui.components.FormField` with a short
example underneath. When the service rejects a value, the message replaces the
example under that field (``form.fields``) and the typed text stays.
Enter saves (``on_submit``) and Escape cancels (``on_cancel``).
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import date
from tkinter import ttk

from ..errors import AppError, ValidationError
from ..formatting import fmt_kcal, fmt_minutes
from ..models import Exercise, ExerciseEntry, MealEntry, MealType, TrackingType, from_label
from ..services import TrackerService
from ..validation import parse_optional_float, parse_optional_int
from .components import FieldGroup, FormBanner, FormField, auto_wrap
from .theme import px, space
from .widgets import readonly_combobox, set_state, watch_number

DateGetter = Callable[[], "date | None"]
Callback = Callable[[], object]


def _number_text(value: float | None) -> str:
    return "" if value is None else f"{value:g}"


def bind_submit(widgets: list[tk.Misc], on_submit: Callback | None, on_cancel: Callback | None) -> None:
    """Enter saves, Escape cancels, for every input of a form."""
    for widget in widgets:
        target = getattr(widget, "entry", widget)
        if on_submit is not None:
            target.bind("<Return>", lambda _e: (on_submit(), "break")[1], add="+")
            target.bind("<KP_Enter>", lambda _e: (on_submit(), "break")[1], add="+")
        if on_cancel is not None:
            target.bind("<Escape>", lambda _e: (on_cancel(), "break")[1], add="+")


class ExerciseEntryForm(ttk.Frame):
    """Exercise, amount and notes, with a live estimate of minutes and calories.

    Every input variable is watched with ``trace_add``; after each change the
    service calculates the estimate (MET x kg x hours) without saving anything.
    Only the amount fields that apply to the chosen exercise are shown.
    """

    def __init__(self, parent: tk.Misc, service: TrackerService, *, date_getter: DateGetter,
                 on_submit: Callback | None = None, on_cancel: Callback | None = None) -> None:
        super().__init__(parent, style="Card.TFrame")
        self.service = service
        self._date_getter = date_getter
        self._exercises: dict[str, Exercise] = {}
        self._preview_pending = False

        self.exercise_var = tk.StringVar()
        self.sets_var = tk.StringVar(value="3")
        self.reps_var = tk.StringVar()
        self.distance_var = tk.StringVar()
        self.duration_var = tk.StringVar()
        self.notes_var = tk.StringVar()

        self.columnconfigure(0, weight=1, uniform="field")
        self.columnconfigure(1, weight=1, uniform="field")
        gap = space("lg")
        self.banner = FormBanner(self)
        self.banner.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, space("md")))
        self.banner.hide()
        self.fields = FieldGroup(self.banner)
        add = self.fields.add

        self.exercise_field = add(FormField(
            self, "Exercise", lambda p: readonly_combobox(p, self.exercise_var, [], width=34), required=True,
            hint="Choose what you did.", sticky="ew",
            tooltip="Each exercise knows how its calories are worked out. Add your own on the Exercises page."))
        self.exercise_field.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, space("md")))
        self.exercise_combo: ttk.Combobox = self.exercise_field.input  # type: ignore[assignment]

        self.sets_field = add(FormField(
            self, "Sets", lambda p: ttk.Spinbox(p, from_=1, to=100, increment=1, textvariable=self.sets_var,
                                                width=8), hint="Example: 3"))
        self.reps_field = add(FormField(
            self, "Reps per set", lambda p: ttk.Entry(p, textvariable=self.reps_var, width=10),
            hint="Example: 12", keys=("Reps", "Reps per set"), required=True))
        self.distance_field = add(FormField(
            self, "Distance (km)", lambda p: ttk.Entry(p, textvariable=self.distance_var, width=10),
            hint="Example: 2.5 for 2.5 km", required=True))
        self.duration_field = add(FormField(
            self, "Duration (min)", lambda p: ttk.Entry(p, textvariable=self.duration_var, width=10),
            hint="Example: 30", keys=("Duration (min)", "Duration (minutes)", "Duration"),
            tooltip="How long you exercised, in minutes. For reps and distance exercises you can leave it "
                    "blank: it is estimated from the exercise's usual pace."))
        self.notes_field = add(FormField(
            self, "Notes", lambda p: ttk.Entry(p, textvariable=self.notes_var), sticky="ew",
            hint="Optional. Example: easy pace, felt good"))
        self.sets_spin: ttk.Spinbox = self.sets_field.input  # type: ignore[assignment]
        self.reps_entry: ttk.Entry = self.reps_field.input  # type: ignore[assignment]
        self.distance_entry: ttk.Entry = self.distance_field.input  # type: ignore[assignment]
        self.duration_entry: ttk.Entry = self.duration_field.input  # type: ignore[assignment]
        self._amount_grid = {
            self.sets_field: (2, 0), self.reps_field: (2, 1), self.distance_field: (3, 0),
            self.duration_field: (3, 1),
        }
        for field, (row, column) in self._amount_grid.items():
            field.grid(row=row, column=column, sticky="new", padx=(0, gap) if column == 0 else 0,
                       pady=(0, space("md")))
        self.notes_field.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(0, space("md")))

        preview = ttk.Frame(self, style="Card.TFrame")
        preview.grid(row=5, column=0, columnspan=2, sticky="ew")
        ttk.Label(preview, text="Estimate", style="Section.TLabel").pack(anchor="w")
        self.preview_value = ttk.Label(preview, text="–", style="Preview.TLabel")
        self.preview_value.pack(anchor="w")
        self.preview_detail = ttk.Label(preview, text="", style="CardMuted.TLabel", wraplength=px(420),
                                        justify="left")
        self.preview_detail.pack(anchor="w", fill="x")
        auto_wrap(self.preview_detail)

        watch_number(self.sets_var, self.sets_spin, integer=True)
        watch_number(self.reps_var, self.reps_entry, integer=True)
        watch_number(self.distance_var, self.distance_entry)
        watch_number(self.duration_var, self.duration_entry)
        self.sets_field.watch(self.sets_var)
        self.reps_field.watch(self.reps_var)
        self.distance_field.watch(self.distance_var)
        self.duration_field.watch(self.duration_var)
        self.exercise_field.watch(self.exercise_var)
        self.exercise_var.trace_add("write", lambda *_: self._on_exercise_change())
        for var in (self.sets_var, self.reps_var, self.distance_var, self.duration_var):
            var.trace_add("write", lambda *_: self.schedule_preview())
        bind_submit([self.exercise_combo, self.sets_spin, self.reps_entry, self.distance_entry,
                     self.duration_entry, self.notes_field.input], on_submit, on_cancel)

        self.reload_exercises(prefer_last_used=True)

    # -- exercise list
    def reload_exercises(self, *, prefer_last_used: bool = False) -> None:
        """Refresh the exercise list (after the library changes); keeps the current choice if possible.

        On first use the exercise from the most recent log entry is chosen (smart default).
        """
        exercises = self.service.list_exercises()
        self._exercises = {exercise.name: exercise for exercise in exercises}
        self.exercise_combo.configure(values=list(self._exercises))
        current = self.exercise_var.get()
        if prefer_last_used or current not in self._exercises:
            last_id = self.service.last_exercise_id()
            last = next((e.name for e in exercises if e.id == last_id), None)
            choice = last if prefer_last_used and last else (current if current in self._exercises else last)
            self.exercise_var.set(choice or next(iter(self._exercises), ""))
        else:
            self._on_exercise_change()

    def selected_exercise(self) -> Exercise | None:
        return self._exercises.get(self.exercise_var.get())

    def _on_exercise_change(self) -> None:
        exercise = self.selected_exercise()
        tracking = exercise.tracking_type if exercise else None
        visible = {
            self.sets_field: tracking is TrackingType.REPS,
            self.reps_field: tracking is TrackingType.REPS,
            self.distance_field: tracking is TrackingType.DISTANCE,
            self.duration_field: exercise is not None,
        }
        for field, show in visible.items():
            if show:
                field.grid()
            else:
                field.clear_error()
                field.grid_remove()
        set_state((self.sets_spin, self.reps_entry), tracking is TrackingType.REPS)
        set_state((self.distance_entry,), tracking is TrackingType.DISTANCE)
        set_state((self.duration_entry,), exercise is not None)
        if exercise is None:
            self.exercise_field.set_hint("No exercises yet: add one on the Exercises page first.")
        else:
            pace = f"  ·  usual pace {exercise.pace_text}" if tracking is not TrackingType.DURATION else ""
            self.exercise_field.set_hint(f"{exercise.tracking_type.label}  ·  calories: {exercise.basis_text}{pace}")
            required = tracking is TrackingType.DURATION
            self.duration_field.set_label("Duration (min) *" if required else "Duration (min)")
            self.duration_field.set_hint("Example: 30" if required else "Example: 30. Leave blank to estimate it.")
        self.schedule_preview()

    # -- values
    def values(self) -> dict[str, object]:
        """The inputs as keyword arguments for ``log_exercise`` / ``update_exercise_entry``.

        Raises :class:`ValidationError` (naming the field) for text that is not a number.
        """
        exercise = self.selected_exercise()
        if exercise is None:
            raise ValidationError("Please choose an exercise.", field="Exercise")
        tracking = exercise.tracking_type
        values: dict[str, object] = {"exercise_id": exercise.id, "sets": None, "reps": None, "distance_km": None,
                                     "duration_min": parse_optional_float(self.duration_var.get(), "Duration (min)"),
                                     "notes": self.notes_var.get()}
        if tracking is TrackingType.REPS:
            values["sets"] = parse_optional_int(self.sets_var.get(), "Sets")
            values["reps"] = parse_optional_int(self.reps_var.get(), "Reps")
        elif tracking is TrackingType.DISTANCE:
            values["distance_km"] = parse_optional_float(self.distance_var.get(), "Distance (km)")
        return values

    def load(self, entry: ExerciseEntry) -> None:
        """Fill the form from an existing entry (edit dialog)."""
        if entry.exercise_name not in self._exercises:
            self.reload_exercises()
        self.exercise_var.set(entry.exercise_name)
        self.sets_var.set("" if entry.sets is None else str(entry.sets))
        self.reps_var.set("" if entry.reps is None else str(entry.reps))
        self.distance_var.set(_number_text(entry.distance_km))
        # An estimated duration is left blank so it is re-estimated if the amount changes.
        self.duration_var.set("" if entry.duration_estimated else _number_text(entry.duration_min))
        self.notes_var.set(entry.notes)

    def clear(self) -> None:
        """Empty the amount fields and any errors (the chosen exercise stays selected)."""
        self.sets_var.set("3")
        for var in (self.reps_var, self.distance_var, self.duration_var, self.notes_var):
            var.set("")
        self.fields.clear()

    def focus_first(self) -> None:
        """Put the cursor in the first field that needs typing."""
        exercise = self.selected_exercise()
        if exercise is None:
            self.exercise_combo.focus_set()
        elif exercise.tracking_type is TrackingType.REPS:
            self.reps_entry.focus_set()
        elif exercise.tracking_type is TrackingType.DISTANCE:
            self.distance_entry.focus_set()
        else:
            self.duration_entry.focus_set()

    # -- live preview
    def schedule_preview(self) -> None:
        """Recalculate once after the current burst of changes (cheap debounce)."""
        if not self._preview_pending:
            self._preview_pending = True
            self.after_idle(self._update_preview)

    def _missing_amount_hint(self, exercise: Exercise) -> str | None:
        """A friendly prompt while the amount has not been typed yet (instead of an error)."""
        tracking = exercise.tracking_type
        if tracking is TrackingType.REPS and not self.reps_var.get().strip():
            return "Type the reps to see the minutes and calories."
        if tracking is TrackingType.DISTANCE and not self.distance_var.get().strip():
            return "Type the distance in km to see the minutes and calories."
        if tracking is TrackingType.DURATION and not self.duration_var.get().strip():
            return "Type the minutes to see the calories."
        return None

    def _update_preview(self) -> None:
        self._preview_pending = False
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        exercise = self.selected_exercise()
        if exercise is None:
            self.preview_value.configure(text="–")
            self.preview_detail.configure(text="Choose an exercise to see the calories.")
            return
        try:
            log_date = self._date_getter()
            if log_date is None:
                raise ValidationError("Choose a date to see the calories.")
            values = self.values()
            values.pop("notes")
            metrics = self.service.preview_exercise(log_date, **values)  # type: ignore[arg-type]
        except AppError as exc:
            self.preview_value.configure(text="–")
            self.preview_detail.configure(text=self._missing_amount_hint(exercise) or exc.message)
            return
        self.preview_value.configure(text=f"{fmt_minutes(metrics.minutes)}  ·  {fmt_kcal(metrics.calories)}")
        detail = f"Worked out with a body weight of {metrics.weight_kg:.1f} kg"
        if metrics.duration_estimated:
            detail += f"; time estimated from the usual pace ({exercise.pace_text})"
        self.preview_detail.configure(text=detail + ".")


def suggest_meal_type(hour: int) -> MealType:
    """A sensible default meal type for the time of day."""
    if hour < 11:
        return MealType.BREAKFAST
    if hour < 15:
        return MealType.LUNCH
    if 17 <= hour < 21:
        return MealType.DINNER
    return MealType.SNACK


class MealForm(ttk.Frame):
    """Meal name, type, calories, optional macros and notes.

    Picking a meal you logged before from the name list fills in its type,
    calories and macros automatically.
    """

    def __init__(self, parent: tk.Misc, service: TrackerService, *, on_submit: Callback | None = None,
                 on_cancel: Callback | None = None) -> None:
        super().__init__(parent, style="Card.TFrame")
        self.service = service
        self._templates: dict[str, MealEntry] = {}

        self.name_var = tk.StringVar()
        self.type_var = tk.StringVar(value=suggest_meal_type(service.now().hour).label)
        self.calories_var = tk.StringVar()
        self.protein_var = tk.StringVar()
        self.carbs_var = tk.StringVar()
        self.fat_var = tk.StringVar()
        self.notes_var = tk.StringVar()

        for column in range(3):
            self.columnconfigure(column, weight=1, uniform="meal")
        gap = space("lg")
        self.banner = FormBanner(self)
        self.banner.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, space("md")))
        self.banner.hide()
        self.fields = FieldGroup(self.banner)
        add = self.fields.add

        self.name_field = add(FormField(
            self, "Meal name", lambda p: ttk.Combobox(p, textvariable=self.name_var, width=34), required=True,
            hint="Example: Chicken salad. Pick an earlier meal to fill in the rest.", sticky="ew",
            keys=("Meal name", "Name")))
        self.name_field.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(0, space("md")))
        self.name_combo: ttk.Combobox = self.name_field.input  # type: ignore[assignment]
        self.name_combo.bind("<<ComboboxSelected>>", lambda _e: self._apply_template())

        self.type_field = add(FormField(
            self, "Meal type", lambda p: readonly_combobox(p, self.type_var, [m.label for m in MealType], width=14),
            required=True, hint="Suggested from the time of day"))
        self.type_field.grid(row=2, column=0, sticky="new", padx=(0, gap), pady=(0, space("md")))
        self.calories_field = add(FormField(
            self, "Calories (kcal)", lambda p: ttk.Entry(p, textvariable=self.calories_var, width=10),
            required=True, hint="Example: 450", keys=("Calories", "Calories (kcal)"),
            tooltip="The energy in the meal, from the food label or a calorie table."))
        self.calories_field.grid(row=2, column=1, columnspan=2, sticky="new", pady=(0, space("md")))
        self.calories_entry: ttk.Entry = self.calories_field.input  # type: ignore[assignment]

        macro_inputs = []
        for column, (label, var, example) in enumerate((("Protein (g)", self.protein_var, "Optional. Example: 30"),
                                                        ("Carbs (g)", self.carbs_var, "Optional. Example: 45"),
                                                        ("Fat (g)", self.fat_var, "Optional. Example: 12"))):
            field = add(FormField(self, label, lambda p, v=var: ttk.Entry(p, textvariable=v, width=8), hint=example,
                                  wrap=150))
            field.grid(row=3, column=column, sticky="new", padx=(0, gap) if column < 2 else 0,
                       pady=(0, space("md")))
            watch_number(var, field.input)  # type: ignore[arg-type]
            field.watch(var)
            macro_inputs.append(field.input)

        self.notes_field = add(FormField(self, "Notes", lambda p: ttk.Entry(p, textvariable=self.notes_var),
                                         sticky="ew", hint="Optional. Example: eaten after the gym"))
        self.notes_field.grid(row=4, column=0, columnspan=3, sticky="ew")

        watch_number(self.calories_var, self.calories_entry)
        self.calories_field.watch(self.calories_var)
        self.name_field.watch(self.name_var)
        bind_submit([self.name_combo, self.type_field.input, self.calories_entry, *macro_inputs,
                     self.notes_field.input], on_submit, on_cancel)
        self.reload_templates()

    def reload_templates(self) -> None:
        self._templates = {meal.name: meal for meal in self.service.meal_templates()}
        self.name_combo.configure(values=sorted(self._templates, key=str.casefold))

    def _apply_template(self) -> None:
        template = self._templates.get(self.name_var.get())
        if template is None:
            return
        self.type_var.set(template.meal_type.label)
        self.calories_var.set(_number_text(template.calories))
        self.protein_var.set(_number_text(template.protein_g))
        self.carbs_var.set(_number_text(template.carbs_g))
        self.fat_var.set(_number_text(template.fat_g))

    def values(self) -> dict[str, object]:
        """Inputs as keyword arguments for ``log_meal`` / ``update_meal`` (raises ValidationError)."""
        try:
            meal_type = from_label(MealType, self.type_var.get())
        except ValueError:
            raise ValidationError("Please choose a meal type.", field="Meal type") from None
        return {
            "name": self.name_var.get(),
            "meal_type": meal_type,
            "calories": parse_optional_float(self.calories_var.get(), "Calories"),
            "protein_g": parse_optional_float(self.protein_var.get(), "Protein (g)"),
            "carbs_g": parse_optional_float(self.carbs_var.get(), "Carbs (g)"),
            "fat_g": parse_optional_float(self.fat_var.get(), "Fat (g)"),
            "notes": self.notes_var.get(),
        }

    def load(self, meal: MealEntry) -> None:
        self.name_var.set(meal.name)
        self.type_var.set(meal.meal_type.label)
        self.calories_var.set(_number_text(meal.calories))
        self.protein_var.set(_number_text(meal.protein_g))
        self.carbs_var.set(_number_text(meal.carbs_g))
        self.fat_var.set(_number_text(meal.fat_g))
        self.notes_var.set(meal.notes)

    def clear(self) -> None:
        for var in (self.name_var, self.calories_var, self.protein_var, self.carbs_var, self.fat_var,
                    self.notes_var):
            var.set("")
        self.type_var.set(suggest_meal_type(self.service.now().hour).label)
        self.fields.clear()

    def focus_first(self) -> None:
        self.name_combo.focus_set()
