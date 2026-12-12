# Agent guide — Helix

This file is for coding agents working on Helix. Read it before changing the project.

## What this project is

Helix is a local-only, single-user genome explorer. It imports a raw DNA text file or a
PLINK BED/BIM/FAM set, matches rsIDs and genotypes against a local SNPedia SQLite
snapshot, and presents the results in a browser UI. The metabolism tab adds a
substance-centric view over a curated gene/substance catalog and the user's analyzed
variants. The food tab explains food-related gene associations with optional details.
The origins tab estimates broad continental affinity from the combined
Kidd + Seldin ancestry panel and static reference frequencies.

Default URL: <http://127.0.0.1:4173>. The server binds loopback only by default; any
non-loopback bind requires the explicit `--allow-remote` flag and a clear warning.

## Non-negotiable constraints

1. **DNA data is sensitive.**
   - Never print, log, commit, upload, or expose genotypes, sample IDs, session
     contents, or the provider archives.
   - `23andme.zip`, `AncestryDNA.zip`, `FamilyTreeDNA.zip`, `data/profiles/`, and
     `data/sessions/` contain sensitive data. Do not add them to version control or copy
     them into responses.
   - Prefer a synthetic fixture in `tests/fixtures/` for demos and tests.

2. **Keep the app local.**
   - No analytics, telemetry, remote AI calls, CDNs, or third-party runtime scripts.
   - The only external requests are user-clicked source links (SNPedia, CPIC, FDA,
     PubMed, Reactome, etc.).
   - Do not weaken the loopback bind without an explicit user request. Non-loopback
     binds require `--allow-remote`; keep the warning about unauthenticated, unencrypted
     data exposure.

3. **Do not silently change scientific meaning.**
   - Raw text and PLINK inputs are treated as plus-strand.
   - SNPedia `StabilizedOrientation=minus` variants must be complemented before
     genotype lookup.
   - If both direct and complementary genotype pages exist, mark the finding
     `ambiguous`; never silently pick one.
   - SNPedia magnitude/repute are research annotations, not medical risk scores or
     enzyme-activity predictions.
   - The origins estimate is a coarse continental affinity from the combined Kidd +
     Seldin AISNP panel. Do not present it as a validated ancestry test, a genealogy, a
     nationality or a medical result. Skip palindromic A/T and C/G panel markers; count
     missing and unmapped markers instead of silently dropping them.
   - Keep the 95% bootstrap intervals and the note that they reflect panel coverage, not
     reference-frequency uncertainty. Nearest 1000 Genomes references are a similarity
     ranking within the leading group, never a country assignment.

4. **Preserve data licensing.**
   - SNPedia-derived data is CC BY-NC-SA 3.0. Keep attribution and license links.
   - HGNC names are CC0.
   - Metabolism source terms remain with their original sources.
   - There is currently no code license; do not invent one without the user's decision.

## Architecture

