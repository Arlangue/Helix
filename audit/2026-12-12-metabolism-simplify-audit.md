# Metabolism simplify — name-length audit and SNPedia-first card spec

- Cell: `cell-kwm29z-mxkrap7010n` (epic `cell-kwm29z-mxkrap6sxal`, coordinator
  BrightDawn) · Agent: QuickForest · Date: 2026-12-12 · Path-discovery / docs-only
  cell — no code or data changed; this file is the only file written.
- Method: read `AGENTS.md`, `audit/2026-12-12-metabolism-rebuild-audit.md` and
  `audit/2026-12-12-metabolism-rebuild-final.md` (the final file is
  `2026-12-12-metabolism-rebuild-final.md`, not `…-audit-final.md`),
  `metabolism.js` in full (~1180 lines: index builders, card renderers,
  `countTabs`, `summaryData` provider, search-text construction),
  `metabolism.css` card/details styles, `theme.css` dark/print blocks for those
  classes, `app.js` shared `helixSnpediaNote`/`helixPlainWords` helpers, and the
  `language.js` search-placeholder entry. Name lengths were counted with read-only
  Python and Node one-offs over `data/medications.json` and
  `data/metabolism.json` (see Appendix); both engines agree on every count below.
- Privacy: counts and public catalog names only. No genotypes, sample IDs,
  session contents, or claim texts are quoted anywhere below.

## 0. Verdict in one paragraph

The rendered medicine name is **not** a snapshot field: medication entries in
`data/medications.json` carry only `aliases, ingredients, markets, otc`, and the
UI derives the displayed name by joining ingredient names with `' + '` in the
current UI language (`metabolism.js` `buildEntries`, `name:` line). Measured on
that exact displayed string, **57 of 521 medicines exceed 40 characters in at
least one language** (34 EN-only count, 55 FR-only count, 2 EN>40/FR≤40,
23 FR>40/EN≤40, 32 both), while **only 1 of 46 catalog substances exceeds 40**
in either language. The spec below therefore removes at the two index builders
(`buildIndex`, `buildMedicationIndex`) with a language-invariant predicate
`max(EN, FR) > 40` on the displayed label, which automatically cleans tabs,
search, hero counts and the Summary provider because they all consume
`buildEntries`. Snapshot files stay byte-untouched. One coordinator decision is
flagged (§C.1, §C.6 Q1): 42 of the 57 removed medicines exceed 40 only because
several individually short ingredients are concatenated; an “any single
ingredient > 40” predicate would remove only 15 medicines instead. Both count
sets are given so the coordinator can flip one helper if that is the intent.

---

## A. Name-length distribution

