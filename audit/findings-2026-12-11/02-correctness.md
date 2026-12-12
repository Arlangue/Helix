# Helix correctness audit — parsers, strand orientation, origins estimator, JS consumption

- **Date:** 2026-12-11
- **Cell:** `cell-kwm29z-mxj1v7tsgwg` (correctness audit, report only — no code changed)
- **Scope:** `server.py` raw/PLINK parsers, `analyze_calls` orientation handling, `estimate_origins`
  and helpers, plus JS consumption in `app.js`, `origins.js`, `metabolism.js`, `food.js`,
  `summary.js`; reference-data shape in `data/origins.json`, `data/food.json`,
  `data/metabolism.json`, `data/medications.json`; covering tests in `tests/test_parsers.py`,
  `tests/test_food.py`, `tests/test_summary.py`.
- **Method:** full read of the in-scope code against the invariants in `AGENTS.md`, the existing
  test suite, and small synthetic probes run against the real parser/estimator functions
  (temporary files and a temporary synthetic SNPedia-shaped SQLite DB only).
- **Privacy:** no real genotypes, sample IDs, sessions, or provider archives were opened,
  printed, or copied. All probe inputs below are synthetic one-marker examples. Aggregate
  reference-catalog counts (panel sizes, marker completeness) are not personal data.
- **Baseline:** `python -m unittest discover -s tests -v` — **119 tests ran, OK** (2026-12-11).

## Summary of findings

| Severity | Count | IDs |
|---|---:|---|
| Critical / High | 0 | — |
| Medium | 4 | C-01 … C-04 |
| Low | 10 | C-05 … C-14 |
| Info | 4 | C-15 … C-18 |
| **Total** | **18** | |

No invariant is silently violated at the core report level: strand handling, ambiguous
flagging, missing/unsupported accounting, zero-call rejection, and origins caveats are all
implemented and tested (see “Verified invariants”). The medium findings are about choices
that are flagged in the report/drawer but lose their warning (or pick a single page) when the
same finding is quoted downstream, one parser path that can turn a multi-base allele into a
false SNV call, and one summary-tab plain-words path that bypasses the low-coverage guard.

---

## Medium findings

### C-01 (Medium) — Ambiguous findings still pick the direct page, and downstream quotes lose the ambiguous flag

- **Evidence:**
  - `server.py:566-578` computes `ambiguous = direct_title != complement_title and direct_exists and complement_exists`, but then unconditionally uses the direct page (`genotype_title = direct_title`) whenever it exists. The finding keeps the direct page’s `summary`, `magnitude`, and `repute` (`server.py:590-605`); only `ambiguous: True` and the `orientationAssumptions` counter (`server.py:583-584,622-623`) record the problem.
  - The report itself does surface the flag: list badge `app.js:119`, drawer line `app.js:166`, footer count `app.js:526`.
  - Downstream consumers drop it: the shared note helper `helixSnpediaNote` (`app.js:22-31`) renders only gene/rsid + summary — no ambiguous marker; `notePayload` in `metabolism.js:573-581` does not even carry `ambiguous` through; the Summary overview lead note and top list show magnitude/summary with no ⚠ (`summary.js:94-110`), as do the metabolism/food Summary cards (`summary.js:135-138,163-166`). (Variant chips on the Metabolism/Food tabs do show ⚠ — `metabolism.js:446,454`, `food.js:149,164` — but the card-level SNPedia notes on those same tabs do not.)
  - Synthetic probe (temporary DB shaped like `tests/test_parsers.py:188-209`): with both `Rs…(A;A)` (magnitude 1) and `Rs…(T;T)` (magnitude 9) pages present for a plus-orientation call, the finding returned `genotype=A;A, ambiguous=True, magnitude=1, summary=<direct page text>`. The existing orientation test documents the same pattern with opposite-repute pages (`tests/test_parsers.py:198-230`: magnitude 3 “Good” vs magnitude 2 “Bad”, finding keeps the direct page and `ambiguous=True`).
- **Impact:** AGENTS.md requires: if both pages exist, mark `ambiguous` and “never silently pick one”. The choice is not silent in the report, but every downstream quote (substance card, medicine card, food card, all three Summary cards) presents exactly one page’s text as “the” SNPedia annotation for that variant, with no indication a second, possibly opposite, page exists. A user reading only a Metabolism/Summary card can be misled about which interpretation was matched.
- **Recommendation:** propagate `ambiguous` through `notePayload` (`metabolism.js:580`), the food/metabolism summary note payloads (`food.js:530-535`), and `helixSnpediaNote` (`app.js:22-31`); either suppress the quoted summary for ambiguous findings or render an explicit “orientation ambiguous — two SNPedia pages match” marker next to the quote, mirroring the report badge at `app.js:119`. Add a test asserting the note is suppressed/marked when `ambiguous` is true.

