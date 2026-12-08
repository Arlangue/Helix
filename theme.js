(() => {
  const STORAGE_KEY = 'helix-theme';
  const choices = new Set(['auto', 'light', 'dark']);
  const media = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  let preference = 'auto';

  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (choices.has(stored)) preference = stored;
  } catch {}

  const effectiveTheme = () =>
    preference === 'dark' || (preference === 'auto' && Boolean(media?.matches)) ? 'dark' : 'light';

  function sync() {
    const theme = effectiveTheme();
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', theme === 'dark' ? '#0b110f' : '#f7f8fa');
    window.dispatchEvent(new CustomEvent('helix-theme-changed', { detail: { theme, preference } }));
  }

  window.getHelixTheme = () => ({ preference, theme: effectiveTheme() });
  window.setHelixTheme = next => {
    preference = choices.has(next) ? next : 'auto';
    try { localStorage.setItem(STORAGE_KEY, preference); } catch {}
    sync();
  };

  sync();

  if (media) {
    if (typeof media.addEventListener === 'function') {
      media.addEventListener('change', () => { if (preference === 'auto') sync(); });
    } else if (typeof media.addListener === 'function') {
      media.addListener(() => { if (preference === 'auto') sync(); });
    }
  }

  window.addEventListener('storage', event => {
    if (event.key !== STORAGE_KEY) return;
    preference = choices.has(event.newValue) ? event.newValue : 'auto';
    sync();
  });
})();
