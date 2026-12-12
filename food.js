{
  const view = document.querySelector('#foodView');
  let catalog = null;
  let loading = false;
  let query = '';
  let category = 'all';
  let onlyMine = false;
  let elements = {};

  // Open <details> state survives innerHTML re-renders, keyed by data-details-key.
  const openDetailKeys = new Set();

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

  function language() {
    return window.helixLanguage === 'fr' ? 'fr' : 'en';
  }

  function bi(value) {
    if (!value) return '';
    return value[language()] || value.en || value.fr || '';
  }

  function normalize(value) {
    return String(value ?? '').normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();
  }

  function categoryLabel(key) {
    const entry = catalog?.categories?.find(item => item.key === key);
    return entry ? bi(entry.label) : key;
  }

  function evidenceEntry(key) {
    return catalog?.evidenceLevels?.[key] || null;
  }

  function evidenceLabel(key) {
    const entry = evidenceEntry(key);
    return entry ? bi(entry.label) : key;
  }

  function sourceEntry(key) {
    return catalog?.sources?.[key] || null;
  }

  function profileState() {
    const state = window.getHelixProfile?.() || {};
    return {
      findings: Array.isArray(state.findings) ? state.findings : [],
      report: state.report || null,
    };
  }

  // Findings come from SNPedia pages, whose gene field can differ from the
  // official symbol (for example OR10A2 for the OR6A2 region). Match on both
  // the catalog's declared symbols and the panel rsIDs.
  function collectUserData() {
    const { findings, report } = profileState();
    const byRsid = new Map();
    const byGene = new Map();
    for (const finding of findings) {
      const rsid = String(finding.rsid || '').toLowerCase();
      if (rsid) byRsid.set(rsid, finding);
      const symbols = new Set([
        ...(finding.genes || []).map(gene => gene.symbol),
        ...(finding.gene || '').split(/[,/]/),
      ].map(symbol => String(symbol || '').trim().toUpperCase()).filter(Boolean));
      for (const symbol of symbols) {
        if (!byGene.has(symbol)) byGene.set(symbol, []);
        byGene.get(symbol).push(finding);
      }
    }
    return {findings, byRsid, byGene, report};
  }

  function byMagnitude(a, b) {
    return (Number(b.magnitude) || 0) - (Number(a.magnitude) || 0)
      || String(a.rsid).localeCompare(String(b.rsid));
  }

  function geneVariants(gene, userData) {
    const found = new Map();
    for (const rsid of gene.rsids || []) {
      const finding = userData.byRsid.get(String(rsid).toLowerCase());
      if (finding) found.set(finding.rsid, finding);
    }
    const symbols = (gene.match?.length ? gene.match : [gene.symbol])
      .map(symbol => String(symbol || '').trim().toUpperCase())
      .filter(Boolean);
    for (const symbol of symbols) {
      for (const finding of userData.byGene.get(symbol) || []) found.set(finding.rsid, finding);
    }
    return [...found.values()].sort(byMagnitude);
  }

  function topicState(topic, userData) {
    const genes = topic.genes.map(gene => ({...gene, variants: geneVariants(gene, userData)}));
    const variants = new Map();
    for (const gene of genes) {
      for (const variant of gene.variants) variants.set(variant.rsid, variant);
    }
    const unique = [...variants.values()].sort(byMagnitude);
    return {
      genes,
      variants: unique,
      variantCount: unique.length,
      maxMagnitude: unique.reduce((maximum, variant) => Math.max(maximum, Number(variant.magnitude) || 0), 0),
    };
  }

  // A card-level note must name this topic (title in either language, or one of
  // its gene symbols). Otherwise the annotation belongs to the gene detail only,
  // so a rare-disease note from a shared gene never reads as a food claim.
  function topicNote(topic, state) {
    const words = [topic.title?.en, topic.title?.fr, ...state.genes.map(gene => gene.symbol)]
      .flatMap(text => String(text || '').replace(/\([^)]*\)/g, ' ').split(/\s+/))
      .map(normalize)
      .filter(word => word.length >= 4);
    if (!words.length) return null;
    return state.variants.find(variant => variant.summary
      && words.some(word => normalize(variant.summary).includes(word))) || null;
  }

  function topicSearchText(topic, state) {
    const parts = [
      topic.key,
      bi(topic.title),
      bi(topic.summary),
      bi(topic.plain),
      bi(topic.detail),
      bi(topic.caveat),
      categoryLabel(topic.category),
      evidenceLabel(topic.evidence),
      ...state.genes.flatMap(gene => [gene.symbol, bi(gene.role), bi(gene.note), ...(gene.rsids || [])]),
      ...state.variants.flatMap(variant => [variant.rsid, variant.inputGenotype, variant.genotype, variant.summary, variant.repute]),
    ];
    return normalize(parts.filter(Boolean).join(' '));
  }

  function datasetLabel(report) {
    return report?.dataset?.name || t('Your profile', 'Ton profil');
  }

  function renderVariant(variant) {
    const magnitude = Number(variant.magnitude) || 0;
    const input = variant.inputGenotype || variant.genotype || '';
    const matched = variant.genotype || '';
    // Detail not already visible (rsID/genotypes/magnitude are) goes in
    // sr-only text inside the chip instead of title/aria-label on a span.
    const hiddenDetails = [
      variant.repute ? `${t('SNPedia repute', 'réputation SNPedia')}: ${variant.repute}` : '',
      variant.ambiguous ? t('orientation ambiguous', 'orientation ambiguë') : '',
      t('Magnitude is community interest, not a risk score.', 'La magnitude mesure l’intérêt communautaire, pas un risque.'),
    ].filter(Boolean).join(' · ');
    const hidden = (hiddenDetails || variant.summary)
      ? `<span class="visually-hidden">${hiddenDetails ? `${escapeHtml(hiddenDetails)}${variant.summary ? ' · ' : ''}` : ''}${variant.summary ? `<span lang="en">${escapeHtml(variant.summary)}</span>` : ''}</span>`
      : '';
    const classes = [
      'food-variant',
      magnitude >= 3 ? 'high' : magnitude >= 2 ? 'notable' : '',
      (variant.repute || '').toLowerCase() === 'bad' ? 'bad' : '',
      variant.ambiguous ? 'ambiguous' : '',
    ].filter(Boolean).join(' ');
    return `<span class="${classes}">
      <span class="food-variant-rsid">${escapeHtml(variant.rsid)}</span>
      <b class="food-variant-genotype">${escapeHtml(input)}</b>
      ${matched && matched !== input ? `<em class="food-variant-match">→ ${escapeHtml(matched)}</em>` : ''}
      <span class="food-variant-mag">${escapeHtml(magnitude)}</span>
      ${variant.ambiguous ? '<span class="food-variant-warning" aria-hidden="true">⚠</span>' : ''}
      ${hidden}
    </span>`;
  }

  function renderVariantList(variants) {
    if (!variants.length) return '';
    const visible = variants.slice(0, 4);
    const extra = variants.length - visible.length;
    return `<div class="food-variants">${visible.map(renderVariant).join('')}${extra > 0 ? `<span class="food-more">+${extra}</span>` : ''}</div>`;
  }

  function renderGene(gene, report) {
    const count = gene.variants.length;
    return `<li class="food-gene${count ? ' has-data' : ''}">
      <div class="food-gene-head">
        <b class="food-gene-symbol">${escapeHtml(gene.symbol)}</b>
        <span class="food-gene-role">${escapeHtml(bi(gene.role))}</span>
        ${count
          ? `<span class="food-gene-count">${count} ${t(count === 1 ? 'variant' : 'variants', count === 1 ? 'variant' : 'variants')}</span>`
          : report
            ? `<span class="food-gene-none">${t('No annotated variant', 'Aucun variant annoté')}${bi(catalog?.notes?.missing) ? `<span class="visually-hidden"> — ${escapeHtml(bi(catalog?.notes?.missing))}</span>` : ''}</span>`
            : ''}
      </div>
      ${renderVariantList(gene.variants)}
      <p class="food-gene-note">${escapeHtml(bi(gene.note))}</p>
    </li>`;
  }

  function renderSources(topic) {
    const links = (topic.sources || []).map(key => {
      const source = sourceEntry(key);
      if (!source) return '';
      return `<a href="${escapeHtml(helixSafeHref(source.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(bi(source.name))} ↗</a>`;
    }).filter(Boolean);
    if (!links.length) return '';
    return `<footer class="food-sources"><span class="food-sources-label">${t('Sources', 'Sources')}</span><div>${links.join('')}</div></footer>`;
  }

  function renderSignal(state, report) {
    if (state.variantCount) {
      return `<div class="food-signal has-data" title="${escapeHtml(t('Number of SNPedia-annotated variants in this topic found in your analyzed file.', 'Nombre de variants annotés par SNPedia de ce thème trouvés dans ton fichier analysé.'))}">
        <strong>${state.variantCount}</strong>
        <span>${t(state.variantCount === 1 ? 'variant' : 'variants', state.variantCount === 1 ? 'variant' : 'variants')}</span>
      </div>`;
    }
    return `<div class="food-signal"><span>${report ? t('No annotated variant', 'Aucun variant annoté') : t('Reference only', 'Données de référence')}</span></div>`;
  }

  function renderTopic(topic, state, report) {
    const evidence = evidenceEntry(topic.evidence);
    const chips = state.genes.map(gene => `<span class="food-gene-chip${gene.variants.length ? ' has-data' : ''}">${escapeHtml(gene.symbol)}${gene.variants.length ? `<b>${gene.variants.length}</b>` : ''}${bi(gene.role) ? `<span class="visually-hidden"> — ${escapeHtml(bi(gene.role))}</span>` : ''}</span>`).join('');
    const missingNote = report && !state.variantCount
      ? `<p class="food-missing">${escapeHtml(bi(catalog?.notes?.missing))}</p>`
      : '';
    const related = topic.related
      ? `<a class="food-related" href="${escapeHtml(helixSafeHref(topic.related.href))}">${escapeHtml(bi(topic.related.label))} →</a>`
      : '';
    const leadVariant = topicNote(topic, state);
    const noteGene = leadVariant && !leadVariant.gene
      ? state.genes.find(gene => gene.variants.some(variant => variant.rsid === leadVariant.rsid))?.symbol
      : '';
    const note = leadVariant ? {...leadVariant, gene: leadVariant.gene || noteGene || '', ambiguous: leadVariant.ambiguous} : null;
    const noteScope = t(
      'SNPedia genotype annotation for this variant. It describes the variant, not a diet plan, a nutrient target or an allergy test.',
      'Annotation génotypique SNPedia pour ce variant. Elle décrit le variant, pas un régime, un objectif nutritionnel ni un test d’allergie.'
    );
    return `<article class="food-card ${state.variantCount ? 'has-personal-data' : ''}">
      <header class="food-card-head">
        <span class="food-mark ${escapeHtml(topic.category)}" aria-hidden="true">${escapeHtml(bi(topic.title).slice(0, 1).toUpperCase())}</span>
        <div class="food-identity">
          <div class="food-category">${escapeHtml(categoryLabel(topic.category))}</div>
          <h3>${escapeHtml(bi(topic.title))}</h3>
          <div class="food-tags">
            <span class="food-evidence evidence-${escapeHtml(topic.evidence)}" title="${escapeHtml(evidence ? bi(evidence.description) : '')}">${escapeHtml(evidenceLabel(topic.evidence))}</span>
          </div>
        </div>
        ${renderSignal(state, report)}
      </header>
      <p class="food-summary">${escapeHtml(bi(topic.summary))}</p>
      ${topic.plain
        ? `<p class="food-plain"><b>${t('In plain words', 'En termes simples')}</b> ${escapeHtml(bi(topic.plain))}</p>`
        : ''}
      ${helixSnpediaNote(note, 'food-snpedia', noteScope)}
      <div class="food-gene-line">${chips}</div>
      <details class="food-details" data-details-key="${escapeHtml(topic.key)}">
        <summary>${t('What the research says, your genes & sources', 'Ce que dit la recherche, tes gènes et les sources')}</summary>
        <div class="food-details-body">
          <p class="food-detail">${escapeHtml(bi(topic.detail))}</p>
          <h4>${t('Genes in this topic', 'Gènes de ce thème')}</h4>
          <ul class="food-gene-list">${state.genes.map(gene => renderGene(gene, report)).join('')}</ul>
          ${missingNote}
          <p class="food-caveat"><b>${t('What this does not mean', 'Ce que cela ne signifie pas')}</b> ${escapeHtml(bi(topic.caveat))}</p>
          ${related}
          ${renderSources(topic)}
        </div>
      </details>
    </article>`;
  }

  function renderEmptyHero() {
    return `<section class="food-hero food-hero-empty">
      <div>
        <div class="eyebrow">${t('PERSONAL VIEW', 'VUE PERSONNELLE')}</div>
        <h2>${t('Make this page personal', 'Personnalise cette page')}</h2>
        <p>${t('Import and analyze a DNA file to see which SNPedia-annotated variants in these food-related genes appear in your profile. The topic cards work without a file too.', 'Importe et analyse un fichier ADN pour voir quels variants annotés par SNPedia de ces gènes liés à l’alimentation figurent dans ton profil. Les fiches fonctionnent aussi sans fichier.')}</p>
      </div>
      <button class="food-hero-action" id="foodUpload" type="button">${t('Open DNA file', 'Ouvrir un fichier ADN')}</button>
    </section>`;
  }

  function renderHero(userData, states) {
    if (!userData.report) return renderEmptyHero();
    const withVariants = states.filter(item => item.state.variantCount > 0).length;
    const genes = new Set();
    const genesWith = new Set();
    // Cross-topic total counts unique rsIDs, so a variant shared by two
    // topics is never double-counted (topics are disjoint today only).
    const variantIds = new Set();
    let maxMagnitude = 0;
    for (const {topic, state} of states) {
      maxMagnitude = Math.max(maxMagnitude, state.maxMagnitude);
      for (const variant of state.variants) {
        variantIds.add(variant.rsid ? String(variant.rsid).toLowerCase() : variant);
      }
      for (const gene of state.genes) {
        genes.add(gene.symbol);
        if (gene.variants.length) genesWith.add(gene.symbol);
      }
    }
    const variantCount = variantIds.size;
    return `<section class="food-hero">
      <div class="food-hero-top">
        <div>
          <div class="eyebrow">${t('YOUR PROFILE', 'TON PROFIL')}</div>
          <h2>${escapeHtml(datasetLabel(userData.report))}</h2>
          <p>${t('SNPedia annotations found in your imported file', 'Annotations SNPedia trouvées dans ton fichier importé')}</p>
        </div>
        <span class="food-personalized">${t('PERSONALIZED', 'PERSONNALISÉ')}</span>
      </div>
      <div class="food-hero-stats">
        <div><strong>${withVariants}<small>/${states.length}</small></strong><span>${t(withVariants === 1 ? 'topic with variants' : 'topics with variants', withVariants === 1 ? 'thème avec variants' : 'thèmes avec variants')}</span></div>
        <div><strong>${genesWith.size}<small>/${genes.size}</small></strong><span>${t(genesWith.size === 1 ? 'gene with variants' : 'genes with variants', genesWith.size === 1 ? 'gène avec variants' : 'gènes avec variants')}</span></div>
        <div><strong>${variantCount}</strong><span>${t(variantCount === 1 ? 'variant in these genes' : 'variants in these genes', variantCount === 1 ? 'variant dans ces gènes' : 'variants dans ces gènes')}</span></div>
        <div class="${maxMagnitude >= 3 ? 'attention' : ''}"><strong>${maxMagnitude ? maxMagnitude.toFixed(1) : '—'}</strong><span>${t('highest SNPedia magnitude', 'magnitude SNPedia la plus élevée')}</span></div>
      </div>
      <p class="food-hero-note">${t('These are SNPedia research annotations for variants present in your file, not a diet prescription or a prediction of how food affects you.', 'Ce sont des annotations de recherche SNPedia pour les variants présents dans ton fichier, pas une prescription alimentaire ni une prédiction de l’effet des aliments sur toi.')}</p>
    </section>`;
  }

  function renderTabs(states) {
    const hadFocus = elements.tabs?.contains(document.activeElement);
    const counts = {all: 0};
    for (const entry of catalog.categories) counts[entry.key] = 0;
    for (const {topic, state} of states) {
      if (onlyMine && !state.variantCount) continue;
      counts.all += 1;
      counts[topic.category] = (counts[topic.category] || 0) + 1;
    }
    const tabs = [
      {key: 'all', label: t('All', 'Tout')},
      ...catalog.categories.map(entry => ({key: entry.key, label: bi(entry.label)})),
    ];
    elements.tabs.innerHTML = tabs.map(tab => {
      const active = category === tab.key;
      return `<button type="button" class="food-tab${active ? ' active' : ''}" data-category="${escapeHtml(tab.key)}" aria-pressed="${active}" title="${escapeHtml(tab.label)}">
        <span>${escapeHtml(tab.label)}</span><b>${Number(counts[tab.key]) || 0}</b>
      </button>`;
    }).join('');
    if (hadFocus) elements.tabs.querySelector('.food-tab.active')?.focus();
  }

  function renderLegend() {
    const levels = ['strong', 'moderate', 'limited'].map(key => {
      const entry = evidenceEntry(key);
      if (!entry) return '';
      return `<li><span class="food-evidence evidence-${escapeHtml(key)}">${escapeHtml(bi(entry.label))}</span><p>${escapeHtml(bi(entry.description))}</p></li>`;
    }).join('');
    return `<details class="food-legend" data-details-key="legend">
      <summary>${t('How to read the evidence labels', 'Comment lire les niveaux de données')}</summary>
      <div class="food-legend-body">
        <ul>${levels}</ul>
        <p>${escapeHtml(bi(catalog?.notes?.magnitude))}</p>
      </div>
    </details>`;
  }

  function renderEmptyResults(userData) {
    const message = onlyMine
      ? t('No food topic has a SNPedia-annotated variant in this file.', 'Aucun thème alimentaire ne présente de variant annoté par SNPedia dans ce fichier.')
      : t('No topics match these filters.', 'Aucun thème ne correspond à ces filtres.');
    return `<div class="food-empty"><strong>${message}</strong>
      <p>${userData.report
        ? t('Try another category, clear the search, or turn off “Only my variants”.', 'Essaie une autre catégorie, efface la recherche ou désactive « Seulement mes variants ».')
        : t('Clear the search or choose another category.', 'Efface la recherche ou choisis une autre catégorie.')}</p></div>`;
  }

  function renderContent() {
    if (!catalog || !elements.results) return;
    const userData = collectUserData();
    const states = catalog.topics.map(topic => ({topic, state: topicState(topic, userData)}));
    const withVariants = states.filter(item => item.state.variantCount > 0).length;
    const onlyMineAvailable = Boolean(userData.report && withVariants);
    if (!onlyMineAvailable) onlyMine = false;
    elements.onlyMine.disabled = !onlyMineAvailable;
    elements.onlyMine.checked = onlyMine;
    elements.hero.innerHTML = renderHero(userData, states);
    renderTabs(states);

    const terms = normalize(query).trim().split(/\s+/).filter(Boolean);
    const filtered = states.filter(({topic, state}) => {
      if (category !== 'all' && topic.category !== category) return false;
      if (onlyMine && !state.variantCount) return false;
      if (!terms.length) return true;
      const haystack = topicSearchText(topic, state);
      return terms.every(term => haystack.includes(term));
    });
    const order = new Map(catalog.categories.map((entry, index) => [entry.key, index]));
    filtered.sort((a, b) => (order.get(a.topic.category) ?? 99) - (order.get(b.topic.category) ?? 99)
      || (b.state.variantCount > 0) - (a.state.variantCount > 0)
      || bi(a.topic.title).localeCompare(bi(b.topic.title), language(), {sensitivity: 'base'}));

    syncOpenDetails(elements.results);
    elements.results.innerHTML = filtered.length
      ? filtered.map(({topic, state}) => renderTopic(topic, state, userData.report)).join('')
      : renderEmptyResults(userData);
    restoreOpenDetails(elements.results);

    elements.status.textContent = filtered.length
      ? t(`${filtered.length} of ${states.length} topics`,
          `${filtered.length} ${filtered.length === 1 ? 'thème' : 'thèmes'} sur ${states.length}`)
      : t('No topics match these filters.', 'Aucun thème ne correspond à ces filtres.');
    elements.reset.hidden = !(query || category !== 'all' || onlyMine);
  }

  function loadingState() {
    return `<section class="food-card food-loading" role="status">
      <strong>${t('Loading the local food catalog…', 'Chargement du catalogue alimentaire local…')}</strong>
      <p>${t('This file stays on this computer.', 'Ce fichier reste sur cet ordinateur.')}</p>
    </section>`;
  }

  function errorState() {
    return `<section class="food-card food-error" role="status">
      <strong>${t('The local food catalog is temporarily unavailable.', 'Le catalogue alimentaire local est momentanément indisponible.')}</strong>
      <p>${t('Check that data/food.json is present, then try again.', 'Vérifie que data/food.json est présent, puis réessaie.')}</p>
      <button class="food-retry" id="foodRetry" type="button">${t('Retry', 'Réessayer')}</button>
    </section>`;
  }

  function renderShell() {
    if (!view) return;
    const hadSearchFocus = Boolean(elements.search && document.activeElement === elements.search);
    const selection = hadSearchFocus ? [elements.search.selectionStart, elements.search.selectionEnd] : null;
    const intro = catalog
      ? bi(catalog.notes?.intro)
      : loading
        ? t('Loading the local food catalog…', 'Chargement du catalogue alimentaire local…')
        : t('The local food catalog could not be loaded.', 'Le catalogue alimentaire local n’a pas pu être chargé.');
    const body = catalog
      ? `<div id="foodHero" class="food-profile"></div>
        <section class="food-explorer" aria-labelledby="foodExplorerTitle">
          <div class="food-explorer-head">
            <div>
              <div class="eyebrow muted">${t('FOOD CATALOG', 'CATALOGUE ALIMENTAIRE')}</div>
              <h2 id="foodExplorerTitle">${t('Explore food and genes', 'Explorer l’alimentation et les gènes')}</h2>
            </div>
            <p class="food-count" id="foodStatus" role="status" aria-live="polite"></p>
          </div>
          <div class="food-toolbar">
            <label class="food-search" for="foodSearch">
              <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 4 4"/></svg>
              <span class="visually-hidden">${t('Search food topics, genes or rsIDs', 'Rechercher un thème alimentaire, un gène ou un rsID')}</span>
              <input type="search" id="foodSearch" placeholder="${escapeHtml(t('Search a food, nutrient, gene or rsID', 'Rechercher un aliment, un nutriment, un gène ou un rsID'))}" autocomplete="off" value="${escapeHtml(query)}" />
            </label>
            <button class="food-reset" id="foodReset" type="button" hidden>${t('Reset filters', 'Réinitialiser les filtres')}</button>
          </div>
          <div class="food-filterbar">
            <div class="food-tabs" id="foodTabs" role="group" aria-label="${escapeHtml(t('Food categories', 'Catégories alimentaires'))}"></div>
            <label class="food-switch">
              <input type="checkbox" id="foodOnlyMine" />
              <span class="food-switch-track" aria-hidden="true"></span>
              <span class="food-switch-label">${t('Only my variants', 'Seulement mes variants')}</span>
            </label>
          </div>
          ${renderLegend()}
          <div class="food-results" id="foodResults"></div>
          <p class="food-note">${escapeHtml(bi(catalog.notes?.disclaimer))}</p>
          <p class="food-note food-note-sub">${escapeHtml(bi(catalog.notes?.rare))}</p>
        </section>`
      : loading
        ? loadingState()
        : errorState();
    syncOpenDetails(view);
    view.innerHTML = `<header class="food-header">
      <div class="eyebrow">${t('YOUR FOOD', 'TON ALIMENTATION')}</div>
      <h1 id="foodTitle" tabindex="-1">${t('Food & nutrition', 'Alimentation et nutrition')}</h1>
      <p>${escapeHtml(intro)}</p>
    </header>${body}`;
    restoreOpenDetails(view);
    view.lang = language();

    elements = {
      hero: view.querySelector('#foodHero'),
      search: view.querySelector('#foodSearch'),
      tabs: view.querySelector('#foodTabs'),
      onlyMine: view.querySelector('#foodOnlyMine'),
      status: view.querySelector('#foodStatus'),
      results: view.querySelector('#foodResults'),
      reset: view.querySelector('#foodReset'),
    };
    if (hadSearchFocus && elements.search) {
      elements.search.focus();
      if (selection) elements.search.setSelectionRange(selection[0], selection[1]);
    }
  }

  let loadPromise = null;
  function loadCatalog() {
    if (catalog) return Promise.resolve();
    if (loadPromise) return loadPromise;
    loading = true;
    renderShell();
    loadPromise = (async () => {
      try {
        const response = await fetch('./data/food.json');
        if (!response.ok) throw new Error('Catalog request failed');
        const data = await response.json();
        if (!Array.isArray(data.topics) || !Array.isArray(data.categories) || !data.sources) {
          throw new Error('Invalid catalog');
        }
        catalog = data;
        renderShell();
        renderContent();
      } catch {
        catalog = null;
        loading = false;
        renderShell();
      } finally {
        loading = false;
        loadPromise = null;
      }
    })();
    return loadPromise;
  }

  // Compact recap consumed by the Summary tab. It reuses the same gene/rsID
  // matching as the full food view.
  function summaryData() {
    if (!catalog) return null;
    const userData = collectUserData();
    const states = catalog.topics.map(topic => ({topic, state: topicState(topic, userData)}));
    const withVariants = states
      .filter(item => item.state.variantCount > 0)
      .sort((a, b) => (b.state.variantCount - a.state.variantCount)
        || (b.state.maxMagnitude - a.state.maxMagnitude)
        || bi(a.topic.title).localeCompare(bi(b.topic.title), language(), {sensitivity: 'base'}));
    const genes = new Set();
    const genesWith = new Set();
    const variantIds = new Set();
    let maxMagnitude = 0;
    for (const {state} of states) {
      maxMagnitude = Math.max(maxMagnitude, state.maxMagnitude);
      for (const variant of state.variants) {
        variantIds.add(variant.rsid ? String(variant.rsid).toLowerCase() : variant);
      }
      for (const gene of state.genes) {
        genes.add(gene.symbol);
        if (gene.variants.length) genesWith.add(gene.symbol);
      }
    }
    const variantCount = variantIds.size;
    let note = null;
    for (const item of withVariants.slice(0, 12)) {
      const variant = topicNote(item.topic, item.state);
      if (!variant) continue;
      const noteGene = variant.gene
        ? ''
        : item.state.genes.find(gene => gene.variants.some(candidate => candidate.rsid === variant.rsid))?.symbol || '';
      note = {
        rsid: variant.rsid,
        gene: variant.gene || noteGene,
        summary: variant.summary,
        magnitude: variant.magnitude,
        ambiguous: variant.ambiguous,
      };
      break;
    }
    return {
      hasProfile: Boolean(userData.report),
      total: states.length,
      withVariants: withVariants.length,
      genesWith: genesWith.size,
      geneTotal: genes.size,
      variantCount,
      maxMagnitude,
      note,
      top: withVariants.slice(0, 3).map(({topic, state}) => ({
        key: topic.key,
        title: bi(topic.title),
        category: categoryLabel(topic.category),
        evidence: evidenceLabel(topic.evidence),
        evidenceKey: topic.evidence,
        variantCount: state.variantCount,
        maxMagnitude: state.maxMagnitude,
      })),
    };
  }

  window.helixFoodSummary = async () => {
    await loadCatalog();
    return summaryData();
  };

  function syncView() {
    if (window.helixActiveView !== 'food') return;
    if (!catalog) {
      loadCatalog();
      return;
    }
    renderShell();
    renderContent();
  }

  function resetFilters() {
    query = '';
    category = 'all';
    onlyMine = false;
    if (elements.search) elements.search.value = '';
    renderContent();
    elements.search?.focus();
  }

  view?.addEventListener('input', event => {
    if (event.target !== elements.search) return;
    query = event.target.value;
    renderContent();
  });

  view?.addEventListener('change', event => {
    if (event.target !== elements.onlyMine) return;
    onlyMine = event.target.checked;
    renderContent();
  });

  view?.addEventListener('click', event => {
    const tab = event.target.closest('.food-tab[data-category]');
    if (tab) {
      category = tab.dataset.category;
      renderContent();
      return;
    }
    if (event.target.closest('#foodReset')) {
      resetFilters();
      return;
    }
    if (event.target.closest('#foodRetry')) {
      loadCatalog();
      return;
    }
    if (event.target.closest('#foodUpload')) {
      document.querySelector('#fileInput')?.click();
    }
  });

  document.addEventListener('helix-view-changed', syncView);
  window.addEventListener('helix-profile-updated', () => {
    if (window.helixActiveView === 'food' && catalog) renderContent();
  });
  syncView();
}
