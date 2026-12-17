"""Goals: active goals with progress, a goal form and the goal history."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ...models import Goal, GoalType, from_label
from ...validation import parse_optional_float
from ..base import BaseView
from ..components import Card, EmptyState, FieldGroup, FormBanner, FormField, GoalProgressRow, auto_wrap, button
from ..forms import bind_submit
from ..theme import px, space
from ..widgets import Column, DataTable, DateField, readonly_combobox

SHOW_CHOICES = ("All", "Active", "Paused")

_TYPE_HINTS = {
    GoalType.DAILY_BURN: "Calories to burn through exercise each day.",
    GoalType.WEEKLY_MINUTES: "Exercise minutes per week, Monday to Sunday. 150 is the WHO minimum.",
    GoalType.TARGET_WEIGHT: "The body weight you want to reach. Add a deadline to check your pace.",
    GoalType.DAILY_INTAKE: "The most calories you want to eat in a day. Going over shows as Behind.",
}
_TARGET_EXAMPLES = {
    GoalType.DAILY_BURN: "Example: 400", GoalType.WEEKLY_MINUTES: "Example: 150",
    GoalType.TARGET_WEIGHT: "Example: 70", GoalType.DAILY_INTAKE: "Example: 2200",
}


class GoalsView(BaseView):
    title = "Goals"
    purpose = "Set daily or weekly targets and see at a glance whether you are on track."
    icon = "goals"

    def build(self) -> None:
        self.add_action("New goal", self.new_entry, tooltip="Empty the form to set a new goal (Ctrl+N)")
        self._editing: Goal | None = None
        self._goals: dict[int, Goal] = {}
        page = self.content
        page.columnconfigure(0, weight=3, uniform="goals")
        page.columnconfigure(1, weight=2, uniform="goals")
        gap = space("md")

        self.active_card = Card(page, title="Active goals", subtitle="Updated every time you open this page",
                                icon="goals")
        self.active_card.grid(row=0, column=0, sticky="nsew", padx=(0, gap // 2))

        self.form_card = Card(page, title="Set a goal", icon="plus")
        self.form_card.grid(row=0, column=1, sticky="nsew", padx=(gap // 2, 0))
        form = self.form_card.body
        form.columnconfigure(0, weight=1)
        self.type_var = tk.StringVar(value=GoalType.WEEKLY_MINUTES.label)
        self.target_var = tk.StringVar()
        self.notes_var = tk.StringVar()
        self.banner = FormBanner(form)
        self.banner.grid(row=0, column=0, sticky="ew", pady=(0, space("md")))
        self.banner.hide()
        self.fields = FieldGroup(self.banner)
        add = self.fields.add
        pad = (0, space("md"))
        self.type_field = add(FormField(form, "Goal", lambda p: readonly_combobox(
            p, self.type_var, [g.label for g in GoalType], width=26), required=True, sticky="ew",
            keys=("Goal", "Goal type")))
        self.type_field.grid(row=1, column=0, sticky="ew", pady=pad)
        self.type_combo: ttk.Combobox = self.type_field.input

        def target_input(parent: tk.Misc) -> ttk.Frame:
            frame = ttk.Frame(parent, style="Card.TFrame")
            entry = ttk.Entry(frame, textvariable=self.target_var, width=10)
            entry.pack(side="left")
            self.unit_label = ttk.Label(frame, text="", style="CardMuted.TLabel")
            self.unit_label.pack(side="left", padx=(space("sm") - 2, 0))
            frame.entry = entry
            return frame

        self.target_field = add(FormField(form, "Target", target_input, required=True, keys=("Target",)))
        self.target_field.grid(row=2, column=0, sticky="ew", pady=pad)
        self.target_field.watch(self.target_var)
        self.deadline_field_box = add(FormField(
            form, "Deadline", lambda p: DateField(p, today_getter=self.service.today, allow_blank=True,
                                                  limit_to_today=False, label="Deadline"),
            hint="Optional, for weight goals. Example: 2027-03-01", keys=("Deadline",)))
        self.deadline_field_box.grid(row=3, column=0, sticky="ew", pady=pad)
        self.deadline_field: DateField = self.deadline_field_box.input
        self.deadline_field_box.watch(self.deadline_field.var)
        self.notes_field = add(FormField(form, "Notes", lambda p: ttk.Entry(p, textvariable=self.notes_var),
                                         sticky="ew", hint="Optional. Example: ready for the 10 km run in March"))
        self.notes_field.grid(row=4, column=0, sticky="ew", pady=pad)
        self.replace_note = ttk.Label(form, text="", style="CardMuted.TLabel", justify="left", wraplength=px(300))
        self.replace_note.grid(row=5, column=0, sticky="ew")
        auto_wrap(self.replace_note)
        buttons = ttk.Frame(form, style="Card.TFrame")
        buttons.grid(row=6, column=0, sticky="ew", pady=(space("md"), 0))
        self.save_button = button(buttons, "Save goal", self._save, kind="primary", tooltip="Save the goal (Enter)")
        self.save_button.pack(side="left")
        self.primary_button = self.save_button
        self.cancel_button = button(buttons, "Cancel", self._new, tooltip="Stop editing (Esc)")
        self.type_var.trace_add("write", lambda *_: self._update_type())
        bind_submit([self.target_field.input, self.deadline_field, self.notes_field.input], self._save, self._new)

        history = Card(page, title="All goals", subtitle="Past goals stay here until you delete them", icon="reports")
        history.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(space("lg"), 0))
        assert history.actions is not None
        self.show_var = tk.StringVar(value=SHOW_CHOICES[0])
        ttk.Label(history.actions, text="Show", style="CardMuted.TLabel").pack(side="left",
                                                                               padx=(0, space("sm") - 2))
        readonly_combobox(history.actions, self.show_var, SHOW_CHOICES, width=8).pack(side="left")
        self.show_var.trace_add("write", lambda *_: self._fill_history())
        self.history_table = DataTable(history.body, [
            Column("goal", "Goal", 190, stretch=True), Column("target", "Target", 120, "e", numeric=True),
            Column("start", "Started", 95), Column("deadline", "Deadline", 95), Column("state", "State", 75),
            Column("notes", "Notes", 180, stretch=True),
        ], height=5, empty_text="No goals yet. Use the form above to set your first one.",
            on_activate=lambda iid: self._edit(int(iid)))
        self.history_table.pack(fill="both", expand=True)
        self.history_table.bind_select(self._history_selected)
        row = ttk.Frame(history.body, style="Card.TFrame")
        row.pack(fill="x", pady=(space("sm"), 0))
        button(row, "Edit", lambda: self._on_history(self._edit), small=True,
               tooltip="Change the selected goal (or double-click it)").pack(side="left")
        self.toggle_button = button(row, "Pause", lambda: self._on_history(self._toggle), small=True,
                                    tooltip="Pause or restart the selected goal; paused goals keep their history")
        self.toggle_button.pack(side="left", padx=(space("sm") - 2, 0))
        button(row, "Delete", lambda: self._on_history(self._delete), small=True, kind="secondary",
               tooltip="Delete the selected goal").pack(side="left", padx=(space("sm") - 2, 0))
        page.rowconfigure(1, weight=1)
        self._update_type()

    def refresh(self) -> None:
        with self.guarded():
            self._fill_active()
            goals = self.service.list_goals()
            self._goals = {g.id: g for g in goals if g.id is not None}
            self._fill_history()
            if self._editing is not None and self._editing.id not in self._goals:
                self._new()
            self._update_replace_note()

    def _fill_history(self) -> None:
        show = self.show_var.get()
        goals = [g for g in self._goals.values()
                 if show == "All" or (show == "Active") == g.is_active]
        self.history_table.set_rows(
            (str(g.id), (g.goal_type.label, g.target_text, g.start_date.isoformat(),
                         g.end_date.isoformat() if g.end_date else "", "Active" if g.is_active else "Paused",
                         g.notes))
            for g in goals
        )
        if self._goals and not goals:
            self.history_table.set_empty_text(f"No {show.lower()} goals. Choose All to see every goal.")
        else:
            self.history_table.set_empty_text("No goals yet. Use the form above to set your first one.")

    def _fill_active(self) -> None:
        body = self.active_card.body
        for child in body.winfo_children():
            child.destroy()
        progress = self.service.goal_progress()
        if not progress:
            EmptyState(body, icon="goals", title="No active goals",
                       text="A goal turns your records into progress bars here and on the Dashboard.",
                       action_text="Set your first goal", command=self.new_entry).pack(expand=True,
                                                                                       pady=space("lg"))
            return
        for item in progress:
            GoalProgressRow(body, item).pack(fill="x")
            actions = ttk.Frame(body, style="Card.TFrame")
            actions.pack(fill="x", pady=(2, space("sm")))
            goal_id = item.goal.id
            button(actions, "Edit", lambda g=goal_id: self._edit(g), small=True).pack(side="left")
            button(actions, "Pause", lambda g=goal_id: self._toggle(g), small=True,
                   tooltip="Stop tracking this goal for now; it stays in the history").pack(
                side="left", padx=(space("sm") - 2, 0))
            ttk.Separator(body).pack(fill="x")

    def _goal_type(self) -> GoalType:
        return from_label(GoalType, self.type_var.get())

    def _update_type(self) -> None:
        goal_type = self._goal_type()
        self.unit_label.configure(text=goal_type.unit)
        self.type_field.set_hint(_TYPE_HINTS[goal_type])
        self.target_field.set_hint(_TARGET_EXAMPLES[goal_type])
        is_weight = goal_type is GoalType.TARGET_WEIGHT
        self.deadline_field.set_enabled(is_weight)
        self.deadline_field_box.set_hint("Optional. Example: 2027-03-01" if is_weight
                                         else "Only used for weight goals.")
        if not is_weight:
            self.deadline_field.set(None, notify=False)
        self._update_replace_note()

    def _active_of_type(self, goal_type: GoalType) -> Goal | None:
        return next((g for g in self._goals.values() if g.is_active and g.goal_type is goal_type), None)

    def _update_replace_note(self) -> None:
        """Say in advance that saving replaces the current goal of this type (instead of asking afterwards)."""
        current = self._active_of_type(self._goal_type()) if self._editing is None else None
        self.replace_note.configure(
            text=f"Saving replaces your current goal ({current.target_text}). It stays in the history as paused."
            if current else "")

    def new_entry(self) -> None:
        self._new()
        self.type_combo.focus_set()

    def _new(self) -> None:
        self._editing = None
        self.form_card.set_title("Set a goal")
        self.type_combo.configure(state="readonly")
        self.target_var.set("")
        self.notes_var.set("")
        self.deadline_field.set(None, notify=False)
        self.fields.clear()
        self.save_button.configure(text="Save goal")
        self.cancel_button.pack_forget()
        self._update_replace_note()

    def _edit(self, goal_id: int | None) -> None:
        goal = self._goals.get(goal_id or -1)
        if goal is None:
            return
        self._editing = goal
        self.fields.clear()
        self.form_card.set_title(f"Edit goal: {goal.goal_type.label}")
        self.type_var.set(goal.goal_type.label)
        self.type_combo.configure(state="disabled")
        self.target_var.set(f"{goal.target_value:g}")
        self.deadline_field.set(goal.end_date, notify=False)
        self.notes_var.set(goal.notes)
        self.save_button.configure(text="Save changes")
        self.cancel_button.pack(side="left", padx=(space("sm"), 0))
        self._update_replace_note()
        self.target_field.focus_input()

    def _save(self) -> None:
        goal_type = self._goal_type()
        editing = self._editing
        replaced = self._active_of_type(goal_type) if editing is None else None
        with self.guarded(self.fields) as outcome:
            target = parse_optional_float(self.target_var.get(), f"Target ({goal_type.unit})")
            target = self.service.check_goal_target(goal_type, target)
            deadline = self.deadline_field.get()
            if editing is not None and editing.id is not None:
                saved = self.service.update_goal(editing.id, target, end_date=deadline, notes=self.notes_var.get())
            else:
                saved = self.service.create_goal(goal_type, target, end_date=deadline, notes=self.notes_var.get())
        if outcome:
            extra = " (the previous one is paused)" if replaced is not None else ""
            self.notify(f"Saved goal: {saved.goal_type.label}, {saved.target_text}{extra}")
            self._new()
            self.data_changed()
            self.refresh()

    def _history_selected(self, iid: str | None) -> None:
        goal = self._goals.get(int(iid)) if iid else None
        self.toggle_button.configure(text="Pause" if goal is None or goal.is_active else "Restart")

    def _on_history(self, action) -> None:
        iid = self.history_table.selected()
        if iid is None:
            self.notify("Select a goal in the table first.", "info")
            return
        action(int(iid))

    def _toggle(self, goal_id: int | None) -> None:
        goal = self._goals.get(goal_id or -1)
        if goal is None or goal.id is None:
            return
        with self.guarded() as outcome:
            self.service.set_goal_active(goal.id, not goal.is_active)
        if outcome:
            self.notify(f"{'Paused' if goal.is_active else 'Restarted'} goal: {goal.goal_type.label}")
            self.data_changed()
            self.refresh()

    def _delete(self, goal_id: int | None) -> None:
        goal = self._goals.get(goal_id or -1)
        if goal is None or goal.id is None:
            return
        if not self.confirm("Delete goal", f"Delete the goal “{goal.goal_type.label}: {goal.target_text}”?\n\n"
                                           "Only the goal is removed; your diary records stay. "
                                           "This cannot be undone."):
            return
        with self.guarded() as outcome:
            self.service.delete_goal(goal.id)
        if outcome:
            self.notify(f"Deleted goal: {goal.goal_type.label}")
            if self._editing is not None and self._editing.id == goal.id:
                self._new()
            self.data_changed()
            self.refresh()