### C-02 (Medium) — “Complemented fallback” can override a *known* orientation

- **Evidence:** `server.py:575-579`: when the direct (already orientation-normalized) page is missing but the complement page exists, the finding adopts the complement page with `strandMatch="complemented fallback"`, regardless of whether `StabilizedOrientation` was known. It is counted as an assumption (`server.py:583-584`) and labeled in the drawer (`app.js:133-141,166`), and variant chips show `input → matched` (`metabolism.js:262-267,437-452`; `food.js:139-162`).
- **Probe (synthetic DB):** minus-orientation variant, input synthetic call complementing to the oriented genotype, with only the plus-strand page present → finding `orientation="minus"`, `strandMatch="complemented fallback"`, `genotype=<plus-strand alleles>`, summary taken from the plus-strand page. A plus-orientation variant with only its complement page present behaves the same way. So the fallback effectively undoes the AGENTS.md rule “`StabilizedOrientation=minus` variants must be complemented before genotype lookup” whenever the correctly-oriented page is absent.
- **Impact:** the quoted SNPedia summary can describe the opposite-strand genotype while `orientation` still reads `minus`. The label is honest in the drawer, but the card-level SNPedia notes (C-01) quote the fallback page’s text with no fallback marker. Where SNPedia genotype-page strand naming genuinely disagrees with the Rsnum stabilized orientation this rescue may be intentional — but nothing distinguishes “orientation unknown, fallback is the only evidence” from “orientation known, fallback contradicts it”.
- **Recommendation:** restrict the complement fallback to findings whose orientation is missing/unknown, or keep it for known orientations only with an explicit “fallback complement — verify strand” marker propagated to every consumer that quotes the summary (same plumbing as C-01). Add tests for both known-orientation cases above.

### C-03 (Medium) — Raw 5-column rows with a multi-base first allele are reinterpreted as a diploid SNV

- **Evidence:** `raw_genotype` (`server.py:403-408`) returns `fields[3] + fields[4]` only when both allele fields are single characters; otherwise it falls back to returning `fields[3]` alone as if it were a 4-column genotype. A two-base `fields[3]` then passes the SNV regex `[ACGT]{2}` at `server.py:437-439`.
- **Probe (synthetic raw files through `parse_raw_calls`):**
  - `rs… <TAB> 1 <TAB> 100 <TAB> AT <TAB> A` → call `(A, T)` — a multi-base insertion allele became a fake diploid SNV.
  - `… AC … G` → call `(A, C)`. But the mirror case `A / AT` correctly lands in `unsupportedMarkers`.
- **Impact:** a 5-column indel/non-SNV row can enter `calls` as a plausible SNV genotype, potentially matching a SNPedia genotype page and producing a finding for a variant the user does not have in that form. It also breaks the AGENTS.md accounting invariant (“missing versus unsupported … so indels do not look like absent data” — here an indel looks like a *present SNV*). The asymmetry (allele1 multi-base misparsed, allele2 multi-base rejected) makes it depend on which allele carries the indel.
- **Recommendation:** for rows with ≥5 fields, require both allele fields to be single A/C/G/T characters (or a recognized missing token); anything else is `unsupportedMarkers` — never fall back to interpreting `fields[3]` as a genotype. Keep the 4-column path unchanged. Add a regression test with multi-base allele1/allele2 rows in TSV and CSV form.

### C-04 (Medium) — Summary “plain words” origins line ignores the low-coverage guard

- **Evidence:** `helixOriginsSummary` returns the top region plus `reliable: coverage.reliable !== false` (`origins.js:500-521`). The Summary card body correctly refuses to summarize unreliable estimates (`summary.js:182-192`, “too uncertain to summarize here” — asserted by `tests/test_summary.py:47`). But `body()` computes the plain-words line from `data.origins.top` whenever `available` is true, with no `reliable` check (`summary.js:232-238`): “The marker panel is most similar to X at Y%…”.
- **Impact:** for a file with <20 usable panel markers (`server.py:632,941`), the Summary card simultaneously says the estimate is too uncertain to summarize *and* states the top affinity and percentage in plain words directly above it — the guard exists in the body but is bypassed by the recap line, which is exactly the text most likely to be read. (The Origins tab itself handles low coverage correctly with a dedicated notice, `origins.js:409-414,437-441`.)
- **Recommendation:** gate `originsPlain` on `data.origins.reliable !== false` (and non-empty `top`), mirroring `originsBody`. Add a static/behavioural test: the string “too uncertain to summarize” path must not also emit a top-region plain-words claim.

---

## Low findings

### C-05 (Low) — Metabolism “Altered response” badge is driven by SNPedia magnitude and keyword regex, with a negation blind spot

