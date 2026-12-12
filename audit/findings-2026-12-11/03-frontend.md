# 03 — Frontend audit (Helix, 2026-12-11)

**Scope (report-only):** `app.js`, `language.js`, `theme.js`/`theme.css`, `summary.js`,
`metabolism.js`, `food.js`, `origins.js`, `worldmap.js`, `index.html`, `demo.html`/`demo.js`/`demo.css`,
`styles.css` + feature CSS (`summary.css`, `food.css`, `metabolism.css`, `origins.css`),
checked against the invariants in `AGENTS.md`. This file is the **only** file edited by this cell.

**Method:** full static read of every in-scope JS/HTML file; grep inventories for
`innerHTML`/`insertAdjacentHTML`, storage keys, `fetch`/XHR + `X-Helix-Request`, `.style.`,
`location.hash`/`scrollIntoView`, `helix-view-changed`, `helixPlainWords`/`helixSnpediaNote`;
count/coverage scripts over the public reference catalogs (`data/metabolism.json`,
`data/food.json`, `data/medications.json`, `data/medication_purposes.json`) printing counts only;
WCAG contrast-ratio calculations for cited colour pairs; `node --check` on all nine JS files;
`python -m unittest discover -s tests -v` (**119 tests, OK**).

**Not done:** no browser/Lighthouse pass in this cell (static audit only); no server started.
No real genotypes, sample IDs, session contents, or provider archives were accessed or printed —
dataset names and personal data are never reproduced below.

**Swarm bootstrap:** `swarmmail_init` OK (agent *CalmDawn*); `hivemind_find` returned 0 results
(fallback); `skills_list` returned none; output path reserved exclusively before editing.

## Severity summary

| Severity | Count |
|---|---:|
| Critical | 0 |
| High | 0 |
| Medium | 3 |
| Low | 7 |
| **Total ranked findings** | **10** |

No live XSS, no DNA persistence, no CSP inline-script/style violation, and no router violation
were found. The Medium findings are a dark-mode print leak, a keyboard-inaccessible control,
and light-mode small-text contrast failures.

---

## Findings (severity-ranked)

### F-01 — Medium — Dark palette leaks into print for Metabolism and Origins

- **Evidence:** `theme.css:2033-2158` (`@media print`) resets the report
  (`theme.css:2055-2078`), `.snpedia-note` (`theme.css:2080-2088`), Food
  (`theme.css:2090-2124`) and Summary (`theme.css:2126-2157`), and sets
  `color-scheme: light` + dark-on-white body text (`theme.css:2034-2043`).
  It contains **no** `.metabolism-*` reset and no `.origins-*` reset except
  `.origins-low-coverage` (`theme.css:2045-2053`). `metabolism.css` and `origins.css`
  contain no `@media print` block at all (verified by count: theme 1, styles 3,
  summary 1, demo 1, metabolism 0, origins 0, food 0 — food is covered via theme.css).
  Dark rules that survive into print include card backgrounds
  `theme.css:864-868` (`.metabolism-card` `#121c19`) and `theme.css:1233-1237`
  (`.origins-card`), and explicit near-white foregrounds such as
  `theme.css:898-900` (`.metabolism-card h3` `#e7f0eb`), `theme.css:925-931`
  (`.metabolism-signal` `#d5efe6`/`#a9dcc9`) and `theme.css:1258-1268`
  (`.origins-map-label` fill `#dfe9e4`, caption `#a0b2ab`).
- **Impact:** AGENTS.md requires print output to stay light
  ("Printing always uses the light palette", `theme.css:2033`). From the Metabolism or
  Origins tab in dark mode, printed output either carries dark card backgrounds or —
  with browser-default background stripping — near-white text on white paper.
- **Recommendation:** extend the `theme.css` print block with light resets for
  `.metabolism-*` and `.origins-*` (mirroring the Food/Summary pattern), and consider
  `print-color-adjust: economy`. Add a test asserting metabolism/origins selectors
  appear inside the print block, analogous to the existing Summary tests
  (`tests/test_summary.py` `test_summary_dark_and_print_overrides_stay_in_the_theme_layer`),
  which currently pass without covering Metabolism/Origins.

### F-02 — Medium — "Save finding" toggle is mouse-only