Length measure: JavaScript `.length` of the exact string the UI renders
(UTF-16 code units; every name here is BMP text, so Python `len()` on the JSON
values gives identical counts — verified by running the replication in Node
with the app's own `normalize()`/join logic, Appendix). Buckets: `≤25`,
`26–40`, `41–60`, `>60`. “>40” is always strict.

### A.1 Medicines — displayed (joined) name

Source of the rendered string: `buildEntries` sets
`name: entry.ingredients.map(item => item[english() ? 'en' : 'fr']).join(' + ')`;
that string is the `<h3>` in `renderMedication`, the Summary top-list name, and
the text the search index is built around. Counts per language over all
521 medication entries (424 single-ingredient, 97 multi-ingredient):

| Displayed joined name | Total | ≤25 | 26–40 | 41–60 | >60 | >40 | =40 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| EN joined | 521 | 429 | 58 | 18 | 16 | **34** | 3 | 1569 |
| FR joined | 521 | 371 | 95 | 33 | 22 | **55** | 6 | 1569 |
| max(EN, FR) per entry | 521 | 370 | 94 | 35 | 22 | **57** | 5 (max=40) | 1569 |

Cross-language split for the joined name: both >40: 32 · EN>40 & FR≤40: 2 ·
FR>40 & EN≤40: 23 · either >40: **57**. French ingredient names are
systematically longer (salt/hydrate qualifiers spelled out), so an EN-only
predicate and an FR-only predicate remove materially different catalogs
(§C.1).

By ingredient count, the 57 removed under `max>40` are: 5 single-ingredient,
and 52 multi-ingredient (28×2 ingredients, 17×3, 2×4, 1×5, 2×9, 1×15, 1×20).
The extreme tail is vaccine strain/serotype lists: the longest joined names
are 1569 chars (20-ingredient pneumococcal), 1176 (15-ingredient
pneumococcal), 716 (9-ingredient HPV), 420, 409, 387, 334, 286, 187 — these
are the “weird long names” motivating the simplify, and every one of them also
fails the alternative any-ingredient predicate except the concatenation-only
cases in §A.6.

### A.2 Ingredients — distinct ingredient names (context, not the predicate)

`data/medications.json` `ingredients` holds 544 distinct ingredients; per-ingredient
`en`/`fr` names also render (as `<h4>` headings inside medicine details for
multi-ingredient entries):

| Distinct ingredient name | Total | ≤25 | 26–40 | 41–60 | >60 | >40 | =40 |
|---|---:|---:|---:|---:|---:|---:|---:|
| EN | 544 | 462 | 26 | 10 | 46 | **56** | 1 |
| FR | 544 | 416 | 69 | 13 | 46 | **59** | 2 |
| max(EN, FR) per ingredient | 544 | — | — | — | — | **59** | — |

Cross-language: EN>40 & FR≤40: 0 · FR>40 & EN≤40: 3 · both >40: 56.
Important non-proportionality: the 46 distinct ingredients over 60 chars are
mostly vaccine strain antigens that occur inside very few medication entries.
Only **15 medication entries** contain at least one ingredient whose own name
(either language) exceeds 40 (5 single-ingredient + 10 multi-ingredient).
So “any-ingredient > 40” (§C.1 alternative) removes 15 medicines, while
“displayed joined name > 40” removes 57. The other 42 exceed 40 purely by
concatenation of individually ≤40 ingredient names.

### A.3 Substances — EN and FR labels in `data/metabolism.json`

Substance identity is the catalog association key (the FR label); the EN label
comes from `catalog.en.substances[normalize(key)]` (`substanceLabel()`), with
FR fallback. 46 distinct substances (26 `medicament`-only, 20 `psychoactif`-only,
0 mixed):

| Substance label | Total | ≤25 | 26–40 | 41–60 | >60 | >40 |
|---|---:|---:|---:|---:|---:|---:|
| FR key | 46 | 43 | 2 | 1 | 0 | **1** |
| EN label | 46 | 41 | 4 | 1 | 0 | **1** |
| max(EN, FR) | 46 | 41 | 4 | 1 | 0 | **1** |

By type: `psychoactif` (20): FR all ≤25 (20/20), EN 19 ≤25 + 1 in 26–40
(the expanded form of MDA), **0 over 40 in either language**.
`medicament` (26): FR 23/2/1/0, EN 22/3/1/0 across the four buckets, exactly
**1 over 40**: EN “Mercaptopurine, azathioprine, and thioguanine” (45) /
FR “Mercaptopurine, azathioprine et thioguanine” (43) — over 40 in *both*
languages, so every language variant of the predicate removes it.
Language-divergence cases for substances: EN>40 & FR≤40: 0 · FR>40 & EN≤40: 0 ·
exactly 40 in either language: 0. Next-longest substance labels:
“Fluorouracil and capecitabine” / “Fluorouracile et capécitabine” (29/29),
“Irinotecan (SN-38 metabolite)” / “Irinotécan (métabolite SN-38)” (29/29),
“MDA (methylenedioxyamphetamine)” EN 31 / FR 3.

### A.4 Top-level entry baseline (what the tabs count today)

Replicating `buildIndex` + `buildMedicationIndex` + `buildEntries` exactly
(verified in Node): 46 catalog substances; 20 medicament-only legacy
substances attach to a single-ingredient medicine and nest inside its card;
26 substances stand alone (6 `medicament` + 20 `psychoactif`).
Top-level entries today: **547 = 521 medicines + 26 standalone substances**;
tabs at zero filters: All 547 · Medicines 527 (521 + 6) · Psychoactive 20.

> Discrepancy flagged: `audit/2026-12-12-metabolism-rebuild-audit.md` §1.4
> states 23 attached / 23 standalone / 544 top-level. Executed replication in
> both Python and Node on the current files gives 20 / 26 / 547. Downstream
> must use 547 (and pin it by test), not hard-code the prior audit's 544.

The six standalone `medicament` substances today (EN labels): Ketamine,
Cannabidiol (CBD), Fluorouracil and capecitabine, Busulfan,
Mercaptopurine, azathioprine, and thioguanine (the only >40 substance),
Irinotecan (SN-38 metabolite). No removed-under-`max>40` single-ingredient
medicine attaches a legacy substance (verified: 0 cases), so filtering
medicines first does not resurrect any attached legacy card; and no claim gene
occurs only in removed medicines, so `relatedGenes` stays 64 either way
(§C.2).

### A.5 Representative long names (verbatim, public catalog names)

Single-ingredient names >40 (the underlying long ingredients; length = EN/FR):

1. `Antigenes de surface du virus de la grippe inactive souche b tokyo eis13 175 2025 souche analogue b tokyo eis13 175 2025 type sauvage` (133) / `Antigènes de surface du virus de la grippe, inactivé, souche b/tokyo/eis13-175/2025-souche analogue (b/tokyo/eis13-175/2025, type sauvage) ` (139, trailing space in data)
2. `Antigenes de surface du virus de la grippe inactive souche a missouri 11 2025 h1n1 pdm09 souche analogue a missouri 11 2025 ivr 279` (131) / FR 138
3. `Antigenes de surface du virus de la grippe inactive souche a darwin 1454 2025 h3n2 souche analogue a michigan 105 2025 san 049a` (127) / FR 137
4. `Virus de la grippe inactive fragmente souche a missouri 11 2025 h1n1 pdm09 souche analogue a switzerland 6849 2025 ivr 278` (122) / FR 131
5. `Antigene glycoproteine e du virus varicelle zona vzv recombinant avec adjuvant` (78) / `Antigène glycoprotéine e du virus varicelle-zona (vzv) (recombinant, avec adjuvant) ` (84)
6. `Polyoside de neisseria meningitidis de groupe w 135 conjugue a l anatoxine tetanique` (84) / `Polyoside de neisseria meningitidis de groupe w-135 conjugué à l'anatoxine tétanique` (84)
7. `Polyoside pneumococcique de serotype 22f conjugue a la proteine vectrice crm197` (79) / FR 79

Ordinary multi-ingredient joined names >40 although every ingredient is ≤40
(concatenation-only removals under the primary predicate):

8. EN `Beclomethasone dipropionate + Formoterol` (40) / FR `Dipropionate de béclométasone + Fumarate de formotérol dihydraté` (64)
9. EN `Alcool benzylique + Benzalkonium chlorure de + Chlorhexidine digluconate de` (75) / FR 79
10. EN `Polyethylene glycol 3350 + Potassium chloride + Sodium bicarbonate + Sodium chloride + Sodium sulfate` (101) / FR `Macrogol 3350 + Chlorure de potassium + Bicarbonate de sodium + Chlorure de sodium + Sodium sulfate` (99)

The ten longest *joined* displayed names (1569, 1176, 716, 420, 409, 387,
334, 286, 187, 101 chars) are vaccine strain/serotype concatenations and
item 10 above; they are not reproduced in full here (a 1569-char line helps
no reader) — they are the `' + '.join(...)` of the strain ingredients in
examples 1–7 and siblings, recomputable from `data/medications.json` with the
Appendix snippet.

### A.6 Edge cases

- **Exactly 40 (kept under strict `>40`)**: 5 medicine entries have
  `max(EN,FR) == 40`: `Insulin isophane + Insulin regular human` (EN 40 / FR 40);
  `Bensérazide (chlorhydrate de) + Lévodopa` (EN 38 / FR 40);
  `Chlorhexidine` (EN 13 / `Solution de digluconate de chlorhexidine` FR 40);
  `Sitagliptin` (EN 11 / `Chlorhydrate de sitagliptine monohydraté` FR 40);
  `Sodium valproate de + Valproic acid` (EN 35 / FR 40). No substance label is
  exactly 40. Distinct ingredients exactly 40: EN 1 (`Sodium
  dihydrogenophosphate de dihydrate`, FR 42 — its medicine's joined name is
  85/89, removed under both predicates), FR 2 (the Chlorhexidine/Sitagliptin
  ingredients above).
- **EN≤40 but FR>40**: medicines joined 23 (the FR-driven majority — e.g.
  example 8: EN exactly 40, FR 64); distinct ingredients 3. **FR≤40 but EN>40**:
  medicines joined 2; distinct ingredients 0; substances 0/0 both ways.
- **Multi-ingredient combos**: 97 medicines are multi-ingredient; 52 of the 57
  primary-predicate removals are multi-ingredient, and 42 of those 52 are
  removed by concatenation only (no ingredient >40). Kept multi-ingredient
  medicines under the primary predicate: 45.
- **Brand/alias rendering**: the `<h3>` is *never* a brand alias — it is always
  the joined ingredient name (medicines) or catalog label (substances).
  Medicine `aliases` (3979 alias items across entries; 233 items >40 chars;
  51 medicines have ≥1 alias >40, mostly package names) render only inside
  the collapsed details as “Also listed as …”. Substance aliases (29 items,
  max 38 chars, none >40) render on the card today. Aliases must **not** be
  part of the >40 predicate (they are invisible until opened, and package-name
  aliases would remove 51 otherwise-short medicines); but because aliases are
  in `searchText`, filtering the entry correctly makes its aliases unfindable.
- **Trailing spaces**: 44 FR ingredient names end with a space. Lengths above
  use the raw strings exactly as joined; verified that stripping whitespace
  changes no entry's >40 verdict (57 both ways), so the predicate can use the
  raw joined string a test recomputes the same way.
- **Entry keys**: the internal medicine key (`medicine:` + EN names joined with
  `+`, no spaces) is never displayed; the predicate is defined on the displayed
  `' + '`-joined strings per language, not on keys. Kept entries' keys are
  unchanged, so details open-state keys survive the filter (§C.4).

---

## B. Card structure inventory (today)

### B.1 Substance card (`renderCard`)

DOM order today:

1. `<header class="metabolism-card-head">`: mark initial (first letter of the
   displayed name), identity block — `<h3>` displayed label, purpose line
   (medicament substances only, ≤4-word catalog purpose), type tag
   (Medicine/Psychoactive), evidence badges (clinique/humain/laboratoire/voie)
   — and `renderSignal` (variant count + visually-hidden ranking note, or
   “No matching variant” / “Reference only”).
2. `helixSnpediaNote(...)` — gated note (see below), scope sentence included.
3. `helixPlainWords(substancePlain)` — catalog `plain` paragraph (EN/FR).
4. Aliases line (“Also listed as …”) when the substance has aliases.
5. `.metabolism-genes`: gene groups by role — role heading + gene count,
   gene-symbol chips (symbol, visually-hidden English gene name, variant-count
   badge), then per-gene variant groups: top 3 matched variant chips per gene
   + “+N”. **All** catalog genes render here, matched or not.
6. Sources footer (`renderSources`): linked source names.

SNPedia content on a substance card today: (a) the single gated card-level
note; (b) inside each variant chip, visually-hidden repute + ambiguous text +
the variant's SNPedia summary (`lang="en"`); (c) visually-hidden English gene
names (gene reference, not SNPedia prose). The plain-words block is catalog
copy, not SNPedia. Catalog clutter (non-SNPedia, all above the fold): evidence
badges, aliases line, unmatched-gene groups with role headings, sources
footer. There is **no `<details>` on substance cards today** — everything is
inline.

### B.2 Medication card (`renderMedication`)

DOM order today:

1. Header as above: mark, `<h3>` joined ingredient names, deduped purpose line
   (current language), Medicine tag (+ OTC tag when `otc`), claim-type evidence
   badges, `renderSignal`.
2. `.metabolism-ranks`: per-market linked chips — decorative FR/US flag image,
   country name, `#rank`, compact volume (boxes/fills), market year.
3. `helixSnpediaNote(...)` — gated note (§B.3).
4. `helixPlainWords(medicationPlain(entry, userData))` — top matched claim text
   (prefixed with gene/owning ingredient) or first claim by type order, else a
   generic catalog-association caveat sentence.
5. Impact section (`renderGeneImpact`, only with a profile and matched genes):
   heading, one row per matched gene — gene symbol, top-2 variant lines
   (rsID, input→matched genotype, magnitude, ambiguous warning) + “+N”, badges
   (effect-mention flag, CPIC level, claim-type), claim/fallback explanation
   text, and a “SNPedia” line quoting the first variant summary with text
   (ungated by name — this is the neutral per-gene note), plus the
   not-a-prediction note.
6. Remaining genes: `.metabolism-genes` with gene-symbol chips and variant
   groups (unmatched genes when an impact section exists; all genes otherwise).
7. `<details class="metabolism-details" data-details-key="medicine:…">`
   (“Pathways, genes & evidence”, collapsed by default): per-ingredient claim
   lists (`<h4>` ingredient name for multi-ingredient entries; claims ordered
   by type with type badge, claim text, and meta — gene, CPIC level, `pathway`
   shown as-is `lang="en"`, “From product label” badge for `fromLabel`, label
   route, source link — plus explicit missing-metabolism and missing-gene
   lines, DailyMed label link with label date, BDPM monograph link), aliases
   line, and a nested legacy `<details>` (“Earlier research sources”) wrapping
   the full legacy substance card.

SNPedia content on a medication card today: the gated card-level note (3), the
impact section's per-gene variant lines and quoted summaries (5), and nothing
SNPedia in the ranks/header. Clutter above the fold: ranks (flags/year/
volumes), claim-type badges, impact claim text, other-genes block. Already
collapsed (good): claim lists, pathway, from-label badge, CPIC levels, routes,
label dates, DailyMed/BDPM links, aliases, legacy card.

### B.3 The gated SNPedia note (both card kinds) and shared helpers

`helixSnpediaNote(variant, class, scope)` (`app.js`) renders nothing when
there is no summary; otherwise an attributed `SNPedia · gene · rsid` label, the
summary escaped with `lang="en"`, and the caller's scope sentence; ambiguous
variants show a warning instead of the quote. Gating lives in `metabolism.js`:
`cardSummary`/`summaryNamesSubstance` (substances) and `medicineNote`
(medicines) pick the highest-magnitude matched variant whose summary names the
card's own label/alias/brand (substring, ≥3-char words, diacritic-normalized,
parentheticals stripped). No profile, no matched variants, or no
name-mentioning summary ⇒ no note. Neutral gene notes are deliberately *not*
promoted to card level; they stay in the per-gene impact section (medicines)
or chip hidden text (substances). `helixPlainWords` is the shared bilingual
“In plain words” block; it must keep restating the tab caveat only.

