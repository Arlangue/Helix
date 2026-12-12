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

    def test_analysis_keeps_the_scroll_position(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("scrollIntoView", app)
        self.assertNotIn("behavior:'smooth'", app)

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

    def test_nearest_reference_shares_are_normalized_to_a_hundred_percent(self):
        origins = (ROOT / "origins.js").read_text(encoding="utf-8")
        self.assertIn("function similarityShares", origins)
        self.assertIn("adding up to 100%", origins)
        self.assertIn("not a share of ancestry", origins)
        self.assertNotIn("top = 100%", origins)

    def test_plain_words_block_is_shared_across_the_tabs(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        summary = (ROOT / "summary.js").read_text(encoding="utf-8")
        metabolism = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        origins = (ROOT / "origins.js").read_text(encoding="utf-8")
        food = (ROOT / "food.js").read_text(encoding="utf-8")
        self.assertIn("function helixPlainWords", app)
        self.assertIn("helixPlainText(findingPlain(f))", app)
        self.assertIn("helixPlainWords(plain, 'summary-plain')", summary)
        self.assertIn("helixPlainWords(substancePlain(card.key), 'metabolism-plain')", metabolism)
        self.assertIn("helixPlainWords(medicationPlain(entry, userData), 'metabolism-plain')", metabolism)
        self.assertIn("origins-region-plain", origins)
        self.assertIn("origins-hero-plain", origins)
        self.assertIn("food-plain", food)

    def test_snpedia_note_is_shared_across_the_tabs(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        summary = (ROOT / "summary.js").read_text(encoding="utf-8")
        metabolism = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        food = (ROOT / "food.js").read_text(encoding="utf-8")
        self.assertIn("function helixSnpediaNote", app)
        self.assertIn("snpedia-note-label", app)
        self.assertIn("lang=\"en\"", app[app.index("function helixSnpediaNote"):])
        self.assertIn("helixSnpediaNote(note, 'metabolism-snpedia', summaryScope)", metabolism)
        self.assertIn("helixSnpediaNote(note, 'metabolism-snpedia', noteScope)", metabolism)
        self.assertIn("medicineNote(item, userData)", metabolism)
        self.assertIn("helixSnpediaNote(note, 'food-snpedia', noteScope)", food)
        self.assertIn("function topicNote(topic, state)", food)
        self.assertIn("topicNote(item.topic, item.state)", food)
        self.assertIn("note = notePayload(variant, genes)", metabolism)
        self.assertIn("leadNote", summary)
        self.assertIn("helixSnpediaNote(data.note, 'summary-snpedia'", summary)

    def test_snpedia_note_keeps_the_research_scope_wording(self):
        metabolism = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        food = (ROOT / "food.js").read_text(encoding="utf-8")
        summary = (ROOT / "summary.js").read_text(encoding="utf-8")
        self.assertIn("It describes the variant, not this substance or a dose.", metabolism)
        self.assertIn("It describes the variant, not this medicine or a dose.", metabolism)
        self.assertIn("not a diet plan, a nutrient target or an allergy test", food)
        self.assertIn("not a diet plan, a nutrient target or an allergy test", summary)

    def test_snpedia_note_has_dark_and_print_overrides(self):
        theme = (ROOT / "theme.css").read_text(encoding="utf-8")
        core = (ROOT / "styles.css").read_text(encoding="utf-8")
        self.assertIn(".snpedia-note{", core)
        self.assertIn('html[data-theme="dark"] .snpedia-note', theme)
        self.assertIn('html[data-theme="dark"] .snpedia-note-label', theme)
        print_block = theme[theme.index("/* Printing always uses the light palette. */"):]
        self.assertIn('html[data-theme="dark"] .snpedia-note', print_block)
        self.assertIn('html[data-theme="dark"] .snpedia-note-label', print_block)

    def test_plain_words_have_dark_and_print_overrides(self):
        theme = (ROOT / "theme.css").read_text(encoding="utf-8")
        self.assertIn('html[data-theme="dark"] .plain-words', theme)
        print_block = theme[theme.index("/* Printing always uses the light palette. */"):]
        self.assertIn('html[data-theme="dark"] .plain-words', print_block)

    def test_origins_plain_words_line_respects_the_low_coverage_guard(self):
        # AUD-10/C-04: the Summary body refuses unreliable origins
        # estimates; the plain-words line above it must be gated on the
        # same `reliable !== false` check, or it would state the top
        # affinity for <20-marker estimates it just called too uncertain.
        script = (ROOT / "summary.js").read_text(encoding="utf-8")
        self.assertIn("data.reliable === false", script)
        self.assertIn(
            "data?.origins?.available && data.origins.reliable !== false && data.origins.top",
            script,
        )
        self.assertIn("const originsPlain = originsTop", script)

    def test_summary_dark_and_print_overrides_stay_in_the_theme_layer(self):
        theme = (ROOT / "theme.css").read_text(encoding="utf-8")
        self.assertIn('html[data-theme="dark"] .summary-card', theme)
        self.assertIn('html[data-theme="dark"] .summary-empty', theme)
        print_block = theme[theme.index("/* Printing always uses the light palette. */"):]
        self.assertIn('html[data-theme="dark"] .summary-card', print_block)
        self.assertIn('html[data-theme="dark"] .summary-empty', print_block)


if __name__ == "__main__":
    unittest.main()