- **Evidence:** the bookmark is a `<span class="bookmark" data-save=… aria-label=…>`
  nested inside the row `<button class="finding">` (`app.js:119`). The click handler
  toggles only when `event.target.closest('[data-save]')` matches (`app.js:121-130`).
  Keyboard activation (Enter/Space) targets the button itself, so it opens the drawer
  (`app.js:129`) instead of toggling saved state; the span is not focusable and has no
  role, so its `aria-label` ("Saved"/"Save finding") is on a generic element.
- **Impact:** keyboard and switch users cannot save findings, and screen-reader users
  get no saved/not-saved state for the row. WCAG 2.1.1 (Keyboard) / 4.1.2 (Name, Role, Value).
- **Recommendation:** render the toggle as a real `<button aria-pressed="…">` as a
  **sibling** of (not nested inside) the row button — e.g. row becomes a
  `<div>`/`<li>` containing two buttons — and convey state via `aria-pressed`.

### F-03 — Medium — Light-mode small text fails WCAG AA contrast in Settings and placeholders

- **Evidence (ratios computed with the WCAG relative-luminance formula):**
  - `.settings-theme-note` `#899590` on `#fff`, 10px — **3.10:1** (`theme.css:56-61`).
  - `.settings-detail` `#899590` on `#fafbfa`, 11px — **2.99:1** (`styles.css:60`).
  - `.settings-copy` `#74817c` on `#fafbfa`, 12px — **3.91:1** (`styles.css:60`).
    This is the privacy-relevant "stored locally under data/sessions" text.
  - Search placeholders: `#a8b0ad` on white **2.22:1** (`styles.css:1`),
    `#94a39d` on white **2.63:1** (`metabolism.css:320-322`, `food.css:297-299`).
  The deliberate contrast pass at `styles.css:85-91` fixes most small text
  (e.g. `.mag`, `.list-footer`, `.finding-sub` overridden to `#52635d`, 6.36:1 on white)
  but does not include the three Settings selectors or the placeholder colours.
  The dark equivalents pass (e.g. `.settings-theme-note` dark `#8fa19a` on `#121c19`
  ≈ 6.41:1, `theme.css:706-708`), so this is a light-mode-only failure.
- **Impact:** normal-size text below the 4.5:1 AA minimum (1.4.3); Settings is where
  users read the data-handling explanation.
- **Recommendation:** darken the three Settings colours to the pass colour
  (`#52635d` family) or add them to the `styles.css:86` override list; darken
  placeholder colours to ≥4.5:1 or keep placeholder text purely decorative with a
  visible label carrying the same instruction (labels already exist, so placeholders
  are the lower-priority half of this finding).

### F-04 — Low — Variant and gene detail exists only in `title`/`aria-label` on non-interactive spans

- **Evidence:** `metabolism.js:449-455` and `food.js:159-165` put the full detail
  string (rsID, imported/matched genotype, magnitude, repute, ambiguity, SNPedia
  summary — built at `metabolism.js:440-448` / `food.js:143-152`) into `title` and
  `aria-label` attributes of a plain `<span>`. Gene full names are similarly
  title-only (`metabolism.js:458-461,484`; `food.js:214`). The visible chip text
  (rsID, genotype, magnitude) is readable, but the summary/repute/ambiguity text is
  hover-only: spans are not focusable, touch users never see it, and `aria-label`
  on generic elements without a role is ignored by many screen readers.
- **Impact:** information available to sighted mouse users is not keyboard/touch/SR
  equivalent (WCAG 1.3.1/2.1.1-adjacent).
- **Recommendation:** render the detail as visible text or `sr-only` text inside the
  chip, or make the chip a `<button>`/`<details>` disclosure; drop `aria-label` from
  generic spans.

### F-05 — Low — Untranslated chrome strings (EN/FR completeness gaps)

All user-facing strings routed through `t(en, fr)`, `bi()`, or the `language.js`
copy table are bilingual (see Verified invariants), but the following instances
bypass both mechanisms:

- Notifications: button `aria-label` and popover title are hard-coded English
  (`app.js:537` `updateNotificationLanguage` sets `'Notifications'` in both
  languages; only the message translates). Static source at `index.html:32`.