### B.4 Details open-state, print, search (cross-cutting today)

- Open `<details>` state: module-level `openDetailKeys` Set keyed by
  `data-details-key`; `syncOpenDetails` runs before `results.innerHTML` is
  replaced and `restoreOpenDetails` after, so open state survives pagination,
  filtering, language and profile re-renders within the page session (memory
  only; a reload collapses everything). Medicine details key: the entry key
  (`medicine:<EN joined names>`); legacy nested details:
  `legacy:<entry key>`. Substance cards have no details today (no keys).
- Print (`theme.css` `@media print`): dark palette is force-reset to light,
  results collapse to one column, but there is **no rule forcing closed
  `<details>` open** — closed details content does not print. Today that means
  medicine claim lists already print only if opened, while all substance-card
  content (inline) prints. Moving substance content into details changes
  print unless §C.4 is implemented.
- Search (`cardsFor` / `buildMedicationIndex`): substance search text = key,
  EN label, types, aliases, purpose EN/FR, gene symbols/roles, matched variant
  rsIDs only (genotype/repute/summary were removed from the index in the
  rebuild, U9); medicine search text = aliases, ingredient keys, ingredient
  EN/FR names and purposes, genes, claim pathways. The placeholder promises
  “substance, medicine, brand, gene or rsID” (`language.js` `#metabolismSearch`,
  mirrored in `index.html`).

