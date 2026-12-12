"""Consolidated regression locks for the 2026-12-11 audit (Phase A fixes).

Scope note: ``tests/test_parsers.py`` already carries the primary
behavioral tests for most Phase A server fixes (retention on analyze,
quotas, reserved filenames, PLINK exact-size, 5-column multi-base,
known-orientation fallback rejection, per-marker ranking, read-only
SQLite, ZIP actual-bytes cap -- AUD-37/AUD-38 included). The tests here
are complementary pins in the locations Phase B assigned: exact-count
pins (AUD-53/54), distinct-input/boundary complements for those server
fixes, frontend static locks, and a CI-workflow contents guard. They
deliberately use different inputs/boundaries where ``test_parsers``
already covers the canonical case.
"""

from __future__ import annotations

import http.client
import io
import json
import re
import sqlite3
import tempfile
import threading
import time
import unittest
import zipfile
from collections import Counter
from pathlib import Path

import server


ROOT = Path(__file__).resolve().parents[1]
MAGIC = b"\x6c\x1b\x01"


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# AUD-53 / AUD-54: exact counts and panel completeness (04-I1 / 04-I2)
# ---------------------------------------------------------------------------

class ExactCountPinTests(unittest.TestCase):
    def test_origins_panel_exact_counts_are_pinned(self) -> None:
        # AUD-53: AGENTS.md claims 168 markers / 5 regions / 26 populations;
        # pin them exactly instead of the loose >=160 / >=150 bounds.
        data = json.loads(read("data/origins.json"))
        self.assertEqual(data["panelSize"], 168)
        self.assertEqual(len(data["markers"]), 168)
        self.assertEqual(data["excluded"], [])
        self.assertEqual({r["key"] for r in data["regions"]},
                         {"AFR", "AMR", "EAS", "EUR", "SAS"})
        self.assertEqual(len(data["populations"]), 26)
        palindromic = [
            m for m in data["markers"] if set(m["alleles"]) in ({"A", "T"}, {"C", "G"})
        ]
        self.assertEqual(len(palindromic), 4)

    def test_origins_marker_frequency_completeness_is_pinned(self) -> None:
        # AUD-54/I2: by design the builder skips missing per-population
        # sources, so exactly one marker carries 23/26 frequencies and the
        # per-population marker counts are 167 (x3) / 168 (x23). Pin that
        # accepted minimum explicitly so silent panel thinning fails here.
        data = json.loads(read("data/origins.json"))
        completeness = Counter(len(m["populationFrequencies"]) for m in data["markers"])
        self.assertEqual(completeness, {26: 167, 23: 1})
        per_population = Counter(p["markers"] for p in data["populations"])
        self.assertEqual(per_population, {168: 23, 167: 3})

    def test_demo_payload_exact_counts_are_pinned(self) -> None:
        # AUD-53 (demo part): AGENTS.md claims a 600,000-marker synthetic
        # payload; pin findings and input-marker counts exactly.
        payload = json.loads(read("data/demo-profile.json"))
        self.assertEqual(len(payload["findings"]), 384)
        self.assertEqual(payload["report"]["summary"]["inputMarkers"], 600000)
        self.assertEqual(payload["report"]["summary"]["matchedGenotypes"], 384)


# ---------------------------------------------------------------------------
# Backend complements (distinct inputs/boundaries vs test_parsers)
# ---------------------------------------------------------------------------

