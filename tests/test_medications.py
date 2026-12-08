import copy
import json
from pathlib import Path
import tempfile
import unicodedata
import unittest

import server
from scripts.build_medications import ingredient_set, publish, validate
from scripts.medication_label_facts import french_facts, label_facts


ROOT = Path(__file__).resolve().parents[1]


class MedicationCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = json.loads((ROOT / "data" / "medications.json").read_text(encoding="utf-8"))

    def test_published_snapshot_has_two_complete_rankings_and_public_asset(self):
        validate(self.snapshot)
        self.assertIn("data/medications.json", server.STATIC_FILES)
        self.assertEqual(set(self.snapshot["markets"]), {"FR", "US"})
        self.assertNotIn("data/medications_curated.json", server.STATIC_FILES)
        self.assertNotIn("data/medications_fda.json", server.STATIC_FILES)

    def test_ingredient_identity_deduplicates_and_is_order_independent(self):
        self.assertEqual(
            ingredient_set(["clavulanate", "amoxicillin", "clavulanate"]),
            ingredient_set(["amoxicillin", "clavulanate"]),
        )
        entries = self.snapshot["medications"]
        amoxicillin = next(entry for entry in entries if entry["ingredients"] == ["amoxicillin"])
        combination = next(entry for entry in entries
                           if entry["ingredients"] == ["amoxicillin", "clavulanate"])
        self.assertEqual(set(amoxicillin["markets"]), {"FR", "US"})
        self.assertIsNot(amoxicillin, combination)

    def test_brand_points_to_the_correct_combination(self):
        advair_entries = [entry["ingredients"] for entry in self.snapshot["medications"]
                          if "Advair" in entry["aliases"]]
        self.assertEqual(advair_entries, [["fluticasone propionate", "salmeterol"]])

    def test_every_ingredient_has_a_short_bilingual_purpose(self):
        purposes = json.loads((ROOT / "data" / "medication_purposes.json").read_text(encoding="utf-8"))
        self.assertEqual(set(purposes), set(self.snapshot["ingredients"]))
        self.assertNotIn("data/medication_purposes.json", server.STATIC_FILES)
        for name, ingredient in self.snapshot["ingredients"].items():
            purpose = ingredient["purpose"]
            self.assertEqual(purpose, purposes[name])
            for language in ("en", "fr"):
                words = purpose[language].split()
                self.assertTrue(words, f"{name} has no {language} purpose")
                self.assertLessEqual(len(words), 4, f"{name} purpose is not a few words")

    def test_invalid_claim_cannot_replace_the_snapshot(self):
        bad = copy.deepcopy(self.snapshot)
        bad["ingredients"]["clopidogrel"]["claims"][0]["source"] = "javascript:alert(0)"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "medications.json"
            publish(self.snapshot, output)
            valid = output.read_bytes()
            with self.assertRaises(ValueError):
                publish(bad, output)
            self.assertEqual(output.read_bytes(), valid)
            publish(self.snapshot, output)
            self.assertEqual(output.read_bytes(), valid)

    def test_missing_purpose_cannot_replace_the_snapshot(self):
        bad = copy.deepcopy(self.snapshot)
        del bad["ingredients"]["metformin"]["purpose"]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "medications.json"
            with self.assertRaises(ValueError):
                publish(bad, output)
            self.assertFalse(output.exists())

    def test_legacy_medicine_substances_have_a_purpose(self):
        metabolism = json.loads((ROOT / "data" / "metabolism.json").read_text(encoding="utf-8"))
        purposes = metabolism.get("substancePurposes", {})

        def identity(value):
            normalized = unicodedata.normalize("NFKD", value.casefold())
            return " ".join("".join(char for char in normalized
                                    if not unicodedata.combining(char)).split())

        known = {identity(name) for ingredient in self.snapshot["ingredients"].values()
                 for name in (ingredient["en"], ingredient["fr"])}
        types = {}
        for gene in metabolism["genes"].values():
            for association in gene["associations"]:
                types.setdefault(association[1], set()).add(association[0])
        for name, categories in types.items():
            if "medicament" not in categories or identity(name) in known:
                continue
            self.assertIn(name, purposes)
            for language in ("en", "fr"):
                words = purposes[name][language].split()
                self.assertTrue(words)
                self.assertLessEqual(len(words), 4)

    def test_metabolism_sort_exposes_gene_impact(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        script = (ROOT / "language.js").read_text(encoding="utf-8")
        self.assertIn('id="metabolismSort"', page)
        self.assertIn('<option value="impact">', page)
        self.assertIn('#metabolismSort option[value="impact"]', script)

    def test_metabolism_card_summary_is_scoped_to_the_substance(self):
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        styles = (ROOT / "metabolism.css").read_text(encoding="utf-8")
        self.assertIn("summaryNamesSubstance", script)
        self.assertIn("cardSummary(card, entry)", script)
        self.assertIn("It describes the variant, not this substance or a dose.", script)
        self.assertNotIn("-webkit-line-clamp", styles)
        self.assertIn("overflow-wrap: anywhere", styles)

    def test_medicine_card_quotes_a_substance_specific_snpedia_note(self):
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        self.assertIn("function medicineNote(item, userData)", script)
        self.assertIn("notePayload(medicineNote(item, userData), geneObjects)", script)
        self.assertIn("not this medicine or a dose.", script)
        self.assertIn("helixSnpediaNote(note, 'metabolism-snpedia', noteScope)", script)

    def test_core_pharmacology_distinguishes_mechanisms(self):
        ingredients = self.snapshot["ingredients"]
        self.assertTrue(any(c["type"] == "metabolism" and c.get("gene") == "CYP2C19"
                            and "prodrug" in c["en"] for c in ingredients["clopidogrel"]["claims"]))
        self.assertTrue(any(c["type"] == "metabolism" and "unchanged" in c["en"]
                            for c in ingredients["metformin"]["claims"]))
        self.assertTrue(any(c["type"] == "metabolism" and c.get("gene") == "CYP2C9"
                            for c in ingredients["warfarin"]["claims"]))
        self.assertTrue(any(c["type"] == "regulator" and c.get("gene") == "VKORC1"
                            for c in ingredients["warfarin"]["claims"]))
        self.assertFalse(any(c["type"] == "metabolism" and c.get("gene") == "VKORC1"
                             for c in ingredients["warfarin"]["claims"]))

    def test_label_facts_track_route_and_ignore_interaction_mentions(self):
        source = "https://example.org/label"
        label = {"status": "label", "routes": ["ORAL"],
                 "text": "Testdrug is primarily metabolized by CYP2C19. "
                         "When coadministered with testdrug, another drug is metabolized by CYP2D6. "
                         "Testdrug does not undergo hepatic metabolism via CYP3A4."}
        facts = label_facts("Testdrug", label, source)
        gene_claims = [(fact["gene"], fact["route"]) for fact in facts if fact.get("gene")]
        self.assertEqual(gene_claims, [("CYP2C19", ["ORAL"])])

    def test_french_label_must_match_the_product_reference(self):
        source = "https://example.org/french-label"
        label = {"status": "label", "source": source, "paragraphs": [
            "La testmolécule est excrétée sous forme inchangée dans les urines.",
            "Cette molécule inhibe une enzyme impliquée dans d’autres traitements.",
        ]}
        facts = french_facts(["Testmolécule"], label, source)
        self.assertEqual(len(facts), 1)
        self.assertIn("unchanged", facts[0]["en"])
        self.assertEqual(french_facts(["Testmolécule"], label, "https://example.org/another"), [])


if __name__ == "__main__":
    unittest.main()
