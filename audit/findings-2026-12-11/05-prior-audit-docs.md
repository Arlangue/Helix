# Helix — Prior-audit revalidation (2026-12-08 audit)

**Revalidation date:** 2026-12-11
**Cell:** `cell-kwm29z-mxj1v7u4y3m` (prior-audit / docs revalidation, report only)
**Prior audit:** `audit/2026-12-08-AUDIT.md`
**Scope:** disposition **every** numbered finding, residual risk, and recommendation in the
prior audit, plus its unnumbered feature-narrative claims, checked against current code and
docs — not against the prior report's own assertions. Cross-check of `README.md`,
`AGENTS.md`, and `THIRD_PARTY_NOTICES.md` for drift vs code, and of licensing/attribution.

> Privacy: this report contains **no genotypes, sample IDs, or session contents**.
> Provider archives were not opened. `data/sessions/` was checked only as an aggregate
> count plus age buckets (no entry names, no contents). The SNPedia database was queried
> only for aggregate page/gene counts. All test evidence is from the synthetic suite.

## Method and swarm setup

- `swarmmail_init` succeeded (agent **BrightForest**); only this output file was reserved
  (`audit/findings-2026-12-11/05-prior-audit-docs.md`, exclusive).
- `hivemind_find("Helix prior audit 2026-12-08 remediation docs licenses", limit=5)`
  returned **0 results** (fallback used); the discovered signature has no `expand`
  parameter, so the equivalent call without `expand` was used.
- `skills_list` returned no project/global skills.
- `AGENTS.md` was read first (full file), then the prior audit in full (682 lines).
- Verification re-run locally: `python -m unittest discover -s tests` →
  **119 tests, OK**; `py_compile` for `server.py` + all 8 scripts in CI; `node --check`
  for `app.js`, `demo.js`, `language.js`, `theme.js`, `metabolism.js`, `food.js`,
  `origins.js`, `summary.js`, `worldmap.js` → all pass. Prior audit claimed 106 tests and
  eight JS checks (§12, prior lines 613–616); both counts have since grown (see DOC-D).
- Reference-data counts were recomputed from the generated JSON files (metabolism, food,
  origins, medications, demo payload, purposes) and aggregate DB counts
  (216,532 pages; 11,849 gene-index entries — matching `data/SNPEDIA_DATA_SOURCE.txt:8`).
- Not re-run in this pass: browser/Lighthouse smokes, clean-checkout CI simulation,
  network rebuild scripts, and any large real import (see Limitations).

### Counting unit and disposition definitions

One register row = one numbered prior-audit item (P0/P1/F/R/§9) or one enumerated
unnumbered narrative clause grouped in §D. Restatements in the §2 scorecard and §6 results
table are mapped to their home rows in Appendix A and are **not double-counted**.
New findings in §F are listed outside the 70-item denominator.

- **Closed** — prior defect/claim verified fixed in current code/docs, no material residual.
- **Partially addressed** — mitigations present, material residual remains.
- **Still open** — risk/limitation remains (including inherent, correctly-disclosed limits).
- **Regressed** — prior audit claimed fixed/empty/green; current evidence contradicts it.

## Summary counts (70 prior-audit items)

| Disposition | Count |
|---|---:|
| Closed | 35 |
| Partially addressed | 16 |
| Still open | 18 |
| Regressed | 1 |
| **Total** | **70** |

By group — numbered items (39): Closed 21, Partially 9, Still open 8, Regressed 1.
Narrative clauses (§D, 31): Closed 14, Partially 7, Still open 10, Regressed 0.

## Top still-open items (severity order)

1. **R-1 / Rec 1 — High.** Provider archives and `data/profiles/` are still present in the
   workspace; no consent/license documentation exists (`THIRD_PARTY_NOTICES.md:87-93`).
   They are git-ignored but not moved or deleted.
2. **R-2 — High, Regressed.** Six stale session directories, all >24 h old (≈63–64 h at
   check time), are present under `data/sessions/`, contradicting the prior audit's
   "no session directories remain / storage is empty" claims (prior lines 323, 338).
   Prune code is intact but only runs at startup/import.
3. **R-3 — High.** Uploaded DNA remains unencrypted at rest with no per-session access
   control (`README.md:163-164`, `AGENTS.md:288-289`). Disclosure only; no new control.
4. **R-4 / Rec 2 — Medium.** Still **no code license** (no root `LICENSE`;
   `THIRD_PARTY_NOTICES.md:95-98`, `README.md:476`). Legal blocker to distribution.
