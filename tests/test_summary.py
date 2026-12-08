import unittest
from pathlib import Path

import server


ROOT = Path(__file__).resolve().parents[1]


class SummaryStaticAssetTests(unittest.TestCase):
    def test_summary_assets_are_served(self):
        self.assertIn("summary.js", server.STATIC_FILES)
        self.assertIn("summary.css", server.STATIC_FILES)

    def test_shell_loads_summary_view_and_assets(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="summaryView"', page)
        self.assertIn('id="navSummary"', page)
        self.assertIn('href="#synthese"', page)
        self.assertIn('href="summary.css"', page)
        self.assertIn('src="summary.js"', page)
        self.assertLess(page.index('src="app.js"'), page.index('src="summary.js"'))
        self.assertLess(page.index('href="summary.css"'), page.index('href="theme.css"'))

    def test_router_and_language_bridge_include_summary(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        language = (ROOT / "language.js").read_text(encoding="utf-8")
        self.assertIn("summary: {root: '#summaryView'", app)
        self.assertIn("location.hash === '#synthese'", app)
        self.assertIn("'#navSummary'", language)
        self.assertIn("#summaryView", language)

    def test_summary_script_uses_profile_bridge_and_feature_summaries(self):
        script = (ROOT / "summary.js").read_text(encoding="utf-8")
        self.assertIn("window.getHelixProfile", script)
        self.assertIn("helix-view-changed", script)
        self.assertIn("helix-profile-updated", script)
        self.assertIn("window.helixMetabolismSummary", script)
        self.assertIn("window.helixFoodSummary", script)
        self.assertIn("window.helixOriginsSummary", script)
        self.assertIn("escapeHtml", script)
        self.assertIn("too uncertain to summarize", script)
        self.assertNotIn("localStorage", script)
        self.assertNotIn("sessionStorage", script)

    def test_feature_views_expose_summary_providers(self):
        metabolism = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        food = (ROOT / "food.js").read_text(encoding="utf-8")
        origins = (ROOT / "origins.js").read_text(encoding="utf-8")
        self.assertIn("window.helixMetabolismSummary", metabolism)
        self.assertIn("window.helixFoodSummary", food)
        self.assertIn("window.helixOriginsSummary", origins)

    def test_summary_dark_and_print_overrides_stay_in_the_theme_layer(self):
        theme = (ROOT / "theme.css").read_text(encoding="utf-8")
        self.assertIn('html[data-theme="dark"] .summary-card', theme)
        self.assertIn('html[data-theme="dark"] .summary-empty', theme)
        print_block = theme[theme.index("/* Printing always uses the light palette. */"):]
        self.assertIn('html[data-theme="dark"] .summary-card', print_block)
        self.assertIn('html[data-theme="dark"] .summary-empty', print_block)


if __name__ == "__main__":
    unittest.main()
