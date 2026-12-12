# Metabolism tab — current-state audit and mega-rebuild spec

- Cell: `cell-kwm29z-mxko8j83gwy` (epic `cell-kwm29z-mxko8j7rnv7`, coordinator BrightDawn)
- Agent: QuickWolf · Date: 2026-12-12 · Path-discovery / docs-only cell — no code or data changed.
- Method: read `AGENTS.md`, `metabolism.js`, `metabolism.css`, `index.html` (shell),
  `language.js`, `summary.js`, `app.js` (shared helpers/profile bridge), `theme.css`
  (dark/print), `server.py` (`STATIC_FILES`/CSP), `scripts/build_medications.py`,
  `scripts/medication_label_facts.py`, `scripts/collect_medication_labels.py`,
  `tests/test_medications.py`, `tests/test_parsers.py` (MetabolismDataTests),
  `tests/test_summary.py`, `tests/test_theme_static.py`, `tests/test_audit_regressions.py`;
  counted shapes in `data/metabolism.json`, `data/medications.json`,
  `data/medication_purposes.json`, `data/food.json`, `data/genes/*.json` and checked
  existence/size only for `data/medications_curated.json` / `data/medications_fda.json`.
- Privacy: counts, key names and code structure only. No genotypes, sample IDs, session
  contents, provider archives, or claim texts are quoted anywhere below.

## 0. Verdict in one paragraph

The tab is structurally sound and unusually honest about evidence gaps: gene-level
wording, a no-profile state, per-ingredient typed claims, missing-evidence lines, a
coverage disclosure, shared plain-words/SNPedia-note blocks, and a summary provider
that reuses the same matching code are all present and test-pinned. The rebuild should
therefore be a **presentation-and-gaps rebuild, not a data invention exercise**: fix one
real counting bug, surface fields that already exist in the generated snapshot but are
never displayed (claim `pathway`, `fromLabel`, label date, substance aliases, market
year, FR/US flag assets), activate the already-written gene `rsids` matching path for
the four genes where an in-repo public input already declares an rsID, and tighten two
meaning risks (magnitude styling and summary-note attribution). Anything that would add
new medical claims — broader rsID lists, guideline prose, transporter/HLA gene rules —
is flagged below as **needs new external sourcing / coordinator decision** and is not
part of Phase 1.

---

## 1. Current architecture and state

### 1.1 Wiring

- Shell is static in `index.html`: `#metabolismView` (header, `#metabolismProfile`,
  explorer with search/sort/tabs/“Only my variants”/advanced medicine filters/status/
  results/pagination/coverage `<details>`, closing note), loaded after
  `language.js`/`app.js` (`theme.js` in `<head>` before CSS, `theme.css` last).
- `metabolism.js` (IIFE, ~1114 lines) lazily fetches exactly two files in parallel:
  `./data/metabolism.json` and `./data/medications.json`; gene display names come from
  the shared `geneReference` promise in `app.js` (fetch of `data/genes/index.json`,
  failure-resolving to `{}`, so a missing index degrades names only).
- Profile state is read only through `window.getHelixProfile()` (`app.js`:
  `{findings, report: lastReport}`, memory-only). The tab re-renders on
  `helix-view-changed` (when it is the active view) and on `helix-profile-updated`;
  it never toggles other views (router stays in `app.js`) and never persists DNA data
  (no `localStorage`/`sessionStorage` in `metabolism.js`).
- Open `<details>` state survives re-renders via a `Set` keyed by `data-details-key`.

### 1.2 Hero (`#metabolismProfile`, `renderProfile`)

- No report → empty hero (“Make this page personal”) with a button that clicks the
  shared `#fileInput`. With a report → dataset name only
  (`report.dataset?.name`, escaped; no sample label), a “Show my variants” toggle
  button mirroring the checkbox, a PERSONALIZED badge, and four stats:
  genes-with-variants / related-gene total, variants in these genes,
  entries-with-variants, highest SNPedia magnitude. The hero note states these are
  SNPedia research annotations, “not a prediction of your enzyme activity or medical
  advice” (EN/FR). The magnitude stat gets an amber `attention` treatment at ≥2.

### 1.3 Matching (gene level)

- `collectUserData(findings)` builds `byGene` (canonical symbol → findings) and a
  relevant-findings set. Symbol resolution upper-cases finding gene symbols and maps
  them through `geneSymbolIndex`; rsID resolution maps lower-cased rsIDs through
  `geneRsidIndex`. Variants per gene are sorted by magnitude desc, then rsID.
- Indexes are built from three sources: metabolism catalog genes (canonical + comma/
  slash-split symbol parts), any `match`/`aliases`/`alias` fields on catalog genes,
  any `rsids`/`rsid` fields on catalog genes, plus medication claim genes registered
  as symbols only (`relatedGenes`).
- **Dormant path (verified):** shipped `data/metabolism.json` gene objects contain
  only `role` and `associations` — no `match`/`aliases`/`rsids` keys on any of the 45
  genes. The alias/rsID branches in `rebuildGeneMatchingIndex()` therefore never fire
  today; matching is symbol-only. This mirrors `food.js` deliberately (comment in
  code), but the data side was never populated.
