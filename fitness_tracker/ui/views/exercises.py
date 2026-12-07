"""Exercises: the exercise library (create, edit, delete)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ...config import DEFAULT_MINUTES_PER_KM, DEFAULT_SECONDS_PER_REP
from ...errors import ValidationError
from ...models import CalorieBasis, Exercise, TrackingType, from_label
from ...validation import parse_optional_float
from ..base import BaseView
from ..components import Card, FieldGroup, FormBanner, FormField, Tooltip, auto_wrap, button
from ..forms import bind_submit
from ..theme import px, space
from ..widgets import Column, DataTable, readonly_combobox, set_state, watch_number

MET_HELP = ("MET (metabolic equivalent) says how hard an activity is compared with sitting still (1.0). "
            "Calories = MET × body weight (kg) × hours, so heavier people burn more for the same exercise.")


def _number_text(value: float | None) -> str:
    return "" if value is None else f"{value:g}"


class ExercisesView(BaseView):
    title = "Exercises"
    purpose = "Your exercise library. Each exercise has its own rule for working out calories."
    icon = "exercises"

    def build(self) -> None:
        self.add_action("New exercise", self.new_entry, tooltip="Empty the form to add an exercise (Ctrl+N)")
        page = self.content
        page.columnconfigure(0, weight=3, uniform="ex")
        page.columnconfigure(1, weight=2, uniform="ex")
        page.rowconfigure(0, weight=1)
        self._editing: Exercise | None = None
        self._usage: dict[int, int] = {}
        self._rows: list[tuple[Exercise, int]] = []
        gap = space("md")

        # Left: library table with a live filter
        list_card = Card(page, title="Library", icon="exercises")
        list_card.grid(row=0, column=0, sticky="nsew", padx=(0, gap // 2))
        assert list_card.actions is not None
        self.filter_var = tk.StringVar()
        ttk.Label(list_card.actions, text="Filter", style="CardMuted.TLabel").pack(side="left",
                                                                                   padx=(0, space("sm") - 2))
        filter_entry = ttk.Entry(list_card.actions, textvariable=self.filter_var, width=20)
        filter_entry.pack(side="left")
        Tooltip(filter_entry, "Type part of a name or description, e.g. “run”")
        self.filter_var.trace_add("write", lambda *_: self._fill_table())
        self.count_label = ttk.Label(list_card.body, text="", style="CardMuted.TLabel")
        self.count_label.pack(side="bottom", anchor="w", pady=(space("sm"), 0))
        self.table = DataTable(list_card.body, [
            Column("name", "Name", 140, stretch=True), Column("type", "Measured in", 105),
            Column("basis", "Calories", 115), Column("pace", "Usual pace", 95),
            Column("uses", "Logged", 70, "e", numeric=True),
        ], height=12, empty_icon="exercises", empty_title="No exercises yet",
            empty_text="Add the exercises you do. Each one gets its own calorie rule.",
            empty_action=("New exercise", self.new_entry))
        self.table.pack(fill="both", expand=True)
        self.table.bind_select(self._on_select)

        # Right: the form
        self.form_card = Card(page, title="New exercise", icon="plus")
        self.form_card.grid(row=0, column=1, sticky="nsew", padx=(gap // 2, 0))
        form = self.form_card.body
        form.columnconfigure(0, weight=1)
        self.name_var = tk.StringVar()
        self.tracking_var = tk.StringVar(value=TrackingType.REPS.label)
        self.basis_var = tk.StringVar(value=CalorieBasis.MET.value)
        self.met_var = tk.StringVar()
        self.per_unit_var = tk.StringVar()
        self.seconds_var = tk.StringVar(value=f"{DEFAULT_SECONDS_PER_REP:g}")
        self.minutes_km_var = tk.StringVar(value=f"{DEFAULT_MINUTES_PER_KM:g}")
        self.description_var = tk.StringVar()
        self.recalculate_var = tk.BooleanVar(value=True)

        self.banner = FormBanner(form)
        self.banner.grid(row=0, column=0, sticky="ew", pady=(0, space("md")))
        self.banner.hide()
        self.fields = FieldGroup(self.banner)
        add = self.fields.add
        pad = (0, space("md"))
        self.name_field = add(FormField(form, "Name", lambda p: ttk.Entry(p, textvariable=self.name_var),
                                        required=True, sticky="ew", hint="Example: Kettlebell swings",
                                        keys=("Exercise name", "Name")))
        self.name_field.grid(row=1, column=0, sticky="ew", pady=pad)
        self.tracking_field = add(FormField(
            form, "Measured in", lambda p: readonly_combobox(p, self.tracking_var, [t.label for t in TrackingType]),
            required=True, hint="How you count it when you log it: reps, km or minutes.",
            keys=("Tracking type", "Measured in")))
        self.tracking_field.grid(row=2, column=0, sticky="ew", pady=pad)

        def basis_input(parent: tk.Misc) -> ttk.Frame:
            frame = ttk.Frame(parent, style="Card.TFrame")
            ttk.Radiobutton(frame, text="MET value", value=CalorieBasis.MET.value, variable=self.basis_var,
                            style="Card.TRadiobutton").pack(side="left")
            self.per_unit_radio = ttk.Radiobutton(frame, text="Calories per rep", value=CalorieBasis.PER_UNIT.value,
                                                  variable=self.basis_var, style="Card.TRadiobutton")
            self.per_unit_radio.pack(side="left", padx=(space("md"), 0))
            return frame

        self.basis_field = add(FormField(form, "Calories based on", basis_input, required=True,
                                         hint="A MET value uses your body weight; a fixed amount does not.",
                                         tooltip=MET_HELP, keys=("Calorie basis",)))
        self.basis_field.grid(row=3, column=0, sticky="ew", pady=pad)
        self.met_field = add(FormField(form, "MET value", lambda p: ttk.Entry(p, textvariable=self.met_var, width=10),
                                       required=True, hint="Example: 8 for cycling (walking 3.5, running 9.8)",
                                       tooltip=MET_HELP))
        self.per_unit_field = add(FormField(
            form, "Calories per rep", lambda p: ttk.Entry(p, textvariable=self.per_unit_var, width=10), required=True,
            hint="Example: 0.5", keys=("Calories per", "Calories per rep")))
        self.seconds_field = add(FormField(
            form, "Seconds per rep", lambda p: ttk.Entry(p, textvariable=self.seconds_var, width=10),
            hint="Example: 3. Used to estimate the time from sets × reps."))
        self.minutes_km_field = add(FormField(
            form, "Minutes per km", lambda p: ttk.Entry(p, textvariable=self.minutes_km_var, width=10),
            hint="Example: 6. Used to estimate the time from the distance."))
        for row, field in enumerate((self.met_field, self.per_unit_field, self.seconds_field, self.minutes_km_field),
                                    start=4):
            field.grid(row=row, column=0, sticky="ew", pady=pad)
        self.description_field = add(FormField(
            form, "Description", lambda p: ttk.Entry(p, textvariable=self.description_var), sticky="ew",
            hint="Optional. Example: with a 16 kg kettlebell"))
        self.description_field.grid(row=8, column=0, sticky="ew", pady=pad)

        for var, field in ((self.met_var, self.met_field), (self.per_unit_var, self.per_unit_field),
                           (self.seconds_var, self.seconds_field), (self.minutes_km_var, self.minutes_km_field)):
            watch_number(var, field.input)  # type: ignore[arg-type]
            field.watch(var)
        self.name_field.watch(self.name_var)
        self.tracking_var.trace_add("write", lambda *_: self._update_fields())
        self.basis_var.trace_add("write", lambda *_: self._update_fields())
        bind_submit([f.input for f in self.fields.fields if isinstance(f.input, ttk.Entry)], self._save, self.new_entry)

        self.usage_label = ttk.Label(form, text="", style="CardMuted.TLabel", wraplength=px(300), justify="left")
        self.usage_label.grid(row=9, column=0, sticky="ew")
        auto_wrap(self.usage_label)
        self.recalculate_check = ttk.Checkbutton(form, variable=self.recalculate_var, style="Card.TCheckbutton",
                                                 text="Update past entries if the calorie rule changes")
        self.recalculate_check.grid(row=10, column=0, sticky="w", pady=(space("sm"), 0))
        Tooltip(self.recalculate_check, "Recalculates the minutes and calories of every logged entry of this "
                                        "exercise with the new values. Untick to keep the stored numbers.")
        buttons = ttk.Frame(form, style="Card.TFrame")
        buttons.grid(row=11, column=0, sticky="ew", pady=(space("lg"), 0))
        self.save_button = button(buttons, "Save exercise", self._save, kind="primary",
                                  tooltip="Save the exercise (Enter)")
        self.save_button.pack(side="left")
        self.primary_button = self.save_button
        button(buttons, "Cancel", self.new_entry, tooltip="Discard the changes and empty the form (Esc)").pack(
            side="left", padx=(space("sm"), 0))
        self.delete_button = button(buttons, "Delete", self._delete, kind="danger",
                                    tooltip="Delete this exercise (only possible when it has never been logged)")
        self.delete_button.pack(side="right")
        self._new()

    # -- table
    def refresh(self) -> None:
        with self.guarded():
            self._rows = self.service.list_exercises_with_usage()
            self._usage = {exercise.id: uses for exercise, uses in self._rows if exercise.id is not None}
            self._fill_table()
            if self._editing is not None and self._editing.id not in self._usage:
                self._new()   # the exercise was deleted elsewhere

    def _fill_table(self) -> None:
        text = self.filter_var.get().strip().casefold()
        rows = [(exercise, uses) for exercise, uses in self._rows
                if text in exercise.name.casefold() or text in exercise.description.casefold()]
        self.table.set_rows(
            (str(exercise.id), (exercise.name, exercise.tracking_type.label, exercise.basis_text,
                                exercise.pace_text, uses))
            for exercise, uses in rows
        )
        if text and self._rows:
            self.table.set_empty_text(f"Nothing matches “{self.filter_var.get().strip()}”. Try a shorter word.",
                                      title="No matching exercises")
        else:
            self.table.set_empty_text("Add the exercises you do. Each one gets its own calorie rule.",
                                      title="No exercises yet")
        total = len(self._rows)
        self.count_label.configure(text=f"Showing {len(rows)} of {total} exercises. Select one to edit it.")

    def _on_select(self, iid: str | None) -> None:
        if iid is None:
            return
        with self.guarded():
            self._load(self.service.get_exercise(int(iid)))

    # -- form
    def _tracking(self) -> TrackingType:
        try:
            return from_label(TrackingType, self.tracking_var.get())
        except ValueError:
            return TrackingType.REPS

    def _update_fields(self) -> None:
        tracking = self._tracking()
        unit = tracking.unit
        self.per_unit_radio.configure(text=f"Calories per {unit}")
        self.per_unit_field.set_label(f"Calories per {unit} *")
        self.per_unit_field.set_hint({"rep": "Example: 0.5", "km": "Example: 60", "min": "Example: 7"}.get(
            unit, "Example: 1"))
        is_met = self.basis_var.get() == CalorieBasis.MET.value
        visible = {self.met_field: is_met, self.per_unit_field: not is_met,
                   self.seconds_field: tracking is TrackingType.REPS,
                   self.minutes_km_field: tracking is TrackingType.DISTANCE}
        for field, show in visible.items():
            if show:
                field.grid()
            else:
                field.clear_error()
                field.grid_remove()
        set_state((self.met_field.input,), is_met)
        set_state((self.per_unit_field.input,), not is_met)

    def new_entry(self) -> None:
        self._new()
        self.name_field.input.focus_set()

    def _new(self) -> None:
        self._editing = None
        self.form_card.set_title("New exercise")
        self.name_var.set("")
        self.tracking_var.set(TrackingType.REPS.label)
        self.basis_var.set(CalorieBasis.MET.value)
        self.met_var.set("")
        self.per_unit_var.set("")
        self.seconds_var.set(f"{DEFAULT_SECONDS_PER_REP:g}")
        self.minutes_km_var.set(f"{DEFAULT_MINUTES_PER_KM:g}")
        self.description_var.set("")
        self.fields.clear()
        self.usage_label.configure(text="")
        self.recalculate_check.grid_remove()
        self.delete_button.configure(state="disabled")
        self.table.clear_selection()

    def _load(self, exercise: Exercise) -> None:
        self._editing = exercise
        self.fields.clear()
        self.form_card.set_title(f"Edit {exercise.name}")
        self.name_var.set(exercise.name)
        self.tracking_var.set(exercise.tracking_type.label)
        self.basis_var.set(exercise.calorie_basis.value)
        self.met_var.set(_number_text(exercise.met_value))
        self.per_unit_var.set(_number_text(exercise.calories_per_unit))
        self.seconds_var.set(_number_text(exercise.seconds_per_rep))
        self.minutes_km_var.set(_number_text(exercise.minutes_per_km))
        self.description_var.set(exercise.description)
        uses = self._usage.get(exercise.id or -1, 0)
        if uses:
            self.usage_label.configure(text=f"Logged {uses} time{'' if uses == 1 else 's'}. What it is measured in "
                                            "cannot change, and it cannot be deleted while it is in use.")
            self.recalculate_var.set(True)
            self.recalculate_check.configure(text=f"Update the {uses} past entr{'y' if uses == 1 else 'ies'} if the "
                                                  "calorie rule changes")
            self.recalculate_check.grid()
        else:
            self.usage_label.configure(text="Not logged yet, so every value can change.")
            self.recalculate_check.grid_remove()
        self.delete_button.configure(state="disabled" if uses else "normal")

    def _form_exercise(self) -> Exercise:
        try:
            tracking = from_label(TrackingType, self.tracking_var.get())
        except ValueError:
            raise ValidationError("Please choose what the exercise is measured in.", field="Tracking type") from None
        basis = CalorieBasis(self.basis_var.get())
        return Exercise(
            name=self.name_var.get(),
            tracking_type=tracking,
            calorie_basis=basis,
            met_value=parse_optional_float(self.met_var.get(), "MET value") if basis is CalorieBasis.MET else None,
            calories_per_unit=(parse_optional_float(self.per_unit_var.get(), f"Calories per {tracking.unit}")
                               if basis is CalorieBasis.PER_UNIT else None),
            seconds_per_rep=parse_optional_float(self.seconds_var.get(), "Seconds per rep"),  # type: ignore[arg-type]
            minutes_per_km=parse_optional_float(self.minutes_km_var.get(), "Minutes per km"),  # type: ignore[arg-type]
            description=self.description_var.get(),
            id=self._editing.id if self._editing else None,
        )

    def _save(self) -> None:
        before = self._editing
        with self.guarded(self.fields) as outcome:
            saved = self.service.save_exercise(self._form_exercise())
        if not outcome:
            return
        message = f"Saved exercise {saved.name}"
        uses = self._usage.get(saved.id or -1, 0)
        maths_changed = before is not None and (
            before.calorie_basis, before.met_value, before.calories_per_unit, before.seconds_per_rep,
            before.minutes_per_km) != (saved.calorie_basis, saved.met_value, saved.calories_per_unit,
                                       saved.seconds_per_rep, saved.minutes_per_km)
        if uses and maths_changed and self.recalculate_var.get():
            with self.guarded():
                changed = self.service.recalculate_entries(exercise_id=saved.id)
                message += f"; {changed} past entr{'y' if changed == 1 else 'ies'} updated"
        self.notify(message)
        self.data_changed()
        self.refresh()
        self.table.select(str(saved.id))
        self._load(saved)

    def _delete(self) -> None:
        exercise = self._editing
        if exercise is None or exercise.id is None:
            return
        if not self.confirm("Delete exercise",
                            f"Delete the exercise “{exercise.name}” from your library?\n\n"
                            "It has never been logged, so no diary records are affected. This cannot be undone."):
            return
        with self.guarded() as outcome:
            self.service.delete_exercise(exercise.id)
        if outcome:
            self.notify(f"Deleted exercise {exercise.name}")
            self._new()
            self.data_changed()
            self.refresh()
