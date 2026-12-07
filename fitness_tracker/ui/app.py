"""Main window: icon sidebar, menu bar, keyboard shortcuts, sections, toasts and the status bar."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, ttk
from types import TracebackType

from .. import APP_NAME, __version__
from ..config import EXPORT_DIR
from ..seed import seed_demo_data
from ..services import LAST_VIEW_SETTING, TrackerService
from . import theme
from .base import BaseView
from .components import StatusBar, Toast, Tooltip
from .errors_ui import guarded, show_error
from .icons import Icon
from .theme import C, SIZE, px, space
from .views.calendar_view import CalendarView
from .views.charts_view import ChartsView
from .views.dashboard import DashboardView
from .views.exercises import ExercisesView
from .views.goals import GoalsView
from .views.log_entry import LogEntryView
from .views.meals import MealsView
from .views.reports_view import ReportsView
from .views.search import SearchView
from .views.settings_view import SettingsView

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Page:
    key: str
    label: str
    icon: str
    shortcut: str
    view: type[BaseView] | None


PAGES = (
    Page("dashboard", "Dashboard", "dashboard", "Ctrl+1", DashboardView),
    Page("calendar", "Calendar", "calendar", "Ctrl+2", CalendarView),
    Page("log", "Log Activity", "log", "Ctrl+3", LogEntryView),
    Page("exercises", "Exercises", "exercises", "Ctrl+4", ExercisesView),
    Page("meals", "Meals", "meals", "Ctrl+5", MealsView),
    Page("search", "Search", "search", "Ctrl+6", SearchView),
    Page("goals", "Goals", "goals", "Ctrl+7", GoalsView),
    Page("charts", "Progress Charts", "charts", "Ctrl+8", ChartsView),
    Page("reports", "Reports", "reports", "Ctrl+9", ReportsView),
    Page("settings", "Settings", "settings", "Ctrl+0", SettingsView),
)
PAGE_KEYS = tuple(page.key for page in PAGES)

#: (keys, what they do) - shown in Help > Keyboard shortcuts and in the README.
SHORTCUTS: tuple[tuple[str, str], ...] = (
    ("Ctrl+1 … Ctrl+9, Ctrl+0", "Open a section (in sidebar order; Ctrl+0 is Settings)"),
    ("Ctrl+N", "Start a new entry in the current section"),
    ("Enter", "Save the form you are typing in"),
    ("Esc", "Cancel: clear the form or close the dialog"),
    ("Ctrl+L", "Log Activity for today"),
    ("Ctrl+F", "Search"),
    ("Ctrl+B", "Back up the database"),
    ("F1", "Open this help"),
    ("F5", "Refresh the current section"),
    ("Ctrl+Q", "Quit"),
    ("Tables", "Click a heading to sort; double-click a row (or Enter) to edit"),
    ("Date fields", "Up/Down arrows change the day; ▾ opens a calendar"),
    ("Calendar", "Arrow keys move the selection; Page Up/Down change the month"),
)

#: Below this window width the sidebar shows icons only (with tooltips), leaving room for the content.
COMPACT_SIDEBAR_BELOW = 1180


class NavItem(tk.Frame):
    """One sidebar entry: an accent strip for the active section, a line icon, the label and its shortcut."""

    def __init__(self, parent: tk.Misc, page: Page, purpose: str, command: Callable[[], None]) -> None:
        super().__init__(parent, bg=C.sidebar_bg, cursor="hand2", takefocus=1, highlightthickness=0)
        self.page = page
        self._command = command
        self._active = False
        self._hover = False
        self.strip = tk.Frame(self, width=px(4), bg=C.sidebar_bg)
        self.strip.pack(side="left", fill="y")
        self.icon = Icon(self, page.icon, size=SIZE["nav_icon"], colour=C.sidebar_text, background=C.sidebar_bg)
        self.icon.pack(side="left", padx=(space("lg") - px(4), space("md")), pady=space("sm") + 2)
        self.label = tk.Label(self, text=page.label, bg=C.sidebar_bg, fg=C.sidebar_text, font=theme.FONT_BODY,
                              anchor="w")
        self.label.pack(side="left", fill="x", expand=True)
        self.key = tk.Label(self, text=page.shortcut, bg=C.sidebar_bg, fg=C.sidebar_muted, font=theme.FONT_SMALL,
                            padx=space("md"))
        self.key.pack(side="right")
        self.tooltip = Tooltip(self, f"{page.label} ({page.shortcut})\n{purpose}")
        for widget in (self, self.strip, self.icon, self.label, self.key):
            widget.bind("<Button-1>", lambda _e: self._command(), add="+")
            widget.bind("<Enter>", lambda _e: self._set_hover(True), add="+")
            widget.bind("<Leave>", lambda _e: self._set_hover(False), add="+")
            if widget is not self:
                # The whole row shows the tooltip, not just its frame.
                widget.bind("<Enter>", self.tooltip._schedule, add="+")
                widget.bind("<Leave>", self.tooltip.hide, add="+")
        self.bind("<Return>", lambda _e: self._command())
        self.bind("<space>", lambda _e: self._command())
        self.bind("<FocusIn>", lambda _e: self._set_hover(True))
        self.bind("<FocusOut>", lambda _e: self._set_hover(False))

    def set_compact(self, compact: bool) -> None:
        if compact:
            self.label.pack_forget()
            self.key.pack_forget()
            self.icon.pack_configure(padx=(space("lg") - px(4), space("lg")))
        else:
            self.icon.pack_configure(padx=(space("lg") - px(4), space("md")))
            self.label.pack(side="left", fill="x", expand=True)
            self.key.pack(side="right")

    @property
    def active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        self._active = active
        self._paint()

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        self._paint()

    def _paint(self) -> None:
        if self._active:
            background, foreground, strip = C.sidebar_active, C.sidebar_text_active, C.sidebar_accent
        elif self._hover:
            background, foreground, strip = C.sidebar_hover, C.sidebar_text_active, C.sidebar_hover
        else:
            background, foreground, strip = C.sidebar_bg, C.sidebar_text, C.sidebar_bg
        for widget in (self, self.label, self.key):
            widget.configure(bg=background)
        self.icon.set_colours(foreground, background)
        self.label.configure(fg=foreground, font=theme.FONT_BODY_BOLD if self._active else theme.FONT_BODY)
        self.strip.configure(bg=strip)


class App(tk.Tk):
    """The application window. Sections are created on first use and refreshed every time they are shown."""

    def __init__(self, service: TrackerService) -> None:
        super().__init__(className="FitnessTracker")
        self.service = service
        self.title(APP_NAME)
        self.theme_mode = service.theme_mode()
        theme.apply_theme(self, self.theme_mode)
        self._fit_to_screen()
        self.minsize(min(px(SIZE["min_width"]), self.winfo_screenwidth() - 40),
                     min(px(SIZE["min_height"]), self.winfo_screenheight() - 80))
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.compact_sidebar = False
        self.views: dict[str, BaseView] = {}
        self.current: str | None = None
        self.tour = None
        self._help_window: tk.Toplevel | None = None
        self.theme_var = tk.StringVar(value=self.theme_mode)
        self._build_ui()
        self._bind_shortcuts()
        self.bind("<Configure>", self._on_resize, add="+")

        start = service.get_preference(LAST_VIEW_SETTING, "dashboard")
        self.show_view(start if start in PAGE_KEYS else "dashboard")
        self.on_data_changed()
        self.after(300, self._first_run)

    # -- window setup
    def _fit_to_screen(self) -> None:
        width = min(px(SIZE["start_width"]), self.winfo_screenwidth() - 60)
        height = min(px(SIZE["start_height"]), self.winfo_screenheight() - 100)
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _build_ui(self) -> None:
        """Create the sidebar, the section container, the status bar and the menu (again after a theme change)."""
        for child in list(self.winfo_children()):
            child.destroy()
        self.views = {}
        self.columnconfigure(0, weight=0)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._build_sidebar()
        self.container = ttk.Frame(self)
        self.container.grid(row=0, column=1, sticky="nsew")
        self.container.rowconfigure(0, weight=1)
        self.container.columnconfigure(0, weight=1)
        self.status_bar = StatusBar(self)
        self.status_bar.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.status_bar.set_right(f"Database: {Path(self.service.db_path).name}")
        self.toast = Toast(self)
        self._build_menu()
        self._apply_compact(self.compact_sidebar)

    def _build_sidebar(self) -> None:
        sidebar = tk.Frame(self, bg=C.sidebar_bg, width=px(SIZE["sidebar_width"]))
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.pack_propagate(False)
        self.sidebar = sidebar
        brand = tk.Frame(sidebar, bg=C.sidebar_bg)
        brand.pack(fill="x", padx=(space("lg"), space("lg")), pady=(space("xl"), space("lg")))
        self.brand_icon = Icon(brand, "pulse", size=26, colour=C.sidebar_accent, background=C.sidebar_bg)
        self.brand_icon.pack(side="left", padx=(0, space("sm")))
        Tooltip(self.brand_icon, f"{APP_NAME} {__version__}")
        self.brand_text = tk.Frame(brand, bg=C.sidebar_bg)
        self.brand_text.pack(side="left", fill="x")
        tk.Label(self.brand_text, text="Health & Fitness", bg=C.sidebar_bg, fg=C.sidebar_text_active,
                 font=theme.FONT_BRAND, anchor="w").pack(fill="x")
        tk.Label(self.brand_text, text="Tracker", bg=C.sidebar_bg, fg=C.sidebar_muted, font=theme.FONT_SMALL,
                 anchor="w").pack(fill="x")
        self.nav_items: dict[str, NavItem] = {}
        for page in PAGES:
            purpose = page.view.purpose if page.view is not None else ""
            item = NavItem(sidebar, page, purpose, lambda key=page.key: self.show_view(key))
            item.pack(fill="x")
            self.nav_items[page.key] = item
        footer = tk.Frame(sidebar, bg=C.sidebar_bg)
        footer.pack(side="bottom", fill="x", pady=(0, space("md")))
        self.help_item = NavItem(footer, Page("help", "Help", "help", "F1", None),
                                 "How each section works, keyboard shortcuts and the calorie formulas.",
                                 self.show_help)
        self.help_item.pack(fill="x")
        self.sidebar_summary = tk.Label(footer, text="", bg=C.sidebar_bg, fg=C.sidebar_text, font=theme.FONT_SMALL,
                                        justify="left", anchor="w")
        self.sidebar_summary.pack(fill="x", padx=space("lg"), pady=(space("md"), 0))

    def _apply_compact(self, compact: bool) -> None:
        self.compact_sidebar = compact
        self.sidebar.configure(width=px(64) if compact else px(SIZE["sidebar_width"]))
        for item in (*self.nav_items.values(), self.help_item):
            item.set_compact(compact)
        if compact:
            self.brand_text.pack_forget()
            self.sidebar_summary.pack_forget()
        else:
            self.brand_text.pack(side="left", fill="x")
            self.sidebar_summary.pack(fill="x", padx=space("lg"), pady=(space("md"), 0))

    def _on_resize(self, event: tk.Event) -> None:
        if event.widget is not self:
            return
        compact = event.width < px(COMPACT_SIDEBAR_BELOW)
        if compact != self.compact_sidebar:
            self._apply_compact(compact)

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar)
        file_menu.add_command(label="Load sample data", command=self.load_sample_data)
        file_menu.add_command(label="Back up database…", accelerator="Ctrl+B", command=self.backup_database)
        file_menu.add_command(label="Open exports folder", command=self.open_exports_folder)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", accelerator="Ctrl+Q", command=self.quit_app)
        menubar.add_cascade(label="File", menu=file_menu)
        view_menu = tk.Menu(menubar)
        for page in PAGES:
            view_menu.add_command(label=page.label, accelerator=page.shortcut,
                                  command=lambda key=page.key: self.show_view(key))
        view_menu.add_separator()
        view_menu.add_radiobutton(label="Light theme", variable=self.theme_var, value="light",
                                  command=lambda: self.set_theme("light"))
        view_menu.add_radiobutton(label="Dark theme", variable=self.theme_var, value="dark",
                                  command=lambda: self.set_theme("dark"))
        view_menu.add_separator()
        view_menu.add_command(label="Refresh", accelerator="F5", command=self.refresh_current)
        menubar.add_cascade(label="View", menu=view_menu)
        help_menu = tk.Menu(menubar)
        help_menu.add_command(label="Help guide", accelerator="F1", command=self.show_help)
        help_menu.add_command(label="Keyboard shortcuts", command=lambda: self.show_help("shortcuts"))
        help_menu.add_command(label="How calories are worked out", command=lambda: self.show_help("calories"))
        help_menu.add_separator()
        help_menu.add_command(label="Show the welcome screen", command=self.show_welcome)
        help_menu.add_command(label="Take the tour", command=self.start_tour)
        help_menu.add_separator()
        help_menu.add_command(label=f"About {APP_NAME}", command=lambda: self.show_help("about"))
        menubar.add_cascade(label="Help", menu=help_menu)
        self.configure(menu=menubar)

    def _bind_shortcuts(self) -> None:
        for index, page in enumerate(PAGES, start=1):
            digit = index % 10   # the tenth section (Settings) is Ctrl+0
            self.bind_all(f"<Control-Key-{digit}>", lambda _e, key=page.key: self.show_view(key))
        self.bind_all("<Control-n>", lambda _e: self.new_entry())
        self.bind_all("<Control-l>", lambda _e: self.show_view("log", date=self.service.today()))
        self.bind_all("<Control-f>", lambda _e: self.show_view("search"))
        self.bind_all("<Control-b>", lambda _e: self.backup_database())
        self.bind_all("<Control-q>", lambda _e: self.quit_app())
        self.bind_all("<F1>", lambda _e: self.show_help())
        self.bind_all("<F5>", lambda _e: self.refresh_current())

    # -- navigation
    def show_view(self, key: str, **kwargs: object) -> None:
        """Show a section (creating it the first time) and refresh it."""
        page = next(p for p in PAGES if p.key == key)
        try:
            view = self.views.get(key)
            if view is None:
                assert page.view is not None
                view = page.view(self.container, self)
                view.grid(row=0, column=0, sticky="nsew")
                self.views[key] = view
            view.tkraise()
            for nav_key, item in self.nav_items.items():
                item.set_active(nav_key == key)
            self.current = key
            self.title(f"{page.label} - {APP_NAME}")
            view.on_show(**kwargs)
            self.service.set_preference(LAST_VIEW_SETTING, key)
        except Exception as exc:  # noqa: BLE001 - a section must never take the app down
            show_error(self, exc)

    def new_entry(self) -> None:
        """Ctrl+N: start a new record in the current section."""
        if self.current is not None:
            with guarded(self):
                self.views[self.current].new_entry()

    def refresh_current(self) -> None:
        if self.current is not None:
            with guarded(self):
                self.views[self.current].refresh()
                self.status_bar.show("Refreshed", "info", 2500)

    def notify(self, text: str, kind: str = "success") -> None:
        """Non-blocking feedback: a toast that fades by itself, repeated in the status bar."""
        self.toast.show(text, kind)
        self.status_bar.show(text, kind)

    def on_data_changed(self) -> None:
        """Update the small summary in the sidebar after records change."""
        try:
            today = self.service.get_day(self.service.today())
            streak = self.service.current_streak()
        except Exception:  # noqa: BLE001 - the summary is informational only
            log.exception("Could not update the sidebar summary")
            return
        days = "day" if streak == 1 else "days"
        self.sidebar_summary.configure(
            text=f"Today\n{today.total_consumed:,.0f} kcal eaten  ·  {today.total_burned:,.0f} burned\n"
                 f"{today.total_minutes:,.0f} min exercise  ·  {streak} {days} in a row")

    # -- appearance
    def set_theme(self, mode: str) -> None:
        """Switch between the light and dark theme and rebuild the window in the new colours."""
        if mode == self.theme_mode:
            return
        current = self.current or "dashboard"
        with guarded(self) as outcome:
            self.service.set_theme_mode(mode)
        if not outcome:
            return
        if self.tour is not None:
            self.tour.close()
        if self._help_window is not None:
            self._help_window.destroy()
            self._help_window = None
        self.theme_mode = mode
        self.theme_var.set(mode)
        theme.apply_theme(self, mode)
        self._build_ui()
        self.show_view(current)
        self.on_data_changed()
        self.notify(f"{mode.title()} theme on", "info")

    # -- onboarding and help
    def _first_run(self) -> None:
        if self.service.needs_onboarding():
            self.show_welcome()

    def show_welcome(self) -> None:
        from .onboarding import WelcomeDialog

        choice = WelcomeDialog(self, self.service).show()
        self.service.complete_onboarding()
        self.on_data_changed()
        if choice == "tour":
            self.start_tour()
        elif choice == "sample":
            self.load_sample_data()
        elif choice == "log":
            self.show_view("log", focus="exercise")
        else:
            self.show_view(self.current or "dashboard")

    def start_tour(self) -> None:
        from .onboarding import GuidedTour

        if self.tour is not None:
            self.tour.close()
        self.tour = GuidedTour(self)
        self.tour.start()

    def show_help(self, tab: str = "guide") -> None:
        from .help import HelpWindow

        if self._help_window is not None and self._help_window.winfo_exists():
            self._help_window.select(tab)  # type: ignore[attr-defined]
            self._help_window.deiconify()
            self._help_window.lift()
            return
        self._help_window = HelpWindow(self, tab=tab)

    # -- data actions
    def load_sample_data(self) -> None:
        if self.service.has_log_data():
            self.notify("Sample data can only be added to an empty diary, so it never mixes with your own "
                        "records. Try it with a separate file: python main.py --db data/demo.db --seed", "info")
            return
        with guarded(self) as outcome:
            summary = seed_demo_data(self.service)
        if outcome:
            self.notify(f"Sample data loaded: {summary}")
            self.on_data_changed()
            self.show_view(self.current or "dashboard")

    def backup_database(self) -> None:
        stamp = self.service.now().strftime("%Y%m%d_%H%M")
        filename = filedialog.asksaveasfilename(
            parent=self, title="Back up database", initialfile=f"fitness_tracker_backup_{stamp}.db",
            defaultextension=".db", filetypes=[("SQLite database", "*.db"), ("All files", "*.*")],
        )
        if not filename:
            return
        with guarded(self) as outcome:
            target = self.service.backup_database(filename)
        if outcome:
            self.notify(f"Backup saved to {target}")

    def open_exports_folder(self) -> None:
        with guarded(self):
            EXPORT_DIR.mkdir(parents=True, exist_ok=True)
            if sys.platform.startswith("win"):
                os.startfile(EXPORT_DIR)  # type: ignore[attr-defined]  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.run(["open", str(EXPORT_DIR)], check=False)  # noqa: S603, S607
            else:
                subprocess.run(["xdg-open", str(EXPORT_DIR)], check=False)  # noqa: S603, S607

    def quit_app(self) -> None:
        try:
            self.service.close()
        finally:
            self.destroy()

    def destroy(self) -> None:
        """Cancel pending timers (debounced filters, previews, toasts) before the window goes away."""
        try:
            # Cancel at Tcl level only: each widget still deletes its own callback command when destroyed.
            for after_id in self.tk.splitlist(self.tk.call("after", "info")):
                self.tk.call("after", "cancel", after_id)
        except tk.TclError:
            pass
        super().destroy()

    # -- error safety net
    def report_callback_exception(  # type: ignore[override]
        self, exc: type[BaseException], val: BaseException, tb: TracebackType | None
    ) -> None:
        """Any exception that escapes an event handler is logged and shown, never fatal."""
        log.error("Unhandled exception in a Tk callback", exc_info=(exc, val, tb))
        show_error(self, val)