- Related-gene universe = 45 catalog genes ∪ 37 distinct medication-claim genes =
  **64 symbols** (19 claim-only). Claim-only genes match by symbol only.

### 1.4 Entries, cards, explorer

- `buildIndex()` inverts the catalog into 46 substance entries
  (`types`, per-gene `role`/variants/sources/evidence, `aliases` from the optional
  5th association element — present on 72/110 associations).
- `buildMedicationIndex()` maps 521 medication entries × 544 ingredients: purposes
  (medication snapshot first, then `catalog.substancePurposes` overrides), merged
  claim/legacy genes, a normalized search text, and a legacy attachment — a
  single-ingredient medicine whose EN/FR name matches a medicament-only legacy
  substance absorbs that substance’s genes and nests its card under “Earlier research
  sources”; the legacy card is then excluded from top-level entries. By count:
  26 medicament-only legacy substances, **23 attached**, 3 standalone; plus 20
  psychoactive substances → **23 standalone substance cards + 521 medicine cards =
  544 top-level entries**. Multi-ingredient medicines (97) never attach a legacy card.
- Substance card: mark initial, name, purpose (medicament type only), category tag,
  evidence badges (`clinique/humain/laboratoire/voie`), signal count, SNPedia note,
  plain-words block, genes grouped by role with variant chips (top 3/gene + “+N”),
  aggregated source footer. Association aliases are used in search and note-gating
  but **not displayed**.
- Medicine card: ingredient names, deduped purpose line, Medicine/OTC tags, claim-type
  badges, market rank chips (FR boxes / US fills, linked to the market source),
  SNPedia note, plain-words block, per-gene impact section (see §1.5), remaining
  catalog genes, and a `<details>` with per-ingredient claim lists (flat per
  ingredient; gene, CPIC level, route, source link), explicit missing-metabolism and
  missing-gene lines, DailyMed label / BDPM monograph links, aliases, legacy card.
- Explorer: multi-term normalized search, sort (`relevance` = has-variants →
  altered-gene count → impact → psychoactive-first → name; `impact`; `name`;
  `usage` = market rank), category tabs (All/Medicines/Psychoactive with counts),
  “Only my variants”, advanced medicine-only filters (market FR/US, evidence type),
  reset-filters, 24 per page pagination, status live region, coverage `<details>`
  whose sentence is built from snapshot `coverage` counters.

### 1.5 Ranking and the “altered” heuristic (display only)

- `geneImpact` scores a gene by `(1 + highest SNPedia magnitude + 0.5·min(n−1,3)) ×
  claimSignificance`, where significance is `max(claim-type weight, CPIC-level
  weight)` (`levelWeight A3 B2 C1.4 D1`; guideline 1.6, regulator 1.3, metabolism 1,
  transport 0.9, research 0.6; pathway-only fallback 0.6). Comments correctly label
  this display ranking, not an activity/risk prediction — but see §2: one comment
  says magnitude is “deliberately not used” for the *altered flag*, while magnitude
  *is* used for the *score*; the two uses are easy to conflate when editing.
- `variantAnnotationMentionsEffect` is a regex heuristic over the English SNPedia
  summary (negated-normal first, then normal/typical suppression, then effect words;
  `repute=bad` forces true) that only orders/icons rows (“SNPedia annotation mentions
  an effect”). Magnitude is not used there. It is a language heuristic, not
  phenotyping — UI badge and note say so.
- `bestRank` = selected-market rank, else min(FR, US) with missing = 301 (RANKS=300),
  used for `usage` sort and index ordering only.

### 1.6 Plain-words and SNPedia-note blocks

- Shared helpers live in `app.js`: `helixPlainWords(text, class)` (bilingual
  “In plain words/En termes simples” label, escaped) and `helixSnpediaNote(variant,
  class, scope)` (attributed `SNPedia · gene · rsid` label, `lang="en"` summary,
  scope sentence; ambiguous variants show a warning instead of the quote).
- Substance plain copy: `catalog.plain[key]` (see §1.7). Medicine plain copy:
  `medicationPlain(entry, userData?)` returns the top matched gene’s catalog claim
  text prefixed with the gene (multi-ingredient: owning ingredient), else the first
  claim by type order (metabolism → transport → guideline → regulator → research),
  else a generic catalog-association caveat sentence. **Buglet:** `renderMedication`
  calls `medicationPlain(entry)` without its already-computed `userData`, so the
  helper silently re-derives matching from `getHelixProfile()` — same result today,
  two matching passes and a divergence risk tomorrow.
- SNPedia-note gating: `summaryNamesSubstance` / `medicineNote` only pick a variant
  whose summary contains (substring, ≥3 chars, diacritic-normalized) a word from the
  card’s own key/EN label/aliases (substance) or ingredient/brand names (medicine).
  Highest-magnitude candidate wins. Neutral gene notes stay in the per-gene impact
  list. This is the AGENTS scoping rule implemented in code.

### 1.7 Data shapes and counts (reference data only)

`data/metabolism.json` — keys `genes, sources, en, plain, substancePurposes`:

| Measure | Value |
|---|---|
| Genes | 45 (each only `role` + `associations`) |
| Associations | 110 (45 `medicament`, 65 `psychoactif`); tuple len 4 ×38, len 5 ×72 (5th = alias string) |
| Evidence (assoc[2]) | laboratoire 61, humain 18, voie 17, clinique 14 |
| Distinct substances | 46 (26 medicament-only, 20 psychoactive-only, 0 mixed) |
| Roles / sources | 28 distinct roles; 45 sources `{name, url}` |
| `en` object | substances 46, roles 28, sources 45 (exact parity, test-pinned) |
| `plain` map | 46/46 substances, every entry exactly `{en, fr}`, ≥80 chars each (test), 0 rsID-like strings found |
| `substancePurposes` | only 6 entries (the medicament legacy substances not already covered via the medication snapshot; test-pinned) |

`data/medications.json` (generated, `version: 1`) — keys
`version, markets, ingredients, medications, coverage, sources`:

| Measure | Value |
|---|---|
| Medications / ingredients | 521 / 544 (97 multi-ingredient, 13 OTC) |
| Markets per medication | FR+US 134, FR-only 166, US-only 166, neither 55; markets `{mapped, unresolved, year, source, unit}` (+US `excludedEquipment`) |
| Claims total | 440 — metabolism 199, guideline 114, regulator 88, transport 33, research 6 |
| Claims with gene / with en+fr text / with level / with route / `fromLabel` / with `pathway` | 284 / 326 / 113 / 118 / 122 / 15 (pathway values are single strings, on metabolism claims only) |
| Per type | metabolism: gene 43/199, text 199/199 · guideline: gene 114/114, **text 0/114**, level 113/114 (A80 B15 C18; 1 without level) · regulator: gene+text 88/88 · transport: gene+text 33/33 · research: gene+text 6/6 |
| Ingredients with `purpose` / `label` / `monograph` | 544 / 263 / 335 (`label` = `{source, route, date}` on all 263) |
| Ingredients with zero claims | **326 of 544 (60%)** |
| Coverage counters | rankedIngredients 494; withMetabolism 145; withGeneEvidence 89; withProductReference 357 |
| Snapshot `sources` | 5 keys (`bdpm, cpic, meps, openMedic, rxnorm`) — never rendered |

Build inputs (exist, **not served**, pinned by tests): `data/medications_curated.json`
(34.5 KB; keys `claims` 36 names/42 claims, `names` 72, `frNames` 113, `frPackages` 5,
`usNames` 4, `otc` 13, `preciseRxNormNames` 2), `data/medications_fda.json`
(118 KB; 229 ingredients, 301 claims — regulator 142, metabolism 110, transport 49;
`pathway` on 60), `data/medication_purposes.json` (544 entries, exactly the ingredient
set, EN/FR each ≤4 words — max observed 4, test-pinned). No generator for the curated/
FDA inputs exists in-repo; they are maintained inputs.

### 1.8 Build pipeline (`scripts/build_medications.py`, stdlib only)

- Input contract: an explicit inputs directory containing `rxnorm.zip`, `meps.zip`
  (MEPS HC-254A fixed-width), BDPM directory (`CIS_bdpm.txt`, `CIS_CIP_bdpm.txt`,
  `CIS_COMPO_bdpm.txt`, `NB_2025_cip13.CSV.gz`), `cpic.sql.gz`, and optional
  `labels.json`/`labels_fr.json` caches. It additionally always reads the in-repo
  `data/medications_fda.json` and the curated/purposes defaults (overridable flags).
  **None of the external inputs-directory files are in this repo**, so the snapshot
  cannot be regenerated from repo contents alone today.
- Claims merge order per ingredient: curated claims → FDA claims → CPIC guideline
  pairs (only `usedforrecommendation`, single-RxNorm resolution, level kept only for
  A/B/C/D combos) → DailyMed label facts and/or BDPM French facts (only when no
  metabolism claim exists yet from curated/label paths). Ingredients are emitted only
  for ranked-top-300-per-market ∪ CPIC ∪ OTC groups — which is why most FDA-input
  claims (e.g. pathway on 60) never reach the snapshot (15 survive).
- `validate()` fail-closes publication: complete 1..300 ranks per market, unique
  ingredient groups, EN+FR names, purpose present + ≤4 words/language, every evidence
  `source` direct HTTPS (no userinfo), claim types ∈ the 5-type set, HGNC-shaped gene,
  gene **required** for guideline/regulator/research/transport (metabolism may omit
  it), EN/FR text parity (both or neither). `publish()` writes via temp-file + atomic
  replace only after validation. It does **not** recompute or check `coverage`, claim
  duplicates, or that snapshot purposes equal `medication_purposes.json` (the test
  suite pins the last one).
- `medication_label_facts.py` is deliberately narrow: sentence must name the
  ingredient and positively assert its own transformation; interaction/uncertainty
  sentences are skipped; `in vitro` → `research`, else `metabolism`. Its gene regex
  covers only `CYP…|UGT…|CES1/2|NAT1/2` — transporters and other pharmacogenes
  (e.g. ABCB1/SLCO/DPYD/TPMT/HLA-style symbols, named here as *classes* only) cannot
  be extracted. `collect_medication_labels.py` (build-time only, ingredient names
  only, never genotypes) queries openFDA pharmacokinetics for single-substance
  matches and the BDPM pharmacokinetics section for monograph ingredients into
  unserved label caches.

