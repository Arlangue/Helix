"""Metabolism simplify pins: >40 display-name exclusion and SNPedia-first cards.

The filter is display-layer only: ``metabolism.js`` removes a catalog entry
when its displayed label exceeds 40 characters in either language
(``max(EN, FR) > 40``, strict), at the ``buildIndex`` /
``buildMedicationIndex`` index builders, so tabs, search, counts and the
Summary provider (all consumers of those indexes via ``buildEntries``)
never see removed entries. Snapshot files stay untouched.

These tests follow ``test_metabolism_rebuild.py``: stdlib unittest,
independent Python recomputation over the shipped reference data, and
source-text presence/order pins. They assert counts and public catalog
structure only -- never genotypes, sample IDs or session data. The
replication below mirrors ``buildIndex`` / ``buildMedicationIndex`` /
``buildEntries`` / ``countTabs`` exactly (joined ingredient names per
language for medicines; EN label vs FR key for substances; single-
ingredient legacy attachment; claim+legacy genes for ``relatedGenes``).
"""

import json
import re
import unicodedata
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PRINT_MARKER = "/* Printing always uses the light palette. */"
MAX_DISPLAY_NAME_LENGTH = 40


def load_json(*parts):
    return json.loads((ROOT.joinpath(*parts)).read_text(encoding="utf-8"))


def section(text, start, end):
    return text[text.index(start):text.index(end)]


def normalize(value):
    # Same normalization as metabolism.js / test_metabolism_rebuild.py.
    normalized = unicodedata.normalize("NFD", value)
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn").lower()


def exceeds(en_name, fr_name):
    # JS String.length vs Python len(): identical for the BMP catalog names
    # (verified in the simplify audit appendix).
    return max(len(en_name or ""), len(fr_name or "")) > MAX_DISPLAY_NAME_LENGTH


def replicate_catalog():
    """Mirror buildIndex/buildMedicationIndex/buildEntries/countTabs."""
    catalog = load_json("data", "metabolism.json")
    snapshot = load_json("data", "medications.json")

    # buildIndex: distinct substances from associations, skipping >40.
    substances = {}
    for symbol, gene in catalog["genes"].items():
        for association in gene["associations"]:
            substance_type, substance = association[0], association[1]
            en_label = catalog["en"]["substances"].get(normalize(substance)) or substance
            if exceeds(en_label, substance):
                continue
            entry = substances.setdefault(
                substance, {"types": set(), "genes": set()}
            )
            entry["types"].add(substance_type)
            entry["genes"].add(symbol)
    # Distinct removed keys (not per-association):
    distinct = {
        association[1]
        for gene in catalog["genes"].values()
        for association in gene["associations"]
    }
    removed_substances = len(distinct) - len(substances)

    # buildMedicationIndex: filter on joined EN/FR names before .map().
    kept_medicines = []
    removed_medicines = 0
    for entry in snapshot["medications"]:
        ingredients = [snapshot["ingredients"][key] for key in entry["ingredients"]]
        en_name = " + ".join(item["en"] for item in ingredients)
        fr_name = " + ".join(item["fr"] for item in ingredients)
        if exceeds(en_name, fr_name):
            removed_medicines += 1
        else:
            kept_medicines.append(entry)

    # Legacy attachment: medicament-only substances attach to a kept
    # single-ingredient medicine whose EN or FR name matches (first hit).
    legacy_drugs = {}
    for key, entry in substances.items():
        if entry["types"] == {"medicament"}:
            legacy_drugs[normalize(key)] = key
            en_label = catalog["en"]["substances"].get(normalize(key))
            if en_label:
                legacy_drugs[normalize(en_label)] = key

    attached = set()
    related_genes = set(catalog["genes"])
    for entry in kept_medicines:
        ingredients = [snapshot["ingredients"][key] for key in entry["ingredients"]]
        legacy_key = None
        if len(ingredients) == 1:
            for name in (ingredients[0]["en"], ingredients[0]["fr"]):
                legacy_key = legacy_drugs.get(normalize(name))
                if legacy_key:
                    break
        if legacy_key:
            attached.add(legacy_key)
        genes = {
            claim["gene"]
            for item in ingredients
            for claim in item.get("claims", [])
            if claim.get("gene")
        }
        if legacy_key:
            genes |= substances[legacy_key]["genes"]
        related_genes |= genes

    standalone = {key: entry for key, entry in substances.items() if key not in attached}
    return {
        "snapshot": snapshot,
        "distinct_substances": len(distinct),
        "removed_substances": removed_substances,
        "kept_substances": len(substances),
        "removed_medicines": removed_medicines,
        "kept_medicines": len(kept_medicines),
        "attached": len(attached),
        "standalone": len(standalone),
        "all": len(kept_medicines) + len(standalone),
        "medicines_tab": len(kept_medicines)
        + sum(1 for entry in standalone.values() if "medicament" in entry["types"]),
        "psychoactive_tab": sum(
            1 for entry in standalone.values() if "psychoactif" in entry["types"]
        ),
        "related_genes": len(related_genes),
    }


class MetabolismSimplifyCountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.counts = replicate_catalog()

    def test_over_40_counts_match_the_audit(self) -> None:
        self.assertEqual(self.counts["distinct_substances"], 46)
        self.assertEqual(self.counts["removed_medicines"], 57)
        self.assertEqual(self.counts["removed_substances"], 1)
        self.assertEqual(self.counts["kept_medicines"], 464)
        self.assertEqual(self.counts["kept_substances"], 45)

    def test_post_filter_tab_counts(self) -> None:
        # Mirroring buildEntries/countTabs over the filtered indexes.
        self.assertEqual(self.counts["attached"], 20)
        self.assertEqual(self.counts["standalone"], 25)
        self.assertEqual(self.counts["all"], 489)
        self.assertEqual(self.counts["medicines_tab"], 469)
        self.assertEqual(self.counts["psychoactive_tab"], 20)

    def test_related_genes_stays_at_64(self) -> None:
        self.assertEqual(self.counts["related_genes"], 64)

    def test_snapshot_still_contains_the_over_40_entries(self) -> None:
        # Display-layer filter only: the snapshot must still carry every
        # entry (the 57 removed above are recomputed from it), and the
        # purposes keys must still match (mirrors the rebuild pin).
        snapshot = self.counts["snapshot"]
        purposes = load_json("data", "medication_purposes.json")
        self.assertEqual(len(snapshot["medications"]), 521)
        self.assertEqual(len(snapshot["ingredients"]), 544)
        self.assertEqual(len(purposes), len(snapshot["ingredients"]))
        self.assertTrue(set(purposes) == set(snapshot["ingredients"]))
        self.assertTrue(
            all(
                snapshot["ingredients"][name]["purpose"] == purposes[name]
                for name in purposes
            )
        )