- "SUBSTANCE CATALOG" eyebrow (`index.html:65`) has no entry in the `language.js`
  copy table (`language.js:59-89` covers the surrounding Metabolism header/search
  strings but not this line) — stays English in FR.
- Import dialog eyebrow "ANALYSE LOCALE" is hard-coded French (`app.js:295`) and
  absent from the copy table (`language.js:105-117`) — stays French in EN.
  (The rest of that dialog's French template is patched by `applyHelixLanguage`
  at `app.js:298`; only the eyebrow is missed.)
- Settings dialog: close-button `aria-label="Close settings"` (`app.js:249`) and
  the date `20 May 2026` (`app.js:249`) have no copy entries
  (`language.js:92-104` covers title/copy/detail spans/`#settingsSource`/theme
  picker/buttons, but not the close label or the second `<strong>`).
- Brand link `aria-label="Helix home"` (`index.html:21`); `<title>` (`index.html:9`)
  and the demo redirect page (`demo.html:7-11`) are English-only.
- Sort direction glyph: see F-10.

- **Impact:** mixed-language chrome in both directions; violates the
  "English and French UI strings are both updated" definition of done for these
  instances, though no functionality is affected.
- **Recommendation:** add the missing copy-table entries (or build the two dialogs
  with `t()` directly instead of hard-coded templates patched afterwards via
  `applyHelixLanguage`, `app.js:250,298`), and add a test that every static
  string in `index.html`/dialog templates appears in `language.js` or a `t()` call.

### F-06 — Low — SNPedia-note scope caveat is tooltip-only; name-matching is caller-enforced substring logic

- **Evidence:** `helixSnpediaNote` (`app.js:22-31`) renders the tab's scope/caveat
  sentence solely as the `title` attribute of a non-focusable `<p>`
  (`app.js:30`); callers pass the substantive caveats at `metabolism.js:634,712`,
  `food.js:246`, `summary.js:95-98,135-138,163-166`. Touch/keyboard users therefore
  never see the pairing that AGENTS.md requires ("paired with the tab's own caveat").
  The helper itself performs **no** name check — gating lives in each caller:
  `summaryNamesSubstance` (`metabolism.js:525-535`), `medicineNote`
  (`metabolism.js:552-569`), `topicNote` (`food.js:109-117`). Matching is
  normalised **substring** inclusion (`summary.includes(word)`) over words of
  length ≥3 (metabolism) / ≥4 (food), not word-boundary matching, so short or
  generic words can false-positive (e.g. a ≥3-letter fragment inside an unrelated
  summary word). Food additionally accepts a bare gene-symbol mention as
  "naming the topic" (`food.js:106-116`). The Summary report lead note is not
  name-gated at all (`summary.js:94-98`) — acceptable because it quotes the lead
  finding's own variant, but inconsistent with the other callers.
  The same substring style is used for the "Altered response" heuristic
  (`metabolism.js:197-209`, broad stems such as `lower|affect|metaboli[sz]er`).
- **Impact:** no live misattribution was found — current callers do gate
  (verified below) — but the caveat pairing is invisible to many users, and the
  matcher is fragile against future callers/data.
- **Recommendation:** render the scope sentence as visible or `sr-only` text
  adjacent to the note instead of `title`; centralise one word-boundary matcher
  in `app.js` next to `helixSnpediaNote` and add negative tests
  (e.g. brand note reached via a shared gene must not appear on unrelated cards).

### F-07 — Low — Defense-in-depth sinks: catalog `href` schemes and unescaped internal interpolations (no live XSS)