---

## C. Exact spec for the downstream UI cell

### C.1 The >40 predicate (primary recommendation + decision point)

Add one helper in `metabolism.js` (near `normalize`), used at both filter
points in §C.2:

```js
const MAX_DISPLAY_NAME_LENGTH = 40;
function exceedsDisplayNameLimit(enName, frName) {
  return Math.max(String(enName || '').length, String(frName || '').length)
    > MAX_DISPLAY_NAME_LENGTH;
}
```

- **Medicines**: `enName`/`frName` are the displayed joined names recomputed
  exactly as `buildEntries` renders them:
  `ingredients.map(i => i.en).join(' + ')` and the `fr` equivalent, from the
  snapshot ingredient objects. Remove the entry iff
  `max(len(EN joined), len(FR joined)) > 40` (strict; exactly 40 keeps the
  entry — §A.6 lists the five boundary entries).
- **Substances**: `enName` is `catalog.en.substances[normalize(key)] || key`,
  `frName` is the association key itself. Remove iff `max(...) > 40`.
- **Language rule**: either language triggers removal, independent of the
  current UI language. Justification from the data: FR joined names exceed 40
  for 55 medicines vs EN 34, with 23 FR-only cases — an EN-only predicate
  would keep 23 entries that FR users see as over-long, and the entry set
  would differ between EN and FR visits (and Summary counts with it). The
  max-rule makes one language-invariant catalog. For substances the rule is
  moot today (the single >40 substance exceeds in both languages) but keeps
  the two card kinds consistent.

