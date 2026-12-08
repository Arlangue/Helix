from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import unicodedata
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import server  # noqa: E402


class RawTextTests(unittest.TestCase):
    def test_four_column_23andme_format(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text(
                "# rsid chromosome position genotype\n"
                "rs1801133 1 11796321 CT\n"
                "rs1042522 17 7579472 GG\n",
                encoding="utf-8",
            )
            calls, counts = server.parse_raw_calls(path)
            self.assertEqual(calls["rs1801133"], ("C", "T"))
            self.assertEqual(calls["rs1042522"], ("G", "G"))
            self.assertEqual(counts["inputRows"], 2)
            self.assertEqual(counts["missingCalls"], 0)

    def test_five_column_ancestrydna_format(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text(
                "#AncestryDNA raw data download\n"
                "rsid\tchromosome\tposition\tallele1\tallele2\n"
                "rs1042522\t17\t7579472\tC\tC\n"
                "rs2066845\t16\t50756540\tC\tG\n",
                encoding="utf-8",
            )
            calls, counts = server.parse_raw_calls(path)
            self.assertEqual(calls["rs1042522"], ("C", "C"))
            self.assertEqual(calls["rs2066845"], ("C", "G"))
            self.assertEqual(counts["inputRows"], 2)
            self.assertEqual(server.raw_text_dataset(path, "raw-1")["markerCount"], 2)

    def test_csv_format(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.csv"
            path.write_text(
                "rsid,chromosome,position,allele1,allele2\n"
                "rs1042522,17,7579472,C,C\n",
                encoding="utf-8",
            )
            calls, _ = server.parse_raw_calls(path)
            self.assertEqual(calls["rs1042522"], ("C", "C"))

    def test_zero_usable_calls_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text("this is not a DNA file\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                server.raw_text_dataset(path, "raw-1")

    def test_missing_genotype_is_counted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text("rs1042522 17 7579472 --\n", encoding="utf-8")
            calls, counts = server.parse_raw_calls(path)
            self.assertFalse(calls)
            self.assertEqual(counts["missingCalls"], 1)

    def test_unsupported_genotype_is_not_a_missing_call(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text(
                "rs1042522 17 7579472 A\n"
                "rs2066845 16 50756540 ACGT\n"
                "rs6311 13 47471478 II\n",
                encoding="utf-8",
            )
            calls, counts = server.parse_raw_calls(path)
            self.assertFalse(calls)
            self.assertEqual(counts["missingCalls"], 0)
            self.assertEqual(counts["unsupportedMarkers"], 3)


class PlinkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def write_set(self, bim: str, bed: bytes, fam: str = "0 sample 0 0 0 -9\n") -> dict:
        paths = {
            ".fam": self.root / "test.fam",
            ".bim": self.root / "test.bim",
            ".bed": self.root / "test.bed",
        }
        paths[".fam"].write_text(fam, encoding="utf-8")
        paths[".bim"].write_text(bim, encoding="utf-8")
        paths[".bed"].write_bytes(bed)
        return paths

    def test_valid_set_and_parsing(self) -> None:
        paths = self.write_set(
            "17 rs1042522 0 7579472 G C\n",
            b"\x6c\x1b\x01\x03",
        )
        samples = server.parse_fam(paths[".fam"])
        self.assertEqual(server.validate_plink_set(paths, samples), 1)
        calls, counts = server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)
        self.assertEqual(calls["rs1042522"], ("C", "C"))
        self.assertEqual(counts["conflictingDuplicates"], 0)

    def test_bim_header_is_rejected(self) -> None:
        paths = self.write_set(
            "CHR SNP CM BP A1 A2\n"
            "17 rs1042522 0 7579472 G C\n",
            b"\x6c\x1b\x01\x03\x03",
        )
        samples = server.parse_fam(paths[".fam"])
        with self.assertRaises(ValueError):
            server.validate_plink_set(paths, samples)

    def test_truncated_bed_is_rejected(self) -> None:
        paths = self.write_set(
            "17 rs1042522 0 7579472 G C\n"
            "17 rs2066845 0 50756540 C G\n",
            b"\x6c\x1b\x01\x03",
        )
        samples = server.parse_fam(paths[".fam"])
        with self.assertRaises(ValueError):
            server.validate_plink_set(paths, samples)

    def test_conflicting_duplicate_is_counted(self) -> None:
        paths = self.write_set(
            "17 rs1042522 0 7579472 G C\n"
            "17 rs1042522 0 7579472 G C\n",
            b"\x6c\x1b\x01\x03\x00",
        )
        _, counts = server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)
        self.assertEqual(counts["conflictingDuplicates"], 1)

    def test_unsupported_indel_marker_is_counted_separately(self) -> None:
        paths = self.write_set(
            "17 rs1042522 0 7579472 A I\n",
            b"\x6c\x1b\x01\x00",
        )
        _, counts = server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)
        self.assertEqual(counts["missingCalls"], 0)
        self.assertEqual(counts["unsupportedMarkers"], 1)

    def test_no_call_is_counted_as_missing(self) -> None:
        paths = self.write_set(
            "17 rs1042522 0 7579472 A C\n",
            b"\x6c\x1b\x01\x01",
        )
        _, counts = server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)
        self.assertEqual(counts["missingCalls"], 1)
        self.assertEqual(counts["unsupportedMarkers"], 0)

    def test_zero_usable_calls_are_rejected_for_analysis(self) -> None:
        paths = self.write_set(
            "17 rs1042522 0 7579472 A C\n",
            b"\x6c\x1b\x01\x01",
        )
        with self.assertRaises(ValueError):
            server.parse_dataset_calls(
                {"format": "PLINK binary", "sampleCount": 1, "paths": paths}, 0
            )


class OrientationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "snpedia.sqlite"
        connection = sqlite3.connect(self.database)
        connection.execute(
            "CREATE TABLE pages (title TEXT PRIMARY KEY, category TEXT, content TEXT, scraped_at TEXT)"
        )
        connection.executemany(
            "INSERT INTO pages (title, category, content) VALUES (?, ?, ?)",
            [
                (
                    "Rs1042522",
                    "snp",
                    "{{Rsnum\n|rsid=1042522\n|Gene=TP53\n|Chromosome=17\n|position=7676154\n"
                    "|Orientation=minus\n|StabilizedOrientation=minus\n}}",
                ),
                (
                    "Rs1042522(C;C)",
                    "genotype",
                    "{{Genotype\n|rsid=1042522\n|allele1=C\n|allele2=C\n|magnitude=3\n"
                    "|repute=Good\n|summary=more effective\n}}",
                ),
                (
                    "Rs1042522(G;G)",
                    "genotype",
                    "{{Genotype\n|rsid=1042522\n|allele1=G\n|allele2=G\n|magnitude=2\n"
                    "|repute=Bad\n|summary=less effective\n}}",
                ),
            ],
        )
        connection.commit()
        connection.close()
        self.original_database = server.DATABASE
        server.DATABASE = self.database

    def tearDown(self) -> None:
        server.DATABASE = self.original_database

    def test_minus_orientation_is_complemented(self) -> None:
        result = server.analyze_calls(
            {"rs1042522": ("C", "C")},
            {"inputMarkers": 1, "missingCalls": 0, "conflictingDuplicates": 0},
            input_forward=True,
        )
        finding = result["findings"][0]
        self.assertEqual(finding["inputGenotype"], "C;C")
        self.assertEqual(finding["genotype"], "G;G")
        self.assertEqual(finding["strandMatch"], "complemented")
        self.assertTrue(finding["ambiguous"])
        self.assertEqual(result["summary"]["ambiguousOrientation"], 1)


class MetabolismDataTests(unittest.TestCase):
    def normalize(self, value: str) -> str:
        normalized = unicodedata.normalize("NFD", value)
        return "".join(char for char in normalized if unicodedata.category(char) != "Mn").lower()

    def test_english_labels_cover_catalog(self) -> None:
        data = json.loads((ROOT / "data" / "metabolism.json").read_text(encoding="utf-8"))
        substances = {association[1] for gene in data["genes"].values() for association in gene["associations"]}
        roles = {gene["role"] for gene in data["genes"].values()}
        self.assertEqual({self.normalize(value) for value in substances}, set(data["en"]["substances"]))
        self.assertEqual({self.normalize(value) for value in roles}, set(data["en"]["roles"]))
        self.assertEqual(set(data["sources"]), set(data["en"]["sources"]))

    def test_every_association_links_to_a_declared_https_source(self) -> None:
        data = json.loads((ROOT / "data" / "metabolism.json").read_text(encoding="utf-8"))
        for symbol, gene in data["genes"].items():
            for association in gene["associations"]:
                with self.subTest(gene=symbol, substance=association[1]):
                    self.assertIn(len(association), (4, 5))
                    self.assertIn(association[0], {"medicament", "psychoactif"})
                    self.assertIn(association[2], {"clinique", "humain", "laboratoire", "voie"})
                    self.assertIn(association[3], data["sources"])
                    self.assertTrue(data["sources"][association[3]]["url"].startswith("https://"))

    def test_every_substance_has_bilingual_plain_words(self) -> None:
        data = json.loads((ROOT / "data" / "metabolism.json").read_text(encoding="utf-8"))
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

    def test_psychoactive_catalog_covers_key_metabolism_genes(self) -> None:
        data = json.loads((ROOT / "data" / "metabolism.json").read_text(encoding="utf-8"))
        entries = {
            (symbol, association[0], association[1])
            for symbol, gene in data["genes"].items()
            for association in gene["associations"]
        }
        expected = {
            ("CYP2D6", "psychoactif", "Amphétamine"),
            ("FMO3", "psychoactif", "Amphétamine"),
            ("CYP2D6", "psychoactif", "Méthamphétamine"),
            ("CYP2B6", "psychoactif", "MDA"),
            ("CYP2D6", "psychoactif", "MDA"),
            ("MAOA", "psychoactif", "DMT (diméthyltryptamine)"),
            ("CYP2D6", "psychoactif", "5-MeO-DMT"),
            ("CYP3A4", "psychoactif", "Dextrométhorphane"),
            ("CYP2B6", "psychoactif", "PCP"),
            ("MAOA", "psychoactif", "2C-B"),
            ("MAOB", "psychoactif", "2C-B"),
            ("CYP3A4", "psychoactif", "Mitragynine (kratom)"),
            ("CYP2C9", "psychoactif", "25I-NBOMe"),
            ("UGT1A10", "psychoactif", "Psilocine"),
            ("UGT2B7", "psychoactif", "Salvinorine A"),
            ("CES1", "psychoactif", "Cocaïne"),
            ("CES1", "psychoactif", "Héroïne"),
            ("ADH1B", "psychoactif", "Alcool (éthanol)"),
            ("CYP1A2", "psychoactif", "Caféine"),
            ("CYP2A6", "psychoactif", "Nicotine"),
            ("CYP2B6", "medicament", "Méthadone"),
            ("UGT1A1", "medicament", "Buprénorphine"),
        }
        self.assertTrue(expected <= entries)


class OriginsEstimatorTests(unittest.TestCase):
    panel = {
        "panel": "Synthetic panel",
        "panelSize": 4,
        "regions": [{"key": "A", "name": "Region A"}, {"key": "B", "name": "Region B"}],
        "populations": [
            {"key": "PA1", "name": "Pop A1", "super": "A"},
            {"key": "PA2", "name": "Pop A2", "super": "A"},
            {"key": "PB1", "name": "Pop B1", "super": "B"},
        ],
        "markers": [
            {"rsid": "rs1", "alleles": ["A", "G"], "frequencies": {"A": 0.95, "B": 0.05},
             "populationFrequencies": {"PA1": 0.97, "PA2": 0.9, "PB1": 0.05}},
            {"rsid": "rs2", "alleles": ["C", "T"], "frequencies": {"A": 0.9, "B": 0.1},
             "populationFrequencies": {"PA1": 0.92, "PA2": 0.85, "PB1": 0.1}},
            {"rsid": "rs3", "alleles": ["A", "T"], "frequencies": {"A": 0.5, "B": 0.5}},
            {"rsid": "rs4", "alleles": ["C", "G"], "frequencies": {"A": 0.8, "B": 0.2}},
        ],
    }

    def test_estimate_favours_the_matching_region(self) -> None:
        result = server.estimate_origins({"rs1": ("A", "A"), "rs2": ("C", "C")}, self.panel)
        self.assertTrue(result["available"])
        self.assertEqual(result["topRegion"], "A")
        self.assertAlmostEqual(result["regions"][0]["probability"], 1.0, places=3)
        self.assertAlmostEqual(sum(item["probability"] for item in result["regions"]), 1.0, places=5)
        self.assertFalse(result["coverage"]["reliable"])
        self.assertEqual(result["coverage"]["minimum"], server.MIN_RELIABLE_ORIGINS_MARKERS)

    def test_opposite_genotypes_favour_the_other_region(self) -> None:
        result = server.estimate_origins({"rs1": ("G", "G"), "rs2": ("T", "T")}, self.panel)
        self.assertEqual(result["topRegion"], "B")

    def test_palindromic_markers_are_counted_and_skipped(self) -> None:
        result = server.estimate_origins({"rs3": ("A", "T"), "rs4": ("C", "G")}, self.panel)
        self.assertFalse(result["available"])
        self.assertEqual(result["coverage"]["palindromic"], 2)
        self.assertEqual(result["coverage"]["used"], 0)

    def test_missing_and_unmapped_calls_are_separated(self) -> None:
        result = server.estimate_origins({"rs1": ("C", "T")}, self.panel)
        self.assertEqual(result["coverage"]["missing"], 1)
        self.assertEqual(result["coverage"]["unmapped"], 1)
        self.assertFalse(result["available"])

    def test_empty_calls_return_an_unavailable_panel(self) -> None:
        result = server.estimate_origins({}, self.panel)
        self.assertFalse(result["available"])
        self.assertIsNone(result["topRegion"])
        self.assertEqual(result["coverage"]["panel"], 4)

    def test_bootstrap_interval_brackets_the_estimate(self) -> None:
        result = server.estimate_origins({"rs1": ("A", "A"), "rs2": ("C", "C")}, self.panel, bootstrap=16)
        top = result["regions"][0]
        self.assertLessEqual(top["low"], top["probability"] + 1e-9)
        self.assertGreaterEqual(top["high"], top["probability"] - 1e-9)
        self.assertEqual(result["bootstrap"]["resamples"], 16)

    def test_nearest_reference_is_limited_to_the_leading_group(self) -> None:
        result = server.estimate_origins({"rs1": ("A", "A"), "rs2": ("C", "C")}, self.panel, bootstrap=0)
        self.assertEqual(result["nearest"][0]["key"], "PA1")
        self.assertEqual(result["nearest"][0]["relative"], 1.0)
        self.assertTrue(all(item["super"] == "A" for item in result["nearest"]))

    def test_marker_rows_include_a_frequency_spread(self) -> None:
        result = server.estimate_origins({"rs1": ("A", "A")}, self.panel, bootstrap=0)
        row = next(item for item in result["markers"] if item["rsid"] == "rs1")
        self.assertAlmostEqual(row["spread"], 0.9, places=4)

    def test_bootstrap_reports_method_and_top_region_stability(self) -> None:
        result = server.estimate_origins({"rs1": ("A", "A"), "rs2": ("C", "C")}, self.panel, bootstrap=16)
        self.assertEqual(result["bootstrap"]["method"], "marker bootstrap")
        self.assertFalse(result["bootstrap"]["blockResampling"])
        self.assertGreaterEqual(result["stability"], 0.0)
        self.assertLessEqual(result["stability"], 1.0)

    def test_nearest_references_report_rank_stability(self) -> None:
        result = server.estimate_origins({"rs1": ("A", "A"), "rs2": ("C", "C")}, self.panel, bootstrap=16)
        for population in result["nearest"]:
            self.assertGreaterEqual(population["stability"], 0.0)
            self.assertLessEqual(population["stability"], 1.0)

    def test_insufficient_markers_skip_model_selection(self) -> None:
        result = server.estimate_origins({"rs1": ("A", "A"), "rs2": ("C", "C")}, self.panel, bootstrap=0)
        self.assertIsNone(result["components"])


class OriginsPanelTests(unittest.TestCase):
    def test_panel_has_five_regions_and_the_combined_marker_set(self) -> None:
        data = json.loads((ROOT / "data" / "origins.json").read_text(encoding="utf-8"))
        self.assertEqual([region["key"] for region in data["regions"]], ["AFR", "AMR", "EAS", "EUR", "SAS"])
        self.assertGreaterEqual(data["panelSize"], 160)
        self.assertGreaterEqual(len(data["markers"]), 150)
        self.assertEqual(len(data["populations"]), 26)
        self.assertTrue(data["citationUrl"].startswith("https://doi.org/"))
        self.assertTrue(data["frequencySource"])

    def test_every_marker_has_two_alleles_and_normalized_frequencies(self) -> None:
        data = json.loads((ROOT / "data" / "origins.json").read_text(encoding="utf-8"))
        keys = [region["key"] for region in data["regions"]]
        seen = set()
        for marker in data["markers"]:
            with self.subTest(marker=marker["rsid"]):
                self.assertRegex(marker["rsid"], r"^rs\d+$")
                self.assertNotIn(marker["rsid"], seen)
                seen.add(marker["rsid"])
                self.assertEqual(len(marker["alleles"]), 2)
                self.assertEqual(len(set(marker["alleles"])), 2)
                for key in keys:
                    frequency = marker["frequencies"][key]
                    self.assertIsInstance(frequency, (int, float))
                    self.assertGreaterEqual(frequency, 0.0)
                    self.assertLessEqual(frequency, 1.0)
                populations = marker["populationFrequencies"]
                self.assertGreaterEqual(len(populations), 5)
                for frequency in populations.values():
                    self.assertGreaterEqual(frequency, 0.0)
                    self.assertLessEqual(frequency, 1.0)

    def test_real_panel_estimates_majority_alleles(self) -> None:
        panel = server.load_origins_panel()
        self.assertIsNotNone(panel)
        for region in ("AFR", "EAS", "EUR"):
            with self.subTest(region=region):
                calls = {
                    marker["rsid"]: (marker["alleles"][0],) * 2
                    if marker["frequencies"][region] >= 0.5
                    else (marker["alleles"][1],) * 2
                    for marker in panel["markers"]
                }
                result = server.estimate_origins(calls, panel, bootstrap=0)
                self.assertTrue(result["available"])
                self.assertTrue(result["coverage"]["reliable"])
                self.assertEqual(result["topRegion"], region)
                self.assertGreaterEqual(result["coverage"]["used"], 150)
                self.assertTrue(all(item["super"] == region for item in result["nearest"]))

    def test_real_panel_bootstrap_intervals_bracket_the_estimate(self) -> None:
        panel = server.load_origins_panel()
        self.assertIsNotNone(panel)
        calls = {
            marker["rsid"]: (marker["alleles"][0],) * 2
            if marker["frequencies"]["EUR"] >= 0.5
            else (marker["alleles"][1],) * 2
            for marker in panel["markers"]
        }
        result = server.estimate_origins(calls, panel, bootstrap=8)
        for region in result["regions"]:
            self.assertLessEqual(region["low"], region["probability"] + 1e-9)
            self.assertGreaterEqual(region["high"], region["probability"] - 1e-9)
        self.assertEqual(result["bootstrap"]["method"], "chromosome-block bootstrap")
        self.assertTrue(result["bootstrap"]["blockResampling"])

    def test_real_panel_supports_a_single_component_for_a_pure_profile(self) -> None:
        panel = server.load_origins_panel()
        self.assertIsNotNone(panel)
        calls = {
            marker["rsid"]: (marker["alleles"][0],) * 2
            if marker["frequencies"]["EUR"] >= 0.5
            else (marker["alleles"][1],) * 2
            for marker in panel["markers"]
        }
        result = server.estimate_origins(calls, panel, bootstrap=0)
        self.assertIsNotNone(result["components"])
        self.assertEqual(result["components"]["selected"], 1)
        self.assertEqual(result["components"]["supported"], ["EUR"])

    def test_real_panel_supports_two_components_for_a_two_way_profile(self) -> None:
        panel = server.load_origins_panel()
        self.assertIsNotNone(panel)
        calls = {}
        for index, marker in enumerate(panel["markers"]):
            region = "EUR" if index % 2 == 0 else "AFR"
            allele = marker["alleles"][0] if marker["frequencies"][region] >= 0.5 else marker["alleles"][1]
            calls[marker["rsid"]] = (allele, allele)
        result = server.estimate_origins(calls, panel, bootstrap=0)
        self.assertIsNotNone(result["components"])
        self.assertEqual(result["components"]["selected"], 2)
        self.assertEqual(set(result["components"]["supported"]), {"AFR", "EUR"})

    def test_missing_panel_file_returns_none(self) -> None:
        self.assertIsNone(server.load_origins_panel(ROOT / "data" / "missing-origins.json"))


class WorldMapBuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        spec = importlib.util.spec_from_file_location(
            "build_world_map",
            ROOT / "scripts" / "build_world_map.py",
        )
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cls.module = module

    def test_region_assignment_follows_the_reference_groups(self) -> None:
        self.assertEqual(self.module.assign_region({"ADMIN": "India", "CONTINENT": "Asia"}), "SAS")
        self.assertEqual(self.module.assign_region({"ADMIN": "China", "CONTINENT": "Asia"}), "EAS")
        self.assertEqual(self.module.assign_region({"ADMIN": "France", "CONTINENT": "Europe"}), "EUR")
        self.assertEqual(self.module.assign_region({"ADMIN": "Nigeria", "CONTINENT": "Africa"}), "AFR")
        self.assertEqual(self.module.assign_region({"ADMIN": "Mexico", "CONTINENT": "North America"}), "AMR")
        self.assertEqual(self.module.assign_region({"ADMIN": "Russia", "CONTINENT": "Europe"}), "OTHER")

    def test_build_projects_a_polygon_into_the_africa_layer(self) -> None:
        feature = {
            "properties": {"ADMIN": "Nigeria", "CONTINENT": "Africa"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]],
            },
        }
        result = self.module.build([feature], tolerance=0.1, min_area=0)
        self.assertEqual(result["viewBox"], "0 0 720 296")
        self.assertIn("AFR", result["regions"])
        self.assertTrue(result["regions"]["AFR"].startswith("M"))