- **Evidence:** `variantAltersResponse` (`metabolism.js:200-209`) returns true for `repute=bad`, for `magnitude >= 2` alone, or if the English summary matches broad stems (`lower|affect|metaboli[sz]er|…`). False negatives: any summary containing “normal” returns false first — including “not normal, reduced metabolism”. The badge “Altered response” is rendered at `metabolism.js:282`, drives per-gene ordering (`metabolism.js:249`), and propagates into Summary sorting (`metabolism.js:922` sorts by `alteredGenes` first).
- **Impact:** AGENTS.md and the app’s own plain words define magnitude as community interest, “not your risk or a diagnosis” (`app.js:32-40`; food cards repeat it at `food.js:151`). Using `magnitude >= 2` as evidence a drug response is *altered* quietly reinterprets a research-attention score as a pharmacogenetic effect, and the negation blind spot misclassifies summaries that explicitly deny normality. The card caveat (“Not a prediction… nor a dosing recommendation”, `metabolism.js:302`) mitigates but does not retract the badge wording.
- **Recommendation:** drop the magnitude-only rule (keep `repute` + explicit effect language), handle negations (“not normal”, “no longer/less effective” already partially covered), and/or relabel the badge to what it is, e.g. “SNPedia annotation mentions an effect”. See also the display-ranking weights at `metabolism.js:48-52,211-219` (documented as ranking-only — acceptable, but the badge is not).

### C-06 (Low) — SNPedia-note scoping matches substrings of short/generic tokens, no word boundaries

- **Evidence:** substance scoping splits catalog names/labels/aliases into words of length ≥3 and tests `summary.includes(word)` on the normalized English summary (`metabolism.js:525-535`); medicine scoping does the same at `metabolism.js:560-568`; food scoping uses length ≥4 tokens from topic titles (EN+FR) **and gene symbols** (`food.js:110-116`).
- **Impact:** current catalog titles contain generic tokens that qualify a note: “Food reward” and “Eczema and food sensitization” → token `food`; “Iron absorption” → token `iron` (substring of “environment…”). Any matched variant whose SNPedia summary merely mentions such a word can have its quote promoted to that card. This weakens the AGENTS.md invariant that the note “only appears when the note names the card's own substance, medicine or topic (catalog label, brand alias or topic title)” — the food implementation additionally accepts a bare gene-symbol mention (`food.js:106-117` comment), which AGENTS.md does not list. The attached scope sentence is hover-only (C-12), so a wrongly promoted quote carries little visible correction.
- **Recommendation:** match whole words/phrases (word-boundary regex on the normalized summary), require distinctive tokens (drop a small stop-word/generic list such as “food”, “iron” alone, “vitamin”), and either align food scoping with AGENTS.md (title/label only) or update AGENTS.md to bless gene-symbol qualification explicitly. Add unit-style fixtures with “environment” / “food” decoy summaries.

### C-07 (Low) — Metabolism matching is exact-case gene symbols only; food matching (symbols + rsIDs + aliases) is not mirrored

- **Evidence:** `collectUserData` (`metabolism.js:320-334`) attaches findings by exact catalog symbol from `finding.genes`/`finding.gene` split on `[,/]` (`app.js:74-80`), with no case normalization and no rsID/alias path. Food, by contrast, upper-cases symbols and matches catalog `match` aliases **and** rsIDs (`food.js:49-89`), specifically because “SNPedia pages sometimes use a neighbouring symbol” (`food.js:49-51`). The metabolism catalog gene entries carry only `role` + `associations` (verified in `data/metabolism.json`: 45 genes, 46 substances, 46 `plain` entries) — there is no rsID/alias data to match against.
- **Impact:** false negatives only (no wrong claims): a variant whose SNPedia `gene` field uses a neighbouring or differently-cased symbol will not attach to its Metabolism substance/medicine cards, understating “variants in these genes” and possibly showing “No matching variant” (`metabolism.js:501-509`) where the Food tab (same finding) shows a match. The two tabs can therefore disagree about the same finding, contrary to the “providers reuse the feature views' matching logic” spirit (`metabolism.js:912-913`).
- **Recommendation:** add `match` aliases and/or rsIDs per metabolism gene (mirroring `data/food.json` gene entries) and use the same upper-cased symbol + rsID matching as `food.js:59-89`. At minimum, upper-case symbols in `collectUserData` for parity with food.

### C-08 (Low) — Nearest-reference ranking sums log-likelihoods over unequal marker counts

