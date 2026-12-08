# Information-card audit — density and concision

Date: 2026-12-08
Scope: the card surfaces that carry explanatory copy — report finding rows, Summary cards,
Metabolism substance/medicine cards, Food topic cards, Origins region rows.
Method: measured in the browser on `index.html?demo=1` (synthetic demo profile), French UI,
1000 × 700 viewport, dark theme; word counts are `innerText` token counts, heights are
rendered CSS pixels. Reference copy lengths were counted from `data/food.json` and
`data/metabolism.json`.

## Verdict

The cards are not short of content, they are short of hierarchy. Each card face stacks
three to five prose registers that say the same thing, then adds badges, chips and counts
on top. The result: an average Food card shows 107 words before any interaction, and the
same proposition appears twice or three times per card. The fix is editorial and
structural, not cosmetic — CSS alone cannot shrink this.

## Measurements

| Surface | Cards | Visible text per card | Card height | Density markers |
|---|---|---|---|---|
| Report finding row | 384 | 29-word templated "In plain words" + title, gene, rsID, genotype, magnitude, save | 131 px | 11,052 words of near-identical boilerplate in one list |
| Summary card | 4 | 78–116 words | 480–531 px | plain line + 3 stats + top-3 list + SNPedia note + caveat |
| Metabolism card | 26 | avg 95 words, max 174 | avg 555 px, max 929 px | avg 5 badges, 3 chips, 61 DOM elements; face includes a full gene-impact section |
| Food topic card | 19 | 90–127 words (avg 107) before opening the details | 384–530 px (avg 440) | summary + plain + SNPedia note + chip + toggle; 211–343 words once opened |
| Origins region row | 5 | 36–42 words | 132 px | one generated sentence per region, 4 of 5 identical but for `0 %` |

Catalogue-wide totals measured on the demo: Food ≈ 5,600 words with details expanded,
Metabolism ≈ 2,500 words visible across 26 cards.

## What makes them feel full

### 1. The same idea is told two to four times on one card face
The clearest case is the Food card. For "Goût amer" the face reads:

1. summary (35 words): "Un récepteur de l'amertume bien étudié modifie l'intensité…"
2. plain (46 words): "Ta langue porte des récepteurs du goût amer, et TAS2R38…"
3. SNPedia note: "Can taste bitter."
4. gene chip "TAS2R38 3" plus the header signal "3 variants".

Layers 1 and 2 are paraphrases of each other; layers 3 and 4 are two renderings of the
same evidence. The `plain` paragraph was added on top of the existing summary instead of
replacing it, so the card grew by ~50 % and now repeats itself. Lexical overlap is low
(mean Jaccard 0.22) only because the two texts are carefully reworded; semantically they
are the same statement.

The medicine card has the mechanical version of the same defect: `medicationPlain()` picks
the highest-priority claim, and `renderGeneImpact()` renders that same claim again a few
lines lower. On "Chlorhydrate de féxofénadine" both blocks read "La FDA présente ce
médicament comme substrat du transporteur P-gp."

### 2. Chrome outnumbers content
A Metabolism card carries: a coloured initial, a title, a purpose line, one to three
category tags, up to three evidence badges, an "Altered response" flag, a variant count
signal, gene-role group heads with counts, gene symbols with count bubbles, variant chips,
a SNPedia note, a plain line, and a sources footer. That is up to five badges and three
count renderings for content that is often "one variant in one gene".

### 3. Counts and caveats are repeated per card instead of once per page
- Food: "3 variants" appears in the header signal, in the gene chip (`TAS2R38 3`) and again
  as "3 variants" in the details gene list. The "no annotated variant" state is also stated
  twice (header signal + `.food-missing`).
- Metabolism: variant counts appear in the signal, in gene group counts, in gene bubbles,
  and in the variant list. The "not a prediction" caveat is repeated in the hero note, in
  every impact section and in the plain copy of every card.
- Origins: each of the five region rows regenerates the same sentence — "Ce groupe explique
  X % de l'ajustement du panneau (IC 95 %…). Les petites parts peuvent être du bruit ; c'est
  une similarité large, pas un pays." Four rows say `0 %`. That is 190 words to convey one
  idea plus one number.