- **Evidence:** every dynamic text node/attribute carrying catalog, server, or
  personal data is passed through `escapeHtml` (defined `app.js:8`) or inserted via
  `textContent`/DOM creation (see Verified invariants). The residual sinks rely on
  caller discipline rather than escaping/validation:
  - Catalog URLs are attribute-escaped but scheme-unvalidated:
    `food.js:196`, `food.js:219` (related href, no `target`), `metabolism.js:515`,
    `metabolism.js:648`, `metabolism.js:663`, `metabolism.js:678`, `metabolism.js:681`.
    A poisoned generated catalog could carry `javascript:`/`data:` URLs.
    (Mitigated today: CSP `script-src 'self'` at `server.py:59-63` blocks
    `javascript:` execution, and catalogs are local/trusted builds.)
  - `summary.js:53` inserts `hash` unescaped (current callers pass literals
    `'#'`, `'#metabolisme'`, `'#alimentation'`, `'#origines'` at `summary.js:243,254,262,270`).
  - Shared helpers interpolate `className` unescaped (`app.js:17,30`;
    `summary.js:57`), and `summary.js:72` inserts stat `value` HTML raw
    (current callers pass `count()`-formatted numbers / fixed markup,
    `summary.js:89-93,119-123,147-151`).
  - Origins inserts generated-map `viewBox`/grid coordinates unescaped
    (`origins.js:161-165,169-171`) and region `key` unescaped in `data-region`
    (`origins.js:152,184`); all current values are internal constants or the
    generated `worldmap.js` data (escaped at the `d` attribute,
    `origins.js:154,158`).
  - `app.js:506,520` interpolates server summary numbers via
    `.toLocaleString()` into `innerHTML`; safe while the server returns numbers
    (other code paths coerce with `Number(...)`, e.g. `summary.js:13-15`), but a
    string field would inject.
- **Impact:** low today (local trusted data + CSP backstop); these are the first
  places a future data-source change would turn into XSS.
- **Recommendation:** add one `safeHref` helper (allow `https:` and `#`/relative
  only) for catalog links, escape `className`/`hash`/`viewBox` at the sink, and
  coerce summary numbers with `Number(...)` before `innerHTML` interpolation.

### F-08 — Low — Heading-focus and landmark inconsistency between views

- **Evidence:** the router focuses the target view's `h1` on navigation
  (`app.js:575-578`). Metabolism (`index.html:58`), Summary (`summary.js:29`),
  Food (`food.js:451`) and Origins (`origins.js:116`) headings carry
  `tabindex="-1"`, but the report `h1` (`index.html:42`) does not, so
  `heading?.focus()` (`app.js:577`) is a no-op for Overview.
  The Origins `<section>` lacks `aria-labelledby` (`index.html:131`) unlike
  Summary (`index.html:54`), Metabolism (`index.html:55`) and Food
  (`index.html:132`). Decorative SVGs missing `aria-hidden`: brand
  (`index.html:21`), Overview nav icon (`index.html:23`), report search icon
  (`index.html:45`) — neighbouring icons do set it (`index.html:24-29`).
  There is no skip-to-content link bypassing the rail (`index.html:20-31`).
- **Impact:** focus behaviour after returning to Overview differs from other tabs;
  Origins is not exposed as a labelled region landmark; ~9 rail/topbar stops
  precede main content for keyboard users.
- **Recommendation:** add `tabindex="-1"` to the report `h1`, add
  `aria-labelledby="originsTitle"` to `#originsView`, add `aria-hidden="true"`
  to the three decorative SVGs, and consider a skip link to `#reportView`/main.

### F-09 — Low — Open `<details>` sections collapse on re-render

- **Evidence:** Food replaces `results.innerHTML` on every filter/render cycle
  (`food.js:380-382`, driven by input at `food.js:583-587`), Metabolism replaces
  `results.innerHTML` (`metabolism.js:872-877`), and Origins rebuilds the whole
  view (`origins.js:470`) including its `<details>` blocks (`origins.js:300-312,332-358`).
  Native `<details>` open state does not survive `innerHTML` replacement, so
  expanding a card and then changing a filter/language/profile collapses it
  (and any focus inside it).
- **Impact:** minor keyboard/UX friction; no data loss.
- **Recommendation:** preserve open-state by key (record open detail ids before
  re-render, restore after) or avoid full-list replacement for toggle-only changes.

### F-10 — Low — Sort direction is not exposed to assistive tech (and glyph is static)

- **Evidence:** the Magnitude sort button toggles `descending` (`app.js:531`,
  handler on `#sort`), but `render()` only updates `aria-pressed` for the filter
  buttons (`app.js:98-101`); the sort button keeps the static `⌄` glyph from
  `index.html:45` regardless of direction and has no pressed/label state.
- **Impact:** screen-reader users cannot tell ascending vs descending order;
  sighted users get a misleading static glyph.