- **Evidence:** `nearest_populations` scores each population by summed log-likelihood over the markers it happens to have frequencies for (`server.py:721-740`, sort at `:740`; bootstrap rescoring at `:747-759` has the same property), requiring only ≥50% coverage (`:718`). All likelihood terms are ≤0, so a population missing markers is missing penalties.
- **Probe (synthetic observations):** FULL present for 4 markers with per-marker LL −1.0 (sum −4) vs HALF present for 2 markers with per-marker LL −1.5 (sum −3, *worse* per marker) → HALF ranked first with `relative=1.0`. Ranking by mean LL or over common markers reverses this.
- **Impact on the current panel is bounded:** verified against `data/origins.json` (reference data only) — 168 markers, 5 regions, 26 populations; `populationFrequencies` present for 167–168 of 168 markers for every population (YRI/MSL/ESN each miss exactly one). So today the bias is at most one marker’s term, but the estimator is wrong in principle and a future panel rebuild with sparser population frequencies would inherit it silently. The JS similarity shares (`origins.js:71-94,241`) then renormalize these skewed `relative` values to 100%.
- **Recommendation:** rank by mean log-likelihood, or restrict scoring to markers present for all candidate populations in the leading group; keep reporting `markers` used (`server.py:767`) so the UI can disclose differing coverage. Add a synthetic test with unequal coverage (the probe above).

### C-09 (Low) — Origins coverage conflates malformed/missing-frequency markers into “palindromic”

- **Evidence:** one branch (`server.py:905-913`) labels a marker `palindromic` and increments the palindromic counter for *any* of: allele list length ≠2, A/T or C/G alleles, **or** a missing/non-numeric frequency for any region.
- **Probe (synthetic panel):** a marker missing one region frequency and a marker with 3 alleles both came back `status="palindromic"`, `coverage.palindromic=2`.
- **Impact:** latent today — verified the shipped panel has 0 markers with missing region frequencies and 0 with allele-count ≠2 (and exactly 4 palindromic markers, matching the demo-era expectation of 164 usable). But a future `scripts/build_origins.py` rebuild that drops a frequency would misreport the cause in the UI counts (`origins.js:396-397,434-435`) and in the per-marker status column, and would inflate the “palindromic skipped because orientation is ambiguous” explanation (`origins.js:337`) for markers that are actually broken reference data. AGENTS.md requires missing/unmapped to be counted “instead of silently dropping them” — they are counted, but under the wrong name.
- **Recommendation:** split the branch: `palindromic` only for A/T–C/G allele pairs; a separate status/counter (e.g. `invalid`) for wrong allele count or missing/non-numeric frequencies. Extend `tests/test_parsers.py:403-423` panel-integrity checks accordingly (they already assert the current panel is clean, which is why this is latent).

### C-10 (Low) — Conflicting-duplicate handling resurrects a call if the rsID appears a third time

- **Evidence:** raw parser pops the call on conflict (`server.py:441-445`) but does not remember the rsID as poisoned; PLINK parser identical (`server.py:491-495`). Existing tests cover exactly one conflict (`tests/test_parsers.py:141-148`).
- **Probe (synthetic raw file):** rows `AA`, then `CC`, then `AA` for the same rsID → final `calls` contains `(A,A)` with `conflictingDuplicates=1`. A valid row followed by a missing row (`AA`, `--`) likewise keeps the call while counting `missingCalls=1`.
- **Impact:** merged/concatenated provider files (a plausible way duplicates arise) can yield an arbitrary surviving genotype at a demonstrably conflicting marker, while the footer still reports the conflict count — the surviving call then flows into analysis, origins dosage, and all downstream tabs as if uncontested. Rare in single-provider files, hence Low.
- **Recommendation:** keep a `conflicted` set per parse; once an rsID conflicts, ignore all later rows for it (still counting rows/conflicts as appropriate). Decide and document whether a later missing/unsupported row retracts an earlier valid call (currently it does not).

### C-11 (Low) — PLINK allele validity uses substring membership (`allele in "ACGT"`)

- **Evidence:** `server.py:485`: `if allele1 not in "ACGT" or allele2 not in "ACGT"`. For multi-character BIM alleles Python substring semantics apply: `"AC" in "ACGT"` is `True` (also `"" in "ACGT"` is `True`, though `split()` prevents empty fields).
- **Probe (synthetic PLINK set):** BIM allele `AC` → call `('AC', 'AC')` counted as an input marker; allele `AT` (not a substring) correctly counted `unsupportedMarkers=1` (`tests/test_parsers.py:150-157` covers only the single-letter non-ACGT case with allele `I`).
- **Impact:** the calls-map invariant “tuple of two single-base alleles” (assumed by `analyze_calls` joins at `server.py:538,544-546` and by origins dosage at `:927`) is broken at the parser boundary. Downstream, the 4-character join simply fails to match any genotype page (unmatched, not a false finding in the probe), but `unsupportedMarkers` accounting — an explicit AGENTS.md invariant — depends on whether an indel allele string happens to be a substring of `ACGT`.
- **Recommendation:** test membership in a set of one-character strings, e.g. `allele not in {"A","C","G","T"}` after the existing `.upper()`. Add a BIM fixture with a two-character allele.

### C-12 (Low) — SNPedia-note scope caveat is hover-only (`title` attribute), not visible text

