"""Theme layering tests not already covered in ``test_parsers.py``.

Head load order (``theme.js`` in ``<head>`` before the stylesheets) is
pinned by ``test_parsers`` (AUD-37) and is deliberately not duplicated
here. This module covers only the remaining theme aspects:

- AUD-11: the print block resets Metabolism and Origins to the light
  palette (``color-scheme: light``, white backgrounds, dark text).
- Dark-palette scoping: ``html[data-theme="dark"]`` overrides live only
  in ``theme.css``; base stylesheets carry no dark selectors, and only
  ``theme.js`` writes the ``helix-theme`` preference.
"""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PRINT_MARKER = "/* Printing always uses the light palette. */"


def print_block():
    theme = (ROOT / "theme.css").read_text(encoding="utf-8")
    return theme[theme.index(PRINT_MARKER):]


class ThemePrintTests(unittest.TestCase):
    def test_print_block_forces_the_light_palette(self) -> None:
        block = print_block()
        self.assertIn("color-scheme: light", block)
        self.assertIn('html[data-theme="dark"] body', block)
        self.assertIn("background: #fff !important", block)
        self.assertIn("color: #202b2a !important", block)

    def test_print_block_resets_metabolism_cards_and_hero(self) -> None:
        # AUD-11/F-01: without these resets, dark Metabolism surfaces print
        # with dark backgrounds (or near-white text on white paper).
        block = print_block()
        for selector in (
            ".metabolism-hero",
            ".metabolism-explorer",
            ".metabolism-card",
            ".metabolism-gene-group",
            ".metabolism-impact",
            ".metabolism-empty",
            ".metabolism-hero-action",
        ):
            self.assertIn(selector, block, selector)

    def test_print_block_resets_origins_cards_map_and_hero(self) -> None:
        block = print_block()
        for selector in (
            ".origins-hero",
            ".origins-card",
            ".origins-method",
            ".origins-map",
            ".origins-details",
            ".origins-components",
            ".origins-stability",
            ".origins-nearest-item",
            ".origins-unavailable",
            ".origins-map-land path",
            ".origins-map-grid path",
            ".origins-map-label",
        ):
            self.assertIn(selector, block, selector)

    def test_print_block_has_a_catch_all_text_reset_for_both_views(self) -> None:
        block = print_block()
        self.assertIn(":is(.metabolism, .origins)", block)
        # The low-coverage warning keeps its light amber styling in print.
        self.assertIn(".origins-low-coverage", block)
        self.assertIn("#fff8ea !important", block)


class ThemeDarkScopingTests(unittest.TestCase):
    def test_dark_overrides_live_only_in_theme_css(self) -> None:
        for name in ("styles.css", "metabolism.css", "origins.css", "food.css", "summary.css"):
            with self.subTest(file=name):
                self.assertNotIn(
                    'html[data-theme="dark"]',
                    (ROOT / name).read_text(encoding="utf-8"),
                    f"{name} must not carry dark-palette selectors",
                )
        theme = (ROOT / "theme.css").read_text(encoding="utf-8")
        self.assertIn('html[data-theme="dark"] .metabolism-card', theme)
        self.assertIn('html[data-theme="dark"] .origins-card', theme)
        self.assertIn('html[data-theme="dark"] .food-card', theme)
        self.assertIn('html[data-theme="dark"] .summary-card', theme)

    def test_every_print_selector_is_dark_scoped(self) -> None:
        # No unscoped print rules may leak light overrides into light mode
        # or leave dark rules unscoped: every selector in the print block
        # is anchored on html[data-theme="dark"] (or the @media line).
        block = print_block()
        for line in block.splitlines():
            stripped = line.strip()
            if stripped.startswith("@media"):
                continue
            if stripped.startswith("html"):
                self.assertTrue(
                    stripped.startswith('html[data-theme="dark"]'),
                    f"unscoped print selector: {stripped}",
                )

    def test_only_theme_js_writes_the_theme_preference(self) -> None:
        theme_js = (ROOT / "theme.js").read_text(encoding="utf-8")
        self.assertIn("helix-theme", theme_js)
        self.assertIn("localStorage.setItem", theme_js)
        for name in ("app.js", "metabolism.js", "food.js", "origins.js", "summary.js", "demo.js"):
            with self.subTest(file=name):
                source = (ROOT / name).read_text(encoding="utf-8")
                self.assertNotIn(
                    "localStorage.setItem('helix-theme'",
                    source,
                    f"{name} must not write the theme preference",
                )
                self.assertNotIn(
                    'localStorage.setItem("helix-theme"',
                    source,
                    f"{name} must not write the theme preference",
                )


if __name__ == "__main__":
    unittest.main()