class MetabolismSimplifyStaticTests(unittest.TestCase):
    def test_display_name_limit_predicate_is_pinned(self) -> None:
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        self.assertIn("const MAX_DISPLAY_NAME_LENGTH = 40;", script)
        self.assertIn("function exceedsDisplayNameLimit(enName, frName) {", script)
        self.assertIn(
            "return Math.max(String(enName || '').length, String(frName || '').length)",
            script,
        )
        self.assertIn("> MAX_DISPLAY_NAME_LENGTH;", script)

    def test_build_index_skips_exceeded_substances_before_creating_entries(self) -> None:
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        body = section(script, "function buildIndex()", "function buildMedicationIndex()")
        self.assertIn(
            "const substanceEnLabel = catalog.en?.substances?.[normalize(substance)] || substance;",
            body,
        )
        skip = "if (exceedsDisplayNameLimit(substanceEnLabel, substance)) continue;"
        self.assertIn(skip, body)
        self.assertLess(body.index(skip), body.index("substanceIndex.set(substance, entry)"))

    def test_build_medication_index_filters_joined_names_before_map(self) -> None:
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        body = section(script, "function buildMedicationIndex()", "function bestRank")
        self.assertIn("medicationIndex = medications.medications", body)
        filter_pin = ".filter(entry => !exceedsDisplayNameLimit("
        en_pin = "entry.ingredients.map(key => medications.ingredients[key].en).join(' + ')"
        fr_pin = "entry.ingredients.map(key => medications.ingredients[key].fr).join(' + ')"
        for pin in (filter_pin, en_pin, fr_pin):
            self.assertIn(pin, body)
        # Claims/genes/searchText are computed in the .map after the filter,
        # so removed entries cannot enter indexes, counts or search.
        self.assertLess(body.index(filter_pin), body.index(en_pin))
        self.assertLess(body.index(fr_pin), body.index(".map(entry => {"))
        self.assertIn("const searchText = normalize(", body)

    def test_downstream_consumes_the_filtered_indexes(self) -> None:
        # buildEntries builds entries only from cardsFor (substanceIndex)
        # and medicationIndex; the Summary provider and tabs consume
        # buildEntries, so a filtered entry reaches none of them.
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        entries_body = section(script, "function buildEntries(userData)", "function renderVariant")
        self.assertIn("const cards = cardsFor(userData);", entries_body)
        self.assertIn("for (const entry of medicationIndex)", entries_body)
        summary_body = section(script, "function summaryData()", "window.helixMetabolismSummary")
        self.assertIn("const {entries} = buildEntries(userData);", summary_body)
        count_body = section(script, "function countTabs", "function renderTabs")
        self.assertIn("function countTabs(entries,", count_body)

    def test_substance_card_order_is_note_variants_plain_then_details(self) -> None:
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        body = section(script, "function renderCard(", "function renderMedication")
        pins = [
            "helixSnpediaNote(note, 'metabolism-snpedia', summaryScope)",
            "metabolism-snpedia-variants",
            "helixPlainWords(substancePlain(card.key), 'metabolism-plain')",
            '<details class="metabolism-details" data-details-key="substance:${escapeHtml(card.key)}">',
        ]
        for pin in pins:
            self.assertIn(pin, body)
        positions = [body.index(pin) for pin in pins]
        self.assertEqual(positions, sorted(positions))

    def test_medication_card_order_and_ranks_inside_details(self) -> None:
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        body = section(script, "function renderMedication", "function renderProfile")
        self.assertIn("const impact = renderGeneImpact(entry, userData);", body)
        pins = [
            "helixSnpediaNote(note, 'metabolism-snpedia', noteScope)",
            "helixPlainWords(medicationPlain(entry, userData), 'metabolism-plain')",
            "${impact}",
            '<details class="metabolism-details" data-details-key="${escapeHtml(item.key)}">',
        ]
        for pin in pins:
            self.assertIn(pin, body)
        positions = [body.index(pin) for pin in pins]
        self.assertEqual(positions, sorted(positions))
        # Matches are forwarded to the plain-words pass (single pass, U2).
        self.assertNotIn("medicationPlain(entry)", body)
        # Ranks (which carry the decorative FR/US flags) render inside the
        # details body, after the details opening tag.
        ranks_pin = '<p class="metabolism-ranks">${ranks.join(\'\')}</p>'
        self.assertIn(ranks_pin, body)
        self.assertIn("metabolism-rank-flag", body)
        self.assertLess(body.index(pins[-1]), body.index(ranks_pin))

    def test_details_are_collapsed_by_default(self) -> None:
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        for start, end, key_pin in (
            ("function renderCard(", "function renderMedication", "substance:"),
            ("function renderMedication", "function renderProfile", "data-details-key="),
        ):
            body = section(script, start, end)
            tags = re.findall(r"<details\b[^>]*>", body)
            keyed = [tag for tag in tags if "data-details-key=" in tag]
            self.assertTrue(keyed, f"no keyed details in section starting {start}")
            self.assertTrue(any(key_pin in tag for tag in keyed))
            for tag in keyed:
                with self.subTest(tag_prefix=tag[:40]):
                    self.assertNotIn(" open", tag)
                    self.assertNotRegex(tag, r"\bopen\b")

    def test_substance_summary_strings_exist_in_both_languages(self) -> None:
        en_fr = "'Catalog genes, evidence & sources', 'Gènes du catalogue, données et sources'"
        language = (ROOT / "language.js").read_text(encoding="utf-8")
        self.assertIn(
            "['.metabolism-substance-summary', " + en_fr + "]",
            language,
        )
        script = (ROOT / "metabolism.js").read_text(encoding="utf-8")
        self.assertIn("t(" + en_fr + ")", script)

    def test_no_inline_style_attributes_in_metabolism_js(self) -> None:
        self.assertNotIn("style=", (ROOT / "metabolism.js").read_text(encoding="utf-8"))


class MetabolismSimplifyThemeTests(unittest.TestCase):
    def test_new_classes_have_dark_and_print_overrides(self) -> None:
        theme = (ROOT / "theme.css").read_text(encoding="utf-8")
        dark_block = theme[:theme.index(PRINT_MARKER)]
        print_block = theme[theme.index(PRINT_MARKER):]
        self.assertIn("color-scheme: light", print_block)
        for selector in (".metabolism-snpedia-variants", ".metabolism-substance-summary"):
            with self.subTest(selector=selector):
                self.assertIn(f'html[data-theme="dark"] {selector}', dark_block)
                self.assertIn(selector, print_block)
                # Print stays light: the selector sits in a rule that
                # resets the text color to the light palette color.
                start = print_block.index(selector)
                rule = print_block[start:print_block.index("}", start)]
                self.assertIn("color: #202b2a !important", rule)


if __name__ == "__main__":
    unittest.main()
