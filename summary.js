(() => {
  const view = document.querySelector('#summaryView');
  let renderToken = 0;

  function profileState() {
    const state = window.getHelixProfile?.() || {};
    return {
      findings: Array.isArray(state.findings) ? state.findings : [],
      report: state.report || null,
    };
  }

  function numberOf(value) {
    return Number(value) || 0;
  }

  function count(value) {
    return numberOf(value).toLocaleString(window.helixLanguage === 'fr' ? 'fr-FR' : 'en-US');
  }

  function magnitude(value) {
    const total = numberOf(value);
    return total ? total.toFixed(1) : '—';
  }

  function header(report) {
    return `<header class="summary-header">
      <div class="eyebrow">${t('YOUR SUMMARY', 'TA SYNTHÈSE')}</div>
      <h1 id="summaryTitle" tabindex="-1">${t('Summary', 'Synthèse')}</h1>
      <p>${t(
        'A recap of the main points from each tab. Open a tab for the full findings, sources and caveats — nothing here is a new analysis.',
        'Un récapitulatif des points principaux de chaque onglet. Ouvre un onglet pour les résultats complets, les sources et les mises en garde — rien ici n’est une nouvelle analyse.'
      )}</p>
      ${report ? `<p class="summary-dataset">${escapeHtml(report.dataset?.name || t('Your profile', 'Ton profil'))}</p>` : ''}
    </header>`;
  }

  function emptyState() {
    return `<section class="summary-empty">
      <div>
        <div class="eyebrow">${t('NOTHING ANALYZED YET', 'RIEN N’EST ENCORE ANALYSÉ')}</div>
        <h2>${t('Make this page personal', 'Personnalise cette page')}</h2>
        <p>${t(
          'Import and analyze a DNA file to see the report, metabolism, food and origins highlights side by side.',
          'Importe et analyse un fichier ADN pour voir côte à côte les points forts du rapport, du métabolisme, de l’alimentation et des origines.'
        )}</p>
      </div>
      <button class="summary-cta" id="summaryUpload" type="button">${t('Open DNA file', 'Ouvrir un fichier ADN')}</button>
    </section>`;
  }

  function openLink(hash, label) {
    return `<a class="summary-open" href="${escapeHtml(helixSafeHref(hash))}">${escapeHtml(label)} <span aria-hidden="true">→</span></a>`;
  }

  function card({eyebrow, title, hash, link, body, plain = '', className = ''}) {
    return `<article class="summary-card${className ? ` ${escapeHtml(className)}` : ''}">
      <div class="summary-card-head">
        <div>
          <div class="eyebrow muted">${escapeHtml(eyebrow)}</div>
          <h2>${escapeHtml(title)}</h2>
        </div>
        ${openLink(hash, link)}
      </div>
      ${helixPlainWords(plain, 'summary-plain')}
      ${body}
    </article>`;
  }

  // Values are escaped unless a caller explicitly marks count()-built markup.
  function stats(items) {
    return `<div class="summary-stats">${items.map(item =>
      `<div class="summary-stat${item.attention ? ' attention' : ''}"><strong>${item.html ? item.value : escapeHtml(item.value)}</strong><span>${escapeHtml(item.label)}</span></div>`
    ).join('')}</div>`;
  }

  function note(message) {
    return `<p class="summary-pending">${escapeHtml(message)}</p>`;
  }

  function list(items) {
    return `<ul class="summary-list">${items.join('')}</ul>`;
  }

  function overviewBody(report, findings) {
    const summary = report.summary || {};
    const top = [...findings]
      .sort((a, b) => numberOf(b.magnitude) - numberOf(a.magnitude) || String(a.rsid).localeCompare(String(b.rsid)))
      .slice(0, 3);
    const body = stats([
      {value: count(summary.inputMarkers), label: t('genotypes read', 'génotypes lus')},
      {value: count(summary.matchedGenotypes), label: t('research matches', 'correspondances de recherche')},
      {value: count(summary.higherMagnitude), label: t('magnitude ≥ 3', 'magnitude ≥ 3'), attention: numberOf(summary.higherMagnitude) > 0},
    ]);
    const lead = top.find(finding => finding.summary) || null;
    const leadNote = helixSnpediaNote(lead, 'summary-snpedia', t(
      'SNPedia research annotation for this genotype. It describes the variant, not a diagnosis or a personal risk score.',
      'Annotation de recherche SNPedia pour ce génotype. Elle décrit le variant, pas un diagnostic ni une estimation de ton risque.'
    ));
    const topList = top.length
      ? list(top.map(finding =>
        `<li>
          <span class="summary-item-name"><b>${escapeHtml(finding.rsid || '')}</b>${finding.gene ? ` <small>${escapeHtml(finding.gene)}</small>` : ''}</span>
          <span class="summary-item-meta">${t('magnitude', 'magnitude')} <b>${magnitude(finding.magnitude)}</b></span>
        </li>`
      ))
      : note(t('No annotated variant matched the local catalog.', 'Aucun variant annoté ne correspond au catalogue local.'));
    return `${body}
      <div class="summary-subhead">${t('Highest reported magnitudes', 'Magnitudes les plus élevées')}</div>
      ${topList}
      ${leadNote}`;
  }

  function metabolismBody(data, pending) {
    if (!data) {
      return note(pending
        ? t('Loading the local catalog…', 'Chargement du catalogue local…')
        : t('The local catalog is temporarily unavailable.', 'Le catalogue local est momentanément indisponible.'));
    }
    const body = stats([
      {value: `<b>${count(data.withVariants)}</b><small>/${count(data.total)}</small>`, html: true, label: t('substances & medicines with variants', 'substances et médicaments avec variants')},
      {value: `<b>${count(data.geneCount)}</b><small>/${count(data.relatedGeneCount)}</small>`, html: true, label: t('genes with variants', 'gènes avec variants')},
      {value: count(data.variantCount), label: t('variants in these genes', 'variants dans ces gènes')},
    ]);
    const topList = data.top?.length
      ? list(data.top.map(entry =>
        `<li>
          <span class="summary-item-name"><b>${escapeHtml(entry.name)}</b> <small>${escapeHtml(entry.kind === 'medication' ? t('medicine', 'médicament') : t('substance', 'substance'))}</small></span>
          <span class="summary-item-meta">${count(entry.variantCount)} ${t(entry.variantCount === 1 ? 'variant' : 'variants', entry.variantCount === 1 ? 'variant' : 'variants')} · ${t('max', 'max')} <b>${magnitude(entry.maxMagnitude)}</b></span>
        </li>`
      ))
      : note(t('No catalog substance or medicine has a matched variant in this file.', 'Aucune substance ni aucun médicament du catalogue n’a de variant correspondant dans ce fichier.'));
    const noteEntryName = data.note && data.noteEntryName
      ? `<p class="summary-item-name"><b>${escapeHtml(data.noteEntryName)}</b></p>`
      : '';
    return `${body}
      <div class="summary-subhead">${t('Most matched entries', 'Entrées les plus concernées')}</div>
      ${topList}
      ${noteEntryName}
      ${helixSnpediaNote(data.note, 'summary-snpedia', t(
        'SNPedia genotype annotation for this variant. It describes the variant, not a prediction of how your body handles a substance or a dose.',
        'Annotation génotypique SNPedia pour ce variant. Elle décrit le variant, pas une prédiction de la façon dont ton corps traite une substance ni une dose.'
      ))}`;
  }

  function foodBody(data, pending) {
    if (!data) {
      return note(pending
        ? t('Loading the food catalog…', 'Chargement du catalogue alimentaire…')
        : t('The local food catalog could not be loaded.', 'Le catalogue alimentaire local n’a pas pu être chargé.'));
    }
    const body = stats([
      {value: `<b>${count(data.withVariants)}</b><small>/${count(data.total)}</small>`, html: true, label: t('topics with variants', 'thèmes avec variants')},
      {value: `<b>${count(data.genesWith)}</b><small>/${count(data.geneTotal)}</small>`, html: true, label: t('genes with variants', 'gènes avec variants')},
      {value: count(data.variantCount), label: t('variants in these genes', 'variants dans ces gènes')},
    ]);
    const topList = data.top?.length
      ? list(data.top.map(topic =>
        `<li>
          <span class="summary-item-name"><b>${escapeHtml(topic.title)}</b>${topic.evidence ? `<span class="summary-evidence">${escapeHtml(topic.evidence)}</span>` : ''}</span>
          <span class="summary-item-meta">${count(topic.variantCount)} ${t(topic.variantCount === 1 ? 'variant' : 'variants', topic.variantCount === 1 ? 'variant' : 'variants')}</span>
        </li>`
      ))
      : note(t('No food topic has a SNPedia-annotated variant in this file.', 'Aucun thème alimentaire ne présente de variant annoté par SNPedia dans ce fichier.'));
    return `${body}
      <div class="summary-subhead">${t('Topics with the most matches', 'Thèmes les plus concernés')}</div>
      ${topList}
      ${helixSnpediaNote(data.note, 'summary-snpedia', t(
        'SNPedia genotype annotation for this variant. It describes the variant, not a diet plan, a nutrient target or an allergy test.',
        'Annotation génotypique SNPedia pour ce variant. Elle décrit le variant, pas un régime, un objectif nutritionnel ni un test d’allergie.'
      ))}`;
  }

  function originsBody(data, pending) {
    if (!data) {
      return note(pending
        ? t('Reading the origins estimate…', 'Lecture de l’estimation des origines…')
        : t('The origins estimate is unavailable for this profile.', 'L’estimation des origines n’est pas disponible pour ce profil.'));
    }
    if (data.fitFailed) {
      return note(t(
        'The origins estimate could not be calculated for this profile; the rest of the report is unaffected. Open Origins for details.',
        'L’estimation des origines n’a pas pu être calculée pour ce profil ; le reste du rapport n’est pas affecté. Ouvre Origines pour le détail.'
      ));
    }
    if (!data.available) {
      const coverage = data.coverage || {};
      return note(t(
        `No usable panel markers were found in this file (${numberOf(coverage.missing)} missing, ${numberOf(coverage.palindromic)} palindromic, ${numberOf(coverage.invalid)} invalid panel markers).`,
        `Aucun marqueur utilisable du panneau n’a été trouvé dans ce fichier (${numberOf(coverage.missing)} absents, ${numberOf(coverage.palindromic)} palindromiques, ${numberOf(coverage.invalid)} marqueurs du panneau invalides).`
      ));
    }
    if (data.reliable === false) {
      const coverage = data.coverage || {};
      return `${note(t(
        `Only ${count(coverage.used)} of ${count(data.panel || coverage.panel)} panel markers were usable. The affinity estimate is too uncertain to summarize here; open Origins for the coverage details.`,
        `Seulement ${count(coverage.used)} marqueurs du panneau sur ${count(data.panel || coverage.panel)} étaient utilisables. L’estimation d’affinité est trop incertaine pour être résumée ici ; ouvre Origines pour le détail de la couverture.`
      ))}
      <p class="summary-caveat">${t(
        'Broad research reference groups, not a country, genealogy or medical result.',
        'De vastes groupes de référence de recherche, pas un pays, une généalogie ni un résultat médical.'
      )}</p>`;
    }
    const top = data.top;
    const body = `<div class="summary-origins-top">
      <strong>${escapeHtml(top.label)}</strong>
      <span>${escapeHtml(top.name)}${top.interval ? ` · ${escapeHtml(top.interval)}` : ''}</span>
    </div>
    ${data.regions.length > 1 ? `<div class="summary-bars">${data.regions.map(region =>
      `<div class="summary-bar-row">
        <span>${escapeHtml(region.name)}</span>
        <span class="summary-bar-track"><span class="summary-bar-fill" data-value="${Math.max(0, Math.min(100, numberOf(region.probability) * 100))}"></span></span>
        <b>${escapeHtml(region.label)}</b>
      </div>`
    ).join('')}</div>` : ''}
    ${stats([
      {value: `<b>${count(data.coverage?.used)}</b><small>/${count(data.panel || data.coverage?.panel)}</small>`, html: true, label: t('panel markers used', 'marqueurs du panneau utilisés')},
      {value: count(data.coverage?.missing), label: t('not in this file', 'absents de ce fichier')},
      {value: count(numberOf(data.coverage?.palindromic) + numberOf(data.coverage?.unmapped) + numberOf(data.coverage?.invalid)), label: t('skipped or unmapped', 'ignorés ou non mappés')},
    ])}`;
    return `${body}
      <p class="summary-caveat">${t(
        'Broad research reference groups, not a country, genealogy or medical result.',
        'De vastes groupes de référence de recherche, pas un pays, une généalogie ni un résultat médical.'
      )}</p>`;
  }

  function body(report, data, pending) {
    const findings = data?.findings || [];
    const matched = count(report.summary?.matchedGenotypes);
    const metabolismPlain = data?.metabolism
      ? t(
        `Your file has a variant in a catalog gene for ${count(data.metabolism.withVariants)} of ${count(data.metabolism.total)} substances and medicines. That is a gene-level link from the catalog, not a prediction of how your body handles them.`,
        `Ton fichier présente un variant dans un gène du catalogue pour ${count(data.metabolism.withVariants)} substances et médicaments sur ${count(data.metabolism.total)}. C’est un lien génique issu du catalogue, pas une prédiction de la façon dont ton corps les traite.`
      )
      : '';
    const foodPlain = data?.food
      ? t(
        `Your file has a matching variant in ${count(data.food.withVariants)} of ${count(data.food.total)} food topics. These are research associations, not a diet plan, a nutrient target or an allergy test.`,
        `Ton fichier présente un variant correspondant dans ${count(data.food.withVariants)} thèmes alimentaires sur ${count(data.food.total)}. Ce sont des associations de recherche, pas un régime, un objectif nutritionnel ni un test d’allergie.`
      )
      : '';
    const originsTop = data?.origins?.available && data.origins.reliable !== false && data.origins.top ? data.origins.top : null;
    const originsPlain = originsTop
      ? t(
        `The marker panel is most similar to ${originsTop.name} at ${originsTop.label}. That is a coarse continental affinity from a limited panel, not a country, genealogy or medical result.`,
        `Le panneau de marqueurs est le plus proche de ${originsTop.name}, à ${originsTop.label}. C’est une affinité continentale grossière obtenue avec un panneau limité, pas un pays, une généalogie ni un résultat médical.`
      )
      : '';
    const content = `<div class="summary-grid">
      ${card({
        eyebrow: t('REPORT', 'RAPPORT'),
        title: t('SNPedia findings', 'Résultats SNPedia'),
        hash: '#',
        link: t('Open report', 'Ouvrir le rapport'),
        body: overviewBody(report, findings),
        plain: t(
          `Your file was compared with SNPedia and ${matched} entries matched. A match is a research note for that exact genotype, not a diagnosis or a personal risk score.`,
          `Ton fichier a été comparé à SNPedia et ${matched} entrées correspondent. Une correspondance est une fiche de recherche pour ce génotype exact, pas un diagnostic ni une estimation de ton risque.`
        ),
      })}
      ${card({
        eyebrow: t('METABOLISM', 'MÉTABOLISME'),
        title: t('Substances & medicines', 'Substances et médicaments'),
        hash: '#metabolisme',
        link: t('Open metabolism', 'Ouvrir le métabolisme'),
        body: metabolismBody(data?.metabolism, pending),
        plain: metabolismPlain,
      })}
      ${card({
        eyebrow: t('FOOD', 'ALIMENTATION'),
        title: t('Food & nutrition', 'Alimentation et nutrition'),
        hash: '#alimentation',
        link: t('Open food', 'Ouvrir l’alimentation'),
        body: foodBody(data?.food, pending),
        plain: foodPlain,
      })}
      ${card({
        eyebrow: t('ORIGINS', 'ORIGINES'),
        title: t('Continental affinity', 'Affinité continentale'),
        hash: '#origines',
        link: t('Open origins', 'Ouvrir les origines'),
        body: originsBody(data?.origins, pending),
        plain: originsPlain,
      })}
    </div>
    <p class="summary-note">${t(
      'These are SNPedia research annotations and local catalog summaries, not a diagnosis or medical advice. Each tab keeps its own evidence wording, sources and limitations.',
      'Ce sont des annotations de recherche SNPedia et des résumés du catalogue local, pas un diagnostic ni un avis médical. Chaque onglet conserve ses mentions de preuve, ses sources et ses limites.'
    )}</p>`;
    return content;
  }

  function settle(task) {
    try {
      return Promise.resolve(task()).catch(() => null);
    } catch {
      return Promise.resolve(null);
    }
  }

  function paintBars() {
    for (const element of view.querySelectorAll('.summary-bar-fill')) {
      const value = Math.max(0, Math.min(100, numberOf(element.dataset.value)));
      element.style.width = `${value}%`;
    }
  }

  async function renderSummary() {
    if (!view || window.helixActiveView !== 'summary') return;
    const token = ++renderToken;
    const state = profileState();
    const report = state.report;
    view.innerHTML = header(report) + (report ? body(report, {findings: state.findings}, true) : emptyState());
    paintBars();
    if (!report) return;
    const [metabolism, food] = await Promise.all([
      settle(() => window.helixMetabolismSummary?.()),
      settle(() => window.helixFoodSummary?.()),
    ]);
    if (token !== renderToken || window.helixActiveView !== 'summary') return;
    const origins = window.helixOriginsSummary?.() || null;
    view.innerHTML = header(report) + body(report, {...state, metabolism, food, origins}, false);
    paintBars();
  }

  document.addEventListener('helix-view-changed', renderSummary);
  window.addEventListener('helix-profile-updated', () => {
    if (window.helixActiveView === 'summary') renderSummary();
  });
  document.addEventListener('languagechange', renderSummary);
  view?.addEventListener('click', event => {
    if (event.target.closest('#summaryUpload')) document.querySelector('#fileInput')?.click();
  });
  renderSummary();
})();
