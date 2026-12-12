# 04 — Tests / Scripts / Data audit (2026-12-11)

Scope: fresh full audit of `tests/`, `scripts/*.py`, `data/*.json` integrity,
`STATIC_FILES` completeness, and `.github/workflows/ci.yml` vs AGENTS.md.
Report only; no code was changed. No real genotypes, sample IDs, or session
contents are reproduced here — test evidence is counts and file paths only.

Method note: swarm bootstrap ran first (`swarmmail_init` as WildStar,
`swarmmail_reserve` on this file only). `hivemind_find` returned 0 results
(fallback), `skills_list` returned none; audit continued regardless.

## Evidence run (executed, not assumed)

| Command | Result |
|---|---|
| `python -m unittest discover -s tests -v` | **119 tests ran, OK, exit 0, 2.670s, 0 failures/errors/skips locally** |
| `python -m py_compile server.py` | exit 0 |
| `node --check` × 9 (`app.js demo.js language.js theme.js metabolism.js food.js origins.js summary.js worldmap.js`) | **9 pass / 0 fail** |
| Extra (in-memory `compile()`, no files written): `server.py` + 8 `scripts/*.py` + 6 `tests/test_*.py` | 15/15 compile OK |

Per-module test counts (sum = 119, matching the run):

| Module | Tests | Classes |
|---|---:|---|
| `tests/test_parsers.py` | 62 | RawText, Plink, Orientation, MetabolismData, OriginsEstimator, OriginsPanel, WorldMapBuilder, StaticAsset, Payload, Security, ArchiveLimit, SessionPrune |
| `tests/test_medications.py` | 13 | MedicationCatalog |
| `tests/test_summary.py` | 13 | SummaryStaticAsset |
| `tests/test_food.py` | 12 | FoodCatalog, FoodFixture, FoodStaticAsset |
| `tests/test_profile_extraction.py` | 10 | ProfileExtraction |
| `tests/test_demo.py` | 9 | DemoAsset |

No failing test names to redact: the suite was fully green locally (the local
SNPedia snapshot is present, so the two `skipUnless` food tests ran rather
than skipped — see M1).

## Findings, severity-ranked

No High findings. Nothing in scope fails today; the issues below are
assurance gaps where a future regression would not be caught, plus doc drift.

### Medium

**M1 — CI green ≠ local full coverage: 2 food tests silently skip without the snapshot.**
`tests/test_food.py:107` and `tests/test_food.py:125` are
`@unittest.skipUnless(SNPEDIA_DB.exists(), …)`. The snapshot is deliberately
untracked/ignored (`.gitignore:9-11`), and `git ls-files` confirms the tracked
data/scripts/tests set (56 paths) contains no `data/snpedia.sqlite`. So in CI
(`.github/workflows/ci.yml:20-21`, plain `unittest discover`) those two tests —
catalog rsIDs exist in the snapshot (`tests/test_food.py:108-121`) and the
synthetic panel parses and reaches food topics (`tests/test_food.py:126-149`)
— report as skipped, not failed. Locally they ran and passed (part of the 119).
A catalog edit pointing at a non-existent rsID would pass CI and only fail on
a machine with the snapshot.

**M2 — Gene partitions are served at runtime but have zero test coverage.**
`app.js:61` fetches `data/genes/index.json`, and partitions are served only
via the regex at `server.py:1067` (`data/genes/(?:[A-Z_]|index)\.json`), built
by `scripts/build_gene_reference.py:122-151`. A grep for `genes/`/partition/
`index.json` across `tests/` returns no matches. Verified manually in this
audit: 27 partitions + index, 11,849 genes, index↔partition `variantCount`
mismatches 0, missing/mispartitioned 0, and variant/genotype-annotation sums
match `data/SNPEDIA_DATA_SOURCE.txt:8`. But none of that is pinned by a test:
renaming a partition, breaking the `_` partition (`build_gene_reference.py:30-32`),
or desyncing index vs partitions would 404 in the browser without failing CI.

### Low

**L1 — Theme head load-order invariant is only half-asserted.**
Actual order is correct: `theme.js` loads in `<head>` before all stylesheets
(`index.html:10-17`), and `theme.css` follows the component CSS. But
`tests/test_parsers.py:528-534` only asserts both assets are in
`STATIC_FILES`, that `index.html` mentions them, and that `styles.css` precedes
`theme.css`. Nothing asserts `theme.js` precedes `styles.css` or stays inside
`<head>` — moving the script to end-of-body (breaking the no-flash invariant,
AGENTS.md:179-182) would still pass. The AGENTS “add tests” list explicitly
includes head load order (AGENTS.md:353-354). (`theme.css` ordering itself is
well pinned elsewhere: `tests/test_summary.py:23`, `tests/test_food.py:188`,
`tests/test_demo.py:22`.)

