import unittest
from datetime import date

from fitness_tracker.errors import ValidationError
from fitness_tracker.validation import (
    check_date_order,
    check_log_date,
    check_range,
    optional_text,
    parse_date,
    parse_float,
    parse_optional_date,
    parse_optional_float,
    parse_optional_int,
    require_text,
)

TODAY = date(2026, 12, 5)


class ParseNumberTests(unittest.TestCase):
    def test_empty_text_is_none(self):
        self.assertIsNone(parse_optional_float("", "Distance"))
        self.assertIsNone(parse_optional_float("   ", "Distance"))
        self.assertIsNone(parse_optional_int(None, "Reps"))

    def test_valid_numbers(self):
        self.assertEqual(parse_optional_float(" 2.5 ", "Distance"), 2.5)
        self.assertEqual(parse_optional_int("10", "Reps"), 10)
        self.assertEqual(parse_optional_int("10.0", "Reps"), 10)

    def test_letters_are_rejected_with_the_field_name(self):
        with self.assertRaises(ValidationError) as ctx:
            parse_optional_float("abc", "Distance")
        self.assertIn("Distance", str(ctx.exception))

    def test_not_a_number_and_infinity_are_rejected(self):
        for text in ("nan", "inf", "-inf", "1e400"):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                parse_optional_float(text, "Calories")

    def test_comma_decimal_gets_a_helpful_message(self):
        with self.assertRaises(ValidationError) as ctx:
            parse_optional_float("2,5", "Distance")
        self.assertIn("dot", str(ctx.exception))

    def test_fractional_whole_number_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_optional_int("10.5", "Reps")

    def test_required_number_missing(self):
        with self.assertRaises(ValidationError) as ctx:
            parse_float("", "Calories")
        self.assertIn("required", str(ctx.exception))


class ParseDateTests(unittest.TestCase):
    def test_valid_date(self):
        self.assertEqual(parse_date("2026-12-05"), TODAY)

    def test_impossible_or_badly_formatted_dates(self):
        for text in ("2026-02-30", "12/05/2026", "2026-13-01", "yesterday"):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                parse_date(text)

    def test_optional_date_empty(self):
        self.assertIsNone(parse_optional_date(""))

    def test_future_dates_are_rejected_for_logs(self):
        with self.assertRaises(ValidationError):
            check_log_date(date(2026, 12, 6), TODAY)
        self.assertEqual(check_log_date(TODAY, TODAY), TODAY)

    def test_very_old_dates_are_rejected(self):
        with self.assertRaises(ValidationError):
            check_log_date(date(1999, 12, 31), TODAY)

    def test_date_order(self):
        check_date_order(date(2026, 1, 1), date(2026, 1, 1))
        check_date_order(None, date(2026, 1, 1))
        with self.assertRaises(ValidationError):
            check_date_order(date(2026, 1, 2), date(2026, 1, 1))


class RuleTests(unittest.TestCase):
    def test_negative_values_have_a_clear_message(self):
        with self.assertRaises(ValidationError) as ctx:
            check_range(-5.0, "Calories", 0, 10_000)
        self.assertIn("cannot be negative", str(ctx.exception))

    def test_zero_when_minimum_is_positive(self):
        with self.assertRaises(ValidationError) as ctx:
            check_range(0, "Reps", 1, 10_000)
        self.assertIn("greater than zero", str(ctx.exception))

    def test_very_large_values(self):
        with self.assertRaises(ValidationError) as ctx:
            check_range(10**12, "Reps", 1, 10_000)
        self.assertIn("10,000", str(ctx.exception))

    def test_boundaries_are_inclusive(self):
        self.assertEqual(check_range(1, "Reps", 1, 10), 1)
        self.assertEqual(check_range(10, "Reps", 1, 10), 10)
        self.assertEqual(check_range(0.0, "Calories", 0.0, 10.0), 0.0)

    def test_required_text(self):
        self.assertEqual(require_text("  Push-ups ", "Name", 60), "Push-ups")
        with self.assertRaises(ValidationError):
            require_text("   ", "Name", 60)
        with self.assertRaises(ValidationError):
            require_text("x" * 61, "Name", 60)

    def test_optional_text(self):
        self.assertEqual(optional_text(None, "Notes", 10), "")
        with self.assertRaises(ValidationError):
            optional_text("x" * 11, "Notes", 10)


if __name__ == "__main__":
    unittest.main()