**Decision point Q1 (coordinator)**: the primary predicate removes 42
multi-ingredient medicines whose every ingredient is ≤40 (e.g. the
Beclomethasone + Formoterol combination, EN 40 / FR 64). If the intent is
instead “remove entries containing a genuinely long *ingredient* name”, the
same helper shape with `any(len(i.en) > 40 || len(i.fr) > 40)` removes only
15 medicines (kept: 506; tabs All 531 / Medicines 511 / Psychoactive 20) and
keeps ordinary 2–3-ingredient combinations. The filter points, card spec and
tests below are identical either way — only the helper body and the pinned
counts change. Do not implement a third variant (e.g. current-language-only,
or truncating/renaming instead of removing) without coordinator sign-off:
truncation would invent display names and could collapse legally distinct
combinations into identical headings.

### C.2 Filter points — complete and consistent exclusion

Apply the predicate at the two index builders; everything downstream
(`buildEntries`, `cardsFor`, `countTabs`, search filtering in
`renderMetabolism`, hero stats, `summaryData`/`helixMetabolismSummary`)
consumes those indexes, so no other call site changes:

1. **Substances — `buildIndex()`**: before (or while) creating substance
   entries, skip every association whose substance fails the predicate
   (§C.1). Do *not* filter `catalog.genes` themselves:
   `rebuildGeneMatchingIndex()` iterates catalog genes directly, so gene
   symbols/rsIDs (including the two genes linked only by the removed
   Mercaptopurine/azathioprine/thioguanine substance in the substance index)
   keep matching variants exactly as today. `cardsFor` (standalone cards,
   `legacyCards`, substance `searchText`) and the `legacyDrugs` map in
   `buildMedicationIndex` are built from `substanceIndex`, so the removed
   substance can neither stand alone, nest as legacy, nor be found by search.
