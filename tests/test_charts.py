"""Chart builders must work with real data, empty data and single points (no Tk needed)."""
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless backend for tests / CI

from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402

from fitness_tracker import charts  # noqa: E402
from fitness_tracker.errors import ExportError  # noqa: E402
from fitness_tracker.seed import seed_demo_data  # noqa: E402

from .helpers import TODAY, make_service  # noqa: E402


class ChartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = make_service(starter=True)
        seed_demo_data(cls.service, days=30)
        cls.start = TODAY - timedelta(days=29)
        cls.days = cls.service.day_totals(cls.start, TODAY)

    @classmethod
    def tearDownClass(cls):
        cls.service.close()

    def render(self, chart: charts.ChartData) -> None:
        FigureCanvasAgg(chart.figure).draw()  # raises if anything is wrong

    def test_all_four_charts_with_data(self):
        built = [
            charts.calories_burned_chart(self.days, 350),
            charts.weekly_minutes_chart(self.service.weekly_minutes(self.start, TODAY), 150),
            charts.intake_vs_burned_chart(self.days),
            charts.weight_trend_chart(self.service.weight_series(self.start, TODAY), 72),
        ]
        self.assertEqual([c.title for c in built], list(charts.CHART_KINDS))
        for chart in built:
            with self.subTest(chart=chart.title):
                self.render(chart)
                self.assertTrue(chart.hover_targets)
                self.assertTrue(chart.table_rows)
                self.assertEqual(len(chart.table_headers), len(chart.table_rows[0]))

    def test_charts_with_no_data_show_a_message(self):
        for chart in (
            charts.calories_burned_chart([]),
            charts.weekly_minutes_chart([]),
            charts.intake_vs_burned_chart([]),
            charts.weight_trend_chart([]),
        ):
            with self.subTest(chart=chart.title):
                self.render(chart)
                texts = [t.get_text() for t in chart.axes.texts]
                self.assertTrue(any(text.startswith("No ") for text in texts))

    def test_single_weight_point(self):
        self.render(charts.weight_trend_chart([(TODAY, 70.0)], 70.0))

    def test_save_png(self):
        chart = charts.calories_burned_chart(self.days, 350)
        with tempfile.TemporaryDirectory() as tmp:
            path = charts.save_figure(chart.figure, Path(tmp) / "chart.png")
            self.assertGreater(path.stat().st_size, 1000)
            with self.assertRaises(ExportError):
                charts.save_figure(chart.figure, Path(tmp) / "chart.unknownformat")


if __name__ == "__main__":
    unittest.main()