5. **R-7 / Rec 5 — Medium.** No precomputed compact rsID metadata table; `analyze_calls`
   still queries SQLite per analysis (`server.py:528-548`). Timing not re-measured.
6. **R-9 / Rec 7 — Medium (inherent).** Metabolism remains gene-level with no validated
   variant-level model; correctly disclaimed (`index.html:129`, `README.md:223-227`).
7. **Rec 6 — Medium/Low.** No strand/format selection UI: all datasets hard-code
   plus-strand (`server.py:308,362`); only the limitation is documented (`README.md:76-78`).
8. **Origins inherent limits O-RES-1…7 — Low/Medium, disclosed.** Coarse 5-group panel,
   AMR mixture, panel-coverage-only intervals, BIC heuristic, nearest-reference ranking,
   reference-sample flags, schematic map. All caveats still present in UI/docs.

No other regressions were found: every prior "Fixed" code item (P0-1, P0-2, P1-1, P1-2,
F-1…F-8, R-5, R-6, R-10…R-15) was re-verified in current code/tests.

---

## A. Primary findings — P0/P1 (§§3–4) and F (§12)

| ID | Prior status | Disposition | Current evidence (file:line) |
|---|---|---|---|
| P0-1 `language.js` not served | Fixed | **Closed** | `language.js` in `STATIC_FILES` `server.py:42`; loaded `index.html:136`; runtime fallbacks retained `app.js:5-6`; `test_language_js_is_served` `tests/test_parsers.py:525` |
| P0-2 PLINK strand inversion | Fixed | **Closed** | Minus complement `server.py:537-542`; ambiguous flag `:564-566`; findings retain input/oriented/genotype/orientation/strandMatch `:596-611`; drawer `app.js:164-166`; synthetic test `tests/test_parsers.py:219`. Residual strand-UI gap is Rec 6, not this row |
| P0-3 Sensitive multi-person data in project | Partially mitigated (High) | **Partially addressed** | Mitigations intact: `.gitignore:2-6,9`, Delete-local-data `app.js:249,269` → `server.py:1102-1104`, prune `server.py:80-108`, docs `README.md:152-171`, `THIRD_PARTY_NOTICES.md:87-93`. But archives + `data/profiles/` still present, sessions stale (R-2), unencrypted (R-3), no consent docs, no code license (R-4) |
| P1-1 AncestryDNA 5-col zero calls | Fixed | **Closed** | 4/5-col + CSV/TSV `server.py:394-453` (`raw_genotype:403-408`); zero-call rejection `:286-292`; tests `tests/test_parsers.py:21,36,52,63` |
| P1-2 PLINK structural validation missing | Fixed | **Closed** | `validate_plink_set` FAM/BIM header+blank, 6 cols, variant-major magic, exact BED size `server.py:254-283`; `parse_plink_calls:456-502`; tests `:110-168` |
| P1-3 Session lifecycle/cancellation/races | Mostly fixed | **Partially addressed** | Abort+tokens `app.js:332,418-430,442-482`; upload-then-swap `:336-345`; single-profile immediate analyze `:348-351`; hourly prune `server.py:101-108,1118,1211`. Residuals: unencrypted (R-3) and 6 stale dirs now present (R-2). Prior §4 text "no periodic TTL" (prior:166-167) is superseded by §8/code — see DOC-G |
| P1-4 Language/settings reset report | Fixed (reported behaviour) | **Partially addressed** | Core fix present: restore on `languagechange` `app.js:150-153` and `:531`; name/footer restored `:509-520`. Residual unchanged: initial static HTML is mixed-language and relies on `language.js` (`index.html:42-48` French lead/notes; `app.js:249` English settings copy on first paint) |
| P1-5 Licensing and provenance | Partial | **Partially addressed** | `THIRD_PARTY_NOTICES.md:1-98`; `data/SNPEDIA_DATA_SOURCE.txt:3-6` served (`server.py:46`) and linked from Settings (`app.js:249`); `data/genes/README.txt:5-13`. Still open: code license (R-4), metabolism has no licence grant (`THIRD_PARTY_NOTICES.md:28-29`), Food not in notices (DOC-A) |
| P1-6 Tests/README/ignore/CI | Partial | **Partially addressed** | Suite now **119 tests OK** (was 106); `.gitignore:1-29`; CI `ci.yml:18-35`. Still missing: linter config (none found), code license, browser smoke in CI, Python 3.9 job (Rec 3 / DOC-C) |
| F-1 CI fails on clean checkout | Fixed (2nd pass) | **Closed** | DB-dependent Food tests `skipUnless` snapshot exists `tests/test_food.py:107,125`; CI runs suite `ci.yml:20-21`. Mechanism inspected; clean-copy rerun is the prior pass's claim, not repeated here |
| F-2 CI syntax coverage incomplete | Fixed | **Closed** | `ci.yml:19` py-compiles server + all 8 scripts; `:26-35` node-checks 9 JS files incl. `food.js`, `theme.js`, `demo.js` |
| F-3 Food failure stuck on "Loading…" | Fixed | **Closed** | Catch clears `loading` before re-render `food.js:488-491`; error state + `#foodRetry` `:398-404`; not-loading branch `:446-448`; retry handler `:606-607` |
| F-4 Origins 1-marker 100% confidence | Fixed | **Closed** | `MIN_RELIABLE_ORIGINS_MARKERS=20` `server.py:632,940-941`; hero/badge/warning `origins.js:402,409-432`; notes suppressed `:238,362,377`; Summary refuses `summary.js:182-185`; test `tests/test_parsers.py:547` |
| F-5 Malformed JSON kills thread | Fixed | **Closed** | `read_json` returns `{}` for non-objects `server.py:1107-1115`; string-only session IDs `:196-201`; reset 400 `:1096-1097`; analyze 404 `:1160-1163`; `int(sampleIndex)` inside try `:1167-1182` |
| F-6 Zero-usable PLINK accepted | Fixed | **Closed** | `parse_dataset_calls` rejects empty calls for both formats `server.py:204-217`, used at `:1169`; test `tests/test_parsers.py:168` |
| F-7 `--host` LAN exposure / spoofable Host | Fixed | **Closed** | Non-loopback refused without `--allow-remote` + warning `server.py:1189-1205`; allowed-hosts construction `:1212-1216`; Host is not a peer check (documented `README.md:40-44,157-161`) |
| F-8 Prior audit reproduced a provider genotype | Fixed | **Closed** | Current audit disclaims genotypes (prior:20-22) and describes only the synthetic regression (prior:96-99); pattern search of the prior audit for `Rs…(ACGT;ACGT)` genotype titles: **no matches**. Aggregate archive counts remain in the old report (prior:36-37,110-113) — counts, not genotypes/IDs |