2. **Medicines — `buildMedicationIndex()`**: filter
   `medications.medications` by the predicate *before* the `.map(...)` that
   computes claims/genes/legacy/searchText, so removed medicines also do not
   attach legacy substances, contribute claim genes, or enter
   `medicationIndex`. (Verified no-ops today: no removed single-ingredient
   medicine attaches a legacy; no claim gene is lost, `relatedGenes` stays
   64.) Keep the `substancePurposes` loop over the full `medications.ingredients`
   dictionary unfiltered and before the filter — purposes are ingredient-level
   catalog data for standalone substances, not entries. Keep the existing
   `.sort(...)` after the map.
3. **No changes needed** in `countTabs` (counts the already-filtered
   `entries` base — the U1 same-base fix stays), `renderMetabolism` search /
   only-mine / advanced filtering, `renderProfile` hero stats (they count
   `entries`/matched genes; profile-dependent `withVariants` will drop by
   however many removed entries matched — intended), or `summaryData()`
   (`total`, `withVariants`, `top[3]`, the 12-entry note scan and
   `noteEntryName` all derive from `buildEntries`). Filtering only at render
   time instead would leak removed entries into the Summary provider and
   legacy nesting — that is the failure mode points 1–2 prevent.
4. **Coverage sentence**: `renderMetabolism` quotes snapshot `coverage`
   counters (494 ranked ingredients / 145 / 89 / 357) directly. Those are
   ingredient-level facts about the frozen snapshot, not entry counts; leave
   the code and the sentence untouched. (494 vs the post-filter Medicines tab
   469 are different units — ingredients vs entries — already true today:
   494 vs 527.)

**Snapshot files stay untouched**: `data/medications.json`,
`data/metabolism.json`, `data/medication_purposes.json`, and the unserved
build inputs (`data/medications_curated.json`, `data/medications_fda.json`).
The filter is display-layer only. All data-level tests therefore keep passing
unchanged: snapshot purposes == `medication_purposes.json` for all 544
ingredients (≤4 words EN/FR), `en` object parity (46/28/45), `plain` coverage
46/46, snapshot validation, and the three build inputs staying unserved.
Downstream must not “fix” long names by editing JSON (that would break
purposes-equality and rename ingredients in claims/search).

**Expected post-filter counts at zero filters (primary predicate)**:

| Tab / set | Today | After filter | Removed |
|---|---:|---:|---:|
| All entries | 547 | **489** | 57 medicines + 1 substance |
| Medicines tab | 527 | **469** (464 medicines + 5 standalone medicament substances) | 58 |
| Psychoactive tab | 20 | **20** | 0 |
| Standalone substances | 26 | 25 (5 medicament + 20 psychoactive) | 1 |
| Medicine cards | 521 | 464 (419 single + 45 multi kept) | 5 single + 52 multi |
| `relatedGenes` denominator | 64 | 64 | 0 |

Alternative any-ingredient predicate (§C.1 Q1): All 531 · Medicines 511 ·
Psychoactive 20 · medicines kept 506.

### C.3 SNPedia-first card structure (exact new section order)

Principle: the first body element of every card is SNPedia content *for that
card* (gated note, then matched-variant SNPedia lines/chips); plain-words
follows; everything catalog-only moves into the collapsed details. No text is
deleted — relocation only — and no SNPedia text is ever invented or ungated.

**Substance card** (`renderCard`), new DOM order:

1. Header (unchanged classes): mark, `<h3>` label, purpose line (medicament
   only), type tag, `renderSignal`. *Move:* evidence badges out of the header
   into details (item 5) — they are catalog evidence labels, not SNPedia.
2. `helixSnpediaNote(note, 'metabolism-snpedia', summaryScope)` — unchanged
   gating via `cardSummary`/`summaryNamesSubstance`; renders nothing when
   there is no profile, no matched variant, or no name-mentioning summary
   (reference-only browsing therefore shows no quote — correct, do not relax
   the gate to fill the space).
3. Matched variant groups (only when a profile matched variants in this
   substance's genes): reuse `renderVariantGroups` (top 3 chips per gene +
   “+N”; chips keep rsID/genotype/magnitude and the visually-hidden repute +
   ambiguous + `lang="en"` summary text). This promotes existing chip markup
   above the fold; it does not add new SNPedia text.
4. `helixPlainWords(substancePlain(card.key), 'metabolism-plain')` — unchanged.
5. New `<details class="metabolism-details" data-details-key="substance:…">`
   (key = `` `substance:${card.key}` ``, escaped; works for the synthetic
   legacy entry too since it derives from `card.key`, not from `entry`),
   summary “Catalog genes, evidence & sources” / FR equivalent via `t()`
   (new bilingual string — add to `language.js` only if the shell-pattern
   tests require it; the rebuild precedent puts new strings in `t()` in JS).
   Body, in order: aliases line (as today); evidence badges; the full
   role-grouped gene listing (`groupGenesByRole` + `renderGeneGroup` markup,
   but *without* duplicating variant chips — render matched genes' symbols/
   roles here and chips only in item 3, e.g. by passing variants-stripped gene
   objects to the details copy); sources footer (`renderSources`).

