"""Tests for the Tkinter screens.

They open the real main window (hidden) on an in-memory database and drive
the screens through their Python API. They are skipped automatically where no
display is available (for example a Linux server without X); the GitHub
workflow runs them under a virtual display.

``UsabilityWalkthroughTests`` scripts the five tasks of the usability
evaluation in the report, so the steps a participant takes are checked on
every run.
"""
import tempfile
import tkinter as tk
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from fitness_tracker.formatting import fmt_date
from fitness_tracker.models import GoalType
from fitness_tracker.seed import seed_demo_data
from fitness_tracker.services import LAST_VIEW_SETTING, WELCOME_SHOWN_SETTING

from .helpers import TODAY, make_service


def _display_available() -> bool:
    try:
        root = tk.Tk()
    except tk.TclError:
        return False
    root.destroy()
    return True


HAS_DISPLAY = _display_available()


class _AppTestCase(unittest.TestCase):
    """Opens the main window on a seeded in-memory diary; message boxes are recorded, never shown."""

    seed_days = 21

    def setUp(self):
        self.service = make_service(starter=True)
        if self.seed_days:
            seed_demo_data(self.service, days=self.seed_days)
        self.service.set_flag(WELCOME_SHOWN_SETTING, True)
        self.messages: list[str] = []
        self.answers: list[bool] = []
        patches = [
            mock.patch("tkinter.messagebox.showerror", side_effect=self._record("error")),
            mock.patch("tkinter.messagebox.showinfo", side_effect=self._record("info")),
            mock.patch("tkinter.messagebox.showwarning", side_effect=self._record("warning")),
            mock.patch("tkinter.messagebox.askyesno", side_effect=self._answer),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.app = self._open_app()

    def _open_app(self):
        from fitness_tracker.ui.app import App

        app = App(self.service)
        app.withdraw()
        app.report_callback_exception = self._callback_error
        return app

    def tearDown(self):
        from fitness_tracker.ui import theme

        if self.app is not None:
            self.app.destroy()
        theme.C.palette = theme.LIGHT
        self.service.close()

    def _record(self, kind):
        def record(title, message="", **_kwargs):
            self.messages.append(f"{kind}: {title}: {message}")
        return record

    def _answer(self, title, message="", **_kwargs):
        self.messages.append(f"ask: {title}: {message}")
        return self.answers.pop(0) if self.answers else False

    def _callback_error(self, exc, value, tb):
        raise AssertionError(f"Unhandled exception in a Tk callback: {value!r}")

    def errors_shown(self) -> list[str]:
        return [m for m in self.messages if m.startswith("error")]


@unittest.skipUnless(HAS_DISPLAY, "Tk needs a display")
class UiSmokeTests(_AppTestCase):
    def test_every_screen_opens_without_errors(self):
        from fitness_tracker.ui.app import PAGES

        self.assertEqual([p.key for p in PAGES], ["dashboard", "calendar", "log", "exercises", "meals", "search",
                                                  "goals", "charts", "reports", "settings"])
        for page in PAGES:
            with self.subTest(screen=page.key):
                self.app.show_view(page.key)
                self.app.update_idletasks()
                self.assertEqual(self.app.current, page.key)
                self.assertTrue(self.app.nav_items[page.key].active)
        self.assertFalse(self.errors_shown(), self.messages)

    def test_every_section_has_a_heading_a_purpose_and_one_primary_action(self):
        from fitness_tracker.ui.app import PAGES

        for page in PAGES:
            with self.subTest(screen=page.key):
                self.app.show_view(page.key)
                view = self.app.views[page.key]
                self.assertEqual(view.header.title_label.cget("text"), page.label)
                self.assertTrue(str(view.header.purpose_label.cget("text")).strip())
                self.assertIsNotNone(view.primary_button)
                self.assertIn("Primary", str(view.primary_button.cget("style")))

    def test_sidebar_items_have_tooltips_and_shortcuts(self):
        from fitness_tracker.ui.app import PAGES
        from fitness_tracker.ui.components import tooltip_text

        for page in PAGES:
            with self.subTest(screen=page.key):
                text = tooltip_text(self.app.nav_items[page.key])
                self.assertTrue(text and page.label in text and page.shortcut in text)

    def test_log_exercise_and_meal_through_the_forms(self):
        self.app.show_view("log", date=TODAY)
        view = self.app.views["log"]
        form = view.exercise_form
        form.exercise_var.set("Running")
        form.distance_var.set("5")
        self.app.update()
        self.assertIn("kcal", form.preview_value.cget("text"))
        before = view.exercise_table.row_count()
        view._add_exercise()
        self.assertEqual(view.exercise_table.row_count(), before + 1)

        meals_before = len(self.service.get_day(TODAY).meals)
        view.meal_form.name_var.set("Banana")
        view.meal_form.calories_var.set("105")
        view._add_meal()
        self.assertEqual(len(self.service.get_day(TODAY).meals), meals_before + 1)

    def test_invalid_input_is_shown_next_to_the_field_and_kept(self):
        self.app.show_view("log", date=TODAY)
        view = self.app.views["log"]
        form = view.exercise_form
        form.exercise_var.set("Push-ups")
        form.reps_var.set("ten")
        before = len(self.service.get_day(TODAY).exercises)
        view._add_exercise()
        self.assertEqual(len(self.service.get_day(TODAY).exercises), before)
        self.assertIn("Reps must be a", form.reps_field.error)
        self.assertEqual(form.reps_var.get(), "ten", "the user's input must not be cleared")
        self.assertIn("Invalid", str(form.reps_entry.cget("style")))
        self.assertFalse(self.messages, "no pop-up for a validation error")
        form.reps_var.set("10")
        self.assertFalse(form.reps_field.error)

    def test_saving_shows_a_toast_instead_of_a_dialog(self):
        self.app.show_view("log", date=TODAY)
        view = self.app.views["log"]
        view.exercise_form.exercise_var.set("Plank")
        view.exercise_form.duration_var.set("2")
        view._add_exercise()
        self.assertTrue(self.app.toast.visible)
        self.assertTrue(self.app.toast.last_text.startswith("Saved Plank"))
        self.assertEqual(self.app.toast.last_kind, "success")
        self.assertFalse(self.messages)

    def test_the_form_remembers_the_last_exercise(self):
        running = next(e for e in self.service.list_exercises() if e.name == "Running")
        self.service.log_exercise(TODAY, running.id, distance_km=3)
        self.app.destroy()
        self.app = self._open_app()
        self.app.show_view("log", date=TODAY)
        self.assertEqual(self.app.views["log"].exercise_form.exercise_var.get(), "Running")

    def test_delete_day_needs_confirmation_naming_what_goes(self):
        self.app.show_view("calendar")
        view = self.app.views["calendar"]
        day = TODAY - timedelta(days=1)
        view.grid_view.select(day)
        self.answers.append(False)
        view._delete_day()
        self.assertTrue(self.service.get_day(day).has_records)
        self.assertIn(fmt_date(day), self.messages[-1])
        self.assertRegex(self.messages[-1], r"removes \d+ exercise entr(y|ies), \d+ meals?")
        self.assertIn("cannot be undone", self.messages[-1])
        self.answers.append(True)
        view._delete_day()
        self.assertFalse(self.service.get_day(day).has_records)

    def test_chart_table_view_matches_the_data(self):
        self.app.show_view("charts")
        view = self.app.views["charts"]
        view.period_var.set("Last 7 days")
        view.canvas.set_table_mode(True)
        self.assertEqual(view.canvas._table.row_count(), 7)

    def test_goal_history_can_be_filtered_by_state(self):
        goals = self.service.list_goals()
        self.assertGreaterEqual(len(goals), 2)
        self.service.set_goal_active(goals[0].id, False)
        self.app.show_view("goals")
        view = self.app.views["goals"]
        view.refresh()
        self.assertEqual(view.history_table.row_count(), len(goals))
        view.show_var.set("Paused")
        self.assertEqual(view.history_table.row_count(), 1)
        view.show_var.set("Active")
        self.assertEqual(view.history_table.row_count(), len(goals) - 1)
        view.show_var.set("All")
        self.assertEqual(view.history_table.row_count(), len(goals))

    def test_delete_buttons_are_not_red(self):
        for page in ("log", "meals", "exercises", "goals", "calendar", "search"):
            self.app.show_view(page)
        self.app.update_idletasks()
        styles = []
        stack = [self.app]
        while stack:
            widget = stack.pop()
            stack.extend(widget.winfo_children())
            if widget.winfo_class() == "TButton":
                styles.append(str(widget.cget("style")))
        self.assertTrue(styles)
        self.assertFalse([s for s in styles if "Danger" in s])

    def test_ctrl_n_starts_a_new_entry_from_any_section(self):
        self.assertTrue(self.app.bind_all("<Control-n>"))
        self.app.show_view("dashboard")
        self.app.new_entry()
        self.assertEqual(self.app.current, "log")
        self.app.show_view("meals")
        self.app.new_entry()
        self.assertEqual(self.app.current, "log")
        self.app.show_view("goals")
        self.app.new_entry()
        self.assertEqual(self.app.current, "goals", "on Goals, Ctrl+N starts a new goal in place")

    def test_last_section_is_reopened(self):
        self.app.show_view("reports")
        self.assertEqual(self.service.get_preference(LAST_VIEW_SETTING), "reports")
        self.app.destroy()
        self.app = self._open_app()
        self.assertEqual(self.app.current, "reports")

    def test_theme_switch_rebuilds_the_window_and_is_remembered(self):
        from fitness_tracker import charts
        from fitness_tracker.ui import theme

        self.app.show_view("goals")
        self.app.set_theme("dark")
        self.assertEqual(self.service.theme_mode(), "dark")
        self.assertEqual(theme.C.app_bg, theme.DARK.app_bg)
        self.assertEqual(charts.palette().surface, theme.DARK.chart_surface)
        self.assertEqual(self.app.current, "goals", "the same section stays open")
        self.assertIn("goals", self.app.views)
        self.app.set_theme("light")
        self.assertEqual(theme.C.app_bg, theme.LIGHT.app_bg)
        self.assertEqual(charts.palette().surface, theme.LIGHT.chart_surface)
        self.assertFalse(self.errors_shown())

    def test_welcome_screen_choice_is_stored(self):
        with mock.patch("fitness_tracker.ui.onboarding.WelcomeDialog.show", return_value="skip"):
            self.service.set_flag(WELCOME_SHOWN_SETTING, False)
            self.app.show_welcome()
        self.assertTrue(self.service.get_flag(WELCOME_SHOWN_SETTING))

    def test_guided_tour_visits_the_sections_and_ends_on_log_activity(self):
        self.app.start_tour()
        tour = self.app.tour
        visited = [self.app.current]
        while tour.index < len(tour.steps) - 1:
            tour.next()
            visited.append(self.app.current)
        tour.next()
        self.assertEqual(visited[0], "dashboard")
        self.assertIn("calendar", visited)
        self.assertEqual(self.app.current, "log")
        self.assertFalse(tour.active)

    def test_help_has_a_guide_for_every_section_and_the_shortcut_list(self):
        from fitness_tracker.ui.app import PAGES, SHORTCUTS
        from fitness_tracker.ui.help import GUIDE

        self.assertEqual([entry[0] for entry in GUIDE], [p.key for p in PAGES])
        self.app.show_help("shortcuts")
        window = self.app._help_window
        self.assertEqual(window.shortcut_table.row_count(), len(SHORTCUTS))
        self.app.show_help("guide")
        self.assertIs(self.app._help_window, window)

    def test_fits_the_minimum_window_size(self):
        """At 1024 x 700 the compact sidebar is used and every header fits without clipping."""
        from fitness_tracker.ui.app import PAGES
        from fitness_tracker.ui.theme import SIZE, px, space

        self.app._apply_compact(True)
        self.app.update_idletasks()
        available = px(SIZE["min_width"]) - self.app.sidebar.winfo_reqwidth() - 2 * space("xl")
        for page in PAGES:
            with self.subTest(screen=page.key):
                self.app.show_view(page.key)
                self.app.update_idletasks()
                view = self.app.views[page.key]
                header = view.header
                needed = (px(44) + space("md") + max(header.title_label.winfo_reqwidth(), px(220))
                          + space("lg") + header.actions.winfo_reqwidth())
                self.assertLessEqual(needed, available, "header would be clipped")
                self.assertLessEqual(px(view.min_content_width), available - px(16),
                                     "content would need a horizontal scrollbar")


@unittest.skipUnless(HAS_DISPLAY, "Tk needs a display")
class EmptyStateTests(_AppTestCase):
    seed_days = 0

    def test_empty_sections_explain_themselves_and_offer_one_action(self):
        from fitness_tracker.ui.components import EmptyState

        self.app.show_view("dashboard")
        dashboard = self.app.views["dashboard"]
        self.assertTrue(dashboard.recent_table.empty_visible())
        self.assertTrue(dashboard.chart.showing_empty)
        self.app.show_view("meals")
        meals = self.app.views["meals"]
        self.assertTrue(meals.table.empty_visible())
        self.assertEqual(meals.table.empty.title_label.cget("text"), "No meals yet")
        self.assertIsNotNone(meals.table.empty.button)
        self.app.show_view("goals")
        goals_empty = [w for w in self.app.views["goals"].active_card.body.winfo_children()
                       if isinstance(w, EmptyState)]
        self.assertEqual(len(goals_empty), 1)
        self.assertIsNotNone(goals_empty[0].button)

    def test_no_onboarding_needed_flag_is_respected(self):
        self.assertFalse(self.service.needs_onboarding())


@unittest.skipUnless(HAS_DISPLAY, "Tk needs a display")
class UsabilityWalkthroughTests(_AppTestCase):
    """The five tasks of the usability evaluation, step by step as a participant does them."""

    def test_task_1_log_a_run(self):
        self.app.show_view("dashboard")
        self.app.views["dashboard"].quick_log()
        self.assertEqual(self.app.current, "log")
        form = self.app.views["log"].exercise_form
        form.exercise_var.set("Running")
        form.distance_var.set("5")
        before = len(self.service.get_day(TODAY).exercises)
        self.app.views["log"]._add_exercise()
        self.assertEqual(len(self.service.get_day(TODAY).exercises), before + 1)
        self.assertIn("Saved Running", self.app.toast.last_text)

    def test_task_2_find_yesterdays_meals(self):
        yesterday = TODAY - timedelta(days=1)
        expected = len(self.service.get_day(yesterday).meals)
        self.assertGreater(expected, 0)
        self.app.show_view("meals")
        view = self.app.views["meals"]
        view.start_field.set(yesterday)
        view.end_field.set(yesterday)
        view.refresh()
        self.assertEqual(view.table.row_count(), expected)
        self.assertIn(f"{expected} meal", view.summary_label.cget("text"))

    def test_task_3_edit_a_record(self):
        from fitness_tracker.ui.dialogs import ExerciseEntryDialog

        entry = next(e for e in self.service.recent_exercise_entries(50) if e.exercise_name == "Running")
        self.app.show_view("log", date=entry.log_date)
        dialog = ExerciseEntryDialog(self.app.views["log"], self.service, entry)
        self.assertEqual(dialog.form.exercise_var.get(), "Running")
        dialog.form.distance_var.set(f"{entry.distance_km + 1:g}")
        dialog.ok()
        updated = self.service.get_exercise_entry(entry.id)
        self.assertAlmostEqual(updated.distance_km, entry.distance_km + 1)
        self.assertGreater(updated.calories_burned, entry.calories_burned)
        self.assertIsInstance(dialog.result, type(entry))

    def test_task_4_set_a_weekly_goal(self):
        self.app.show_view("goals")
        view = self.app.views["goals"]
        view.type_var.set(GoalType.WEEKLY_MINUTES.label)
        view.target_var.set("200")
        view._save()
        active = [g for g in self.service.list_goals(active_only=True) if g.goal_type is GoalType.WEEKLY_MINUTES]
        self.assertEqual([g.target_value for g in active], [200])
        self.assertIn("Saved goal", self.app.toast.last_text)

    def test_task_5_export_a_report(self):
        self.app.show_view("reports")
        view = self.app.views["reports"]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "weekly.txt"
            with mock.patch.object(view, "ask_save_path", return_value=target):
                view._export("txt")
            self.assertTrue(target.exists())
            self.assertIn("WEEKLY SUMMARY", target.read_text(encoding="utf-8"))
        self.assertIn("Report saved", self.app.toast.last_text)
        self.assertFalse(self.errors_shown())


if __name__ == "__main__":
    unittest.main()