class StaticAssetTests(unittest.TestCase):
    def test_language_js_is_served(self) -> None:
        self.assertIn("language.js", server.STATIC_FILES)

    def test_theme_assets_are_served(self) -> None:
        self.assertIn("theme.js", server.STATIC_FILES)
        self.assertIn("theme.css", server.STATIC_FILES)
        source = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('src="theme.js"', source)
        self.assertIn('href="theme.css"', source)
        self.assertLess(source.index('href="styles.css"'), source.index('href="theme.css"'))

    def test_theme_preference_is_system_aware(self) -> None:
        source = (ROOT / "theme.js").read_text(encoding="utf-8")
        self.assertIn("helix-theme", source)
        self.assertIn("prefers-color-scheme", source)

    def test_origins_assets_are_served(self) -> None:
        self.assertIn("origins.js", server.STATIC_FILES)
        self.assertIn("origins.css", server.STATIC_FILES)
        self.assertIn("data/origins.json", server.STATIC_FILES)
        self.assertIn("worldmap.js", server.STATIC_FILES)

    def test_origins_low_coverage_is_flagged(self) -> None:
        script = (ROOT / "origins.js").read_text(encoding="utf-8")
        styles = (ROOT / "origins.css").read_text(encoding="utf-8")
        self.assertIn("coverage?.reliable === false", script)
        self.assertIn("origins-low-coverage", script)
        self.assertIn("LOW COVERAGE", script)
        self.assertIn(".origins-low-coverage", styles)

    def test_population_flag_assets_are_served(self) -> None:
        for code in server.FLAG_CODES:
            path = f"assets/population-flags/{code}.svg"
            with self.subTest(code=code):
                self.assertIn(path, server.FLAG_ASSETS)
                file = ROOT / path
                self.assertTrue(file.is_file())
                self.assertIn(b"<svg", file.read_bytes()[:400])

    def test_country_flag_assets_are_served(self) -> None:
        for code in ("fr", "us"):
            path = f"assets/flags/{code}.svg"
            with self.subTest(code=code):
                self.assertTrue(server.COUNTRY_FLAG_PATTERN.fullmatch(path))
                self.assertTrue((ROOT / path).is_file())

    def test_worldmap_asset_defines_every_reference_area(self) -> None:
        source = (ROOT / "worldmap.js").read_text(encoding="utf-8")
        self.assertIn("window.HELIX_WORLD_MAP", source)
        for key in ("AFR", "AMR", "EAS", "EUR", "SAS", "OTHER"):
            with self.subTest(region=key):
                self.assertIn(f'"{key}":', source)

    def test_index_loads_worldmap_before_origins(self) -> None:
        source = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertLess(source.index('src="worldmap.js"'), source.index('src="origins.js"'))

    def test_snpediadata_source_is_served(self) -> None:
        self.assertIn("data/SNPEDIA_DATA_SOURCE.txt", server.STATIC_FILES)

    def test_logo_asset_is_served(self) -> None:
        self.assertIn("assets/helix-logo.svg", server.STATIC_FILES)
        logo = ROOT / "assets" / "helix-logo.svg"
        self.assertTrue(logo.is_file())
        self.assertIn(b"<svg", logo.read_bytes()[:400])
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="assets/helix-logo.svg"', page)
        self.assertIn('class="brand-mark"', page)

    def test_clear_all_sessions_removes_directories(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            original = server.SESSION_DIR
            server.SESSION_DIR = Path(directory)
            try:
                (Path(directory) / "session-a").mkdir()
                (Path(directory) / "session-b").mkdir()
                server.clear_all_sessions()
                self.assertEqual(list(Path(directory).iterdir()), [])
            finally:
                server.SESSION_DIR = original


class PayloadTests(unittest.TestCase):
    def test_session_id_requires_a_string(self) -> None:
        self.assertEqual(server.session_id_from({"sessionId": "abc"}), "abc")
        for value in (None, [], {}, 1, True):
            with self.subTest(value=value):
                self.assertEqual(server.session_id_from({"sessionId": value}), "")
        for payload in (None, [], "x", 1):
            with self.subTest(payload=payload):
                self.assertEqual(server.session_id_from(payload), "")


class SecurityTests(unittest.TestCase):
    def test_loopback_hosts_are_allowed(self) -> None:
        for host in ("127.0.0.1:4173", "localhost:4173", "[::1]:4173", "127.0.0.1"):
            with self.subTest(host=host):
                self.assertTrue(server.host_is_allowed(host, 4173))

    def test_loopback_bind_detection_is_strict(self) -> None:
        for host in ("127.0.0.1", "localhost", "::1", "[::1]"):
            with self.subTest(host=host):
                self.assertTrue(server.is_loopback_host(host))
        for host in ("", "0.0.0.0", "::", "192.168.1.5", "example.org"):
            with self.subTest(host=host):
                self.assertFalse(server.is_loopback_host(host))

    def test_foreign_and_wrong_port_hosts_are_rejected(self) -> None:
        for host in ("evil.example:4173", "127.0.0.1:5000", "", "127.0.0.1:notaport"):
            with self.subTest(host=host):
                self.assertFalse(server.host_is_allowed(host, 4173))

    def test_explicit_bind_host_can_be_allowed(self) -> None:
        allowed = frozenset({"127.0.0.1", "192.168.1.5"})
        self.assertTrue(server.host_is_allowed("192.168.1.5:4173", 4173, allowed))
        self.assertFalse(server.host_is_allowed("192.168.1.6:4173", 4173, allowed))

    def test_origin_validation(self) -> None:
        self.assertTrue(server.origin_is_allowed("", 4173))
        self.assertTrue(server.origin_is_allowed("http://127.0.0.1:4173", 4173))
        self.assertTrue(server.origin_is_allowed("http://localhost:4173", 4173))
        self.assertFalse(server.origin_is_allowed("https://evil.example", 4173))
        self.assertFalse(server.origin_is_allowed("null", 4173))
        self.assertFalse(server.origin_is_allowed("http://127.0.0.1:5000", 4173))
        self.assertFalse(server.origin_is_allowed("http://127.0.0.1", 4173))
        self.assertFalse(server.origin_is_allowed("http://127.0.0.1:notaport", 4173))

    def test_post_guard_requires_origin_and_request_header(self) -> None:
        def allowed(method: str, host: str, origin: str, csrf: str) -> bool:
            return server.request_is_allowed(method, host, origin, csrf, 4173)[0]

        self.assertTrue(allowed("GET", "127.0.0.1:4173", "", ""))
        self.assertTrue(allowed("POST", "127.0.0.1:4173", "http://127.0.0.1:4173", "1"))
        self.assertTrue(allowed("POST", "localhost:4173", "http://localhost:4173", "1"))
        self.assertFalse(allowed("POST", "127.0.0.1:4173", "http://evil.example", "1"))
        self.assertFalse(allowed("POST", "127.0.0.1:4173", "http://127.0.0.1:4173", ""))
        self.assertFalse(allowed("POST", "evil.example:4173", "", "1"))


class ArchiveLimitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.output = self.root / "out"
        self.output.mkdir()

    def make_zip(self, entries: dict[str, str]) -> Path:
        path = self.root / "archive.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, content in entries.items():
                archive.writestr(name, content)
        return path

    def test_entry_count_limit_is_enforced(self) -> None:
        path = self.make_zip({f"f{index}.txt": "x" for index in range(3)})
        original = server.MAX_ARCHIVE_ENTRIES
        server.MAX_ARCHIVE_ENTRIES = 2
        try:
            with self.assertRaises(ValueError):
                server.zip_datasets(path, self.output)
        finally:
            server.MAX_ARCHIVE_ENTRIES = original

    def test_declared_total_size_limit_is_enforced(self) -> None:
        path = self.make_zip({"one.txt": "0123456789"})
        original = server.MAX_ARCHIVE_TOTAL_BYTES
        server.MAX_ARCHIVE_TOTAL_BYTES = 5
        try:
            with self.assertRaises(ValueError):
                server.zip_datasets(path, self.output)
        finally:
            server.MAX_ARCHIVE_TOTAL_BYTES = original

    def test_raw_file_count_limit_is_enforced(self) -> None:
        path = self.make_zip({
            "one.txt": "rs1042522 17 7579472 CC\n",
            "two.txt": "rs2066845 16 50756540 CG\n",
        })
        original = server.MAX_RAW_ARCHIVE_FILES
        server.MAX_RAW_ARCHIVE_FILES = 1
        try:
            with self.assertRaises(ValueError):
                server.zip_datasets(path, self.output)
        finally:
            server.MAX_RAW_ARCHIVE_FILES = original

    def test_streaming_budget_stops_expansion(self) -> None:
        path = self.make_zip({"one.txt": "0123456789"})
        destination = self.output / "member.txt"
        with zipfile.ZipFile(path) as archive:
            item = archive.infolist()[0]
            with self.assertRaises(ValueError):
                server.extract_zip_member(archive, item, destination, [4])
        self.assertLessEqual(destination.stat().st_size, 4)


class SessionPruneTests(unittest.TestCase):
    def test_prune_removes_old_directory_and_session_entry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            original_dir = server.SESSION_DIR
            original_sessions = dict(server.SESSIONS)
            server.SESSION_DIR = Path(directory)
            try:
                stale = Path(directory) / "stale-session"
                fresh = Path(directory) / "fresh-session"
                stale.mkdir()
                fresh.mkdir()
                server.SESSIONS.clear()
                server.SESSIONS["stale"] = {"directory": stale}
                server.SESSIONS["fresh"] = {"directory": fresh}
                old = 1_000_000
                os.utime(stale, (old, old))
                server.prune_stale_sessions(max_age_seconds=24 * 60 * 60)
                self.assertFalse(stale.exists())
                self.assertTrue(fresh.exists())
                self.assertNotIn("stale", server.SESSIONS)
                self.assertIn("fresh", server.SESSIONS)
            finally:
                server.SESSION_DIR = original_dir
                server.SESSIONS.clear()
                server.SESSIONS.update(original_sessions)


if __name__ == "__main__":
    unittest.main()