### 1.9 Summary provider

`window.helixMetabolismSummary()` (async, awaits catalog load) →
`summaryData()` reuses `collectUserData` + `buildEntries` + the same
`cardSummary`/`medicineNote` gating, returning `{hasProfile, total, withVariants,
geneCount, relatedGeneCount, variantCount, maxMagnitude, note, top[3]{name, kind,
types, variantCount, maxMagnitude, alteredGenes}}` sorted by altered/impact/count/
magnitude. `summary.js` consumes it via `settle(window.helixMetabolismSummary?.())`
and renders stats + top-3 + `helixSnpediaNote(data.note, …)` + a counts-based
plain-words sentence. No matching is reimplemented in `summary.js`. The returned
`note` payload carries rsid/gene/summary/magnitude/repute/ambiguous but **not the
name of the entry it was picked from**, so the summary card shows a quoted note
without saying which substance/medicine it names.

### 1.10 Static serving, CSP, theme, print, a11y

- `server.py` `STATIC_FILES` includes `metabolism.js`, `metabolism.css`,
  `data/metabolism.json`, `data/medications.json` (and only that medication file);
  curated/FDA/purposes are absent (test-pinned). CSP is `script-src 'self';
  style-src 'self'` etc.; no HSTS (deliberate, AUD-46).
- `metabolism.js` emits zero `style=` attributes and zero `.style.` writes; all
  dynamic HTML is escaped (`escapeHtml` on names, genes, rsIDs, genotypes, claim
  text, levels, routes, class interpolations, `data-details-key`, titles), and every
  catalog/market/claim URL goes through `escapeHtml(helixSafeHref(url))` with
  `target=_blank rel=noopener noreferrer`. `helixSafeHref` (app.js) allows only
  https/fragment/relative.
- Dark: `theme.css` has an extensive `html[data-theme="dark"]` block for the hero,
  explorer, cards, chips, badges, impact rows, claims, ranks, coverage (base colors
  stay light in `metabolism.css`). Print: `@media print` in `theme.css` force-resets
  metabolism surfaces to light, including a catch-all descendant color rule.
  Reduced-motion is handled globally in `styles.css` (single block), not in
  `metabolism.css`.
- A11y present: labelled search/sort/selects, `role=status` result count, tabs as
  `aria-pressed` buttons in a labelled group with focus restore, visually-hidden
  variant-chip details (not title/aria on spans), `lang="en"` on English quotes,
  focus-visible outlines, pagination focus management. Known weak spots in §2.

---

## 2. Invariant-by-invariant gap analysis (vs AGENTS.md)

Status: **Met** / **Partial** (mostly right, one concrete weakness) / **Gap** (wrong
or missing). Severity is for the rebuild, not a claim that users are harmed today.