- **Evidence:** `helixSnpediaNote` puts the per-tab scope sentence into the paragraph’s `title` attribute only (`app.js:26-30`); the visible content is the label (“SNPedia · GENE · rs…”) plus the quoted summary. No CSS renders `title` (`styles.css:97-98` has no `attr()`/pseudo-element content — verified by grep). Callers pass careful scopes (`metabolism.js:618-621,693-696`; `food.js:226-229`; `summary.js:95-98,135-138,163-166`), and tests assert those strings exist (`tests/test_summary.py:99-106`), but sighted keyboard/touch users never see them on the note itself.
- **Impact:** AGENTS.md invariant: SNPedia text must stay “paired with the tab's own caveat”. In practice the pairing is a tooltip. Adjacent visible caveats exist on some cards (food per-topic caveat inside `<details>`, `food.js:255`; metabolism impact note, `metabolism.js:302`), but substance cards rely on the note’s own scope.
- **Recommendation:** render the scope as visible small text inside `.snpedia-note` (screen-reader and touch friendly), or explicitly document in AGENTS.md that the caveat is tooltip-only and ensure an equivalent visible caveat exists on every card type that can carry a note.

### C-13 (Low) — Report plain-words line cites the *input* genotype while the SNPedia summary describes the *matched* genotype

- **Evidence:** `findingPlain` builds “SNPedia has a research note for {genotype} at {rsid}…” from `f.inputGenotype` (`app.js:32-40`). For complemented/fallback findings the quoted summary belongs to `f.genotype` (the drawer distinguishes both, `app.js:164-166`; the list tooltip also clarifies, `app.js:119`).
- **Impact:** on the report list — the most-read surface — a complemented finding’s plain line names a genotype string for which no SNPedia page exists under that rsID, inviting confusion when the user searches SNPedia. The magnitude caveat in the same sentence is correct and should be kept.
- **Recommendation:** phrase the plain line around the matched genotype (or both: “imported X, matched SNPedia genotype Y”), consistent with the drawer wording at `app.js:164-165`.

### C-14 (Low) — Medicine plain-words line picks a catalog claim by type priority, ignoring which gene the user actually matched

- **Evidence:** `medicationPlain(entry)` (`metabolism.js:583-598`) takes the first claim in `claimOrder` (`metabolism.js:47`: metabolism > transport > guideline > regulator > research) that has text in the current language — it receives no `userData`. The per-gene impact section below it is correctly gene-specific (`metabolism.js:238-304`), and 326 of 440 catalog claims carry EN/FR text (verified against `data/medications.json`: 521 medications, 544 ingredients).
- **Impact:** the “In plain words” line above a medicine card can describe the medicine’s metabolism-pathway gene while the user’s matched variant is in a different (e.g. transporter) gene shown below. The claim text itself is factual catalog copy about the medicine, so this is a relevance/attribution weakness rather than a false statement — but AGENTS.md’s plain-words invariant (“restate the tab’s existing caveat, never add a claim”) is only loosely honored when the chosen claim is unrelated to the personal match.
- **Recommendation:** derive the plain line from `explainedGenes(entry, userData)`’s top gene claim when the user has matches (pass `userData` into `medicationPlain`), falling back to the current generic catalog sentence when there is no match or no claim text.

---

## Info findings

### C-15 (Info) — Origins “supported” wording is stronger than the heuristic, and estimator failures are reported as panel-load failures

- `componentsNote` says smaller shares are “not statistically supported” / “All five groups are supported by this check” (`origins.js:368-373`), while the method details correctly call BIC selection “a model-selection heuristic, not a hypothesis test or a validated ancestry model” (`origins.js:340`; `server.py:815-820`). Soften the card-level wording to match (“the BIC check prefers N components”).
- If `estimate_origins` throws after the panel loads, the handler swallows it to `origins=None` (`server.py:1171-1176`) and the UI reports “panel could not be loaded… rebuild data/origins.json” (`origins.js:389-393`) — a misleading remedy for a fit failure. Distinguish load-failure from fit-failure in the payload/message. (Related latent fragility: `margin` indexes `ranking[1]` unguarded at `server.py:998`; harmless for the shipped 5-region panel, but `load_origins_panel` at `:650` only requires non-empty `regions`.)

### C-16 (Info) — Raw `markerCount` counts input rows, and chromosome/position fields are unvalidated