**L2 — Single-session reset / hourly prune / exit-cleanup wiring untested.**
`server.py:1093-1104` implements `/api/reset` and `/api/reset-all`;
`server.py:101-108` the hourly `prune_stale_sessions_if_due`;
`server.py:67-70,111` exit cleanup. Tests cover only the underlying functions:
`clear_all_sessions` (`tests/test_parsers.py:594-604`), `prune_stale_sessions`
(`tests/test_parsers.py:723-746`), and session-id payload validation
(`tests/test_parsers.py:608-615`). The endpoint wiring (pop + `rmtree`,
`server.py:1098-1101`) and the due-check throttle have no direct test, despite
AGENTS.md:367 listing “session cleanup/reset/prune behavior”.

**L3 — Extractor leaves `.part` orphans on corrupt/truncated input.**
`scripts/extract_plink_profiles.py:171-176` writes to `.part` names first and
only promotes them on success (`:241-243`) — good — but on failure paths
(mid-row truncation `:208-209`, row-count mismatch `:218-221`, output-size
check `:232-237`) the `finally` blocks (`:226-230`) close handles without
unlinking `.part` files. Partial extracted genotype bytes can therefore remain
in the output directory (default `data/profiles/`, ignored per
`.gitignore:3`). The corrupt-archive test asserts only that no *finished*
triplet exists (`tests/test_profile_extraction.py:133-143`), not that `.part`
files are gone.

**L4 — AGENTS.md architecture/commands lag the medication pipeline.**
AGENTS.md:89-105 lists five build/extract scripts and five test modules, but
the tree omits `scripts/build_medications.py`,
`scripts/collect_medication_labels.py`, `scripts/medication_label_facts.py`,
and `tests/test_medications.py`; AGENTS.md:113-115 omits the build-input files
`data/medications_curated.json` / `data/medications_fda.json`. Commands
(AGENTS.md:298-309) compile only `server.py`, while CI compiles all 8 scripts
(`.github/workflows/ci.yml:19`) and README.md:263-265 documents the medication
build invocations. No runtime impact — CI is *stronger* than the doc — but an
agent trusting AGENTS.md alone would miss that the curated/FDA/purposes inputs
must stay unserved (pinned by `tests/test_medications.py:25-26,48`).

### Info

**I1 — Exact-count claims in AGENTS.md are asserted loosely in tests.**
Current data matches AGENTS.md exactly (see Verified invariants), but tests
use lower bounds: origins `panelSize >= 160`, markers `>= 150`
(`tests/test_parsers.py:397-398`) vs AGENTS.md:116 “168 markers”; food topics
`>= 15` (`tests/test_food.py:48`) vs AGENTS.md:112 “19 topics”, with evidence
levels taken from the data itself (`tests/test_food.py:52,61`) rather than a
fixed set; demo findings `> 100` (`tests/test_demo.py:34-35`). Drift within
those bounds would pass. Some looseness is defensible (a panel rebuild may
legitimately exclude markers), but the exact numbers are not pinned.

**I2 — One origins marker carries 23/26 population frequencies.**
Verified: 167/168 markers have all 26 `populationFrequencies`; 1 marker has
23, and 3 populations consequently report 167 markers in
`data/origins.json`’s per-population counts. This is by-design builder
behaviour — missing per-population sources are skipped, not fatal
(`scripts/build_origins.py:243-250`) — and the panel test permits as few as 5
(`tests/test_parsers.py:420`). Not a defect; completeness is simply not pinned.

**I3 — Extractor retains FAM identifiers in memory to count them.**
`read_fam` returns the identifier list (`scripts/extract_plink_profiles.py:33-49`);
both callers use only `len(...)` (`:147`, `:296`). Identifiers are never
written (FAM is rewritten anonymously, `:238-240`) or printed (`:308-316`
prints label, 1-based sample ordinal, marker count, paths). Transient only —
noted for completeness against AGENTS.md:201-204.

## Verified invariants

### Tests vs AGENTS.md “add tests for” list (AGENTS.md:349-369)

