from __future__ import annotations

import http.client
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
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

    def test_five_column_multibase_alleles_are_unsupported_not_calls(self) -> None:
        # C-03/AUD-09: a multi-base allele1 must not be reinterpreted as a
        # diploid SNV by falling back to fields[3] alone.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text(
                "rs1000001\t1\t100\tAT\tA\n"
                "rs1000002\t1\t200\tA\tAT\n"
                "rs1000003\t1\t300\tA\tG\n",
                encoding="utf-8",
            )
            calls, counts = server.parse_raw_calls(path)
            self.assertNotIn("rs1000001", calls)
            self.assertNotIn("rs1000002", calls)
            self.assertEqual(calls["rs1000003"], ("A", "G"))
            self.assertEqual(counts["missingCalls"], 0)
            self.assertEqual(counts["unsupportedMarkers"], 2)

    def test_conflicting_duplicate_stays_poisoned_on_third_row(self) -> None:
        # AUD-28: valid -> conflicting -> valid again must not resurrect.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text(
                "rs1000001 1 100 AA\n"
                "rs1000001 1 100 CC\n"
                "rs1000001 1 100 AA\n",
                encoding="utf-8",
            )
            calls, counts = server.parse_raw_calls(path)
            self.assertNotIn("rs1000001", calls)
            self.assertEqual(counts["conflictingDuplicates"], 2)

    def test_missing_row_after_valid_call_does_not_retract_it(self) -> None:
        # AUD-28 decision: a later missing row is counted, not a retraction.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.txt"
            path.write_text(
                "rs1000001 1 100 AA\n"
                "rs1000001 1 100 --\n",
                encoding="utf-8",
            )
            calls, counts = server.parse_raw_calls(path)
            self.assertEqual(calls["rs1000001"], ("A", "A"))
            self.assertEqual(counts["missingCalls"], 1)
            self.assertEqual(counts["conflictingDuplicates"], 0)

    def test_five_column_csv_multibase_and_missing_pair_accounting(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.csv"
            path.write_text(
                "rsid,chromosome,position,allele1,allele2\n"
                "rs1000001,1,100,AC,A\n"
                "rs1000002,1,200,--,--\n",
                encoding="utf-8",
            )
            calls, counts = server.parse_raw_calls(path)
            self.assertFalse(calls)
            self.assertEqual(counts["unsupportedMarkers"], 1)
            self.assertEqual(counts["missingCalls"], 1)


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

    def test_conflicting_duplicate_stays_poisoned_on_third_row(self) -> None:
        # AUD-28 (PLINK): codes are allele1-hom, allele2-hom, allele1-hom.
        paths = self.write_set(
            "17 rs1042522 0 7579472 G C\n"
            "17 rs1042522 0 7579472 G C\n"
            "17 rs1042522 0 7579472 G C\n",
            b"\x6c\x1b\x01\x00\x03\x00",
        )
        calls, counts = server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)
        self.assertNotIn("rs1042522", calls)
        self.assertEqual(counts["conflictingDuplicates"], 2)

    def test_unsupported_indel_marker_is_counted_separately(self) -> None:
        paths = self.write_set(
            "17 rs1042522 0 7579472 A I\n",
            b"\x6c\x1b\x01\x00",
        )
        _, counts = server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)
        self.assertEqual(counts["missingCalls"], 0)
        self.assertEqual(counts["unsupportedMarkers"], 1)

    def test_multi_character_allele_is_unsupported_not_a_call(self) -> None:
        # SEC-08/AUD-18: "AC" and "CG" are substrings of "ACGT" but are not
        # single-base alleles and must not become calls.
        paths = self.write_set(
            "17 rs1042522 0 7579472 AC C\n"
            "17 rs2066845 0 50756540 A CG\n",
            b"\x6c\x1b\x01\x00\x00",
        )
        calls, counts = server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)
        self.assertFalse(calls)
        self.assertEqual(counts["missingCalls"], 0)
        self.assertEqual(counts["unsupportedMarkers"], 2)

    def test_truncated_bed_is_rejected_at_parse_time(self) -> None:
        # SEC-09/AUD-19 TOCTOU: exact BED size is re-checked when parsing
        # for analysis, not only at import validation time.
        paths = self.write_set(
            "17 rs1042522 0 7579472 G C\n"
            "17 rs2066845 0 50756540 C G\n",
            b"\x6c\x1b\x01\x03",
        )
        with self.assertRaises(ValueError):
            server.parse_plink_calls({"sampleCount": 1, "paths": paths}, 0)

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

    def test_ambiguous_finding_does_not_present_direct_page_as_certain(self) -> None:
        # C-01/AUD-07 (server side): both pages exist, so the direct page's
        # summary/magnitude/repute must not be presented as the annotation.
        result = server.analyze_calls(
            {"rs1042522": ("C", "C")},
            {"inputMarkers": 1, "missingCalls": 0, "conflictingDuplicates": 0},
            input_forward=True,
        )
        finding = result["findings"][0]
        self.assertTrue(finding["ambiguous"])
        self.assertEqual(finding["genotype"], "G;G")
        self.assertEqual(finding["summary"], "")
        self.assertEqual(finding["magnitude"], 0.0)
        self.assertEqual(finding["repute"], "")
        self.assertEqual(finding["source"], "https://www.snpedia.com/index.php/Rs1042522")
        self.assertEqual(result["summary"]["higherMagnitude"], 0)

    def test_missing_database_is_not_created_by_readonly_open(self) -> None:
        # AUD-48: mode=ro must fail rather than create an empty snapshot.
        missing = Path(self.directory.name) / "missing-snpedia.sqlite"
        server.DATABASE = missing
        try:
            with self.assertRaises(sqlite3.OperationalError):
                server.analyze_calls(
                    {"rs1042522": ("C", "C")},
                    {"inputMarkers": 1, "missingCalls": 0, "conflictingDuplicates": 0},
                    input_forward=True,
                )
            self.assertFalse(missing.exists())
        finally:
            server.DATABASE = self.database


class OrientationFallbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "snpedia.sqlite"
        connection = sqlite3.connect(self.database)
        connection.execute(
            "CREATE TABLE pages (title TEXT PRIMARY KEY, category TEXT, content TEXT, scraped_at TEXT)"
        )

        def genotype_page(title: str, summary: str, magnitude: int) -> tuple[str, str, str]:
            return (
                title,
                "genotype",
                "{{Genotype\n|magnitude=%d\n|repute=Good\n|summary=%s\n}}" % (magnitude, summary),
            )

        connection.executemany(
            "INSERT INTO pages (title, category, content) VALUES (?, ?, ?)",
            [
                ("Rs1111111", "snp", "{{Rsnum\n|Gene=SYN\n|Orientation=minus\n|StabilizedOrientation=minus\n}}"),
                genotype_page("Rs1111111(A;A)", "plus strand page", 5),
                ("Rs2222222", "snp", "{{Rsnum\n|Gene=SYN\n}}"),
                genotype_page("Rs2222222(T;T)", "complement page", 4),
                ("Rs3333333", "snp", "{{Rsnum\n|Gene=SYN\n|Orientation=plus\n|StabilizedOrientation=plus\n}}"),
                genotype_page("Rs3333333(T;T)", "complement page", 4),
            ],
        )
        connection.commit()
        connection.close()
        self.original_database = server.DATABASE
        server.DATABASE = self.database

    def tearDown(self) -> None:
        server.DATABASE = self.original_database

    def analyze(self, rsid: str) -> dict:
        return server.analyze_calls(
            {rsid: ("A", "A")},
            {"inputMarkers": 1, "missingCalls": 0, "conflictingDuplicates": 0},
            input_forward=True,
        )

    def test_fallback_does_not_override_known_minus_orientation(self) -> None:
        # C-02/AUD-08: oriented (T;T) page is absent, only its complement
        # (A;A) exists; a known minus orientation must not be overridden.
        result = self.analyze("rs1111111")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["summary"]["fallbackCalls"], 0)
        self.assertEqual(result["summary"]["unmatchedCalls"], 1)

    def test_fallback_does_not_override_known_plus_orientation(self) -> None:
        result = self.analyze("rs3333333")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["summary"]["fallbackCalls"], 0)

    def test_fallback_is_allowed_when_orientation_is_unknown(self) -> None:
        result = self.analyze("rs2222222")
        self.assertEqual(len(result["findings"]), 1)
        finding = result["findings"][0]
        self.assertEqual(finding["genotype"], "T;T")
        self.assertEqual(finding["strandMatch"], "complemented fallback")
        self.assertEqual(finding["summary"], "complement page")
        self.assertEqual(result["summary"]["fallbackCalls"], 1)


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

    def test_invalid_markers_are_not_counted_as_palindromic(self) -> None:
        # AUD-27: missing frequency / wrong allele count are "invalid",
        # only a true A/T pair is "palindromic".
        panel = {
            "panel": "Synthetic panel",
            "panelSize": 4,
            "regions": [{"key": "A", "name": "Region A"}, {"key": "B", "name": "Region B"}],
            "populations": [],
            "markers": [
                {"rsid": "rs1", "alleles": ["A", "G"], "frequencies": {"A": 0.9, "B": 0.1}},
                {"rsid": "rs2", "alleles": ["C", "T"], "frequencies": {"A": 0.9}},
                {"rsid": "rs3", "alleles": ["A", "G", "T"], "frequencies": {"A": 0.5, "B": 0.5}},
                {"rsid": "rs4", "alleles": ["A", "T"], "frequencies": {"A": 0.5, "B": 0.5}},
            ],
        }
        calls = {"rs1": ("A", "A"), "rs2": ("C", "C"), "rs3": ("A", "A"), "rs4": ("A", "T")}
        result = server.estimate_origins(calls, panel, bootstrap=0)
        self.assertEqual(result["coverage"]["invalid"], 2)
        self.assertEqual(result["coverage"]["palindromic"], 1)
        self.assertEqual(result["coverage"]["used"], 1)
        statuses = {row["rsid"]: row["status"] for row in result["markers"]}
        self.assertEqual(statuses["rs1"], "used")
        self.assertEqual(statuses["rs2"], "invalid")
        self.assertEqual(statuses["rs3"], "invalid")
        self.assertEqual(statuses["rs4"], "palindromic")

    def test_single_region_panel_has_no_margin(self) -> None:
        # AUD-49 (server part): no runner-up -> margin None, no exception.
        panel = {
            "panel": "Synthetic panel",
            "panelSize": 1,
            "regions": [{"key": "A", "name": "Region A"}],
            "populations": [],
            "markers": [
                {"rsid": "rs1", "alleles": ["A", "G"], "frequencies": {"A": 0.9}},
            ],
        }
        result = server.estimate_origins({"rs1": ("A", "A")}, panel, bootstrap=0)
        self.assertTrue(result["available"])
        self.assertEqual(result["topRegion"], "A")
        self.assertIsNone(result["margin"])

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

    def test_nearest_ranking_normalizes_unequal_marker_counts(self) -> None:
        # C-08/AUD-26: FULL is better per marker (-0.99) over 4 markers;
        # HALF is worse per marker (-1.51) over only 2 markers. Summed
        # log-likelihoods would wrongly rank HALF first (-3.0 > -4.0).
        def observation(frequencies: dict) -> dict:
            return {"dosage": 0, "marker": {"populationFrequencies": frequencies}}

        observations = [
            observation({"FULL": 0.39, "HALF": 0.53}),
            observation({"FULL": 0.39, "HALF": 0.53}),
            observation({"FULL": 0.39}),
            observation({"FULL": 0.39}),
        ]
        panel = {
            "populations": [
                {"key": "HALF", "name": "Half coverage", "super": "A"},
                {"key": "FULL", "name": "Full coverage", "super": "A"},
            ]
        }
        ranked = server.nearest_populations(observations, panel, "A", bootstrap=0)
        self.assertEqual([item["key"] for item in ranked], ["FULL", "HALF"])
        self.assertEqual(ranked[0]["markers"], 4)
        self.assertEqual(ranked[1]["markers"], 2)
        self.assertEqual(ranked[0]["relative"], 1.0)
        self.assertLess(ranked[1]["relative"], 1.0)
        ranked_bootstrap = server.nearest_populations(observations, panel, "A", bootstrap=8)
        self.assertEqual(ranked_bootstrap[0]["key"], "FULL")
        self.assertEqual(ranked_bootstrap[0]["stability"], 1.0)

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
        # AUD-37: theme.js must stay in <head> before the stylesheets so
        # the saved/system theme applies before first paint (no flash).
        head = source.split("</head>", 1)[0]
        self.assertIn('src="theme.js"', head)
        self.assertLess(source.index('src="theme.js"'), source.index('href="styles.css"'))

    def test_start_helix_bat_resolution_restore_and_health(self) -> None:
        # AUD-20/SEC-10: verified interpreter, temp-file restore with an
        # integrity check before install, Helix-marker health poll, and
        # the loopback default preserved (never --allow-remote).
        source = (ROOT / "start-helix.bat").read_text(encoding="utf-8")
        self.assertIn("py -3", source)
        self.assertIn("sys.version_info >= (3, 9)", source)
        self.assertIn('set "PY_CMD=py -3"', source)
        self.assertIn('set "PY_CMD=python"', source)
        self.assertIn('start "Helix local analysis" %PY_CMD% -u server.py', source)
        self.assertIn("snpedia.sqlite.tmp", source)
        self.assertIn("PRAGMA integrity_check", source)
        self.assertIn('move /y "data\\snpedia.sqlite.tmp" "data\\snpedia.sqlite"', source)
        self.assertIn(":restore_failed", source)
        self.assertIn("http://127.0.0.1:4173/api/health", source)
        self.assertIn("$j.local", source)
        self.assertNotIn("--allow-remote", source)

    def test_demo_entry_page_is_bilingual(self) -> None:
        # AUD-32 remnant (F-05): the redirect page carries EN and FR text.
        source = (ROOT / "demo.html").read_text(encoding="utf-8")
        self.assertIn("url=index.html?demo=1", source)
        self.assertIn("Synthetic demo", source)
        self.assertIn("Démo synthétique", source)
        self.assertIn("Continue to the demo", source)
        self.assertIn("Continuer vers la démo", source)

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

    def test_safe_filename_rejects_windows_hostile_names(self) -> None:
        # SEC-07/AUD-17: traversal stripping is kept; Windows device names,
        # dot-only names, trailing dots/spaces, and over-long names are not.
        for reserved in ("CON", "con.txt", "NUL", "AUX", "PRN", "COM1.txt", "LPT9", "CON.txt "):
            with self.subTest(name=reserved):
                result = server.safe_filename(reserved)
                self.assertTrue(result.startswith("_"))
                self.assertNotIn(result.split(".")[0].strip(". ").upper(),
                                 server.WINDOWS_RESERVED_BASENAMES)
        for dot_only in ("", "..", "...", "   "):
            with self.subTest(name=dot_only):
                self.assertEqual(server.safe_filename(dot_only), "dna-upload")
        self.assertEqual(server.safe_filename("file.txt "), "file.txt")
        self.assertEqual(server.safe_filename("file..."), "file")
        long_name = server.safe_filename("a" * 300 + ".txt")
        self.assertLessEqual(len(long_name), 128)
        self.assertTrue(long_name.endswith(".txt"))
        self.assertEqual(server.safe_filename("23andme.txt"), "23andme.txt")
        self.assertEqual(server.safe_filename("my file.txt"), "my file.txt")
        self.assertEqual(server.safe_filename("a/b.txt"), "b.txt")
        self.assertEqual(server.safe_filename("%2e%2e%2fsecret.txt"), "secret.txt")

    def test_resource_quotas_exist_and_existing_caps_are_unchanged(self) -> None:
        # SEC-04/AUD-05: conservative timeouts/quotas within the ZIP caps.
        self.assertGreater(server.REQUEST_TIMEOUT_SECONDS, 0)
        self.assertEqual(server.Handler.timeout, server.REQUEST_TIMEOUT_SECONDS)
        self.assertGreaterEqual(server.MAX_SESSIONS, 1)
        self.assertGreaterEqual(server.MAX_CONCURRENT_IMPORTS, 1)
        self.assertEqual(server.MAX_UPLOAD_BYTES, 1024 * 1024 * 1024)
        self.assertEqual(server.MAX_ARCHIVE_TOTAL_BYTES, 2 * 1024 * 1024 * 1024)
        self.assertEqual(server.MAX_ARCHIVE_ENTRIES, 4096)
        self.assertEqual(server.MAX_ARCHIVE_FILE_BYTES, 1024 * 1024 * 1024)

    def test_error_paths_use_generic_messages_and_always_send_headers(self) -> None:
        source = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertNotIn("str(error)", source)
        self.assertIn("GENERIC_IMPORT_ERROR", source)
        self.assertIn("GENERIC_ANALYZE_ERROR", source)
        self.assertIn("def send_error", source)
        for method in ("do_PUT", "do_DELETE", "do_PATCH", "do_HEAD", "do_OPTIONS"):
            self.assertIn(f"def {method}", source)
        self.assertIn("405", source)

    def test_allow_remote_warning_is_explicit_and_loopback_stays_default(self) -> None:
        # AUD-01: warning clarity only; the flag and loopback default remain.
        source = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn('default="127.0.0.1"', source)
        self.assertIn('"--allow-remote"', source)
        for phrase in (
            "unauthenticated",
            "unencrypted",
            "plaintext",
            "anyone who can reach",
            "delete all sessions",
            "cleartext",
            "not authentication",
            "untrusted",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, source)

    def test_ipv6_bind_helper(self) -> None:
        # AUD-47: IPv6 literals are rejected early in main(); IPv4/localhost not.
        for host in ("::1", "[::1]", "::", "fe80::1"):
            with self.subTest(host=host):
                self.assertTrue(server.is_ipv6_bind_host(host))
        for host in ("127.0.0.1", "localhost", "192.168.1.5", ""):
            with self.subTest(host=host):
                self.assertFalse(server.is_ipv6_bind_host(host))

    def test_csp_img_src_is_same_origin_only(self) -> None:
        # AUD-46: no data-URI images are used anywhere in the app.
        policy = server.SECURITY_HEADERS["Content-Security-Policy"]
        img_src = next(part.strip() for part in policy.split(";") if part.strip().startswith("img-src"))
        self.assertEqual(img_src, "img-src 'self'")

    def test_public_samples_hides_single_profile_identifiers(self) -> None:
        # AUD-21: one sample -> synthetic placeholder; several keep theirs
        # (the chooser is the one place identifiers are legitimately shown).
        single = {"samples": [{"familyId": "0", "individualId": "SYNTHETIC-INDIVIDUAL-1"}]}
        self.assertEqual(server.public_samples(single), [server.IMPORTED_SAMPLE_PLACEHOLDER])
        self.assertNotIn("SYNTHETIC-INDIVIDUAL-1", json.dumps(server.public_samples(single)))
        multi_samples = [
            {"familyId": "0", "individualId": "SYNTHETIC-ONE"},
            {"familyId": "0", "individualId": "SYNTHETIC-TWO"},
        ]
        self.assertEqual(server.public_samples({"samples": multi_samples}), multi_samples)

    def test_readonly_sqlite_open_is_used_for_analysis(self) -> None:
        # AUD-48: analysis opens the snapshot read-only via closing().
        source = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn("mode=ro", source)
        self.assertIn("def connect_snpedia_readonly", source)
        self.assertIn("closing(connect_snpedia_readonly())", source)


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

    def test_per_file_cap_is_enforced_on_actual_streamed_bytes(self) -> None:
        # AUD-22: with a huge shared budget, the per-file cap still stops
        # the member based on bytes actually streamed, not header claims.
        path = self.make_zip({"one.txt": "0123456789"})
        destination = self.output / "member.txt"
        original = server.MAX_ARCHIVE_FILE_BYTES
        server.MAX_ARCHIVE_FILE_BYTES = 4
        try:
            with zipfile.ZipFile(path) as archive:
                item = archive.infolist()[0]
                with self.assertRaises(ValueError):
                    server.extract_zip_member(archive, item, destination, [1000])
        finally:
            server.MAX_ARCHIVE_FILE_BYTES = original
        self.assertLessEqual(destination.stat().st_size, 4)

    def test_duplicate_plink_stem_is_rejected(self) -> None:
        # AUD-22: "./set.bed" has the same stem+extension as "set.bed" and
        # must not silently replace it.
        path = self.make_zip({
            "set.bed": "bed-one",
            "set.bim": "17 rs1042522 0 7579472 G C\n",
            "set.fam": "0 SYNTHETIC-ONE 0 0 0 -9\n",
            "./set.bed": "bed-two",
        })
        with self.assertRaises(ValueError) as caught:
            server.zip_datasets(path, self.output)
        self.assertIn("duplicate", str(caught.exception).lower())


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

    def test_prune_timestamp_updates_only_after_successful_sweep(self) -> None:
        # SEC-02/AUD-02: a failed sweep must not suppress the next attempt.
        original_prune = server.prune_stale_sessions
        original_last = server._last_prune
        original_dir = server.SESSION_DIR
        try:
            with tempfile.TemporaryDirectory() as directory:
                server.SESSION_DIR = Path(directory)
                server._last_prune = 0.0
                server.prune_stale_sessions = lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("boom"))
                with self.assertRaises(RuntimeError):
                    server.prune_stale_sessions_if_due()
                self.assertEqual(server._last_prune, 0.0)
                server.prune_stale_sessions = original_prune
                server.prune_stale_sessions_if_due()
                self.assertGreater(server._last_prune, 0.0)
                # A second immediate call is interval-gated (no-op).
                after_first = server._last_prune
                server.prune_stale_sessions_if_due()
                self.assertEqual(server._last_prune, after_first)
        finally:
            server.prune_stale_sessions = original_prune
            server._last_prune = original_last
            server.SESSION_DIR = original_dir

    def test_session_expired_uses_created_at_then_directory_mtime(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            now = time.time()
            self.assertTrue(server.session_expired({"directory": root, "createdAt": now - 25 * 60 * 60}))
            self.assertFalse(server.session_expired({"directory": root, "createdAt": now}))
            self.assertFalse(server.session_expired({"directory": root / "missing"}))


class HandlerHttpTests(unittest.TestCase):
    """Synthetic HTTP checks against an ephemeral loopback server.

    SESSION_DIR is redirected to a temporary directory for every test, so no
    real session directory is read, pruned, or deleted.
    """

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
        # Prevent the hourly sweep during tests that do not exercise it, so
        # analyze-time expiry (createdAt) is what is being observed.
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

    def request(self, method: str, path: str, body: bytes = b"", headers: dict | None = None):
        all_headers = {"Host": f"127.0.0.1:{self.port}"}
        if headers:
            all_headers.update(headers)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body=body, headers=all_headers)
            response = connection.getresponse()
            return response.status, {key.lower(): value for key, value in response.getheaders()}, response.read()
        finally:
            connection.close()

    def post_headers(self) -> dict:
        return {
            "Origin": f"http://127.0.0.1:{self.port}",
            server.CSRF_HEADER: "1",
            "Content-Type": "application/json",
        }

    def test_static_404_carries_security_headers(self) -> None:
        status, headers, _body = self.request("GET", "/missing-synthetic.txt")
        self.assertEqual(status, 404)
        self.assertIn("content-security-policy", headers)
        self.assertEqual(headers.get("cache-control"), "no-store")
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")

    def test_unsupported_methods_are_405_after_host_check(self) -> None:
        status, headers, body = self.request("PUT", "/api/import", b"x")
        self.assertEqual(status, 405)
        self.assertIn("content-security-policy", headers)
        self.assertIn(b"Method not allowed", body)
        status, _headers, _body = self.request(
            "PUT", "/api/import", b"x", headers={"Host": "evil.example:4173"}
        )
        self.assertEqual(status, 403)
        status, headers, body = self.request("HEAD", "/index.html")
        self.assertEqual(status, 405)
        self.assertEqual(body, b"")
        self.assertIn("content-security-policy", headers)

    def test_analyze_expires_session_by_age_without_sweep(self) -> None:
        # SEC-02/AUD-02: _last_prune is fresh (sweep not due), so only the
        # per-session age check in analyze can expire this session.
        session_dir = server.SESSION_DIR / "age-expired"
        session_dir.mkdir()
        server.SESSIONS["age-expired"] = {
            "directory": session_dir,
            "createdAt": time.time() - 25 * 60 * 60,
            "datasets": [],
        }
        body = json.dumps({"sessionId": "age-expired", "datasetId": "raw-1", "sampleIndex": 0}).encode()
        status, _headers, _response = self.request(
            "POST", "/api/analyze", body, headers=self.post_headers()
        )
        self.assertEqual(status, 404)
        self.assertNotIn("age-expired", server.SESSIONS)
        self.assertFalse(session_dir.exists())

    def test_analyze_runs_due_retention_sweep(self) -> None:
        # SEC-02/AUD-02: with a sweep due, analyze prunes the stale session
        # directory (by mtime) before the lookup.
        stale = server.SESSION_DIR / "sweep-stale"
        stale.mkdir()
        old = 1_000_000
        os.utime(stale, (old, old))
        server.SESSIONS["sweep-stale"] = {"directory": stale, "datasets": []}
        server._last_prune = 0.0
        body = json.dumps({"sessionId": "sweep-stale", "datasetId": "raw-1", "sampleIndex": 0}).encode()
        status, _headers, _response = self.request(
            "POST", "/api/analyze", body, headers=self.post_headers()
        )
        self.assertEqual(status, 404)
        self.assertFalse(stale.exists())
        self.assertNotIn("sweep-stale", server.SESSIONS)

    def test_import_session_quota_rejects_before_creating_directory(self) -> None:
        server.MAX_SESSIONS = 0
        before = set(server.SESSION_DIR.iterdir())
        status, _headers, body = self.request(
            "POST",
            "/api/import?filename=synthetic.txt",
            b"rs1 1 100 AA\n",
            headers=self.post_headers(),
        )
        self.assertEqual(status, 429)
        self.assertIn(b"Too many", body)
        self.assertEqual(set(server.SESSION_DIR.iterdir()), before)

    def synthetic_database(self) -> Path:
        database = Path(self.tmp.name) / "synthetic-snpedia.sqlite"
        connection = sqlite3.connect(database)
        connection.execute(
            "CREATE TABLE pages (title TEXT PRIMARY KEY, category TEXT, content TEXT, scraped_at TEXT)"
        )
        connection.commit()
        connection.close()
        return database

    def plink_zip_bytes(self, fam: str, bed: bytes) -> bytes:
        import io

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("set.bed", bed)
            archive.writestr("set.bim", "17 rs1042522 0 7579472 G C\n")
            archive.writestr("set.fam", fam)
        return buffer.getvalue()

    def test_import_zip_removes_container_and_hides_single_sample(self) -> None:
        # AUD-03 (duplication): the uploaded .zip container is deleted once
        # its members are extracted. AUD-21: a single profile's FAM
        # identifier never reaches import or analyze responses.
        original_database = server.DATABASE
        server.DATABASE = self.synthetic_database()
        try:
            body = self.plink_zip_bytes(
                "0 SYNTHETIC-INDIVIDUAL-1 0 0 0 -9\n", b"\x6c\x1b\x01\x03"
            )
            status, _headers, response = self.request(
                "POST", "/api/import?filename=synthetic.zip", body, headers=self.post_headers()
            )
            self.assertEqual(status, 200, response)
            payload = json.loads(response)
            self.assertEqual(
                payload["datasets"][0]["samples"], [server.IMPORTED_SAMPLE_PLACEHOLDER]
            )
            self.assertNotIn(b"SYNTHETIC-INDIVIDUAL-1", response)

            session_dir = server.SESSION_DIR / payload["sessionId"]
            self.assertTrue(session_dir.is_dir())
            self.assertEqual(list(session_dir.glob("*.zip")), [])
            self.assertTrue(any(path.suffix == ".bed" for path in session_dir.iterdir()))

            analyze_body = json.dumps(
                {"sessionId": payload["sessionId"], "datasetId": "plink-1", "sampleIndex": 0}
            ).encode()
            status, _headers, response = self.request(
                "POST", "/api/analyze", analyze_body, headers=self.post_headers()
            )
            self.assertEqual(status, 200, response)
            result = json.loads(response)
            self.assertEqual(result["sample"], server.IMPORTED_SAMPLE_PLACEHOLDER)
            self.assertNotIn(b"SYNTHETIC-INDIVIDUAL-1", response)
        finally:
            server.DATABASE = original_database

    def test_import_multi_sample_zip_keeps_samples_for_chooser(self) -> None:
        # AUD-21 boundary: with several profiles the chooser needs the
        # labels, so they (and the chosen sample on analyze) are kept.
        original_database = server.DATABASE
        server.DATABASE = self.synthetic_database()
        try:
            fam = (
                "0 SYNTHETIC-ONE 0 0 0 -9\n"
                "0 SYNTHETIC-TWO 0 0 0 -9\n"
            )
            # One marker, two samples in one byte: sample 0 code 0,
            # sample 1 code 3 (allele2 homozygous) in the high bits.
            body = self.plink_zip_bytes(fam, b"\x6c\x1b\x01\x0c")
            status, _headers, response = self.request(
                "POST", "/api/import?filename=synthetic.zip", body, headers=self.post_headers()
            )
            self.assertEqual(status, 200, response)
            payload = json.loads(response)
            samples = payload["datasets"][0]["samples"]
            self.assertEqual([item["individualId"] for item in samples],
                             ["SYNTHETIC-ONE", "SYNTHETIC-TWO"])

            analyze_body = json.dumps(
                {"sessionId": payload["sessionId"], "datasetId": "plink-1", "sampleIndex": 1}
            ).encode()
            status, _headers, response = self.request(
                "POST", "/api/analyze", analyze_body, headers=self.post_headers()
            )
            self.assertEqual(status, 200, response)
            self.assertEqual(json.loads(response)["sample"]["individualId"], "SYNTHETIC-TWO")
        finally:
            server.DATABASE = original_database

    def test_import_filename_header_takes_precedence_over_query(self) -> None:
        # AUD-21: the server accepts the name via header so it need not
        # travel in the URL query (query kept as fallback).
        headers = self.post_headers()
        headers["X-Helix-Filename"] = "header-name.txt"
        status, _headers, response = self.request(
            "POST",
            "/api/import?filename=query-name.txt",
            b"rs1042522 17 7579472 CC\n",
            headers=headers,
        )
        self.assertEqual(status, 200, response)
        payload = json.loads(response)
        self.assertEqual(payload["datasets"][0]["name"], "header-name.txt")

    def test_reset_and_reset_all_remove_session_directories(self) -> None:
        # AUD-38 endpoint wiring + AUD-06: loopback reset/reset-all work.
        for name in ("reset-one", "reset-two"):
            session_dir = server.SESSION_DIR / name
            session_dir.mkdir()
            (session_dir / "synthetic.txt").write_text("synthetic\n", encoding="utf-8")
            server.SESSIONS[name] = {"directory": session_dir, "datasets": []}

        body = json.dumps({"sessionId": "reset-one"}).encode()
        status, _headers, _response = self.request(
            "POST", "/api/reset", body, headers=self.post_headers()
        )
        self.assertEqual(status, 200)
        self.assertNotIn("reset-one", server.SESSIONS)
        self.assertFalse((server.SESSION_DIR / "reset-one").exists())
        self.assertIn("reset-two", server.SESSIONS)

        status, _headers, _response = self.request(
            "POST", "/api/reset-all", b"{}", headers=self.post_headers()
        )
        self.assertEqual(status, 200)
        self.assertNotIn("reset-two", server.SESSIONS)
        self.assertFalse((server.SESSION_DIR / "reset-two").exists())

    def test_import_and_analyze_failures_are_generic_without_path_leakage(self) -> None:
        status, _headers, body = self.request(
            "POST",
            "/api/import?filename=synthetic.txt",
            b"this is not a dna file\n",
            headers=self.post_headers(),
        )
        self.assertEqual(status, 400)
        payload = json.loads(body)
        self.assertEqual(payload["error"], server.GENERIC_IMPORT_ERROR)
        self.assertNotIn(self.tmp.name, body.decode("utf-8", errors="replace"))

        missing = Path(self.tmp.name) / "synthetic-missing.txt"
        session_dir = server.SESSION_DIR / "synthetic-session"
        session_dir.mkdir()
        server.SESSIONS["synthetic-session"] = {
            "directory": session_dir,
            "createdAt": time.time(),
            "datasets": [{
                "id": "raw-1",
                "format": "Raw DNA text",
                "path": str(missing),
                "inputForward": True,
                "warnings": [],
                "samples": [{"familyId": "", "individualId": "Imported sample"}],
                "sampleCount": 1,
                "markerCount": 1,
                "name": "synthetic.txt",
            }],
        }
        body = json.dumps({"sessionId": "synthetic-session", "datasetId": "raw-1", "sampleIndex": 0}).encode()
        status, _headers, response_body = self.request(
            "POST", "/api/analyze", body, headers=self.post_headers()
        )
        self.assertEqual(status, 400)
        payload = json.loads(response_body)
        self.assertEqual(payload["error"], server.GENERIC_ANALYZE_ERROR)
        self.assertNotIn(self.tmp.name, response_body.decode("utf-8", errors="replace"))


if __name__ == "__main__":
    unittest.main()
