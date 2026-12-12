# Metabolism rebuild — final verification, docs and audit update

- Cell: `cell-kwm29z-mxko8j8n1h7` (epic `cell-kwm29z-mxko8j7rnv7`, coordinator BrightDawn)
- Agent: GoldStorm · Date: 2026-12-12 · Owned files only: `README.md`, `AGENTS.md`,
  this file. No source or test files were edited by this cell, and nothing was committed.
- Privacy: this verification printed only file names, counts and test names. No
  genotypes, sample IDs, session contents, or provider-archive contents were printed,
  quoted, or copied. No rsID identifier values are reproduced here (the four declared
  gene rsIDs are covered by tests that read both JSON files at runtime).

## 1. Epic summary (audit → this cell)

The epic followed the spec in `audit/2026-12-12-metabolism-rebuild-audit.md`, which
classified the tab as structurally sound and scoped Phase 1 as a
presentation-and-gaps rebuild using fields already present in the frozen data — no new
medical claims, no snapshot regeneration, no new static files.

| Stage | Work |
|---|---|
| Audit cell (`cell-kwm29z-mxko8j83gwy`) | Current-state audit and U1–U12 spec (`audit/2026-12-12-metabolism-rebuild-audit.md`). |
| D1 (data) | `data/metabolism.json`: declared `rsids` copied verbatim from `data/food.json` for exactly four catalog genes (ADH1B, ADH1C, ALDH2, CYP1A2), activating the existing `geneRsidIndex` path in `metabolism.js`. No `match`/`aliases` widening; no other gene changed. |
| U1–U12 (UI, `metabolism.js`/`metabolism.css`/`summary.js`/`theme.css`) | U1 tab counts from one filtered base (`countTabs`); U2 `medicationPlain(entry, userData)` passes the already-computed matching pass; U3 claim provenance in medicine details — `pathway` shown as-is (`lang="en"`), "From product label" badge for `fromLabel`, product-label date after the DailyMed line, claims ordered by the existing type order; U4 substance/medicine aliases shown ("Also listed as …"); U5 decorative FR/US rank flags (`assets/flags/fr.svg`/`us.svg`, guarded to FR/US codes, country text retained) plus market year in rank chips; U6 ranking explanation as visually-hidden real text instead of a title-only tooltip; U7 results `columns: 2` replaced by a two-column grid (one column under 920px, single column in print); U8 hero highest-magnitude stat de-emphasised (no `attention` treatment); U9 substance search indexes matched variant rsIDs only (genotype/repute/annotation text removed from the index); U10 summary provider returns `noteEntryName` and the Summary card renders it (escaped) only when a note exists; U11 magnitude/comment truth-up and combo-level robustness in `claimSignificance`; U12 coverage provenance line (snapshot version + source names as text only, built from existing snapshot fields). |
| Wiring | No `STATIC_FILES`/CSP/shell change was needed: flags were already served via `COUNTRY_FLAG_PATTERN` (pinned by `test_country_flag_pattern_matches_the_fr_and_us_rank_flags`); dark/print entries for `.metabolism-rank-flag`, the signal hidden text and the grid live in `theme.css` (pinned by `test_rank_flag_and_signal_hidden_text_have_dark_and_print_overrides` and `test_metabolism_results_collapse_to_a_single_column_in_print`). |
| Tests cell | New `tests/test_metabolism_rebuild.py` (D1 declared-only/verbatim, provider attribution, tab counts, search placeholder/index, no-inline-style, rank-flag guard/assets, dark/print, build inputs still unserved), plus existing pins in `test_medications.py`/`test_summary.py`/`test_parsers.py` kept green. |
| This cell | Final verification (below), README/AGENTS updates (§4), and this audit. |

## 2. Verification commands and exact results

All commands were run from the project root on this Windows machine
(Python 3.14 local interpreter; CI pins Python 3.12 / Node 22 per AGENTS.md).

### 2.1 Full test suite — `python -m unittest discover -s tests -v`

Run three times (output redirected to a temp file via `cmd /c` so PowerShell's
native-stderr handling could not mask the unittest summary):

| Run | Result line | Errors (victims rotated) |
|---|---|---|
| 1 | `Ran 215 tests in 2.934s` — `FAILED (errors=1)` | `test_import_session_quota_rejects_before_creating_directory` (`test_parsers.HandlerHttpTests`) |
| 2 | `Ran 215 tests in 2.743s` — `FAILED (errors=2)` | `test_import_session_quota_rejects_before_creating_directory`, `test_unsupported_methods_are_405_after_host_check` (both `HandlerHttpTests`) |
| 3 | `Ran 215 tests in 2.736s` — `FAILED (errors=1)` | `test_import_session_quota_rejects_before_creating_directory` (`HandlerHttpTests`) |