```text
index.html              single-page shell (report, summary, metabolism, food, origins, drawer, dialogs)
demo.html               redirects to index.html?demo=1 for the static synthetic demo
demo.js                 demo-only loader; disables upload/session controls and loads
                        data/demo-profile.json through window.helixLoadDemo()
demo.css                synthetic-demo banner styling
app.js                  analysis UI, report state, upload/analyze, i18n bridge,
                        profile bridge via window.getHelixProfile(), view router
language.js             EN/FR copy table and applyHelixLanguage()
theme.js                early auto/light/dark bootstrap and persisted UI preference
theme.css               theme picker, dark palette and print overrides
summary.js              summary tab: recap cards for report, metabolism, food, origins
summary.css             summary hero, recap cards, stats and origin bars
metabolism.js           personalized substance/catalog UI
metabolism.js also exposes window.helixMetabolismSummary() for the summary tab
metabolism.css          metabolism hero, substance cards, variant chips
food.js                 food/nutrition topic cards, evidence and optional details;
                        exposes window.helixFoodSummary() for the summary tab
food.css                food hero, category filters, topic cards and details
origins.js              origins tab: world outline, region bars, model check, panel table;
                        exposes window.helixOriginsSummary() for the summary tab
origins.css             origins hero, map, region bars and panel table
worldmap.js             generated Natural Earth world outline consumed by origins.js
assets/population-flags/  circle-flags SVGs for reference-population labels
assets/flags/           flag-icons SVGs for the medication ranking view
assets/helix-logo.svg   simple DNA-helix logo for the rail brand and the favicon
styles.css              report and shell styles
server.py               stdlib HTTP server, import, parsers, analysis, origins estimate
start-helix.bat         Windows launcher (restore DB, start, health-poll, open)
scripts/build_gene_reference.py
                        rebuilds data/genes/*.json from data/snpedia.sqlite
scripts/build_origins.py
                        rebuilds data/origins.json from Ensembl REST frequencies
scripts/build_world_map.py
                        rebuilds worldmap.js from public-domain Natural Earth outlines
scripts/extract_plink_profiles.py
                        streams single-sample BED/BIM/FAM triplets out of a large
                        multi-sample PLINK archive (data/profiles/, ignored)
scripts/build_demo_profile.py
                        rebuilds the synthetic demo fixture and data/demo-profile.json
scripts/build_medications.py
                        builds data/medications.json from explicit public inputs only;
                        reads data/medications_curated.json (+ data/medications_fda.json,
                        data/medication_purposes.json — build inputs, never served) and
                        validates before publishing
scripts/collect_medication_labels.py
                        optional build-time collector: queries public ingredient names
                        (openFDA/BDPM) into label caches; never sends genotypes
scripts/medication_label_facts.py
                        pure regex extraction of pharmacokinetic facts from supplied
                        label text, used by the medication build
tests/test_parsers.py   parser, orientation, origins, validation and data tests
tests/test_demo.py      demo payload, static assets, redirect and no-storage checks
tests/test_food.py      food catalog integrity, bilingual copy and static wiring tests
tests/test_summary.py   summary static wiring, router, language and dark/print tests
tests/test_medications.py
                        medication snapshot validation, ranks/purposes, HTTPS evidence,
                        and curated/FDA/purposes inputs staying unserved
tests/test_metabolism_rebuild.py
                        declared-rsid (D1) matching, claim provenance/rank-flag display,
                        summary note attribution, and dark/print wiring for the rebuild
tests/test_metabolism_simplify.py
                        >40 display-name exclusion and SNPedia-first card order with
                        collapsed catalog details, plus dark/print wiring for the simplify
tests/test_profile_extraction.py
                        PLINK profile extraction, anonymous FAM labels and bundle import
audit/2026-12-11-AUDIT.md          current audit, remediation status and residual risks
                        (prior audit: audit/2026-12-08-AUDIT.md; its §8 hourly prune
                        supersedes the §4 P1-3 "no periodic TTL" sentence — AUD-44/DOC-G)
data/snpedia.sqlite     216k-page SNPedia snapshot (large)
data/snpedia.sqlite.gz  compressed restore copy
data/genes/             generated per-letter gene detail partitions + index
data/metabolism.json    45 genes / 110 associations / 46 substances / bilingual labels
                        and plain-language copy, declared rsids on 4 genes
data/food.json          19 food/nutrition topics, 6 categories and bilingual source links
data/medications.json   generated bilingual medication/rank/evidence snapshot (only
                        medication file served by the static allowlist)
data/medications_curated.json / data/medications_fda.json
                        reviewed build inputs for scripts/build_medications.py;
                        must stay unserved (pinned by tests/test_medications.py)
data/medication_purposes.json
                        short bilingual "what it does" label per ingredient;
                        build input, must stay unserved
data/origins.json       168 AISNP markers + super-population and 1000 Genomes frequencies
data/demo-profile.json  precomputed synthetic report served by the GitHub Pages demo
tests/fixtures/demo-profile.txt
                        synthetic raw calls used to build data/demo-profile.json
data/snpedia_top500.json
                        compact fallback annotation sample
data/sessions/          runtime uploads (ignored, sensitive)
data/profiles/          local sample fixture (ignored, sensitive)
```

### Runtime flow

1. Browser POSTs a file to `/api/import`, sending the (URL-encoded) name in the
   `X-Helix-Filename` header; the server prefers that header and retains the
   `?filename=` query parameter only as a fallback.