- `raw_text_dataset` sets `markerCount` to `inputRows` (`server.py:305`) — including missing/unsupported/duplicate rows — and the profile chooser displays it as “N markers” (`app.js:376`). Analysis stats correctly use `inputMarkers = len(calls)` (`server.py:447`; `app.js:506,518`), so only the chooser label overstates. PLINK sets `markerCount` to BIM variants (`server.py:359`), a different quantity under the same name.
- Probe: a synthetic row with chromosome `XX` / position `YY` parses as a valid call — `parse_raw_calls` never inspects fields 2–3 (`server.py:411-445`). Column *positions* are enforced (genotype must be field 4/5), so shifted-column files still fail safe to missing/unsupported, but garbage coordinates pass silently. Low risk; consider validating chromosome/position shape or documenting the leniency. Also note PLINK sets are validated at import (`server.py:254-283`) but an all-no-call PLINK set imports fine and is only rejected at analyze time (`server.py:212-216`) — UX asymmetry with raw zero-call rejection at import (`server.py:288-292,1147`), not a correctness issue.

### C-17 (Info) — Food totals sum per-topic variant counts (currently correct only because topics are disjoint)

- Food hero and Summary provider accumulate `variantCount += state.variantCount` per topic (`food.js:281-282,511-522`), whereas metabolism counts unique findings (`metabolism.js:338-345`). Verified against the shipped catalog: 19 topics, 25 gene entries, **0 genes and 0 rsIDs shared between topics**, so no double-counting occurs today. If a future topic reuses a gene/rsID, food totals (hero `food.js:300-301` and Summary `summary.js:150`) will overcount while topic cards remain correct. Composite gene labels (5 entries such as “LCT / MCM6”, whose `match` lists correctly contain both symbols — verified) are counted as one “gene” in hero/Summary gene totals (`food.js:285-286,518-520`); matching itself handles components correctly (`food.js:82-86`).
- **Recommendation:** count unique rsIDs for the cross-topic totals, or add a catalog test asserting topic disjointness so the assumption stays explicit.

### C-18 (Info) — Missing SNPedia `summary` field becomes invented text that the note helper then quotes as SNPedia’s

- `analyze_calls` defaults a missing genotype summary to the literal string `"SNPedia genotype entry"` (`server.py:605`). Verified with a synthetic genotype page lacking `summary`: the finding’s `summary` was exactly that invented string. `helixSnpediaNote` treats any non-empty summary as a quotable SNPedia excerpt (`app.js:23-30`), and food/metabolism note-matching substring-searches it too.
- **Impact:** latent (real SNPedia genotype pages carry summaries), but if a page ever lacked one, the UI would attribute server-invented prose to SNPedia.
- **Recommendation:** default to `""` (finding still listed via magnitude/rsid widgets; note helper already suppresses empty summaries at `app.js:24`).

---

## Verified invariants (no defect found)

### Parsers and import validation
- **Raw 4-column, 5-column, CSV, TSV all parse** (`server.py:394-408,411-453`; tests `tests/test_parsers.py:21-61`). Probes confirmed `A/G`/`A|C` separators and lower-case genotypes normalize correctly, comma-separated genotypes in TSV rows work, and BOM/UTF-8 handling is present (`encoding="utf-8-sig"`, `server.py:418`).
- **Zero-call rejection (raw):** `raw_text_dataset` raises when no usable calls remain (`server.py:288-292`), enforced at direct import (`server.py:1147`) and for ZIP raw members (`server.py:383-389`); test `tests/test_parsers.py:63-68`.
- **Zero-call rejection (PLINK at analyze):** `parse_dataset_calls` rejects empty call sets for both formats (`server.py:204-217`); test `tests/test_parsers.py:168-176`.
- **Missing vs unsupported separation (raw):** missing tokens (`--`, `00`, `NN`, …) counted at `server.py:434-436`; anything else not matching `[ACGT]{2}` counted unsupported at `:437-439`; both surfaced distinctly in import warnings (`server.py:294-297`), the report footer (`app.js:521-528`), and tests (`tests/test_parsers.py:70-90`).
- **Missing vs unsupported separation (PLINK):** BED code 1 → missing (`server.py:482-484`); non-ACGT BIM alleles → unsupported (`:485-487`); tests `tests/test_parsers.py:150-166`. (Multi-character allele substring flaw is C-11.)
- **PLINK validation:** FAM ≥2 fields and header rejection (`server.py:236-251`); BIM blank-line/6-column/header rejection, exact BED size `3 + markers × sample_bytes`, and magic check (`server.py:254-283`); tests `tests/test_parsers.py:110-139`. Genotype decoding (00→A1/A1, 10→het, 11→A2/A2) verified at `server.py:480-495` and by test (`:110-119`). Sample-index bounds checked (`server.py:457-458`).
- **Plus-strand treatment:** both dataset producers set `inputForward=True` (`server.py:308,362`) and the analyze handler passes it through (`server.py:1170`), per AGENTS.md.

