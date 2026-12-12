{
  const view = document.querySelector('#originsView');

  // Open <details> state survives full-view re-renders, keyed by data-details-key.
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
  const regionLabels = {
    AFR: ['African', 'Africaine'],
    AMR: ['Admixed American', 'Américaine mixte'],
    EAS: ['East Asian', 'Est-asiatique'],
    EUR: ['European', 'Européenne'],
    SAS: ['South Asian', 'Sud-asiatique'],
  };
  const statusLabels = {
    used: ['Used in estimate', 'Utilisé dans l’estimation'],
    missing: ['Not in this file', 'Absent de ce fichier'],
    palindromic: ['Palindromic, skipped', 'Palindromique, ignoré'],
    invalid: ['Invalid panel marker, skipped', 'Marqueur du panneau invalide, ignoré'],
    unmapped: ['Alleles outside panel', 'Allèles hors panneau'],
  };
  // Reference-population labels, not an assignment of the user's country.
  const referencePlaces = {
    YRI: { flag: 'ng', place: ['Nigeria', 'Nigeria'] },
    LWK: { flag: 'ke', place: ['Kenya', 'Kenya'] },
    GWD: { flag: 'gm', place: ['Gambia', 'Gambie'] },
    MSL: { flag: 'sl', place: ['Sierra Leone', 'Sierra Leone'] },
    ESN: { flag: 'ng', place: ['Nigeria', 'Nigeria'] },
    ASW: { flag: 'us', place: ['African ancestry, SW USA', 'Ascendance africaine, sud-ouest des États-Unis'] },
    ACB: { flag: 'bb', place: ['African Caribbean', 'Caraïbes africaines'] },
    MXL: { flag: 'mx', place: ['Mexican ancestry (Los Angeles, USA)', 'Ascendance mexicaine (Los Angeles, États-Unis)'] },
    PUR: { flag: 'pr', place: ['Puerto Rico', 'Porto Rico'] },
    CLM: { flag: 'co', place: ['Colombia', 'Colombie'] },
    PEL: { flag: 'pe', place: ['Peru', 'Pérou'] },
    CHB: { flag: 'cn', place: ['China', 'Chine'] },
    JPT: { flag: 'jp', place: ['Japan', 'Japon'] },
    CHS: { flag: 'cn', place: ['China', 'Chine'] },
    CDX: { flag: 'cn', place: ['China', 'Chine'] },
    KHV: { flag: 'vn', place: ['Vietnam', 'Viêt Nam'] },
    CEU: { flag: 'eu', place: ['Northwest European ancestry (Utah, USA)', 'Ascendance européenne du Nord-Ouest (Utah, États-Unis)'] },
    TSI: { flag: 'it', place: ['Italy', 'Italie'] },
    FIN: { flag: 'fi', place: ['Finland', 'Finlande'] },
    GBR: { flag: 'gb', place: ['United Kingdom', 'Royaume-Uni'] },
    IBS: { flag: 'es', place: ['Spain', 'Espagne'] },
    GIH: { flag: 'in', place: ['Gujarati Indian (Houston, USA)', 'Indien gujarati (Houston, États-Unis)'] },
    PJL: { flag: 'pk', place: ['Pakistan', 'Pakistan'] },
    BEB: { flag: 'bd', place: ['Bangladesh', 'Bangladesh'] },
    STU: { flag: 'lk', place: ['Sri Lankan Tamil (UK)', 'Tamoul sri-lankais (Royaume-Uni)'] },
    ITU: { flag: 'in', place: ['Indian Telugu (UK)', 'Telugu indien (Royaume-Uni)'] },
  };

  function regionName(region) {
    const pair = regionLabels[region.key];
    return pair ? t(pair[0], pair[1]) : region.name || region.key;
  }

  function statusLabel(status) {
    const pair = statusLabels[status];
    return pair ? t(pair[0], pair[1]) : status;
  }

  function percent(value) {
    const total = Number(value) * 100;
    if (!Number.isFinite(total) || total <= 0) return '0%';
    if (total < 0.05) return window.helixLanguage === 'fr' ? '<0,1 %' : '<0.1%';
    if (total > 99.95 && total < 100) return window.helixLanguage === 'fr' ? '>99,9 %' : '>99.9%';
    const text = total.toFixed(1).replace(/\.0$/, '');
    return window.helixLanguage === 'fr' ? `${text.replace('.', ',')} %` : `${text}%`;
  }

  function tablePercent(value) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
    const text = String(Math.round(Number(value) * 100));
    return window.helixLanguage === 'fr' ? `${text} %` : `${text}%`;
  }

  // Split the listed references so their displayed shares always add up to 100%.
  // Largest-remainder rounding avoids a total of 99.9% or 100.1% after formatting.
  function similarityShares(values) {
    const weights = values.map(value => Math.max(0, Number(value) || 0));
    const total = weights.reduce((sum, value) => sum + value, 0);
    if (!total) return weights.map(() => 0);
    const raw = weights.map(value => value / total * 1000);
    const tenths = raw.map(value => Math.floor(value));
    let remaining = 1000 - tenths.reduce((sum, value) => sum + value, 0);
    const order = raw
      .map((value, index) => ({ index, remainder: value - Math.floor(value) }))
      .sort((a, b) => b.remainder - a.remainder);
    for (let position = 0; remaining > 0; position += 1, remaining -= 1) {
      tenths[order[position % order.length].index] += 1;
    }
    return tenths;
  }

  function sharePercent(tenths) {
    const value = Number(tenths) / 10;
    if (!Number.isFinite(value) || value <= 0) return window.helixLanguage === 'fr' ? '0 %' : '0%';
    const text = Number.isInteger(value) ? String(value) : value.toFixed(1);
    return window.helixLanguage === 'fr' ? `${text.replace('.', ',')} %` : `${text}%`;
  }

  function ciLabel(region) {
    if (region.low === undefined || region.high === undefined) return '';
    return t(
      `95% CI ${percent(region.low)}–${percent(region.high)}`,
      `IC 95 % ${percent(region.low)}–${percent(region.high)}`
    );
  }

  function barWidth(value) {
    const total = Number(value) * 100;
    return Math.max(0, Math.min(100, Number.isFinite(total) ? total : 0));
  }

  function datasetLabel(report) {
    return report.dataset?.name || t('Your profile', 'Ton profil');
  }

  function header() {
    return `<header class="origins-header">
      <div class="eyebrow">${t('YOUR ORIGINS', 'TES ORIGINES')}</div>
      <h1 id="originsTitle" tabindex="-1">${t('Origins', 'Origines')}</h1>
      <p>${t('A continental affinity estimate from a published ancestry-informative marker panel, with 95% intervals. Five broad reference groups — not a genealogy, a country, or a medical result. The panel cannot resolve a region inside a continent; finer labels would be false precision.', 'Une estimation de l’affinité continentale à partir d’un panneau publié de marqueurs informatifs d’ascendance, avec des intervalles à 95 %. Cinq grands groupes de référence — pas une généalogie, un pays ni un résultat médical. Le panneau ne permet pas de résoudre une région à l’intérieur d’un continent ; des libellés plus fins seraient une fausse précision.')}</p>
    </header>`;
  }

  function emptyState() {
    return `<section class="origins-hero origins-hero-empty">
      <div>
        <div class="eyebrow">${t('BROAD CONTINENTAL AFFINITY', 'AFFINITÉ CONTINENTALE')}</div>
        <h2>${t('Make this page personal', 'Personnalise cette page')}</h2>
        <p>${t('Import and analyze a DNA file to estimate its broad continental affinity from a published ancestry-marker panel.', 'Importe et analyse un fichier ADN pour estimer son affinité continentale à partir d’un panneau de marqueurs d’ascendance publié.')}</p>
      </div>
      <button class="origins-upload" id="originsUpload" type="button">${t('Open DNA file', 'Ouvrir un fichier ADN')}</button>
    </section>`;
  }

  function unavailableState(message) {
    return `<section class="origins-card origins-unavailable" role="status">
      <div class="eyebrow muted">${t('ORIGINS PANEL', 'PANNEAU D’ORIGINES')}</div>
      <h2>${t('No estimate available', 'Aucune estimation disponible')}</h2>
      <p>${message}</p>
    </section>`;
  }

  const MAP_ORDER = ['AMR', 'EUR', 'AFR', 'SAS', 'EAS'];

  function mapSvg(origins) {
    const byKey = new Map(origins.regions.map(region => [region.key, region]));
    const strength = key => Math.max(0, Math.min(1, Number(byKey.get(key)?.probability) || 0));
    const map = window.HELIX_WORLD_MAP;
    if (!map || !map.regions) return schematicMapSvg(origins);
    const viewBox = String(map.viewBox || '0 0 720 296');
    const height = Number(viewBox.split(' ')[3]) || 296;
    const regionLayer = key => {
      const path = map.regions[key];
      if (!path) return '';
      return `<g class="origins-map-region${strength(key) <= 0 ? ' is-zero' : ''}" data-region="${escapeHtml(key)}" data-value="${strength(key)}">
        <title>${escapeHtml(regionName(byKey.get(key) || { key }))} — ${percent(strength(key))}</title>
        <path d="${escapeHtml(path)}"></path>
      </g>`;
    };
    const land = map.regions.OTHER
      ? `<g class="origins-map-land"><path d="${escapeHtml(map.regions.OTHER)}"></path></g>`
      : '';
    const verticals = [-120, -60, 0, 60, 120]
      .map(lon => `<path d="M${((lon + 180) / 360 * 720).toFixed(1)} 0V${height}"></path>`)
      .join('');
    const horizontals = [60, 30, 0, -30]
      .map(lat => `<path d="M0 ${((90 - lat) / 180 * 360).toFixed(1)}H720"></path>`)
      .join('');
    const labels = [
      ['AMR', 160, 104], ['EUR', 390, 76], ['AFR', 400, 176],
      ['SAS', 516, 136], ['EAS', 590, 110],
    ].map(([key, x, y]) => `<text class="origins-map-label${strength(key) <= 0 ? ' is-zero' : ''}" x="${x}" y="${y}" text-anchor="middle">${escapeHtml(key)} ${percent(strength(key))}</text>`).join('');
    return `<div class="origins-map">
      <svg class="origins-map-svg" viewBox="${escapeHtml(viewBox)}" aria-hidden="true" focusable="false">
        <g class="origins-map-grid">${verticals}${horizontals}</g>
        ${land}
        ${MAP_ORDER.map(regionLayer).join('')}
        <g class="origins-map-labels">${labels}</g>
      </svg>
      <p class="origins-map-caption">${t('Schematic world outline for orientation only: shading shows broad reference groups, not countries, modern borders, or a precise location. Unshaded land is outside the five groups.', 'Contour du monde schématique, uniquement pour l’orientation : les aplats montrent de grands groupes de référence, pas des pays, des frontières actuelles ni un lieu précis. Les terres non colorées sont hors des cinq groupes.')}</p>
    </div>`;
  }

  function schematicMapSvg(origins) {
    const byKey = new Map(origins.regions.map(region => [region.key, region]));
    const strength = key => Math.max(0, Math.min(1, Number(byKey.get(key)?.probability) || 0));
    const mapRegion = (key, shapes) => `<g class="origins-map-region${strength(key) <= 0 ? ' is-zero' : ''}" data-region="${escapeHtml(key)}" data-value="${strength(key)}">
      <title>${escapeHtml(regionName(byKey.get(key) || { key }))} — ${percent(strength(key))}</title>
      ${shapes}
    </g>`;
    const mapLabel = (key, x, y) => `<text class="origins-map-label${strength(key) <= 0 ? ' is-zero' : ''}" x="${x}" y="${y}" text-anchor="middle">${escapeHtml(key)} ${percent(strength(key))}</text>`;
    return `<div class="origins-map">
      <svg class="origins-map-svg" viewBox="0 0 720 360" aria-hidden="true" focusable="false">
        <g class="origins-map-grid"><path d="M0 90H720M0 180H720M0 270H720M180 0V360M360 0V360M540 0V360"/></g>
        <g class="origins-map-land">
          <path d="M212 34 L244 30 L254 50 L238 68 L214 60 Z"/>
          <path d="M400 58 L442 42 L500 36 L556 44 L606 56 L640 78 L646 98 L628 116 L604 128 L566 140 L528 148 L494 142 L472 128 L446 118 L424 102 L404 86 Z"/>
          <path d="M576 238 L606 230 L632 238 L648 256 L636 274 L608 282 L584 272 L570 254 Z"/>
          <path d="M654 276 L660 272 L662 282 L656 286 Z"/>
        </g>
        ${mapRegion("AMR", '<path d="M58 72 L92 46 L148 50 L184 64 L208 88 L198 110 L178 122 L170 142 L152 158 L140 148 L128 156 L116 146 L98 150 L86 132 L70 112 L60 92 Z"/><path d="M174 170 L196 164 L212 178 L214 198 L206 220 L198 244 L190 268 L180 292 L170 274 L168 248 L160 224 L158 198 Z"/>')}
        ${mapRegion("EUR", '<path d="M328 80 L344 64 L366 56 L388 64 L400 80 L394 96 L378 110 L358 116 L340 108 L330 94 Z"/><path d="M356 42 L376 38 L386 54 L370 66 L356 60 Z"/><path d="M320 70 L328 66 L331 78 L322 82 Z"/>')}
        ${mapRegion("AFR", '<path d="M336 118 L366 110 L392 118 L406 138 L402 166 L394 194 L382 222 L370 252 L356 270 L342 252 L334 224 L328 194 L326 164 L328 138 Z"/><path d="M404 232 L412 228 L416 244 L408 254 L402 244 Z"/>')}
        ${mapRegion("SAS", '<path d="M452 132 L476 126 L494 136 L496 156 L486 176 L474 192 L462 178 L454 158 Z"/>')}
        ${mapRegion("EAS", '<path d="M518 84 L552 70 L590 74 L620 88 L632 104 L620 120 L592 132 L560 138 L534 128 L520 112 L514 98 Z"/><path d="M634 92 L642 86 L646 98 L638 108 L632 102 Z"/>')}
        <g class="origins-map-labels">
          ${mapLabel("AMR", 136, 108)}
          ${mapLabel("EUR", 362, 90)}
          ${mapLabel("AFR", 366, 198)}
          ${mapLabel("SAS", 474, 162)}
          ${mapLabel("EAS", 574, 106)}
        </g>
      </svg>
      <p class="origins-map-caption">${t('Schematic map: broad reference groups, not countries or modern borders.', 'Carte schématique : grands groupes de référence, pas des pays ni des frontières actuelles.')}</p>
    </div>`;
  }

  function renderRegion(region, reliable = true) {
    const low = reliable ? barWidth(region.low ?? region.probability) : barWidth(region.probability);
    const high = reliable ? barWidth(region.high ?? region.probability) : barWidth(region.probability);
    const interval = reliable ? ciLabel(region) : '';
    return `<div class="origins-region" data-region="${escapeHtml(region.key)}">
      <div class="origins-region-head">
        <span class="origins-swatch" aria-hidden="true"></span>
        <strong>${escapeHtml(regionName(region))}</strong>
        <span class="origins-percent">${percent(region.probability)}</span>
      </div>
      ${interval ? `<div class="origins-ci">${interval}</div>` : ''}
      <div class="origins-track" aria-hidden="true">
        <span class="origins-range" data-low="${low}" data-high="${high}"></span>
        <span class="origins-fill" data-value="${barWidth(region.probability)}"></span>
      </div>
      ${helixPlainWords(t(
        `This group explains ${percent(region.probability)} of the panel fit${interval ? ` (${interval})` : ''}. Small shares can be noise; this is a broad similarity, not a country.`,
        `Ce groupe explique ${percent(region.probability)} de l’ajustement du panneau${interval ? ` (${interval})` : ''}. Les petites parts peuvent être du bruit ; c’est une similarité large, pas un pays.`
      ), 'origins-region-plain')}
    </div>`;
  }

  function renderNearest(origins) {
    if (origins.coverage?.reliable === false) return '';
    const nearest = (origins.nearest || []).slice(0, 5);
    if (!nearest.length) return '';
    const shares = similarityShares(nearest.map(population => Number(population.relative) || 0));
    const top = origins.regions[0];
    const topStability = Number(nearest[0].stability);
    const stabilityNote = Number.isFinite(topStability) && topStability > 0
      ? `<p class="origins-nearest-stability">${t(
        `Rank check: the top reference stays first in ${Math.round(topStability * 100)}% of marker resamples. Populations inside one group are genetically close, so this is a similarity ranking, not a share of ancestry.`,
        `Vérification du rang : la référence de tête reste première dans ${Math.round(topStability * 100)} % des rééchantillonnages de marqueurs. Les populations d’un même groupe sont génétiquement proches ; il s’agit d’un classement de similarité, pas d’une part d’ascendance.`
      )}</p>`
      : '';
    return `<div class="origins-nearest">
      <div class="eyebrow muted">${t('CLOSEST 1000 GENOMES REFERENCES', 'RÉFÉRENCES 1000 GENOMES LES PLUS PROCHES')} · ${escapeHtml(regionName(top))}</div>
      <p class="origins-nearest-scale">${t('Similarity split across the references listed here, adding up to 100% in total. Not an ancestry share.', 'Similarité répartie entre les références listées ici, pour un total de 100 %. Pas une part d’ascendance.')}</p>
      <ol class="origins-nearest-list" aria-label="${escapeHtml(t('Closest 1000 Genomes reference populations', 'Populations de référence 1000 Genomes les plus proches'))}">
        ${nearest.map((population, index) => {
          const meta = referencePlaces[population.key];
          const share = shares[index] || 0;
          const stability = Number(population.stability);
          const stabilityTitle = Number.isFinite(stability)
            ? t(
              `Top reference in ${Math.round(stability * 100)}% of marker resamples`,
              `Référence de tête dans ${Math.round(stability * 100)} % des rééchantillonnages de marqueurs`
            )
            : '';
          const place = meta ? t(meta.place[0], meta.place[1]) : '';
          return `<li class="origins-nearest-item${index === 0 ? ' is-top' : ''}" data-region="${escapeHtml(population.super || top.key)}">
            <span class="origins-nearest-rank" aria-hidden="true">${index + 1}</span>
            ${meta?.flag ? `<img class="origins-flag" src="assets/population-flags/${escapeHtml(meta.flag)}.svg" alt="" width="26" height="26" loading="lazy" decoding="async">` : '<span class="origins-flag origins-flag-empty" aria-hidden="true"></span>'}
            <span class="origins-nearest-label">
              <strong>${escapeHtml(population.key)}</strong>
              <span>${escapeHtml(population.name)}</span>
              ${place ? `<small>${escapeHtml(place)}</small>` : ''}
            </span>
            <span class="origins-nearest-meter" aria-hidden="true"><span data-value="${share / 10}"></span></span>
            <span class="origins-nearest-score"${stabilityTitle ? ` title="${escapeHtml(stabilityTitle)}"` : ''}>${sharePercent(share)}</span>
          </li>`;
        }).join('')}
      </ol>
      ${stabilityNote}
      <p class="origins-nearest-note">${t('Flags mark the 1000 Genomes reference population labels, not your country or nationality. Percentages split genotype similarity among the listed references and are not a share of ancestry.', 'Les drapeaux indiquent les libellés des populations de référence 1000 Genomes, pas ton pays ni ta nationalité. Les pourcentages répartissent la similarité génotypique entre les références listées et ne sont pas une part d’ascendance.')}</p>
    </div>`;
  }

  function renderTable(origins) {
    const order = ['AFR', 'AMR', 'EAS', 'EUR', 'SAS'];
    const regions = [...origins.regions].sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key));
    const keys = regions.map(region => region.key);
    const heads = regions.map(region => `<th scope="col" title="${escapeHtml(regionName(region))}">${escapeHtml(region.key)}</th>`).join('');
    const rows = (origins.markers || []).map(marker => {
      const frequencies = keys.map(key => `<td>${tablePercent(marker.frequencies?.[key])}</td>`).join('');
      return `<tr class="origins-row-${escapeHtml(marker.status)}">
        <th scope="row">${escapeHtml(marker.rsid)}</th>
        <td>${escapeHtml(marker.chromosome || '—')}</td>
        <td class="origins-genotype">${escapeHtml(marker.genotype || '—')}</td>
        <td>${escapeHtml((marker.alleles || []).join('/') || '—')}</td>
        <td title="${escapeHtml(t('Difference between the highest and lowest reference frequency', 'Écart entre la fréquence de référence la plus haute et la plus basse'))}">${tablePercent(marker.spread)}</td>
        ${frequencies}
        <td>${escapeHtml(statusLabel(marker.status))}</td>
      </tr>`;
    }).join('');
    return `<details class="origins-details" data-details-key="markers">
      <summary>${t('Panel markers', 'Marqueurs du panneau')} · ${Number(origins.coverage?.used) || 0}/${Number(origins.coverage?.panel) || 0} ${t('used', 'utilisés')}</summary>
      <div class="origins-details-body">
        <p>${t('The frequency columns show how common the first panel allele (for example C in C/T) is in each reference group. Your genotype is shown as imported from the file. Spread is the gap between the highest and lowest group frequency: wider gaps carry more information, while values near zero are nearly uninformative.', 'Les colonnes de fréquence indiquent la fréquence du premier allèle du panneau (par exemple C dans C/T) dans chaque groupe de référence. Ton génotype est affiché tel qu’importé. L’écart est la différence entre la fréquence la plus haute et la plus basse : un écart large apporte plus d’information, une valeur proche de zéro est presque non informative.')}</p>
        <div class="origins-table-wrap">
          <table class="origins-table">
            <caption>${t('Ancestry marker panel and per-group allele frequencies', 'Panneau de marqueurs d’ascendance et fréquences alléliques par groupe')}</caption>
            <thead><tr><th scope="col">${t('Marker', 'Marqueur')}</th><th scope="col">${t('Chr', 'Chr')}</th><th scope="col">${t('Your genotype', 'Ton génotype')}</th><th scope="col">${t('Panel alleles', 'Allèles')}</th><th scope="col" title="${escapeHtml(t('Difference between the highest and lowest reference frequency', 'Écart entre la fréquence de référence la plus haute et la plus basse'))}">${t('Spread', 'Écart')}</th>${heads}<th scope="col">${t('Status', 'Statut')}</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      </div>
    </details>`;
  }

  function methodDetails(origins) {
    const resamples = Number(origins.bootstrap?.resamples) || 0;
    const block = Boolean(origins.bootstrap?.blockResampling);
    const intervalMethod = resamples <= 0
      ? t(
        'No bootstrap interval was computed for this estimate.',
        'Aucun intervalle bootstrap n’a été calculé pour cette estimation.'
      )
      : block
      ? t(
        `95% intervals come from ${resamples} bootstrap resamples that draw whole chromosomes, so markers on the same chromosome are not treated as independent. They reflect panel coverage, not reference-frequency uncertainty.`,
        `Les intervalles à 95 % proviennent de ${resamples} rééchantillonnages bootstrap qui tirent des chromosomes entiers ; les marqueurs d’un même chromosome ne sont donc pas traités comme indépendants. Ils reflètent la couverture du panneau, pas l’incertitude des fréquences de référence.`
      )
      : t(
        `95% intervals come from ${resamples} marker-level bootstrap resamples. They reflect panel coverage, not reference-frequency uncertainty.`,
        `Les intervalles à 95 % proviennent de ${resamples} rééchantillonnages des marqueurs. Ils reflètent la couverture du panneau, pas l’incertitude des fréquences de référence.`
      );
    return `<details class="origins-details" data-details-key="method">
      <summary>${t('How this estimate is made', 'Comment cette estimation est calculée')}</summary>
      <div class="origins-details-body">
        <p>${t('The panel combines the Kidd Lab 55 AISNPs and the Seldin 128 AISNPs (168 assayable rsIDs). Your genotype dosage at each usable marker is fitted to five reference groups with a maximum-likelihood admixture model under Hardy-Weinberg assumptions.', 'Le panneau combine les 55 AISNP du laboratoire Kidd et les 128 AISNP de Seldin (168 rsID exploitables). La dose allélique de chaque marqueur utilisable est ajustée à cinq groupes de référence par un modèle d’ascendance au maximum de vraisemblance, sous hypothèse de Hardy-Weinberg.')}</p>
        <ul>
          <li>${t('Palindromic A/T and C/G markers are skipped because strand orientation is ambiguous.', 'Les marqueurs palindromiques A/T et C/G sont ignorés car l’orientation du brin est ambiguë.')}</li>
          <li>${t('Markers absent from the file, carrying alleles outside the panel, or invalid in the panel itself, are counted but not used.', 'Les marqueurs absents du fichier, portant des allèles hors du panneau, ou invalides dans le panneau lui-même, sont comptés mais non utilisés.')}</li>
          <li>${intervalMethod}</li>
          <li>${t('An approximate BIC comparison asks how many reference components the genotypes can distinguish. The preferred count shown above is a model-selection heuristic, not a hypothesis test or a validated ancestry model.', 'Une comparaison BIC approximative demande combien de composantes de référence les génotypes permettent de distinguer. Le nombre préféré affiché ci-dessus est une heuristique de sélection de modèle, pas un test d’hypothèse ni un modèle d’ascendance validé.')}</li>
          <li>${t('Closest references are ranked by genotype likelihood among 1000 Genomes phase 3 populations in the leading group. They are a similarity ranking, not a country assignment.', 'Les références les plus proches sont classées par vraisemblance génotypique parmi les populations 1000 Genomes phase 3 du groupe principal. C’est un classement de similarité, pas une attribution de pays.')}</li>
          <li>${t('The panel has 168 markers. It cannot resolve a country, a region inside a continent, or recent family ancestry. Finer labels would be false precision, not a stronger result.', 'Le panneau compte 168 marqueurs. Il ne peut pas résoudre un pays, une région à l’intérieur d’un continent ni une ascendance familiale récente. Des libellés plus fins seraient une fausse précision, pas un meilleur résultat.')}</li>
          <li>${t('These groups are broad. The Admixed American reference combines Indigenous American, European and African ancestry, so a profile can split across those groups. Even this panel cannot resolve recent or family-level ancestry.', 'Ces groupes sont vastes. La référence américaine mixte combine des ascendances autochtone américaine, européenne et africaine ; un profil peut donc se répartir entre ces groupes. Même ce panneau ne permet pas de résoudre une ascendance récente ou familiale.')}</li>
        </ul>
        <p class="origins-source-line">
          <a href="https://doi.org/10.1016/j.fsigen.2014.01.002" target="_blank" rel="noopener noreferrer">Kidd et al. 2014 ↗</a>
          <span aria-hidden="true">·</span>
          <a href="https://doi.org/10.1002/humu.20822" target="_blank" rel="noopener noreferrer">Kosoy et al. 2009 ↗</a>
          <span aria-hidden="true">·</span>
          <a href="https://doi.org/10.1038/s41598-019-55175-x" target="_blank" rel="noopener noreferrer">Pakstis et al. 2019 ↗</a>
          <span aria-hidden="true">·</span>
          <a href="https://rest.ensembl.org/" target="_blank" rel="noopener noreferrer">Ensembl REST</a>
          <span aria-hidden="true">·</span>
          <a href="https://gnomad.broadinstitute.org/" target="_blank" rel="noopener noreferrer">gnomAD</a>
        </p>
        <p class="origins-source-note">${escapeHtml(origins.panel.frequencySource || '')}</p>
      </div>
    </details>`;
  }

  function componentsNote(origins) {
    if (origins.coverage?.reliable === false) return '';
    const components = origins.components;
    if (!components || !Number.isFinite(Number(components.selected))) return '';
    const selected = Number(components.selected);
    const regions = origins.regions.length;
    const preferred = (components.supported || []).map(key => regionName({ key })).join(', ');
    const detail = selected <= 1
      ? t('The BIC check prefers one component; smaller shares fall outside that preferred model, which is a heuristic preference, not a statistical test.', 'Le critère BIC préfère une seule composante ; les parts plus petites sont hors de ce modèle préféré, ce qui est une préférence heuristique, pas un test statistique.')
      : selected >= regions
      ? t('The BIC check prefers every group in this comparison; that is a heuristic preference, not a statistical test.', 'Le critère BIC préfère chaque groupe dans cette comparaison ; c’est une préférence heuristique, pas un test statistique.')
      : t(`Shares outside ${preferred} fall outside the BIC-preferred model and are exploratory.`, `Les parts hors de ${preferred} sont hors du modèle préféré par le BIC et restent exploratoires.`);
    return `<p class="origins-components"><strong>${t(`Model check: the BIC check prefers ${selected} of ${regions} components`, `Vérification du modèle : le critère BIC préfère ${selected} composantes sur ${regions}`)}</strong> ${t(`(approximate BIC heuristic; preferred: ${preferred}). ${detail}`, `(heuristique BIC approximative ; préférées : ${preferred}). ${detail}`)}</p>`;
  }

  function stabilityNote(origins) {
    if (origins.coverage?.reliable === false) return '';
    const stability = Number(origins.stability);
    const resamples = Number(origins.bootstrap?.resamples) || 0;
    if (!Number.isFinite(stability) || resamples <= 0) return '';
    return `<p class="origins-stability">${t(
      `Bootstrap stability: the leading group stays first in ${Math.round(stability * 100)}% of ${resamples} resamples.`,
      `Stabilité bootstrap : le groupe de tête reste premier dans ${Math.round(stability * 100)} % des ${resamples} rééchantillonnages.`
    )}</p>`;
  }

  function renderEstimate(report, origins) {
    if (!origins || !origins.available || !origins.regions?.length) {
      // The server distinguishes a panel that never loaded (no origins key
      // in the report) from a fit that failed after loading (origins: null);
      // reporting the fit failure as a panel-load problem would mislead.
      if (origins === undefined) {
        return header() + unavailableState(t(
          'The local origins panel could not be loaded. Re-import and analyze the file, or rebuild data/origins.json with scripts/build_origins.py.',
          'Le panneau d’origines local n’a pas pu être chargé. Réimporte et analyse le fichier, ou reconstruis data/origins.json avec scripts/build_origins.py.'
        ));
      }
      if (origins === null) {
        return header() + unavailableState(t(
          'The origins estimate could not be calculated for this file. The rest of the report is unaffected; re-import and analyze the file, and check the local panel data if this keeps happening. This is not a validated ancestry test.',
          'L’estimation des origines n’a pas pu être calculée pour ce fichier. Le reste du rapport n’est pas affecté ; réimporte et analyse le fichier, et vérifie les données locales du panneau si cela se reproduit. Ce n’est pas un test d’ascendance validé.'
        ));
      }
      return header() + unavailableState(t(
        `No usable panel markers were found in this file (${Number(origins.coverage?.missing) || 0} missing, ${Number(origins.coverage?.palindromic) || 0} palindromic, ${Number(origins.coverage?.invalid) || 0} invalid panel markers). Import a raw DNA file that includes the published ancestry markers.`,
        `Aucun marqueur utilisable du panneau n’a été trouvé dans ce fichier (${Number(origins.coverage?.missing) || 0} absents, ${Number(origins.coverage?.palindromic) || 0} palindromiques, ${Number(origins.coverage?.invalid) || 0} marqueurs du panneau invalides). Importe un fichier ADN brut contenant les marqueurs d’ascendance publiés.`
      ));
    }
    const top = origins.regions[0];
    const coverage = origins.coverage || {};
    const reliable = coverage.reliable !== false;
    const used = Number(coverage.used) || 0;
    const panelCount = Number(coverage.panel) || 0;
    const missingCount = Number(coverage.missing) || 0;
    const skipped = missingCount + (Number(coverage.palindromic) || 0) + (Number(coverage.unmapped) || 0) + (Number(coverage.invalid) || 0);
    const segments = origins.regions
      .filter(region => Number(region.probability) > 0)
      .map(region => `<span class="origins-bar-segment" data-region="${escapeHtml(region.key)}" data-value="${barWidth(region.probability)}"></span>`)
      .join('');
    const lowCoverageNotice = !reliable
      ? `<p class="origins-caveat origins-low-coverage" role="status"><strong>${t('Low coverage.', 'Couverture faible.')}</strong> ${t(
        `Only ${used} of ${panelCount} panel markers were usable. Treat these percentages as a rough indication, not a stable estimate.`,
        `Seulement ${used} marqueurs du panneau sur ${panelCount} étaient utilisables. Considère ces pourcentages comme une indication approximative, pas une estimation stable.`
      )}</p>`
      : '';
    return `${header()}
      <section class="origins-hero">
        <div class="origins-hero-top">
          <div>
            <div class="eyebrow">${t('ESTIMATED AFFINITY', 'AFFINITÉ ESTIMÉE')}</div>
            <h2>${escapeHtml(regionName(top))}</h2>
            <p>${escapeHtml(datasetLabel(report))}</p>
          </div>
          <span class="origins-badge">${reliable
            ? `${panelCount} ${t('MARKERS · 95% CI', 'MARQUEURS · IC 95 %')}`
            : `${used}/${panelCount} ${t('MARKERS · LOW COVERAGE', 'MARQUEURS · COUVERTURE FAIBLE')}`}</span>
        </div>
        <div class="origins-bar" aria-hidden="true">${segments}</div>
        <div class="origins-hero-stats">
          <div><strong>${used}<small>/${panelCount}</small></strong><span>${t('panel markers used', 'marqueurs du panneau utilisés')}</span></div>
          <div><strong>${percent(top.probability)}</strong><span>${reliable
            ? `${t('top affinity', 'affinité principale')}${ciLabel(top) ? ` · ${ciLabel(top)}` : ''}`
            : t('rough affinity · low coverage', 'affinité approximative · couverture faible')}</span></div>
          <div><strong>${origins.components && Number.isFinite(Number(origins.components.selected)) ? Number(origins.components.selected) : '—'}<small>/${origins.regions.length}</small></strong><span>${t('BIC-preferred components', 'Composantes préférées par le BIC')}</span></div>
          <div><strong>${missingCount}</strong><span>${t('not in this file', 'absents de ce fichier')}</span></div>
          <div><strong>${skipped}</strong><span>${t('skipped or unmapped', 'ignorés ou non mappés')}</span></div>
        </div>
        <p class="origins-hero-note">${t('Calculated locally from your imported file. These are broad research reference groups, not a prediction of family history, nationality or health.', 'Calculé localement à partir de ton fichier importé. Ce sont de vastes groupes de référence de recherche, pas une prédiction de ton histoire familiale, de ta nationalité ou de ta santé.')}</p>
        ${helixPlainWords(t(
          `The panel is closest to ${regionName(top)} at ${percent(top.probability)}. Treat this as a rough continental similarity from a limited set of markers, not a family tree or a nationality.`,
          `Le panneau est le plus proche de ${regionName(top)}, à ${percent(top.probability)}. Considère cela comme une similarité continentale approximative obtenue avec un nombre limité de marqueurs, pas un arbre familial ni une nationalité.`
        ), 'origins-hero-plain')}
      </section>
      ${lowCoverageNotice}
      <section class="origins-card" aria-labelledby="originsRegionsTitle">
        <div class="origins-card-head">
          <div>
            <div class="eyebrow muted">${t('REFERENCE GROUPS', 'GROUPES DE RÉFÉRENCE')}</div>
            <h2 id="originsRegionsTitle">${t('Estimated continental affinity', 'Affinité continentale estimée')}</h2>
          </div>
          <span class="origins-method">${t('Maximum-likelihood fit', 'Maximum de vraisemblance')}</span>
        </div>
        <div class="origins-map-layout">
          ${mapSvg(origins)}
          <div class="origins-regions">${origins.regions.map(region => renderRegion(region, reliable)).join('')}</div>
        </div>
        <p class="origins-caveat">${t('The Admixed American reference is itself a mixture; an American profile can split across European, African and Indigenous American groups. Treat small percentages as noise.', 'La référence américaine mixte est elle-même un mélange ; un profil américain peut se répartir entre les groupes européen, africain et autochtone américain. Considère les petits pourcentages comme du bruit.')}</p>
        ${componentsNote(origins)}
        ${stabilityNote(origins)}
        ${renderNearest(origins)}
      </section>
      ${methodDetails(origins)}
      ${renderTable(origins)}
      <p class="origins-footnote">${t('Sources: combined Kidd + Seldin AISNP panel, Ensembl variation API, gnomAD and 1000 Genomes reference frequencies. This view is not a validated ancestry test.', 'Sources : panneau AISNP combiné Kidd + Seldin, API de variation Ensembl, fréquences de référence gnomAD et 1000 Genomes. Cette vue n’est pas un test d’ascendance validé.')}</p>`;
  }

  function renderOrigins() {
    if (!view || window.helixActiveView !== 'origins') return;
    const state = window.getHelixProfile?.() || {};
    const report = state.report || null;
    syncOpenDetails(view);
    view.innerHTML = report ? renderEstimate(report, report.origins) : header() + emptyState();
    restoreOpenDetails(view);
    view.lang = window.helixLanguage === 'fr' ? 'fr' : 'en';
    for (const element of view.querySelectorAll('.origins-fill, .origins-bar-segment')) {
      element.style.width = `${Number(element.dataset.value) || 0}%`;
    }
    for (const element of view.querySelectorAll('.origins-range')) {
      const low = Number(element.dataset.low) || 0;
      const high = Number(element.dataset.high) || 0;
      element.style.left = `${low}%`;
      element.style.width = `${Math.max(0, high - low)}%`;
    }
    for (const element of view.querySelectorAll('.origins-nearest-meter > span')) {
      const value = Math.max(0, Math.min(100, Number(element.dataset.value) || 0));
      element.style.width = `${value}%`;
      element.style.minWidth = value > 0 ? '2px' : '0';
    }
    for (const group of view.querySelectorAll('.origins-map-region')) {
      const probability = Math.max(0, Math.min(1, Number(group.dataset.value) || 0));
      group.style.setProperty('--map-strength', String(0.12 + 0.8 * probability));
    }
  }

  // Compact recap consumed by the Summary tab.
  window.helixOriginsSummary = () => {
    const state = window.getHelixProfile?.() || {};
    const origins = state.report?.origins;
    if (origins === undefined) return null;
    if (origins === null) return {available: false, fitFailed: true, coverage: null};
    if (!origins.available || !origins.regions?.length) {
      return {available: false, coverage: origins.coverage || null};
    }
    const top = origins.regions[0];
    return {
      available: true,
      top: {
        key: top.key,
        name: regionName(top),
        probability: top.probability,
        label: percent(top.probability),
        interval: ciLabel(top),
      },
      regions: origins.regions.slice(0, 3).map(region => ({
        key: region.key,
        name: regionName(region),
        probability: region.probability,
        label: percent(region.probability),
      })),
      coverage: origins.coverage,
      stability: origins.stability,
      panel: origins.coverage?.panel,
      reliable: origins.coverage?.reliable !== false,
      minimum: origins.coverage?.minimum,
    };
  };

  view?.addEventListener('click', event => {
    if (event.target.closest('#originsUpload')) document.querySelector('#fileInput')?.click();
  });
  document.addEventListener('helix-view-changed', renderOrigins);
  window.addEventListener('helix-profile-updated', () => {
    if (window.helixActiveView === 'origins') renderOrigins();
  });
  renderOrigins();
}
