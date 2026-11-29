// Language and theme preferences. Stored in the browser (localStorage) so they work before login, and saved on
// the account (Settings) so they follow the user to another phone. These are not cookies.
import { translateTree, startTranslator } from './i18n.js';

const LS_LANG = 'as_ui_lang', LS_THEME = 'as_theme';
const safeGet = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const safeSet = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };

export const getLang = () => (safeGet(LS_LANG) === 'rw' ? 'rw' : 'en');
export const getTheme = () => (safeGet(LS_THEME) === 'night' ? 'night' : 'light');

export function applyTheme(theme = getTheme()) {
  document.documentElement.dataset.theme = theme;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = theme === 'night' ? '#0E1A22' : '#0B5D3B';
}
export function setTheme(theme) { safeSet(LS_THEME, theme); applyTheme(theme); }

export function setLang(lang, reload = true) {
  safeSet(LS_LANG, lang);
  if (reload) location.reload();   // simplest way to re-draw every text in the new language
}

// Small EN | RW switch that any page can drop into an element with data-lang-switch.
export function mountLangSwitch(root = document) {
  root.querySelectorAll('[data-lang-switch]').forEach((el) => {
    const cur = getLang();
    el.classList.add('lang-switch');
    el.setAttribute('data-no-translate', '');
    el.innerHTML = `<button type="button" data-l="en" class="${cur === 'en' ? 'on' : ''}" aria-label="English">EN</button><button type="button" data-l="rw" class="${cur === 'rw' ? 'on' : ''}" aria-label="Kinyarwanda">RW</button>`;
    el.addEventListener('click', (e) => { const b = e.target.closest('[data-l]'); if (b && b.dataset.l !== getLang()) setLang(b.dataset.l); });
  });
}

export function initPrefs() {
  applyTheme();
  document.documentElement.lang = getLang();
  if (getLang() === 'rw') { translateTree(document.body); startTranslator(document.body); }
  mountLangSwitch();
}