## B. Residual risk register R-1…R-15 (prior §7, updated by §8)

| ID | Risk (prior severity) | Disposition | Current evidence |
|---|---|---|---|
| R-1 | Provider archives + extracted profiles remain (High) | **Still open** | Presence check (names only, not opened): all three root archives present, `data/profiles/` exists. Acknowledged `README.md:168-171`; provenance/consent undocumented `THIRD_PARTY_NOTICES.md:89-93`; ignored `.gitignore:2-6` (verified `git check-ignore`; none tracked). No move/delete evidence |
| R-2 | Stale session directories may remain (High) | **Regressed** | **6 entries, all >24 h (≈63–64 h)** at check time — directly contradicting prior:323 "No session directories remain" and prior:338 "currently empty". Code intact: startup/hourly prune `server.py:80-108,1118,1211`, reset endpoints `:1093-1104`. State regressed, code did not; prune only fires at startup/import, so a dormant workspace accumulates stale sessions |
| R-3 | No encryption at rest / access control (High) | **Still open** | `README.md:163-164` "stores DNA data unencrypted"; `AGENTS.md:288-289`; uploads written plainly `server.py:1117-1150`. No app-level encryption added |
| R-4 | No code license (Medium) | **Still open** | No root `LICENSE` (only MIT texts inside `assets/flags/`, `assets/population-flags/`); `THIRD_PARTY_NOTICES.md:95-98`; `README.md:476`; `AGENTS.md:56`. No invented license — correct, but undecided |
| R-5 | CI red on clean checkout (was High) | **Closed** | Same evidence as F-1 (`tests/test_food.py:107,125`; `ci.yml:20-21`) |
| R-6 | Host/Origin/CSRF + ZIP limits (Mitigated) | **Closed** | Host/Origin/CSRF `server.py:135-193,1039-1050`; header set on every write `app.js:269,314,416,452`; ZIP caps `server.py:30-34,220-233,313-391`. Reverse proxy is fail-closed and documented `README.md:440-441` |
| R-7 | Analysis performance ~19 s cold (Medium) | **Still open** | No compact rsID table/cache added; per-analysis SQLite queries `server.py:528-548`. Only caches: origins panel (`:633-653`) and client gene partitions. No re-timing done (would need a large import) |
| R-8 | Only rsID A/C/G/T SNVs analysed (Improved) | **Partially addressed** | Accounting closed: `missingCalls` vs `unsupportedMarkers` separated `server.py:449-450,498-499`, warned `:294-297`, shown in footer `app.js:522-528`; zero-usable rejected `:212-216,288-292`. The SNV-only limitation itself remains by design |
| R-9 | Metabolism gene-level only (Medium) | **Still open** | Disclaimers intact (`index.html:129`; `README.md:223-227,443`; `metabolism.js:302`). No variant-level model added (Rec 7). Inherent limitation, correctly disclosed |
| R-10 | Report state memory-only (Mitigated) | **Closed** | Only non-DNA prefs persist: `helix-language` `language.js:120,126`, `helix-hide-negative` `app.js:59,143`, `helix-theme` `theme.js:2,8,26`. No `sessionStorage` DNA use; tests assert no storage in summary/food/demo (`tests/test_summary.py:48-49`, `tests/test_food.py:182-183`, `tests/test_demo.py:47-48`) |
| R-11 | `--host` LAN bind / spoofable Host | **Closed** | Same evidence as F-7 (`server.py:1189-1216`) |
| R-12 | Low-coverage Origins overconfidence | **Closed** | Same evidence as F-4 (`server.py:632,940-941`; `origins.js:402-432`; `summary.js:182-185`) |
| R-13 | Food stuck loading | **Closed** | Same evidence as F-3 (`food.js:488-494`) |
| R-14 | Malformed JSON kills thread | **Closed** | Same evidence as F-5 (`server.py:1107-1115,196-201`) |
| R-15 | Audit reproduced provider genotype | **Closed** | Same evidence as F-8 (no genotype-title pattern in prior audit; synthetic-only description) |

