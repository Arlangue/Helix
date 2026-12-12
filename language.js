(() => {
  const copy = [
    ['.skip-link', 'Skip to main content', 'Aller au contenu principal'],
    ['.crumb span', 'Workspace', 'Espace de travail'],
    ['.privacy', 'Local', 'Local', 'direct'],
    ['.brand', 'Helix home', 'Accueil Helix', 'aria-label'],
    ['title', 'Helix — Personal genome, thoughtfully explored', 'Helix — Ton génome, exploré en toute simplicité'],
    ['#notificationsButton', 'Notifications', 'Notifications', 'aria-label'],
    ['#notificationTitle', 'Notifications', 'Notifications'],
    ['#navOverview', 'Overview', 'Vue d’ensemble', 'title'],
    ['#navOverview', 'Overview', 'Vue d’ensemble', 'aria-label'],
    ['#navSummary', 'Summary', 'Synthèse', 'title'],
    ['#navSummary', 'Summary', 'Synthèse', 'aria-label'],
    ['#navMetabolism', 'Metabolism', 'Métabolisme', 'title'],
    ['#navMetabolism', 'Metabolism', 'Métabolisme', 'aria-label'],
    ['#navFood', 'Food', 'Alimentation', 'title'],
    ['#navFood', 'Food', 'Alimentation', 'aria-label'],
    ['#navOrigins', 'Origins', 'Origines', 'title'],
    ['#navOrigins', 'Origins', 'Origines', 'aria-label'],
    ['#navSettings', 'Settings', 'Paramètres', 'title'],
    ['#navSettings', 'Settings', 'Paramètres', 'aria-label'],
    ['.eyebrow:not(.muted)', 'YOUR GENOME, IN CONTEXT', 'TON GÉNOME, EN CONTEXTE'],
    ['.intro h1', 'Your DNA.<br><em>Read locally, kept local.</em>', 'Ton ADN.<br><em>Lu en local, gardé en local.</em>', 'html'],
    ['.lead', 'A preview of a few report matches. The goal: compare every DNA test marker with SNPedia.', 'Aperçu de quelques correspondances du rapport. Objectif : comparer tous les marqueurs ADN à SNPedia.'],
    ['#upload b', 'Open DNA file', 'Ouvrir un fichier ADN'],
    ['#upload small', 'Choose a raw DNA file to get started', 'Choisis un fichier ADN brut pour commencer'],
    ['.demo-note', 'No file loaded · Import a DNA file to run the full local comparison', 'Aucun fichier chargé · Importe un fichier ADN pour lancer le croisement local complet', 'direct'],
    ['.stats', 'Report summary', 'Résumé du rapport', 'aria-label'],
    ['.stat-label:nth-child(1)', 'GENETIC MARKERS', 'MARQUEURS GÉNÉTIQUES'],
    ['.stat-card:nth-child(1) .stat-value span', 'waiting for file', 'en attente du fichier'],
    ['.stat-card:nth-child(1) .stat-foot', 'Local processing on this PC', 'Traitement local sur ce PC', 'direct'],
    ['.stat-label:nth-child(1)', 'RESEARCH MATCHES', 'CORRESPONDANCES DE RECHERCHE', 'nth2'],
    ['.stat-card:nth-child(2) .stat-foot', 'SNPedia annotations found', 'Annotations SNPedia trouvées', 'direct'],
    ['.stat-label:nth-child(1)', 'WORTH A CLOSER LOOK', 'À EXAMINER DE PLUS PRÈS', 'nth3'],
    ['.stat-card:nth-child(3) .stat-foot', 'Magnitude ≥ 3', 'Magnitude ≥ 3', 'direct'],
    ['.stat-label:nth-child(1)', 'REFERENCE LIBRARY', 'BIBLIOTHÈQUE DE RÉFÉRENCE', 'nth4'],
    ['.ref-pill', 'LOCAL · 104K GENOTYPES', 'LOCAL · 104K GÉNOTYPES'],
    ['.stat-card:nth-child(4) .stat-foot', 'SNPedia snapshot from May 20, 2026', 'Snapshot SNPedia du 20 mai 2026'],
    ['.section-heading .eyebrow', 'YOUR REPORT', 'TON RAPPORT'],
    ['.section-heading h2', 'Popular SNPedia findings', 'Résultats SNPedia populaires'],
    ['#export', 'Print report', 'Imprimer le rapport'],
    ['#search', 'Search genes, rsIDs, or topics', 'Rechercher des gènes, rsID ou thèmes', 'placeholder'],
    ['#search', 'Search findings', 'Rechercher des résultats', 'aria-label'],
    ['.filter[data-filter="all"]', 'All findings', 'Tous les résultats', 'direct'],
    ['.filter[data-filter="high"]', 'Higher magnitude', 'Magnitude élevée', 'direct'],
    ['.filter[data-filter="saved"]', 'Saved', 'Enregistrés', 'direct'],
    ['#sort .sort-label', 'Magnitude', 'Magnitude'],
    ['.repute-filter', 'Hide unfavorable results', 'Masquer les résultats défavorables', 'direct'],
    ['.list-footer', 'Results will appear here after local analysis · Reference snapshot May 2026', 'Les résultats apparaîtront ici après l’analyse locale · Référence : snapshot de mai 2026', 'direct'],
    ['.profile-top .eyebrow', 'CURRENT FILE', 'FICHIER ACTUEL'],
    ['.profile-top h3', 'No profile', 'Aucun profil'],
    ['.file-name b', 'Waiting', 'En attente'],
    ['.file-name small', 'No DNA data imported', 'Aucune donnée ADN importée'],
    ['.profile-meta span:nth-of-type(1)', 'File format', 'Format du fichier'],
    ['.profile-meta span:nth-of-type(2)', 'Markers read', 'Marqueurs lus'],
    ['.profile-meta span:nth-of-type(3)', 'Unmatched', 'Non rapprochés'],
    ['#changeFile', 'Change sample', 'Changer de profil'],
    ['.aside-card:not(.source-card) .eyebrow', 'A NOTE ON RESEARCH', 'À PROPOS DE LA RECHERCHE'],
    ['.aside-card:not(.source-card) h3', 'Curiosity, with context.', 'La curiosité, avec du recul.'],
    ['.aside-card:not(.source-card) p', 'Genetic findings describe research associations. They are one small piece of a much bigger picture, not a diagnosis or medical advice.', 'Les résultats génétiques décrivent des associations de recherche. Ils ne sont qu’une petite partie d’un tableau bien plus vaste, pas un diagnostic ni un avis médical.'],
    ['.source-card b', 'Powered by SNPedia', 'Propulsé par SNPedia'],
    ['.source-card p', 'Community-curated genetic research, with sources linked at every finding.', 'Des recherches génétiques sélectionnées par la communauté, avec les sources de chaque résultat.'],
    ['footer', 'Made for curious minds · Your DNA stays yours', 'Pour les esprits curieux · Ton ADN reste à toi', 'direct'],
    ['.metabolism-header .eyebrow', 'YOUR METABOLISM', 'TON MÉTABOLISME'],
    ['#metabolismTitle', 'Metabolism', 'Métabolisme'],
    ['.metabolism-header p', 'Explore how medicines, alcohol, nicotine, caffeine and other substances are processed, and which genes the local catalog associates with each one.', 'Explore le devenir des médicaments, de l’alcool, de la nicotine, de la caféine et d’autres substances, ainsi que les gènes que le catalogue local leur associe.'],
    ['.metabolism-explorer-head .eyebrow', 'SUBSTANCE CATALOG', 'CATALOGUE DE SUBSTANCES'],
    ['#metabolismExplorerTitle', 'Explore substances', 'Explorer les substances'],
    ['#metabolismSearch', 'Search a substance, medicine, brand, gene or rsID', 'Rechercher une substance, un médicament, une marque, un gène ou un rsID', 'placeholder'],
    ['.metabolism-search .visually-hidden', 'Search substances', 'Rechercher des substances'],
    ['.metabolism-sort > span', 'Sort', 'Trier'],
    ['#metabolismSort option[value="relevance"]', 'Best match', 'Meilleure correspondance'],
    ['#metabolismSort option[value="impact"]', 'Gene impact', 'Impact génétique'],
    ['#metabolismSort option[value="name"]', 'Name A–Z', 'Nom A–Z'],
    ['#metabolismSort option[value="usage"]', 'Most used', 'Les plus utilisés'],
    ['#metabolismTabs', 'Substance categories', 'Catégories de substances', 'aria-label'],
    ['.metabolism-switch-label', 'Only my variants', 'Seulement mes variants'],
    ['.metabolism-advanced > summary > span:first-child', 'Medicine filters', 'Filtres des médicaments'],
    ['#metabolismMarket', 'Country ranking', 'Classement par pays', 'label'],
    ['#metabolismMarket option[value=""]', 'All', 'Tous'],
    ['#metabolismMarket option[value="US"]', 'United States', 'États-Unis'],
    ['#metabolismEvidence', 'Evidence type', 'Type de données', 'label'],
    ['#metabolismEvidence option[value=""]', 'All', 'Tous'],
    ['#metabolismEvidence option[value="metabolism"]', 'Metabolism and elimination', 'Métabolisme et élimination'],
    ['#metabolismEvidence option[value="transport"]', 'Transport', 'Transport'],
    ['#metabolismEvidence option[value="guideline"]', 'Clinical guideline', 'Recommandation clinique'],
    ['#metabolismEvidence option[value="regulator"]', 'Regulatory association', 'Association réglementaire'],
    ['#metabolismEvidence option[value="research"]', 'Research', 'Recherche'],
    ['#metabolismReset', 'Reset filters', 'Réinitialiser les filtres'],
    ['#metabolismPages', 'Results pages', 'Pages de résultats', 'aria-label'],
    ['#metabolismPrevious', 'Previous', 'Précédente'],
    ['#metabolismNext', 'Next', 'Suivante'],
    ['#medicationCoverageTitle', 'About this catalog', 'À propos de ce catalogue'],
    ['#retryMetabolism', 'Retry', 'Réessayer'],
    ['.metabolism-note', 'This reference catalog covers the associations listed here. An enzyme’s role alone cannot determine your personal metabolism.', 'Ce catalogue de référence couvre les associations recensées ici. Le rôle d’une enzyme ne suffit pas à déduire ton métabolisme personnel.'],
    ['.metabolism-substance-summary', 'Catalog genes, evidence & sources', 'Gènes du catalogue, données et sources'],
    ['#drawer', 'Finding details', 'Détails du résultat', 'aria-label'],
    ['#closeDrawer', 'Close details', 'Fermer les détails', 'aria-label'],
    ['#closeSettings', 'Close settings', 'Fermer les paramètres', 'aria-label'],
    ['#settingsTitle', 'Settings', 'Paramètres'],
    ['.settings-copy', 'Your DNA file is stored locally under data/sessions until you delete it or the server exits. Helix compares your imported genotypes with the local SNPedia snapshot and does not send your data to an AI service.', 'Ton fichier ADN est stocké localement dans data/sessions jusqu’à ce que tu le supprimes ou que le serveur s’arrête. Helix compare tes génotypes au snapshot SNPedia local sans envoyer tes données à un service d’IA.'],
    ['.settings-detail span:nth-of-type(1)', 'Processing', 'Traitement'],
    ['.settings-detail strong:nth-of-type(1)', 'Local on this PC', 'En local sur ce PC'],
    ['.settings-detail span:nth-of-type(2)', 'Reference snapshot', 'Snapshot de référence'],
    ['.settings-detail strong:nth-of-type(2)', '20 May 2026', '20 mai 2026'],
    ['#settingsSource', 'SNPedia snapshot, provenance and license ↗', 'Snapshot SNPedia, provenance et licence ↗'],
    ['.settings-theme legend', 'Theme', 'Thème'],
    ['.theme-option[data-theme-choice="auto"]', 'Auto', 'Auto'],
    ['.theme-option[data-theme-choice="light"]', 'Light', 'Clair'],
    ['.theme-option[data-theme-choice="dark"]', 'Dark', 'Sombre'],
    ['.settings-theme-note', 'Auto follows your system setting.', 'Auto suit le réglage de ton système.'],
    ['#settingsChooseFile', 'Choose DNA file', 'Choisir un fichier ADN'],
    ['#settingsClearData', 'Delete local DNA data', 'Supprimer les données ADN locales'],
    ['#importDialog .eyebrow', 'LOCAL ANALYSIS', 'ANALYSE LOCALE'],
    ['#importTitle', 'Choose a DNA profile', 'Choisir un profil ADN'],
    ['.dialog-copy', 'The file and genotypes are processed on this PC with the local SNPedia catalog.', 'Le fichier et les génotypes sont traités sur ce PC avec le catalogue SNPedia local.'],
    ['label[for="datasetSelect"]', 'Dataset', 'Jeu de données', 'direct'],
    ['label[for="sampleSearch"]', 'Search profiles', 'Rechercher un profil', 'direct'],
    ['#sampleSearch', 'Family or individual ID', 'Identifiant famille ou individu', 'placeholder'],
    ['label[for="sampleSelect"]', 'Profile', 'Profil', 'direct'],
    ['#progressLabel', 'Loading DNA file…', 'Chargement du fichier ADN…'],
    ['#progressBar', 'DNA file upload progress', 'Progression du chargement du fichier ADN', 'aria-label'],
    ['#analyzeButton', 'Analyze locally', 'Analyser localement'],
    ['#importBannerCancel', 'Cancel', 'Annuler'],
    ['#importBannerBar', 'DNA file upload progress', 'Progression du chargement du fichier ADN', 'aria-label'],
    ['#dismissImport', 'Close', 'Fermer', 'aria-label'],
  ];

  let language = 'en';
  try { language = localStorage.getItem('helix-language') === 'fr' ? 'fr' : 'en'; } catch {}
  window.helixLanguage = language;
  window.t = (en, fr) => window.helixLanguage === 'fr' ? fr : en;

  function applyLanguage(nextLanguage) {
    window.helixLanguage = nextLanguage;
    try { localStorage.setItem('helix-language', nextLanguage); } catch {}
    document.documentElement.lang = nextLanguage;
    document.querySelector('#metabolismView')?.setAttribute('lang', nextLanguage);
    document.querySelector('#summaryView')?.setAttribute('lang', nextLanguage);
    document.querySelector('#foodView')?.setAttribute('lang', nextLanguage);
    document.querySelector('#originsView')?.setAttribute('lang', nextLanguage);
    document.querySelectorAll('.language-picker button').forEach(button => {
      const active = button.dataset.language === nextLanguage;
      button.setAttribute('aria-pressed', String(active));
    });
    for (const [selector, en, fr, mode] of copy) {
      let element;
      if (mode === 'nth2') element = document.querySelectorAll('.stat-label')[1];
      else if (mode === 'nth3') element = document.querySelectorAll('.stat-label')[2];
      else if (mode === 'nth4') element = document.querySelectorAll('.stat-label')[3];
      else element = document.querySelector(selector);
      if (!element) continue;
      const value = nextLanguage === 'fr' ? fr : en;
      if (mode === 'placeholder' || mode === 'aria-label' || mode === 'title') element.setAttribute(mode, value);
      else if (mode === 'label') {
        const node = Array.from(element.parentNode.childNodes).find(item => item.nodeType === Node.TEXT_NODE && item.textContent.trim());
        if (node) node.textContent = `\n          ${value}\n          `;
      } else if (mode === 'direct') {
        const nodes = Array.from(element.childNodes).filter(item => item.nodeType === Node.TEXT_NODE && item.textContent.trim());
        if (nodes.length > 1 && value.includes(' · ')) {
          const [before, after] = value.split(' · ');
          nodes[0].textContent = ` ${before} `;
          nodes[nodes.length - 1].textContent = ` ${after} `;
          nodes.slice(1, -1).forEach(node => node.remove());
        } else if (nodes.length) {
          nodes[0].textContent = ` ${value} `;
          nodes.slice(1).forEach(node => node.remove());
        }
      } else if (mode === 'html') element.innerHTML = value;
      else if (mode === 'nth2' || mode === 'nth3' || mode === 'nth4') element.textContent = value;
      else element.textContent = value;
    }
    document.dispatchEvent(new CustomEvent('languagechange', {detail: {language: nextLanguage}}));
  }

  window.applyHelixLanguage = applyLanguage;
  document.addEventListener('click', event => {
    const button = event.target.closest('.language-picker button[data-language]');
    if (button) applyLanguage(button.dataset.language);
  });
  applyLanguage(language);
})();
