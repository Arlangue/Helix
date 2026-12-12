"""Metabolism rebuild pins (D1 + U1/U2/U7/U9/U10 and related wiring).

These tests read only shipped reference data (``data/metabolism.json``,
``data/food.json``, ``data/medications.json``, ``data/medication_purposes.json``)
and static sources as text, following the string-presence pattern of
``test_summary.py`` / ``test_theme_static.py``. They never touch profile,
session or genotype data; the only identifiers asserted are the public
catalog rsIDs the rebuild copies from ``data/food.json`` into
``data/metabolism.json``.
"""

import json
import re
import unicodedata
import unittest
from pathlib import Path

import server


ROOT = Path(__file__).resolve().parents[1]
PRINT_MARKER = "/* Printing always uses the light palette. */"

# D1: the four catalog genes whose rsIDs are copied verbatim from food.json.
EXPECTED_RSIDS = {
    "ADH1B": ["rs1229984"],
    "ADH1C": ["rs698"],
    "ALDH2": ["rs671"],
    "CYP1A2": ["rs762551"],
}


def load_json(*parts):
    return json.loads((ROOT.joinpath(*parts)).read_text(encoding="utf-8"))


def section(text, start, end):
    return text[text.index(start):text.index(end)]


def normalize(value):
    # Same normalization as MetabolismDataTests in test_parsers.py.
    normalized = unicodedata.normalize("NFD", value)
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn").lower()


class MetabolismRebuildDataTests(unittest.TestCase):
    def test_d1_rsids_match_food_json_verbatim(self) -> None:
        metabolism = load_json("data", "metabolism.json")
        food = load_json("data", "food.json")
        food_rsids = {
            gene["symbol"]: gene["rsids"]
            for topic in food["topics"]
            for gene in topic["genes"]
            if "rsids" in gene
        }
        for symbol, rsids in EXPECTED_RSIDS.items():
            with self.subTest(gene=symbol):
                self.assertEqual(metabolism["genes"][symbol]["rsids"], rsids)
                self.assertEqual(metabolism["genes"][symbol]["rsids"], food_rsids[symbol])

    def test_d1_rsids_are_declared_only_for_the_four_genes(self) -> None:
        metabolism = load_json("data", "metabolism.json")
        declared = {
            symbol
            for symbol, gene in metabolism["genes"].items()
            if "rsids" in gene or "rsid" in gene
        }
        self.assertEqual(declared, set(EXPECTED_RSIDS))

    def test_english_labels_cover_the_catalog(self) -> None:
        # Mirrors the en-parity coverage logic in test_parsers.py.
        data = load_json("data", "metabolism.json")
        substances = {association[1] for gene in data["genes"].values()
                      for association in gene["associations"]}
        roles = {gene["role"] for gene in data["genes"].values()}
        self.assertEqual({normalize(value) for value in substances}, set(data["en"]["substances"]))
        self.assertEqual({normalize(value) for value in roles}, set(data["en"]["roles"]))
        self.assertEqual(set(data["sources"]), set(data["en"]["sources"]))

    def test_plain_map_covers_every_substance_without_genotype_like_text(self) -> None:
        data = load_json("data", "metabolism.json")
        substances = {association[1] for gene in data["genes"].values()
                      for association in gene["associations"]}
        plain = data.get("plain", {})
        self.assertEqual(set(plain), substances)
        for substance, entry in plain.items():
            with self.subTest(substance=substance):
                self.assertEqual(set(entry), {"en", "fr"})
                for language in ("en", "fr"):
                    text = entry[language].strip()
                    self.assertGreaterEqual(len(text), 80, f"{substance}.{language} is too thin")
                    self.assertNotRegex(text, r"\b(?:rs\d{3,}|[ACGT];[ACGT])\b",
                                        "plain words must not include personal genotypes")

    def test_every_ingredient_purpose_is_short_and_bilingual(self) -> None:
        snapshot = load_json("data", "medications.json")
        purposes = load_json("data", "medication_purposes.json")
        self.assertEqual(set(purposes), set(snapshot["ingredients"]))
        for name, purpose in purposes.items():
            with self.subTest(ingredient=name):
                self.assertEqual(snapshot["ingredients"][name]["purpose"], purpose)
                for language in ("en", "fr"):
                    words = purpose[language].split()
                    self.assertTrue(words, f"{name} has no {language} purpose")
                    self.assertLessEqual(len(words), 4, f"{name} purpose is not a few words")