## C. Recommendations (prior §9, 1–7)

| ID | Recommendation | Disposition | Evidence |
|---|---|---|---|
| Rec 1 | Hygiene: move/delete archives, record consent/license; keep sessions empty | **Still open** | Archives/profiles present (R-1); sessions **not** empty (R-2, 6 stale); consent still undocumented (`THIRD_PARTY_NOTICES.md:89-93`) |
| Rec 2 | Legal: choose code license; confirm SNPedia/metabolism obligations | **Partially addressed** | SNPedia/HGNC/metabolism terms documented (§E); code license still absent (R-4); metabolism grant still none; Food missing from notices (DOC-A) |
| Rec 3 | CI fixed; browser smoke still optional | **Partially addressed** | CI master/syntax leg closed (`ci.yml:18-35`); no browser-smoke step in CI; Python 3.9 job also still absent (prior:648) |
| Rec 4 | Security: Host/Origin/CSRF/ZIP + `--allow-remote` warning | **Closed** | `server.py:135-193,1189-1205`; `app.js` header on all writes (above) |
| Rec 5 | Performance: compact rsID metadata + cache gene partitions | **Still open** | Gene partitions exist (`data/genes/`, served `server.py:1067`) but analysis path has no compact metadata (R-7) |
| Rec 6 | Strand/format selection UI + "report not persisted" UX | **Partially addressed** | Not-persisted documented (`README.md:459-460`; memory-only R-10). Strand UI **absent**: `inputForward` always `True` (`server.py:308,362`; default `:528`); no selector in `index.html`. Plus-strand assumption documented (`README.md:76-78`) |
| Rec 7 | Sourced variant-level metabolism model (CPIC/DPWG) | **Still open** | Still gene-level associations only (R-9); disclaimers present, no allele-activity model |

## D. Unnumbered narrative clauses (prior §§5, 6, 11, 13 + feature sections)

### D.1 Metabolism (§5) — M1…M7

| ID | Claim | Disposition | Evidence |
|---|---|---|---|
| M1 | Uses analysed findings; input→matched shown; ambiguous flagged; magnitude ≥2 notable | **Closed** | Profile bridge `app.js:7`; drawer `app.js:164-166`; notable chip `metabolism.js:449`; altered/magnitude logic `:199-208` |
| M2 | English labels for 46 substances / 28 roles / 45 sources, test-enforced | **Closed** | Recomputed: `en` = 46/28/45; `tests/test_parsers.py:238` (`test_english_labels_cover_catalog`) |
| M3 | Psychoactive expansion; psilocin gains UGT1A9/UGT1A10 | **Closed** | Catalog recomputed: 45 genes, 110 associations, 46 substances; Psilocine associations exist for CYP2D6, CYP3A4, MAOA, **UGT1A9, UGT1A10**; `README.md:201-204` |
| M4 | Category tabs, one "show my variants" switch, search/sort, collapsible Medicine filters | **Closed** | Shell controls `index.html:70-117`; ranking/filter code `metabolism.js:803-807,922`; tests `tests/test_medications.py:103,126` |
| M5 | "In plain words" everywhere; scoped SNPedia note (own substance/brand/topic only) | **Closed** | Helpers `app.js:15-30`; usages `metabolism.js:634-635,712-713`, `food.js:246`, `summary.js:65,95,135,163`; substance `plain` map = 46 bilingual entries (recomputed); tests `tests/test_summary.py:66-97` |
| M6 | Best-match/Gene-impact ranking; altered-response flagged first; display order ≠ risk | **Closed** | Ranking `metabolism.js:224-249,803-807,922`; altered flag `:282,302`; caveat `README.md:214-221` |
| M7 | Empty state import; analysis preserves tab; dataset-only heroes; PLINK placeholder labels; memory-only | **Partially addressed** | Code supports: `helixShowView({focus:false})` `app.js:474`; dataset-only naming `:509-513`; placeholder hiding `:41-55`. Browser scroll/hash behaviour and empty-state flow **not re-run** this pass (VER-2) |

