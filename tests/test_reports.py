import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path

from fitness_tracker.errors import DataIntegrityError, ExportError
from fitness_tracker.models import GoalType, MealType
from fitness_tracker.reports import (
    ReportKind,
    build_report,
    export_csv,
    export_text,
    period_bounds,
    render_text,
)
from fitness_tracker.seed import seed_demo_data

from .helpers import TODAY, add_exercise, d, make_service


class PeriodTests(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(period_bounds(ReportKind.WEEKLY, TODAY), (d("2026-11-30"), d("2026-12-06")))
        self.assertEqual(period_bounds(ReportKind.MONTHLY, TODAY), (d("2026-12-01"), d("2026-12-31")))
        self.assertEqual(period_bounds(ReportKind.MONTHLY, d("2024-02-15"))[1], d("2024-02-29"))


class ReportContentTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()
        running = add_exercise(self.service, "Running")
        plank = add_exercise(self.service, "Plank")
        self.service.log_exercise(d("2026-12-01"), running.id, distance_km=5)      # 30 min
        self.service.log_exercise(d("2026-12-02"), running.id, distance_km=10)     # 60 min, best day
        self.service.log_exercise(d("2026-12-02"), plank.id, duration_min=5)
        self.service.log_meal(d("2026-12-01"), "Lunch", MealType.LUNCH, 700)
        self.service.log_meal(d("2026-12-03"), "Dinner", MealType.DINNER, 2600)
        self.service.set_body_weight(d("2026-11-30"), 80)
        self.service.set_body_weight(d("2026-12-04"), 79)
        self.service.create_goal(GoalType.WEEKLY_MINUTES, 60)
        self.service.create_goal(GoalType.DAILY_INTAKE, 2000)
        self.report = build_report(self.service, ReportKind.WEEKLY, TODAY)

    def tearDown(self):
        self.service.close()

    def test_totals_and_averages(self):
        r = self.report
        self.assertEqual(r.elapsed_days, 6)              # Monday..Saturday (today)
        self.assertFalse(r.complete)
        self.assertEqual(r.total_minutes, 95)
        self.assertEqual(r.total_consumed, 3300)
        self.assertEqual(r.workouts, 3)
        self.assertEqual(r.active_days, 2)
        self.assertAlmostEqual(r.avg_minutes, 95 / 6)
        self.assertAlmostEqual(r.total_net, r.total_consumed - r.total_burned)

    def test_highlights(self):
        self.assertEqual(self.report.best_day.log_date, d("2026-12-02"))
        self.assertEqual(self.report.most_frequent_exercise.name, "Running")
        self.assertEqual(self.report.most_frequent_exercise.sessions, 2)
        self.assertAlmostEqual(self.report.weight_change, -1.0)

    def test_goal_achievement(self):
        results = {g.goal: g.result for g in self.report.goals}
        self.assertEqual(results["Weekly exercise minutes"], "Achieved")
        self.assertEqual(results["Daily calorie intake limit"], "Partly achieved")

    def test_text_rendering_contains_every_section(self):
        text = render_text(self.report)
        for heading in ("TOTALS", "DAILY AVERAGES", "HIGHLIGHTS", "EXERCISE BREAKDOWN", "GOAL ACHIEVEMENT",
                        "DAY BY DAY"):
            self.assertIn(heading, text)

    def test_monthly_report(self):
        report = build_report(self.service, ReportKind.MONTHLY, TODAY)
        self.assertEqual(report.elapsed_days, 5)          # 1-5 December
        self.assertEqual(report.workouts, 3)

    def test_future_period_has_no_days(self):
        report = build_report(self.service, ReportKind.WEEKLY, date(2027, 3, 1))
        self.assertEqual(report.days, [])
        self.assertIsNone(report.best_day)
        self.assertIn("not started", render_text(report))

    def test_empty_period(self):
        report = build_report(self.service, ReportKind.MONTHLY, date(2026, 6, 15))
        self.assertEqual(report.total_burned, 0)
        self.assertIsNone(report.best_day)
        self.assertIsNone(report.most_frequent_exercise)
        self.assertIn("No exercise logged", render_text(report))


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.service = make_service(starter=True)
        seed_demo_data(self.service, days=21)
        self.report = build_report(self.service, ReportKind.MONTHLY, TODAY)

    def tearDown(self):
        self.service.close()
        self.tmp.cleanup()

    def test_export_text(self):
        path = export_text(self.report, Path(self.tmp.name) / "nested" / "report.txt")
        self.assertIn("MONTHLY SUMMARY", path.read_text(encoding="utf-8"))

    def test_export_csv_can_be_read_back(self):
        path = export_csv(self.report, Path(self.tmp.name) / "report.csv")
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(rows[0][0], "Report")
        self.assertIn(["Date", "Calories consumed", "Calories burned", "Net calories", "Exercise minutes",
                       "Workouts", "Meals", "Weight (kg)"], rows)

    def test_export_to_an_impossible_path(self):
        blocker = Path(self.tmp.name) / "file.txt"
        blocker.write_text("x")
        with self.assertRaises(ExportError):
            export_text(self.report, blocker / "report.txt")   # a file cannot contain files

    def test_seed_never_mixes_with_existing_data(self):
        with self.assertRaises(DataIntegrityError):
            seed_demo_data(self.service)


if __name__ == "__main__":
    unittest.main()