### 4. The report list generates 11,052 words of boilerplate
`findingPlain()` produces, for every one of the 384 findings:
"SNPedia a une fiche de recherche pour A;G à rs104894073 dans GATA4. La magnitude 7 mesure
l'intérêt de la communauté, pas ton risque ni un diagnostic."
Only three tokens vary. At 29 words × 384 rows this single line is longer than the entire
Food catalogue.

### 5. Labels are sentences
"Comment tes gènes peuvent influencer ce médicament" (heading, repeated per medicine card),
"Ce que dit la recherche, tes gènes et les sources" (toggle), "Les gènes associés à une
réponse modifiée sont listés en premier…" (note). Each is defensible alone; together they
push the actual finding below the fold.

## Proposed card contract

One card = one statement at each level, no level repeated:

| Layer | Content | Budget |
|---|---|---|
| Identity | title, category/evidence chip, ≤4-word purpose | 0 prose words |
| Claim | what this gene/topic does, one sentence | ≤ 25 words |
| Status | variant chip(s) with one count, or "aucun variant annoté" | 0 prose words |
| Evidence (optional) | SNPedia genotype note, only when it names the item (existing rule) | ≤ 15 words |
| Details (collapsed) | detail text, gene notes, caveat, sources, ranks, paths | unchanged, already collapsed |
| Page | one caveat in the hero, not one per card | 1 × page |

Target: Food face 107 → ~30 words and 440 → ~250 px; Metabolism face 95 → ~40 words and
555 → ~320 px; report row 131 → ~90 px with the templated sentence removed; Origins rows
keep the bar but replace the generated sentence with one shared legend line.

Examples:

- Food "Goût amer" face: `Goût amer · Données solides` / "TAS2R38 change l'intensité avec
  laquelle tu perçois l'amertume — le brocoli peut être doux pour l'un, amer pour l'autre."
  (24 words) / `TAS2R38 · 3` / SNPedia note. The 35-word summary and the 46-word plain merge
  into that one sentence; the long detail stays in the collapsed section.
- Medicine card: header + purpose, then "Substrat du transporteur P-gp (FDA)" and
  `ABCB1 · 2 variants`; drop the gene-impact section when the single gene claim is the same
  sentence as the plain line; move the FR/US rank lines into the details.
- Origins: five bars stay, the per-row sentence becomes one legend under the list:
  "Part de l'ajustement du panneau ; les petites parts peuvent être du bruit. Similarité
  large, pas un pays." (19 words once, instead of ~190).

## Priority plan

**P1 — remove duplicated copy from card faces (biggest gain, needs copy edits)**
1. Food: one face paragraph instead of `summary` + `plain`; rewrite `plain` to ≤ 25 words
   per topic, move `summary` into the details as the lead. 19 topics × 2 languages.
2. Metabolism: skip the gene-impact claim text when it equals the plain line; keep one
   variant count.
3. Report: replace the per-row templated plain sentence with a single list-level caveat.

**P2 — consolidate chrome**
4. One count per card (the chip); drop the separate header signal or turn it into a dot.
5. Cap badges per card at two (category + strongest evidence); fold CPIC level into the
   evidence badge text.
6. Shorten labels: "Ce que dit la recherche, tes gènes et les sources" → "Recherche,
   gènes et sources"; "Comment tes gènes peuvent influencer ce médicament" → "Effet
   possible de tes gènes".

**P3 — page-level caveats and repeated sentences**
7. Origins: one legend line for the five region rows.
8. Summary: drop the plain line when it only restates the stat boxes.
9. Food/Origins: keep one "not a prediction / not ancestry" caveat per page, referenced by
   the details sections.

## Constraints and risks

- AGENTS.md requires the shared "In plain words" block on every card surface and a
  bilingual `plain` entry per food topic and substance. P1 keeps the block; it changes what
  goes on the face, so AGENTS.md, README and the copy tests need the same update.
- The SNPedia-note naming rule and the "no genotype in reference data" rule stay as they
  are. Nothing here adds claims; it removes duplicates.
- Copy changes are bilingual by definition; every shortened string needs FR and EN, and
  `tests/test_food.py` / `tests/test_medications.py` check field presence, not length — a
  length assertion (≤ 30 words) would keep the budget from drifting.
- Removing a stat or badge must not remove evidence provenance: the details keep sources.
- Measure after the change: card height and face word count on the demo profile, plus the
  existing unit tests and node syntax checks.