### D.2 Origins (§11) — implementation + residual limitations

| ID | Claim | Disposition | Evidence |
|---|---|---|---|
| O-IMP | Panel/estimator/world outline/flags implemented and allowlisted | **Closed** | Panel recomputed 168 markers / 5 regions / 26 populations; estimator `server.py:866-1008`; `worldmap.js:2-3` regions AFR/AMR/EAS/EUR/SAS/OTHER; 22 population flags `server.py:48-53`; all in `STATIC_FILES:42-46`; tests `tests/test_parsers.py:394-423,502-525` |
| O-RES-1 | Coarse 5-super-population affinity only | **Still open** | Inherent; disclosed `README.md:449-456`, `origins.js:437` |
| O-RES-2 | AMR is an admixed (mixture) reference | **Still open** | Inherent; caveat `origins.js:456`, `README.md:348-351` |
| O-RES-3 | Intervals exclude LD modelling + reference-frequency uncertainty | **Still open** | Inherent; method text `origins.js:325-329` ("reflect panel coverage, not reference-frequency uncertainty"); `server.py:878-879` |
| O-RES-4 | BIC is an approximate heuristic, not a test | **Still open** | Inherent; `server.py:814-819`; `README.md:345-346` |
| O-RES-5 | Nearest refs = similarity ranking, normalised to 100%, not ancestry shares | **Still open** | Inherent; normalisation `origins.js:71,252`; test `tests/test_summary.py:59`; `README.md:333-337` |
| O-RES-6 | Flags label reference samples (e.g. sampled in Utah/Houston), not user country | **Still open** | Inherent; place labels `origins.js:34,39`; `THIRD_PARTY_NOTICES.md:84-85` |
| O-RES-7 | World outline is schematic, not a political map | **Still open** | Inherent; `THIRD_PARTY_NOTICES.md:64-69`; `worldmap.js:2`; `README.md:353-355` |
| O-RES-8 | Frequencies are a dated snapshot; rerun builder to refresh | **Partially addressed** | Current panel is fresh: `generated: 2026-12-08` in `data/origins.json` (3 days before this revalidation); rebuild path `README.md:369-378`, `scripts/build_origins.py:281`. No UI freshness/expiry indicator, so it will silently age |

### D.3 Medications, theme, food, summary, demo, verification claims