class BackendRegressionTests(unittest.TestCase):
    def test_safe_filename_neutralizes_every_reserved_basename(self) -> None:
        # AUD-17 complement: test_parsers samples representative names; here
        # the whole reserved set (all COM/LPT numbers, both cases) is pinned.
        for basename in sorted(server.WINDOWS_RESERVED_BASENAMES):
            for candidate in (basename, basename.lower() + ".txt", basename + ".dat"):
                with self.subTest(name=candidate):
                    result = server.safe_filename(candidate)
                    self.assertTrue(result.startswith("_"), result)
                    stem = result.split(".", 1)[0].strip().upper()
                    self.assertNotIn(stem, server.WINDOWS_RESERVED_BASENAMES)

    def test_plink_exact_bed_size_rejects_an_oversized_bed_at_parse_time(self) -> None:
        # AUD-19 complement: test_parsers pins a truncated BED; an oversized
        # BED (correct size + 1) must also be rejected at parse time, and
        # the exact-size control must parse.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = {".fam": root / "s.fam", ".bim": root / "s.bim", ".bed": root / "s.bed"}
            paths[".fam"].write_text("0 SYN 0 0 0 -9\n", encoding="utf-8")
            paths[".bim"].write_text("1 rs3000001 0 100 A G\n", encoding="utf-8")
            dataset = {"sampleCount": 1, "paths": paths}
            paths[".bed"].write_bytes(MAGIC + b"\x00")
            calls, _counts = server.parse_plink_calls(dataset, 0)
            self.assertEqual(calls, {"rs3000001": ("A", "A")})
            paths[".bed"].write_bytes(MAGIC + b"\x00\x00")
            with self.assertRaises(ValueError):
                server.parse_plink_calls(dataset, 0)

    def test_five_column_multibase_space_separated_rows_are_unsupported(self) -> None:
        # AUD-09 complement: space-separated (not TSV/CSV) 5-column rows with
        # a multi-base or indel first allele are unsupported, never calls.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text(
                "rs2000001 1 100 CT A\n"
                "rs2000002 1 200 DEL A\n"
                "rs2000003 1 300 A G\n",
                encoding="utf-8",
            )
            calls, counts = server.parse_raw_calls(path)
            self.assertEqual(calls, {"rs2000003": ("A", "G")})
            self.assertEqual(counts["unsupportedMarkers"], 2)
            self.assertEqual(counts["missingCalls"], 0)

    def test_known_orientation_uses_its_direct_page_without_fallback(self) -> None:
        # AUD-08 positive control (complement of the rejection tests in
        # test_parsers): with a known orientation AND its oriented page
        # present, lookup succeeds directly -- no fallback involved.
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "snpedia.sqlite"
            connection = sqlite3.connect(database)
            connection.execute(
                "CREATE TABLE pages (title TEXT PRIMARY KEY, category TEXT, content TEXT, scraped_at TEXT)"
            )
            connection.executemany(
                "INSERT INTO pages (title, category, content) VALUES (?, ?, ?)",
                [
                    ("Rs7000001", "snp",
                     "{{Rsnum\n|Gene=SYN\n|Orientation=minus\n|StabilizedOrientation=minus\n}}"),
                    ("Rs7000001(T;T)", "genotype",
                     "{{Genotype\n|magnitude=2\n|repute=Good\n|summary=oriented page\n}}"),
                    ("Rs7000002", "snp",
                     "{{Rsnum\n|Gene=SYN\n|Orientation=plus\n|StabilizedOrientation=plus\n}}"),
                    ("Rs7000002(C;C)", "genotype",
                     "{{Genotype\n|magnitude=1\n|repute=Good\n|summary=direct page\n}}"),
                ],
            )
            connection.commit()
            connection.close()
            original = server.DATABASE
            server.DATABASE = database
            try:
                result = server.analyze_calls(
                    {"rs7000001": ("A", "A"), "rs7000002": ("C", "C")},
                    {"inputMarkers": 2, "missingCalls": 0, "conflictingDuplicates": 0},
                )
            finally:
                server.DATABASE = original
        by_rsid = {f["rsid"]: f for f in result["findings"]}
        self.assertEqual(by_rsid["rs7000001"]["genotype"], "T;T")
        self.assertEqual(by_rsid["rs7000001"]["strandMatch"], "complemented")
        self.assertEqual(by_rsid["rs7000002"]["genotype"], "C;C")
        self.assertEqual(by_rsid["rs7000002"]["strandMatch"], "direct")
        self.assertEqual(result["summary"]["fallbackCalls"], 0)

    def test_nearest_ranking_mean_and_coverage_gate(self) -> None:
        # AUD-26 complement: panel order reversed vs test_parsers, plus a
        # perfect-but-sparse population that must be excluded by the >=50%
        # coverage gate despite its per-marker mean being best (0.0).
        def observation(freqs):
            return {"dosage": 0, "marker": {"populationFrequencies": freqs}}

        observations = [
            observation({"FULL": 0.39, "HALF": 0.53, "TINY": 0.0}),
            observation({"FULL": 0.39, "HALF": 0.53}),
            observation({"FULL": 0.39}),
            observation({"FULL": 0.39}),
        ]
        panel = {"populations": [
            {"key": "TINY", "name": "Tiny coverage", "super": "A"},
            {"key": "HALF", "name": "Half coverage", "super": "A"},
            {"key": "FULL", "name": "Full coverage", "super": "A"},
        ]}
        ranked = server.nearest_populations(observations, panel, "A", bootstrap=0)
        self.assertEqual([i["key"] for i in ranked], ["FULL", "HALF"])
        self.assertEqual(ranked[1]["markers"], 2)
        self.assertLess(ranked[1]["relative"], 1.0)

    def test_readonly_analysis_leaves_the_snapshot_byte_identical(self) -> None:
        # AUD-48 complement: beyond the mode=ro source lock, analysis must
        # not modify the snapshot file or create journal/WAL sidecars.
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "snpedia.sqlite"
            connection = sqlite3.connect(database)
            connection.execute(
                "CREATE TABLE pages (title TEXT PRIMARY KEY, category TEXT, content TEXT, scraped_at TEXT)"
            )
            connection.executemany(
                "INSERT INTO pages (title, category, content) VALUES (?, ?, ?)",
                [
                    ("Rs8000001", "snp", "{{Rsnum\n|Gene=SYN\n}}"),
                    ("Rs8000001(A;A)", "genotype",
                     "{{Genotype\n|magnitude=1\n|summary=synthetic\n}}"),
                ],
            )
            connection.commit()
            connection.close()
            before_bytes = database.read_bytes()
            before_listing = sorted(p.name for p in Path(directory).iterdir())
            original = server.DATABASE
            server.DATABASE = database
            try:
                result = server.analyze_calls(
                    {"rs8000001": ("A", "A")},
                    {"inputMarkers": 1, "missingCalls": 0, "conflictingDuplicates": 0},
                )
            finally:
                server.DATABASE = original
            self.assertEqual(len(result["findings"]), 1)
            self.assertEqual(database.read_bytes(), before_bytes)
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), before_listing)

    def test_zip_per_file_cap_boundary_on_actual_bytes(self) -> None:
        # AUD-22 complement: exactly-at-cap succeeds under the shared budget;
        # one byte over fails before any byte is written or budgeted.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for content, should_pass in ((b"0123", True), (b"01234", False)):
                with self.subTest(size=len(content)):
                    archive_path = root / f"member-{len(content)}.zip"
                    with zipfile.ZipFile(archive_path, "w") as archive:
                        archive.writestr("one.txt", content)
                    destination = root / f"out-{len(content)}.txt"
                    budget = [1000]
                    with zipfile.ZipFile(archive_path) as archive:
                        item = archive.infolist()[0]
                        if should_pass:
                            server.extract_zip_member(
                                archive, item, destination, budget, per_file_limit=4
                            )
                            self.assertEqual(destination.read_bytes(), content)
                            self.assertEqual(budget, [1000 - len(content)])
                        else:
                            with self.assertRaises(ValueError):
                                server.extract_zip_member(
                                    archive, item, destination, budget, per_file_limit=4
                                )
                            self.assertEqual(destination.stat().st_size, 0)
                            self.assertEqual(budget, [1000])


