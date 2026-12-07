"""Settings: profile (default body weight), appearance (light/dark), getting started and data tools."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ...formatting import fmt_weight
from ...validation import parse_optional_float
from ..base import BaseView
from ..components import Card, FieldGroup, FormField, auto_wrap, button
from ..theme import px, space
from ..widgets import watch_number


class SettingsView(BaseView):
    title = "Settings"
    purpose = "Your profile, the look of the app, the welcome tour and tools for your data."
    icon = "settings"

    def build(self) -> None:
        self.add_action("Back up database", lambda: self.app.backup_database(), kind="primary",
                        tooltip="Save a copy of all your records to a file you choose (Ctrl+B)")
        page = self.content
        page.columnconfigure(0, weight=1, uniform="settings")
        page.columnconfigure(1, weight=1, uniform="settings")
        gap = space("md")

        # Profile
        profile = Card(page, title="Profile", subtitle="Used to work out the calories you burn", icon="dashboard")
        profile.grid(row=0, column=0, sticky="nsew", padx=(0, gap // 2))
        self.fields = FieldGroup()
        self.weight_var = tk.StringVar()

        def weight_input(parent: tk.Misc) -> ttk.Frame:
            frame = ttk.Frame(parent, style="Card.TFrame")
            entry = ttk.Entry(frame, textvariable=self.weight_var, width=10)
            entry.pack(side="left")
            watch_number(self.weight_var, entry)
            entry.bind("<Return>", lambda _e: self._save_weight())
            entry.bind("<Escape>", lambda _e: self.refresh())
            button(frame, "Save weight", self._save_weight, tooltip="Save the default body weight (Enter)").pack(
                side="left", padx=(space("sm"), 0))
            frame.entry = entry  # type: ignore[attr-defined]
            return frame

        self.weight_field = self.fields.add(FormField(
            profile.body, "Default body weight (kg)", weight_input, hint="Example: 72.5",
            keys=("Default body weight (kg)", "Body weight"),
            tooltip="Used for MET-based calories on days before you first log your weight."))
        self.weight_field.pack(anchor="w", fill="x")
        self.weight_field.watch(self.weight_var)
        self.profile_label = ttk.Label(profile.body, text="", style="CardMuted.TLabel", wraplength=px(320),
                                       justify="left")
        self.profile_label.pack(anchor="w", fill="x", pady=(space("md"), 0))
        auto_wrap(self.profile_label)

        # Appearance
        appearance = Card(page, title="Appearance", subtitle="Applies straight away and is remembered",
                          icon="settings")
        appearance.grid(row=1, column=0, sticky="nsew", padx=(0, gap // 2), pady=(space("lg"), 0))
        self.theme_var = tk.StringVar(value=self.app.theme_mode)
        for value, label, note in (("light", "Light", "Dark sidebar, light pages. Best in bright rooms."),
                                   ("dark", "Dark", "Dark everywhere. Easier on the eyes in the evening.")):
            row = ttk.Frame(appearance.body, style="Card.TFrame")
            row.pack(fill="x", pady=(0, space("sm")))
            ttk.Radiobutton(row, text=label, value=value, variable=self.theme_var, style="Card.TRadiobutton",
                            command=lambda v=value: self.app.set_theme(v)).pack(anchor="w")
            ttk.Label(row, text=note, style="CardHint.TLabel").pack(anchor="w", padx=(px(22), 0))

        # Getting started
        start = Card(page, title="Getting started", subtitle="See the introduction again at any time", icon="help")
        start.grid(row=0, column=1, sticky="nsew", padx=(gap // 2, 0))
        buttons = ttk.Frame(start.body, style="Card.TFrame")
        buttons.pack(anchor="w")
        button(buttons, "Show the welcome screen", self.app.show_welcome).pack(side="left")
        button(buttons, "Take the tour", self.app.start_tour).pack(side="left", padx=(space("sm"), 0))
        button(buttons, "Open help", self.app.show_help, kind="ghost", tooltip="Help guide (F1)").pack(
            side="left", padx=(space("sm"), 0))

        # Data
        data = Card(page, title="Your data", subtitle="Everything is stored in one file on this computer",
                    icon="reports")
        data.grid(row=1, column=1, sticky="nsew", padx=(gap // 2, 0), pady=(space("lg"), 0))
        ttk.Label(data.body, text="Database file", style="Field.TLabel").pack(anchor="w")
        self.path_entry = ttk.Entry(data.body)
        self.path_entry.pack(fill="x", pady=(space("xs"), space("md")))
        actions = ttk.Frame(data.body, style="Card.TFrame")
        actions.pack(anchor="w")
        button(actions, "Open exports folder", self.app.open_exports_folder,
               tooltip="Where CSV, text and PNG exports are saved").pack(side="left")
        self.sample_button = button(actions, "Load sample data", self.app.load_sample_data,
                                    tooltip="Adds 8 weeks of example records; only works on an empty diary")
        self.sample_button.pack(side="left", padx=(space("sm"), 0))
        self.data_note = ttk.Label(data.body, text="", style="CardHint.TLabel", wraplength=px(320), justify="left")
        self.data_note.pack(anchor="w", fill="x", pady=(space("sm"), 0))
        auto_wrap(self.data_note)

    def refresh(self) -> None:
        self.fields.clear()
        self.weight_var.set(f"{self.service.default_weight():g}")
        latest = self.service.latest_weight()
        self.profile_label.configure(
            text="Once you log your weight on the Log Activity page, the latest logged weight is used instead. "
                 + (f"Your latest logged weight is {fmt_weight(latest)}." if latest is not None
                    else "You have not logged a weight yet."))
        self.theme_var.set(self.app.theme_mode)
        self.path_entry.configure(state="normal")
        self.path_entry.delete(0, "end")
        self.path_entry.insert(0, str(self.service.db_path))
        self.path_entry.configure(state="readonly")
        has_data = self.service.has_log_data()
        self.sample_button.configure(state="disabled" if has_data else "normal")
        self.data_note.configure(
            text="Sample data can only be added to an empty diary, so it never mixes with your own records."
            if has_data else "Your diary is empty: load the sample data to try every feature.")

    def _save_weight(self) -> None:
        with self.guarded(self.fields) as outcome:
            weight = parse_optional_float(self.weight_var.get(), "Default body weight (kg)")
            if weight is None:
                self.weight_field.set_error("Type your body weight in kg, for example 72.5.")
                return
            changed = self.service.set_default_weight(weight)
        if outcome:
            extra = f"; {changed} entr{'y' if changed == 1 else 'ies'} recalculated" if changed else ""
            self.notify(f"Default body weight set to {weight:g} kg{extra}")
            self.data_changed()
            self.refresh()