| # | Invariant | Status | Evidence and gap |
|---|---|---|---|
| 1 | Gene-level only; never enzyme-activity/drug-response prediction | **Partial** | Wording is everywhere correct (hero note, impact note, page note, hedged “annotation mentions an effect” badge). Weaknesses: section heading “How your genes may affect this medicine”, altered-first ordering, and the amber hero magnitude stat can still be *read* as an effect ranking; and the magnitude comment pair (§1.5) invites future conflation. Severity: medium (meaning). |
| 2 | Ingredient-specific claims; metabolism/transport/guideline/regulator/research distinct; gaps documented | **Partial** | Data model + `validate()` enforce the 5 types and the VKORC1-style distinction (test-pinned for 3 ingredients). UI: claims are one flat list per ingredient (badges distinguish, no grouping); four never-surfaced distinctions — `pathway` (15), `fromLabel` (122), label `date` (263), coverage of guideline claims with **no text at all** (114/114, rendered as generic “see linked source”) — blur provenance. Missing-metabolism/gene lines are exemplary and must be kept. Severity: medium. |
| 3 | Bilingual `purpose` ≤4 words for every active ingredient | **Met** | 544/544 in snapshot, EN+FR, max 4 words; snapshot == `medication_purposes.json` (test); legacy-only substances covered by the 6-entry `substancePurposes` (test). `validate()` fails publication without it. |
| 4 | Only `data/medications.json` served; curated/FDA/purposes unserved | **Met** | `STATIC_FILES` contains only the snapshot; two tests pin the three build inputs’ absence; `metabolism.js` fetches only `metabolism.json` + `medications.json`. |
| 5 | `plain` map: EN+FR for every substance, mechanism only, no genotypes | **Partial** | Data: perfect 46/46 both languages. Test: length ≥80 + rsID/genotype regex only — it cannot catch dose/risk/diagnosis wording or a bare two-letter genotype token. Editorial discipline is currently the only guard. Severity: low–medium (test strengthening, §4). |
| 6 | English `en` object preserved (substances/roles/sources) | **Met** | Exact set parity with catalog (46/28/45), test-pinned in `test_parsers.py`. |
| 7 | `helixSnpediaNote` only when the note names the card’s own label/alias/brand | **Partial** | Substance + medicine gates implemented and scope-paired; shared helper suppresses quotes for ambiguous variants. Weaknesses: word-substring heuristic (≥3-char words) can false-positive on generic words; **summary provider loses the entry name**, so the summary card’s note is unattributed to any displayed entry. Tests pin function/string presence, not gating behavior. Severity: medium. |
| 8 | `helixPlainWords` restates the tab caveat, adds no new claim | **Partial** | Substance copy is mechanism-only catalog text. Medicine copy is *derived from catalog claims* (allowed by AGENTS) but functions as a claim paraphrase with gene prefix, not a pure caveat restatement; it is bounded by claim text and falls back to a caveat sentence. The `medicationPlain(entry)` call-site recompute (§1.6) is a coherence risk, not a wording violation today. Severity: low. |
| 9 | Summary must not reimplement matching | **Met** | `summary.js` calls the provider; provider reuses `collectUserData/buildEntries/cardSummary/medicineNote`. Minor: provider returns fields summary ignores (`hasProfile`, `maxMagnitude`, per-top `alteredGenes`) — harmless API surface, document rather than remove blindly. |
| 10 | STATIC_FILES / CSP / no inline styles / escapeHtml / helixSafeHref | **Met** | See §1.10. All four metabolism assets in allowlist; CSP unchanged by any proposed Phase-1 change; zero inline styles in generated HTML; every sink escaped or numeric. Rebuild must preserve this (tests exist in `test_audit_regressions.py` for safe-href sinks). |
| 11 | Dark / print / a11y | **Partial** | Dark + print coverage is broad and test-pinned for key classes. Gaps: (a) ranking explanation lives only in a `title` attribute on `.metabolism-signal` (mouse-only); (b) results use CSS `columns: 2`, so visual order (down columns) diverges from DOM/keyboard order; (c) any *new* class in the rebuild needs dark+print entries or it will regress silently. Severity: low–medium. |
| 12 | (Discovered) Internal counting consistency | **Gap** | `countTabs`: “All” and “Medicines” counts come from the search/only-mine/advanced-filtered set, but **“Psychoactive” counts from the full unfiltered entry list** — denominators disagree whenever any filter is active. Concrete, user-visible, trivially fixable. |
| 13 | (Discovered) Search index surprise | **Partial** | Substance `searchText` includes each matched variant’s input/matched genotype, repute and full English summary, although the placeholder promises “substance, medicine, brand or gene”. Harmless in-memory, confusing in use; rsID search is worth keeping, genotype/summary text is not promised. |
| 14 | (Discovered) Snapshot integrity beyond `validate()` | **Partial** | `coverage` counters are computed in `build()` but never rechecked by `validate()` or tests; a hand-edited/generated snapshot could understate gaps (currently: 145/494 metabolism, 89/494 gene evidence — the honest numbers the UI quotes). Add a recomputation test (§4), no data change. |

Not gaps (checked): hero shows dataset name only (no sample label); no-profile and
catalog-load-failure states exist with retry; advanced filters are medicine-only by
design and labelled as such; `geneReference` failure cannot blank the tab;
`loadPromise` clears on failure so Retry works; pagination clamps after filtering.

---

## 3. Mega-rebuild spec (Phase 1 — in-repo fields only)

### 3.0 Principles and hard boundaries

1. **No new medical claims.** Every added display string must come from a field
   already in `data/metabolism.json`, `data/medications.json`, `data/food.json`
   (for D1 copying), or existing bilingual UI copy patterns.
2. **No snapshot regeneration in Phase 1.** `data/medications.json` stays byte-frozen
   unless the coordinator supplies a complete inputs directory (§5, Q1). Phase 1 UI
   consumes fields already present in the frozen snapshot.
3. **No new static files.** Phase 1 adds no JS/CSS/data file; `STATIC_FILES`, CSP,
   script order, and `index.html` shell stay untouched. FR/US flag SVGs already exist
   (`assets/flags/fr.svg`, `assets/flags/us.svg` — the only two) and are already
   served via `COUNTRY_FLAG_PATTERN`.
4. Classic scripts only, stdlib Python only, `t(en, fr)` for every new UI string,
   `escapeHtml` + `helixSafeHref` at every sink, no inline styles (CSSOM/classes
   only), memory-only profile state, dark colors only via `theme.css`
   `html[data-theme="dark"]` + print resets for any new class.

### 3.1 Data changes (exact)

**D1 — `data/metabolism.json`: populate the dormant rsID path for 4 genes.**
For each catalog gene below, add one key `rsids` (array) whose sole element is copied
verbatim from the `rsids` list declared for the same symbol in `data/food.json`
(in-repo public input; downstream cell must copy from the file, this audit does not
reproduce the identifiers):

| Gene (already a catalog gene) | `rsids` addition |
|---|---|
| `ADH1B` | copy of its food.json `rsids` (1 entry) |
| `ADH1C` | copy of its food.json `rsids` (1 entry) |
| `ALDH2` | copy of its food.json `rsids` (1 entry) |
| `CYP1A2` | copy of its food.json `rsids` (1 entry) |