**Medication card** (`renderMedication`), new DOM order:

1. Header (unchanged): mark, `<h3>`, purpose line, Medicine/OTC tags,
   `renderSignal`. *Move:* claim-type evidence badges into details.
2. `helixSnpediaNote(note, 'metabolism-snpedia', noteScope)` — promoted above
   the ranks; gating via `medicineNote` unchanged.
3. `helixPlainWords(medicationPlain(entry, userData), 'metabolism-plain')` —
   unchanged (single matching pass, U2).
4. Impact section (`renderGeneImpact`) — unchanged and still above details:
   it is the per-gene SNPedia section (variant lines, quoted summaries,
   effect-mention flag, CPIC badge) with its not-a-prediction note. Its claim
   *explanation* text stays here because it explains the matched genes; the
   full per-ingredient claim lists stay in details (item 5).
5. Existing `<details class="metabolism-details" data-details-key=item.key>`
   — unchanged key and summary (“Pathways, genes & evidence”). Move into its
   body, in this order: (a) `.metabolism-ranks` block (flags, country, rank,
   volume, year — whole block, links unchanged); (b) claim-type evidence
   badges from the header; (c) the other-genes block (`.metabolism-genes` /
   `renderGeneGroup`) from item 6 today; (d) existing per-ingredient claim
   lists verbatim (ordering, missing-metabolism/missing-gene lines, pathway
   `lang="en"`, from-label badge, CPIC levels, routes, source links, label
   date, DailyMed/BDPM links); (e) aliases line; (f) nested legacy details
   wrapping `renderCard` (whose own new substance details nest inside — three
   levels is acceptable; labels stay distinct).

**No-profile / reference-only behaviour** (both kinds): the gated note and
matched-variant zones render empty strings (existing helpers), the impact
section renders nothing without a report, and the card collapses to header +
plain-words + the details disclosure. That is the intended simplify outcome
for catalog browsing; the catalog plain paragraph (substances) and the
generic caveat fallback (medicines) remain visible because they are catalog
copy, not SNPedia claims. Search with no profile still works over the
filtered indexes.