class MetabolismRebuildStaticTests(unittest.TestCase):
    def test_count_tabs_counts_every_tab_from_the_filtered_meds_base(self) -> None:
        # U1: All/Medicines/Psychoactive all count the same filtered base;
        # psychoactif must not come from the unfiltered entries list.
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        body = section(script, "function countTabs", "function renderTabs")
        self.assertIn(
            "const meds = advancedActive ? entries.filter(advancedMatches) : entries;",
            body,
        )
        self.assertIn(
            "const counts = {all: meds.length, medicament: 0, psychoactif: 0};",
            body,
        )
        self.assertIn("for (const entry of meds)", body)
        self.assertGreaterEqual(body.count("meds"), 3)

    def test_render_medication_passes_user_data_to_medication_plain(self) -> None:
        # U2: single matching pass — the card render forwards its userData.
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        self.assertIn("function medicationPlain(entry, userData)", script)
        self.assertIn(
            "helixPlainWords(medicationPlain(entry, userData), 'metabolism-plain')",
            script,
        )
        self.assertNotIn("medicationPlain(entry)", script)

    def test_substance_search_text_uses_variant_rsid_only(self) -> None:
        # U9: matched variants contribute rsIDs to search, never genotype,
        # repute or summary text (the placeholder promises rsID search only).
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        body = section(script, "function cardsFor(userData)", "function uniqueVariants")
        self.assertIn("...variants.map(variant => variant.rsid)", body)
        self.assertNotIn("variant.inputGenotype", body)
        self.assertNotIn("variant.genotype", body)
        self.assertNotIn("variant.summary", body)
        self.assertNotIn("variant.repute", body)

    def test_metabolism_provider_returns_note_entry_name(self) -> None:
        # U10 (provider half): the picked note carries its entry's name.
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        body = section(script, "function summaryData()", "window.helixMetabolismSummary")
        self.assertIn("noteEntryName = entry.name;", body)
        self.assertIn("noteEntryName,", body)

    def test_summary_renders_note_entry_name_escaped_and_gated_on_note(self) -> None:
        # U10 (render half): escaped, and only shown when a note exists.
        script = (ROOT / "summary.js").read_text(encoding="utf-8")
        self.assertIn("data.note && data.noteEntryName", script)
        self.assertIn("escapeHtml(data.noteEntryName)", script)
        self.assertLess(
            script.index("data.note && data.noteEntryName"),
            script.index("escapeHtml(data.noteEntryName)"),
        )

    def test_metabolism_search_placeholder_matches_language_copy(self) -> None:
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        language = (ROOT / "language.js").read_text(encoding="utf-8")
        from_page = re.search(r'id="metabolismSearch"[^>]*placeholder="([^"]*)"', page)
        from_language = re.search(r"'#metabolismSearch',\s*'([^']*)'", language)
        self.assertIsNotNone(from_page)
        self.assertIsNotNone(from_language)
        self.assertEqual(from_page.group(1), from_language.group(1))
        self.assertIn("rsID", from_page.group(1))

    def test_rank_flags_are_guarded_to_fr_us_and_the_assets_exist(self) -> None:
        # U5: only FR/US may build a flag src; both assets ship on disk.
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        self.assertIn("(code === 'FR' || code === 'US')", script)
        self.assertIn("assets/flags/${escapeHtml(code.toLowerCase())}.svg", script)
        self.assertIn("metabolism-rank-flag", script)
        self.assertIn("assets/flags/fr.svg, us.svg", script)
        for code in ("fr", "us"):
            with self.subTest(code=code):
                self.assertTrue((ROOT / "assets" / "flags" / f"{code}.svg").is_file())

    def test_rank_flag_and_signal_hidden_text_have_dark_and_print_overrides(self) -> None:
        theme = (ROOT / "theme.css").read_text(encoding="utf-8")
        dark_block = theme[:theme.index(PRINT_MARKER)]
        print_block = theme[theme.index(PRINT_MARKER):]
        for selector in (".metabolism-rank-flag", ".metabolism-signal .visually-hidden"):
            with self.subTest(selector=selector):
                self.assertIn(selector, dark_block)
                self.assertIn(selector, print_block)

    def test_metabolism_results_collapse_to_a_single_column_in_print(self) -> None:
        theme = (ROOT / "theme.css").read_text(encoding="utf-8")
        print_block = theme[theme.index(PRINT_MARKER):]
        self.assertIn(".metabolism-results", print_block)
        self.assertIsNotNone(
            re.search(
                r"\.metabolism-results \{[^}]*grid-template-columns:\s*minmax\(0, 1fr\)",
                print_block,
            )
        )

    def test_no_inline_style_attributes_in_metabolism_or_summary_scripts(self) -> None:
        for name in ("metabolism.js", "summary.js"):
            with self.subTest(file=name):
                self.assertNotIn("style=", (ROOT / name).read_text(encoding="utf-8"))


class MetabolismRebuildServerWiringTests(unittest.TestCase):
    def test_rebuild_assets_are_served_and_build_inputs_stay_unserved(self) -> None:
        for path in (
            "metabolism.js",
            "metabolism.css",
            "language.js",
            "theme.js",
            "theme.css",
            "summary.js",
            "summary.css",
            "data/metabolism.json",
            "data/medications.json",
        ):
            with self.subTest(path=path):
                self.assertIn(path, server.STATIC_FILES)
        for path in (
            "data/medications_curated.json",
            "data/medications_fda.json",
            "data/medication_purposes.json",
        ):
            with self.subTest(path=path):
                self.assertNotIn(path, server.STATIC_FILES)

    def test_country_flag_pattern_matches_the_fr_and_us_rank_flags(self) -> None:
        for code in ("fr", "us"):
            with self.subTest(code=code):
                self.assertIsNotNone(
                    server.COUNTRY_FLAG_PATTERN.fullmatch(f"assets/flags/{code}.svg")
                )


if __name__ == "__main__":
    unittest.main()