- Food.json declares `match: [<symbol itself>]` for all four — i.e. **no alias
  widening exists in-repo**; do not add `match`/`aliases` keys (the symbol is already
  registered by `registerCatalogGene`). Adding `rsids` only is the minimal diff that
  exercises `geneRsidIndex` for real.
- No other gene gains `rsids`/`match` in Phase 1. Overlap check performed for this
  audit: food.json has 25 gene entries / 25 distinct symbols; intersection with the
  45 catalog genes is exactly the four above; intersection with the 19 claim-only
  genes is empty — claim-only genes stay symbol-matched (see §5, Q2 for the broader,
  explicitly deferred option).
- `plain`, `en`, `sources`, `associations`, `substancePurposes`: **unchanged**.
  Existing tests must keep passing unmodified except the new D1 assertions (§4);
  in particular `test_english_labels_cover_catalog` reads only `role`, so a new
  `rsids` key is compatible.

**D2 — `data/medications.json`, `data/medication_purposes.json`,
`data/medications_curated.json`, `data/medications_fda.json`: no changes in Phase 1.**
The snapshot already carries every field Phase 1 displays (§3.2). In particular do
not hand-edit the snapshot, and do not “rescue” the 45 FDA-input pathway claims or
other dropped FDA claims into the snapshot — that is a build-scope decision (§5, Q3).

### 3.2 UI changes (exact, numbered for downstream assignment)

**U1 — Fix tab counts (`metabolism.js`, `countTabs`).** Count all three tabs from
the same filtered base (`meds` in current code, i.e. after search + only-mine +
advanced filtering): `all = base.length`, `medicament`/`psychoactif` = type counts
within that base. Acceptance: with a search term active, All = Medicines +
Psychoactive + (entries of neither type — currently none by construction, keep the
code honest rather than asserting the sum); tab numbers never exceed the status line.

**U2 — Single matching pass for medicine plain copy (`metabolism.js`).**
`renderMedication` must call `medicationPlain(entry, userData)` with the
`userData` it already receives. Delete the helper’s implicit re-derivation fallback
(or keep it only as a defensive `userData || collect…` with a comment that card
rendering always passes it). No wording change.

**U3 — Surface claim provenance in medicine details (`metabolism.js`).**
Within each ingredient’s claim list, in `claim-meta`:
(a) if `claim.pathway` present, render it as escaped text in a `lang="en"` span
(snapshot stores it as a single non-bilingual string; do not invent a translation);
(b) if `claim.fromLabel`, add a badge reusing `evidence-badge claim-metabolism`-style
classes with bilingual text “From product label / Issu de la notice” via `t()`;
(c) under the existing DailyMed source line, if `ingredient.label.date` present,
append it escaped as-is after an en-dash (no date parsing/reformatting).
Claim grouping: order each ingredient’s claims by the existing `claimOrder`
(metabolism, transport, guideline, regulator, research); preserve the existing
missing-metabolism line first and missing-gene line after claims. No claim text is
altered, added, or dropped — rendering order and three existing fields only.

**U4 — Show substance aliases (`metabolism.js` + reuse CSS class).** On substance
cards, if the (already indexed) alias set is non-empty, render one line reusing the
existing `.metabolism-aliases` markup pattern (“Also listed as …”) with the joined
aliases escaped. Data source: association 5th elements already in the catalog.

**U5 — Market rank flags (`metabolism.js`, `metabolism.css`, `theme.css`).**
In each rank chip, before the country text, insert
`<img class="metabolism-rank-flag" src="assets/flags/fr.svg" alt="">` (or `us.svg`)
built from the existing market code lower-cased (codes are the `FR`/`US` keys already
in the snapshot; serve path already allowlisted by `COUNTRY_FLAG_PATTERN`).
`aria-hidden="true" focusable="false"`, keep the surrounding `helixSafeHref` link and
all text. CSS: fixed square size (e.g. `width:14px;height:14px;border-radius:3px`,
`flex:0 0 auto`) in `metabolism.css`; add the class to both the dark block and the
print reset list in `theme.css` (backgrounds/colors must not leak into print).

**U6 — Accessible ranking explanation (`metabolism.js`).** Remove reliance on the
`title` attribute in `renderSignal`: put the existing bilingual sentence (“Ranked by
gene impact: SNPedia magnitude, affected genes and evidence strength.”) into a
`visually-hidden` span inside the signal element. Keep the title attribute or drop
it — the accessible text is the requirement, not the tooltip.

**U7 — Results layout order (`metabolism.css`).** Replace
`.metabolism-results { columns: 2; … }` (and the 920px `columns: 1`) with a grid:
two equal columns, `align-items: start`, one column under 920px. DOM order becomes
visual order for pointer, keyboard, and screen readers. Card class
(`break-inside` etc.) otherwise unchanged; verify print (theme print block) still
resets colors for grid children. This is the only layout change; Lighthouse target
per AGENTS (1.0 on the personalized metabolism page) applies.

**U8 — Hero magnitude de-emphasis (`metabolism.js`).** Remove the conditional
`attention` class from the highest-magnitude hero stat (keep the number and the
adjacent hero note verbatim). Rationale: §2 #1. Coordinator-confirm item (§5, Q4).

