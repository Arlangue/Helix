import json
import os
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

import server


ROOT = Path(__file__).resolve().parents[1]
FOOD_PATH = ROOT / "data" / "food.json"
SNPEDIA_DB = ROOT / "data" / "snpedia.sqlite"
# AUD-14/M1: the real snapshot is gitignored, so snapshot-backed tests must
# not be the only coverage for catalog rsID existence / panel reachability.
# Synthetic-DB tests below always run (including in CI); the real-snapshot
# tests additionally fail loud when this opt-in is set but no snapshot is
# present, instead of silently skipping.
REQUIRE_SNAPSHOT_ENV = "HELIX_REQUIRE_SNPEDIA_SNAPSHOT"


def require_real_snapshot(testcase):
    """Return True when the real snapshot is present; otherwise skip/fail."""
    if SNPEDIA_DB.exists():
        return True
    if os.environ.get(REQUIRE_SNAPSHOT_ENV, "").strip().lower() in {"1", "true", "yes"}:
        testcase.fail(
            f"{REQUIRE_SNAPSHOT_ENV} is set but the SNPedia snapshot is missing "
            f"at {SNPEDIA_DB}; refusing to skip the real-snapshot check"
        )
    testcase.skipTest(
        "real SNPedia snapshot not present (synthetic-DB tests cover this "
        f"logic unconditionally); set {REQUIRE_SNAPSHOT_ENV}=1 to fail loud"
    )
    return False


def bilingual(value, path, testcase):
    """Assert a leaf is a complete {en, fr} pair."""
    testcase.assertIsInstance(value, dict, f"{path} must be an object")
    testcase.assertEqual(set(value), {"en", "fr"}, f"{path} must contain only en and fr")
    for language in ("en", "fr"):
        text = value[language]
        testcase.assertIsInstance(text, str, f"{path}.{language} must be a string")
        testcase.assertTrue(text.strip(), f"{path}.{language} must not be empty")


def assert_bilingual_tree(value, path, testcase):
    if isinstance(value, dict):
        if set(value) == {"en", "fr"}:
            bilingual(value, path, testcase)
            return
        for key, child in value.items():
            assert_bilingual_tree(child, f"{path}.{key}", testcase)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            assert_bilingual_tree(child, f"{path}[{index}]", testcase)


class FoodCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FOOD_PATH.read_text(encoding="utf-8"))

    def test_catalog_has_bilingual_notes_levels_categories_and_sources(self):
        for key in ("version", "updated", "notes", "evidenceLevels", "categories", "sources", "topics"):
            self.assertIn(key, self.data)
        assert_bilingual_tree(self.data["notes"], "notes", self)
        assert_bilingual_tree(self.data["evidenceLevels"], "evidenceLevels", self)
        assert_bilingual_tree(self.data["categories"], "categories", self)
        assert_bilingual_tree(self.data["sources"], "sources", self)
        # AUD-53/I1: pin the exact AGENTS.md counts instead of a loose lower
        # bound, so catalog and documentation cannot silently diverge.
        self.assertEqual(len(self.data["topics"]), 19)
        self.assertEqual(len(self.data["categories"]), 6)

    def test_topics_are_well_formed_and_cover_every_category(self):
        categories = {entry["key"] for entry in self.data["categories"]}
        levels = set(self.data["evidenceLevels"])
        # AUD-53/I1: pin the declared evidence-level set instead of deriving
        # the expected set from the data under test.
        self.assertEqual(levels, {"strong", "moderate", "limited"})
        keys = set()
        used_categories = set()
        for topic in self.data["topics"]:
            path = f"topic[{topic.get('key', '?')}]"
            self.assertNotIn(topic["key"], keys, f"{path} duplicates a key")
            keys.add(topic["key"])
            self.assertIn(topic["category"], categories, f"{path} has an unknown category")
            used_categories.add(topic["category"])
            self.assertIn(topic["evidence"], levels, f"{path} has an unknown evidence level")
            for field in ("title", "summary", "plain", "detail", "caveat"):
                bilingual(topic[field], f"{path}.{field}", self)
            self.assertGreaterEqual(len(topic["plain"]["en"]), 120, f"{path}.plain is too thin")
            self.assertNotEqual(topic["plain"]["en"].strip(), topic["summary"]["en"].strip(),
                                f"{path}.plain must add plain-language detail")
            self.assertGreaterEqual(len(topic["genes"]), 1, f"{path} needs at least one gene")
            symbols = set()
            for gene in topic["genes"]:
                gene_path = f"{path}.genes[{gene.get('symbol', '?')}]"
                self.assertNotIn(gene["symbol"], symbols, f"{gene_path} duplicates a symbol")
                symbols.add(gene["symbol"])
                self.assertTrue(gene["match"], f"{gene_path} needs a match list")
                self.assertTrue(gene["rsids"], f"{gene_path} needs at least one rsID")
                self.assertTrue(gene["note"].get("en") and gene["note"].get("fr"), gene_path)
                bilingual(gene["role"], f"{gene_path}.role", self)
                bilingual(gene["note"], f"{gene_path}.note", self)
                for rsid in gene["rsids"]:
                    self.assertRegex(rsid, r"^rs\d+$", f"{gene_path} has an invalid rsID")
            self.assertGreaterEqual(len(topic["sources"]), 2, f"{path} needs at least two sources")
            for source in topic["sources"]:
                self.assertIn(source, self.data["sources"], f"{path} references an unknown source")
        self.assertEqual(used_categories, categories)

    def test_sources_are_reference_links_only(self):
        for key, source in self.data["sources"].items():
            self.assertTrue(source["url"].startswith("https://"), f"{key} must use HTTPS")
            self.assertNotIn("javascript:", source["url"].lower())
            bilingual(source["name"], f"sources.{key}.name", self)

    def test_safety_caveats_are_present(self):
        topics = {topic["key"]: topic for topic in self.data["topics"]}
        self.assertIn("not a diagnosis", topics["celiac"]["caveat"]["en"].lower())
        self.assertIn("not a milk allergy", topics["lactose"]["caveat"]["en"].lower())
        self.assertIn("not a reason to drink more", topics["alcohol"]["caveat"]["en"].lower())
        self.assertIn("do not eliminate foods", topics["food-allergy"]["caveat"]["en"].lower())
        self.assertIn("not a diagnosis, a diet plan or medical advice",
                      self.data["notes"]["disclaimer"]["en"].lower())
        self.assertIn("common snp arrays do not reliably detect", self.data["notes"]["rare"]["en"].lower())
        self.assertIn("not a risk score", self.data["notes"]["magnitude"]["en"].lower())

    def test_no_personal_or_genotype_data_is_stored(self):
        text = FOOD_PATH.read_text(encoding="utf-8").lower()
        for marker in ("inputgenotype", "dataset", "session", "sampleindex", "genes with variants in your"):
            self.assertNotIn(marker, text)

    def test_catalog_rsids_are_found_by_lookup_on_a_synthetic_snapshot(self):
        # AUD-14/M1: a synthetic in-test DB makes this deterministic in CI,
        # where the real snapshot (gitignored) is absent. The negative
        # control proves the lookup actually distinguishes missing pages.
        catalog_rsids = sorted({
            rsid
            for topic in self.data["topics"]
            for gene in topic["genes"]
            for rsid in gene["rsids"]
        })
        self.assertTrue(catalog_rsids)
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "snpedia.sqlite"
            connection = sqlite3.connect(database)
            try:
                connection.execute(
                    "CREATE TABLE pages (title TEXT PRIMARY KEY, category TEXT, "
                    "content TEXT, scraped_at TEXT)"
                )
                connection.executemany(
                    "INSERT INTO pages (title, category, content) VALUES (?, 'snp', '{{Rsnum}}')",
                    [(f"Rs{rsid[2:]}",) for rsid in catalog_rsids],
                )
                connection.commit()
                for rsid in catalog_rsids:
                    row = connection.execute(
                        "select 1 from pages where title = ?", (f"Rs{rsid[2:]}",)
                    ).fetchone()
                    self.assertIsNotNone(row, f"{rsid} missing from the synthetic snapshot")
                self.assertIsNone(
                    connection.execute(
                        "select 1 from pages where title = ?", ("Rs999999999",)
                    ).fetchone(),
                    "synthetic lookup must report a genuinely absent rsID as missing",
                )
            finally:
                connection.close()

    def test_catalog_rsids_exist_in_the_real_snapshot_when_present(self):
        # Extra assurance when the snapshot is available locally; never the
        # sole coverage (see the synthetic test above). Fails loud under
        # HELIX_REQUIRE_SNPEDIA_SNAPSHOT=1 when the snapshot is missing.
        if not require_real_snapshot(self):
            return
        connection = sqlite3.connect(f"{SNPEDIA_DB.resolve().as_uri()}?mode=ro", uri=True)
        try:
            for topic in self.data["topics"]:
                for gene in topic["genes"]:
                    for rsid in gene["rsids"]:
                        row = connection.execute(
                            "select 1 from pages where title = ?", (f"Rs{rsid[2:]}",)
                        ).fetchone()
                        self.assertIsNotNone(row, f"{rsid} is missing from the SNPedia snapshot")
        finally:
            connection.close()