| Requirement | Coverage (all passing) |
|---|---|
| Raw 4-col / 5-col / CSV parsing | `RawTextTests` — 4-col, 5-col, CSV, zero-call rejection (`tests/test_parsers.py` RawText class) |
| PLINK validation + orientation/complement | BIM-header and truncated-BED rejection, valid-set parsing; minus-orientation complement with `inputGenotype`/`genotype`/`strandMatch`/`ambiguous` retained (`tests/test_parsers.py:219-230`) |
| Missing vs unsupported accounting | Raw and PLINK variants of both (`missingCalls` vs `unsupportedMarkers`), incl. extractor no-call (`tests/test_profile_extraction.py:83-91`) |
| Static assets incl. theme allowlist/head | `STATIC_FILES` membership + `index.html` wiring across `test_parsers` StaticAsset, `test_food:153-165`, `test_summary:11-23`, `test_demo:12-23` (head-order caveat: L1) |
| Metabolism data fields/labels | EN coverage equality, HTTPS declared sources, bilingual `plain` ≥80 chars with genotype-pattern rejection (`tests/test_parsers.py:238-270`) |
| Food catalog integrity | Bilingual tree, unique keys, category/evidence membership, ≥2 sources/topic, HTTPS-only, safety caveats, no-personal-data markers, snapshot rsID existence (`tests/test_food.py:41-121`) |
| PLINK extraction | Discovery/FAM reading, per-source-sample fidelity, anonymous FAM, missing-call preservation, bundle + per-profile ZIPs, out-of-range refusal, truncated/corrupt refusal, dataset-name match (`tests/test_profile_extraction.py:51-147`) |
| Origins panel + estimator | 5 regions/26 populations, two alleles/marker, frequencies in [0,1]; palindromic counted-and-skipped, missing vs unmapped separated, probability normalization, chromosome-block bootstrap on the real panel (`tests/test_parsers.py:456-457`) with marker-bootstrap fallback on the synthetic panel (`:375-380`), BIC single/two-component selection on real panel (`:459-484`) |
| Summary wiring/providers | Assets, router/language bridge, scroll-preservation, provider exposure, plain-words/SNPedia-note sharing and dark/print overrides (`tests/test_summary.py:11-130`) |
| World outline + flags | Region assignment, polygon projection, `HELIX_WORLD_MAP` defines all 6 areas, `worldmap.js` before `origins.js`, all `FLAG_CODES` files present with `<svg`, country-flag pattern (`tests/test_parsers.py:502-580`) |
| Host/Origin/CSRF + ZIP limits | Loopback/foreign/wrong-port hosts, strict bind detection, origin validation, POST guard, entry-count/total-size/raw-count/streaming-budget limits (`tests/test_parsers.py:618-719`) |
| Session cleanup/prune | Function-level only (L2) |
| CI workflow | No test asserts `ci.yml` contents (procedural item, AGENTS.md:369) |

Manual items AGENTS.md:338-347 (browser exercise, theme switching, print,
Lighthouse) were **not** executed in this report-only audit and are not
automated in CI either (`ci.yml` is syntax + unit tests only, lines 18-35) —
residual unverified surface, not a code finding.

### Scripts: no personal genotypes in reference builds

- `scripts/build_gene_reference.py` reads only the local SNPedia snapshot
  (`category='snp'` `:74`, `category='genotype'` `:102`); output “genotypes”
  are SNPedia annotation-page allele pairs (`:103-120`), i.e. reference data.
- `scripts/build_origins.py` starts from hardcoded Kidd/Seldin rsID lists
  (`:40-86`), fetches Ensembl frequencies per rsID (`:268`), CLI takes only
  `--output/--skip-release/--workers` (`:279-281`); docstring `:9-10`.
  Method string claiming chromosome-block bootstrap (`:322-325`) matches the
  estimator: block resampling when ≥8 chromosomes present, else marker
  bootstrap (`server.py:795-810`).
- `scripts/build_world_map.py` uses only the Natural Earth GeoJSON
  (download/cache `:182-189`, `--source/--output` `:194-195`); docstring `:12`.
- `scripts/build_medications.py` takes an explicit public-inputs directory
  (`:422`) plus curated/purposes/output paths (`:423-425`); reads RxNorm/MEPS/
  CPIC/label files (`:270-288`); `validate()` (`:367-406`) enforces complete
  1..300 ranks per market, HTTPS evidence, known claim types, ≤4-word
  purposes; `publish()` validates before atomic replace (`:408-417`), tested
  at `tests/test_medications.py:57-77`.
- `scripts/collect_medication_labels.py` queries only public ingredient names
  (openFDA `:26-34`; French source allowlist regex `:80`) at build time.
- `scripts/medication_label_facts.py` is pure regex extraction over supplied
  label text (`:43-78`), no I/O.