| ID | Claim | Disposition | Evidence |
|---|---|---|---|
| MED-1 | Snapshot counts: 521 entries, 300/country, 134 both, 494/145/89/357 coverage | **Closed** | Recomputed exactly: 521 medications; FR 300, US 300, both 134; coverage `{494 ranked, 145 metabolism, 89 gene, 357 product-ref}`; `RANKS=300` `scripts/build_medications.py:22`, coverage `:353-360` |
| MED-2 | U.S. rank approximate (unresolved fills, near cutoff) | **Still open** | Inherent to snapshot; unresolved tracked in data (`markets.US.unresolved`) and disclosed `README.md:246-247,273-274` |
| MED-3 | Label-derived summaries need individual review | **Still open** | No review-backlog evidence added; snapshot unchanged since prior audit |
| MED-4 | ClinPGx bulk 403 → CPIC/FDA/study fallback used | **Partially addressed** | Fallback sources present (`medications.json` sources: bdpm/cpic/meps/openMedic/rxnorm; `THIRD_PARTY_NOTICES.md:39-44`). Endpoint 403 status **not re-tested** (no network build run) |
| DARK-1 | Auto/light/dark, head bootstrap, `helix-theme` non-DNA, print stays light | **Closed** | `theme.js:1-45` (storage `:2,8,26`; system react `:34-37`); loaded first `index.html:10-17`; dark overrides `theme.css:67`+, print block `:2034`; tests `tests/test_parsers.py:528-540` |
| DARK-2 | Manual dark checks + Lighthouse 1.0 in dark | **Partially addressed** | Code/tests verified (above); browser/Lighthouse runs **not repeated** this pass |
| FOOD-1 | 19 topics/6 categories, bilingual, gene+rsID matching, no genotypes in catalog, allowlisted | **Closed** | Recomputed 19 topics / 6 categories (strong 5, moderate 9, limited 5); matching + "no annotated variant" nuance `README.md:300-316`; static entry `server.py:45`; tests `tests/test_food.py:41-185` |
| FOOD-2 | Small effects / population variance; not validated for diet decisions | **Still open** | Inherent; disclosed `README.md:444-448` |
| SUM-1 | Recap reuses feature providers; no second analysis; allowlisted | **Closed** | Providers consumed `summary.js:311` (+ metabolism/food providers tested `tests/test_summary.py:51-58`); no storage (`:48-49`); `STATIC_FILES` `server.py:42` |
| SUM-2 | Recap can hide context; must keep highlights-only copy + links | **Partially addressed** | Mitigation present: "recap… nothing here is a new analysis" `summary.js:31`, per-tab links `:255` and passim. Inherent flattening risk remains by design |
| DEMO-1 | Redirect + gated loader hides/disables upload & session controls | **Closed** | `demo.html:6`; gate `demo.js:2`; hide/disable `:18-22,40-42`; assets allowlisted `server.py:42-43`; loads `index.html:143` |
| DEMO-2 | Payload is synthetic (no provider/session data), populated, 600k scale | **Closed** | Builder contract `scripts/build_demo_profile.py:1-11,33`; recomputed payload: 384 findings, `inputMarkers=600000`, origins used 164/168 reliable; forbidden-string + scale tests `tests/test_demo.py:29-61` |
| DEMO-3 | Static-only limits; Pages URL once enabled from `main`/root | **Partially addressed** | Static-only by construction (`demo.js:60-65` fetches JSON only). Pages enablement/URL **cannot be verified offline**; instructions `README.md:124-132` |
| VER-1 | Unit tests + py_compile + node checks pass (§6/§12) | **Closed** | Re-run this pass: **119 tests OK**, all py_compile/node checks pass (supersedes prior "106 / eight checks") |
| VER-2 | Lighthouse 1.0 + browser smokes, console/off-origin clean (§6/§12) | **Partially addressed** | Not re-run (code/docs pass only; no browser tooling). No code-level regression found, but the 1.0 scores are now **stale evidence**, not re-verified facts |

## E. Documentation drift cross-check (README / AGENTS / THIRD_PARTY vs code)

### E.1 Claims verified accurate (no drift)

| Claim | Verdict | Evidence |
|---|---|---|
| ZIP limits 4,096 / 2 GiB / 1 GiB / 50 raw (`README.md:69-72`) | Accurate | `server.py:30-34,313-391` |
| Plus-strand + minus complement + ambiguous (`README.md:76-78`) | Accurate | `server.py:537-542,564-566` |
| Extractor streams, anonymises FAM, prints counts only (`README.md:84-97`) | Accurate (code-inspected) | `scripts/extract_plink_profiles.py` (CI-compiled `ci.yml:19`); tests `tests/test_profile_extraction.py:51-145` |
| Sessions 24 h prune at startup + ≤hourly (`README.md:152-156`) | Accurate code; **workspace state now contradicts "empty"** (R-2) | `server.py:80-108,1118,1211` |
| Host/Origin/`X-Helix-Request`, `--allow-remote` (`README.md:40-44,157-161`) | Accurate | `server.py:135-193,1189-1216` |
| Only non-DNA prefs in browser storage (`README.md:165-167`) | Accurate | R-10 evidence |
| Metabolism 45 genes; food 19/6; origins 168/5/26; meds 300+300/521 (`README.md:195-196,283-285,320-322,242-247`; `AGENTS.md:110-116`) | Accurate — all recomputed | §D.1–D.3 counts |
| Demo 600k padding, findings-only payload (`README.md:107-115`) | Accurate | `scripts/build_demo_profile.py:33`; payload recomputed; `tests/test_demo.py:54-61` |
| Origins rebuild flags/workers (`README.md:369-378`) | Accurate | `scripts/build_origins.py:281` (`--workers` default 6) |
| STATIC_FILES completeness incl. `language.js`/`theme.*`/`food.*`/`summary.*`/`origins`/`worldmap` + SOURCE txt (`AGENTS.md:177-184,256-274`) | Accurate | `server.py:41-67,52-53`; load order `index.html:10,136-143` |
| CSP `script-src/style-src 'self'` (`AGENTS.md:185-186`) | Accurate | `server.py:59-63` |
| SNPedia 216,532 pages / 11,849 genes (`data/SNPEDIA_DATA_SOURCE.txt:8`) | Accurate (aggregate re-count) | DB `COUNT(*)=216532`; `data/genes/index.json` = 11,849 entries. SNP/genotype split not re-derived |
| Flag assets: 22 population + FR/US country (`README.md:415-416`) | Accurate | `assets/population-flags/` = 22 SVGs; `assets/flags/` = `fr.svg`, `us.svg` |