- **Recommendation:** update the button in `render()` with
  `aria-pressed` and a bilingual direction label/glyph via `t()`.

#### Observations (not ranked)

- **Ctrl+O is intercepted globally** (`app.js:531`), including while typing in
  search/text fields. Harmless for a local app, but it overrides the browser
  shortcut everywhere; consider ignoring events from editable targets.
- **Demo settings wrapper fragility:** `demo.js:5,45-55` captures and replaces
  `window.showSettings`, relying on `app.js`'s classic-script global function
  declaration and the bare-identifier listener at `app.js:531`. Works today
  (script order `index.html:137,143`); would break silently under modules/strict
  mode. Prefer an explicit hook.
- **`render()` assumes finding shape:** `f.gene.slice(0,1)` (`app.js:119`) throws
  if a server/demo finding lacks `gene`; the analyze mapping (`app.js:461-466`)
  defaults `title`/`topic` but not `gene`. Server contract currently guarantees
  the field; defaulting `gene: finding.gene || ''` would harden it.
- **Redundant re-render after analysis:** `analyzeProfile` triggers
  `helix-profile-updated` via `updateReport` (`app.js:529`) and then
  `helixShowView({focus:false})` dispatches `helix-view-changed` again
  (`app.js:474,574`), rendering the active feature view twice. Harmless;
  the `helixShowView` call is hash-preserving (see Verified invariants).

---

## Verified invariants (no violation found)

### XSS / escaping
- `escapeHtml` (`app.js:8`) escapes `& < > " '`. Grep inventory of all
  `innerHTML`/`insertAdjacentHTML` sinks (app, summary, metabolism, food, origins,
  language) shows every personal/catalog/server string interpolated through it:
  findings/drawer (`app.js:119,160-173`), gene labels (`app.js:84-85`), plain-words
  and SNPedia-note blocks (`app.js:13,30`), Summary cards (`summary.js:34,60-77,102,127,155,195-202`),
  Metabolism cards/claims/variants (`metabolism.js:283-303,449-453,470-484,604-683,720,740`),
  Food cards/variants/sources (`food.js:159-188,196,214-255,293,321-344,429-452`),
  Origins regions/table/map (`origins.js:153-158,185,219-274,287-307,356,407,420-421`).
- Text-only sinks used correctly for user-influenced names:
  dataset name via `textContent` (`app.js:509,513`), chooser labels via
  `option.textContent` (`app.js:306,376`), drawer annotation via
  `createElement`+`textContent` (`app.js:214-218,229-235`), demo/error text via
  `textContent` (`demo.js:34,37,74-77`), status lines via `textContent`
  (`metabolism.js:848,852-854,861-864`; `food.js:384-387`).
- SNPedia outbound links use `encodeURIComponent` on the path segment
  (`app.js:172-173`). No `eval`, `new Function`, string `setTimeout`, or
  `document.write` anywhere in scope (grep: 0 matches).

### CSP / inline content
- Policy is `default-src 'self'; script-src 'self'; style-src 'self'; …`
  (`server.py:59-63`, cross-reference). `index.html` contains no inline
  `<script>`, no inline `style` attributes, and no `on*` handler attributes —
  scripts are external only (`index.html:10` theme in `<head>`; `index.html:136-143`
  at body end). JS-generated HTML likewise contains no `style=` attributes and no
  inline handlers (event delegation/`addEventListener` throughout; property
  handlers such as `app.js:253,259` are assignments from same-origin code, not markup).
- No `url()`/`@import`/external font or CDN references in any CSS (grep: 0 matches).
  All `fetch` targets are relative (`./data/…`, `/api/…`): `app.js:61,67,184,269,312,416,450`,
  `food.js:479`, `metabolism.js:889`, `demo.js:60`. The only absolute URLs are
  user-clicked anchors with `target="_blank" rel="noopener noreferrer"`
  (`app.js:172-173`, `origins.js:346-354`, catalog links in F-07).
- Widths are set via CSSOM, never inline styles: clamped numeric
  `style.width/left/minWidth` and `--map-strength` custom property
  (`origins.js:472-489`), bar fills (`summary.js:291-295`). No `style=` sinks exist.

