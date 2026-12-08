# Helix — local SNPedia genome explorer

Helix is a small, local-only web app that compares an imported DNA text file or PLINK
BED/BIM/FAM set with a local SNPedia snapshot. It does not call an AI service and does
not send genotypes off the machine.

Source: <https://github.com/Arlangue/Helix>

## Requirements

- Python 3.9 or newer (developed against Python 3.14).
- A local `data/snpedia.sqlite` snapshot. The full snapshot is not committed to this
  repository because of its size and the CC BY-NC-SA 3.0 terms; see
  `data/SNPEDIA_DATA_SOURCE.txt` and the
  [genomics-commons/snpedia snapshot card](https://huggingface.co/datasets/genomics-commons/snpedia)
  for provenance. Place the restored database at `data/snpedia.sqlite`. If only
  `data/snpedia.sqlite.gz` is present, `start-helix.bat` restores it on launch; on other
  platforms restore it manually:

```powershell
python -c "import gzip,shutil; shutil.copyfileobj(gzip.open('data/snpedia.sqlite.gz','rb'), open('data/snpedia.sqlite','wb'))"
```

## Run

Windows:

```powershell
start-helix.bat
```

Any platform:

```powershell
python server.py
# optional: python server.py --port 4175
```

Open <http://127.0.0.1:4173>. The server binds loopback only by default.
Binding to a non-loopback address is refused unless you pass `--allow-remote`; that
exposes the unauthenticated app and its unencrypted uploads to the network, so use it
only on a trusted network and with OS-level access controls. Prefer the machine's
explicit LAN IP over `0.0.0.0`, because the Host check only accepts the configured bind
address (or loopback).

Choose **Open DNA file** (or press Ctrl+O). A file with a single profile is uploaded,
analyzed immediately and shown in the report, without an extra confirmation step. A
multi-profile ZIP opens a profile chooser so you can choose which sample to analyze.

Every report card carries an **In plain words** line that restates the match in everyday
language, including the reminder that SNPedia magnitude is community interest rather
than a personal risk score. The same plain-language block appears on the Summary,
Metabolism, Food and Origins cards.

Substance, medicine, food and Summary cards also quote one SNPedia genotype note when
that note names the card's own substance, brand or topic. It is shown as
**SNPedia · gene · rsID** with the original English annotation, so a note such as the
CYP2C19 rs4244285 *Plavix* comment appears on the clopidogrel card and nowhere else.
Neutral star-allele notes stay in the per-gene detail, and the quote is not a diagnosis,
a dose or a personal risk score.

## Supported input

- Raw text files with either layout:
  - `rsid chromosome position genotype` (for example 23andMe)
  - `rsid chromosome position allele1 allele2` (for example AncestryDNA)
- CSV/TSV variants of the same layouts.
- ZIP containing a PLINK set (`.bed`, `.bim`, `.fam` sharing a stem). PLINK files must
  be variant-major BED with no BIM/FAM header or blank lines. A ZIP is limited to 4,096
  entries, 2 GiB of declared uncompressed data and 1 GiB per member; raw-text ZIPs are
  limited to 50 candidate files. Extract a single dataset if a provider archive exceeds
  these local limits.

Only rsID-named, biallelic A/C/G/T genotypes are analyzed. Indels, non-rs markers and
other genotype encodings are skipped and reported separately from missing calls in the
report footer. Both raw and PLINK inputs are treated as plus-strand; SNPedia's
`StabilizedOrientation` is used to complement minus-strand variants. Findings with both
orientation pages are marked ambiguous in the UI.

A merged PLINK export with thousands of samples (some 23andMe-style archives bundle
several people in one set) is larger than those local limits, and Helix should not
expand it only to analyze one person. Pull profiles out locally instead:

```powershell
# See the available sets and their sample counts (no genotypes are printed)
python scripts/extract_plink_profiles.py 23andme.zip --list-samples

# Write one single-sample BED/BIM/FAM triplet per profile, plus uploadable ZIPs
python scripts/extract_plink_profiles.py 23andme.zip --dataset 23andme --samples 1,3,4 `
    --per-profile-zips --bundle data/profiles/three-profiles.zip
```

The extractor streams the BED, so it never writes the multi-gigabyte file to disk. Each
extracted `.fam` is rewritten to an anonymous `profile-N` label, the files land in
`data/profiles/` (ignored by git), and the script prints counts and paths only — never
genotypes or the original sample identifiers. `--bundle` produces one ZIP with every
extracted profile so the profile chooser can pick between them.

## Static synthetic demo

`demo.html` opens the read-only synthetic demo at `index.html?demo=1`. It loads
`data/demo-profile.json`, a precomputed report generated from public reference alleles
and the synthetic Food fixture. It does not start `server.py`, does not upload or store
DNA, and disables the file picker and session controls. The banner and report label the
profile as synthetic.

The curated synthetic calls are padded with rsIDs above the dbSNP range so the report
shows a realistic consumer-array scale (600,000 genotypes read by default). The padding
cannot match a SNPedia page, so every finding still comes from the curated synthetic set,
the padding is only counted as unmatched calls, and the payload stays the size of the
findings. Change the scale with `--markers`:

```powershell
python scripts/build_demo_profile.py --markers 640000
```

Regenerate the demo fixture and payload after changing the reference data or annotation
logic:

```powershell
python scripts/build_demo_profile.py
```

To publish it on GitHub Pages, enable **Settings → Pages → Deploy from a branch**, choose
`main` and `/ (root)`. The repository includes `.nojekyll`. The demo URL is then
<https://arlangue.github.io/Helix/demo.html>. GitHub Pages serves static files only; the
real analysis API is not available there.

Pages only publishes from a **public** repository on the Free plan; a private repository
needs a paid plan (Pro, Team or Enterprise) before a Pages site can exist. The demo is
synthetic, and `data/snpedia.sqlite*`, `data/sessions/`, `data/profiles/` and the provider
archives stay gitignored, so making the repository public does not expose DNA data.

To preview the published layout before enabling Pages, serve the repository root and open
`demo.html`:

```powershell
python -m http.server 8899 --bind 127.0.0.1
# http://127.0.0.1:8899/demo.html
```

## Theme

**Settings → Theme** switches between **Auto**, **Light** and **Dark**. Auto follows the
operating system `prefers-color-scheme` setting and reacts when it changes. The choice is
stored in browser storage as a non-DNA UI preference, applied before first paint, and
never uploaded. The palette covers the report, drawer, dialogs and all tabs; printed
reports stay light.

## Data and privacy

- Uploaded files are written to `data/sessions/<random-id>/` and are removed when the
  session is reset, when the server exits normally, or through
  **Settings → Delete local DNA data**. Crashes can leave stale directories; the server
  prunes sessions older than 24 hours at startup and at most once per hour during a
  long-running process. Delete them manually if you need immediate removal.
- The local API validates the `Host` and (for writes) `Origin` headers against the
  loopback address and requires an `X-Helix-Request: 1` header on POST requests. This
  blocks DNS-rebinding and cross-site form posts without adding a dependency. A
  non-loopback bind requires the explicit `--allow-remote` flag; the Host check alone is
  not an authentication layer.
- Upload sizes and ZIP expansion are capped before and during extraction.
- The app stores DNA data unencrypted on disk. Use OS full-disk encryption and
  appropriate file permissions on shared machines.
- The only browser storage is non-DNA UI preference data: the selected language, the
  light/dark/auto theme and the "hide unfavorable results" toggle. Genotypes and report
  state stay in memory.
- The provider archives in the project root (`23andme.zip`, `AncestryDNA.zip`,
  `FamilyTreeDNA.zip`) and `data/profiles/` are sensitive test or benchmark artifacts.
  They are ignored by `.gitignore`; do not commit or share them without documented
  consent and a license.
- No analytics, telemetry or remote model calls are made.

## Summary tab

The **Summary** tab recaps the main points of the other tabs after a file is analyzed:

- an **In plain words** line on each recap card;
- the top SNPedia genotype note for the report, metabolism and food recaps, using the
  same substance, medicine and topic matching as the full tabs;
- the report counts and the highest-reported SNPedia magnitudes;
- substances and medicines with matched variants, plus the most matched catalog entries;
- food topics with annotated variants and their evidence labels;
- the leading continental-affinity group, its 95% interval, the top regions and panel
  coverage.

It shows highlights only, with links to each tab for the full findings, sources and
caveats. It reuses the feature views' own matching through their summary providers, in
memory, and does not run a second analysis or store any DNA data.

## Metabolism tab

After a DNA file has been analyzed, the **Metabolism** tab becomes personalized. It shows:

- the imported dataset and profile name;
- which of the 45 catalog genes have matching SNPedia-annotated variants in that file;
- unified cards that group genes by enzyme role, with evidence badges and sources;
- an **In plain words** paragraph on every substance and medicine card, describing how the
  catalog’s genes relate to that entry in everyday terms without predicting enzyme
  activity or a personal response;
- a psychoactive catalog that now also covers alcohol, caffeine and nicotine (the former
  everyday category) alongside amphetamine and methamphetamine, MDA, DMT and 5-MeO-DMT,
  dextromethorphan, PCP, 2C-B, mitragynine (kratom), 25I-NBOMe, salvinorin A, and the
  established cocaine, heroin, LSD, MDMA, psilocin and THC entries;
- your rsID, input genotype, matched SNPedia genotype, magnitude, repute and a labelled
  top SNPedia annotation directly on the card, without opening a collapsed panel;
- on medicine cards, the same annotation only when the SNPedia note names that medicine
  or one of its brands (for example the CYP2C19 *Plavix* note on clopidogrel); neutral
  gene notes remain in the “How your genes may affect this medicine” section;
- category tabs (all, medicines, psychoactives), search, sort by
  best match, gene impact, name or use, and a “show my variants” switch that is also
  offered in the profile summary.

**Best match** orders personalized entries by a gene-impact score, so medicines whose
catalog genes carry higher SNPedia magnitudes, more affected genes and stronger evidence
(CPIC guideline, then regulator, then metabolism/transport, then research) appear first.
Genes whose SNPedia genotype annotation reports an altered response — different
metabolism, modified effect or resistance — are listed before normal/reference
annotations, and **Gene impact** applies the same ranking explicitly. Each medicine card
explains the affected genes, the user's variant and the catalog pathway. This is a
display order for the research annotations, not a risk or enzyme-activity prediction.

The personalization is gene-level: it shows your variants for genes associated with a
substance, not a predicted enzyme activity or a clinical interpretation. Starting an
import from the **Metabolism** or **Origins** tab keeps you on that tab after the local
analysis; the report is updated in the background. Reloading the page clears the
in-memory report, so import the file again to repersonalize the tab.

English labels for the metabolism catalog are stored in the `en` object in
`data/metabolism.json`; French remains the source language.

The **Metabolism** view also loads the offline `data/medications.json` snapshot. Search
by active ingredient, brand or gene, then narrow with the category tabs. The collapsible
**Medicine filters** add country ranking and evidence-type filters, and the **Most used**
sort orders medicines by their best France/U.S. rank (or the selected market’s rank).
**Gene impact** ranks them by the imported variants found in their catalog genes.
Each medicine card shows a short purpose label, such as “Antibiotic”, “Blood pressure”
or “Migraine”, followed by the evidence and gene sections.
Open a medication to see ingredient-specific pathways, evidence and links to product
information. The coverage panel gives the current ingredient counts.

The two rankings contain 300 medication entries each before merging. France uses
2025 reimbursed boxes in Open Medic mapped through BDPM. The U.S. uses weighted
2024 retail fills in MEPS mapped through RxNorm. A combination has its own entry,
and individual ingredients retain their own evidence. The snapshot documents
mapped and unresolved volumes. The U.S. rank is an estimate based on identified
medications and is sensitive to unresolved fills, particularly near the cutoff.

#### Rebuilding the medication snapshot

Put these public inputs in a directory outside `data/profiles` and `data/sessions`.

| Input file | Release and source |
|---|---|
| `NB_2025_cip13.CSV.gz` | [Open Medic 2025, national CIP13 data](https://www.assurance-maladie.ameli.fr/etudes-et-donnees/open-medic-depenses-beneficiaires-medicaments) |
| `CIS_bdpm.txt`, `CIS_CIP_bdpm.txt`, `CIS_COMPO_bdpm.txt` | [BDPM specialties, presentations and compositions](https://base-donnees-publique.medicaments.gouv.fr/telechargement), downloaded December 8, 2026 for this snapshot |
| `meps.zip` | [MEPS HC-254A](https://meps.ahrq.gov/mepsweb/data_stats/download_data_files_detail.jsp?cboPufNumber=HC-254A), ASCII-format ZIP |
| `rxnorm.zip` | [RxNorm Current Prescribable Content](https://www.nlm.nih.gov/research/umls/rxnorm/docs/rxnormfiles.html), December 7, 2026 |
| `cpic.sql.gz` | [CPIC data releases](https://github.com/cpicpgx/cpic-data/releases), 1.60.0 SQL export |
| `labels.json`, `labels_fr.json` | Optional local caches of public openFDA and BDPM pharmacokinetics |

```powershell
python scripts/build_medications.py PATH_TO_PUBLIC_INPUTS
python scripts/collect_medication_labels.py data/medications.json PATH_TO_PUBLIC_INPUTS/labels.json --fr-output PATH_TO_PUBLIC_INPUTS/labels_fr.json
python scripts/build_medications.py PATH_TO_PUBLIC_INPUTS
```

For reproducible results, reuse the same input files and label cache. Keep reviewed
name mappings, OTC additions and bilingual evidence in `data/medications_curated.json`.
`data/medications_fda.json` records selected FDA-listed associations and substrate
relationships. `data/medication_purposes.json` holds the short bilingual purpose label
for every active ingredient; a rebuild fails if one is missing or longer than four words.
Review the unresolved name diagnostics and the new coverage counts
before accepting a refresh. The label collector makes public ingredient queries
and fetches product references at build time. Helix renders the generated snapshot
using local files.

## Food tab

The **Food** tab is a reference catalog of food-related genetic associations. It works
without an imported file, and becomes personal after a DNA analysis. It shows:

- 19 short topic cards across six categories: taste and smell, digestion and
  intolerances, nutrients, appetite and eating, drinks and compounds, and allergy and
  skin;
- a one-line summary, a jargon-light “In plain words” paragraph explaining what the
  gene does, an evidence badge (strong, moderate or limited) and the relevant gene
  symbols on each card;
- the SNPedia genotype note for the matching variant when it names the topic (for
  example the asparagus-urine or bitter-taste note), with the research scope attached;
  unrelated gene notes stay inside the optional details;
- optional details with the mechanism, gene roles, matching SNPedia variants, a
  “what this does not mean” note and links to SNPedia, PubMed or public health
  references;
- search by food, nutrient, gene or rsID, category tabs, and an **Only my variants**
  switch once a profile is loaded;
- a profile summary with the dataset name only, the number of topics and genes with
  matching variants, and the highest SNPedia magnitude.

The personalization is gene-level and matches both the catalog’s declared gene symbols
and the variant rsIDs, because SNPedia pages sometimes use a neighbouring gene symbol
(for example OR10A2 for the OR6A2 region). “No annotated variant” means that no SNPedia
genotype entry matched that gene in the analyzed results; it does not mean the allele is
absent. SNPedia magnitude is shown as community interest, not as risk or enzyme
activity.

The topic copy and source list are static reference data in `data/food.json`. Dietary
advice is deliberately absent: the tab explains research associations and
keeps a disclaimer, a rare-inborn-error note and a per-topic caveat. It is not a
diagnosis, a diet plan or medical advice. Like the other personalized views, it reads
the in-memory report and refreshes in place when a new profile is analyzed. Reloading
the page clears the personalization.

Source links are user-clicked and open public pages (SNPedia, PubMed, NIH, NIDDK, NHLBI,
WHO, FDA and NIAID). No personal genotype is written to `data/food.json` or to any
external service.

## Origins tab

After a DNA file has been analyzed, the **Origins** tab estimates broad continental
affinity from the combined Kidd + Seldin AISNP panel (Kidd et al. 2014; Kosoy et al.
2009; Pakstis et al. 2019): 168 assayable ancestry-informative rsIDs. It shows:

- estimated percentages for five gnomAD super-population references (AFR, AMR, EAS,
  EUR, SAS), with 95% chromosome-block bootstrap intervals, bootstrap stability and a
  schematic world outline;
- an **In plain words** line on the estimate and on each reference-group card, keeping the
  result a coarse continental similarity rather than a country or family tree;
- an approximate BIC model check reporting how many reference components the genotypes
  can actually distinguish (for example "1 of 5"), so small shares are not overread;
- how many panel markers were used, missing, palindromic (skipped) or carrying alleles
  outside the panel;
- a ranked list of the closest 1000 Genomes phase 3 reference populations within the
  leading group, with local country flag icons, similarity percentages normalized to
  total 100% across the listed references, and bootstrap rank stability — still a
  similarity ranking rather than a country assignment or ancestry share. Flags label
  the reference samples, not the user's country;
- the per-marker genotype, reference allele frequencies and frequency spread in a
  collapsible table;
- the method, panel citations, frequency source and limitations.

The estimate is a maximum-likelihood admixture fit under Hardy-Weinberg assumptions,
calculated locally in `server.py` from the analyzed calls. The 95% intervals come from
200 bootstrap resamples that draw whole chromosomes when the panel covers enough of
them; they reflect panel coverage, not reference-frequency uncertainty. The BIC
comparison is a model-selection heuristic, not a hypothesis test. This remains a broad
continental affinity, not a validated ancestry test, a genealogy, a nationality
prediction or a medical result. The **Admixed American** reference is itself a mixture,
so an American profile can split across the European, African and Indigenous American
components. Even this panel cannot resolve a country, a region inside a continent, or
recent family-level ancestry; finer labels would be false precision.

The world outline is a separate generated asset, `worldmap.js`, built from public-domain
Natural Earth 1:110m country boundaries. It is schematic and for orientation only, never
a political map or a precise location. The nearest-reference list uses a small vendored
subset of the MIT-licensed circle-flags icons in `assets/population-flags/`; each flag
labels a reference population, not the user's nationality or country.

Like the rest of the app, origins reads the imported plus-strand calls. A/T and C/G
palindromic markers are skipped because their orientation is ambiguous; markers absent
from the file or carrying alleles outside the panel are counted separately.

The panel and frequencies are static reference data in `data/origins.json`, generated
from the combined published panel and the Ensembl REST variation API (gnomAD genome/exome
super-populations, with 1000 Genomes phase 3 super-population aggregates as fallback;
1000 Genomes population frequencies are stored for the nearest-reference list). Rebuild
it with:

```powershell
python scripts/build_origins.py
python scripts/build_world_map.py
```

Both scripts need a network connection on first run and only the Python standard
library. `build_origins.py` fetches markers in bounded parallel requests (`--workers`,
default 6). `build_world_map.py` downloads the Natural Earth GeoJSON once and writes the
compact `worldmap.js` outline. Responses and map sources cache under `scripts/.cache/`
(ignored by git). Neither script reads or sends a personal genotype.

## Tests

```powershell
python -m unittest discover -s tests -v
```

Tests cover raw 4/5-column and CSV parsing, zero-call rejection, missing versus
unsupported (non-SNV) calls, PLINK structural validation, duplicate counting, the
minus-strand complement path, the origins admixture estimator, chromosome-block
bootstrap intervals and stability, BIC component selection, nearest-reference ranking
and panel integrity, the generated world outline, the static `language.js`, origins and
summary allowlist entries, session cleanup and pruning, Host/Origin validation, ZIP
expansion limits, streaming PLINK profile extraction, and the metabolism English-label
coverage.

A GitHub Actions workflow in `.github/workflows/ci.yml` runs the unit tests, Python
compilation and JavaScript syntax checks on push and pull request.

## Project layout

```text
index.html              SPA shell: report, summary, metabolism, food, origins, drawer, dialogs
app.js                  report state, upload/import/analyze, i18n bridge, view router
language.js             English/French copy table
theme.js                early light/dark/auto theme bootstrap and preference
theme.css               theme picker, dark palette and print overrides
summary.js              summary tab: recap cards for report, metabolism, food and origins
summary.css             summary hero, recap cards, stats and origin bars
metabolism.js           personalized substance/medication catalog UI + summary provider
metabolism.css          metabolism/medication cards, controls, variant chips
food.js                 food/nutrition topic cards, evidence and personalized variants
food.css                food hero, filters, topic cards and optional details
origins.js              origins tab: world outline, region bars, model check, panel table
origins.css             origins hero, map and table styles
worldmap.js             generated Natural Earth world outline for the origins map
assets/population-flags/  circle-flags SVGs for 1000 Genomes reference labels
assets/flags/           flag-icons SVGs for the medication ranking view
assets/helix-logo.svg   simple DNA-helix logo used by the rail brand and favicon
styles.css              shell/report styles
server.py               local HTTP server, parsers, analysis, origins estimate, sessions
start-helix.bat         Windows launcher with DB restore + health poll
scripts/                reference-data generators (gene reference, medications, origins,
                        world map) and extract_plink_profiles.py for multi-sample PLINK sets
tests/                  parser, orientation, validation, security and data tests
.github/workflows/      CI: unit tests, Python compile, JS syntax
data/                   SNPedia snapshot, gene reference, metabolism/medication, food and origins data
audit/2026-12-08-AUDIT.md          current audit, remediation status and residual risks
AGENTS.md                invariants and instructions for coding agents
```

## Known limitations

- SNPedia magnitude is a community measure of interest, not a medical risk score.
- The snapshot is dated; it can be incomplete or superseded.
- This is not a diagnostic device and does not provide medical advice.
- Only simple SNVs are analyzed; indels and non-rs markers are not, and are counted as
  unsupported rather than missing.
- Very large provider archives can take time and disk space to import; ZIP limits may
  reject a multi-sample provider archive. Run `scripts/extract_plink_profiles.py` to
  pull out the profile you need, then import that ZIP.
- Host/Origin checks assume the browser talks to Helix directly on loopback. A local
  reverse proxy or a custom DNS name would be rejected until the allowlist is extended.
- The metabolism view personalizes gene-level associations with your matched variants;
  it is not a validated enzyme-activity or drug-response prediction.
- The food view is an educational catalog of research associations. Food-related effect
  sizes are usually small, findings vary between populations, and many associations are
  not validated for individual diet decisions. It is not a diet plan, a diagnosis or a
  food-allergy test; rare inborn errors of metabolism are not reliably detected by
  common SNP arrays.
- The origins view is a 168-marker continental affinity estimate with chromosome-block
  bootstrap intervals and a BIC component check, not a validated ancestry test. The
  Admixed American reference is itself a mixture, and even this panel cannot resolve a
  country, a region inside a continent, or recent family-level ancestry. The nearest
  1000 Genomes references are a similarity ranking, not a country assignment or
  ancestry share; their percentages are normalized to 100% across the listed
  references, and their flags label reference samples, not the user's nationality.
  The world outline is schematic, not a political map or a precise location.
- The origins map is a schematic diagram of broad reference groups, not a geographic or
  political map.
- The loaded report, personalized metabolism and origins state are memory-only.
  Reloading the page clears them; import the DNA file again to repersonalize.

## Data licenses and attribution

- SNPedia snapshot contents: CC BY-NC-SA 3.0. See
  `data/SNPEDIA_DATA_SOURCE.txt` and `THIRD_PARTY_NOTICES.md`.
- HGNC approved gene names: CC0.
- Metabolism sources are listed in `data/metabolism.json`; their individual terms
  apply. Do not redistribute derived content without reviewing those terms.
- Food topic copy and source labels are in `data/food.json`; the linked SNPedia, PubMed,
  NIH, NIDDK, NHLBI, WHO, FDA and NIAID pages keep their own terms. SNPedia-derived
  content remains CC BY-NC-SA 3.0.
- Origins panel: combined Kidd + Seldin AISNP set (Kidd et al. 2014; Kosoy et al. 2009;
  Pakstis et al. 2019). Frequencies are from the Ensembl REST variation API (gnomAD
  genome/exome super-populations, 1000 Genomes phase 3 fallback). See
  `THIRD_PARTY_NOTICES.md`.
- The code in this project has no license file yet. Add one before distributing.

## Audit

The current project audit is dated **2026-12-08** and was prepared by the **OpenCode
coding agent (DeepSeek V4.1 Flash 1017)** for the Helix project owner. It covers the
original findings, remediation status, verification results and residual risks.

See [`audit/2026-12-08-AUDIT.md`](audit/2026-12-08-AUDIT.md).

## Further documentation

- `AGENTS.md` — project invariants, commands and rules for coding agents.
- `audit/2026-12-08-AUDIT.md` — full audit, remediation status and remaining risks.
- `THIRD_PARTY_NOTICES.md` — third-party data notices and attribution.
- `data/SNPEDIA_DATA_SOURCE.txt` — SNPedia snapshot provenance.
- `data/genes/README.txt` — gene partition generation and license notes.