2. `server.py` stores it under `data/sessions/<uuid>/`, extracts PLINK or parses raw
   text, validates it, and returns a session ID plus dataset metadata. A single-profile
   import is analyzed immediately; a multi-profile archive opens the chooser first.
3. Browser POSTs `{sessionId, datasetId, sampleIndex}` to `/api/analyze`.
4. `parse_plink_calls` or `parse_raw_calls` produces a calls map.
5. `analyze_calls` reads SNPedia variant pages, normalizes strand orientation, looks up
   genotype pages, and returns findings + summary. `estimate_origins` fits the imported
   plus-strand calls at the AISNP panel markers to five reference groups.
6. `app.js` stores findings in `findings`, renders the report, sets `lastReport`, and
   dispatches `helix-profile-updated`.
7. `metabolism.js` reads `window.getHelixProfile()` and renders the personalized
   substance cards. `food.js` reads the same profile and renders the food topics.
   `origins.js` reads the same profile and renders the map, region bars and marker
   table.
8. `summary.js` reads the same profile and the feature summary providers
   (`window.helixMetabolismSummary`, `window.helixFoodSummary`,
   `window.helixOriginsSummary`) to recap each tab. The providers reuse the feature
   views' matching logic; the summary tab must not reimplement or reinterpret it.
9. `/api/reset` removes one session; `/api/reset-all` removes all sessions (loopback
   peer only) and server exit, a startup prune, an hourly retention sweep on
   import/analyze, and a per-session age check on analyze clean up stale sessions.

### API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | `{local, snpediaIndex}` |
| POST | `/api/import` (`X-Helix-Filename`; `?filename=` fallback) | stream upload, validate, create session |
| POST | `/api/analyze` | `{sessionId, datasetId, sampleIndex}` → findings + origins estimate |
| POST | `/api/reset` | `{sessionId}` → delete one session |
| POST | `/api/reset-all` | delete all sessions |
| GET | static files | allowlisted UI/data files only |

All requests must carry a loopback `Host` header. POST requests must also come from the
same loopback `Origin` (when present) and include `X-Helix-Request: 1`; this is the
dependency-free CSRF guard. Keep `app.js` setting that header on every write.

CLI:

```powershell
python server.py
python server.py --port 4175
python server.py --host 127.0.0.1 --port 4173
# Non-loopback binds require the explicit --allow-remote flag.
python server.py --host 192.168.1.5 --allow-remote
```

## Important invariants

- `language.js` must be listed in `server.py`'s `STATIC_FILES`; without it, `window.t`
  and `window.applyHelixLanguage` are missing and most UI features fail.
- `theme.js` and `theme.css` must stay in `STATIC_FILES`. `theme.js` loads in `<head>`
  before the stylesheets so the saved or system theme applies before first paint, and
  sets `data-theme` on `<html>` plus the `theme-color` meta. Do not add an inline theme
  script: the CSP only allows same-origin scripts.
- Static serving is an allowlist. If you add a new JS/CSS/data file, add it to
  `STATIC_FILES` or the gene partition regex.
- The CSP is strict (`script-src 'self'`, `style-src 'self'`). Do not add inline scripts
  or inline style attributes without changing the policy deliberately. HSTS is
  deliberately absent (AUD-46): there is no TLS on loopback, and HSTS must not be
  added without TLS. Catalog/source links go through `helixSafeHref` in `app.js`
  (https/fragment/relative only, anything else degrades to `#`); sinks still
  `escapeHtml` the result — do not bypass it with raw catalog URLs.
- Raw text supports four-column and five-column layouts plus CSV/TSV. Keep both paths
  covered by tests.
- PLINK validation checks FAM, BIM, BED magic and exact BED size. Keep the line-count
  and size checks; they prevent silent genotype misalignment. Alleles are validated
  by set membership in `VALID_ALLELES` (exactly one of A/C/G/T, AUD-18) — never by
  substring membership in `"ACGT"`, which accepts multi-character "alleles".
- Zero-call raw imports are rejected by `raw_text_dataset`.
- Missing calls and unsupported non-SNV genotypes are counted separately in parser
  summaries (`missingCalls`, `unsupportedMarkers`). Keep that distinction so indels do
  not look like absent data.