### CSRF header on every POST
- Import XHR sets `X-Helix-Request: 1` (`app.js:314`), analyze fetch
  (`app.js:452`), session reset (`app.js:416`), reset-all (`app.js:269`).
  Grep inventory shows no other POSTs in scope; all remaining fetches are GETs.

### No DNA in web storage; profile state is memory-only
- The only storage keys in the entire frontend are the three permitted non-DNA
  UI preferences: `helix-language` (`language.js:120,126`), `helix-hide-negative`
  (`app.js:59,143`), `helix-theme` (`theme.js:8,26`). No `sessionStorage` usage
  in any in-scope file (grep: 0). Report/findings live only in memory
  (`app.js:1-7` `getHelixProfile()` bridge; saved flags `app.js:125` in-memory).
  Summary/Metabolism/Food/Origins/Demo scripts contain no storage calls.

### Theme (auto/light/dark, persistence, print)
- Only `theme.js` writes `helix-theme` (`theme.js:26`); `app.js` delegates via
  `window.getHelixTheme`/`window.setHelixTheme` (`app.js:255-262`). Values are
  validated against `{auto, light, dark}` on read, write, and cross-tab storage
  events (`theme.js:3,9,25,42`). Auto follows `prefers-color-scheme` incl. live
  changes and the legacy `addListener` fallback (`theme.js:12-13,32-37`).
  `sync()` sets `data-theme` on `<html>` and the `theme-color` meta and
  dispatches `helix-theme-changed` (`theme.js:15-21`); load order prevents flash
  (`theme.js` at `index.html:10`, before stylesheets `index.html:11-17`).
  Dark palette is applied only through `html[data-theme="dark"]` overrides in
  `theme.css` (starting `theme.css:67`), not in base stylesheets. Settings picker
  is bilingual (`language.js:98-102`) and `aria-pressed` state syncs
  (`app.js:254-264`, `theme.css:44-54`). **Exception:** print-light coverage —
  see F-01.

### View router ownership; analysis keeps current view
- The router owns visibility/rail/breadcrumb/focus: view table `app.js:543-549`,
  `hidden` toggling `app.js:564`, `aria-current` `app.js:567-569`, breadcrumb
  `app.js:572-573`, `helix-view-changed` dispatch `app.js:574`, focus+scroll only
  when the view actually changed and focus was requested `app.js:575-578`.
  Hash mapping (`#synthese/#metabolisme/#alimentation/#origines`) at
  `app.js:551-557`; `hashchange`/`languagechange` re-entry at `app.js:581-582`.
- Feature scripts only *listen* to `helix-view-changed` (`food.js:615`,
  `metabolism.js:1022`, `origins.js:527`, `summary.js:316`) and toggle only their
  own sub-controls' `hidden` state (`metabolism.js:845-870`, `food.js:388`) —
  none toggles views or writes `location.hash`. All read the profile exclusively
  through `window.getHelixProfile()` (`summary.js:5-11`, `metabolism.js:118-124`,
  `food.js:41-47`, `origins.js:468`).
- `analyzeProfile` never assigns `location.hash` and calls
  `helixShowView({focus:false})` (`app.js:474`), which re-derives the view from
  the existing hash — so analysis refreshes in place without forcing Overview or
  scrolling (scroll occurs only on genuine view change with focus,
  `app.js:575-578`). The only `scrollIntoView` in scope is Metabolism's own
  pagination (`metabolism.js:1002,1008`), not analysis. (Test gap noted:
  `tests/test_summary.py:33-36` asserts absence of `scrollIntoView` in `app.js`
  but does not assert hash preservation in `analyzeProfile`.)

### Single-profile fast path; chooser integrity; label hiding
- One-profile imports analyze immediately with no dialog (`app.js:347-352`);
  multi-profile imports open the chooser (`app.js:353-359`). Neither select
  auto-selects: placeholder options with empty value (`app.js:306,371`), and
  analysis requires both selections (`app.js:436-440`).
- `helixProfileLabel` (`app.js:41-55`) hides PLINK placeholders (`0`, `0.0`,
  `-9`, `n/a`, `na`, `none`, `null`, `unknown`, `.`) — a superset of the required
  `0`/`-9` — falling back to "Imported profile". Heroes/cards show the dataset
  name only: report (`app.js:509,513`), Summary (`summary.js:34`), Metabolism
  (`metabolism.js:740`), Food (`food.js:293`), Origins (`origins.js:421`).
  Sample identifiers appear only as chooser option text (`app.js:306`).

