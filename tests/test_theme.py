"""Tests for the design tokens: valid colours, WCAG AA contrast and no hard-coded styling outside theme.py."""
import re
import unittest
from dataclasses import fields
from pathlib import Path

from fitness_tracker.ui import theme

HEX = re.compile(r"^#[0-9a-f]{6}$")
UI_DIR = Path(theme.__file__).resolve().parent


class PaletteTests(unittest.TestCase):
    def test_every_token_is_a_six_digit_hex_colour(self):
        for palette in theme.PALETTES.values():
            for field in fields(palette):
                if field.name == "name":
                    continue
                with self.subTest(theme=palette.name, token=field.name):
                    self.assertRegex(getattr(palette, field.name), HEX)

    def test_both_themes_define_the_same_tokens(self):
        self.assertEqual(set(theme.PALETTES), {"light", "dark"})
        self.assertEqual(theme.palette_fields(), [f.name for f in fields(theme.Palette) if f.name != "name"])

    def test_text_meets_wcag_aa(self):
        for palette in theme.PALETTES.values():
            for description, foreground, background in theme.text_pairs(palette):
                with self.subTest(theme=palette.name, pair=description):
                    self.assertGreaterEqual(theme.contrast_ratio(foreground, background), 4.5)

    def test_outlines_and_indicators_meet_the_non_text_minimum(self):
        for palette in theme.PALETTES.values():
            for description, colour, background in theme.component_pairs(palette):
                with self.subTest(theme=palette.name, pair=description):
                    self.assertGreaterEqual(theme.contrast_ratio(colour, background), 3.0)

    def test_contrast_ratio_matches_the_wcag_formula(self):
        self.assertAlmostEqual(theme.contrast_ratio("#000000", "#ffffff"), 21.0, places=1)
        self.assertAlmostEqual(theme.contrast_ratio("#ffffff", "#ffffff"), 1.0, places=2)
        self.assertAlmostEqual(theme.contrast_ratio("#777777", "#ffffff"), 4.48, places=1)


class TokenTests(unittest.TestCase):
    def test_spacing_follows_the_grid(self):
        # 4 px for hairline gaps, everything else on the 8 px grid (12 = 8 + 4 is the one half step).
        self.assertEqual(theme.SPACE, {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32})

    def test_minimum_window_size(self):
        self.assertEqual((theme.SIZE["min_width"], theme.SIZE["min_height"]), (1024, 700))


class NoHardCodedStylingTests(unittest.TestCase):
    """Colours and fonts live in theme.py only, so a theme switch reaches every widget."""

    def _ui_sources(self):
        for path in sorted(UI_DIR.rglob("*.py")):
            if path.name != "theme.py":
                yield path, path.read_text(encoding="utf-8")

    def test_no_hex_colours_outside_the_theme(self):
        pattern = re.compile(r"""["']#[0-9a-fA-F]{3,8}["']""")
        for path, source in self._ui_sources():
            with self.subTest(module=path.name):
                self.assertEqual(pattern.findall(source), [])

    def test_no_font_families_outside_the_theme(self):
        pattern = re.compile(r"Segoe|Arial|Helvetica|Calibri|Consolas")
        for path, source in self._ui_sources():
            with self.subTest(module=path.name):
                self.assertEqual(pattern.findall(source), [])


if __name__ == "__main__":
    unittest.main()