- Every request is checked against the loopback `Host`; POSTs also require a same-origin
  `Origin` and the `X-Helix-Request: 1` header. Do not remove these guards. A
  non-loopback `--host` is refused unless `--allow-remote` is passed; the Host header is
  not a peer-address check or an authentication layer. `--allow-remote` is retained
  (AUD-01) with its expanded unauthenticated-plaintext warning: loopback is the only
  supported posture, and nothing about the flag may be documented or softened as safe
  remote access. Unsupported methods get `405` after the Host check, framework errors
  go through the `send_error` override with the same `SECURITY_HEADERS`, and
  import/analyze failures return generic client messages only — never exception text
  that can embed local paths or ZIP member names (AUD-16).
- Session/upload resource bounds (AUD-05/02/06, `server.py` constants): at most 16
  registered sessions and 2 concurrent imports (`429` beyond that), a 120-second
  per-operation idle socket timeout, and 24-hour retention enforced at startup, by
  the hourly sweep on import/analyze, and by a per-session age check on analyze (the
  sweep timestamp advances only after a successful prune). `SESSIONS_LOCK` guards
  the session map and directory deletion; analyze holds it through parsing and
  import re-checks the directory exists before registering (AUD-19) — keep that
  locking when touching session lifecycle code. `/api/reset-all` requires a loopback
  peer; a per-session secret for analyze/reset is a coordinated client+server future
  decision, not half-enforced optionally (see the `server.py` AUD-06 comment).
- The upload filename arrives in the `X-Helix-Filename` header (URL-encoded by
  `app.js`); the server prefers it and keeps `?filename=` only as a fallback, and
  `safe_filename` strips directories, falls back for empty/dot-only names, trims
  trailing dots/spaces, caps at 128 chars, and rewrites Windows reserved basenames
  (AUD-17/21). Dataset/sample payloads stay minimized: single-profile responses use
  the synthetic placeholder label, real FAM samples only for the chooser.
- ZIP imports enforce the entry-count, total-size, per-member and raw-candidate limits in
  `server.py`; extraction must keep using the shared byte budget. The per-file cap is
  enforced on bytes actually streamed in `extract_zip_member` (declared `ZipInfo`
  sizes are only a pre-check), and a duplicate PLINK stem+extension is rejected
  rather than silently last-wins (AUD-22).
- An archive larger than those limits is not silently expanded. Send the user to
  `scripts/extract_plink_profiles.py`, which streams the BED into single-sample
  triplets, writes anonymous `profile-N` FAM labels, and prints only counts and paths —
  never sample identifiers or genotypes.
- A single-profile upload is analyzed and shown immediately in the report; do not put a
  modal chooser in front of it. Keep the profile chooser for archives that contain more
  than one dataset or sample, and never auto-select a profile among several.
- Findings must retain both `inputGenotype` and matched `genotype`, plus
  `strandMatch`, `orientation` and `ambiguous`.
- The report state is memory-only. A page reload loses the personalized view; do not
  persist DNA data to localStorage/sessionStorage without an explicit privacy decision.
  Only non-DNA UI preferences (language, theme, hide-unfavorable) may be stored.
- The theme preference is `auto`, `light` or `dark` under `helix-theme`; only
  `theme.js` writes it. Auto follows `prefers-color-scheme` and reacts to system changes.
  Keep the Settings picker bilingual, keep print output light, and keep dark colors
  applied through `html[data-theme="dark"]` overrides in `theme.css`.
- The metabolism view is gene-level. Do not describe it as a validated enzyme-activity
  or drug-response prediction. Matching uses gene symbols and, where a catalog gene
  declares `rsids` (four genes, copied verbatim from `data/food.json`), those rsIDs;
  substance search indexes matched variant rsIDs only — not genotype, repute or
  annotation summary text.
- The metabolism catalog is presentation-filtered by displayed name length: an entry is
  excluded entirely when its displayed label exceeds 40 characters in either language
  (`max(EN, FR) > 40`, strict; exactly 40 is kept). For medicines the label is the joined
  ingredient names per language; for substances it is the EN label vs the FR key. The
  filter runs at the `buildIndex` / `buildMedicationIndex` index builders, so tabs,
  search, hero counts and the Summary provider share the one filtered catalog. Snapshots
  and purposes are untouched: `data/medications.json`, `data/metabolism.json` and
  `data/medication_purposes.json` stay unchanged, and gene matching itself is not filtered.