### Plain-words invariant
- Shared helper with bilingual label and escaped text (`app.js:11-18`).
  Report findings use it with a caveat-restating text (`app.js:32-40,119`);
  Summary cards (`summary.js:65` with plains at `summary.js:220-249,233-238`);
  Metabolism substances (`metabolism.js:635`, copy from `catalog.plain`
  `metabolism.js:543-547`) and medicines (`metabolism.js:713`, derived from
  catalog claims `metabolism.js:583-598`); Origins region/hero cards
  (`origins.js:230-233,438-441`); Food keeps its own `.food-plain` block
  (`food.js:243-245`) per AGENTS.md. No plain text adds diagnosis/risk/dose/diet
  claims beyond the tabs' existing caveats (spot-checked wording at all sites).
  Data coverage verified by script: all **46** catalog substances have bilingual
  `plain` entries (0 missing, either language), and all **19** food topics have
  bilingual `plain` (0 missing); the `plain` map contains no rsID/genotype-like
  strings (regex spot-check).

### SNPedia-note invariant (mechanics; caveats in F-06)
- Shared helper escapes label/summary, attributes gene+rsID, marks the quote
  `lang="en"` (`app.js:22-31`). Current callers gate on name-matching:
  substances via catalog key/alias/English label (`metabolism.js:525-541`),
  medicines via ingredient/brand names (`metabolism.js:552-569`), food via
  topic title/gene (`food.js:109-117`); Summary reuses the same gated notes via
  providers (`summary.js:135-138` ← `metabolism.js:924-934`;
  `summary.js:163-166` ← `food.js:523-537`). Neutral notes remain in per-gene
  detail (`metabolism.js:293`), not on cards. No live misattribution found.

### Summary is a recap only (providers reused, no second analysis)
- Summary calls only `helixMetabolismSummary`/`helixFoodSummary`/
  `helixOriginsSummary` (`summary.js:306-312`). Providers reuse the tabs' own
  matching: Metabolism `summaryData` reuses `collectUserData`/`buildEntries`/
  `cardSummary`/`medicineNote` (`metabolism.js:914-958`); Food reuses
  `collectUserData`/`topicState`/`topicNote` (`food.js:502-562`); Origins maps
  the already-computed `report.origins` (`origins.js:493-522`). Summary performs
  no storage and no independent genotype matching for the feature tabs
  (its only direct sort is the report tab's own top-3 magnitudes,
  `summary.js:84-106`).

### i18n completeness (mechanisms and data)
- `language.js` copy table (`language.js:2-117`) gives every entry both EN and
  FR strings; `window.t` falls back to English only if the table fails to load
  (`app.js:5`, `language.js:122`). `applyLanguage` sets `<html lang>` plus each
  feature view's `lang` (`language.js:127-131`), updates picker `aria-pressed`
  (`language.js:132-135`), and dispatches `languagechange` (`language.js:163`),
  which reaches every view (directly or via the router's `helix-view-changed`,
  `app.js:582,574`). Dialogs re-apply language on creation (`app.js:250,298`).
- Metabolism data `en` map: normalised-key coverage verified — 0 missing
  English labels for substances (46), roles (28), and sources (45)
  (keys are normalised at `metabolism.js:66-95`). Food data: 0 missing bilingual
  values across title/summary/plain/detail/caveat for all 19 topics, category
  labels (6) and source names (57); all 57 source URLs are `https://`
  (script-verified counts). Medication purposes: all 544 ingredients have
  bilingual `purpose`, none exceeding four words in either language
  (script-verified against the AGENTS.md label rule).
- Exceptions are the chrome instances in F-05.

### Accessibility positives verified
- Global `:focus-visible` outlines (`styles.css:68`), per-view scoped variants
  (`summary.css:73`, `food.css:1084`, `metabolism.css:577`, `origins.css:52`),
  dark-mode outline colour (`theme.css:88-90`). Search inputs remove their own
  outline (`metabolism.css:313-318`, `food.css:290-295`) but the container
  `:focus-within` indicator compensates (`styles.css:69`, `metabolism.css:289`,
  `food.css:266`).