**Invariants the restructure must not break**: note gating + `lang="en"` +
`escapeHtml` at every sink; variant summaries only from matched variants
(never for unmatched/reference cards); `helixSafeHref` on every link;
`noteEntryName` attribution in the Summary provider; no inline `style=`
attributes or `.style.` writes (CSP); dark colors only via existing
`html[data-theme="dark"]` classes in `theme.css` (the reused
`.metabolism-details`/`.metabolism-variant-*` classes already have dark and
print entries — verify, don't add base-sheet dark colors); mobile order =
DOM order (grid results, U7).

### C.4 Details default state, persistence, and print

- **Collapsed by default**: emit no `open` attribute; `restoreOpenDetails`
  opens only keys the user opened this session. New substance details reuse
  the same mechanism (`syncOpenDetails`/`restoreOpenDetails` already walk all
  `details[data-details-key]`, including nested ones).
- **Keys**: substance `substance:<card.key>` (stable across languages and
  across standalone/legacy nesting); medicine key unchanged
  (`medicine:<EN joined names>`), so existing open medicine details keep
  their identity after the filter (kept entries' keys are untouched).
- **Print — decision required (Q2)**: today closed details do not print, and
  substance content is inline, so a naive move silently drops substance gene
  groups/sources/evidence from printouts. Recommended: add a print-only rule
  (in `metabolism.css` `@media print`, or the `theme.css` print block) that
  reveals details bodies in print, e.g.
  `.metabolism-details > :not(summary), .metabolism-legacy > :not(summary) { display: block !important; }`,
  keeping the existing light-reset rules applicable to the revealed content.
  If the coordinator instead wants print = above-fold summary only, that is
  an explicit information-loss-in-print choice versus today and must be
  recorded as such. Either way, verify in print preview (AGENTS matrix):
  light output, no dark leakage, one-column results.
  (Revealing closed details also lengthens medicine printouts versus today,
  where claim lists print only when opened — part of the same Q2 choice.)
- **No-info-loss note (screen)**: every element removed from above the fold
  remains in the DOM inside details, reachable by keyboard/screen reader via
  the native `<summary>`; counts in §C.2 are the only removals (whole entries
  over the name limit), and those are name-based catalog exclusions, not
  per-card deletions.

### C.5 Tests the downstream cells should add (repo pattern)

Follow `tests/test_metabolism_rebuild.py` (Python recomputation + string
presence via its `section()` helper + `node --check`), no JS DOM harness:

1. Recompute the predicate independently in Python from both JSON files
   (joined names per language; substance EN/FR labels) and assert the pinned
   counts: 57 medicines + 1 substance removed; tabs 489 / 469 / 20; medicines
   kept 464. (If Q1 flips the predicate, pin 15 / 506 / 531 / 511 / 20.)
2. String-presence: helper definition; filter applied in `buildIndex` and in
   `buildMedicationIndex` before its `.map`; `countTabs`/`summaryData`
   unchanged in shape (still consume `buildEntries`); snapshot files
   unmodified is already pinned by existing purposes/coverage tests — assert
   `data/medications.json` still has 521 entries / 544 ingredients in the
   existing medication tests (unchanged).
3. Card structure: substance card contains a `data-details-key` details with
   the genes/sources content and the SNPedia note + variant groups before it;
   medication card renders the note before the ranks and the ranks inside
   `.metabolism-details`; no `style=` introduced; new summary string present
   in both languages via `t()`.
4. Gates: `python -m unittest discover -s tests -v`, `node --check
   metabolism.js` (and `summary.js` only if touched — it should not be), plus
   the AGENTS manual matrix deltas: no-profile browse (cards show header +
   plain + details), synthetic-fixture analyze (gated note present on a named
   card, absent on an unnamed one; chips above details on substances; impact
   above details on medicines), EN↔FR (same entry set both languages — the
   language-invariance check), theme dark + print preview per §C.4 Q2,
   Summary tab parity (total/withVariants/top/note attribution on the
   filtered set), search for a removed medicine's ingredient fragment returns
   no such entry. Lighthouse target 1.0 on the personalized metabolism page
   per AGENTS (layout/DOM-order change).

### C.6 Risks and open questions

- **Q1 — Predicate scope (decision above all)**: joined-displayed (57
  medicines, incl. 42 concatenation-only ordinary combinations such as
  inhaler/bowel-prep/antiseptic combos) vs any-ingredient (15 medicines, only
  entries containing a genuinely long ingredient name, mostly vaccines).
  The joined rule is the literal “displayed label > 40” reading and is
  language-invariant; the any-ingredient rule preserves legitimate combos.
  Coordinator must pick before the UI cell implements; both are fully counted
  above.
- **Q2 — Print**: §C.4. Revealing closed details in print makes medication
  printouts longer than today's (claims today print only when opened);
  not revealing regresses substance-card print. Pick explicitly.
- **FR-bound catalogs**: under the max-rule, 23 medicines with EN ≤40 vanish
  for EN users too because FR exceeds 40 — correct for consistency, but the
  EN catalog is effectively bounded by French name lengths (salt/hydrate
  qualifiers). Surface this in the implementing cell's summary so it is a
  chosen, documented consequence, not a surprise.
- **Distinct medicines collapsing**: whole-entry removal never merges or
  renames entries, so no distinct ingredient sets collapse into one heading;
  but search-by-fragment changes: e.g. searching a short ingredient that only
  occurs in a removed combination returns nothing for that combination
  (other kept entries containing it still match). Acceptable under complete
  exclusion; do not add partial-match resurrection logic.
- **Summary parity**: guaranteed structurally (provider reuses
  `buildEntries`), but `total`/`withVariants`/`top[3]` numbers *will* change
  on profiles matching removed entries — downstream summary tests must pin
  the new derivation, not old totals, and `noteEntryName` must never name a
  removed entry (it cannot: the scan runs over filtered `withVariants`).
- **Hero denominator**: verified unchanged (`relatedGenes` 64; catalog gene
  matching untouched), but the hero “substances & medicines with variants”
  stat is entry-based and will drop accordingly on affected profiles.
- **Prior-audit count drift**: 544 (rebuild audit) vs executed 547 (§A.4).
  If any downstream test or doc hard-codes 544/527-era numbers, recompute
  from the files; counts in this audit were executed, not copied.

---

## Appendix — replication method (counts) 

Read-only one-offs over `data/medications.json` + `data/metabolism.json`:
- Medicines: per entry, `en = ' + '.join(ingredients[k].en)`,
  `fr = ' + '.join(ingredients[k].fr)` (the `buildEntries` display rule);
  buckets/strict->40 counts per language and on `max(en, fr)`; split by
  ingredient count and by any-ingredient->40; exact-40 entries listed.
- Ingredients: the 544 `ingredients` values' `en`/`fr` lengths directly.
- Substances: distinct association keys (FR) + EN label via
  `en.substances[normalize(key)]` (NFD, diacritic-stripped, lowercased —
  the app's `normalize()`), split by association type.
- Top-level baseline: literal replication of `buildIndex` /
  `buildMedicationIndex` legacy attachment / `buildEntries` entry assembly.
  Cross-checked in Node (app's own `normalize` regex) — identical results:
  46 substances, 20 attached, 26 standalone, joined >40 counts 57 max /
  34 EN / 55 FR. No profile/session/group data was read or used; all counts
  are catalog-level (zero-filter tab counts).
