# Metabolism simplify — final verification, docs and audit update

- Cell: `cell-kwm29z-mxkrap7clfv` (epic `cell-kwm29z-mxkrap6sxal`, coordinator
  BrightDawn) · Agent: BoldMountain · Date: 2026-12-12 · Owned files only:
  `README.md`, `AGENTS.md`, this file. No source or test files were edited by
  this cell, and nothing was committed or pushed.
- Privacy: this verification printed only file names, counts and test names.
  No genotypes, sample IDs, session contents, provider-archive contents, or
  rsID identifier values are reproduced here.

## 1. Epic summary (audit → this cell)

The epic followed the spec in `audit/2026-12-12-metabolism-simplify-audit.md`:
remove, at the presentation layer only, metabolism catalog entries whose
displayed name exceeds 40 characters in either language, and make the cards
SNPedia-first with the catalog material collapsed. Snapshot files stay
byte-untouched.

| Stage | Work |
|---|---|
| Audit cell (`cell-kwm29z-mxkrap7010n`, QuickForest) | Executed name-length audit over `data/medications.json` / `data/metabolism.json`: 57 of 521 medicines exceed 40 on the displayed joined name in at least one language (`max(EN, FR) > 40`; 34 EN, 55 FR, 32 both) and 1 of 46 substances exceeds 40 in both languages. Baseline before filtering: 547 top-level entries (521 medicines + 26 standalone substances; tabs All 547 / Medicines 527 / Psychoactive 20 — correcting the rebuild audit's 544). Spec: one language-invariant predicate at the two index builders, plus SNPedia-first card order (§C.3), with Q1 (joined-name vs any-ingredient predicate) and Q2 (print behaviour of closed details) flagged for the coordinator. |
| UI cell (predicate / search / cards) | `metabolism.js`: `MAX_DISPLAY_NAME_LENGTH = 40` and `exceedsDisplayNameLimit(enName, frName)` (`Math.max(EN, FR) > 40`, strict) applied in `buildIndex()` (substances: EN label vs FR key, skipped before entry creation; `catalog.genes` itself unfiltered, so gene matching is unchanged) and in `buildMedicationIndex()` (joined EN/FR ingredient names, filtered before the `.map` that computes claims/genes/searchText; the full `medications.ingredients` purposes loop stays unfiltered). Because tabs, search, hero counts and the Summary provider all consume `buildEntries`, removed entries reach none of them. Cards restructured SNPedia-first: substance — header, gated `helixSnpediaNote`, matched-variant groups when present, `helixPlainWords`, then a new collapsed `<details data-details-key="substance:…">` ("Catalog genes, evidence & sources", bilingual) holding aliases, evidence badges, the role-grouped gene listing and sources; medicine — header, gated note, plain-words, gene-impact section, then the existing collapsed details (key unchanged) now also holding the rank chips (flags/year/volume), claim-type evidence badges and other-genes block ahead of the per-ingredient claims, aliases and nested legacy card. No `open` attribute is emitted; gating (`cardSummary`/`medicineNote`), `lang="en"`, escaping, plain-words copy and `noteEntryName` attribution are unchanged — relocation only. Post-filter baseline pinned by test: All 489 / Medicines 469 (464 medicines + 5 standalone medicament substances) / Psychoactive 20; `relatedGenes` stays 64. |
| Tests cell | New `tests/test_metabolism_simplify.py` (14 tests): independent Python recomputation of the predicate and pinned counts (57 medicines + 1 substance removed, 464 kept, tabs 489/469/20, `relatedGenes` 64, snapshot still 521 entries / 544 ingredients with purposes equality), static pins for the predicate/filter points/downstream consumption, substance and medicine card order and ranks-inside-details, collapsed-by-default details, bilingual substance-summary string, no inline `style=`, and dark/print overrides for the new classes. Existing pins in `test_metabolism_rebuild.py` / `test_medications.py` / `test_summary.py` kept green (see §2.4). |
| This cell | Final verification (§2, run twice where noted), README/AGENTS updates (§4), and this audit. |

Coordinator decisions recorded by the implemented cells: Q1 resolved to the
primary joined-displayed-name predicate (57 medicines removed, including
concatenation-only combinations), not the any-ingredient alternative (15);
Q2 resolved to "closed details do not print" (no print rule forces details
open), so print shows the above-fold/opened content in the light palette —
the same behaviour medicine claim lists already had.

## 2. Verification commands and exact results

All commands were run from the project root on this Windows machine
(local Python 3.14 interpreter; CI pins Python 3.12 / Node 22 per AGENTS.md).

### 2.1 Full test suite — `python -m unittest discover -s tests -v` (run twice)

| Run | Result line | Errors (victims) |
|---|---|---|
| 1 | `Ran 229 tests in 2.727s` — `FAILED (errors=1)` | `test_import_session_quota_rejects_before_creating_directory` (`test_parsers.HandlerHttpTests`) |
| 2 | `Ran 229 tests in 2.549s` — `FAILED (errors=2)` | `test_import_session_quota_rejects_before_creating_directory`, `test_unsupported_methods_are_405_after_host_check` (both `HandlerHttpTests`) |

The suite is **not** green, and this audit does not claim otherwise. Every
error is the same transport abort, not an assertion failure:

```text
ConnectionAbortedError: [WinError 10053] An established connection was aborted by the software in your host machine
  (http.client getresponse -> _read_status -> socket recv_into, tests/test_parsers.py request helper)
```

Isolation evidence gathered to classify this (no source/test files edited —
not owned by this cell):

- Each victim test alone:
  `python -m unittest tests.test_parsers.HandlerHttpTests.test_import_session_quota_rejects_before_creating_directory -v`
  → `Ran 1 test` — `OK`; and
  `python -m unittest tests.test_parsers.HandlerHttpTests.test_unsupported_methods_are_405_after_host_check -v`
  → `Ran 1 test` — `OK`. Both victims together in one invocation
  (`Ran 2 tests`) → `OK`.
- The whole class alone
  (`python -m unittest tests.test_parsers.HandlerHttpTests`, 10 tests), four
  consecutive runs: `FAILED (errors=2)`, `FAILED (errors=1)`,
  `FAILED (errors=1)`, `OK` — the error count itself is nondeterministic
  for identical code, with the same two victims rotating.

**Classification: pre-existing/flaky Windows loopback HTTP test-harness
instability, not caused by this epic.** Evidence: (a) the victim tests rotate
between runs and the error count varies (1–2) for identical code, including
class-only runs; (b) each victim passes in isolation; (c) the failures are
connection aborts in the HTTP client helper, with no assertion about
metabolism behaviour; (d) the victims exercise server import-quota and
unsupported-method handling (`tests/test_parsers.py` / `server.py`), not any
simplify file (`metabolism.js`, `metabolism.css`, `language.js`,
`theme.css`, `tests/test_metabolism_simplify.py`); (e) this is the identical
signature documented for the prior epic in
`audit/2026-12-12-metabolism-rebuild-final.md` §2.1 (215 tests then; 229 now
= 215 + the 14 simplify tests), where isolated re-runs likewise passed; and
(f) every metabolism test passed in both full-suite runs above (the only
`ERROR:` lines in either log are the two `HandlerHttpTests` victims), and
pass in the targeted runs in §2.4. This cell did not edit source/test files
(not owned); no epic-caused failure was found to report. Hardening the flake
(CLI/socket retry or connection-teardown fix in the test handler) remains a
separate fix cell — it must not be landed by weakening the quota/405
assertions.

All other tests passed in both runs, including all
`test_metabolism_simplify`, `test_metabolism_rebuild`, `test_medications`,
`test_summary`, `test_theme_static`, food, origins, PLINK-extraction and demo
tests.

### 2.2 Python compilation — exit 0, no output

```powershell
python -m py_compile server.py scripts/build_gene_reference.py scripts/build_origins.py scripts/build_world_map.py scripts/build_medications.py scripts/collect_medication_labels.py scripts/medication_label_facts.py scripts/extract_plink_profiles.py scripts/build_demo_profile.py
# py_compile_exit:0
```

### 2.3 JavaScript syntax — all OK

```powershell
node --check app.js        # OK:app.js
node --check demo.js       # OK:demo.js
node --check language.js   # OK:language.js
node --check theme.js      # OK:theme.js
node --check metabolism.js # OK:metabolism.js
node --check food.js       # OK:food.js
node --check origins.js    # OK:origins.js
node --check summary.js    # OK:summary.js
node --check worldmap.js   # OK:worldmap.js
```

### 2.4 Targeted metabolism counts — all OK

```powershell
python -m unittest tests.test_metabolism_simplify -v
# Ran 14 tests — OK
python -m unittest tests.test_metabolism_rebuild -v
# Ran 17 tests — OK
python -m unittest tests.test_metabolism_simplify tests.test_metabolism_rebuild -v
# Ran 31 tests — OK
python -m unittest tests.test_metabolism_simplify tests.test_metabolism_rebuild tests.test_medications tests.test_summary -v
# Ran 58 tests — OK
```

### 2.5 Working tree (file names and diffstat only)

`git status --short` / `git diff --stat` (names/stat only; no diff hunks were
printed, so no genotype/sample/session content could be exposed) show a large
pre-existing dirty tree from earlier uncommitted audit/epic work beyond this
epic: 24 tracked files modified (including `README.md`, `AGENTS.md`,
`metabolism.js`, `metabolism.css`, `language.js`, `theme.css`, `summary.js`,
`data/metabolism.json`, `server.py` and test files) plus untracked audit/test
files (`audit/2026-12-11-AUDIT.md`, the metabolism rebuild and simplify audit
files and this final file, `tests/test_metabolism_rebuild.py`,
`tests/test_metabolism_simplify.py`, `tests/test_audit_regressions.py`,
`tests/test_theme_static.py`, `tests/test_genes_serving.py`,
`audit/findings-2026-12-11/`). At the point of capture (after this cell's
README/AGENTS edits): 24 tracked files changed, 2699 insertions(+),
465 deletions(-) — this total includes pre-existing uncommitted work beyond
this epic, so it is not an epic-only diff.

## 3. NOT RUN — browser manual matrix (residual risk)

The following AGENTS.md "Testing expectations" steps were **not executed** by
this cell and are not claimed as done:

- Browser page with no profile, then import a synthetic fixture (never a real
  profile), analyze, open a finding drawer, and check the report.
- EN/FR switch over every string, including the new substance details summary
  ("Catalog genes, evidence & sources" / FR equivalent) and confirmation that
  the EN and FR visits show the same filtered entry set (language invariance
  of the >40 predicate).
- Settings → Theme Auto/Light/Dark with reload persistence and no theme flash;
  report, drawer, summary, metabolism (SNPedia-first cards, collapsed
  details, rank chips inside details), food and origins in dark; print
  preview staying light (including closed details not printing and the
  one-column print layout).
- Metabolism interactions in a real browser: no-profile browse (header +
  plain-words + collapsed details), synthetic-fixture analyze (gated note
  present on a named card and absent on an unnamed one; substance variant
  groups and medicine impact section above details), search (including a
  removed entry's ingredient fragment returning no such entry), category
  tabs and counts, "Only my variants", pagination and details open-state
  persistence; Summary parity on the filtered set (total/withVariants/top
  and `noteEntryName` attribution).
- Console-error / unexpected-network-request check in a live page.
- Lighthouse re-run (target 1.0 on initial, summary, personalized metabolism
  and food, and origins pages), in particular after the card-order change.

**Residual risk:** there is no JS DOM/behaviour harness in this repo, so the
card-order, search-exclusion and print behaviour rest on Python
static/recomputation tests, `node --check`, and code inspection in this cell.
A human/coordinator browser pass with the synthetic fixture is still required
before calling the UI fully verified.

## 4. Documentation changes made by this cell (owned files only)

No hard-coded test/syntax-check counts were added to README/AGENTS
(AUD-43/DOC-D); counts live only in this audit's §1–§2. The README previously
listed no catalog entry counts (no 489/469 figures to adjust), so none were
added there; the pinned post-filter baseline (All 489 / Medicines 469 /
Psychoactive 20, `relatedGenes` 64) is recorded in §1 above and pinned by
`tests/test_metabolism_simplify.py`.

`README.md` (Metabolism and Tests sections):

- Card bullets now describe SNPedia-first cards (gated note and matched
  variants first, then plain-words; catalog genes/evidence/ranks/sources in a
  collapsed details panel) and substance aliases inside that panel.
- New bullet: the display-layer >40 name-length cap (either language,
  tabs/search/Summary share the filtered catalog, snapshot unchanged).
- Medicine paragraph: rank chips, evidence and other-gene sections now
  described inside the collapsed catalog panel opened from the card; the
  decorative FR/US flag, country-text label, market year/volume wording is
  otherwise unchanged.
- Tests paragraph: metabolism simplify coverage named generically (no counts).

`AGENTS.md`:

- Architecture list: `tests/test_metabolism_simplify.py` added after the
  rebuild entry.
- New invariant: the >40 presentation filter (`max(EN, FR) > 40`, strict;
  joined ingredient names for medicines, EN label vs FR key for substances;
  applied at `buildIndex` / `buildMedicationIndex`; snapshots and purposes
  untouched; gene matching not filtered).
- New invariant: SNPedia-first, collapsed-by-default metabolism cards
  (gating/plains/attribution preserved, relocation only; details carry no
  `open` attribute and closed details do not print).

## 5. Deferred items and carryovers

- **Browser manual matrix + Lighthouse:** not executed (§3); residual risk
  carried by the coordinator/human pass with the synthetic fixture.
- **Demo update + single-commit push:** a demo-update cell and a further cell
  making the ONE single commit/push for this work follow this one
  (user-requested); neither was done here, and this cell committed nothing.
- **`HandlerHttpTests` WinError 10053 flake:** pre-existing and
  nondeterministic (§2.1); hardening it is a separate fix cell outside this
  epic, not a silent weakening of the quota/405 assertions.
- **Carried over from the rebuild epic, still deferred:** snapshot
  regeneration stays blocked in-repo (external public inputs directory
  required; the snapshot therefore stays frozen and the >40 filter remains
  display-layer only); partition-derived broad rsIDs (D1 stays at the four
  food-declared genes); `medication_label_facts.py` regex widening; faithful
  guideline claim prose; a JS behaviour-test harness; rescuing dropped
  FDA-input claims; any expansion of the `variantAnnotationMentionsEffect`
  heuristic. None of these were touched by the simplify epic.

## 6. Verdict

The simplify spec is implemented and pinned by tests: the >40 predicate
removes 57 medicines + 1 substance at the index builders (tabs 489/469/20,
`relatedGenes` 64, snapshot unchanged), cards are SNPedia-first with catalog
material in collapsed details, `py_compile` and all nine `node --check`
gates pass, and the targeted metabolism suites pass (14 simplify + 17
rebuild). The full suite is **not** green: both runs fail only on the
pre-existing `HandlerHttpTests` WinError 10053 connection aborts (1 and 2
errors of 229), which pass in isolation and rotate nondeterministically —
classified flaky/pre-existing, not epic-caused (§2.1). The remaining
verification debt is the browser manual matrix and Lighthouse (§3), and the
demo-update and single-commit push cells follow as user-requested (§5).