- Metabolism cards are SNPedia-first and collapsed by default: header, then the gated
  `helixSnpediaNote` (on substances the matched-variant groups when present; on medicines
  the gene-impact section when present), then the `helixPlainWords` block, then a collapsed
  `<details>` holding the catalog material (genes by role, evidence badges, aliases and
  sources; on medicines also the rank chips and per-ingredient claims). Gating, attribution
  and plain-words caveats are unchanged — relocation only, no new SNPedia text. Details
  carry no `open` attribute and closed details do not print; print shows the opened or
  above-fold content in the light palette.
- Medication claims are ingredient-specific. Keep metabolism, transport, clinical
  recommendations, regulatory associations and research evidence distinct. Display
  related profile findings at gene level and document evidence gaps. When the
  generated snapshot carries them, medicine details show the claim pathway (a single
  non-bilingual string, displayed as-is with `lang="en"`, never translated by
  invention), a from-label badge, and the product-label date; rank chips show a
  decorative FR/US flag beside the country/rank text and the market year when present.
- Every active ingredient carries a short bilingual `purpose` label (at most four
  words) from `data/medication_purposes.json`. Keep the labels factual and category
  level, e.g. "Antibiotic" or "Blood pressure", never a dose, benefit promise or
  medical advice.
- Build `data/medications.json` with `scripts/build_medications.py` from public inputs
  only. The optional label collector (`collect_medication_labels.py`, facts via the
  pure `medication_label_facts.py`) can query public ingredient names at build
  time. Serve only the generated medication snapshot from the static allowlist;
  `data/medications_curated.json`, `data/medications_fda.json` and
  `data/medication_purposes.json` are build inputs and must stay unserved.
- The food view is an educational catalog of research associations, not a diet plan, a
  diagnosis, a food-allergy test or a nutrient-target calculator. Keep the evidence
  labels, the per-topic caveat, the "no annotated variant" nuance, the rare-inborn-error
  note and the disclaimer. Do not turn an association into elimination, supplement or
  intake advice.
- Food personalization is gene-level and matches both the catalog's declared gene
  symbols and its rsIDs, because SNPedia pages sometimes use a neighbouring symbol.
  "No annotated variant" means no SNPedia genotype entry matched in the analyzed
  results, never that the allele is absent. Food copy and source links live in
  `data/food.json`; do not add personal genotypes to that file.
- Every food topic carries a bilingual `plain` paragraph: the gene impact in everyday
  words, shown above the optional detail. Keep it jargon-light and about mechanism only
  — no intake, supplement or elimination advice, and no claim the `summary`, `detail`
  or `caveat` does not already support.
- Every tab repeats that pattern: the shared `helixPlainWords` / `.plain-words` block
  puts an “In plain words” line on report findings, summary cards, metabolism
  substance/medicine cards and origins region cards. It must restate the tab’s existing
  caveat, never add a diagnosis, risk, dose or diet claim, and keep the label bilingual.
  Metabolism substance copy lives in the `plain` map in `data/metabolism.json` (one
  bilingual entry per substance, mechanism only, no genotypes); medicine copy is derived
  from the generated catalog claims. Do not put personal genotypes in that file.
- A shared `helixSnpediaNote` / `.snpedia-note` block quotes one SNPedia genotype entry
  on substance, medicine, food and summary cards. It only appears when the note names the
  card's own substance, medicine or topic (catalog label, brand alias or topic title), so
  a Plavix note reached through CYP2C19 never reads as a claim on an unrelated drug or
  food card. The metabolism summary provider returns `noteEntryName` — the entry the
  note was gated on — and the Summary card renders that name (escaped) only when a note
  exists, so the quote is never unattributed. Keep the SNPedia text attributed, marked
  `lang="en"`, and paired with the tab's own caveat; neutral star-allele notes stay in
  the per-gene detail.
- `food.js`, `food.css` and `data/food.json` must stay in `STATIC_FILES`. Keep every
  food topic and source bilingual and keep the evidence levels inside the declared set.