### Strand orientation in analysis
- **Minus orientation complemented before lookup:** `COMPLEMENT` map (`server.py:29`), applied when `input_forward` and `StabilizedOrientation=minus` (`server.py:534-542`); test with both opposite pages present at `tests/test_parsers.py:179-230` asserts `inputGenotype`, complemented `genotype`, `strandMatch="complemented"`.
- **Ambiguous detection** (both pages exist and titles differ) at `server.py:566-568`, counted in `ambiguousOrientation` (`:623`), rendered in list/drawer/footer (`app.js:119,166,526`). Palindromic genotypes (direct title == complement title) correctly do **not** flag ambiguous thanks to the title-difference guard. The downstream-quote loss is C-01; the fallback path is C-02; detection itself is correct.
- **Findings retain the full provenance set:** `inputGenotype`, `orientedGenotype`, `genotype`, `ambiguous`, `orientation`, `strandMatch`, plus `magnitude`/`repute`/`summary`/`source` (`server.py:596-611`). JS preserves them verbatim (`app.js:461-466,488-493` spread), the drawer shows input vs matched genotype and orientation/ambiguous state (`app.js:164-166`), and metabolism/food variant chips show `input → matched` with ⚠ for ambiguous (`metabolism.js:262-267,435-455`; `food.js:139-165`).

### Origins estimator
- **Palindromic A/T and C/G markers skipped and counted** (`server.py:631,905-913`; test `tests/test_parsers.py:339-343`). Current panel contains exactly 4 such markers (verified by script over `data/origins.json`).
- **Missing and unmapped counted separately:** absent call → `missing` (`server.py:914-918`); alleles outside panel → `unmapped` with the imported genotype retained for the table (`:919-924`); test `tests/test_parsers.py:345-349`. Malformed-marker conflation is C-09.
- **Dosage/frequency consistency:** dosage counts panel `alleles[0]` (`server.py:927-932`); the builder stores frequencies for `alleles[0]` via `normalized_pair` (`scripts/build_origins.py:210-241`), numeric-range-validated. Panel integrity (168 markers, 5 regions AFR/AMR/EAS/EUR/SAS in order, 26 populations, all frequencies in [0,1]) verified by script and `tests/test_parsers.py:393-423`.
- **95% bootstrap intervals with panel-coverage wording:** chromosome-block resampling when ≥8 chromosomes present, else marker bootstrap (`server.py:775-811`); 2.5/97.5 percentiles (`:809`); method surfaced in payload (`:984-985`) and rendered accurately — “reflect panel coverage, not reference-frequency uncertainty” in both modes (`origins.js:316-331,339`). Stability = share of resamples keeping the original top region (`server.py:977-978`), rendered at `origins.js:376-385`.
- **BIC component selection:** all 1..5-component subsets compared, `(k−1)·log(n)` penalty (`server.py:814-863`), gated to ≥8 observations (`:999-1000`); tests for 1- and 2-component synthetic profiles at `tests/test_parsers.py:459-484`. Caveat wording in method details is correct (`origins.js:340`); card-level stretch is C-15.
- **Admixed American caveat** present in method details and under the region bars (`origins.js:343,456`); “not a validated ancestry test” footnote (`origins.js:463`) and header framing (`:117`); schematic-map captions on both map paths (`origins.js:177,211`).
- **Nearest 1000 Genomes references:** restricted to the leading super-population (`server.py:717,1001-1007`; test `:364-368,425-441`); server docstring and code treat it as likelihood ranking, not assignment (`server.py:710-716`). JS normalizes the listed shares to exactly 100% via largest-remainder tenths (`origins.js:71-94`) with repeated “not an ancestry share” / “not your country or nationality” wording (`origins.js:246,252,279,341`); flags are population labels with an explicit non-country comment (`origins.js:16-44,267,279`). Marker-level (not chromosome-block) wording for nearest-rank stability matches the server implementation (`server.py:743-759` vs `origins.js:246,260-262`). Sum-vs-mean scoring flaw is C-08.
- **Low-coverage handling in the Origins tab:** `reliable` requires ≥20 usable markers (`server.py:632,940-942`); below that, intervals, nearest list, components, and stability are hidden and a “Low coverage” notice is shown (`origins.js:216-218,238,362,377,409-414`). The Summary plain-words bypass is C-04.
- **Origins uses raw plus-strand calls** (not oriented calls): the handler passes the parser output directly (`server.py:1174`), consistent with AGENTS.md; non-palette (complement) alleles land in `unmapped` rather than being flipped (`server.py:920-924`).

