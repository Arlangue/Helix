let findings=[];let currentSession=null;let currentDatasets=[];let lastReport=null;
let activeUpload=null;let activeAnalyze=null;let analysisToken=0;
let importToken=0;let importBannerState=null;let pendingSession=null;
let drawerReturnFocus=null;let importReturnFocus=null;
if (typeof window.t !== 'function') window.t = (english) => english;
if (typeof window.applyHelixLanguage !== 'function') window.applyHelixLanguage = () => {};
window.getHelixProfile = () => ({findings, report: lastReport});
function escapeHtml(value){return String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]))}
// Catalog links: only https, fragment or relative URLs are allowed through.
// Anything else (javascript:, data:, protocol-relative, backslash tricks or
// control characters) degrades to '#'. Sinks still escapeHtml the result.
function helixSafeHref(value){
  const raw=String(value??'').trim();
  if(!raw)return '#';
  if(raw.startsWith('#'))return raw;
  if(raw.startsWith('//')||raw.includes('\\')||/[\u0000-\u0020\u007f]/.test(raw))return '#';
  const scheme=raw.match(/^([A-Za-z][A-Za-z0-9+.-]*):/);
  if(scheme)return scheme[1].toLowerCase()==='https'?raw:'#';
  return raw;
}
window.helixSafeHref=helixSafeHref;
// Shared jargon-light block used by every tab. Food keeps its own .food-plain
// class; the other views use this helper so the label and markup stay identical.
function helixPlainText(value){
  if(!value)return '';
  return `<b>${t('In plain words','En termes simples')}</b> ${escapeHtml(value)}`;
}
function helixPlainWords(value,className=''){
  const inner=helixPlainText(value);
  return inner?`<p class="plain-words${className?` ${escapeHtml(className)}`:''}">${inner}</p>`:'';
}
// Shared SNPedia genotype line used by the report, metabolism, food and summary
// cards. The quote stays attributed to the SNPedia entry it came from, and the
// scope sentence keeps the tab's own caveat next to it.
function helixSnpediaNote(variant,className='',scope=''){
  const summary=String(variant?.summary||'').trim();
  if(!summary)return '';
  const label=[t('SNPedia','SNPedia'),variant.gene,variant.rsid].filter(Boolean).join(' · ');
  const note=scope||t(
    'SNPedia research annotation for this genotype. It describes the variant, not a diagnosis, a dose or a prediction about you.',
    'Annotation de recherche SNPedia pour ce génotype. Elle décrit le variant, pas un diagnostic, une dose ni une prédiction te concernant.'
  );
  const ambiguous=Boolean(variant?.ambiguous);
  const ambiguousText=t(
    'Orientation ambiguous — two SNPedia pages match this variant, so the SNPedia text is not quoted here pending strand verification.',
    'Orientation ambiguë — deux fiches SNPedia correspondent à ce variant, le texte SNPedia n’est donc pas affiché ici en attendant la vérification de l’orientation.'
  );
  const body=ambiguous
    ? `<span class="snpedia-note-ambiguous">⚠ ${escapeHtml(ambiguousText)}</span>`
    : `<span lang="en">${escapeHtml(summary)}</span>`;
  return `<p class="snpedia-note${className?` ${escapeHtml(className)}`:''}" tabindex="0"><span class="snpedia-note-label">${escapeHtml(label)}</span>${body}<span class="snpedia-note-scope">${escapeHtml(note)}</span></p>`;
}
function findingPlain(f){
  const matched=f.genotype||'';
  const input=f.inputGenotype||matched;
  const gene=f.gene?` ${t('in','dans')} ${f.gene}`:'';
  const magnitude=Number(f.magnitude)||0;
  // The quoted SNPedia summary belongs to the matched genotype; when the
  // imported genotype differs (strand complement) name both, as the drawer does.
  const genotypeText=input&&matched&&input!==matched
    ? t(`imported ${input}, matched SNPedia genotype ${matched}`,`importé ${input}, génotype SNPedia rapproché ${matched}`)
    : (matched||input);
  return t(
    `SNPedia has a research note for ${genotypeText} at ${f.rsid}${gene}. Magnitude ${magnitude} measures community interest, not your risk or a diagnosis.`,
    `SNPedia a une fiche de recherche pour ${genotypeText} à ${f.rsid}${gene}. La magnitude ${magnitude} mesure l’intérêt de la communauté, pas ton risque ni un diagnostic.`
  );
}
const HELIX_ID_PLACEHOLDERS=new Set(['0','0.0','-9','n/a','na','none','null','unknown','.']);
function helixProfileLabel(sample){
  const source=sample||{};
  const clean=value=>{
    const text=String(value??'').trim();
    if(!text||HELIX_ID_PLACEHOLDERS.has(text.toLowerCase()))return '';
    if(text==='Imported sample')return t('Imported sample','Profil importé');
    return text;
  };
  const family=clean(source.familyId);
  const individual=clean(source.individualId);
  if(family&&individual&&family!==individual)return `${family} · ${individual}`;
  return family||individual||t('Imported profile','Profil importé');
}
window.helixProfileLabel=helixProfileLabel;
const list=document.querySelector('#findingList');let activeFilter='all';let descending=true;
const filterButtons = document.querySelectorAll('.filters .filter');
const hideNegative = document.querySelector('#hideNegative');
try { hideNegative.checked = localStorage.getItem('helix-hide-negative') === '1'; } catch {}