- The origins view is a coarse affinity estimate, not an ancestry test. Keep the
  Admixed American mixture caveat, the schematic world-outline caption and the "not a
  validated ancestry test" wording. The bootstrap intervals, stability and supported-
  component fields describe panel coverage and model resolution; do not relabel them as
  a validated ancestry result, a country assignment or a precise location. The panel
  order, region keys and frequency source in `data/origins.json` are reference data; do
  not add personal genotypes to that file.
- `origins.js`, `origins.css`, `worldmap.js` and `data/origins.json` must stay in
  `STATIC_FILES`. `worldmap.js` is generated from public-domain Natural Earth outlines;
  keep its schematic, non-political presentation.
- `summary.js` and `summary.css` must stay in `STATIC_FILES`. The summary tab is a
  recap only: it consumes the feature providers and the analyzed report in memory, and
  must not run a second analysis, add new claims, or persist DNA data.
- The nearest-reference flags are served through `FLAG_ASSETS` from
  `assets/population-flags/`. They label the 1000 Genomes reference populations, never
  the user's country, nationality or precise origin. Medication-country flags remain in
  `assets/flags/` and are served through `COUNTRY_FLAG_PATTERN`; in metabolism rank
  chips they are decorative (`alt=""`, `aria-hidden`) beside the country text, guarded
  to FR/US codes only so an unknown market code cannot emit a broken image.
- The view router in `app.js` owns tab visibility, rail active state, breadcrumbs and
  focus. Feature scripts react to `helix-view-changed` and must not toggle other views.
- Analysis keeps the view it started from: `analyzeProfile` must not rewrite
  `location.hash`, force Overview or move the scroll position. Every view stays where the
  person was after analysis and refreshes in place.
- The report card, the Summary, Metabolism, Food and Origins heroes show the dataset
  name only. Sample identifiers appear solely in the multi-profile chooser via
  `window.helixProfileLabel()`, which hides PLINK placeholder family IDs (`0`, `-9`).
- The origins estimate uses the raw plus-strand calls, consistent with the rest of the
  app; palindromic A/T and C/G markers are skipped because orientation is ambiguous.
  Markers that are invalid in the panel itself (allele count ≠ 2 or missing/
  non-numeric frequencies) use the separate `invalid` status/counter — never fold
  them into `palindromic` (AUD-27/DOC-E).
- Preserve the English `en` object in `data/metabolism.json`; the coverage test checks
  that every French substance, role and source has an English label. The `plain` map must
  cover every catalog substance with both languages and must not contain genotypes.
- Uploaded data remains unencrypted on disk (AUD-03): app-level encryption is a
  future user decision, not implemented; guidance is OS full-disk encryption plus a
  project folder ACL restricted to the owning account, never shared/synced folders.
  Duplication is minimized — a successfully imported ZIP container is deleted after
  extraction (extracted members are the datasets; a raw upload stays as its single
  dataset copy). Provider archives and `data/profiles/` may be present locally and
  gitignored (AUD-04/R-1): never commit or share them, and their consent/license
  documentation is a user decision still needed. Do not add background copying,
  syncing or logging of session contents.
- The SNPedia snapshot is opened read-only via `connect_snpedia_readonly`
  (`mode=ro`, AUD-48) under `closing(...)`; analysis must never create or modify
  `data/snpedia.sqlite` and must not leak connections on error paths.

## Commands