**U9 — Search index hygiene (`metabolism.js`, `cardsFor`).** Build substance
`searchText` from catalog terms (key, EN label, types, aliases, purpose EN/FR,
gene symbols/roles) plus matched variants’ rsIDs only. Remove genotype, repute and
summary text from the index (they remain displayed on cards/chips). Medication
`searchText` is already catalog-only — leave unchanged.

**U10 — Summary note attribution (`metabolism.js` provider + `summary.js`).**
`summaryData()` returns the picked entry’s `name` alongside `note` (new provider
field `noteEntryName`, taken from the entry already being iterated — no new data).
`summary.js` metabolism card renders that name (escaped, reusing the existing
`summary-item-name` class in a list/line above the note) only when `note` exists.
Do not extend `helixSnpediaNote` in `app.js` for this; do not add matching logic to
`summary.js`. Keep all existing provider fields (back-compat).

**U11 — Comment truth-up (`metabolism.js`, comments only).** Clarify the two
magnitude uses where future editors will look: ranking score uses magnitude as a
display-ordering input; the “mentions an effect” flag deliberately ignores magnitude
and reads summary/repute language. Also document that `levelWeight` currently
receives only A/B/C from the frozen snapshot, and make `claimSignificance` robust to
combo levels (`A/B`, `B/C`, `C/D`, which `validate()` permits): map a combo to the
mean of its component weights. Code-only; no snapshot claim changes.

**U12 — Coverage provenance (optional, same cell as U3).** In the existing coverage
`<details>`, after the counters sentence, add one provenance line built only from
existing snapshot fields: `version` and the `sources` map values (`cpic`, `meps`,
`openMedic`, `rxnorm`, `bdpm`) as plain escaped text — **text only, no fabricated
links** (several values are dataset identifiers, not URLs). If the coordinator
prefers zero new surface here, U12 can be dropped without affecting U1–U11.

### 3.3 Files downstream cells touch (proposed assignment)

Coordinator to map these onto owned-file sets; logical grouping only — this audit
assigns no cell ownership beyond its own file.

| Group | Files | Work |
|---|---|---|
| DATA | `data/metabolism.json` | D1 only (4 genes × `rsids`) |
| UI-CORE | `metabolism.js`, `metabolism.css` | U1, U2, U3, U4, U5 (markup/CSS), U6, U7, U8, U9, U10 (provider half), U11, U12 |
| UI-SUMMARY | `summary.js` | U10 (render half only) |
| THEME | `theme.css` | U5/U7 dark+print entries for `.metabolism-rank-flag` and grid children if needed |
| LANG/SHELL/SERVER | `language.js`, `index.html`, `server.py`, `app.js` | **No Phase-1 change expected** (all new strings are `t()` in JS; flags already served; `STATIC_FILES`/CSP unchanged). Touch only if a string-presence test proves a shell string was missed |
| BUILD | `scripts/build_medications.py`, `scripts/medication_label_facts.py`, `scripts/collect_medication_labels.py`, `data/medications.json` + inputs | **Frozen in Phase 1** (§3.1 D2). Optional future cell only per §5 Q1/Q3 with coordinator-supplied inputs |
| TESTS | `tests/test_parsers.py`, `tests/test_medications.py`, `tests/test_summary.py`, `tests/test_theme_static.py` (+ `tests/test_audit_regressions.py` only if a new safe-href sink is added) | §4 |

### 3.4 Explicitly out of Phase 1 (needs new external sourcing or a decision)

- **Broader rsID/alias lists per gene** (e.g. deriving from `data/genes/*.json`
  partitions, which cover all 64 union genes with 2,961 variant entries total, max
  913 for a single gene — counts only). This is in-repo *material* but a new
  editorial/matching-semantics decision with file-size and licensing review; not D1.
- **Any new claim text** for the 114 textless guideline claims, the 155 claims
  without gene, or the 326 zero-claim ingredients — requires CPIC/FDA/label sourcing
  and review, i.e. a supplied inputs directory + rerun of the existing builder.
- **Widening `medication_label_facts` gene regex** beyond CYP/UGT/CES/NAT — changes
  evidence generation; only meaningful with fresh label caches from
  `collect_medication_labels.py` against public label APIs at build time.
- **New purposes or plain paragraphs** for any substance/ingredient — editorial
  sourcing, and purposes are already complete (544/544).
- **A JS behavior-test harness** (see §4) — tooling decision for the coordinator.

---

## 4. Test plan (for the downstream test-owning cells)

Follow the repo’s existing pattern (Python unittest + string-presence pins +
`node --check`), and add, at minimum:

1. **`tests/test_parsers.py` (MetabolismDataTests)** — D1: for the four named genes,
   `gene["rsids"]` equals the food.json `rsids` for the same symbol (read both files
   in the test; never hard-code identifiers); assert no other catalog gene gained
   `rsids`/`match`/`aliases` keys; existing en/plain/association tests unchanged.