# ---------------------------------------------------------------------------
# Handler-level complements: retention-on-analyze (AUD-02) and quotas (AUD-05)
# ---------------------------------------------------------------------------

class HandlerRegressionTests(unittest.TestCase):
    """Ephemeral loopback handler checks with SESSION_DIR in a temp dir."""

    def setUp(self) -> None:
        self.original_dir = server.SESSION_DIR
        self.original_sessions = dict(server.SESSIONS)
        self.original_last_prune = server._last_prune
        self.original_max_sessions = server.MAX_SESSIONS
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        server.SESSION_DIR = Path(self.tmp.name) / "sessions"
        server.SESSION_DIR.mkdir()
        server.SESSIONS.clear()
        # Sweep not due: only the per-session age check in analyze can act.
        server._last_prune = time.time()
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        server.SESSION_DIR = self.original_dir
        server.SESSIONS.clear()
        server.SESSIONS.update(self.original_sessions)
        server._last_prune = self.original_last_prune
        server.MAX_SESSIONS = self.original_max_sessions

    def request(self, method, path, body=b"", headers=None):
        all_headers = {"Host": f"127.0.0.1:{self.port}"}
        if headers:
            all_headers.update(headers)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body=body, headers=all_headers)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def post_headers(self):
        return {
            "Origin": f"http://127.0.0.1:{self.port}",
            server.CSRF_HEADER: "1",
            "Content-Type": "application/json",
        }

    def test_analyze_retention_expires_stale_but_keeps_fresh_session(self) -> None:
        stale_dir = server.SESSION_DIR / "regression-stale"
        stale_dir.mkdir()
        server.SESSIONS["regression-stale"] = {
            "directory": stale_dir, "createdAt": time.time() - 30 * 24 * 60 * 60,
            "datasets": [],
        }
        fresh_dir = server.SESSION_DIR / "regression-fresh"
        fresh_dir.mkdir()
        server.SESSIONS["regression-fresh"] = {
            "directory": fresh_dir, "createdAt": time.time(), "datasets": [],
        }
        body = json.dumps(
            {"sessionId": "regression-stale", "datasetId": "raw-1", "sampleIndex": 0}
        ).encode()
        status, _ = self.request("POST", "/api/analyze", body, headers=self.post_headers())
        self.assertEqual(status, 404)
        self.assertNotIn("regression-stale", server.SESSIONS)
        self.assertFalse(stale_dir.exists())
        # The fresh session survives the same analyze-triggered check.
        self.assertIn("regression-fresh", server.SESSIONS)
        self.assertTrue(fresh_dir.exists())

    def test_import_quota_boundary_rejects_without_new_directory(self) -> None:
        server.MAX_SESSIONS = 1
        existing = server.SESSION_DIR / "already-there"
        existing.mkdir()
        server.SESSIONS["already-there"] = {"directory": existing, "datasets": []}
        before = set(server.SESSION_DIR.iterdir())
        status, body = self.request(
            "POST", "/api/import?filename=synthetic.txt", b"rs1 1 100 AA\n",
            headers=self.post_headers(),
        )
        self.assertEqual(status, 429)
        self.assertIn(b"Too many", body)
        self.assertEqual(set(server.SESSION_DIR.iterdir()), before)