### E.2 Drift found

See §F (DOC-A…DOC-G). Headlines: Food absent from `THIRD_PARTY_NOTICES.md`;
`AGENTS.md` architecture/test inventory omits medication scripts and
`test_medications.py`; Python 3.9+ promise untested in CI; "current audit" pointers and
prior test counts are stale; prior §4 P1-3 text is internally superseded by §8.

## F. Licensing / attribution findings (severity-ranked, outside the 70 denominator)

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| NEW-1 | **High** | Stale-session state regressed (manifestation of R-2): owner action needed — delete via Settings → Delete local DNA data / `reset-all`, or remove `data/sessions/*` after confirmation; the hourly prune will then keep it from silently re-accumulating only while the server runs/downloads | §B R-2; `server.py:80-108,1102-1104` |
| DOC-A | Low | `THIRD_PARTY_NOTICES.md` has **no Food section** — `data/food.json` and its source terms (SNPedia-derived copy is CC BY-NC-SA 3.0) are only covered in `README.md:469-471`. Attribution obligation exists but is not consolidated in the notices file | Grep `food.json|Food` in `THIRD_PARTY_NOTICES.md`: no matches; SNPedia terms `THIRD_PARTY_NOTICES.md:3-16` |
| DOC-B | Low | `AGENTS.md` architecture tree omits `scripts/build_medications.py`, `collect_medication_labels.py`, `medication_label_facts.py` and omits `tests/test_medications.py` from its test inventory, although CI compiles/tests them and `README.md:262-276` documents them | `AGENTS.md:89-105` vs `ci.yml:19`, `scripts/` listing, `tests/test_medications.py` |
| DOC-C | Low | "Python 3.9 or newer" (`README.md:11`, `start-helix.bat:7`) is untested: CI runs only 3.12 (`ci.yml:17`). Prior optional recommendation (prior:648) still open. Code relies on postponed annotations (`server.py:1); 3.9 runtime compatibility is plausible but unverified | `ci.yml:17`; `README.md:11` |
| DOC-D | Low | Currency pointers stale: README/AGENTS still call the 2026-12-08 audit "current" (`README.md:426,480-484`; `AGENTS.md:106,447-448`), and prior §6/§12 counts (106 tests, eight JS checks) are superseded (119 tests, nine JS checks incl. `demo.js`) | This pass's re-run; `ci.yml:26-35` |
| DOC-E | Low | Origins counter conflation: markers failing allele-count/frequency checks are labelled `"palindromic"` (`server.py:905-913`), so a future panel with missing frequencies would misreport coverage. Current panel cannot trigger it (integrity test `tests/test_parsers.py:403-423` requires 2 alleles + numeric frequencies for every marker) | `server.py:905-913` |
| DOC-G | Low | Prior audit internal inconsistency: §4/P1-3 says "no periodic TTL during a long-running server" and "two old directories remain" (prior:166-167), superseded by §8 hourly prune (prior:323). Current code matches §8 (`server.py:101-108`) — the §4 sentence should not be relied on | Prior:166-167 vs prior:323; `server.py:101-108` |

### Licensing conclusions per source

- **SNPedia CC BY-NC-SA 3.0 — correctly preserved.** `THIRD_PARTY_NOTICES.md:8-16`,
  `data/SNPEDIA_DATA_SOURCE.txt:6`, `data/genes/README.txt:12`, Settings link
  (`app.js:249` → served `server.py:46`), in-UI attribution on notes
  (`app.js:22-30`, `lang="en"`). No drift found.
- **HGNC CC0 — correctly preserved.** `THIRD_PARTY_NOTICES.md:18-22` (CC0 1.0),
  `data/genes/README.txt:5-7`. Consistent.
- **Natural Earth public domain (worldmap.js) — correctly preserved in all four places:**
  `THIRD_PARTY_NOTICES.md:64-69`, `worldmap.js:2` (+ embedded `source` field),
  `scripts/build_world_map.py:10,178,206`, `README.md:353-355`. Schematic
  non-political framing intact.
- **Metabolism source terms — honestly partial (unchanged).** Sources retain their own
  terms; no redistribution grant invented (`THIRD_PARTY_NOTICES.md:26-29`,
  `README.md:467-468`). Medication public-input licences (Open Licence, BDPM, MEPS,
  RxNorm, CPIC/FDA/openFDA) are itemised `THIRD_PARTY_NOTICES.md:30-44` — no drift vs
  `README.md:253-276` input table.
- **Flag icons MIT — correctly preserved.** Texts present
  (`assets/population-flags/LICENSE:1-3` HatScripts 2026; `assets/flags/LICENSE:1-3`
  Lipiridis); notices `THIRD_PARTY_NOTICES.md:71-85` match actual contents
  (22 + FR/US).
- **Origins panel/frequencies — citations intact, reuse caveat intact.**
  `THIRD_PARTY_NOTICES.md:48-62` (Kidd/Kosoy/Pakstis DOIs, Ensembl/gnomAD/1000G,
  "check terms before redistributing"); builder never reads personal genotypes
  (`scripts/build_origins.py:9`). No invented licence.
- **Code licence — still none, and none invented.** `THIRD_PARTY_NOTICES.md:95-98`,
  `README.md:476`, `AGENTS.md:56` all state this consistently. The gap is a pending
  owner decision (R-4), not a documentation error.
- **Provider archives** — correctly described as undocumented consent/licence
  (`THIRD_PARTY_NOTICES.md:87-93`); the risk is the workspace state (R-1), not the notice.

## G. Appendix A — §2 scorecard rows mapped (not separately counted)

| Scorecard row (prior §2) | Prior label | Revalidated |
|---|---|---|
| Browser runtime | Fixed | **Closed** (P0-1) |
| Scientific correctness | Fixed with caveat | **Partially addressed** (P0-2 closed; R-9/Rec 6–7 open) |
| Privacy / sensitive data | High residual risk | **Still open** (R-1/R-2/R-3) |
| Local API security | Fixed | **Closed** (R-6, Rec 4) |
| Raw-text import | Fixed | **Closed** (P1-1) |
| PLINK validation | Fixed | **Closed** (P1-2, F-6) |
| Session lifecycle | Mostly fixed | **Partially addressed** (P1-3; state regressed R-2) |
| Accessibility | Fixed for audited screens | **Partially addressed** (VER-2: scores not re-run) |
| Deployment | Improved | **Partially addressed** (`--host` fixed F-7; launcher still Windows-first `start-helix.bat:28-40`) |
| Maintainability | Improved | **Partially addressed** (P1-6: no linter/browser CI/license) |
| Licensing / provenance | Partial | **Partially addressed** (P1-5/R-4/DOC-A) |

## Limitations of this revalidation

- Browser/Lighthouse behaviour (VER-2, DARK-2, M7, DEMO-3) was assessed from code and
  wiring tests only; no browser session was driven and no Lighthouse run was repeated.
- Clean-checkout CI (F-1/R-5) was verified by inspecting the `skipUnless` mechanism and
  running the full suite **with** the snapshot present (119 OK), not by a fresh copy
  without `data/snpedia.sqlite`.
- Network builders (`build_origins.py`, `build_world_map.py`, medication collectors)
  were not re-run; generated outputs were counted instead. ClinPGx 403 status (MED-4)
  is therefore unverified.
- Analysis timing (R-7) was not re-measured; disposition rests on absence of any
  compact-metadata implementation in the code path.
- Genotype-level correctness was re-verified via the synthetic orientation test and code
  paths only; no real profile was imported or inspected.

## Recommended owner actions (in order)

1. **Now (privacy):** clear the 6 stale sessions (Settings → Delete local DNA data),
   then decide the archives/`data/profiles/` move-or-delete (R-1/R-2/NEW-1).
2. **Before any distribution (legal):** choose and add a code licence (R-4/Rec 2);
   add the missing Food section to `THIRD_PARTY_NOTICES.md` (DOC-A).
3. **Docs hygiene:** refresh AGENTS architecture/test lists (DOC-B), "current audit"
   pointers + counts (DOC-D), and either test Python 3.9 in CI or raise the documented
   minimum (DOC-C).
4. **Engineering backlog unchanged:** compact rsID metadata (R-7/Rec 5), strand-selection
   UI (Rec 6), browser smoke in CI (Rec 3), split the origins palindromic counter
   (DOC-E), and re-run Lighthouse if accessibility claims are to be restated (VER-2).