- Reduced motion: global kill-switch `styles.css:82-84` (covers all feature CSS
  transitions/animations incl. Origins width/fill transitions) plus a Food-local
  block (`food.css:1191-1200`).
- Responsive: breakpoints in every stylesheet — report `styles.css:1,78-81`,
  Metabolism `metabolism.css:1358,1368,1447`, Food `food.css:1089,1099,1164`,
  Origins `origins.css:729,739`, Summary `summary.css:378,384`, Demo
  `demo.css:25`; Origins panel table scrolls horizontally
  (`origins.css:650` `overflow-x: auto`).
- Dialogs: finding drawer traps via `inert` on main/rail, focuses close, and
  restores focus (`app.js:174-182,238-247`); import dialog likewise inerts
  background, focuses the dataset select, restores focus (`app.js:288-304,277-291`);
  Settings uses native `<dialog>.showModal()` (`app.js:252`).
- Live regions: import banner `role=status` (`index.html:33`), Metabolism status
  (`index.html:68`), Food status (`food.js:423`), drawer annotation
  (`app.js:170`), list footer (`index.html:47`).
- Origins map is `aria-hidden` decorative (`origins.js:171,190`) with all values
  repeated as text in region cards; flag images are `alt=""` with adjacent text
  place names (`origins.js:267-271`). Rail items are 40×40px (`styles.css:1`),
  language buttons 48×28px (`styles.css:63`) — above WCAG 2.5.8's 24px AA minimum.

### Origins/worldmap wording (frontend-carried invariants)
- Header disclaims genealogy/country/medical meaning (`origins.js:117`);
  schematic-outline caption present (`origins.js:177,211`); method block keeps
  palindromic-skip, counted missing/unmapped, chromosome-bootstrap intervals
  reflecting panel coverage (not reference-frequency uncertainty), and the BIC
  heuristic disclaimer (`origins.js:315-358`); Admixed American mixture caveat
  (`origins.js:456`); nearest-reference shares normalised to 100% with
  "not an ancestry share" wording and flag caveat (`origins.js:73-87,252,279`);
  footnote "not a validated ancestry test" (`origins.js:463`). All 21 flag codes
  used in `referencePlaces` (`origins.js:17-44`) are registered server-side
  (`server.py:48-52` `FLAG_CODES`/`FLAG_ASSETS`).
- `worldmap.js:1-3` carries the Natural Earth public-domain attribution and is
  consumed as pure data (`window.HELIX_WORLD_MAP`, `origins.js:145-159`), with
  path data attribute-escaped; schematic fallback map (`origins.js:181-213`)
  keeps the same caption discipline.

### Static allowlist / load order (cross-reference)
- All in-scope JS/CSS files are present in `STATIC_FILES` (`server.py:41-47`),
  including `language.js`, `theme.js`/`theme.css`, `worldmap.js` and `demo.*`.
  Load order is correct: `theme.js` in `<head>` before CSS (`index.html:10-17`),
  then `language.js` before `app.js` before feature scripts
  (`index.html:136-143`) — feature scripts depend on the global `escapeHtml`
  from `app.js` and on `worldmap.js` before `origins.js`.

### Demo mode
- Gated on `?demo=1` (`demo.js:2`); hides upload/change controls and disables
  the file input (`demo.js:18-22`, with the `[hidden]` display fix at
  `demo.css:20-23`); banner is a `role="note"` element filled via `textContent`
  (`demo.js:27-34`); payload fetched relatively with `cache: 'no-store'`
  (`demo.js:60`); no storage use. Synthetic-only data path via
  `window.helixLoadDemo` (`app.js:484-501`).

### Verification runs
- `node --check` — passes for `app.js`, `demo.js`, `language.js`, `theme.js`,
  `metabolism.js`, `food.js`, `origins.js`, `summary.js`, `worldmap.js`.
- `python -m unittest discover -s tests -v` — **119 tests ran, OK** (includes
  summary/food/demo/theme static-wiring and provider tests). Note the suite is
  predominantly static-string assertions; gaps relevant to F-01 (Metabolism/
  Origins print selectors), F-02 (keyboard save), and F-10 (sort aria state)
  have no current coverage.