# ---------------------------------------------------------------------------
# Frontend static locks (Phase A fixes)
# ---------------------------------------------------------------------------

class FrontendStaticRegressionTests(unittest.TestCase):
    def test_bookmark_is_a_focusable_sibling_button(self) -> None:
        # AUD-12: a real <button aria-pressed> sibling of the row opener,
        # never a <span> nested inside the row button; focus is restored.
        app = read("app.js")
        self.assertIn('<button type="button" class="bookmark ', app)
        self.assertIn('aria-pressed="${f.saved?', app)
        self.assertIn('</button><button type="button" class="bookmark', app)
        self.assertNotIn('<span class="bookmark', app)
        self.assertIn("restored?.focus()", app)

    def test_sort_button_exposes_direction_to_assistive_tech(self) -> None:
        # AUD-36: static markup carries pressed state + label + glyph span;
        # render() updates all three from the direction flag (EN/FR label).
        page = read("index.html")
        self.assertIn('id="sort" aria-pressed="true"', page)
        self.assertIn('aria-label="Sort by magnitude, descending"', page)
        self.assertIn('class="sort-glyph" aria-hidden="true">↓', page)
        app = read("app.js")
        self.assertIn("sortButton.setAttribute('aria-pressed', String(descending))", app)
        self.assertIn("t('Sort by magnitude, descending','Trier par magnitude, décroissant')", app)
        self.assertIn("t('Sort by magnitude, ascending','Trier par magnitude, croissant')", app)
        self.assertIn("glyph.textContent = descending ? '↓' : '↑'", app)

    def test_skip_link_and_hash_guard_cooperate(self) -> None:
        # AUD-34: skip link targets the focusable main region, and the
        # router treats '#mainContent' as "stay on the current view".
        page = read("index.html")
        self.assertIn('<a class="skip-link" href="#mainContent">', page)
        self.assertIn('<main class="app" id="mainContent" tabindex="-1">', page)
        app = read("app.js")
        self.assertIn(
            "if (location.hash === '#mainContent') return window.helixActiveView || 'overview';",
            app,
        )

    def test_helix_safe_href_exists_and_is_applied_at_catalog_sinks(self) -> None:
        # AUD-33: https/fragment/relative only; everything else degrades
        # to '#'. Applied (with escapeHtml) in food, metabolism, summary.
        app = read("app.js")
        self.assertIn("function helixSafeHref(value)", app)
        self.assertIn("window.helixSafeHref=helixSafeHref;", app)
        self.assertIn("scheme[1].toLowerCase()==='https'?raw:'#'", app)
        self.assertIn("raw.startsWith('//')", app)
        sinks = {
            "food.js": ["helixSafeHref(source.url)", "helixSafeHref(topic.related.href)"],
            "metabolism.js": [
                "helixSafeHref(source.url)", "helixSafeHref(source.source)",
                "helixSafeHref(claim.source)",
            ],
            "summary.js": ["helixSafeHref(hash)"],
        }
        for name, needles in sinks.items():
            source = read(name)
            for needle in needles:
                with self.subTest(file=name, needle=needle):
                    self.assertIn(f"escapeHtml({needle})", source)

    def test_upload_filename_travels_in_a_header_not_the_url(self) -> None:
        # AUD-21: app.js posts to bare /api/import and sends the
        # (percent-encoded) name via X-Helix-Filename.
        app = read("app.js")
        self.assertIn("request.open('POST','/api/import')", app)
        self.assertIn(
            "request.setRequestHeader('X-Helix-Filename',encodeURIComponent(file.name||'dna-upload'))",
            app,
        )
        self.assertNotIn("/api/import?filename=", app)

    def test_ambiguous_findings_withhold_the_snpedia_quote(self) -> None:
        # AUD-07: ambiguous variants render the withhold notice (EN+FR)
        # instead of either page's summary; the scope text stays visible.
        app = read("app.js")
        segment = app[app.index("function helixSnpediaNote"):app.index("function findingPlain")]
        self.assertIn("variant?.ambiguous", segment)
        self.assertIn("SNPedia text is not quoted here pending strand verification", segment)
        self.assertIn("le texte SNPedia n’est donc pas affiché ici", segment)
        self.assertIn('? `<span class="snpedia-note-ambiguous">', segment)
        self.assertIn(': `<span lang="en">${escapeHtml(summary)}</span>`', segment)
        self.assertIn('class="snpedia-note-scope"', segment)
        self.assertNotIn('title="${escapeHtml(note)}"', segment)

    def test_food_totals_count_unique_rsids(self) -> None:
        # AUD-51: both the hero and the summary provider dedupe by rsID
        # (lower-cased) instead of summing per-topic variant counts.
        food = read("food.js")
        self.assertGreaterEqual(food.count("const variantIds = new Set()"), 2)
        self.assertGreaterEqual(
            food.count(
                "variantIds.add(variant.rsid ? String(variant.rsid).toLowerCase() : variant)"
            ),
            2,
        )
        self.assertGreaterEqual(food.count("const variantCount = variantIds.size"), 2)
        self.assertNotIn("variantCount += state.variantCount", food)
        self.assertIn("never double-counted", food)

    def test_contrast_tokens_for_settings_and_placeholders(self) -> None:
        # AUD-13: the failing light-mode colours are gone from the audited
        # selectors; the AA pass colour #52635d applies instead.
        styles = read("styles.css")
        self.assertIn(
            ".settings-copy,.settings-detail,.settings-theme-note{color:#52635d}", styles
        )
        self.assertIn(".search input::placeholder{color:#52635d}", styles)
        theme = read("theme.css")
        note_block = theme[theme.index(".settings-theme-note {"):][:200]
        self.assertIn("color: #52635d", note_block)
        self.assertNotIn("#899590", note_block)
        for name, selector in (
            ("metabolism.css", ".metabolism-search input::placeholder"),
            ("food.css", ".food-search input::placeholder"),
        ):
            with self.subTest(file=name):
                source = read(name)
                block = source[source.index(selector):][:120]
                self.assertIn("color: #52635d", block)

    def test_print_resets_cover_metabolism_and_origins(self) -> None:
        # AUD-11 (concise pin here; exhaustive selectors in test_theme_static).
        theme = read("theme.css")
        block = theme[theme.index("/* Printing always uses the light palette. */"):]
        for selector in (
            ".metabolism-card", ".metabolism-hero", ".origins-card",
            ".origins-hero", ".origins-map-land path",
        ):
            self.assertIn(selector, block, selector)

    def test_language_copy_table_has_en_fr_parity(self) -> None:
        # AUD-32: every copy-table entry in language.js carries a selector
        # plus non-empty EN and FR strings (an optional 4th mode is fine).
        language = read("language.js")
        copy_block = language[language.index("const copy = ["):language.index("];")]
        entries = [
            line.strip() for line in copy_block.splitlines() if line.strip().startswith("['")
        ]
        self.assertGreaterEqual(len(entries), 100)
        quoted = re.compile(r"'(?:\\.|[^'\\])*'")
        for entry in entries:
            with self.subTest(entry=entry[:60]):
                strings = quoted.findall(entry)
                self.assertGreaterEqual(len(strings), 3, entry)
                for value in strings[:3]:
                    self.assertTrue(value[1:-1].strip(), entry)
        # New Phase A keys specifically: skip link and settings close.
        self.assertIn("['.skip-link', 'Skip to main content', 'Aller au contenu principal']", language)
        self.assertIn(
            "['#closeSettings', 'Close settings', 'Fermer les paramètres', 'aria-label']",
            language,
        )


# ---------------------------------------------------------------------------
# CI workflow contents guard (04: no test previously asserted ci.yml)
# ---------------------------------------------------------------------------

class CiWorkflowTests(unittest.TestCase):
    def test_ci_workflow_pins_the_full_syntax_and_test_steps(self) -> None:
        ci = read(".github/workflows/ci.yml")
        self.assertIn('python-version: "3.12"', ci)
        self.assertIn('node-version: "22"', ci)
        self.assertIn("contents: read", ci)
        self.assertIn("python -m py_compile server.py", ci)
        for script in (
            "scripts/build_gene_reference.py", "scripts/build_origins.py",
            "scripts/build_world_map.py", "scripts/build_medications.py",
            "scripts/collect_medication_labels.py", "scripts/medication_label_facts.py",
            "scripts/extract_plink_profiles.py", "scripts/build_demo_profile.py",
        ):
            self.assertIn(script, ci, script)
        self.assertIn("python -m unittest discover -s tests -v", ci)
        for js in (
            "app.js", "demo.js", "language.js", "theme.js", "metabolism.js",
            "food.js", "origins.js", "summary.js", "worldmap.js",
        ):
            self.assertIn(f"node --check {js}", ci, js)


if __name__ == "__main__":
    unittest.main()