```powershell
# Run
python server.py
python server.py --port 4175

# Tests / syntax (CI pins Python 3.12 / Node 22; the documented Python >= 3.9
# minimum is launcher-checked but not CI-verified — AUD-42/DOC-C)
python -m unittest discover -s tests -v
python -m py_compile server.py scripts/build_gene_reference.py scripts/build_origins.py scripts/build_world_map.py scripts/build_medications.py scripts/collect_medication_labels.py scripts/medication_label_facts.py scripts/extract_plink_profiles.py scripts/build_demo_profile.py
node --check app.js
node --check demo.js
node --check language.js
node --check theme.js
node --check metabolism.js
node --check food.js
node --check origins.js
node --check summary.js
node --check worldmap.js

# Restore the reference database if only the .gz is present
python -c "import gzip,shutil; shutil.copyfileobj(gzip.open('data/snpedia.sqlite.gz','rb'), open('data/snpedia.sqlite','wb'))"

# Rebuild gene detail partitions (optional HGNC TSV supplies English names)
python scripts/build_gene_reference.py --hgnc PATH_TO_HGNC_COMPLETE_SET_TSV

# Rebuild the origins panel (network; caches Ensembl responses under scripts/.cache/)
python scripts/build_origins.py

# Rebuild the world outline used by the origins map (network only on first run)
python scripts/build_world_map.py

# Rebuild the synthetic GitHub Pages demo payload
python scripts/build_demo_profile.py

# Rebuild the medication snapshot (explicit public inputs only; the collector
# optionally queries public ingredient names at build time — see README)
python scripts/build_medications.py PATH_TO_PUBLIC_INPUTS
python scripts/collect_medication_labels.py data/medications.json PATH_TO_PUBLIC_INPUTS/labels.json --fr-output PATH_TO_PUBLIC_INPUTS/labels_fr.json
python scripts/build_medications.py PATH_TO_PUBLIC_INPUTS

# Extract one profile from a large multi-sample PLINK ZIP (writes data/profiles/)
python scripts/extract_plink_profiles.py PATH.zip --list-samples
python scripts/extract_plink_profiles.py PATH.zip --dataset NAME --samples 1,3,4 \
    --per-profile-zips --bundle data/profiles/profiles.zip
```

## Testing expectations

Before finishing a change:

1. Run `python -m unittest discover -s tests -v`.
2. Run the JS syntax checks.
3. Exercise the browser page with no profile, then import a synthetic fixture, analyze,
   open a finding drawer, switch language, open Settings, and check the summary recap,
   the metabolism, food (search, category, optional details and “Only my variants”) and
   origins tabs (map, percentages and marker table).
4. Switch Settings → Theme through Auto, Light and Dark, reload, and confirm the choice
   persists with no theme flash; check the report, drawer, summary cards, metabolism
   cards, food cards and origins map/table in dark, and confirm print preview stays light.
5. Confirm no console errors and no unexpected network requests.
6. Re-run Lighthouse if accessibility/layout changed; the target is 1.0 on the initial
   page, the summary, the personalized metabolism and food pages and the origins page.

Add tests for:
- changes to raw 4/5-column or CSV parsing;
- changes to PLINK validation or orientation/complement behavior;
- missing versus unsupported genotype accounting;
- new static assets, including the `theme.js`/`theme.css` allowlist entries and head
  load order;
- new metabolism data fields or labels;
- medication snapshot builds (validate/publish, ranks and purposes) and the
  curated/FDA/purposes inputs staying unserved;
- food catalog integrity (topic keys, categories, evidence levels, bilingual fields,
  gene/rsID matching and HTTPS source links) and the food static/router wiring;
- PLINK profile extraction: sample selection, streamed BED rows, anonymous FAM labels,
  per-profile and combined bundles, and truncated-set rejection;
- origins panel integrity, estimator behavior (palindromic/missing/unmapped markers,
  probability normalization, chromosome-block intervals, bootstrap stability, BIC
  component selection) and new origins data fields;
- summary static/router/language wiring and its feature summary providers, so the recap
  cannot drift from the full tabs;
- the generated world outline regions, the `worldmap.js` static allowlist entry and the
  vendored flag assets in `FLAG_ASSETS`;
- session cleanup/reset/prune behavior, including retention on analyze, the
  session/import quotas, idle socket timeout, and loopback-only `reset-all`;
- Host/Origin/CSRF guards and ZIP extraction limits;
- the CI workflow in `.github/workflows/ci.yml` if you change commands or runtimes.

## Code conventions

- Python: stdlib only, type hints where useful, small parser/analyzer functions,
  parameterized SQL, no logging of DNA content.
- JavaScript: classic scripts (no build step), strict-ish incremental style, escape all
  dynamic HTML with `escapeHtml`, use `t(en, fr)` for UI copy, keep profile state in
  `app.js` and expose it only through `window.getHelixProfile()`.
- CSS: preserve the Helix visual language (green/teal, serif headings, white cards),
  keep focus-visible styles, contrast, reduced-motion behavior and responsive layout.
- i18n: update both `language.js` copy and dynamic `t()` strings. For metabolism data,
  update the `en` map in `data/metabolism.json` when adding French entries. Food topics
  use per-field `{en, fr}` objects in `data/food.json`; both values are required.