### Metabolism / Food / Summary consumption
- **Gene-level metabolism matching with distinct evidence types:** findings attached by catalog gene (`metabolism.js:320-379`); claim types (metabolism/transport/guideline/regulator/research) labeled distinctly (`metabolism.js:33-39,650-651,665-669`); missing gene/metabolism catalog data is shown as a gap, not filled (`metabolism.js:671-676`); “not a prediction… nor a dosing recommendation” caveat (`metabolism.js:302`). The altered-response heuristic on top of this is C-05.
- **Food gene + rsID matching:** byGene (upper-cased, from `genes[]` and `gene` field) plus byRsid, honoring per-gene `match` aliases (`food.js:49-89`; catalog shape enforced by `tests/test_food.py:50-83`, fixture reachability `:124-149`). Verified the 5 composite-symbol entries list both component symbols in `match`.
- **“No annotated variant” nuance preserved:** catalog `notes.missing` states it means no SNPedia genotype entry matched and never allele absence (verified text in `data/food.json`); rendered as gene-level title tooltip, card signal, and visible missing-note paragraph (`food.js:184,209,215-217`). Rare-inborn-error note and disclaimer are rendered (`food.js:443-444`); evidence labels and per-topic caveats retained (`food.js:237,255,330-342`); tests `tests/test_food.py:91-105`.
- **Summary is a recap through the feature providers, with no second analysis:** `summary.js:306-311` calls `helixMetabolismSummary`/`helixFoodSummary`/`helixOriginsSummary`; metabolism provider reuses `collectUserData`+`buildEntries` (`metabolism.js:912-958`), food provider reuses `collectUserData`+`topicState` (`food.js:500-562`), origins provider only maps the already-computed report estimate (`origins.js:493-522`). Header states “nothing here is a new analysis” (`summary.js:30-33`). The only Summary-local sorting is magnitude ranking of report findings for the overview card (`summary.js:86-88`), which mirrors the report.
- **Plain-words invariant (mostly):** shared bilingual label/helper (`app.js:11-18`) used on report findings (`app.js:32-40,119`), Summary cards (`summary.js:65,217-238`), metabolism substance cards from the catalog `plain` map (`metabolism.js:543-547,635`; coverage/no-genotype enforced by `tests/test_parsers.py:257-270`) and medicine cards from catalog claims (`metabolism.js:583-598,713`), origins region/hero cards (`origins.js:230-233,438-441`), and food topics via its own `.food-plain` block (`food.js:243-245`). All sampled texts restate existing caveats without adding diagnosis/dose/diet claims. Exceptions: C-04 (low-coverage origins), C-13 (input vs matched genotype), C-14 (claim/gene relevance).
- **SNPedia-note attribution:** label includes source, gene, rsid; quoted text marked `lang="en"` and escaped (`app.js:22-31`); per-tab scope sentences supplied by every caller (citations in C-12). Scoping intent (note only when the entry names the card’s substance/medicine/topic) is implemented at `metabolism.js:521-569` and `food.js:106-117` — token-matching weakness is C-06, ambiguous/fallback flag loss is C-01/C-02.
- **No DNA persistence introduced by these views:** all three feature views and Summary read only `window.getHelixProfile()` in-memory state (`app.js:7`; `metabolism.js:118-124`; `food.js:41-47`; `summary.js:5-11`; `origins.js:468-470,494-496`) and react to `helix-profile-updated`/`helix-view-changed`; no localStorage/sessionStorage use in `food.js`/`summary.js` (asserted in `tests/test_food.py:175-183`, `tests/test_summary.py:38-49`).

### Test coverage observed
- `tests/test_parsers.py`: raw 4/5-column + CSV (`:21-61`), zero-call (`:63-68,168-176`), missing vs unsupported (`:70-90,150-166`), PLINK validity/decoding (`:93-166`), minus-orientation complement + ambiguous (`:179-230`), metabolism plain-map coverage (`:257-270`), origins estimator incl. palindromic/missing/unmapped/bootstrap/BIC/nearest (`:306-391`), real-panel behaviour (`:393-484`).
- `tests/test_food.py`: catalog integrity, bilingual fields, HTTPS sources, safety caveats, no-personal-data, synthetic-panel reachability (`:36-149`); static/router wiring (`:152-193`).
- `tests/test_summary.py`: provider wiring, normalized nearest shares, shared plain-words/SNPedia-note blocks and scope wording (`:38-122`) — note these are largely *presence* assertions, which is why C-04/C-12 style bypasses pass.
- Full suite re-run for this audit: **119 tests, OK**.

---

## Limitations of this audit

- Static + unit/probe verification only; no browser session was driven, and the SNPedia snapshot contents (216k pages) were not audited — orientation behaviour was verified against synthetic DB fixtures shaped like the existing tests, plus the shipped origins/food/metabolism/medications reference files (structure and completeness checks only).
- `scripts/build_origins.py` was checked only for the dosage/frequency convention relevant to the estimator; build-time provenance/fetch correctness was out of scope.
- Prevalence of C-03/C-10/C-11 paths in real provider files was not estimated (no real files were examined, by design); severities reflect code-proven behaviour plus format plausibility.
- Performance characteristics (e.g. `query_pages` batching at `server.py:517-525`, EM/BIC cost at `server.py:666-685,814-863`) were not benchmarked; no correctness impact was identified there beyond the local-optimum/no-restart heuristic nature of the EM fit, which the approximate-BIC labelling already discloses (`server.py:817-819`, `origins.js:340`).
