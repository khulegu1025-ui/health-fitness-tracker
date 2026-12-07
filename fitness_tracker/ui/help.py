"""The in-app Help window (F1): a short guide to every section, the keyboard shortcuts,
the calorie formulas and an About tab."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from .. import APP_NAME, __version__
from .components import ScrollableFrame, auto_wrap, button
from .icons import IconTile
from .theme import C, px, space
from .widgets import Column, DataTable

if TYPE_CHECKING:  # pragma: no cover
    from .app import App

#: Two or three plain sentences per section, in sidebar order (also used by the tests and the README).
GUIDE: tuple[tuple[str, str, str, str], ...] = (
    ("dashboard", "dashboard", "Dashboard",
     "The Dashboard shows today at a glance: calories burned, calories eaten, net calories and exercise "
     "minutes, each with the progress towards your goal. Quick Log opens the form to record an activity, "
     "and your last three activities are listed underneath."),
    ("calendar", "calendar", "Calendar",
     "The Calendar marks every day that has records: a blue dot for exercise, an orange square for meals and a "
     "grey diamond for weight or notes. Click a day to see its exercises and meals on the right, then edit or "
     "delete them there. Previous, Next and Today move between months."),
    ("log", "log", "Log Activity",
     "Log Activity is where you record what you did and what you ate. Pick the date, choose an exercise and "
     "type the amount; the estimate shows the calories before you save. Enter saves and Esc clears the form."),
    ("exercises", "exercises", "Exercises",
     "Exercises is your library. Each exercise is measured in reps, distance or time and has a calorie rule: a "
     "MET value, which uses your body weight, or a fixed number of calories per rep, km or minute. Exercises "
     "already used in your diary cannot be deleted."),
    ("meals", "meals", "Meals",
     "Meals lists everything you have eaten, with filters for dates and meal type. Double-click a meal to edit "
     "it, or export the list as a CSV file."),
    ("search", "search", "Search",
     "Search looks through exercises, meals and notes while you type. Narrow it down by dates and type; the "
     "number of results is shown above the list. Double-click a result to open that day in the Calendar."),
    ("goals", "goals", "Goals",
     "Goals sets targets such as calories burned per day or exercise minutes per week. Each goal shows a "
     "progress bar and a status: achieved, on track, behind or no data yet."),
    ("charts", "charts", "Progress Charts",
     "Progress Charts draws your calories, exercise minutes and body weight over time. Hover over a bar or "
     "point to read the exact value, or switch to the table view. Charts can be saved as PNG images."),
    ("reports", "reports", "Reports",
     "Reports summarises a week or a month: totals, daily averages, your most frequent exercises and goal "
     "results. Save a report as a text or CSV file to share or print it."),
    ("settings", "settings", "Settings",
     "Settings holds your default body weight, the light or dark theme, the welcome screen and tour, and data "
     "tools such as backup and sample data."),
)

CALORIE_RULES = (
    ("MET-based exercises", "calories = MET × body weight (kg) × duration (hours)",
     "MET (metabolic equivalent) says how hard an activity is: about 1 at rest, 8 to 10 for running."),
    ("Per-unit exercises", "calories = calories per unit × reps, km or minutes",
     "Used for exercises where a fixed amount per repetition, kilometre or minute is more accurate."),
    ("Estimated duration", "reps: sets × reps × seconds per rep ÷ 60     distance: km × minutes per km",
     "If you leave the duration blank, it is estimated from the exercise's usual pace."),
    ("Body weight", "the latest weight logged on or before the day",
     "If you have not logged a weight, the default weight from Settings is used."),
)


class HelpWindow(tk.Toplevel):
    """A non-modal window with four tabs; it can stay open while you use the app."""

    TABS = ("guide", "shortcuts", "calories", "about")

    def __init__(self, app: App, *, tab: str = "guide") -> None:
        super().__init__(app)
        self.app = app
        self.title(f"Help - {APP_NAME}")
        self.configure(bg=C.app_bg)
        self.geometry(f"{px(680)}x{px(600)}")
        self.minsize(px(520), px(420))
        self.transient(app)
        self.bind("<Escape>", lambda _e: self.destroy())
        header = ttk.Frame(self, padding=(space("xl"), space("lg"), space("xl"), space("md")))
        header.pack(fill="x")
        IconTile(header, "help", size=22, tile=40, background=C.app_bg).pack(side="left", padx=(0, space("md")))
        titles = ttk.Frame(header)
        titles.pack(side="left", fill="x", expand=True)
        ttk.Label(titles, text="Help", style="Display.TLabel").pack(anchor="w")
        ttk.Label(titles, text="How each section works, keyboard shortcuts and how calories are worked out.",
                  style="Purpose.TLabel").pack(anchor="w")
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=space("xl"), pady=(0, space("lg")))
        self.pages: dict[str, ttk.Frame] = {}
        self._build_guide()
        self._build_shortcuts()
        self._build_calories()
        self._build_about()
        self.select(tab)
        self.focus_set()

    def select(self, tab: str) -> None:
        if tab in self.pages:
            self.notebook.select(self.pages[tab])

    def _add(self, key: str, title: str) -> ttk.Frame:
        frame = ttk.Frame(self.notebook, style="Card.TFrame")
        self.notebook.add(frame, text=title)
        self.pages[key] = frame
        return frame

    def _build_guide(self) -> None:
        frame = self._add("guide", "Guide")
        scroller = ScrollableFrame(frame, background=C.surface, inner_style="Card.TFrame")
        scroller.pack(fill="both", expand=True)
        body = scroller.inner
        body.columnconfigure(1, weight=1)
        intro = ttk.Label(body, text="New here? Log Activity is the place to start: pick an exercise, type how much "
                                     "you did and press Save. Everything else builds on those records.",
                          style="Card.TLabel", wraplength=px(560), justify="left")
        intro.grid(row=0, column=0, columnspan=2, sticky="ew", padx=space("lg"), pady=(space("lg"), space("sm")))
        auto_wrap(intro, minimum=300, margin=space("lg") * 2)
        for row, (_key, icon, title, text) in enumerate(GUIDE, start=1):
            IconTile(body, icon, size=18, tile=32, background=C.surface).grid(
                row=row, column=0, sticky="nw", padx=(space("lg"), space("md")), pady=(space("md"), 0))
            block = ttk.Frame(body, style="Card.TFrame")
            block.grid(row=row, column=1, sticky="ew", padx=(0, space("lg")), pady=(space("md"), 0))
            ttk.Label(block, text=title, style="CardBold.TLabel").pack(anchor="w")
            label = ttk.Label(block, text=text, style="CardMuted.TLabel", wraplength=px(500), justify="left")
            label.pack(anchor="w", fill="x")
            auto_wrap(label, minimum=280)
        ttk.Frame(body, style="Card.TFrame", height=space("lg")).grid(row=len(GUIDE) + 1, column=0)

    def _build_shortcuts(self) -> None:
        from .app import SHORTCUTS

        frame = self._add("shortcuts", "Keyboard shortcuts")
        table = DataTable(frame, [Column("keys", "Keys", width=190), Column("action", "What it does", width=380,
                                                                            stretch=True)],
                          height=len(SHORTCUTS))
        table.pack(fill="both", expand=True, padx=space("lg"), pady=space("lg"))
        table.set_rows((str(i), row) for i, row in enumerate(SHORTCUTS))
        self.shortcut_table = table

    def _build_calories(self) -> None:
        frame = self._add("calories", "How calories are worked out")
        frame.columnconfigure(0, weight=1)
        for row, (title, formula, note) in enumerate(CALORIE_RULES):
            block = ttk.Frame(frame, style="Card.TFrame")
            block.grid(row=row, column=0, sticky="ew", padx=space("lg"), pady=(space("lg") if row == 0 else
                                                                                 space("md"), 0))
            ttk.Label(block, text=title, style="CardBold.TLabel").pack(anchor="w")
            tk.Label(block, text=formula, bg=C.surface_sunken, fg=C.text, font="AppMono", anchor="w",
                     padx=space("sm"), pady=space("xs")).pack(anchor="w", fill="x", pady=(space("xs"), 2))
            label = ttk.Label(block, text=note, style="CardMuted.TLabel", wraplength=px(560), justify="left")
            label.pack(anchor="w", fill="x")
            auto_wrap(label, minimum=280)

    def _build_about(self) -> None:
        frame = self._add("about", "About")
        body = ttk.Frame(frame, style="Card.TFrame", padding=space("lg"))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"{APP_NAME} {__version__}", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(body, text="A desktop diary for workouts, meals, body weight and goals, built with Python, "
                             "Tkinter, SQLite and matplotlib for the Windows Programming course.",
                  style="Card.TLabel", wraplength=px(560), justify="left").pack(anchor="w", pady=(space("xs"), 0))
        ttk.Label(body, text="Database file", style="Section.TLabel").pack(anchor="w", pady=(space("lg"), 0))
        path = ttk.Entry(body)
        path.insert(0, str(self.app.service.db_path))
        path.configure(state="readonly")
        path.pack(fill="x", pady=(space("xs"), 0))
        actions = ttk.Frame(body, style="Card.TFrame")
        actions.pack(anchor="w", pady=(space("lg"), 0))
        button(actions, "Show the welcome screen", self._welcome).pack(side="left")
        button(actions, "Take the tour", self._tour).pack(side="left", padx=(space("sm"), 0))

    def _welcome(self) -> None:
        self.destroy()
        self.app.show_welcome()

    def _tour(self) -> None:
        self.destroy()
        self.app.start_tour()