class FoodFixtureTests(unittest.TestCase):
    @staticmethod
    def matched_topic_count(findings, data):
        genes = set()
        rsids = set()
        for finding in findings:
            rsids.add(finding["rsid"].lower())
            for symbol in re.split(r"[,/]", finding.get("gene") or ""):
                if symbol.strip():
                    genes.add(symbol.strip().upper())
        matched = 0
        for topic in data["topics"]:
            if any(
                rsid.lower() in rsids
                or any(symbol.upper() in genes for symbol in gene["match"])
                for gene in topic["genes"]
                for rsid in gene["rsids"]
            ):
                matched += 1
        return matched

    @staticmethod
    def synthetic_panel_database(calls, data, directory):
        """Synthetic SNPedia DB with an oriented page for every panel call.

        Each variant page declares a known plus orientation and the genotype
        page matching the (sorted) parsed call is present, so analysis needs
        no complemented fallback at all.
        """
        gene_by_rsid = {}
        for topic in data["topics"]:
            for gene in topic["genes"]:
                for rsid in gene["rsids"]:
                    gene_by_rsid.setdefault(rsid.lower(), gene["symbol"])
        database = Path(directory) / "snpedia.sqlite"
        connection = sqlite3.connect(database)
        try:
            connection.execute(
                "CREATE TABLE pages (title TEXT PRIMARY KEY, category TEXT, "
                "content TEXT, scraped_at TEXT)"
            )
            rows = []
            for rsid, alleles in calls.items():
                title = f"Rs{rsid[2:]}"
                gene = gene_by_rsid.get(rsid.lower(), "SYN")
                rows.append((
                    title,
                    "snp",
                    "{{Rsnum\n|Gene=%s\n|Orientation=plus\n"
                    "|StabilizedOrientation=plus\n}}" % gene,
                ))
                genotype_title = f"{title}({';'.join(alleles)})"
                rows.append((
                    genotype_title,
                    "genotype",
                    "{{Genotype\n|magnitude=1\n|repute=Good\n"
                    "|summary=Synthetic food panel annotation\n}}",
                ))
            connection.executemany(
                "INSERT INTO pages (title, category, content) VALUES (?, ?, ?)", rows
            )
            connection.commit()
        finally:
            connection.close()
        return database

    def test_synthetic_panel_parses_and_reaches_food_topics_on_a_synthetic_db(self):
        # AUD-14/M1 (deterministic in CI) + AUD-08 threshold rationale:
        # against the real snapshot this fixture now yields 21 findings and
        # 14 matched topics, because the strict AUD-08 rule removed the
        # complemented-fallback rescue for known orientations (verified:
        # fallbackCalls 9 -> 0, findings 30 -> 21). The synthetic DB above
        # supplies the oriented/direct genotype page for every panel call,
        # which restores the original >= 15 topic intent without weakening
        # AUD-08: no fallback is used here (asserted below), and rejection
        # of known-orientation fallbacks remains pinned by
        # test_parsers.OrientationFallbackTests.
        fixture = ROOT / "tests" / "fixtures" / "food-panel.txt"
        calls, counts = server.parse_raw_calls(fixture)
        self.assertGreaterEqual(len(calls), 25)
        data = json.loads(FOOD_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as directory:
            database = self.synthetic_panel_database(calls, data, directory)
            original_database = server.DATABASE
            server.DATABASE = database
            try:
                result = server.analyze_calls(calls, counts)
            finally:
                server.DATABASE = original_database
        self.assertGreaterEqual(len(result["findings"]), 20)
        self.assertEqual(result["summary"]["fallbackCalls"], 0)
        self.assertGreaterEqual(self.matched_topic_count(result["findings"], data), 15)

    def test_synthetic_panel_reaches_food_topics_in_the_real_snapshot_when_present(self):
        # Real-snapshot counterpart: expected topic count is >= 14, not the
        # pre-AUD-08 >= 15, for the strict-fallback reason documented above
        # (9 complemented-fallback calls dropped; fallbackCalls now 0).
        if not require_real_snapshot(self):
            return
        fixture = ROOT / "tests" / "fixtures" / "food-panel.txt"
        calls, counts = server.parse_raw_calls(fixture)
        self.assertGreaterEqual(len(calls), 25)
        result = server.analyze_calls(calls, counts)
        self.assertGreaterEqual(len(result["findings"]), 20)
        self.assertEqual(result["summary"]["fallbackCalls"], 0)
        data = json.loads(FOOD_PATH.read_text(encoding="utf-8"))
        self.assertGreaterEqual(self.matched_topic_count(result["findings"], data), 14)


class FoodStaticAssetTests(unittest.TestCase):
    def test_food_assets_are_served(self):
        self.assertIn("food.js", server.STATIC_FILES)
        self.assertIn("food.css", server.STATIC_FILES)
        self.assertIn("data/food.json", server.STATIC_FILES)

    def test_shell_loads_food_view_and_assets(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="foodView"', page)
        self.assertIn('id="navFood"', page)
        self.assertIn('href="#alimentation"', page)
        self.assertIn('href="food.css"', page)
        self.assertIn('src="food.js"', page)
        self.assertLess(page.index('src="app.js"'), page.index('src="food.js"'))

    def test_router_and_language_bridge_include_food(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        language = (ROOT / "language.js").read_text(encoding="utf-8")
        self.assertIn("food: {root: '#foodView'", app)
        self.assertIn("location.hash === '#alimentation'", app)
        self.assertIn("'#navFood'", language)
        self.assertIn("#foodView", language)

    def test_food_script_uses_profile_bridge_and_local_catalog(self):
        script = (ROOT / "food.js").read_text(encoding="utf-8")
        self.assertIn("window.getHelixProfile", script)
        self.assertIn("helix-view-changed", script)
        self.assertIn("helix-profile-updated", script)
        self.assertIn("data/food.json", script)
        self.assertIn("escapeHtml", script)
        self.assertNotIn("localStorage", script)
        self.assertNotIn("sessionStorage", script)

    def test_food_dark_and_print_overrides_stay_in_the_theme_layer(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        theme = (ROOT / "theme.css").read_text(encoding="utf-8")
        self.assertLess(page.index('href="food.css"'), page.index('href="theme.css"'))
        self.assertIn('html[data-theme="dark"] .food-card', theme)
        self.assertIn('html[data-theme="dark"] .food-hero', theme)
        self.assertIn('html[data-theme="dark"] .food-hero :is', theme)
        print_block = theme[theme.index("/* Printing always uses the light palette. */"):]
        self.assertIn('html[data-theme="dark"] .food-hero {', print_block)


if __name__ == "__main__":
    unittest.main()