const geneReference = fetch('./data/genes/index.json')
  .then(response => response.ok ? response.json() : {})
  .catch(() => ({}));
const genePartitionCache = new Map();
async function loadGenePartition(partition) {
  if (!genePartitionCache.has(partition)) {
    genePartitionCache.set(partition, fetch(`./data/genes/${partition}.json`)
      .then(response => response.ok ? response.json() : {})
      .catch(() => ({})));
  }
  return genePartitionCache.get(partition);
}

function getGenes(value, reference) {
  const symbols = new Set((value || '').split(/[,/]/).map(symbol => symbol.trim()).filter(Boolean));
  return Array.from(symbols, symbol => ({
    symbol,
    name: Object.hasOwn(reference, symbol) ? reference[symbol].name : '',
  }));
}

function renderGeneLabels(genes) {
  return genes.map(({symbol, name}) => {
    const description = name ? ` <span class="gene-description" lang="en">— ${escapeHtml(name)}</span>` : '';
    return `<span class="gene-label"><strong>${escapeHtml(symbol)}</strong>${description}</span>`;
  }).join('');
}

function render() {
  const visibleFindings = hideNegative.checked
    ? findings.filter(finding => finding.repute?.trim().toLowerCase() !== 'bad')
    : findings;
  const groups = {
    all: visibleFindings,
    high: visibleFindings.filter(finding => finding.magnitude >= 3),
    saved: visibleFindings.filter(finding => finding.saved),
  };
  for (const button of filterButtons) {
    button.querySelector('span').textContent = groups[button.dataset.filter].length.toLocaleString();
    button.setAttribute('aria-pressed', String(button.dataset.filter === activeFilter));
  }
  const sortButton = document.querySelector('#sort');
  if (sortButton) {
    sortButton.setAttribute('aria-pressed', String(descending));
    sortButton.setAttribute('aria-label', descending
      ? t('Sort by magnitude, descending','Trier par magnitude, décroissant')
      : t('Sort by magnitude, ascending','Trier par magnitude, croissant'));
    const glyph = sortButton.querySelector('.sort-glyph');
    if (glyph) glyph.textContent = descending ? '↓' : '↑';
  }

  const query = document.querySelector('#search').value.trim().toLowerCase();
  const rows = groups[activeFilter].filter(finding =>
    [finding.gene, finding.rsid, ...(finding.relatedRsids || []), finding.title, finding.topic,
      ...(finding.genes || []).map(gene => gene.name)]
      .some(value => value?.toLowerCase().includes(query))
  );
  rows.sort((a, b) => descending ? b.magnitude - a.magnitude : a.magnitude - b.magnitude);

  let emptyMessage = findings.length
    ? t('No findings match this search.', 'Aucun résultat ne correspond à cette recherche.')
    : t('No findings yet. Import a DNA file to begin.', 'Aucun résultat pour le moment. Importe un fichier ADN pour commencer.');
  if (!query && activeFilter === 'saved' && !findings.some(finding => finding.saved)) {
    emptyMessage = t('No saved findings yet.', 'Aucun résultat enregistré pour le moment.');
  } else if (hideNegative.checked && findings.length) {
    emptyMessage = t('No results with the current filters.', 'Aucun résultat avec les filtres actuels.');
  }
  list.innerHTML = rows.map(f => `<div class="finding" data-id="${escapeHtml(f.rsid)}"><button type="button" class="finding-open" data-open="${escapeHtml(f.rsid)}"><span class="gene-icon">${escapeHtml((f.gene || '').slice(0,1))}</span><span class="finding-main"><span class="finding-title" lang="en">${escapeHtml(f.title)}</span><span class="finding-sub">${renderGeneLabels(f.genes)}<span class="rsid">${escapeHtml([f.rsid,...(f.relatedRsids||[]),f.topic].filter(Boolean).join(' · '))}</span></span></span><span class="finding-meta"><span class="geno" title="${t('Input genotype','Génotype importé')}: ${escapeHtml(f.inputGenotype||f.genotype)}">${escapeHtml(f.genotype)}</span><span class="mag">${t('Magnitude', 'Magnitude')} <strong>${Number(f.magnitude)||0}</strong></span>${f.ambiguous?`<span class="mag ambiguous" title="${t('Both strand orientations exist in SNPedia; verify this match.','Les deux orientations existent dans SNPedia ; vérifie cette correspondance.')}">⚠ ${t('orientation','orientation')}</span>`:''}</span><span class="plain-words finding-plain">${helixPlainText(findingPlain(f))}</span></button><button type="button" class="bookmark ${f.saved?'saved':''}" data-save="${escapeHtml(f.rsid)}" aria-pressed="${f.saved?'true':'false'}" aria-label="${f.saved?t('Saved','Enregistré'):t('Save finding','Enregistrer le résultat')}">${f.saved?'▣':'♧'}</button></div>`).join('')
    || `<div class="aside-card">${emptyMessage}</div>`;
  for (const opener of list.querySelectorAll('[data-open]')) {
    opener.addEventListener('click', () => openFinding(opener.dataset.open));
  }
  for (const toggle of list.querySelectorAll('[data-save]')) {
    toggle.addEventListener('click', () => {
      const finding = findings.find(item => item.rsid === toggle.dataset.save);
      if (!finding) return;
      finding.saved = !finding.saved;
      render();
      const restored = [...list.querySelectorAll('[data-save]')].find(item => item.dataset.save === toggle.dataset.save);
      restored?.focus();
    });
  }
}
function strandLabel(value){
  const labels={
    direct:['direct','direct'],
    complemented:['complemented','complémenté'],
    'complemented fallback':['fallback complement','complément de secours'],
  };
  const pair=labels[value]||[value,value];
  return t(pair[0],pair[1]);
}
hideNegative.addEventListener('change', () => {
  try { localStorage.setItem('helix-hide-negative', hideNegative.checked ? '1' : '0'); } catch {}
  render();
});
window.addEventListener('helix-theme-changed', () => {
  const dialog=document.querySelector('#settingsDialog');
  if(dialog&&typeof dialog.syncHelixTheme==='function')dialog.syncHelixTheme();
});
document.addEventListener('languagechange', () => {
  if (lastReport) updateReport(lastReport);
  render();
});
async function openFinding(id){
  const f=findings.find(x=>x.rsid===id);
  if(!f)return;
  const ids=[f.rsid,...(f.relatedRsids||[])];
  const safeIds=ids.map(escapeHtml);
  drawerReturnFocus=document.activeElement;
  document.querySelector('#drawerContent').innerHTML=`
    <div class="eyebrow muted">${escapeHtml(f.topic).toUpperCase()}</div>
    <h2>${escapeHtml(f.title)}</h2>
    <div class="drawer-rsid">${renderGeneLabels(f.genes)}${safeIds.join(' · ')}</div>
    <div class="drawer-geno">${t('Input genotype','Génotype importé')}<b>${escapeHtml(f.inputGenotype||f.genotype)}</b></div>
    <div class="drawer-geno">${t('Matched SNPedia genotype','Génotype SNPedia rapproché')}<b>${escapeHtml(f.genotype)}</b></div>
    <p class="drawer-strand">${t('Orientation','Orientation')}: ${escapeHtml(f.orientation||t('unknown','inconnue'))} · ${escapeHtml(strandLabel(f.strandMatch||'direct'))}${f.ambiguous?` · <strong>${t('ambiguous','ambigu')}</strong>`:''}</p>
    <h4>${t('SNPedia summary','Résumé SNPedia')}</h4>
    <p lang="en">${escapeHtml(f.summary)}</p>
    <p>${t('Magnitude','Magnitude')} ${Number(f.magnitude)||0} ${t('is a community measure of interest in a page, not an estimate of individual risk.','est une mesure communautaire de l’intérêt d’une fiche, pas une estimation du risque individuel.')}</p>
    <div class="live-annotation" id="liveAnnotation" aria-live="polite"><span class="live-indicator"></span><span>${t('Loading the local genetic record…','Chargement de la fiche génétique locale…')}</span></div>
    <h4>${t('Sources','Sources')}</h4>
    ${ids.map(rsid=>`<a class="source-link" href="https://www.snpedia.com/index.php/${encodeURIComponent(rsid)}" target="_blank" rel="noopener noreferrer">${t('Open','Ouvrir')} ${escapeHtml(rsid)} ${t('on SNPedia','sur SNPedia')} ↗</a>`).join('')}
    <a class="source-link" href="https://www.snpedia.com/index.php/${encodeURIComponent(f.gene)}" target="_blank" rel="noopener noreferrer">${t('Explore','Explorer')} ${escapeHtml(f.gene)} ${t('on SNPedia','sur SNPedia')} ↗</a>`;
  const drawer=document.querySelector('#drawer');
  drawer.inert=false;
  drawer.classList.add('open');
  drawer.setAttribute('aria-hidden','false');
  document.querySelector('#backdrop').classList.add('open');
  const app=document.querySelector('main.app');const rail=document.querySelector('.rail');
  if(app)app.inert=true;if(rail)rail.inert=true;
  loadSnpediaAnnotation(f);
  document.querySelector('#closeDrawer')?.focus();
}
const snpediaSnapshot=fetch('./data/snpedia_top500.json').then(response=>response.ok?response.json():[]).catch(()=>[]);
async function lookupLocalTop500(rsid){
  const snapshot=await snpediaSnapshot;
  const records=snapshot.filter(item=>item.rsid.toLowerCase()===rsid.toLowerCase());
  if(!records.length)throw new Error(t('This record is not in the local extract.','Cette fiche n’est pas dans l’extrait local.'));
  return records.map(item=>`${item.rsid}(${item.alleles.join(';')}) · ${t('magnitude','magnitude')} ${item.magnitude}${item.repute?` · ${item.repute}`:''} · ${item.summary}`).join('\n');
}
async function loadSnpediaAnnotation(f){
  const box=document.querySelector('#liveAnnotation');
  const ids=[f.rsid,...(f.relatedRsids||[])];
  const geneSymbols=f.genes?.map(gene=>gene.symbol).filter(Boolean)
    || (f.gene||'').split(/[,/]/).map(symbol=>symbol.trim()).filter(Boolean);
  try {
    const partitions=[...new Set(geneSymbols.map(symbol=>(symbol[0]||'_').toUpperCase()))];
    const records=new Map();
    await Promise.all(partitions.map(async partition=>{
      const data=await loadGenePartition(partition);
      for(const symbol of geneSymbols) if(data[symbol]) records.set(symbol,data[symbol]);
    }));
    const details=[];
    for(const record of records.values()) {
      for(const rsid of ids) {
        const variant=record.variants?.find(item=>item.rsid===rsid);
        if(variant) details.push(variant);
      }
    }
    if(details.length) {
      const summary=details.map(variant=>`${variant.rsid} · chr${variant.chromosome}:${variant.position} (${variant.assembly||t('assembly not specified','assemblage non précisé')})\n${variant.genotypes.filter(item=>item.summary).slice(0,4).map(item=>`${t('Magnitude','Magnitude')} ${item.magnitude||0}: ${item.summary}`).join('\n')}`).join('\n\n');
      if(!box?.isConnected)return;
      box.classList.add('loaded');
      box.replaceChildren();
      const label=document.createElement('span');label.className='live-indicator';
      const title=document.createElement('b');title.textContent=t('SNPedia gene details · local snapshot','Détails géniques SNPedia · snapshot local');
      const text=document.createElement('p');text.lang='en';text.textContent=summary;
      box.append(label,title,text);
      return;
    }
    const summary=await lookupLocalTop500(f.rsid);
    if(!box?.isConnected)return;
    box.classList.add('loaded');
    box.replaceChildren();
    const label=document.createElement('span');label.className='live-indicator';
    const title=document.createElement('b');title.textContent=t('Local SNPedia extract','Extrait local SNPedia');
    const text=document.createElement('p');text.lang='en';text.textContent=summary;
    box.append(label,title,text);
  } catch(error) {
    if(!box?.isConnected)return;
    box.classList.add('unavailable');
    box.replaceChildren();
    const label=document.createElement('span');label.className='live-indicator';
    const message=document.createElement('span');message.textContent=`${t('SNPedia lookup unavailable.','Recherche SNPedia indisponible.')} ${error.message}`;
    box.append(label,message);
  }
}
function closeDrawer(){
  const drawer=document.querySelector('#drawer');
  drawer.classList.remove('open');
  drawer.setAttribute('aria-hidden','true');
  drawer.inert=true;
  document.querySelector('#backdrop').classList.remove('open');
  const app=document.querySelector('main.app');const rail=document.querySelector('.rail');
  if(app)app.inert=false;if(rail)rail.inert=false;
  if(drawerReturnFocus?.isConnected)drawerReturnFocus.focus();
}
function showSettings(){
  if(!document.querySelector('#settingsDialog'))document.body.insertAdjacentHTML('beforeend',`<dialog class="settings-dialog" id="settingsDialog" aria-labelledby="settingsTitle"><button class="drawer-close" id="closeSettings" aria-label="${t('Close settings','Fermer les paramètres')}">×</button><div class="eyebrow muted">HELIX</div><h2 id="settingsTitle">Settings</h2><p class="settings-copy">Your DNA file is stored locally under data/sessions until you delete it or the server exits. Helix compares your imported genotypes with the local SNPedia snapshot and does not send your data to an AI service.</p><div class="settings-detail"><span>Processing</span><strong>Local on this PC</strong><span>Reference snapshot</span><strong>${t('20 May 2026','20 mai 2026')}</strong></div><a class="settings-source" id="settingsSource" href="data/SNPEDIA_DATA_SOURCE.txt" target="_blank" rel="noopener noreferrer">SNPedia snapshot, provenance and license ↗</a><fieldset class="settings-theme"><legend>Theme</legend><div class="theme-options"><button type="button" class="theme-option" data-theme-choice="auto" aria-pressed="true">Auto</button><button type="button" class="theme-option" data-theme-choice="light" aria-pressed="false">Light</button><button type="button" class="theme-option" data-theme-choice="dark" aria-pressed="false">Dark</button></div><p class="settings-theme-note">Auto follows your system setting.</p></fieldset><button class="outline-btn" id="settingsChooseFile">Choose DNA file</button><button class="outline-btn danger" id="settingsClearData">Delete local DNA data</button></dialog>`);
  applyHelixLanguage(window.helixLanguage);
  const dialog=document.querySelector('#settingsDialog');
  if(!dialog.open)dialog.showModal();
  document.querySelector('#closeSettings').onclick=()=>dialog.close();
  const themeButtons=Array.from(dialog.querySelectorAll('[data-theme-choice]'));
  const syncThemeButtons=()=>{
    const preference=window.getHelixTheme?window.getHelixTheme().preference:'auto';
    for(const button of themeButtons)button.setAttribute('aria-pressed',String(button.dataset.themeChoice===preference));
  };
  for(const button of themeButtons)button.onclick=()=>{
    if(window.setHelixTheme)window.setHelixTheme(button.dataset.themeChoice);
    syncThemeButtons();
  };
  dialog.syncHelixTheme=syncThemeButtons;
  syncThemeButtons();
  document.querySelector('#settingsChooseFile').onclick=()=>{dialog.close();document.querySelector('#fileInput').click()};
  document.querySelector('#settingsClearData').onclick=async()=>{
    if(!confirm(t('Delete all local DNA sessions? This cannot be undone.','Supprimer toutes les sessions ADN locales ? Cette action est irréversible.')))return;
    try {
      const response=await fetch('/api/reset-all',{method:'POST',headers:{'X-Helix-Request':'1'}});
      if(!response.ok)throw new Error(`HTTP ${response.status}`);
      location.reload();
    } catch(error) {
      alert(t('Could not delete local data: ','Impossible de supprimer les données locales : ')+error.message);
    }
  };
}
window.showSettings=showSettings;
function closeImportDialog({abort=true}={}){
  const backdrop=document.querySelector('#importBackdrop');
  if(!backdrop)return;
  if(abort){
    activeUpload?.abort();
    activeUpload=null;
    activeAnalyze?.abort();
    activeAnalyze=null;
    analysisToken++;
  }
  backdrop.remove();
  const app=document.querySelector('main.app');const rail=document.querySelector('.rail');
  if(app)app.inert=false;if(rail)rail.inert=false;
  if(importReturnFocus?.isConnected)importReturnFocus.focus();
}
function showImportDialog(){
  if(document.querySelector('#importDialog'))return;
  importReturnFocus=document.activeElement;
  document.body.insertAdjacentHTML('beforeend',`<div class="import-backdrop" id="importBackdrop"><section class="import-dialog" id="importDialog" role="dialog" aria-modal="true" aria-labelledby="importTitle"><button class="drawer-close" id="dismissImport" aria-label="Close" type="button">×</button><div class="eyebrow muted">${t('LOCAL ANALYSIS','ANALYSE LOCALE')}</div><h2 id="importTitle">Choisir un profil ADN</h2><p class="dialog-copy">Le fichier et les génotypes sont traités sur ce PC avec le catalogue SNPedia local.</p><label class="dialog-label" for="datasetSelect">Jeu de données</label><select class="dialog-select" id="datasetSelect"></select><label class="dialog-label" for="sampleSearch">Rechercher un profil</label><input class="dialog-input" id="sampleSearch" placeholder="Identifiant famille ou individu" /><label class="dialog-label" for="sampleSelect">Profil</label><select class="dialog-select" id="sampleSelect"></select><p class="dialog-status" id="importStatus" aria-live="polite"></p><div class="import-progress" id="importProgress" hidden><div class="progress-caption"><span id="progressLabel">Chargement du fichier ADN…</span><span id="progressPercent"></span></div><progress id="progressBar" max="100" aria-label="Progression du chargement du fichier ADN"></progress></div><button class="analyze-button" id="analyzeButton" type="button">Analyser localement</button></section></div>`);
  const app=document.querySelector('main.app');const rail=document.querySelector('.rail');
  if(app)app.inert=true;if(rail)rail.inert=true;
  applyHelixLanguage(window.helixLanguage);
  document.querySelector('#importBackdrop').addEventListener('click',event=>{if(event.target.id==='importBackdrop')closeImportDialog()});
  document.querySelector('#dismissImport').addEventListener('click',()=>closeImportDialog());
  document.querySelector('#datasetSelect').addEventListener('change',renderSampleOptions);
  document.querySelector('#sampleSearch').addEventListener('input',renderSampleOptions);
  document.querySelector('#analyzeButton').addEventListener('click',analyzeSelectedSample);
  document.querySelector('#datasetSelect').focus();
}
function renderSampleOptions(){const dataset=currentDatasets.find(item=>item.id===document.querySelector('#datasetSelect').value);const select=document.querySelector('#sampleSelect');select.replaceChildren();const placeholder=document.createElement('option');placeholder.value='';placeholder.textContent=t('Select a profile','Sélectionner un profil');select.append(placeholder);if(!dataset)return;const query=document.querySelector('#sampleSearch').value.trim().toLowerCase();dataset.samples.forEach((sample,index)=>{const label=helixProfileLabel(sample);if(query&&!label.toLowerCase().includes(query))return;const option=document.createElement('option');option.value=String(index);option.textContent=label;select.append(option)});if(select.options.length===1){placeholder.textContent=t('No profiles found','Aucun profil trouvé')}}
function uploadDNAFile(file,onProgress){
  return new Promise((resolve,reject)=>{
    const request=new XMLHttpRequest();
    activeUpload=request;
    const finish=()=>{if(activeUpload===request)activeUpload=null};
    request.open('POST','/api/import');
    request.setRequestHeader('Content-Type','application/octet-stream');
    request.setRequestHeader('X-Helix-Request','1');
    // AUD-21: the filename travels in a header, not the URL query. Percent-encoding
    // keeps arbitrary names (spaces, non-ASCII, separators, CR/LF) safe as a
    // header value; the server unquotes and sanitizes it (query fallback kept server-side).
    request.setRequestHeader('X-Helix-Filename',encodeURIComponent(file.name||'dna-upload'));
    request.upload.addEventListener('progress',event=>{if(event.lengthComputable)onProgress(event.loaded/event.total)});
    request.upload.addEventListener('load',()=>onProgress(null));
    request.addEventListener('load',()=>{
      finish();
      let result;
      try{result=JSON.parse(request.responseText)}catch{reject(new Error(t('Invalid response from the local server.','Réponse invalide du serveur local.')));return}
      if(request.status<200||request.status>=300){reject(new Error(result.error||t('Import failed.','Import impossible.')));return}
      resolve(result);
    });
    request.addEventListener('error',()=>{finish();reject(new Error(t('Could not reach the local server.','Connexion au serveur local impossible.')))});
    request.addEventListener('abort',()=>{finish();reject(new Error(t('Import cancelled.','Import annulé.')))});
    request.send(file);
  });
}
async function importDNA(file){
  const token=++importToken;
  pendingSession=null;
  activeAnalyze?.abort();activeAnalyze=null;analysisToken++;
  importBannerState={phase:'upload',percent:0};
  renderImportBanner();
  try {
    const previousSession=currentSession;
    const result=await uploadDNAFile(file,fraction=>{
      if(token!==importToken)return;
      importBannerState=fraction===null?{phase:'reading'}:{phase:'upload',percent:Math.round(fraction*100)};
      renderImportBanner();
    });
    if(token!==importToken){resetSession(result.sessionId);return}
    pendingSession=result.sessionId;
    if(previousSession && previousSession!==result.sessionId)resetSession(previousSession);
    currentSession=result.sessionId;
    currentDatasets=result.datasets;
    const profileCount=result.datasets.reduce((total,dataset)=>total+(dataset.samples?.length||dataset.sampleCount||0),0);
    if(profileCount===1){
      const dataset=result.datasets.find(item=>(item.samples?.length||item.sampleCount)===1)||result.datasets[0];
      await analyzeProfile(dataset.id,0);
      return;
    }
    importBannerState=null;renderImportBanner();
    showImportDialog();
    populateImportSelectors();
    const status=document.querySelector('#importStatus');
    const warnings=[...new Set(result.datasets.flatMap(dataset=>dataset.warnings||[]))];
    if(status)status.textContent=t('Import complete. Choose a dataset and profile, then analyze locally.','Import terminé. Choisis le jeu de données puis le profil à analyser.')
      +(warnings.length?` ${warnings.join(' ')}`:'');
  } catch(error) {
    if(token!==importToken)return;
    importBannerState={phase:'error',message:error.message};
    renderImportBanner();
  }
}
function populateImportSelectors(){
  const select=document.querySelector('#datasetSelect');
  if(!select)return;
  select.replaceChildren();
  const placeholder=document.createElement('option');
  placeholder.value='';placeholder.textContent=t('Select a dataset','Sélectionner un jeu de données');
  select.append(placeholder);
  currentDatasets.forEach(dataset=>{
    const option=document.createElement('option');
    option.value=dataset.id;
    option.textContent=`${dataset.name} · ${(Number(dataset.sampleCount)||0).toLocaleString()} ${t('profiles','profils')} · ${(Number(dataset.markerCount)||0).toLocaleString()} ${t('input markers','marqueurs importés')}`;
    select.append(option);
  });
  renderSampleOptions();
}
function renderImportBanner(){
  const banner=document.querySelector('#importBanner');
  if(!banner)return;
  const state=importBannerState;
  if(!state){banner.hidden=true;return}
  banner.hidden=false;
  const title=document.querySelector('#importBannerTitle');
  const detail=document.querySelector('#importBannerDetail');
  const bar=document.querySelector('#importBannerBar');
  const cancel=document.querySelector('#importBannerCancel');
  if(!title||!detail||!bar||!cancel)return;
  bar.hidden=false;
  bar.classList.remove('indeterminate');
  if(state.phase==='upload'){
    title.textContent=t('Importing your DNA file…','Import de ton fichier ADN…');
    detail.textContent=`${state.percent} %`;
    bar.value=state.percent;
  } else if(state.phase==='reading'){
    title.textContent=t('Reading and preparing the data…','Lecture et préparation des données…');
    detail.textContent=t('Checking the file format and extracting genotypes.','Vérification du format et extraction des génotypes.');
    bar.removeAttribute('value');bar.classList.add('indeterminate');
  } else if(state.phase==='analyzing'){
    title.textContent=t('Analyzing markers locally…','Analyse locale des marqueurs…');
    detail.textContent=t('Matching genotypes with the local SNPedia snapshot.','Rapprochement des génotypes avec le snapshot SNPedia local.');
    bar.removeAttribute('value');bar.classList.add('indeterminate');
  } else if(state.phase==='error'){
    title.textContent=t('Local import error','Erreur d’import local');
    detail.textContent=state.message||'';
    bar.hidden=true;
  }
  cancel.textContent=state.phase==='error'?t('Dismiss','Fermer'):t('Cancel','Annuler');
}
function hideImportBanner(){importBannerState=null;renderImportBanner()}
function resetSession(sessionId){
  if(!sessionId)return;
  fetch('/api/reset',{method:'POST',headers:{'Content-Type':'application/json','X-Helix-Request':'1'},body:JSON.stringify({sessionId})}).catch(()=>{});
}
function cancelImport(){
  importToken++;
  activeUpload?.abort();activeUpload=null;
  activeAnalyze?.abort();activeAnalyze=null;
  analysisToken++;
  if(pendingSession){
    if(currentSession===pendingSession){currentSession=null;currentDatasets=[]}
    resetSession(pendingSession);
    pendingSession=null;
  }
  hideImportBanner();
  closeImportDialog({abort:false});
}
async function analyzeSelectedSample() {
  const status=document.querySelector('#importStatus');
  const button=document.querySelector('#analyzeButton');
  const datasetId=document.querySelector('#datasetSelect')?.value;
  const sampleIndex=document.querySelector('#sampleSelect')?.value;
  if (!datasetId || sampleIndex === '') {
    if(status)status.textContent=t('Select a dataset and a profile.','Sélectionne un jeu de données et un profil.');
    return;
  }
  await analyzeProfile(datasetId,Number(sampleIndex),{status,button});
}
async function analyzeProfile(datasetId,sampleIndex,ui={}){
  const token=++analysisToken;
  const controller=new AbortController();
  activeAnalyze=controller;
  if(ui.button)ui.button.disabled=true;
  if(ui.status)ui.status.textContent=t('Analyzing markers locally and matching them to SNPedia…','Analyse locale des marqueurs et rapprochement avec SNPedia…');
  else {importBannerState={phase:'analyzing'};renderImportBanner()}
  try {
    const response=await fetch('/api/analyze', {
      method:'POST',
      headers:{'Content-Type':'application/json','X-Helix-Request':'1'},
      body:JSON.stringify({sessionId:currentSession,datasetId,sampleIndex:Number(sampleIndex)}),
      signal:controller.signal,
    });
    const result=await response.json();
    if(token!==analysisToken)return;
    if(!response.ok)throw new Error(result.error||t('Analysis failed.','Analyse impossible.'));
    const reference=await geneReference;
    if(token!==analysisToken)return;
    findings=result.findings.map(finding=>({
      ...finding,
      gene:finding.gene||'',
      genes:getGenes(finding.gene,reference),
      title:finding.title||finding.summary||finding.rsid,
      topic:finding.topic||'SNPedia',
    }));
    lastReport=result;
    updateReport(result);
    if(token!==analysisToken)return;
    pendingSession=null;
    closeImportDialog({abort:false});
    hideImportBanner();
    render();
    window.helixShowView?.({focus:false});
  } catch(error) {
    if(token!==analysisToken||error.name==='AbortError')return;
    if(ui.status)ui.status.textContent=t('Local analysis error: ','Erreur d’analyse locale : ')+error.message;
    else {importBannerState={phase:'error',message:error.message};renderImportBanner()}
  } finally {
    if(activeAnalyze===controller)activeAnalyze=null;
    if(ui.button?.isConnected)ui.button.disabled=false;
  }
}
window.helixLoadDemo = async payload => {
  if (!payload || !payload.report) throw new Error('Invalid demo payload.');
  const reference = await geneReference;
  const demoFindings = Array.isArray(payload.findings) ? payload.findings : [];
  findings = demoFindings.map(finding => ({
    ...finding,
    gene: finding.gene || '',
    genes: getGenes(finding.gene, reference),
    title: finding.title || finding.summary || finding.rsid,
    topic: finding.topic || 'SNPedia',
  }));
  lastReport = payload.report;
  currentSession = null;
  currentDatasets = [];
  pendingSession = null;
  updateReport(lastReport);
  render();
  window.helixShowView?.({focus: false});
};
function updateReport(result){
  lastReport=result;
  const summary=result.summary;
  const num=value=>Number(value)||0;
  const values=document.querySelectorAll('.stat-value');
  values[0].innerHTML=`${num(summary.inputMarkers).toLocaleString()} <span>${t('genotypes read','génotypes lus')}</span>`;
  values[1].textContent=num(summary.matchedGenotypes).toLocaleString();
  values[2].textContent=num(summary.higherMagnitude).toLocaleString();
  document.querySelector('.file-name b').textContent=result.dataset.name;
  const fileNameNote=document.querySelector('.file-name small');
  if(fileNameNote){fileNameNote.textContent='';fileNameNote.hidden=true}
  const profileHeading=document.querySelector('.profile-top h3');
  if(profileHeading)profileHeading.textContent=result.dataset.name||t('Profile','Profil');
  const check=document.querySelector('.check');
  if(check)check.hidden=false;
  const metadata=document.querySelectorAll('.profile-meta b');
  metadata[0].textContent=result.dataset.format;
  metadata[1].textContent=num(summary.inputMarkers).toLocaleString();
  metadata[2].textContent=`${num(summary.unmatchedCalls).toLocaleString()} ${t('unmatched calls','appels non rapprochés')}`;
  document.querySelector('.demo-note').innerHTML=`<span class="demo-dot"></span> ${t('Local analysis complete','Analyse locale terminée')} <span class="note-sep">·</span> ${num(summary.matchedGenotypes).toLocaleString()} ${t('genotypes matched with the local catalog','génotypes rapprochés avec le catalogue local')}`;
  const skipped=num(summary.skippedRows??summary.skippedMarkers??0);
  const unsupported=num(summary.unsupportedMarkers??0);
  const skippedNote=skipped?` · ${skipped.toLocaleString()} ${t('markers skipped','marqueurs ignorés')}`:'';
  const unsupportedNote=unsupported?` · ${unsupported.toLocaleString()} ${t('unsupported non-SNV calls','appels non-SNV ignorés')}`:'';
  const orientationNote=num(summary.orientationAssumptions)?` · ${num(summary.orientationAssumptions).toLocaleString()} ${t('findings need orientation review','correspondances à vérifier côté orientation')}`:'';
  const ambiguousNote=num(summary.ambiguousOrientation)?` · ${num(summary.ambiguousOrientation).toLocaleString()} ${t('ambiguous strand matches','correspondances d’orientation ambiguë')}`:'';
  const warningNote=result.warnings?.length?` · ${result.warnings.length} ${t('import warnings','avertissements d’import')}`:'';
  document.querySelector('.list-footer').textContent=`${num(summary.missingCalls).toLocaleString()} ${t('missing calls','appels manquants')} · ${num(summary.conflictingDuplicates).toLocaleString()} ${t('conflicting duplicates','doublons conflictuels')}${skippedNote}${unsupportedNote}${orientationNote}${ambiguousNote}${warningNote} · ${t('local results','résultats locaux')}`;
  window.dispatchEvent(new CustomEvent('helix-profile-updated'));
}
document.querySelector('#navOverview').addEventListener('click',()=>{activeFilter='all';filterButtons.forEach(button=>button.classList.toggle('active',button.dataset.filter==='all'));render();if(location.hash)location.hash='';else window.helixShowView()});document.querySelector('#navSettings').addEventListener('click',()=>window.showSettings?.());document.querySelector('#search').addEventListener('input',render);filterButtons.forEach(b=>b.addEventListener('click',()=>{activeFilter=b.dataset.filter;filterButtons.forEach(x=>x.classList.toggle('active',x===b));render()}));document.querySelector('#sort').addEventListener('click',()=>{descending=!descending;render()});document.querySelector('#closeDrawer').addEventListener('click',closeDrawer);document.querySelector('#backdrop').addEventListener('click',closeDrawer);document.querySelector('#export').addEventListener('click',()=>window.print());document.querySelector('#upload').addEventListener('click',()=>document.querySelector('#fileInput').click());document.querySelector('#changeFile').addEventListener('click',()=>document.querySelector('#fileInput').click());document.querySelector('#fileInput').addEventListener('change',e=>{const file=e.target.files[0];if(file)importDNA(file);e.target.value=''});document.querySelector('#importBannerCancel').addEventListener('click',()=>{if(importBannerState?.phase==='error')hideImportBanner();else cancelImport()});document.addEventListener('languagechange',()=>{renderImportBanner();if(!lastReport)return;const name=document.querySelector('.file-name b');if(name)name.textContent=lastReport.dataset.name;const note=document.querySelector('.file-name small');if(note){note.textContent='';note.hidden=true}});document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeDrawer();closeImportDialog();if(importBannerState){if(importBannerState.phase==='error')hideImportBanner();else cancelImport()}}if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='o'&&!(e.target instanceof Element&&e.target.closest('input,textarea,select,[contenteditable]'))){e.preventDefault();document.querySelector('#fileInput').click()}});render();
const notificationsButton=document.querySelector('#notificationsButton');
const notificationPopover=document.querySelector('#notificationPopover');
const notificationMessage=document.querySelector('#notificationMessage');
const notificationTitle=document.querySelector('#notificationTitle');
function closeNotifications(){notificationPopover.hidden=true;notificationsButton.setAttribute('aria-expanded','false')}
function updateNotificationLanguage(){const french=window.helixLanguage==='fr';const label=t('Notifications','Notifications');notificationsButton.setAttribute('aria-label',label);notificationTitle.textContent=label;notificationMessage.textContent=french?'Aucune notification pour le moment.':'No notifications yet.'}
notificationsButton.addEventListener('click',()=>{const opening=notificationPopover.hidden;notificationPopover.hidden=!opening;notificationsButton.setAttribute('aria-expanded',String(opening))});
document.addEventListener('click',event=>{if(!event.target.closest('.notification-wrap'))closeNotifications()});
document.addEventListener('keydown',event=>{if(event.key==='Escape')closeNotifications()});
document.addEventListener('languagechange',updateNotificationLanguage);
updateNotificationLanguage();
const HELIX_VIEWS = {
  overview: {root: '#reportView', nav: '#navOverview', crumb: ['Overview', 'Vue d’ensemble']},
  summary: {root: '#summaryView', nav: '#navSummary', crumb: ['Summary', 'Synthèse']},
  metabolism: {root: '#metabolismView', nav: '#navMetabolism', crumb: ['Metabolism', 'Métabolisme']},
  food: {root: '#foodView', nav: '#navFood', crumb: ['Food', 'Alimentation']},
  origins: {root: '#originsView', nav: '#navOrigins', crumb: ['Origins', 'Origines']},
};
window.helixActiveView = 'overview';
function helixViewFromHash() {
  if (location.hash === '#mainContent') return window.helixActiveView || 'overview';
  if (location.hash === '#synthese') return 'summary';
  if (location.hash === '#metabolisme') return 'metabolism';
  if (location.hash === '#alimentation') return 'food';
  if (location.hash === '#origines') return 'origins';
  return 'overview';
}
window.helixShowView = function ({focus = true} = {}) {
  const key = helixViewFromHash();
  const changed = key !== window.helixActiveView;
  window.helixActiveView = key;
  for (const [name, definition] of Object.entries(HELIX_VIEWS)) {
    const root = document.querySelector(definition.root);
    if (root) root.hidden = name !== key;
    const nav = document.querySelector(definition.nav);
    if (nav) {
      nav.classList.toggle('active', name === key);
      if (name === key) nav.setAttribute('aria-current', 'page');
      else nav.removeAttribute('aria-current');
    }
  }
  const crumb = document.querySelector('.crumb b');
  if (crumb) crumb.textContent = t(HELIX_VIEWS[key].crumb[0], HELIX_VIEWS[key].crumb[1]);
  document.dispatchEvent(new CustomEvent('helix-view-changed', {detail: {view: key, changed}}));
  if (changed && focus) {
    const heading = document.querySelector(`${HELIX_VIEWS[key].root} h1`) || document.querySelector(HELIX_VIEWS[key].nav);
    heading?.focus({preventScroll: true});
    window.scrollTo(0, 0);
  }
};
window.addEventListener('hashchange', () => window.helixShowView());
document.addEventListener('languagechange', () => window.helixShowView({focus: false}));
window.helixShowView({focus: false});
