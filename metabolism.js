{
  const search = document.querySelector('#metabolismSearch');
  const sort = document.querySelector('#metabolismSort');
  const tabs = document.querySelector('#metabolismTabs');
  const onlyMine = document.querySelector('#metabolismOnlyMine');
  const profileBox = document.querySelector('#metabolismProfile');
  const status = document.querySelector('#metabolismStatus');
  const results = document.querySelector('#metabolismResults');
  const retry = document.querySelector('#retryMetabolism');
  const market = document.querySelector('#metabolismMarket');
  const evidenceFilter = document.querySelector('#metabolismEvidence');
  const advanced = document.querySelector('#metabolismAdvanced');
  const advancedCount = document.querySelector('#metabolismAdvancedCount');
  const resetFilters = document.querySelector('#metabolismReset');
  const pages = document.querySelector('#metabolismPages');
  const previous = document.querySelector('#metabolismPrevious');
  const next = document.querySelector('#metabolismNext');
  const pageNumber = document.querySelector('#metabolismPageNumber');
  const coverageBox = document.querySelector('#medicationCoverage');
  const coverageInfo = document.querySelector('#medicationCoverageInfo');
  const pageSize = 24;

  const evidenceLabels = {
    clinique: () => t('Clinical recommendation', 'Recommandation clinique'),
    humain: () => t('Human study', 'Étude chez l’humain'),
    laboratoire: () => t('Laboratory study', 'Étude en laboratoire'),
    voie: () => t('Documented enzyme pathway', 'Voie enzymatique documentée'),
  };
  const categoryLabels = {
    medicament: () => t('Medicine', 'Médicament'),
    psychoactif: () => t('Psychoactive', 'Psychoactif'),
  };
  const claimLabels = {
    metabolism: () => t('Metabolism', 'Métabolisme'),
    transport: () => t('Transport', 'Transport'),
    guideline: () => t('Clinical guideline', 'Recommandation clinique'),
    regulator: () => t('Regulatory', 'Association réglementaire'),
    research: () => t('Research', 'Recherche'),
  };
  const categoryTabs = [
    {key: 'all', label: () => t('All', 'Tout')},
    {key: 'medicament', label: () => t('Medicines', 'Médicaments')},
    {key: 'psychoactif', label: () => t('Psychoactive', 'Psychoactives')},
  ];
  const evidenceOrder = ['clinique', 'humain', 'laboratoire', 'voie'];
  const categoryOrder = ['medicament', 'psychoactif'];
  const claimOrder = ['metabolism', 'transport', 'guideline', 'regulator', 'research'];
  // Display ranking only: how strongly this entry's catalog genes are hit by the
  // imported variants. It is not an enzyme-activity or risk prediction.
  // The frozen snapshot currently carries only A/B/C guideline levels, so the
  // D weight is unused today; validate() also permits combo levels (A/B, B/C,
  // C/D), which claimSignificance() averages (see below).
  const levelWeight = {A: 3, B: 2, C: 1.4, D: 1};
  const claimWeight = {guideline: 1.6, regulator: 1.3, metabolism: 1, transport: 0.9, research: 0.6};
  const pathwayWeight = 0.6;

  let catalog;
  let reference;
  let loading = false;
  let page = 0;
  let category = 'all';
  let medications;
  let medicationIndex = [];
  let relatedGenes = new Set();
  let attachedLegacy = new Set();
  const substanceIndex = new Map();
  let substancePurposes = new Map();
  // Open <details> state survives innerHTML re-renders, keyed by data-details-key.
  const openDetailKeys = new Set();
  let geneSymbolIndex = new Map();
  let geneRsidIndex = new Map();

  function syncOpenDetails(root) {
    if (!root) return;
    root.querySelectorAll('details[data-details-key]').forEach(detail => {
      if (detail.open) openDetailKeys.add(detail.dataset.detailsKey);
      else openDetailKeys.delete(detail.dataset.detailsKey);
    });
  }

  function restoreOpenDetails(root) {
    if (!root) return;
    root.querySelectorAll('details[data-details-key]').forEach(detail => {
      if (openDetailKeys.has(detail.dataset.detailsKey)) detail.open = true;
    });
  }

  function normalize(value) {
    return String(value ?? '').normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();
  }

  // Display-layer name-length cap: an entry is removed entirely when its
  // displayed label exceeds 40 characters in either language (strict >).
  // Language-invariant, so EN and FR visits (tabs, search, Summary) share
  // one catalog. Snapshot data is untouched; filtering happens only in
  // buildIndex / buildMedicationIndex below.
  const MAX_DISPLAY_NAME_LENGTH = 40;
  function exceedsDisplayNameLimit(enName, frName) {
    return Math.max(String(enName || '').length, String(frName || '').length)
      > MAX_DISPLAY_NAME_LENGTH;
  }

  function substancePurpose(value) {
    return substancePurposes.get(normalize(value))
      || substancePurposes.get(normalize(catalog?.en?.substances?.[normalize(value)]));
  }

  function english() {
    return window.helixLanguage !== 'fr';
  }

  function locale() {
    return english() ? 'en-US' : 'fr-FR';
  }

  function substanceLabel(value) {
    return english() ? (catalog.en?.substances?.[normalize(value)] || value) : value;
  }

  function roleLabel(value) {
    return english() ? (catalog.en?.roles?.[normalize(value)] || value) : value;
  }

  function sourceLabel(key) {
    const source = catalog.sources[key];
    if (!source) return key;
    return english() ? (catalog.en?.sources?.[key] || source.name) : source.name;
  }

  function categoryLabel(value) {
    return categoryLabels[value] ? categoryLabels[value]() : value;
  }

  function evidenceLabel(value) {
    return evidenceLabels[value] ? evidenceLabels[value]() : value;
  }

  function medicationEvidenceLabel(value) {
    return claimLabels[value] ? claimLabels[value]() : value;
  }

  function compactCount(value) {
    const number = Number(value) || 0;
    try {
      return new Intl.NumberFormat(locale(), {notation: 'compact', maximumFractionDigits: 1}).format(number);
    } catch {
      return number.toLocaleString(locale());
    }
  }

  function profileState() {
    const state = window.getHelixProfile?.() || {};
    return {
      findings: Array.isArray(state.findings) ? state.findings : [],
      report: state.report || null,
    };
  }

  // Gene matching mirrors food.js: symbols are compared upper-cased, and a
  // catalog gene may declare match aliases and/or rsIDs. The shipped
  // metabolism catalog currently declares only canonical symbols, so the
  // alias/rsID paths stay dormant until the catalog data gains those fields;
  // the upper-casing parity with food.js applies immediately.
  function geneSymbolList(value) {
    const values = Array.isArray(value) ? value : (value ? [value] : []);
    return values.flatMap(item => String(item || '').split(/[,/]/).map(part => part.trim()).filter(Boolean));
  }

  function registerCatalogGene(canonical, aliases = []) {
    const symbol = String(canonical || '').trim();
    if (!symbol) return;
    for (const alias of [symbol, ...geneSymbolList(aliases), ...geneSymbolList(symbol)]) {
      const key = alias.toUpperCase();
      if (key && !geneSymbolIndex.has(key)) geneSymbolIndex.set(key, symbol);
    }
  }

  function rebuildGeneMatchingIndex() {
    geneSymbolIndex = new Map();
    geneRsidIndex = new Map();
    for (const [symbol, gene] of Object.entries(catalog?.genes || {})) {
      registerCatalogGene(symbol, [...geneSymbolList(gene.match), ...geneSymbolList(gene.aliases), ...geneSymbolList(gene.alias)]);
      for (const rsid of [...geneSymbolList(gene.rsids), ...geneSymbolList(gene.rsid)]) {
        const key = rsid.toLowerCase();
        if (!geneRsidIndex.has(key)) geneRsidIndex.set(key, new Set());
        geneRsidIndex.get(key).add(symbol);
      }
    }
    for (const symbol of relatedGenes) registerCatalogGene(symbol);
  }

  function buildIndex() {
    substanceIndex.clear();
    for (const [symbol, gene] of Object.entries(catalog.genes)) {
      for (const association of gene.associations) {
        const [type, substance, evidence, sourceKey, aliases = ''] = association;
        // Skip substances whose displayed label exceeds the limit in
        // either language. catalog.genes itself is not filtered, so gene
        // matching (rebuildGeneMatchingIndex) is unchanged.
        const substanceEnLabel = catalog.en?.substances?.[normalize(substance)] || substance;
        if (exceedsDisplayNameLimit(substanceEnLabel, substance)) continue;
        let entry = substanceIndex.get(substance);
        if (!entry) {
          entry = {key: substance, types: new Set(), genes: new Map(), evidence: new Set(), sources: new Set(), aliases: new Set()};
          substanceIndex.set(substance, entry);
        }
        entry.types.add(type);
        entry.evidence.add(evidence);
        entry.sources.add(sourceKey);
        if (aliases) entry.aliases.add(aliases);
        let geneEntry = entry.genes.get(symbol);
        if (!geneEntry) {
          geneEntry = {symbol, role: gene.role, variants: []};
          entry.genes.set(symbol, geneEntry);
        }
        geneEntry.sources = geneEntry.sources || new Set();
        geneEntry.sources.add(sourceKey);
        geneEntry.evidence = geneEntry.evidence || new Set();
        geneEntry.evidence.add(evidence);
      }
    }
    rebuildGeneMatchingIndex();
  }

  function buildMedicationIndex() {
    relatedGenes = new Set(Object.keys(catalog.genes));
    attachedLegacy = new Set();
    substancePurposes = new Map();
    for (const ingredient of Object.values(medications.ingredients)) {
      for (const name of [ingredient.en, ingredient.fr]) {
        if (name) substancePurposes.set(normalize(name), ingredient.purpose);
      }
    }
    for (const [name, purpose] of Object.entries(catalog.substancePurposes || {})) {
      substancePurposes.set(normalize(name), purpose);
    }
    const legacyDrugs = new Map([...substanceIndex.values()]
      .filter(entry => entry.types.size === 1 && entry.types.has('medicament'))
      .flatMap(entry => [normalize(entry.key), normalize(catalog.en?.substances?.[normalize(entry.key)])]
        .filter(Boolean).map(name => [name, entry])));
    medicationIndex = medications.medications
      .filter(entry => !exceedsDisplayNameLimit(
        entry.ingredients.map(key => medications.ingredients[key].en).join(' + '),
        entry.ingredients.map(key => medications.ingredients[key].fr).join(' + ')))
      .map(entry => {
      const ingredients = entry.ingredients.map(key => medications.ingredients[key]);
      const claims = ingredients.flatMap(item => item.claims);
      const legacy = ingredients.length === 1
        ? [ingredients[0].en, ingredients[0].fr].map(name => legacyDrugs.get(normalize(name))).find(Boolean)
        : undefined;
      if (legacy) attachedLegacy.add(legacy.key);
      const genes = [...new Set([...claims.map(claim => claim.gene), ...(legacy?.genes.keys() || [])]
        .filter(Boolean))].sort();
      genes.forEach(gene => relatedGenes.add(gene));
      const searchText = normalize([...entry.aliases, ...entry.ingredients,
        ...ingredients.flatMap(item => [item.en, item.fr, item.purpose?.en, item.purpose?.fr]),
        ...genes, ...claims.map(claim => claim.pathway)].join(' '));
      return {...entry, ingredients, claims, genes, legacy, searchText};
    }).sort((a, b) => bestRank(a) - bestRank(b)
      || a.ingredients[0].en.localeCompare(b.ingredients[0].en, 'en'));
    rebuildGeneMatchingIndex();
  }

  function bestRank(entry) {
    if (market.value && entry.markets[market.value]) return entry.markets[market.value].rank;
    return Math.min(entry.markets.FR?.rank ?? 301, entry.markets.US?.rank ?? 301);
  }

  function levelSignificance(level) {
    // Combo levels (A/B, B/C, C/D) average their component weights so a
    // combined CPIC level neither drops to the claim-type base nor gets
    // rounded up to the strongest component.
    const weights = String(level || '').split('/')
      .map(part => levelWeight[part.trim().toUpperCase()])
      .filter(weight => weight !== undefined);
    if (!weights.length) return null;
    return weights.reduce((total, weight) => total + weight, 0) / weights.length;
  }

  function claimSignificance(claim) {
    const base = claimWeight[claim.type] || 0.5;
    if (!claim.level) return base;
    const level = levelSignificance(claim.level);
    return level === null ? base : Math.max(base, level);
  }

  // Gene-level annotation flag only: it says the SNPedia annotation mentions
  // an effect. SNPedia magnitude is community interest, never an effect on
  // its own, so it is deliberately not used here. Negated normality ("not a
  // normal metabolizer", "non-normal") is checked before the "normal" /
  // "typical" summaries, which otherwise suppress the flag; explicit effect
  // language in the remaining summaries sets it.
  const normalVariantText = /\b(normal|reference allele|wild[- ]?type|common in clinvar|typical|no known (?:effect|risk|association)|no risk)\b/i;
  const effectVariantText = /\b(abnormal|poor|poorer|rapid|ultrarapid|reduced|increased|decreased|altered|impaired|diminished|deficient|non[- ]?expressor|non[- ]?functional|carrier|resistan|non[- ]?responder|less benefit|higher risk|lower|affect|metaboli[sz]er|detoxif)/i;
  const negatedNormalText = /\bnon[- ]normal\b|\b(?:not|never|no longer|no|isn['’]?t|is not)\s+(?:a\s+|an\s+|the\s+)?(?:normal|typical|reference(?: allele)?|wild[- ]?type)\b/i;

  function variantAnnotationMentionsEffect(variant) {
    const summary = variant.summary || '';
    if ((variant.repute || '').toLowerCase() === 'bad') return true;
    if (negatedNormalText.test(summary)) return true;
    if (normalVariantText.test(summary)) return false;
    return effectVariantText.test(summary);
  }

  // One gene contributes more when the user's variants there have a higher
  // SNPedia magnitude and when the catalog ties the gene to a stronger
  // evidence type (CPIC guideline > regulator > metabolism/transport > research).
  // Magnitude is a display-ordering input here only; it is NOT used by
  // variantAnnotationMentionsEffect above, which reads summary/repute
  // language. Do not conflate the ranking score with the "mentions an
  // effect" flag.
  function geneImpact(variants, weight) {
    if (!variants.length) return 0;
    const magnitudes = variants.map(variant => Number(variant.magnitude) || 0);
    const highest = Math.max(...magnitudes);
    return (1 + highest + 0.5 * Math.min(variants.length - 1, 3)) * weight;
  }

  function medicationImpact(entry, userData) {
    let score = 0;
    let genes = 0;
    let altered = 0;
    for (const symbol of entry.genes) {
      const variants = userData.byGene.get(symbol) || [];
      if (!variants.length) continue;
      const weights = entry.claims.filter(claim => claim.gene === symbol).map(claimSignificance);
      score += geneImpact(variants, weights.length ? Math.max(...weights) : pathwayWeight);
      genes += 1;
      if (variants.some(variantAnnotationMentionsEffect)) altered += 1;
    }
    return {score, genes, altered};
  }

  const claimTextOrder = ['metabolism', 'transport', 'regulator', 'research', 'guideline'];

  function explainedGenes(entry, userData) {
    return entry.genes.map(symbol => {
      const variants = userData.byGene.get(symbol) || [];
      if (!variants.length) return null;
      const claims = entry.claims.filter(claim => claim.gene === symbol);
      const textClaim = [...claims]
        .filter(claim => claim.en || claim.fr)
        .sort((a, b) => claimTextOrder.indexOf(a.type) - claimTextOrder.indexOf(b.type))[0];
      const level = claims.map(claim => claim.level).filter(Boolean).sort()[0];
      const significance = claims.length ? Math.max(...claims.map(claimSignificance)) : pathwayWeight;
      return {symbol, variants, claims, textClaim, level, altered: variants.some(variantAnnotationMentionsEffect), score: geneImpact(variants, significance)};
    }).filter(Boolean).sort((a, b) => (b.altered - a.altered) || (b.score - a.score) || a.symbol.localeCompare(b.symbol));
  }

  function fallbackExplanation(gene) {
    const types = new Set(gene.claims.map(claim => claim.type));
    if (gene.level) return t('A CPIC guideline covers this gene for this medicine.', 'Une recommandation CPIC couvre ce gène pour ce médicament.');
    if (types.has('metabolism')) return t('The catalog lists this gene in the medicine’s metabolism pathway.', 'Le catalogue inscrit ce gène dans la voie métabolique de ce médicament.');
    if (types.has('transport')) return t('The catalog lists this gene as a transporter for this medicine.', 'Le catalogue inscrit ce gène comme transporteur de ce médicament.');
    if (types.has('regulator')) return t('The product label or regulator associates this gene with this medicine.', 'La notice ou le régulateur associe ce gène à ce médicament.');
    if (types.has('research')) return t('The catalog cites research linking this gene to this medicine.', 'Le catalogue cite des recherches associant ce gène à ce médicament.');
    return t('The earlier catalog links this gene to a pathway for this medicine.', 'Le catalogue initial associe ce gène à une voie de ce médicament.');
  }

  function variantLine(variant) {
    const input = variant.inputGenotype || variant.genotype;
    const matched = variant.genotype;
    const magnitude = Number(variant.magnitude) || 0;
    return `${variant.rsid} ${input}${matched && matched !== input ? `→${matched}` : ''} · ${t('magnitude', 'magnitude')} ${magnitude}${variant.ambiguous ? ' ⚠' : ''}`;
  }

  function renderGeneImpact(entry, userData) {
    if (!userData.report) return '';
    const genes = explainedGenes(entry, userData);
    if (!genes.length) return '';
    const language = english() ? 'en' : 'fr';
    const altered = genes.some(gene => gene.altered);
    const rows = genes.map(gene => {
      const visible = gene.variants.slice(0, 2).map(variantLine);
      const extra = gene.variants.length - visible.length;
      const text = gene.textClaim ? (gene.textClaim[language] || gene.textClaim.en) : fallbackExplanation(gene);
      const langAttr = gene.textClaim && !gene.textClaim[language] ? ' lang="en"' : '';
      const summary = gene.variants.find(variant => variant.summary)?.summary || '';
      const badges = [
        gene.altered ? `<span class="metabolism-impact-flag">${t('SNPedia annotation mentions an effect', 'Annotation SNPedia mentionnant un effet')}</span>` : '',
        gene.level ? `<span class="evidence-badge claim-guideline" title="${escapeHtml(t('CPIC guideline level', 'Niveau de recommandation CPIC'))}">CPIC ${escapeHtml(gene.level)}</span>` : '',
        gene.textClaim ? `<span class="evidence-badge claim-${escapeHtml(gene.textClaim.type)}">${escapeHtml(medicationEvidenceLabel(gene.textClaim.type))}</span>` : '',
      ].filter(Boolean).join('');
      return `<li class="metabolism-impact-row${gene.altered ? ' is-altered' : ''}">
        <div class="metabolism-impact-top">
          <b class="metabolism-impact-gene">${escapeHtml(gene.symbol)}</b>
          <span class="metabolism-impact-variant">${escapeHtml(visible.join(' · '))}${extra > 0 ? ` <span class="gene-more">+${extra}</span>` : ''}</span>
          ${badges}
        </div>
        ${text ? `<p class="metabolism-impact-text"${langAttr}>${escapeHtml(text)}</p>` : ''}
        ${summary ? `<p class="metabolism-impact-genotype"><span>SNPedia</span> <span lang="en">${escapeHtml(summary)}</span></p>` : ''}
      </li>`;
    }).join('');
    return `<section class="metabolism-impact" aria-label="${escapeHtml(t('How your genes may affect this medicine', 'Comment tes gènes peuvent influencer ce médicament'))}">
      <div class="metabolism-impact-head">
        <h4>${t('How your genes may affect this medicine', 'Comment tes gènes peuvent influencer ce médicament')}</h4>
        <span>${genes.length} ${t(genes.length === 1 ? 'gene' : 'genes', genes.length === 1 ? 'gène' : 'gènes')}</span>
      </div>
      <ul class="metabolism-impact-list">${rows}</ul>
      <p class="metabolism-impact-note">${altered ? `${t('Genes whose SNPedia annotation mentions an effect are listed first.', 'Les gènes dont l’annotation SNPedia mentionne un effet sont listés en premier.')} ` : ''}${t('SNPedia research annotations for variants in your file. Not a prediction of how this medicine will work for you, nor a dosing recommendation.', 'Annotations de recherche SNPedia pour les variants présents dans ton fichier. Ni une prédiction de l’effet de ce médicament, ni une recommandation de dose.')}</p>
    </section>`;
  }

  function medicationRoute(routes) {
    const labels = {
      ORAL: t('oral', 'orale'),
      TOPICAL: t('topical', 'cutanée'),
      SUBCUTANEOUS: t('subcutaneous', 'sous-cutanée'),
      INTRAVENOUS: t('intravenous', 'intraveineuse'),
      INTRAMUSCULAR: t('intramuscular', 'intramusculaire'),
      OPHTHALMIC: t('ophthalmic', 'ophtalmique'),
      NASAL: t('nasal', 'nasale'),
      'RESPIRATORY (INHALATION)': t('inhalation', 'inhalation'),
    };
    return routes?.map(route => labels[route] || route.toLowerCase()).join(', ');
  }

  function collectUserData(findings) {
    const byGene = new Map();
    const relevant = new Map();
    for (const finding of findings) {
      const rawSymbols = [
        ...(finding.genes?.map(gene => gene.symbol) || []),
        ...String(finding.gene || '').split(/[,/]/),
      ];
      const catalogSymbols = new Set();
      for (const raw of rawSymbols) {
        for (const part of geneSymbolList(raw)) {
          const canonical = geneSymbolIndex.get(part.toUpperCase());
          if (canonical) catalogSymbols.add(canonical);
        }
      }
      const rsidKey = String(finding.rsid || '').trim().toLowerCase();
      for (const symbol of geneRsidIndex.get(rsidKey) || []) catalogSymbols.add(symbol);
      if (!catalogSymbols.size) continue;
      relevant.set(finding.rsid, finding);
      for (const symbol of catalogSymbols) {
        if (!byGene.has(symbol)) byGene.set(symbol, []);
        byGene.get(symbol).push(finding);
      }
    }
    for (const variants of byGene.values()) {
      variants.sort((a, b) => (Number(b.magnitude) || 0) - (Number(a.magnitude) || 0) || a.rsid.localeCompare(b.rsid));
    }
    const unique = [...relevant.values()];
    return {
      byGene,
      variantCount: unique.length,
      higherMagnitude: unique.filter(finding => Number(finding.magnitude) >= 3).length,
      maxMagnitude: unique.reduce((maximum, finding) => Math.max(maximum, Number(finding.magnitude) || 0), 0),
      geneCount: [...byGene.keys()].length,
    };
  }

  function cardsFor(userData) {
    const cards = [];
    for (const entry of substanceIndex.values()) {
      const genes = [...entry.genes.values()].map(gene => ({
        ...gene,
        variants: userData.byGene.get(gene.symbol) || [],
      }));
      const variantMap = new Map();
      for (const gene of genes) {
        for (const variant of gene.variants) {
          if (!variantMap.has(variant.rsid)) variantMap.set(variant.rsid, variant);
        }
      }
      const variants = [...variantMap.values()];
      const maxMagnitude = variants.reduce((maximum, variant) => Math.max(maximum, Number(variant.magnitude) || 0), 0);
      const impactScore = genes.reduce((total, gene) => total + geneImpact(gene.variants, 1), 0);
      const alteredGenes = genes.filter(gene => gene.variants.some(variantAnnotationMentionsEffect)).length;
      const purpose = entry.types.has('medicament') ? substancePurpose(entry.key) : null;
      const text = [
        entry.key,
        substanceLabel(entry.key),
        ...entry.types,
        ...entry.aliases,
        ...(purpose ? [purpose.en, purpose.fr] : []),
        ...genes.flatMap(gene => [gene.symbol, gene.role, roleLabel(gene.role)]),
        // Matched variants contribute their rsID only (keeps rsID search,
        // including catalog-declared rsIDs from D1). Genotype, repute and
        // summary text stay displayed on the cards but are not searchable,
        // matching what the search placeholder promises.
        ...variants.map(variant => variant.rsid),
      ].join(' ');
      cards.push({...entry, genes, variants, maxMagnitude, impactScore, alteredGenes, searchText: normalize(text)});
    }
    cards.sort((a, b) => a.key.localeCompare(b.key));
    return cards;
  }

  function uniqueVariants(genes, userData) {
    const map = new Map();
    for (const symbol of genes) {
      for (const variant of userData.byGene.get(symbol) || []) {
        if (!map.has(variant.rsid)) map.set(variant.rsid, variant);
      }
    }
    return [...map.values()];
  }

  function buildEntries(userData) {
    const cards = cardsFor(userData);
    const legacyCards = new Map(cards.map(card => [card.key, card]));
    const entries = [];
    for (const card of cards) {
      if (attachedLegacy.has(card.key)) continue;
      entries.push({
        kind: 'substance',
        key: `substance:${card.key}`,
        name: substanceLabel(card.key),
        types: card.types,
        searchText: card.searchText,
        hasVariants: card.variants.length > 0,
        variantCount: card.variants.length,
        maxMagnitude: card.maxMagnitude,
        impactScore: card.impactScore,
        impactGenes: card.genes.filter(gene => gene.variants.length).length,
        alteredGenes: card.alteredGenes,
        bestRank: 1000,
        card,
      });
    }
    for (const entry of medicationIndex) {
      const variants = uniqueVariants(entry.genes, userData);
      const impact = medicationImpact(entry, userData);
      entries.push({
        kind: 'medication',
        key: `medicine:${entry.ingredients.map(item => item.en).join('+')}`,
        name: entry.ingredients.map(item => item[english() ? 'en' : 'fr']).join(' + '),
        types: new Set(['medicament']),
        searchText: entry.searchText,
        hasVariants: variants.length > 0,
        variantCount: variants.length,
        maxMagnitude: variants.reduce((maximum, variant) => Math.max(maximum, Number(variant.magnitude) || 0), 0),
        impactScore: impact.score,
        impactGenes: impact.genes,
        alteredGenes: impact.altered,
        bestRank: bestRank(entry),
        entry,
      });
    }
    return {entries, legacyCards};
  }

  function renderVariant(variant) {
    const magnitude = Number(variant.magnitude) || 0;
    const input = variant.inputGenotype || variant.genotype;
    const matched = variant.genotype;
    const repute = (variant.repute || '').toLowerCase();
    // Detail that is not already visible (rsID/genotypes/magnitude are) goes
    // in sr-only text inside the chip instead of title/aria-label on a span.
    const hiddenDetails = [
      variant.repute ? `${t('SNPedia repute', 'réputation SNPedia')}: ${variant.repute}` : '',
      variant.ambiguous ? t('orientation ambiguous', 'orientation ambiguë') : '',
    ].filter(Boolean).join(' · ');
    const hidden = (hiddenDetails || variant.summary)
      ? `<span class="visually-hidden">${hiddenDetails ? `${escapeHtml(hiddenDetails)}${variant.summary ? ' · ' : ''}` : ''}${variant.summary ? `<span lang="en">${escapeHtml(variant.summary)}</span>` : ''}</span>`
      : '';
    return `<span class="variant-chip ${magnitude >= 3 ? 'high' : magnitude >= 2 ? 'notable' : ''} ${repute === 'bad' ? 'bad' : ''} ${variant.ambiguous ? 'ambiguous' : ''}">
      <span class="variant-rsid">${escapeHtml(variant.rsid)}</span>
      <span class="variant-genotype">${escapeHtml(input)}</span>
      ${matched !== input ? `<span class="variant-match">→ ${escapeHtml(matched)}</span>` : ''}
      <span class="variant-mag">${escapeHtml(magnitude)}</span>
      ${variant.ambiguous ? `<span class="variant-warning" aria-hidden="true">⚠</span>` : ''}
      ${hidden}
    </span>`;
  }

  function geneName(symbol) {
    return reference?.[symbol]?.name || '';
  }

  function renderVariantGroups(genes) {
    const groups = genes.filter(gene => gene.variants.length);
    if (!groups.length) return '';
    return `<div class="gene-variant-groups">${groups.map(gene => {
      const visible = gene.variants.slice(0, 3);
      const extra = gene.variants.length - visible.length;
      return `<div class="gene-variant-group">
        <span class="gene-variant-name">${escapeHtml(gene.symbol)}</span>
        ${visible.map(renderVariant).join('')}
        ${extra > 0 ? `<span class="gene-more">+${extra}</span>` : ''}
      </div>`;
    }).join('')}</div>`;
  }

  function renderGeneGroup(role, genes, includeVariantGroups = true) {
    const hasVariants = genes.some(gene => gene.variants.length);
    return `<div class="metabolism-gene-group ${hasVariants ? 'has-data' : ''}">
      ${role ? `<div class="metabolism-gene-group-head">
        <span class="gene-role">${escapeHtml(role)}</span>
        <span class="gene-count">${genes.length}</span>
      </div>` : ''}
      <div class="gene-symbols">${genes.map(gene => { const name = geneName(gene.symbol); return `<span class="gene-symbol ${gene.variants.length ? 'has-data' : ''}">${escapeHtml(gene.symbol)}${name ? `<span class="visually-hidden" lang="en"> — ${escapeHtml(name)}</span>` : ''}${gene.variants.length ? `<b>${gene.variants.length}</b>` : ''}</span>`; }).join('')}</div>
      ${includeVariantGroups ? renderVariantGroups(genes) : ''}
    </div>`;
  }

  function groupGenesByRole(genes) {
    const roles = new Map();
    for (const gene of genes) {
      if (!roles.has(gene.role)) roles.set(gene.role, []);
      roles.get(gene.role).push(gene);
    }
    return [...roles.entries()].map(([role, group]) => {
      group.sort((a, b) => (b.variants.length > 0) - (a.variants.length > 0) || a.symbol.localeCompare(b.symbol));
      return {role, genes: group, hasVariants: group.some(gene => gene.variants.length > 0)};
    }).sort((a, b) => (b.hasVariants - a.hasVariants) || b.genes.length - a.genes.length || a.role.localeCompare(b.role));
  }

  function renderSignal(entry, report) {
    if (entry.variantCount) {
      const scope = entry.kind === 'medication' && entry.impactGenes > 1
        ? ` · ${entry.impactGenes} ${t('genes', 'gènes')}`
        : '';
      // Ranking explanation as real text (visually hidden), not a title-only
      // tooltip that keyboard and screen-reader users may never reach.
      const rankingNote = t('Ranked by gene impact: SNPedia magnitude, affected genes and evidence strength.', 'Classé par impact génétique : magnitude SNPedia, gènes touchés et force des données.');
      return `<div class="metabolism-signal has-data"><strong>${entry.variantCount}</strong><span>${t(entry.variantCount === 1 ? 'variant' : 'variants', entry.variantCount === 1 ? 'variant' : 'variants')}${scope}</span><span class="visually-hidden">${escapeHtml(rankingNote)}</span></div>`;
    }
    return `<div class="metabolism-signal"><span>${report ? t('No matching variant', 'Aucun variant correspondant') : t('Reference only', 'Données de référence')}</span></div>`;
  }

  function renderSources(keys) {
    const links = [...keys].map(key => {
      const source = catalog.sources[key];
      if (!source) return '';
      return `<a href="${escapeHtml(helixSafeHref(source.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(sourceLabel(key))} ↗</a>`;
    }).filter(Boolean);
    if (!links.length) return '';
    return `<footer class="metabolism-card-foot"><span class="metabolism-foot-label">${t('Sources', 'Sources')}</span><div>${links.join('')}</div></footer>`;
  }

  // The card-level line points to one SNPedia genotype entry, and only when that
  // entry names this substance (catalog label, alias or brand). A neutral gene
  // note stays in the per-gene detail instead, so a Plavix note found through a
  // shared CYP2C19 genotype never reads as a claim about another substance.
  function summaryNamesSubstance(card, entry, variant) {
    const summary = normalize(variant.summary || '');
    if (!summary) return false;
    const names = new Set([card.key, entry?.name]);
    for (const alias of card.aliases) names.add(alias);
    const englishLabel = catalog?.en?.substances?.[normalize(card.key)];
    if (englishLabel) names.add(englishLabel);
    const words = [...names].flatMap(name => String(name || '').replace(/\([^)]*\)/g, ' ').split(/\s+/));
    return words.map(normalize).filter(word => word.length >= 3)
      .some(word => summary.includes(word));
  }

  function cardSummary(card, entry) {
    return [...card.variants]
      .filter(variant => summaryNamesSubstance(card, entry, variant))
      .sort((a, b) => (Number(b.magnitude) || 0) - (Number(a.magnitude) || 0) || a.rsid.localeCompare(b.rsid))[0] || null;
  }

  function substancePlain(key) {
    const plain = catalog?.plain?.[key];
    if (!plain) return '';
    return plain[english() ? 'en' : 'fr'] || plain.en || '';
  }

  // The at-a-glance note on a medicine card only appears when the SNPedia entry
  // names this medicine (ingredient or brand). Neutral gene notes stay in the
  // per-gene "How your genes may affect this medicine" section below.
  function medicineNote(item, userData) {
    if (!item.hasVariants) return null;
    const names = new Set([item.name]);
    for (const ingredient of item.entry.ingredients) {
      names.add(ingredient.en);
      names.add(ingredient.fr);
    }
    for (const alias of item.entry.aliases) names.add(alias);
    const words = [...names]
      .flatMap(name => String(name || '').replace(/\([^)]*\)/g, ' ').split(/\s+/))
      .map(normalize)
      .filter(word => word.length >= 3);
    if (!words.length) return null;
    return uniqueVariants(item.entry.genes, userData)
      .filter(variant => variant.summary)
      .sort((a, b) => (Number(b.magnitude) || 0) - (Number(a.magnitude) || 0) || a.rsid.localeCompare(b.rsid))
      .find(variant => words.some(word => normalize(variant.summary).includes(word))) || null;
  }

  // Shape one variant for the shared SNPedia note, filling in the gene symbol
  // when the finding did not carry one.
  function notePayload(variant, genes) {
    if (!variant) return null;
    let gene = variant.gene || '';
    if (!gene) {
      const match = [...genes].find(candidate => (candidate.variants || []).some(item => item.rsid === variant.rsid));
      gene = match?.symbol || '';
    }
    return {rsid: variant.rsid, gene, summary: variant.summary, magnitude: variant.magnitude, repute: variant.repute, ambiguous: variant.ambiguous};
  }

  function medicationPlain(entry, userData) {
    const language = english() ? 'en' : 'fr';
    let claim = null;
    let claimGene = '';
    // Prefer the top gene the user actually matched (same ordering as the
    // per-gene impact section below) over a generic type-priority claim.
    // Card rendering always passes its already-collected userData, so this
    // is a single matching pass with no silent re-derivation from the profile.
    const matchedData = userData || null;
    if (matchedData) {
      const matched = explainedGenes(entry, matchedData);
      const top = matched.find(gene => gene.textClaim?.[language]) || matched[0];
      if (top?.textClaim?.[language]) {
        claim = top.textClaim;
        claimGene = top.symbol;
      }
    }
    if (!claim) {
      claim = claimOrder
        .flatMap(type => entry.claims.filter(item => item.type === type && item[language]))
        .sort((a, b) => claimOrder.indexOf(a.type) - claimOrder.indexOf(b.type))[0] || null;
    }
    if (claim) {
      const owner = !claimGene && entry.ingredients.length > 1
        ? entry.ingredients.find(ingredient => ingredient.claims.includes(claim))
        : null;
      const prefix = claimGene || (owner ? owner[language] : '');
      return prefix ? `${prefix}: ${claim[language]}` : claim[language];
    }
    return t(
      'The local catalog links this medicine to the genes below. Those are catalog associations, not a prediction of how the medicine will work for you.',
      'Le catalogue local associe ce médicament aux gènes ci-dessous. Ce sont des associations du catalogue, pas une prédiction de l’effet du médicament sur toi.'
    );
  }

  function renderCard(card, userData, entry) {
    const types = categoryOrder.filter(type => card.types.has(type));
    const purpose = card.types.has('medicament') ? substancePurpose(card.key) : null;
    const purposeText = purpose ? purpose[english() ? 'en' : 'fr'] : '';
    const typeMarkup = types.map(type => `<span class="metabolism-tag ${escapeHtml(type)}">${escapeHtml(categoryLabel(type))}</span>`).join('');
    const evidence = evidenceOrder.filter(key => card.evidence.has(key));
    const evidenceMarkup = evidence.map(key => `<span class="evidence-badge evidence-${escapeHtml(key)}">${escapeHtml(evidenceLabel(key))}</span>`).join('');
    const genes = [...card.genes].sort((a, b) => (b.variants.length > 0) - (a.variants.length > 0)
      || a.symbol.localeCompare(b.symbol));
    const groups = groupGenesByRole(genes);
    const geneOfVariant = new Map();
    for (const gene of genes) {
      for (const variant of gene.variants) {
        if (!geneOfVariant.has(variant.rsid)) geneOfVariant.set(variant.rsid, gene.symbol);
      }
    }
    const topVariant = cardSummary(card, entry);
    const topGeneSymbol = topVariant ? geneOfVariant.get(topVariant.rsid) : '';
    const summaryScope = t(
      'SNPedia genotype annotation for this variant. It describes the variant, not this substance or a dose.',
      'Annotation génotypique SNPedia pour ce variant. Elle décrit le variant, pas cette substance ni une dose.'
    );
    const note = topVariant ? {...topVariant, gene: topGeneSymbol || topVariant.gene, ambiguous: topVariant.ambiguous} : null;
    const matchedVariantGroups = renderVariantGroups(genes);
    return `<article class="metabolism-card ${entry.hasVariants ? 'has-personal-data' : ''}">
      <header class="metabolism-card-head">
        <span class="metabolism-mark ${escapeHtml(types[0] || '')}" aria-hidden="true">${escapeHtml(entry.name.slice(0, 1).toUpperCase())}</span>
        <div class="metabolism-identity">
          <h3>${escapeHtml(entry.name)}</h3>
          ${purposeText ? `<p class="metabolism-purpose">${escapeHtml(purposeText)}</p>` : ''}
          <div class="metabolism-tags">${typeMarkup}</div>
        </div>
        ${renderSignal(entry, userData.report)}
      </header>
      ${helixSnpediaNote(note, 'metabolism-snpedia', summaryScope)}
      ${matchedVariantGroups ? `<div class="metabolism-genes metabolism-snpedia-variants">${matchedVariantGroups}</div>` : ''}
      ${helixPlainWords(substancePlain(card.key), 'metabolism-plain')}
      <details class="metabolism-details" data-details-key="substance:${escapeHtml(card.key)}">
        <summary class="metabolism-substance-summary">${t('Catalog genes, evidence & sources', 'Gènes du catalogue, données et sources')}</summary>
        <div class="metabolism-details-body">
          ${card.aliases?.size ? `<p class="metabolism-aliases"><b>${t('Also listed as', 'Également référencé sous')}</b> ${escapeHtml([...card.aliases].join(', '))}</p>` : ''}
          ${evidenceMarkup ? `<div class="metabolism-evidence">${evidenceMarkup}</div>` : ''}
          <div class="metabolism-genes">${groups.map(group => renderGeneGroup(roleLabel(group.role), group.genes, false)).join('')}</div>
          ${renderSources(card.sources)}
        </div>
      </details>
    </article>`;
  }

  function renderMedication(item, userData, legacyCards) {
    const entry = item.entry;
    const language = english() ? 'en' : 'fr';
    const ranks = Object.entries(entry.markets).map(([code, rank]) => {
      const source = medications.markets[code];
      const units = source.unit === 'boxes' ? t('boxes', 'boîtes') : t('fills', 'délivrances');
      const country = code === 'FR' ? t('France', 'France') : t('United States', 'États-Unis');
      // Flag assets exist only for FR/US (assets/flags/fr.svg, us.svg, served
      // via COUNTRY_FLAG_PATTERN); guard so an unknown market code can never
      // produce a broken image. Decorative: the country name is the text.
      const flag = (code === 'FR' || code === 'US')
        ? `<img class="metabolism-rank-flag" src="assets/flags/${escapeHtml(code.toLowerCase())}.svg" alt="" aria-hidden="true" focusable="false"> `
        : '';
      const year = source.year ? ` · ${escapeHtml(source.year)}` : '';
      return `<a href="${escapeHtml(helixSafeHref(source.source))}" target="_blank" rel="noopener noreferrer"><span>${flag}${escapeHtml(country)} <b>#${escapeHtml(rank.rank)}</b></span><span>${escapeHtml(compactCount(rank.count))} ${escapeHtml(units)}${year}</span></a>`;
    });
    const evidence = claimOrder.filter(type => entry.claims.some(claim => claim.type === type))
      .map(type => `<span class="evidence-badge claim-${escapeHtml(type)}">${escapeHtml(medicationEvidenceLabel(type))}</span>`).join('');
    const purpose = [...new Set(entry.ingredients
      .map(ingredient => ingredient.purpose?.[language])
      .filter(Boolean))].join(' · ');
    const ingredientDetails = entry.ingredients.map(ingredient => {
      // Order claims by type (metabolism, transport, guideline, regulator,
      // research); unknown types sort last. Text itself is never altered.
      const claimOrderOf = type => {
        const order = claimOrder.indexOf(type);
        return order === -1 ? claimOrder.length : order;
      };
      const sortedClaims = [...ingredient.claims].sort((a, b) => claimOrderOf(a.type) - claimOrderOf(b.type));
      const claims = sortedClaims.map(claim => {
        const text = claim[language] || t('See the linked source for the association and its scope.', 'La source précise l’association et sa portée.');
        const route = medicationRoute(claim.route);
        const meta = [
          claim.gene ? `<b>${escapeHtml(claim.gene)}</b>` : '',
          claim.level ? `<span class="claim-level">CPIC ${escapeHtml(claim.level)}</span>` : '',
          // pathway is a single non-bilingual snapshot string; show it as-is
          // (lang="en", escaped) rather than inventing a translation.
          claim.pathway ? `<span lang="en">${escapeHtml(claim.pathway)}</span>` : '',
          claim.fromLabel ? `<span class="evidence-badge claim-metabolism">${escapeHtml(t('From product label', 'Issu de la notice'))}</span>` : '',
          route ? `<span>${t('Label route', 'Voie indiquée sur la notice')} · ${escapeHtml(route)}</span>` : '',
          `<a href="${escapeHtml(helixSafeHref(claim.source))}" target="_blank" rel="noopener noreferrer">${t('Source', 'Source')} ↗</a>`,
        ].filter(Boolean).join('');
        return `<li>
          <span class="evidence-badge claim-${escapeHtml(claim.type)}">${escapeHtml(medicationEvidenceLabel(claim.type))}</span>
          <p class="claim-text">${escapeHtml(text)}</p>
          <div class="claim-meta">${meta}</div>
        </li>`;
      });
      if (!ingredient.claims.some(claim => claim.type === 'metabolism')) {
        claims.unshift(`<li class="claim-missing">${t('Metabolism and elimination details are missing from this catalog.', 'Ce catalogue ne renseigne pas encore le métabolisme ni l’élimination.')}</li>`);
      }
      if (!ingredient.claims.some(claim => claim.gene)) {
        claims.push(`<li class="claim-missing">${t('Gene associations are missing from this catalog.', 'Ce catalogue ne renseigne pas encore les associations génétiques.')}</li>`);
      }
      if (ingredient.label) {
        const labelDate = ingredient.label.date ? ` – ${escapeHtml(ingredient.label.date)}` : '';
        claims.push(`<li class="claim-source"><a href="${escapeHtml(helixSafeHref(ingredient.label.source))}" target="_blank" rel="noopener noreferrer">${t('Product label (DailyMed)', 'Notice du produit (DailyMed)')} ↗</a>${labelDate}</li>`);
      }
      if (ingredient.monograph) {
        claims.push(`<li class="claim-source"><a href="${escapeHtml(helixSafeHref(ingredient.monograph.source))}" target="_blank" rel="noopener noreferrer">${t('French product information (BDPM)', 'Résumé des caractéristiques (BDPM)')} ↗</a></li>`);
      }
      return `${entry.ingredients.length > 1 ? `<h4>${escapeHtml(ingredient[language])}</h4>` : ''}
        <ul class="medication-claims">${claims.join('')}</ul>`;
    });
    const geneObjects = [...entry.genes]
      .sort((a, b) => (userData.byGene.has(b) - userData.byGene.has(a)) || a.localeCompare(b))
      .map(symbol => ({symbol, role: '', variants: userData.byGene.get(symbol) || []}));
    const impact = renderGeneImpact(entry, userData);
    const otherGenes = impact ? geneObjects.filter(gene => !gene.variants.length) : geneObjects;
    const legacyCard = entry.legacy ? legacyCards.get(entry.legacy.key) : undefined;
    const note = notePayload(medicineNote(item, userData), geneObjects);
    const noteScope = t(
      'SNPedia genotype annotation for this variant. It describes the variant, not this medicine or a dose.',
      'Annotation génotypique SNPedia pour ce variant. Elle décrit le variant, pas ce médicament ni une dose.'
    );
    return `<article class="metabolism-card ${item.hasVariants ? 'has-personal-data' : ''}">
      <header class="metabolism-card-head">
        <span class="metabolism-mark medicament" aria-hidden="true">${escapeHtml(item.name.slice(0, 1).toUpperCase())}</span>
        <div class="metabolism-identity">
          <h3>${escapeHtml(item.name)}</h3>
          ${purpose ? `<p class="metabolism-purpose">${escapeHtml(purpose)}</p>` : ''}
          <div class="metabolism-tags">
            <span class="metabolism-tag medicament">${t('Medicine', 'Médicament')}</span>
            ${entry.otc ? `<span class="metabolism-tag otc">${t('OTC', 'Sans ordonnance')}</span>` : ''}
          </div>
        </div>
        ${renderSignal(item, userData.report)}
      </header>
      ${helixSnpediaNote(note, 'metabolism-snpedia', noteScope)}
      ${helixPlainWords(medicationPlain(entry, userData), 'metabolism-plain')}
      ${impact}
      <details class="metabolism-details" data-details-key="${escapeHtml(item.key)}">
        <summary>${t('Pathways, genes & evidence', 'Voies, gènes et données')}</summary>
        <div class="metabolism-details-body">
          ${ranks.length ? `<p class="metabolism-ranks">${ranks.join('')}</p>` : ''}
          ${evidence ? `<div class="metabolism-evidence">${evidence}</div>` : ''}
          ${otherGenes.length ? `<div class="metabolism-genes">${renderGeneGroup(impact ? t('Other catalog genes', 'Autres gènes du catalogue') : '', otherGenes)}</div>` : ''}
          ${ingredientDetails.join('')}
          ${entry.aliases.length ? `<p class="metabolism-aliases"><b>${t('Also listed as', 'Également référencé sous')}</b> ${escapeHtml(entry.aliases.join(', '))}</p>` : ''}
          ${legacyCard ? `<details class="metabolism-legacy" data-details-key="${escapeHtml(`legacy:${item.key}`)}"><summary>${t('Earlier research sources', 'Sources du catalogue initial')}</summary><div class="metabolism-legacy-body">${renderCard(legacyCard, userData, {name: substanceLabel(legacyCard.key), hasVariants: legacyCard.variants.length > 0, variantCount: legacyCard.variants.length})}</div></details>` : ''}
        </div>
      </details>
    </article>`;
  }

  function renderProfile(userData, withVariants) {
    if (!userData.report) {
      return `<section class="metabolism-hero metabolism-hero-empty">
        <div><div class="eyebrow">${t('PERSONAL VIEW', 'VUE PERSONNELLE')}</div>
        <h2>${t('Make this page personal', 'Personnalise cette page')}</h2>
        <p>${t('Import and analyze a DNA file to see which SNPedia-annotated variants in these genes are present in your own profile.', 'Importe et analyse un fichier ADN pour voir quels variants annotés par SNPedia de ces gènes sont présents dans ton profil.')}</p></div>
        <button class="metabolism-hero-action" id="metabolismUpload" type="button">${t('Open DNA file', 'Ouvrir un fichier ADN')}</button>
      </section>`;
    }
    const datasetName = userData.report.dataset?.name || t('Your profile', 'Ton profil');
    return `<section class="metabolism-hero">
      <div class="metabolism-hero-top">
        <div><div class="eyebrow">${t('YOUR PROFILE', 'TON PROFIL')}</div>
        <h2>${escapeHtml(datasetName)}</h2>
        <p>${t('SNPedia annotations found in your imported file', 'Annotations SNPedia trouvées dans ton fichier importé')}</p></div>
        <div class="metabolism-hero-actions">
          ${userData.variantCount ? `<button class="metabolism-hero-action" id="metabolismFilterMine" type="button">${onlyMine.checked ? t('Show all substances', 'Tout afficher') : t('Show my variants', 'Voir mes variants')}</button>` : ''}
          <span class="personalized-badge">${t('PERSONALIZED', 'PERSONNALISÉ')}</span>
        </div>
      </div>
      <div class="metabolism-hero-stats">
        <div><strong>${userData.geneCount}<small>/${relatedGenes.size}</small></strong><span>${t('genes with variants', 'gènes avec variants')}</span></div>
        <div><strong>${userData.variantCount}</strong><span>${t('variants in these genes', 'variants dans ces gènes')}</span></div>
        <div><strong>${withVariants}</strong><span>${t('substances & medicines with variants', 'substances et médicaments avec variants')}</span></div>
        <div><strong>${userData.maxMagnitude ? userData.maxMagnitude.toFixed(1) : '—'}</strong><span>${t('highest SNPedia magnitude', 'magnitude SNPedia la plus élevée')}</span></div>
      </div>
      <p class="metabolism-hero-note">${t('These are SNPedia research annotations for variants present in your file, not a prediction of your enzyme activity or medical advice.', 'Ce sont des annotations de recherche SNPedia pour les variants présents dans ton fichier, pas une prédiction de l’activité de tes enzymes ni un avis médical.')}</p>
    </section>`;
  }

  function countTabs(entries, advancedActive, advancedMatches) {
    // All three tabs count from the same filtered base (search + only-mine,
    // plus advanced medicine filters when active), so the numbers can never
    // exceed the status line or disagree with each other.
    const meds = advancedActive ? entries.filter(advancedMatches) : entries;
    const counts = {all: meds.length, medicament: 0, psychoactif: 0};
    for (const entry of meds) {
      if (entry.types.has('medicament')) counts.medicament += 1;
      if (entry.types.has('psychoactif')) counts.psychoactif += 1;
    }
    return counts;
  }

  function renderTabs(counts) {
    const hadFocus = tabs.contains(document.activeElement);
    tabs.innerHTML = categoryTabs.map(tab => {
      const active = category === tab.key;
      const title = tab.key === 'all'
        ? t('All catalog entries', 'Toutes les entrées du catalogue')
        : categoryLabel(tab.key);
      return `<button type="button" class="metabolism-tab${active ? ' active' : ''}" data-category="${escapeHtml(tab.key)}" aria-pressed="${active}" title="${escapeHtml(title)}">
        <span>${escapeHtml(tab.label())}</span><b>${Number(counts[tab.key]) || 0}</b>
      </button>`;
    }).join('');
    if (hadFocus) tabs.querySelector('.metabolism-tab.active')?.focus();
  }

  function typeRank(entry) {
    if (entry.types.has('psychoactif')) return 0;
    return 1;
  }

  function sortEntries(entries) {
    const byName = (a, b) => a.name.localeCompare(b.name, english() ? 'en' : 'fr', {sensitivity: 'base'});
    const byImpact = (a, b) => (b.impactScore - a.impactScore)
      || (b.impactGenes - a.impactGenes)
      || (b.variantCount - a.variantCount)
      || (b.maxMagnitude - a.maxMagnitude);
    if (sort.value === 'name') {
      entries.sort(byName);
      return;
    }
    if (sort.value === 'usage') {
      entries.sort((a, b) => a.bestRank - b.bestRank || byName(a, b));
      return;
    }
    if (sort.value === 'impact') {
      entries.sort((a, b) => (b.hasVariants - a.hasVariants) || (b.alteredGenes - a.alteredGenes)
        || byImpact(a, b) || (a.bestRank - b.bestRank) || byName(a, b));
      return;
    }
    entries.sort((a, b) => (b.hasVariants - a.hasVariants) || (b.alteredGenes - a.alteredGenes)
      || byImpact(a, b) || (typeRank(a) - typeRank(b)) || byName(a, b));
  }

  function renderMetabolism() {
    if (!catalog) return;
    const state = profileState();
    const userData = collectUserData(state.findings);
    userData.report = state.report;
    const hasCatalogVariants = Boolean(userData.report && userData.variantCount);
    if (!hasCatalogVariants) onlyMine.checked = false;
    onlyMine.disabled = !hasCatalogVariants;

    const {entries, legacyCards} = buildEntries(userData);
    const query = normalize(search.value).trim().split(/\s+/).filter(Boolean);
    const advancedActive = Boolean(market.value || evidenceFilter.value);
    const matchesAdvanced = entry => {
      if (entry.kind !== 'medication') return false;
      if (market.value && !entry.entry.markets[market.value]) return false;
      if (evidenceFilter.value && !entry.entry.claims.some(claim => claim.type === evidenceFilter.value)) return false;
      return true;
    };
    if (advancedActive && category !== 'all' && category !== 'medicament') category = 'medicament';

    const base = entries.filter(entry =>
      (!onlyMine.checked || entry.hasVariants)
      && query.every(term => entry.searchText.includes(term))
    );
    const medicineBase = advancedActive ? base.filter(matchesAdvanced) : base;
    const filtered = medicineBase.filter(entry => category === 'all' || entry.types.has(category));
    sortEntries(filtered);

    renderTabs(countTabs(base, advancedActive, matchesAdvanced));
    const withVariants = entries.filter(entry => entry.hasVariants).length;
    profileBox.innerHTML = renderProfile(userData, withVariants);

    const displayedPages = Math.ceil(filtered.length / pageSize);
    page = Math.max(0, Math.min(page, displayedPages - 1));
    pages.hidden = displayedPages <= 1;
    previous.disabled = page === 0;
    next.disabled = page + 1 >= displayedPages;
    pageNumber.textContent = t(`Page ${page + 1} of ${displayedPages}`, `Page ${page + 1} sur ${displayedPages}`);

    const last = Math.min((page + 1) * pageSize, filtered.length);
    const first = filtered.length ? page * pageSize + 1 : 0;
    status.textContent = filtered.length
      ? t(`Showing ${first}–${last} of ${filtered.length}`, `Affichage de ${first}–${last} sur ${filtered.length}`)
      : t('No entries match these filters.', 'Aucune entrée ne correspond à ces filtres.');

    const coverage = medications.coverage;
    const medicineCategory = category === 'all' || category === 'medicament';
    advanced.hidden = !medicineCategory;
    coverageBox.hidden = !coverage || !medicineCategory;
    if (coverage) {
      const counters = t(
        `Of ${coverage.rankedIngredients} active ingredients in the two rankings, ${coverage.rankedWithMetabolism} have a metabolism or elimination entry, ${coverage.rankedWithGeneEvidence} have gene evidence, and ${coverage.rankedWithProductReference} have a linked product label. The U.S. ranking uses weighted fills with an identified medication.`,
        `Sur ${coverage.rankedIngredients} principes actifs dans les deux classements, ${coverage.rankedWithMetabolism} disposent de données sur le métabolisme ou l’élimination, ${coverage.rankedWithGeneEvidence} de données génétiques et ${coverage.rankedWithProductReference} d’un lien vers une notice ou un résumé des caractéristiques. Le classement américain utilise les délivrances pondérées de médicaments identifiés.`,
      );
      // Provenance from existing snapshot fields only (version + source
      // identifiers), plain text via textContent — no fabricated links.
      const provenanceParts = [];
      if (medications.version !== undefined && medications.version !== null && medications.version !== '') {
        provenanceParts.push(t(`Catalog snapshot version ${medications.version}`, `Version du catalogue ${medications.version}`));
      }
      const sourceNames = Object.values(medications.sources || {}).filter(Boolean);
      if (sourceNames.length) {
        provenanceParts.push(t(`built from: ${sourceNames.join(', ')}`, `généré à partir de : ${sourceNames.join(', ')}`));
      }
      coverageInfo.textContent = provenanceParts.length
        ? `${counters} ${provenanceParts.join(' · ')}.`
        : counters;
    }

    const activeCount = Number(Boolean(market.value)) + Number(Boolean(evidenceFilter.value));
    advancedCount.hidden = !activeCount;
    advancedCount.textContent = activeCount ? String(activeCount) : '';
    resetFilters.hidden = !(activeCount || query.length || onlyMine.checked || category !== 'all' || sort.value !== 'relevance');

    syncOpenDetails(results);
    results.innerHTML = filtered.length
      ? filtered.slice(page * pageSize, last).map(entry => entry.kind === 'medication'
        ? renderMedication(entry, userData, legacyCards)
        : renderCard(entry.card, userData, entry)).join('')
      : `<div class="metabolism-empty"><strong>${t('No entries match these filters.', 'Aucune entrée ne correspond à ces filtres.')}</strong>
         <p>${userData.report ? t('Try another category, clear the search, or turn off “Only my variants”.', 'Essaie une autre catégorie, efface la recherche ou désactive « Seulement mes variants ».') : t('Clear the search or choose another category.', 'Efface la recherche ou choisis une autre catégorie.')}</p></div>`;
    restoreOpenDetails(results);
  }

  let loadPromise = null;
  function loadMetabolism() {
    if (catalog) return Promise.resolve();
    if (loadPromise) return loadPromise;
    loading = true;
    retry.hidden = true;
    status.textContent = t('Loading local catalog…', 'Chargement du catalogue local…');
    loadPromise = (async () => {
      try {
        const responses = await Promise.all([fetch('./data/metabolism.json'), fetch('./data/medications.json')]);
        if (responses.some(response => !response.ok)) throw new Error('Catalog request failed');
        const [data, medicationData] = await Promise.all(responses.map(response => response.json()));
        reference = await geneReference;
        catalog = data;
        medications = medicationData;
        buildIndex();
        buildMedicationIndex();
        renderMetabolism();
      } catch {
        catalog = undefined;
        profileBox.replaceChildren();
        results.replaceChildren();
        status.textContent = t('The local catalog is temporarily unavailable.', 'Le catalogue local est momentanément indisponible.');
        retry.hidden = false;
      } finally {
        loading = false;
        loadPromise = null;
      }
    })();
    return loadPromise;
  }

  // Compact recap consumed by the Summary tab. The same gene-level matching as
  // the full view, so the two tabs never disagree about what matched.
  function summaryData() {
    if (!catalog) return null;
    const state = profileState();
    const userData = collectUserData(state.findings);
    userData.report = state.report;
    const {entries} = buildEntries(userData);
    const withVariants = entries
      .filter(entry => entry.hasVariants)
      .sort((a, b) => (b.alteredGenes - a.alteredGenes) || (b.impactScore - a.impactScore)
        || (b.variantCount - a.variantCount) || (b.maxMagnitude - a.maxMagnitude));
    let note = null;
    let noteEntryName = null;
    for (const entry of withVariants.slice(0, 12)) {
      const genes = entry.kind === 'substance'
        ? entry.card.genes
        : entry.entry.genes.map(symbol => ({symbol, variants: userData.byGene.get(symbol) || []}));
      const variant = entry.kind === 'substance'
        ? cardSummary(entry.card, entry)
        : medicineNote(entry, userData);
      note = notePayload(variant, genes);
      if (note) {
        // Keep the name of the entry this note was gated on, so the Summary
        // card can attribute the quote instead of showing it unattributed.
        noteEntryName = entry.name;
        break;
      }
    }
    return {
      hasProfile: Boolean(state.report),
      total: entries.length,
      withVariants: withVariants.length,
      geneCount: userData.geneCount,
      relatedGeneCount: relatedGenes.size,
      variantCount: userData.variantCount,
      maxMagnitude: userData.maxMagnitude,
      note,
      noteEntryName,
      top: withVariants.slice(0, 3).map(entry => ({
        name: entry.name,
        kind: entry.kind,
        types: [...entry.types],
        variantCount: entry.variantCount,
        maxMagnitude: entry.maxMagnitude,
        alteredGenes: entry.alteredGenes,
      })),
    };
  }

  window.helixMetabolismSummary = async () => {
    await loadMetabolism();
    return summaryData();
  };

  function syncView() {
    if (window.helixActiveView !== 'metabolism') return;
    if (!catalog) loadMetabolism();
    else renderMetabolism();
  }

  function resetPage() {
    page = 0;
    renderMetabolism();
  }

  search.addEventListener('input', resetPage);
  sort.addEventListener('change', resetPage);
  tabs.addEventListener('click', event => {
    const button = event.target.closest('.metabolism-tab[data-category]');
    if (!button) return;
    category = button.dataset.category;
    if (category !== 'all' && category !== 'medicament') {
      market.value = '';
      evidenceFilter.value = '';
    }
    resetPage();
  });
  onlyMine.addEventListener('change', resetPage);
  [market, evidenceFilter].forEach(control => control.addEventListener('change', () => {
    if (control.value) category = 'medicament';
    resetPage();
  }));
  resetFilters.addEventListener('click', () => {
    search.value = '';
    sort.value = 'relevance';
    onlyMine.checked = false;
    market.value = '';
    evidenceFilter.value = '';
    category = 'all';
    resetPage();
    search.focus();
  });
  previous.addEventListener('click', () => {
    page -= 1;
    renderMetabolism();
    results.focus({preventScroll: true});
    results.scrollIntoView({block: 'start'});
  });
  next.addEventListener('click', () => {
    page += 1;
    renderMetabolism();
    results.focus({preventScroll: true});
    results.scrollIntoView({block: 'start'});
  });
  retry.addEventListener('click', loadMetabolism);
  profileBox.addEventListener('click', event => {
    if (event.target.closest('#metabolismUpload')) {
      document.querySelector('#fileInput')?.click();
      return;
    }
    if (event.target.closest('#metabolismFilterMine')) {
      onlyMine.checked = !onlyMine.checked;
      resetPage();
      onlyMine.focus();
    }
  });
  document.addEventListener('helix-view-changed', syncView);
  window.addEventListener('helix-profile-updated', () => {
    if (window.helixActiveView === 'metabolism' && catalog) renderMetabolism();
  });
  syncView();
}