Every error is the same transport abort, not an assertion failure:

```text
ConnectionAbortedError: [WinError 10053] An established connection was aborted by the software in your host machine
  (http.client getresponse -> _read_status -> socket recv_into, tests/test_parsers.py request helper)
```

Isolation evidence gathered to classify this (no stash/revert of others' work was done):

- The single victim test alone:
  `python -m unittest tests.test_parsers.HandlerHttpTests.test_import_session_quota_rejects_before_creating_directory -v`
  → `Ran 1 test in 0.026s` — `OK`.
- The whole class alone, three consecutive runs
  (`python -m unittest tests.test_parsers.HandlerHttpTests`):
  `FAILED (errors=2)`, then `OK` (10 tests), then `FAILED (errors=1)` — the failing
  count itself is nondeterministic.
- A 54-test subset (`HandlerHttpTests` + `test_metabolism_rebuild` + `test_medications`
  + `test_summary`) also failed with the same two `HandlerHttpTests` victims, while
  `python -m unittest tests.test_metabolism_rebuild tests.test_medications -v`
  → `Ran 30 tests in 0.092s` — `OK`.

**Classification: pre-existing/flaky Windows loopback HTTP test-harness instability,
not caused by this epic.** Evidence: (a) the victim tests rotate between runs and the
error count varies (1–2) for identical code; (b) the same tests pass in isolation;
(c) the failures are connection aborts in the HTTP client helper, with no assertion
about metabolism behaviour; (d) the victims exercise the server import-quota and
unsupported-method handling in `tests/test_parsers.py`/`server.py`, not any
metabolism-rebuild file (`metabolism.js`, `metabolism.css`, `summary.js`,
`data/metabolism.json`, the rank-flag entries in `theme.css`, or
`tests/test_metabolism_rebuild.py`); and (e) every metabolism-rebuild test passed in
every full-suite run listed in §2.1. This cell did not edit source/test files (not
owned); the coordinator was notified in the completion message. If the coordinator
wants the flake hardened (CLI/socket retry or connection-teardown fix in the test
handler), that is a separate fix cell outside this epic — it must not be landed by
weakening the quota/405 assertions.

All other tests passed in all three runs, including all
`test_metabolism_rebuild` tests, `test_medications`, `test_summary`,
`test_theme_static`, food, origins, PLINK-extraction and demo tests.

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

### 2.4 Working tree (file names and diffstat only, before this cell's edits)

`git status --short` showed a large pre-existing dirty tree (earlier audit/epic work
not yet committed), including modified `README.md`, `AGENTS.md`, `language.js`,
`metabolism.js`, `metabolism.css`, `summary.js`, `theme.css`, `data/metabolism.json`,
`server.py` and test files, plus untracked `audit/2026-12-11-AUDIT.md`,
`audit/2026-12-12-metabolism-rebuild-audit.md`, `tests/test_metabolism_rebuild.py`,
`tests/test_audit_regressions.py`, `tests/test_theme_static.py` and
`tests/test_genes_serving.py`. `git diff --stat` at that point: 24 tracked files
changed, 2562 insertions(+), 441 deletions(-) — this total includes pre-existing
uncommitted work beyond this epic, so it is not an epic-only diff. Only
`git diff --stat`/`--name-only` were used; no diff hunks were printed, so no
genotype/sample/session content could be exposed (`data/metabolism.json` showed only
the usual CRLF warning).

**Pre-existing dirty-tree note (per handoff, verified, not reverted):**
`git diff --stat -- language.js` shows 13 changed lines in the working tree whose
entries predate this epic. This cell did not touch `language.js` and did not revert
or re-attribute those entries; coordinator to confirm their provenance at commit time.

## 3. NOT RUN — browser manual matrix (residual risk)

The following AGENTS.md "Testing expectations" steps 3–6 were **not executed** by
any swarm worker in this epic and are not claimed as done:

- Browser page with no profile, then import a synthetic fixture (never a real
  profile), analyze, open a finding drawer, and check the report.
- EN/FR switch over every new string (search placeholder/rsID hint, "Also listed
  as", "From product label", visually-hidden ranking text, coverage provenance).
- Settings → Theme Auto/Light/Dark with reload persistence and no theme flash;
  report, drawer, summary, metabolism (new rank flags, alias line, grid),
  food and origins in dark; print preview staying light (including the U7 grid
  collapsing to one column and flag/print resets).
- Metabolism interactions in a real browser: search by substance/brand/gene/rsID,
  category tabs (incl. tab-count consistency under search, U1), sort orders,
  "Only my variants", market/evidence filters, pagination, and `<details>`
  open-state persistence across page turns/re-renders; Summary parity including
  the attributed note (U10).
- Console-error / unexpected-network-request check in a live page.
- Lighthouse re-run (target 1.0 on initial, summary, personalized metabolism and
  food, and origins pages), in particular after the U7 layout change.

**Residual risk:** there is no JS DOM/behaviour harness in this repo, so U1/U2/U9/U11
behaviour and the new visual surfaces rest on Python string-presence/static tests,
`node --check`, and code inspection in this cell. A human/coordinator browser pass
with the synthetic fixture is still required before calling the UI fully verified.

## 4. Documentation changes made by this cell (owned files only)

No hard-coded test/syntax-check counts were added to README/AGENTS (AUD-43/DOC-D);
counts live only in this audit's §2. No rsID values were added to either file.

`README.md` (Metabolism/Summary/Tests sections):

- Summary bullet: metabolism recap note is attributed to the named substance/medicine.
- Substance aliases ("Also listed as …") bullet; search now described as including
  rsID (substance cards index matched variant rsIDs only, not genotype/annotation text).
- Accessible ranking text: ranking explanation is real visually-hidden text, not a
  title-only tooltip.
- D1: matching by symbol and, for ADH1B/ADH1C/ALDH2/CYP1A2, by their declared rsIDs
  copied from the food catalog (identifiers not reproduced).
- Medicine paragraph: rank chips carry a decorative FR/US flag beside the country
  text with market year/volume; medicine details show pathway (as-is, English),
  "From product label" badge, product-label date, aliases, ordered claims.
- Tests paragraph: metabolism rebuild coverage named generically (no counts).

`AGENTS.md`:

- Architecture: `data/metabolism.json` line notes declared rsids on 4 genes;
  `tests/test_metabolism_rebuild.py` added to the layout list.
- Invariants: metabolism bullet now states symbol + declared-rsID matching and the
  rsID-only substance search index; medication-claims bullet now requires showing
  pathway/from-label/label-date and rank-chip flag/year when the snapshot carries
  them; `helixSnpediaNote` bullet now requires the provider's `noteEntryName`
  attribution on the Summary card; medication-flag bullet now states the decorative,
  FR/US-guarded rank-chip use beside country text.

## 5. Deferred items (explicitly out of this epic)

- **Snapshot regeneration is blocked in-repo:** rebuilding `data/medications.json`
  needs an external inputs directory (RxNorm `rxnorm.zip`, MEPS HC-254A `meps.zip`,
  BDPM CIS files + `NB_2025_cip13.CSV.gz`, CPIC `cpic.sql.gz`, optional
  openFDA/BDPM label caches), none of which are in this repo. The snapshot therefore
  stays frozen; U3 displays only fields that already survived into it (e.g. the
  pathway-bearing claims). Needs a coordinator decision on who supplies/versions inputs.
- **Partition-derived broad rsIDs:** deriving rsID lists for all union genes from
  `data/genes/*.json` partitions would change matching semantics and needs a
  licensing/size review. Deferred (audit §5 Q2); D1 stays at the four
  food-declared genes.
- **Label-facts regex widening:** `scripts/medication_label_facts.py` gene extraction
  covers only CYP/UGT/CES/NAT classes. Widening it changes evidence generation and
  is only meaningful with fresh label caches. Deferred.
- **Guideline claim prose:** the textless guideline claims in the frozen snapshot
  still render the generic "see linked source" fallback. Writing faithful bilingual
  CPIC guideline summaries is external editorial sourcing. Deferred (audit §5 Q6).
- **JS behaviour-test harness:** no DOM/behaviour harness exists; adding one is a
  separate tooling decision (audit §5 Q5), not half-built here.
- Also deferred from the audit: rescuing dropped FDA-input claims into the snapshot
  (ranked/CPIC/OTC emission scope, §5 Q3) and any expansion of the
  `variantAnnotationMentionsEffect` heuristic (§5 Q7) — neither was touched.

## 6. Verdict

Phase 1 as specified is implemented and pinned by tests: D1 plus U1–U12 are present
in code/data, `py_compile` and all nine `node --check` gates pass, and the only
full-suite failures are the nondeterministic `HandlerHttpTests` connection aborts
documented in §2.1 (213–214 of 215 tests passing per run, victims rotating, isolated
re-runs passing). The remaining verification debt is the browser manual matrix and
Lighthouse (§3), which no swarm worker executed; the deferred items in §5 need
coordinator decisions rather than silent improvisation by downstream cells.