- Never add a dependency just for a small utility; this project is intentionally
  dependency-free.

## Common pitfalls

- Adding a file but forgetting `STATIC_FILES` → 404 in the browser.
- Adding a POST fetch/XHR without `X-Helix-Request: 1` → 403 from the local server.
- Accepting an arbitrary Host/Origin on the local server → DNS-rebinding/CSRF exposure.
- Treating PLINK as plus-strand but forgetting SNPedia minus orientation → inverted
  genotypes.
- Reading a 5-column AncestryDNA file as a 4-column file → zero calls.
- Accepting a BIM/FAM header or missing BED size check → silent misalignment.
- Calling `applyHelixLanguage` in a dialog and forgetting to restore the loaded report
  state.
- Adding a card/control without `aria`/focus handling or mobile layout.
- Forgetting `theme.js`/`theme.css` in `STATIC_FILES`, moving `theme.js` out of `<head>`,
  or adding an inline theme script that the CSP blocks. Setting dark-only colors in the
  base stylesheets instead of the `html[data-theme="dark"]` overrides in `theme.css`.
- Letting the dark palette leak into print preview; printed reports stay light.
- Printing or committing sample IDs, uploads, session directories, or provider ZIPs.
- Reporting SNPedia magnitude as medical risk or enzyme activity.
- Describing a food association as a diet plan, a nutrient target, a supplement
  recommendation, an allergy diagnosis or a personal risk. Keep the food evidence
  labels and caveats.
- Matching food genes only by SNPedia's `gene` field; also match the catalog's aliases
  and rsIDs, and never phrase “no annotated variant” as allele absence.
- Forgetting `food.js`/`food.css`/`data/food.json` in `STATIC_FILES`, or writing personal
  genotypes into the food reference file.
- Presenting the origins world outline as a political map, a precise location or the
  percentages/BIC components as a validated ancestry test; the map is schematic and the
  Admixed American reference is a mixture.
- Forgetting `origins.js`/`origins.css`/`worldmap.js`/`data/origins.json` in
  `STATIC_FILES`, or toggling views from a feature script instead of the shared router.
- Duplicating feature matching in `summary.js` instead of using the summary providers, or
  letting the summary add claims the source tab does not make.
- Emitting inline `style` attributes in generated HTML; the CSP blocks them. Set widths
  through the CSSOM (as `origins.js` and `summary.js` do).
- Adding a 1000 Genomes reference flag without registering its code in `FLAG_CODES`
  (`server.py`) and `referencePlaces` (`origins.js`) → a 404 or missing icon.
- Sending a personal genotype through `scripts/build_origins.py` or
  `scripts/build_world_map.py`; they build reference data only.
- Replacing `worldmap.js` without updating its Natural Earth public-domain attribution
  in `THIRD_PARTY_NOTICES.md`.

## Definition of done

- The app runs locally without console errors.
- The change is covered by a test or a documented manual verification.
- Sensitive data was not printed, committed, uploaded, or newly persisted.
- English and French UI strings are both updated.
- The theme preference stays a non-DNA UI preference, Auto follows the system, and the
  dark palette covers the report, drawer, dialogs, metabolism, food and origins without
  changing the light or print output.
- The food tab keeps its evidence labels, source links, “no annotated variant” nuance,
  rare-inborn-error note and disclaimer; no personal genotype is added to
  `data/food.json`.
- The change does not weaken static-file allowlisting, CSP, loopback binding, upload
  limits, PLINK validation, or strand handling.
- The origins estimate keeps its panel provenance, bootstrap intervals, stability and
  component caveats, mixture caveat and schematic world-outline wording; no personal
  genotype is added to reference data. The nearest-reference list normalizes the
  listed similarities to a 100% total while keeping its "not an ancestry share"
  wording and flag caveat; the split is a proportion within that list, not an ancestry
  composition, and flags never assign a country.
- README/AGENTS.md and `audit/2026-12-11-AUDIT.md` (the current audit) are updated if the
  architecture, commands, user-facing behavior or residual risks changed. Test and
  syntax-check counts live in that audit's remediation/verification section — do not
  hard-code a count in README/AGENTS that will go stale (AUD-43/DOC-D).