2. **`tests/test_medications.py`** — (a) recompute `coverage` from snapshot
   ingredients using the builder’s ranked-set definition and assert equality with
   stored counters (pins 494/145/89/357 honestly); (b) string-presence for U3
   (`claim.pathway`, `fromLabel` badge copy, `ingredient.label.date`), U5
   (`assets/flags/`, `metabolism-rank-flag`), U4 (substance “Also listed as” path);
   (c) assert `assets/flags/fr.svg` and `us.svg` exist and match
   `COUNTRY_FLAG_PATTERN`; (d) snapshot still validates, purposes still ≤4 words and
   equal to `medication_purposes.json`, three build inputs still unserved.
3. **`tests/test_summary.py`** — provider exposes `noteEntryName` alongside `note`;
   summary renders it escaped via the existing class; summary still contains no
   `collectUserData`/`buildEntries`/matching reimplementation and no storage APIs.
4. **`tests/test_theme_static.py` / `test_audit_regressions.py`** — `.metabolism-rank-flag`
   present in both dark and print blocks of `theme.css`; grid classes for
   `.metabolism-results` present and `columns: 2` absent from `metabolism.css`;
   any new safe-href sink (U5 img is not a link; rank link unchanged) covered.
5. **Syntax gates** (AGENTS commands): `python -m unittest discover -s tests -v`,
   `py_compile` for the three medication scripts (unchanged but gate anyway),
   `node --check` for `metabolism.js` and `summary.js` (plus `app.js` if touched —
   it should not be).
6. **Manual browser matrix** (document results in the implementing cell’s summary;
   synthetic fixture only, e.g. `tests/fixtures/` demo profile — never a real profile):
   no-profile load → empty hero + catalog renders; analyze synthetic fixture →
   hero stats, SNPedia-note gating visible on a named card and absent on an unnamed
   one; search by substance/brand/gene/rsID; filters (Only mine, market, evidence)
   incl. tab-count consistency under search (U1); sort orders; pagination + details
   open-state persistence across page turns; EN↔FR switch (all new strings);
   theme Auto/Light/Dark + print preview (flags, pathway, badges light in print);
   Summary tab parity (counts and attributed note). Re-run Lighthouse on the
   personalized metabolism page (U7 layout change) targeting 1.0 per AGENTS.
7. **Known limitation to state in the implementing summary:** the repo has no JS
   DOM/behavior harness, so U1/U2/U9/U11 correctness beyond string-presence rests on
   the manual matrix. If the coordinator wants behavioral JS tests, that is a
   separate tooling decision (§5, Q5) — do not half-build one inside Phase 1.

---

## 5. Risks and open questions for the coordinator

- **Q1 — Snapshot regeneration inputs.** Rebuilding `data/medications.json` needs an
  inputs directory (`rxnorm.zip`, `meps.zip`, BDPM CIS files + `NB_2025_cip13.CSV.gz`,
  `cpic.sql.gz`, optional label caches) that is not in the repo. Who supplies and
  versions it? Until then the snapshot is frozen and Phase 1 must not touch the
  builder or the snapshot. Related provenance risk: `medications_curated.json` /
  `medications_fda.json` have no in-repo generator; how are they reviewed/updated?
- **Q2 — Broad rsID matching.** Phase 1 activates rsID matching for 4 genes × 1 rsID.
  The partition-derived option (2,961 variant entries over 64 genes) would change
  matching semantics from “catalog-declared variants” to “any SNPedia variant listed
  for the gene”, grow `metabolism.json`, and needs CC BY-NC-SA attribution review.
  Approve, defer, or reject explicitly — downstream cells must not improvise it.
- **Q3 — Dropped FDA claims.** The builder only emits ingredients in ranked/CPIC/OTC
  groups, so most FDA-input claims (incl. 45 pathway-bearing ones) are discarded.
  Is the ranked-only scope intentional product design (top-300 relevance) or an
  accident to fix in a future build cell with supplied inputs? Phase 1 U3 displays
  only pathway data that survived (15 claims).
- **Q4 — Intentional micro-changes needing a yes:** U8 (remove amber magnitude
  emphasis), U9 (search no longer matches genotype/summary text), U7 (columns →
  grid), U12 (optional provenance line). All are small, reversible, and behavior-
  visible; all are flagged here rather than buried.
- **Q5 — JS behavior testing.** Accept string-presence + manual matrix (repo status
  quo), or fund a minimal Node/DOM harness as its own cell? This determines how
  strongly U1/U9/U11 can be regression-pinned.
- **Q6 — Guideline claim prose.** 114 guideline claims carry gene+level+source but
  no EN/FR text, so medicine details show a generic fallback and
  `medicationPlain` must skip them. Writing faithful bilingual guideline summaries
  is external editorial sourcing (CPIC) — confirm it stays out of scope.
- **Q7 — Effect-heuristic regex.** `variantAnnotationMentionsEffect` reads English
  SNPedia summaries with hand-built patterns. Phase 1 keeps it (U11 only clarifies
  comments); any expansion to new effect language is a meaning change needing its
  own review and tests. Confirm no cell “improves” it opportunistically.
- **Residual risk if Phase 1 is skipped:** the tab-count bug (U1) and unattributed
  summary note (U10) are the only user-visible correctness issues found; the rest
  is unrealized value in existing fields, not breakage. If resources force a cut,
  ship U1 + U2 + D1 + tests and defer the rest.
