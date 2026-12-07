"""First-run experience: the welcome screen and the guided tour.

The welcome screen appears once, on the first start of an empty diary
(``TrackerService.needs_onboarding``). It explains the three steps to a first
record, lets the user enter their body weight straight away and offers
*Skip* or *Show me around*. Finishing it in any way stores the completion flag
in the database, so it never appears again unless opened from the Help menu.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk
from typing import TYPE_CHECKING

from .. import APP_NAME
from ..services import TrackerService
from ..validation import parse_optional_float
from . import theme
from .components import Card, FieldGroup, FormField, auto_wrap, button
from .dialogs import Dialog
from .errors_ui import guarded
from .icons import IconTile
from .theme import C, SIZE, px, space

if TYPE_CHECKING:  # pragma: no cover
    from .app import App


def _step_number(parent: tk.Misc, number: int) -> tk.Canvas:
    size = px(28)
    canvas = tk.Canvas(parent, width=size, height=size, bg=C.surface, highlightthickness=0, bd=0)
    canvas.create_oval(1, 1, size - 1, size - 1, fill=C.accent_soft, outline="")
    canvas.create_text(size / 2, size / 2, text=str(number), fill=C.accent_soft_text, font=theme.FONT_BODY_BOLD)
    return canvas


class WelcomeDialog(Dialog):
    """Three steps to a first record, with Skip and Show me around.

    ``show()`` returns ``"tour"``, ``"sample"`` or ``"skip"``.
    """

    def __init__(self, parent: tk.Misc, service: TrackerService) -> None:
        super().__init__(parent, f"Welcome to {APP_NAME}")
        self.service = service
        self.result = "skip"
        self.weight_var = tk.StringVar()
        saved = service.default_weight()
        self.weight_var.set(f"{saved:g}")

        top = ttk.Frame(self.body)
        top.pack(fill="x", pady=(0, space("lg")))
        IconTile(top, "pulse", size=28, tile=52, background=C.app_bg).pack(side="left", padx=(0, space("md")))
        heading = ttk.Frame(top)
        heading.pack(side="left", fill="x", expand=True)
        ttk.Label(heading, text=f"Welcome to {APP_NAME}", style="Display.TLabel").pack(anchor="w")
        ttk.Label(heading, text="Your private diary for workouts, meals and body weight. "
                                "Three quick steps get you started.", style="Purpose.TLabel",
                  wraplength=px(440), justify="left").pack(anchor="w")

        card = Card(self.body, padding=space("lg"))
        card.pack(fill="x")
        exercises = service.list_exercises()
        examples = ", ".join(e.name for e in exercises[:2])
        library = (f"{len(exercises)} common exercises are ready to use, such as {examples}. "
                   "Add your own any time on the Exercises page." if exercises
                   else "Add the exercises you do on the Exercises page; each one gets its own calorie rule.")
        self.fields = FieldGroup()
        steps = (
            ("Set up your profile", "Your body weight is used to work out the calories you burn."),
            ("Pick your exercises", library),
            ("Log your first activity", "Choose an exercise, type how much you did and press Save. "
                                        "The calories are worked out for you."),
        )
        for index, (title, text) in enumerate(steps, start=1):
            row = ttk.Frame(card.body, style="Card.TFrame")
            row.pack(fill="x", pady=(0 if index == 1 else space("lg"), 0))
            row.columnconfigure(1, weight=1)
            _step_number(row, index).grid(row=0, column=0, rowspan=3, sticky="n", padx=(0, space("md")))
            ttk.Label(row, text=title, style="CardTitle.TLabel").grid(row=0, column=1, sticky="w")
            description = ttk.Label(row, text=text, style="CardMuted.TLabel", wraplength=px(420), justify="left")
            description.grid(row=1, column=1, sticky="ew")
            auto_wrap(description, minimum=300)
            if index == 1:
                self.weight_field = self.fields.add(FormField(
                    row, "Body weight (kg)", lambda p: ttk.Entry(p, textvariable=self.weight_var, width=10),
                    hint="Example: 72.5. You can change it later in Settings.",
                    keys=("Body weight (kg)", "Default body weight (kg)", "Body weight")))
                self.weight_field.grid(row=2, column=1, sticky="w", pady=(space("sm"), 0))
                self.weight_field.watch(self.weight_var)
                self.weight_entry: ttk.Entry = self.weight_field.input  # type: ignore[assignment]
                self.weight_entry.bind("<Return>", lambda _e: self.finish("tour"))

        left = ttk.Frame(self.button_bar)
        left.pack(side="left")
        button(left, "Skip", lambda: self.finish("skip"), tooltip="Close this screen and start with an empty diary"
               ).pack(side="left")
        button(left, "Explore with sample data", lambda: self.finish("sample"), kind="ghost-page",
               tooltip="Fill the diary with 8 weeks of example records to try every feature").pack(
            side="left", padx=(space("sm"), 0))
        self.tour_button = button(self.button_bar, "Show me around", lambda: self.finish("tour"), kind="primary",
                                  tooltip="A short tour of each section that ends on the Log Activity form")
        self.tour_button.pack(side="right")
        self.bind("<Escape>", lambda _e: self.finish("skip"))
        self.protocol("WM_DELETE_WINDOW", lambda: self.finish("skip"))
        self.after_idle(self.weight_entry.focus_set)

    def finish(self, choice: str) -> None:
        """Save the body weight (when changed and valid) and close with *choice*."""
        if choice != "sample":
            with guarded(self, self.fields) as outcome:
                weight = parse_optional_float(self.weight_var.get(), "Body weight (kg)")
                if weight is not None and abs(weight - self.service.default_weight()) > 1e-9:
                    self.service.set_default_weight(weight)
            if not outcome:
                return
        self.result = choice
        self.destroy()

    def cancel(self) -> None:
        self.finish("skip")


@dataclass(frozen=True)
class TourStep:
    view: str
    title: str
    text: str


TOUR_STEPS = (
    TourStep("dashboard", "Dashboard",
             "Your day at a glance: calories burned and eaten, net calories and exercise minutes, with the "
             "progress towards your goals. Quick Log takes you straight to the form."),
    TourStep("calendar", "Calendar",
             "Coloured markers show the days with records. Click a day to see everything logged on it and to "
             "edit or delete it."),
    TourStep("exercises", "Exercises",
             "Your exercise library. Each exercise knows how its calories are worked out; add your own here."),
    TourStep("goals", "Goals",
             "Set a daily or weekly target. Its progress bar appears here and on the Dashboard."),
    TourStep("charts", "Progress Charts",
             "See your trends over a week, a month or any dates you choose. Hover over a bar to read the value."),
    TourStep("reports", "Reports",
             "Weekly and monthly summaries you can save as a text or CSV file."),
    TourStep("log", "Log Activity",
             "Now try it: choose an exercise, type how much you did and press Save or Enter. "
             "The estimate shows the calories before you save."),
)


class GuidedTour:
    """A small step-by-step panel that opens each main section in turn.

    The panel sits in the bottom-right corner and never blocks the window, so
    the user can look around (or start typing) at any step.
    """

    def __init__(self, app: App, steps: tuple[TourStep, ...] = TOUR_STEPS) -> None:
        self.app = app
        self.steps = steps
        self.index = 0
        self.panel: tk.Frame | None = None

    @property
    def active(self) -> bool:
        return self.panel is not None

    def start(self) -> None:
        self.index = 0
        self._show()

    def next(self) -> None:
        if self.index >= len(self.steps) - 1:
            self.finish()
            return
        self.index += 1
        self._show()

    def back(self) -> None:
        if self.index > 0:
            self.index -= 1
            self._show()

    def finish(self) -> None:
        """Last step: close the panel and put the cursor in the exercise form."""
        self.close()
        self.app.show_view("log", focus="exercise")
        self.app.notify("Tour finished. Help (F1) explains every section.", "info")

    def close(self) -> None:
        if self.panel is not None:
            try:
                self.panel.destroy()
            except tk.TclError:
                pass
            self.panel = None
        if self.app.tour is self:
            self.app.tour = None

    def _show(self) -> None:
        step = self.steps[self.index]
        self.app.show_view(step.view)
        if self.panel is not None:
            self.panel.destroy()
        panel = tk.Frame(self.app, bg=C.surface, highlightthickness=1, highlightbackground=C.border_strong,
                         highlightcolor=C.border_strong, bd=0)
        inner = ttk.Frame(panel, style="Card.TFrame", padding=space("lg"))
        inner.pack(fill="both", expand=True)
        ttk.Label(inner, text=f"Tour · step {self.index + 1} of {len(self.steps)}", style="Section.TLabel").pack(
            anchor="w")
        ttk.Label(inner, text=step.title, style="CardTitle.TLabel").pack(anchor="w", pady=(space("xs"), 0))
        ttk.Label(inner, text=step.text, style="Card.TLabel", wraplength=px(SIZE["toast_width"] - 40),
                  justify="left").pack(anchor="w", pady=(space("xs"), space("md")))
        buttons = ttk.Frame(inner, style="Card.TFrame")
        buttons.pack(fill="x")
        last = self.index == len(self.steps) - 1
        button(buttons, "Start logging" if last else "Next", self.next, kind="primary", small=True).pack(side="right")
        if self.index > 0:
            button(buttons, "Back", self.back, small=True).pack(side="right", padx=(0, space("sm")))
        button(buttons, "End tour", self.close, kind="ghost", small=True).pack(side="left")
        panel.place(relx=1.0, rely=1.0, x=-space("xl"), y=-px(44), anchor="se")
        panel.lift()
        self.panel = panel
        self.title = step.title