- `scripts/build_demo_profile.py` is the documented synthetic exception: it
  generates calls from public reference alleles (`:44-59`), a seeded synthetic
  padding set (`:64-70`), and the synthetic fixtures; prints counts/paths only
  (`:116-120`); payload carries the synthetic note (`:107-109`).
- `scripts/extract_plink_profiles.py` streams the BED row-by-row
  (`:204-212`, 64K buffer flush `:214-217`), checks declared-vs-expected size
  before extracting (`:150-157`), magic (`:198`), mid-row truncation
  (`:208-209`), rewrites FAM as `0 profile-N … -1` (`:238-240`), and prints
  only label/ordinal/counts/paths (`:297`, `:308-316`). Covered by the 10
  extraction tests above.

### Data integrity (counts verified by execution)

- `data/metabolism.json`: 45 genes, 110 associations, 46 substances;
  `plain` covers exactly the 46 association substances, bilingual, no
  rsID/genotype-pattern matches; `en` covers substances/roles/sources.
  Matches AGENTS.md:110-111.
- `data/food.json`: 19 topics, 6 categories (all covered), 3 evidence levels
  (`strong/moderate/limited` present today), 57 sources all HTTPS, every topic
  ≥2 sources, bilingual fields throughout. Matches AGENTS.md:112.
- `data/medications.json`: 544 ingredients, 521 medications, markets FR+US,
  440 claims; purposes set exactly equals ingredient set, none >4 words in
  either language (also `tests/test_medications.py:45-55`).
- `data/origins.json`: panelSize 168, 168 markers, 0 excluded, 5 regions,
  26 populations, no duplicate rsIDs, sorted by rsID number; 4 palindromic
  markers present in panel (skipped at estimate time, AGENTS.md:46-47).
- `data/genes/`: 27 partitions + index, 11,849 genes, 98,837 gene-linked
  variants, 88,586 genotype annotations — consistent with
  `data/SNPEDIA_DATA_SOURCE.txt:8` (but see M2: untested).
- `data/demo-profile.json`: 384 findings, 600,000 input markers, every finding
  carries `inputGenotype`, `genotype`, `strandMatch`, `orientation`,
  `ambiguous` (AGENTS.md:208-209); synthetic note present; padding rsIDs not
  serialised (`tests/test_demo.py:54-61`).
- `data/snpedia_top500.json`: 500 entries, 346 unique rsIDs (1–3 genotype
  entries per rsID — expected for a genotype-entry shortlist), uniform keys,
  2 alleles per entry.
- Reference JSONs contain no personal-genotype fields: field-name scan found
  zero `inputGenotype` in metabolism/food/medications/origins; the word
  “genotype” in `food.json` occurs only in catalog prose/caveats, and
  `tests/test_food.py:102-105` forbids personal-data markers there.
  (`demo-profile.json` contains synthetic finding fields by design.)

### STATIC_FILES completeness

- `server.py:41-47` lists 27 allowlisted paths; every one exists on disk
  (verified by execution).
- Every `src`/`href` reference in `index.html` (17 refs) is allowlisted and
  exists; `theme.js` is first in `<head>` (`index.html:10`), `theme.css`
  follows component stylesheets (`:16`), `worldmap.js` precedes `origins.js`
  (pinned `tests/test_parsers.py:578-580`).
- `FLAG_ASSETS` (`server.py:48-52`): 22 codes, 0 missing on disk, 0 extra
  files; country flags (`server.py:53` pattern): exactly the 2 files the test
  expects (`fr`, `us`; `tests/test_parsers.py:564-569`) — note the pattern
  would also serve any future `[a-z]{2}.svg` dropped into `assets/flags/`.
- Gene partitions served via regex `server.py:1067` (see M2).
- Build inputs correctly **not** served and pinned by test:
  `data/medications_curated.json`, `data/medications_fda.json`
  (`tests/test_medications.py:25-26`), `data/medication_purposes.json`
  (`:48`); only the generated `data/medications.json` is allowlisted (`:23`).

### CI vs AGENTS.md commands

`.github/workflows/ci.yml` matches AGENTS.md:298-309 exactly for unit tests
(`:21`) and the 9 JS `node --check` files (`:26-35`), and exceeds it by
compiling all 8 scripts (`:19`). Pins Python 3.12 (`:17`) / Node 22 (`:24`),
least-privilege `contents: read` (`:7-8`). Divergences: snapshot-dependent
tests skip in CI (M1); manual browser/Lighthouse steps (AGENTS.md:338-347)
are not automated anywhere; no test guards `ci.yml` contents against silent
removal of a check.
