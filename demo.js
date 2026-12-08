(() => {
  if (new URLSearchParams(location.search).get('demo') !== '1') return;

  const bannerId = 'helixDemoBanner';
  const originalShowSettings = window.showSettings;

  function notice() {
    return t(
      'Synthetic demo · precomputed report from reference alleles. No DNA is uploaded or stored.',
      'Démo synthétique · rapport précalculé à partir d’allèles de référence. Aucun ADN n’est importé ni stocké.'
    );
  }

  function applyDemoChrome() {
    document.body.classList.add('helix-demo');
    document.title = t('Helix — Synthetic demo', 'Helix — Démo synthétique');

    for (const selector of ['#upload', '#changeFile']) {
      document.querySelector(selector)?.setAttribute('hidden', '');
    }
    const fileInput = document.querySelector('#fileInput');
    if (fileInput) fileInput.disabled = true;

    let banner = document.getElementById(bannerId);
    if (!banner) {
      banner = document.createElement('div');
      banner.id = bannerId;
      banner.className = 'demo-banner';
      banner.setAttribute('role', 'note');
      const topbar = document.querySelector('.topbar');
      if (topbar) topbar.insertAdjacentElement('afterend', banner);
      else document.querySelector('main.app')?.prepend(banner);
    }
    banner.textContent = notice();

    const note = document.querySelector('.demo-note');
    if (note) note.textContent = notice();
    const settingsCopy = document.querySelector('.settings-copy');
    if (settingsCopy) settingsCopy.textContent = notice();
    for (const id of ['settingsChooseFile', 'settingsClearData']) {
      document.getElementById(id)?.setAttribute('hidden', '');
    }
  }

  if (typeof originalShowSettings === 'function') {
    window.showSettings = function (...args) {
      const result = originalShowSettings.apply(this, args);
      for (const id of ['settingsChooseFile', 'settingsClearData']) {
        document.getElementById(id)?.setAttribute('hidden', '');
      }
      const copy = document.querySelector('.settings-copy');
      if (copy) copy.textContent = notice();
      return result;
    };
  }

  document.addEventListener('languagechange', applyDemoChrome);
  applyDemoChrome();

  fetch('./data/demo-profile.json', {cache: 'no-store'})
    .then(response => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    })
    .then(payload => window.helixLoadDemo(payload))
    .then(() => {
      applyDemoChrome();
      const note = document.querySelector('.demo-note');
      if (note) note.textContent = notice();
    })
    .catch(error => {
      const note = document.querySelector('.demo-note');
      if (note) {
        note.textContent = t(
          'The synthetic demo report could not be loaded: ',
          'Le rapport de démonstration synthétique n’a pas pu être chargé : '
        ) + error.message;
      }
    });
})();
